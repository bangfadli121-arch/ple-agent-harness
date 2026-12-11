# Copyright 2026 Google LLC
#
# Licensed under the Apache License, Version 2.0 (the "License");
# you may not use this file except in compliance with the License.
# You may obtain a copy of the License at
#
#     http://www.apache.org/licenses/LICENSE-2.0
#
# Unless required by applicable law or agreed to in writing, software
# distributed under the License is distributed on an "AS IS" BASIS,
# WITHOUT WARRANTIES OR CONDITIONS OF ANY KIND, either express or implied.
# See the License for the specific language governing permissions and
# limitations under the License.

"""Plan-work-verify harness running three specialized agent roles per task.

Fork of the PLE sample `plan-verify` (Apache-2.0) with PLE-harness additions:

1. The planner inspects the task's files and writes a plan describing each
   deliverable, its path and format, and how to verify it.
2. The worker executes the task using the plan; its answer becomes the final
   message.
3. The verifier starts with a fresh conversation containing only the task, the
   plan, and the worker's summary. It inspects the deliverables and replies
   `PASS` or lists specific gaps, which are sent back to the worker for up to
   `MAX_FIX_ROUNDS` rounds while sufficient time remains.
4. [PLE] Domain verification without a model: after the verifier passes (or
   after fix rounds end), `harness/verify_tools.py` is copied into the task
   container and run over every deliverable the worker wrote: format
   validation plus formula recomputation from the worker's machine-checkable
   summary lines. Failures go back to the worker for one extra fix round.
5. [PLE] Context compression: long tool results are summarized (model call
   when a client is available, deterministic cut otherwise) once the
   conversation passes a char budget.
6. [PLE] Trajectory store: every run's turns, token usage, failures and
   deliverables are recorded in SQLite (ContextCon Recall pattern) for
   post-hoc writeup analysis only — never fed back into another task's agent.
7. [PLE] MCP hub: the task's MCP servers are connected once and their tool
   catalog is given to the worker.
8. [PLE M3] Skeleton checkpoint: if no submission.zip exists when 40% of the
   time is left, the harness orders a skeleton-first zip and blocks further
   reads of the task input set until the zip exists (prompt-only "skeleton
   early" did not bind in M2.5). Bash heredoc writes are tracked as file
   writes, so the domain checks see them.

The planner and verifier receive only `bash` and `read_file` and are instructed
not to modify any files.
"""

import asyncio
import base64
import json
import os
import re
import sys
import time

import openai
import taskbridge

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from harness import context as ctx  # noqa: E402
from harness import mcp_client  # noqa: E402
from harness import prompts  # noqa: E402
from harness.memory import TrajectoryStore  # noqa: E402

MODEL = os.environ["MODEL_NAME"]
# The model's highest reasoning level: max for Claude, GLM, GPT-6 and
# DeepSeek-V4, high for the others (Gemini refuses max). REASONING_EFFORT
# overrides it.
MAX_EFFORT_MODELS = ("claude", "glm", "gpt-6", "deepseek-v4")
EFFORT = os.environ.get("REASONING_EFFORT") or (
    "max" if any(m in MODEL.lower() for m in MAX_EFFORT_MODELS) else "high"
)
# a fix round wraps up this long before the time limit, and a wrap-up call may
# take as long
WRAP_UP_SEC = 240
WRAP_UP = {
    "role": "user",
    "content": "Time is up for this step. Stop and reply with your answer.",
}
RESULT_CHARS = 20_000  # a longer tool result loses its middle
# Seconds between retries once the SDK's own quick retries are exhausted.
RETRY_WAITS = (5, 15, 30, 60, 120)
# How endpoints word a 400 saying the conversation no longer fits the context
# window: Claude, OpenAI and vLLM, Gemini, xAI.
CONTEXT_FULL = re.compile(
    r"context.?(length|window)|prompt is too long|maximum prompt length"
    r"|exceed[^.]{0,40}(token|context)",
    re.I,
)
CUT_KEEP = 1000  # characters a tool result keeps once the context is full
# times in a row an empty or cut-off reply gets a "continue" before the run
# stops
MAX_NUDGES = 3
# lower it for a small context window
MAX_OUTPUT_TOKENS = int(os.environ.get("MAX_OUTPUT_TOKENS", "32000"))
# Claude caches a prompt prefix only when marked with cache_control. Each call
# marks the system prompt and the latest message (using 2 of Claude's 4 cache
# breakpoints) so each turn reads the prior conversation from cache. Other
# providers cache automatically without markers.
CACHE_MARK = "claude" in MODEL.lower()
# the planner wraps up once it has used this share of the task's time
PLAN_SHARE = 0.1
# the worker wraps up when this share is left, to keep time for checking and
# fixing
CHECK_SHARE = 0.25
# [PLE] skeleton checkpoint (M3): the worker's first phase wraps up when
# this share of the time is left; if output/submission.zip does not exist
# then, the harness injects a skeleton-first order and (unless
# SKELETON_BLOCK_READS=0, used by parse stages whose target can only be
# produced by reading the inputs) blocks further reads of the task input
# set until the zip exists. Prompt-only "skeleton early" did not bind in
# M2.5 (four wind runs, no zip), so this is enforced.
SKELETON_CHECK_LEFT = 0.40
# [PLE M3] what the checkpoint requires to exist. The full task wants
# output/submission.zip; a split-run stage wants its own deliverable
# (stage 1: scripts/parsed_data.json). Set via env in the run script —
# default is the full-task zip. A stage run with the default would be
# ordered to write a zip it was told NOT to write, with its input reads
# blocked (caught live in the first M3 stage-1 run, 9 Dec ~23:33 WIB).
SKELETON_TARGET = os.environ.get("SKELETON_TARGET", "output/submission.zip")
# [PLE M3 retry] whether phase 2 blocks input reads when the target is
# missing. For a parse-only stage the target can ONLY be produced by
# reading the inputs, so blocking reads is self-defeating (caught in the
# first M3 stage-1 run). Parse-stage run scripts set
# SKELETON_BLOCK_READS=0; the full task keeps the default 1.
SKELETON_BLOCK_READS = os.environ.get("SKELETON_BLOCK_READS", "1") == "1"
# a check or a fix round starts only with this long to work before its own
# wrap-up
MIN_STEP_SEC = 120
MAX_FIX_ROUNDS = 2
# [PLE] one extra fix round driven by the automatic domain checks
MAX_DOMAIN_FIX_ROUNDS = 1
# [PLE wind-retry 11 Des 2026] call budget + empty-call circuit breaker.
# One healthy wind trial finishes in ~147 model calls across all roles
# (M2.5); a run that needs far more has proven non-convergent (run
# 48698669135: 1.517 successful calls, 0 trials). The budget forces a
# wrap-up instead of burning the whole job, and never raises.
MAX_WORKER_CALLS = 250
# Worker phase 1 ends early once this many calls pass without the
# checkpoint target — the skeleton checkpoint then fires on call count,
# not only at 60% of the time budget.
SKELETON_CALL_TRIGGER = 100
# Consecutive turns whose tool calls are ALL empty/malformed before the
# phase is ended and forced to answer in text.
MAX_EMPTY_CALLS = 3
# Tool-result prefixes that mark an empty/malformed call (see run_tool).
EMPTY_CALL_PREFIXES = (
    "error: the arguments are not a JSON object",
    "error: the bash call arrived with no command",
    "write FAILED (empty call)",
    "error: write_file needs a path string",
)
# [PLE] compress the conversation once it passes this many characters
CONTEXT_BUDGET_CHARS = int(os.environ.get("CONTEXT_BUDGET_CHARS", "120000"))
# [PLE] server-side write chunking (M2.5): at long context the model cannot
# reliably emit long tool-call payloads — calls arrive empty or missing
# `content` ~2/3 to 9/10 of the time for large writes (M1/M2). Prompt rules
# alone do not change that behaviour, so the harness owns chunking: it
# accepts at most WRITE_CHUNK_CHARS per write_file call, writes only the
# first chunk, and tells the model the exact tail kept so the next chunk can
# continue from there. Every successful call advances the file, whatever
# the model intended; every empty call gets a precise resume instruction
# (path + bytes written + tail) instead of a bare KeyError.
WRITE_CHUNK_CHARS = 3000  # ~40-60 lines of typical code per chunk


def _chunk_head(content, limit):
  """Splits `content` into (head, rest) at a line boundary within `limit`.

  The head is what the harness writes now; the rest is NOT written and the
  model must re-send it as the next chunk (the ack message tells it the
  exact tail kept, so it can find where to continue).
  """
  if len(content) <= limit:
    return content, ""
  cut = content.rfind("\n", 0, limit)
  if cut <= 0:
    cut = limit
    return content[:cut], content[cut:]
  return content[:cut + 1], content[cut + 1:]


def _tail(text, lines=2):
  """Last `lines` lines of `text` (what the model needs to continue after)."""
  return "\n".join(text.splitlines()[-lines:])


# [PLE] bash-heredoc write detection (M3): the M2.5 wind run wrote its
# scripts and JSONs via `cat > path <<'EOF'` heredocs, so the harness's
# `written` set (write_file only) was blind to them and the domain check
# saw only ve1_verify.py. A heredoc redirect `> path <<TAG` / `>> path
# <<TAG` is a file write like any other: record its target.
HEREDOC_RE = re.compile(r">{1,2}\s*([^\s;|&<>]+)\s*<<\s*['\"]?\w+['\"]?")


def _heredoc_targets(command):
  """File paths a bash command writes via heredoc redirects.

  Only `> path <<TAG` / `>> path <<TAG` count: a bare `> path` is a
  truncate (not a content write the model produced), `python3 - <<'PY'`
  writes nothing, and `2>err.log` has no `<<` after the path.
  """
  targets = []
  for m in HEREDOC_RE.finditer(command or ""):
    path = m.group(1)
    # plausible file path only: contains a slash or a dot, not a bare word
    if ("/" in path or "." in path) and not path.startswith("-"):
      targets.append(path)
  return targets


def _reads_input(text, input_paths):
  """True when `text` (a path or a bash command) touches the task input set.

  `input_paths` is the set of relative paths present in the workdir at task
  start (from `find`). A read_file path matches exactly (or as a suffix,
  e.g. an absolute workdir path); a bash command matches when it contains
  any input path as a substring — that covers `cat project/...`,
  `grep ... library/...`, `python3 -c ... task.md`, etc. Scripts the agent
  already wrote do NOT name input paths, so running them stays allowed:
  the checkpoint blocks pulling more document text into context, not
  executing existing work.
  """
  if not input_paths or not text:
    return False
  text = str(text)
  for p in input_paths:
    if p and (text == p or text.endswith("/" + p) or p in text):
      return True
  return False


# [PLE] skeleton checkpoint order (M3), injected when the checkpoint
# target does not exist. It names the target explicitly. When
# block_reads is True it tells the model reads of the input set are
# blocked until the target exists; when False (parse stage) reads stay
# open and the order is to write from what has already been read.
def skeleton_order(target, block_reads=True):
  if block_reads:
    return (
        f"SKELETON CHECKPOINT: no {target} exists and the time budget is"
        " more than half spent. Stop reading the task documents — reads of"
        " the input document set are BLOCKED until the target file exists."
        f" Write a COMPLETE first version of {target} NOW, using the"
        " templates and whatever numbers, scripts and JSON files you already"
        " have (best current values are fine — an imperfect early version"
        " earns partial credit, no file scores 0). Once the target exists on"
        " disk, reads unblock and you may keep improving it in place. Do not"
        " reply with text only: call the tools and produce the file."
    )
  return (
      f"SKELETON CHECKPOINT: no {target} exists and the time budget is"
      " more than half spent. Write a COMPLETE first version of"
      f" {target} NOW, from the numbers, scripts and JSON files you"
      " already have (best current values are fine — an imperfect early"
      " version earns partial credit, no file scores 0). Reads of the"
      " input documents stay OPEN — you may keep reading sources while"
      " you write. Do not reply with text only: call the tools and"
      " produce the file."
  )
#   DELIVERABLE <path> | <numbers> | <formula>
# A formula starting with "csv:" triggers a recomputation check:
#   csv: <formula> -> <out_col> [tol <t>]
DELIVERABLE_RE = re.compile(r"^DELIVERABLE\s+(\S+)\s*\|([^|]*)\|?(.*)$", re.M)
RECOMPUTE_RE = re.compile(
    r"csv:\s*(.+?)\s*->\s*([A-Za-z_][A-Za-z0-9_]*)\s*(?:tol\s*([0-9.]+))?\s*$"
)
CHECKED_RE = re.compile(r"^CHECKED\s+(\S+)\s*$", re.M)

# The evaluator sets OPENAI_BASE_URL and OPENAI_API_KEY for every model.
# The SDK handles quick retries; recover() handles longer backoffs. Because
# calls are non-streaming, a max-effort response can take over 15 minutes
# before any bytes arrive, so the timeout matches the egress proxy's 30-minute
# idle limit.
# [PLE wind-retry 11 Des 2026] max_retries 5 -> 2: recover() already backs
# off 5/15/30/60/120 s, and with LiteLLM num_retries now 0 the worst case
# per logical call drops from 15 upstream attempts (5 SDK x 3 LiteLLM)
# to 2.
client = openai.AsyncOpenAI(max_retries=2, timeout=1800)

PLANNER = prompts.PLANNER
WORKER = prompts.WORKER
VERIFIER = prompts.VERIFIER


def tool(name, description, optional=(), **params):
  """Builds an OpenAI function-tool definition dictionary. Params listed
  in `optional` are not required (the model may omit them)."""
  return {
      "type": "function",
      "function": {
          "name": name,
          "description": description,
          "parameters": {
              "type": "object",
              "properties": {k: {"type": v} for k, v in params.items()},
              "required": [k for k in params if k not in optional],
          },
      },
  }


TOOLS = [
    tool(
        "bash",
        "Run a bash command (120 s limit) and return its exit code and output.",
        command="string",
    ),
    tool("read_file", "Read a text file.", path="string"),
    tool(
        "write_file",
        "Create or overwrite a file; parent folders are created. At most"
        " ~50 lines (~3000 characters) per call — longer content is cut to"
        " the first chunk and the reply tells you the last lines kept; send"
        " the rest with append=true. Pass append=true to add to an"
        " existing file instead of overwriting it.",
        path="string",
        content="string",
        append="boolean",
        optional=("append",),
    ),
    # [PLE] MCP access: POST to a task MCP server URL (Streamable HTTP,
    # JSON-RPC). Only URLs listed under "MCP tools available" are allowed.
    tool(
        "http",
        "Send an HTTP request to a task MCP server URL and return status + body.",
        url="string",
        method="string",
        headers="string",
        body="string",
    ),
]
READ_ONLY = TOOLS[:2]


def clip(text):
  """Truncates `text` in the middle if it exceeds `RESULT_CHARS` characters."""
  return ctx.clip(text, RESULT_CHARS)


def marked(messages):
  """Returns the messages a model call sends (cache marks for Claude)."""
  if not CACHE_MARK:
    return messages
  out = list(messages)
  for i in {0, len(out) - 1}:
    m, content = out[i], out[i].get("content")
    if isinstance(content, str) and content:
      out[i] = {
          **m,
          "content": [{
              "type": "text",
              "text": content,
              "cache_control": {"type": "ephemeral"},
          }],
      }
    else:
      out[i] = {**m, "cache_control": {"type": "ephemeral"}}
  return out


async def run_tool(session, fn, written=None, write_state=None,
                 block_reads=False, input_paths=None):
  """Executes a single tool call in the task container and returns its output.

  `written` (a set) records every path the agent writes, so the domain
  checks know which files are deliverables. `write_state` (a dict,
  path -> {"bytes": int, "tail": str}) tracks what the chunked writer has
  landed per path, so an empty or oversized write_file call gets a precise
  resume instruction instead of a generic error.
  [PLE M3] `block_reads` (with `input_paths`, the task-start file set)
  enforces the skeleton checkpoint: reads of input documents are refused
  until output/submission.zip exists. Bash heredoc writes (`> path <<TAG`)
  are recorded in `written`, like write_file.
  """
  name = fn["name"]
  try:
    args = json.loads(fn["arguments"] or "{}")
    if not isinstance(args, dict):
      raise TypeError("not a JSON object")
    fn["arguments"] = json.dumps(args, allow_nan=False)
  except (TypeError, ValueError) as exc:
    fn["arguments"] = "{}"
    return (
        f"error: the arguments are not a JSON object ({exc}); send the call"
        " again"
    )
  try:
    if name == "bash":
      if not isinstance(args.get("command"), str) or not args["command"]:
        return (
            "error: the bash call arrived with no command; send the call"
            " again with a command string"
        )
      if block_reads and _reads_input(args["command"], input_paths):
        return (
            "error: SKELETON CHECKPOINT — this command reads the task input"
            f" document set, which is blocked until {SKELETON_TARGET}"
            " exists. Write the checkpoint target first (templates + files"
            " you already have); commands that only run your own scripts or"
            " read your own outputs are still allowed."
        )
      result = await session.exec(args["command"])
      # [PLE M3] heredoc writes are file writes: record their targets so
      # the domain checks see them.
      if written is not None and result.get("exit_code") == 0:
        for target in _heredoc_targets(args["command"]):
          written.add(target)
      return clip(f"exit code {result['exit_code']}\n{result['output']}")
    if name == "read_file":
      if block_reads and _reads_input(args.get("path"), input_paths):
        return (
            "error: SKELETON CHECKPOINT — reading the task input document"
            f" set is blocked until {SKELETON_TARGET} exists. Write the"
            " checkpoint target first; reading files you wrote yourself is"
            " still allowed."
        )
      return clip(
          (await session.read_file(args["path"])).decode("utf-8", "replace")
      )
    if name == "write_file":
      path = args.get("path")
      content = args.get("content")
      append = bool(args.get("append"))
      if not isinstance(path, str) or not path:
        return (
            "error: write_file needs a path string; send the call again"
            " with path and content"
        )
      state = (write_state or {}).get(path)
      if not isinstance(content, str) or not content:
        # Empty/missing content: the model cannot re-send the whole file
        # (that is the loop M1/M2 died in). Tell it exactly where the
        # file stands so it re-sends only the next chunk.
        if state:
          return (
              f"write FAILED (empty call): no content received for {path}."
              f" The file currently has {state['bytes']} bytes written via"
              f" write_file; it ends with:\n{state['tail']}\nRe-send ONLY"
              " the next chunk: write_file(path=" + repr(path) + ","
              " append=true, content=<at most ~50 lines, continuing after"
              " the lines above>). Do NOT re-send the whole file."
          )
        return (
            f"write FAILED (empty call): no content received for {path}."
            " No bytes recorded for this path yet. Send the first chunk:"
            " write_file(path=" + repr(path) + ", append=false,"
            " content=<at most ~50 lines>)."
        )
      head, rest = _chunk_head(content, WRITE_CHUNK_CHARS)
      size = await session.write_file(path, head, append=append)
      if written is not None:
        written.add(path)
      if write_state is not None:
        prev = write_state.get(path, {"bytes": 0, "tail": ""})
        new_tail = _tail((prev["tail"] + "\n" + head) if append and prev["tail"]
                         else head)
        write_state[path] = {"bytes": size, "tail": new_tail}
      if not rest:
        return f"wrote {len(head.encode('utf-8'))} bytes to {path} (file now {size} bytes)"
      return (
          f"wrote chunk ({len(head.encode('utf-8'))} bytes) to {path}; file"
          f" now {size} bytes. CHUNKED WRITE: only the first ~50 lines"
          " were kept; the file now ends with:\n"
          f"{_tail(head)}\nSend the NEXT chunk with append=true (at most"
          " ~50 lines, continuing after those lines), or reply with text"
          " only if the file is complete."
      )
    if name == "http":
      # [PLE] direct MCP access: POST JSON-RPC to a task MCP server URL.
      body = args.get("body") or ""
      reply = await session.http(
          args["url"],
          method=args.get("method") or "POST",
          headers=args.get("headers") or {},
          body=body.encode("utf-8") if isinstance(body, str) else bytes(body),
          timeout_sec=120,
      )
      text = reply["body"].decode("utf-8", "replace")
      return clip(f"HTTP {reply['status']}\n{text}")
    return f"error: there is no tool named {name}"
  # ValueError: content with an unpaired surrogate
  except (taskbridge.TaskError, KeyError, ValueError) as exc:
    return f"error: {type(exc).__name__}: {exc}"


async def recover(session, messages, exc, waits, until):
  """Handles a failed model call and returns whether to retry."""
  status = getattr(exc, "status_code", None)  # None: no HTTP answer
  if status == 400 and CONTEXT_FULL.search(str(exc)):
    return await shorten(session, messages)
  wait = next(waits, None)
  if wait is None or not (
      status is None or status in (408, 409, 429) or status >= 500
  ):
    return False
  left = session.time_left()
  if left is not None and left > until:
    wait = min(wait, left - until)
  await session.log(
      f"model call failed ({str(exc)[:200]}); again in {wait:.0f} s"
  )
  await asyncio.sleep(wait)
  return True


async def shorten(session, messages):
  """Truncates the older half of long tool results to `CUT_KEEP` characters."""
  long = [
      n
      for n, m in enumerate(messages)
      if m["role"] == "tool" and len(m["content"]) > 2 * CUT_KEEP
  ]
  if not long:
    return False
  cut = long[: max(1, len(long) // 2)]
  for n in cut:
    messages[n]["content"] = (
        messages[n]["content"][:CUT_KEEP]
        + "\n[... cut to save context; run the tool again if needed]"
    )
  await session.log(f"context full: cut {len(cut)} old tool results")
  return True


def conversation(system, session, prompt):
  """Creates the initial `[system, user]` message list for a role."""
  return [
      {"role": "system", "content": system.format(workdir=session.workdir)},
      {"role": "user", "content": prompt},
  ]


async def agent(session, messages, tools, until, final=False, store=None,
                run_id=None, role="agent", written=None, write_state=None,
                block_reads=False, input_paths=None, max_calls=None):
  """Runs the tool-calling loop on `messages` until the model answers.

  [PLE] Long conversations are compressed via `harness.context.compress`
  before each call; each model call's usage is recorded in the trajectory
  store when `store` is given.
  [PLE M3] `block_reads` + `input_paths` enforce the skeleton checkpoint
  (see run_tool).
  [PLE wind-retry 11 Des 2026] `max_calls` is a per-phase model-call
  budget: once spent, the phase is forced to wrap up (WRAP_UP message +
  text-only call) instead of looping forever — it never raises. Call
  counts accumulate per role on `session.agent_call_counts` so solve()
  can size the next phase from the calls already spent. A turn whose
  tool calls are ALL empty/malformed (see EMPTY_CALL_PREFIXES) counts
  toward the empty-call circuit breaker; MAX_EMPTY_CALLS in a row also
  forces wrap-up.
  """
  # head: the start of an answer cut off at the output limit
  nudges, head, waits = 0, "", iter(RETRY_WAITS)
  calls, empty_streak, budget_done = 0, 0, False
  while True:
    left = session.time_left()  # None when the task has no time limit
    wrap_up = budget_done or (left is not None and left < until)
    if wrap_up and messages[-1:] != [WRAP_UP]:  # asked once, also on a retry
      messages.append(dict(WRAP_UP))
    # A call still running when the wrap-up starts is stopped. The wrap-up call
    # itself gets at most WRAP_UP_SEC and stops at the time limit; if it takes
    # longer, the step returns head, its answer so far.
    if left is None:
      timeout = None
    elif wrap_up:
      timeout = min(WRAP_UP_SEC, left)
    else:
      timeout = left - until
    if ctx.conversation_chars(messages) > CONTEXT_BUDGET_CHARS:
      if await ctx.compress(messages, client, MODEL, CONTEXT_BUDGET_CHARS):
        await session.log("context compressed to stay in budget")
        if store is not None and run_id is not None:
          store.log_failure(run_id, "context-full", "compressed old tool results")
    started = time.monotonic()
    try:
      reply = await asyncio.wait_for(
          client.chat.completions.create(
              model=MODEL,
              messages=marked(messages),
              tools=tools,
              tool_choice="none" if wrap_up else "auto",
              reasoning_effort=EFFORT,
              max_completion_tokens=MAX_OUTPUT_TOKENS,
          ),
          timeout,
      )
    except asyncio.TimeoutError:
      if wrap_up:
        return head
      continue
    except openai.APIError as exc:
      if store is not None and run_id is not None:
        store.log_failure(run_id, "model-error", str(exc)[:300])
      if await recover(session, messages, exc, waits, until):
        continue
      raise
    waits = iter(RETRY_WAITS)
    calls += 1
    counts = getattr(session, "agent_call_counts", None)
    if counts is None:
      counts = session.agent_call_counts = {}
    counts[role] = counts.get(role, 0) + 1
    if max_calls is not None and calls >= max_calls and not budget_done:
      budget_done = True
      await session.log(
          f"call budget exhausted ({role}: {calls}/{max_calls} calls);"
          " forcing wrap-up"
      )
      if store is not None and run_id is not None:
        store.log_failure(run_id, "call-budget-exhausted",
                          f"{role}: {calls}/{max_calls} calls")
      hits = getattr(session, "call_budget_hits", None)
      if hits is None:
        hits = session.call_budget_hits = {}
      hits[role] = hits.get(role, 0) + 1
    if reply.usage:
      details = getattr(reply.usage, "prompt_tokens_details", None)
      await session.usage(
          MODEL,
          reply.usage.prompt_tokens,
          reply.usage.completion_tokens,
          getattr(details, "cached_tokens", 0) or 0,
      )
      if store is not None and run_id is not None:
        store.log_turn(
            run_id, role, kind="model-call",
            content=(reply.choices[0].message.content or "")[:500],
            tokens_in=reply.usage.prompt_tokens,
            tokens_out=reply.usage.completion_tokens,
            duration_ms=int((time.monotonic() - started) * 1000),
        )
    message, cut = (
        reply.choices[0].message,
        reply.choices[0].finish_reason == "length",
    )
    text = head + (message.content or "")
    if final and text:
      session.final_message = text
    # sent back as returned: Gemini refuses a tool call without its thought
    # signature
    turn = message.model_dump(exclude_none=True)
    if wrap_up or not message.tool_calls:
      turn.pop("tool_calls", None)  # calls made at the wrap-up are not run
      if message.content:
        # a fix round, or the request to go on after a cut-off reply, continues
        # from this answer
        messages.append(turn)
      if wrap_up or (message.content and not cut) or nudges == MAX_NUDGES:
        return text
      nudges, head = nudges + 1, text
      messages.append({
          "role": "user",
          "content": (
              "Your reply was cut off; continue where it stopped."
              if cut
              else "Continue, and finish with your answer."
          ),
      })
      continue
    nudges, head = 0, ""
    messages.append(turn)
    results = []
    for call in turn["tool_calls"]:
      await session.log(
          f"{call['function']['name']} {call['function']['arguments'][:200]}"
      )
      content = await run_tool(session, call["function"], written=written,
                               write_state=write_state,
                               block_reads=block_reads,
                               input_paths=input_paths)
      results.append(content)
      messages.append(
          {"role": "tool", "tool_call_id": call["id"], "content": content}
      )
    if results and all(
        any(r.startswith(p) for p in EMPTY_CALL_PREFIXES) for r in results
    ):
      # Every tool call this turn arrived empty/malformed (MAX_NUDGES
      # does not cover these: run_tool answers them with an error string
      # and the loop goes on forever). Three such turns in a row end the
      # phase with a forced text wrap-up.
      empty_streak += 1
      counts = getattr(session, "empty_call_counts", None)
      if counts is None:
        counts = session.empty_call_counts = {}
      counts[role] = counts.get(role, 0) + 1
      if store is not None and run_id is not None:
        store.log_failure(run_id, "empty-call",
                          f"{role}: {empty_streak}x consecutive")
      if empty_streak >= MAX_EMPTY_CALLS and not budget_done:
        budget_done = True
        await session.log(
            f"empty-call circuit breaker ({role}: {empty_streak}x in a"
            " row); forcing wrap-up"
        )
        if store is not None and run_id is not None:
          store.log_failure(run_id, "empty-call-breaker",
                            f"{role}: {empty_streak}x consecutive")
        trips = getattr(session, "empty_breaker_trips", None)
        if trips is None:
          trips = session.empty_breaker_trips = {}
        trips[role] = trips.get(role, 0) + 1
    else:
      empty_streak = 0
    if left is not None:
      messages[-1]["content"] += (
          f"\n[{int((session.time_left() - until) // 60)} minutes left for this"
          " step]"
      )


# ---------------------------------------------------------------------------
# [PLE] domain verification without a model
# ---------------------------------------------------------------------------

def parse_deliverable_lines(summary):
    """Parse the worker's DELIVERABLE lines.

    Returns (paths, recomputes) where recomputes is a list of
    (csv_path, formula, out_col, tol).
    """
    paths, recomputes = [], []
    for m in DELIVERABLE_RE.finditer(summary or ""):
      paths.append(m.group(1).strip())
      formula = (m.group(3) or "").strip()
      rm = RECOMPUTE_RE.match(formula)
      if rm:
        tol = float(rm.group(3)) if rm.group(3) else 0.01
        recomputes.append((m.group(1).strip(), rm.group(1), rm.group(2), tol))
    return paths, recomputes


def parse_checked_lines(verdict):
    """Paths the verifier says it opened (CHECKED <path> lines)."""
    return [m.group(1).strip() for m in CHECKED_RE.finditer(verdict or "")]


def verdict_is_pass(verdict):
    """True when the verdict is PASS (ignoring CHECKED lines and emphasis).

    The verifier is instructed to list CHECKED <path> lines before its
    verdict, so a real pass looks like "CHECKED ...\\nCHECKED ...\\nPASS" —
    a naive strip() misses it and the harness would send a passing run
    back for fixes.
    [PLE wind-retry 11 Des 2026] an EMPTY verdict is NOT a pass: a
    verifier that ran out of discipline and replied with nothing used to
    slip through as PASS ("", "PASS") and skip every check. Empty now
    counts as a gap (see solve()).
    """
    lines = [ln.strip() for ln in (verdict or "").splitlines()]
    lines = [ln for ln in lines if not ln.upper().startswith("CHECKED ")]
    rest = "\n".join(lines).strip("*_. \r\n\t").upper()
    return rest == "PASS"


async def domain_check(session, paths, recomputes, store=None, run_id=None):
    """Run verify_tools.py inside the task container over `paths`.

    Returns a list of gap strings (empty when everything passes). The
    checker script itself is copied into the container first.
    """
    gaps = []
    if not paths and not recomputes:
      return gaps
    here = os.path.dirname(os.path.abspath(__file__))
    checker = os.path.join(here, "harness", "verify_tools.py")
    try:
      with open(checker, "r", encoding="utf-8") as f:
        script = f.read()
    except OSError as exc:
      return [f"domain check unavailable: cannot read verify_tools.py ({exc})"]
    try:
      await session.write_file("verify_tools.py", script)
    except taskbridge.TaskError as exc:
      return [f"domain check unavailable: cannot deploy checker ({exc})"]
    if paths:
      result = await session.exec(
          "python3 verify_tools.py validate " + " ".join(paths), timeout_sec=120
      )
      try:
        report = json.loads(result["output"].split("\n", 1)[1]
                            if result["output"].startswith("exit code") else result["output"])
      except (ValueError, IndexError, KeyError):
        report = None
      if report is None:
        gaps.append(f"domain check: validate output unreadable: {result['output'][:300]}")
      else:
        for r in report.get("results", []):
          if not r.get("ok"):
            gaps.append(
                f"domain check: {r.get('path')}: {r.get('detail')}"
            )
    for csv_path, formula, out_col, tol in recomputes:
      result = await session.exec(
          f"python3 verify_tools.py recompute {csv_path}"
          f" --formula {json.dumps(formula)} --out {out_col} --tol {tol}",
          timeout_sec=120,
      )
      try:
        report = json.loads(result["output"].split("\n", 1)[1]
                            if result["output"].startswith("exit code") else result["output"])
      except (ValueError, IndexError, KeyError):
        report = None
      if report is None or not report.get("ok"):
        detail = (report or {}).get("detail", result["output"][:300])
        gaps.append(f"domain check: recompute {csv_path} ({formula} -> {out_col}): {detail}")
    for gap in gaps:
      await session.log(f"domain check gap: {gap[:500]}")
      if store is not None and run_id is not None:
        store.log_failure(run_id, "domain-check-fail", gap[:500])
    return gaps


async def _export_trajectory_summary(session, store, run_id, verdict=""):
  """[PLE wind-retry] Best-effort export of the trajectory store into the
  task workdir, so the next failure can be diagnosed from the artifact.

  The kit snapshots the task filesystem into
  ple-kit/runs/.../tasks/<id>/environment/filesystem/ (proven by run
  48698669135), while session.log lines do NOT land in trial.log — so a
  workdir file is the durable channel. Failures here must never kill
  the run.
  """
  try:
    per_role, failures = [], []
    if store is not None and run_id is not None:
      rows = store.conn.execute(
          "SELECT role, COUNT(*), COALESCE(SUM(tokens_in),0),"
          " COALESCE(SUM(tokens_out),0), COALESCE(SUM(duration_ms),0)"
          " FROM turns WHERE run_id=? GROUP BY role",
          (run_id,),
      ).fetchall()
      per_role = [
          {"role": r, "calls": c, "tokens_in": ti, "tokens_out": to,
           "duration_ms": d}
          for r, c, ti, to, d in rows
      ]
      failures = [
          {"pattern": p, "count": c, "detail": det}
          for p, c, det in store.conn.execute(
              "SELECT pattern, COUNT(*), MAX(detail) FROM failures"
              " WHERE run_id=? GROUP BY pattern",
              (run_id,),
          ).fetchall()
      ]
    summary = {
        "run_id": run_id,
        "task": str((session.task or {}).get("session") or ""),
        "model": MODEL,
        "calls_per_role": per_role,
        "agent_call_counts": getattr(session, "agent_call_counts", {}),
        "empty_call_counts": getattr(session, "empty_call_counts", {}),
        "call_budget_hits": getattr(session, "call_budget_hits", {}),
        "empty_breaker_trips": getattr(session, "empty_breaker_trips", {}),
        "failures": failures,
        "verdict": (verdict or "")[:500],
        "max_worker_calls": MAX_WORKER_CALLS,
    }
    await session.log(
        "trajectory summary: "
        + json.dumps({k: summary[k] for k in
                      ("calls_per_role", "agent_call_counts",
                       "empty_call_counts", "call_budget_hits",
                       "empty_breaker_trips", "failures")})
    )
    await session.write_file("trajectory-summary.json",
                             json.dumps(summary, indent=2))
    # Full turn-by-turn store, base64 (diagnosis needs reply text; the
    # summary above only has counts). Small runs only; skip when huge.
    if store is not None:
      with open(store.db_path, "rb") as fh:
        blob = fh.read()
      if len(blob) <= 2_000_000:
        await session.write_file(
            "trajectory-store.db.b64",
            base64.b64encode(blob).decode(),
        )
  except Exception as exc:  # noqa: BLE001 - export must never kill a run
    try:
      await session.log(f"trajectory export failed: {exc}")
    except Exception:  # noqa: BLE001 - logging the failure is best effort too
      pass


async def solve(session):
  """Executes the planner, worker, and verifier loop for `session`."""
  total = session.time_left()

  def until(share):
    return 0 if total is None else total * share

  def time_for(wrap_up):
    left = session.time_left()
    return left is None or left - wrap_up >= MIN_STEP_SEC

  store, run_id = None, None
  try:
    store = TrajectoryStore()
  except Exception as exc:  # noqa: BLE001 - memory must never kill a run
    await session.log(f"trajectory store unavailable: {exc}")
  task_id = str((session.task or {}).get("session") or "local")
  if store is not None:
    run_id = store.start_run(task_id, model=MODEL)
  written = set()
  write_state = {}  # [PLE] chunked-write progress per path (M2.5)
  # [PLE M3] snapshot the task input set (for the skeleton checkpoint's
  # read block). A find is one cheap exec; if it fails, input_paths stays
  # None and the checkpoint degrades to the order message only.
  input_paths = None
  try:
    snap = await session.exec(
        "find . -type f -not -name verify_tools.py | sed 's|^\\./||' | sort",
        timeout_sec=60,
    )
    if snap.get("exit_code") == 0 and snap.get("output"):
      input_paths = {ln.strip() for ln in snap["output"].splitlines()
                     if ln.strip()}
      await session.log(f"input set snapshot: {len(input_paths)} files")
  except Exception as exc:  # noqa: BLE001 - snapshot must never kill a run
    await session.log(f"input set snapshot failed: {exc}")
  try:
    # [PLE] connect the task's MCP servers once; the worker gets the catalog
    hub = await mcp_client.connect_all(session)
    catalog = hub.tool_catalog()

    task = session.instruction
    plan = await agent(
        session,
        conversation(PLANNER, session, task),
        READ_ONLY,
        until(1 - PLAN_SHARE),
        store=store, run_id=run_id, role="planner", written=written,
    )
    await session.log(f"plan: {plan[:1000]}")
    worker_prompt = f"{task}\n\n## Plan\n{plan}"
    if catalog:
      worker_prompt += (
          "\n\n## MCP tools available (use the http tool to POST JSON-RPC"
          " to the server URL; send initialize, then tools/list, then"
          " tools/call; reuse the Mcp-Session-Id header the server returns):\n"
          + "\n".join(catalog[:50])
      )
    # [PLE M3 retry] the WORKER prompt's skeleton line orders "stop reading
    # and write submission.zip, reads stay blocked". For a parse stage
    # (SKELETON_BLOCK_READS=0) that is wrong on both counts — the stage
    # target is produced BY reading, and no zip is ever written — so swap
    # the line for the open-reads version before the worker starts.
    worker_system = WORKER
    if not SKELETON_BLOCK_READS:
      worker_system = worker_system.replace(
          "[PLE] If you receive a SKELETON CHECKPOINT message, stop reading the task\n"
          "documents at once and write a complete submission.zip immediately — reads of\n"
          "the input documents stay blocked until the zip exists on disk.",
          "[PLE] If you receive a SKELETON CHECKPOINT message, write a complete first"
          " version of the stage target immediately from what you have already read —"
          " reads of the input documents stay OPEN for this stage, so keep reading"
          " sources while you write. Never write output/submission.zip in a parse stage.")
    work = conversation(worker_system, session, worker_prompt)
    # [PLE M3] worker phase 1 runs to the skeleton checkpoint; if the
    # checkpoint target (SKELETON_TARGET: submission.zip for the full task,
    # the stage deliverable for a split run) does not exist then, phase 2
    # runs with input reads blocked until it is produced.
    summary = await agent(session, work, TOOLS, until(SKELETON_CHECK_LEFT),
                          final=True, store=store, run_id=run_id,
                          role="worker", written=written,
                          write_state=write_state,
                          max_calls=SKELETON_CALL_TRIGGER)
    zip_exists = False
    try:
      probe = await session.exec(
          f"test -f {SKELETON_TARGET} && echo TARGET-YES || echo TARGET-NO",
          timeout_sec=60,
      )
      zip_exists = "TARGET-YES" in (probe.get("output") or "")
    except Exception as exc:  # noqa: BLE001 - assume missing, checkpoint anyway
      await session.log(f"skeleton checkpoint probe failed: {exc}")
    if zip_exists:
      await session.log(
          f"skeleton checkpoint: {SKELETON_TARGET} exists")
    else:
      await session.log(
          f"skeleton checkpoint: no {SKELETON_TARGET} — ordering"
          " skeleton-first with input reads blocked"
      )
      if store is not None and run_id is not None:
        store.log_failure(run_id, "skeleton-checkpoint",
                          f"no {SKELETON_TARGET} at checkpoint")
      work.append({"role": "user",
                   "content": skeleton_order(SKELETON_TARGET,
                                             block_reads=SKELETON_BLOCK_READS)})
    # [PLE wind-retry] phase 2 gets whatever is left of the total worker
    # budget after phase 1 (call-count trigger or time checkpoint).
    worker_calls_left = max(
        0,
        MAX_WORKER_CALLS
        - getattr(session, "agent_call_counts", {}).get("worker", 0),
    )
    summary = (
        await agent(session, work, TOOLS, until(CHECK_SHARE), final=True,
                    store=store, run_id=run_id, role="worker",
                    written=written, write_state=write_state,
                    block_reads=(not zip_exists) and SKELETON_BLOCK_READS,
                    input_paths=input_paths,
                    max_calls=worker_calls_left) or summary
    )
    verdict = ""
    for _ in range(MAX_FIX_ROUNDS):
      if not time_for(until(CHECK_SHARE / 2)):
        break
      review = (
          f"## Task\n{task}\n\n## Plan\n{plan}\n\n## The engineer's"
          f" summary\n{summary}"
      )
      verdict = await agent(
          session,
          conversation(VERIFIER, session, review),
          READ_ONLY,
          until(CHECK_SHARE / 2),
          store=store, run_id=run_id, role="verifier", written=written,
      )
      await session.log(f"verifier: {verdict[:1000]}")
      if not (verdict or "").strip():
        # [PLE wind-retry] an empty verdict names no gaps AND checks
        # nothing: it is a gap, not a pass (verdict_is_pass no longer
        # treats "" as PASS). One fix round gets a concrete prompt.
        verdict = ("verifier returned no verdict (empty reply) — no"
                   " deliverable was checked")
      # PASS alone in any letter case (Markdown emphasis and a full stop aside)
      # names no gaps — CHECKED lines before it don't count
      if verdict_is_pass(verdict) or not time_for(
          WRAP_UP_SEC
      ):
        break
      if store is not None and run_id is not None:
        store.log_failure(run_id, "verifier-gap", verdict[:500])
      work.append({
          "role": "user",
          "content": (
              "A reviewer checked your files and found these"
              f" gaps:\n{verdict}\n\nFix them, then reply with your updated"
              " summary."
          ),
      })
      summary = (
          await agent(session, work, TOOLS, WRAP_UP_SEC, final=True,
                      store=store, run_id=run_id, role="worker-fix",
                      written=written, write_state=write_state) or summary
      )
    # [PLE] domain verification without a model, on what the worker wrote
    # and what the verifier says it checked.
    deliverable_paths, recomputes = parse_deliverable_lines(summary)
    checked_paths = parse_checked_lines(verdict)
    paths = sorted(set(written) | set(deliverable_paths) | set(checked_paths))
    paths = [p for p in paths if p != "verify_tools.py"]
    for _ in range(MAX_DOMAIN_FIX_ROUNDS + 1):
      gaps = await domain_check(session, paths, recomputes,
                                store=store, run_id=run_id)
      if not gaps or not time_for(WRAP_UP_SEC):
        break
      work.append({
          "role": "user",
          "content": (
              "Automatic domain checks (no model involved) found these"
              f" problems in your deliverables:\n" + "\n".join(f"- {g}" for g in gaps) +
              "\n\nFix them, then reply with your updated summary."
          ),
      })
      summary = (
          await agent(session, work, TOOLS, WRAP_UP_SEC, final=True,
                      store=store, run_id=run_id, role="worker-domain-fix",
                      written=written, write_state=write_state) or summary
      )
      deliverable_paths, recomputes = parse_deliverable_lines(summary)
      paths = sorted(set(written) | set(deliverable_paths) | set(checked_paths))
      paths = [p for p in paths if p != "verify_tools.py"]
    if gaps:
      session.final_message = (session.final_message or summary) + (
          "\n\n[domain check: unresolved: " + "; ".join(gaps)[:500] + "]"
      )
    if store is not None and run_id is not None:
      for p in paths:
        store.log_artifact(run_id, p)
      store.end_run(run_id, "done", session.final_message or summary)
    await _export_trajectory_summary(session, store, run_id, verdict)
    return summary or session.final_message
  except Exception as exc:  # noqa: BLE001 - a harness crash still ends the task cleanly
    if store is not None and run_id is not None:
      store.log_failure(run_id, "harness-error", f"{type(exc).__name__}: {exc}"[:500])
      store.end_run(run_id, "error", session.final_message or "")
    await _export_trajectory_summary(session, store, run_id, "harness-error")
    raise


if __name__ == "__main__":
  taskbridge.run(solve)
