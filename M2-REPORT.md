# M2 REPORT — ple-recall-harness (9 Dec 2026)

**Status:** M2 DONE — three wind attempts run (all grade 0.0, §1), shim DONE +
verified end-to-end, append fix implemented + tested live, M1 files pushed
to the repo. The wind wall moved (first compute script landed + ran) but
no `submission.zip` yet.

**Deadline:** submit 6 Jan 2027 06:59 WIB. **Go/No-Go #3 (26 Des):** `kit check` on Actions.

## 1. Wind re-run — three attempts, all local grade 0.0, but the wall moved

Task: `wind-diaphragm-shear` (structural, `checks`, 36 files). Deliverable:
`output/submission.zip` with exactly 5 files. Local proxy grader:
`eval-local/grade_wind_local.py` (NOT the official score).

### Attempt A — nemotron, MAX_OUTPUT_TOKENS=16384, effort medium (the M1 fix)

- Run `eval-local/runs/run-wind-m2.sh`, 9 Dec ~07:11–07:38 UTC (killed at
  26:45 elapsed by me, M1 rule: 20 min zero on-disk progress).
- **Result: grade 0.0, no `submission.zip`.** 80 turns, 1,862,183 input /
  45,975 output tokens, $0. Workdir saved at
  `eval-local/runs/wind-m2-med16k/`.
- What happened: the agent read the documents well, computed via inline
  heredocs, then fell into the exact M1 loop — `write_file run_analysis.py`
  repeated, file never landed (also empty tool calls `bash {}`,
  `write_file {}`). **Raising the output budget + effort did NOT fix the
  stall.** It only changed the channel (heredoc first, then write_file).

### Attempt B — Gemini 3 Flash via the shim (pivot, §2)

- Run `eval-local/runs/run-wind-m2-gemini.sh`, 9 Dec ~07:38–07:53 UTC
  (killed at 15:04 elapsed — quota crawl, see below).
- **Result: killed, no submission.** 17 turns, 168,303 input / 4,904
  output tokens. One small file landed (`structural_criteria.txt`).
  Workdir saved at `eval-local/runs/wind-m2-gemini-killed/`.
- What happened: Gemini was dramatically faster per call (reading +
  computing in 8 turns what took nemotron ~50), then hit the AI Studio
  free-tier wall: **429 "generate_content_free_tier_requests, limit: 20,
  model: gemini-3-flash" — 20 requests/day.** The 429 recurred every
  ~2–3 successful calls; the harness retry chain (5/15/30/60/120 s)
  burned minutes per call. **Verdict: the shim route is proven for
  smoke/short runs, but the 20 RPD cap makes it unusable for a ~70-turn
  real task.** (Same cap presumably applies to `gemini-flash-latest`;
  not re-probed — do not plan long runs on either.)

### Attempt C — nemotron, 16384 + medium + append fix (the real M2 fix)

- **Root cause found while diagnosing A:** `serve.py`'s `write_file`
  tool had NO `append` parameter (create-or-overwrite only) — while the
  protocol (`taskbridge.write_file(append=...)`, mini-eval, kit) fully
  supports append. The agent literally could not build a file
  incrementally; its only option was one giant overwrite, which it
  cannot emit in one call.
- **Fix (2 files):** `serve.py` — `tool()` accepts `optional=(...)`,
  `write_file` gains `append: boolean` (optional), `run_tool` passes
  `append=bool(args.get("append"))` through; `harness/prompts.py` WORKER
  gains the chunk rule (≤120 lines per write, create then append,
  `wc -l` after each chunk, re-send only the missing chunk, run the
  script after each chunk). Schema verified by import
  (`required: [path, content]`, append optional); other tools unchanged.
- Run `eval-local/runs/run-wind-m2-append.sh`, 9 Dec 08:01–08:43 UTC
  (killed at ~42 min, M1 rule: 19 min zero on-disk progress after the
  last file landed). First launch died at ~07:56 UTC in a **runtime
  restart** (proxy + shim + `/filesystem` wiped, run lost at ~4 min in
  reading phase); relaunched 08:01 UTC after restarting both services.
- **Result: grade 0.0, no `submission.zip` — BUT the wall moved.** 96
  turns, 3,738,185 input / 104,585 output tokens, $0. Workdir saved at
  `eval-local/runs/wind-m2-append/`:
  - `analyze.py` (6,893 bytes) **landed on attempt 3 and RAN**
    ("pier calculation works").
  - `piers.json` (13,565 bytes) produced — real computed pier
    stiffnesses (e.g. S01-P1 k=557.64 kip/in).
  - `compute_wind_loads.py` never landed (~10 whole-file attempts,
    then empty `bash {}` calls; agent's own words: "Let me try with
    proper JSON format", "Let me try a simple test").
- **Counts:** 14 `write_file` calls, 13 empty `bash {}` in the log.
  Write reliability is ~1 landed file per 3–10 attempts; each attempt
  costs a full model call (~30k input tokens at this context size).
  The agent did NOT follow the chunk/append rule — it kept attempting
  whole-file writes. The prompt rule alone does not change the model's
  behaviour; the fix needs to be structural (see §5).

### Wind verdict

Three configurations, one outcome (0.0, no zip), but the diagnosis is
now precise: **nemotron at low/medium effort cannot reliably emit long
tool-call payloads at this context size** — calls come out empty or
missing `content`, stochastically (~1 in 3–10 lands). The budget
(16384) and effort (medium) are not the binding constraint; output
tokens/call stayed ~500–900. The 20 RPD Gemini cap rules out the
stronger model for long runs. What is still untested: effort high for
nemotron, the Coarena Gemini 3.8 Flash route for a long run (M0's
high-effort run drained the $5/day budget at ~740k input tokens, so a
~3.7M-input wind run would not fit in one day either), and a structural
harness change (see §5).

## 2. AI Studio `?key=` shim — DONE, verified end-to-end

**Problem (M1-REPORT §3):** LiteLLM's `gemini` provider sends the key as
the `x-goog-api-key` header, but the `custom.gemini` credential is
registered for swap ONLY at the `?key=` query parameter → every call
failed 403 PERMISSION_DENIED.

**Fix:** `proxy/gemini_shim.py` (stdlib only, 127.0.0.1:4001) translates
OpenAI chat-completions → native `:generateContent?key=<surrogate>` (curl,
same pattern as `custom.gemini/bin/gemini_api.py`) → OpenAI-format
response. `proxy/litellm_config_low.yaml` route `dev/gemini-3-flash-preview`
now points at the shim (`openai/gemini-3-flash-preview`,
`api_base: http://127.0.0.1:4001/v1`); the broken `gemini`-provider route
is kept commented in the config for the record. The surrogate is fetched
fresh per request from `dynamic_credentials` (cached 30 min, refreshed
once on 400/401/403); the real key is never stored or logged.
`proxy/test_shim.py` is the regression test.

**Two real bugs found while verifying (both fixed in the shim):**
1. **Gemini 3 requires `thoughtSignature` on functionCall parts sent
   back in history** — without it the follow-up call fails 400
   ("Function call is missing a thought_signature"). The signature is a
   SIBLING of `functionCall` in the response part (not inside it — first
   fix attempt put it in the wrong place). The shim now carries it as an
   extra field on the OpenAI tool_call (the OpenAI SDK preserves extras
   through `model_dump` — verified empirically) plus a server-side
   id→signature cache (500 entries) as fallback if it is dropped
   (e.g. by context compression).
2. **`pkill -f <pattern>` / `ps | grep <pattern>` match the exec shell's
   own command line** (the pattern string sits in the shell's `bash -c`
   invocation) — two restarts SIGTERM'd the shell itself. Restart the
   shim only by PID from the listening port (`fuser 4001/tcp`), never by
   pattern. (Same root cause as the M1 `pkill -f serve.py` incident.)

**Verification (9 Dec ~14:15 WIB):**
- Direct shim, plain chat: "2+2" → `4`, usage reported.
- Direct shim, tool round-trip (`add_numbers(19, 23)`): tool call
  correct, tool result fed back → answer `42`. **PASS.**
- Via LiteLLM proxy (`dev/gemini-3-flash-preview`): same round-trip.
  **PASS** — LiteLLM preserves the `thoughtSignature` extra field.
- **Real harness smoke test through the shim route** (fixture
  `task-checks-01`, low effort, `MAX_OUTPUT_TOKENS=4096`):
  **outcome `done` in 67.9 s** (vs 513.2 s with nemotron in M1),
  15 calls, 53,656 input / 4,173 output tokens, local grade **1.0**
  (same values as M0/M1: 305x102x33, 130.12 MPa, 15.70 mm, utilisation
  0.942). Report `eval-local/runs/smoke-m2-shim.json`, workdir
  `/filesystem/smoke_m2_shim`.
- **Route map now:** Coarena Gemini 3.8 Flash (primary, resets 07:00 WIB
  daily), AI Studio `gemini-3-flash-preview` via shim (working fallback,
  and ~7× faster than nemotron on the smoke fixture), CrowLLM nemotron
  (free, no cap hit yet). Judge stand-in remains CrowLLM nemotron — **not
  the official Opus 5.5 judge** (Opus via Infinall has no API, browser
  chat only).

## 3. Repo push — M1 files (DONE 9 Dec ~14:12 WIB)

Pushed via `github_api.py put-file` (9 files, each verified HTTP 200 on
`raw.githubusercontent.com/.../main/<path>`):
`M1-REPORT.md`, `proxy/litellm_config_low.yaml`,
`proxy/start_low.sh`, `proxy/README.md`, `proxy/proxy_test.py`,
`proxy/gemini_shim.py`, `proxy/test_shim.py`,
`eval-local/download_task.py`, `eval-local/grade_wind_local.py`.

**Deliberate deviation from M1-REPORT §6 item 4:**
`eval-local/tasks/wind-diaphragm-shear/` (the 38-file task input dump)
was NOT pushed. It contains gated-dataset input files; pushing them to a
public repo would redistribute dataset content. Only our own code,
configs, graders and reports go to the repo. The task dir stays local
(`eval-local/tasks/`); `data/dev.parquet` and `data/tasks/` likewise
never pushed.

## 4. Token economics (standing numbers)

- Smoke fixture: 53.7k input / 4.2k output via shim-Gemini in 68 s;
  97.5k / 13.2k via nemotron in 513 s (M1). Gemini-via-shim is the
  cheapest/fastest route measured so far for small tasks — but capped at
  20 requests/day (§1B), so it cannot carry long tasks.
- Wind M1 (nemotron, 4096, low): 2.0M input / 66k output in 73 calls, $0.
- Wind M2-A (nemotron, 16384, medium): 1.86M / 46k in 80 calls, $0.
- Wind M2-B (Gemini shim, 16384, high): 168k / 4.9k in 17 calls, $0
  (killed by quota, not by tokens).
- Wind M2-C (nemotron, 16384, medium, +append fix): 3.74M / 105k in 96
  calls, $0. Output/call stayed ~500–900 tokens despite the 16384 cap —
  the cap is not the binding constraint; the model's per-call emission
  is. Input/call grows with every document read (~27k avg at the end);
  that is the dominant cost of a 36-file task.

## 5. Next steps (M2 → M3)

1. **Structural write fix (highest priority, untested):** the prompt rule
   did not change the model's behaviour. Options in order: (a) harness
   splits a large `write_file` into protocol-level chunks itself AND
   re-asks the model for the next chunk when a call arrives without
   content (server-side retry loop — the model never has to remember the
   rule); (b) effort high for nemotron on the wind task (one variable,
   cheap to test); (c) split the wind task into smaller worker steps so
   no single script is large (planner decomposes `compute.py` into
   3–4 small scripts). Do (a) or (c) before any multi-task eval — the
   current harness cannot reliably produce a real-task submission.
2. **Do NOT plan long runs on the shim Gemini route** (20 RPD cap, §1B).
   It stays the fast smoke/short-task route. Coarena Gemini 3.8 Flash
   cannot carry a ~3.7M-input wind run in one $5 day either — budget a
   run across days or keep nemotron as the long-run model.
3. Push `M2-REPORT.md` + updated `serve.py` + `harness/prompts.py` to the
   repo (this report's files).
4. Start the M3 Actions work: `kit check` workflow needs
   `COARENA_API_KEY` repo secret; `eval-subset.yml` needs `HF_TOKEN` +
   `COARENA_API_KEY` and must NOT be triggered before the HF gate is
   satisfied. (Go/No-Go #3: 26 Des.)
5. Multi-task mini-eval (5–6 tasks) only AFTER a wind `submission.zip`
   exists — per the M2 task order.
6. **Operational:** a runtime restart on 9 Dec ~07:56 UTC wiped
   `/filesystem` + killed the proxy, shim and the running wind run
   (recovered by restarting both services and relaunching; only ~4 min
   of reading phase was lost). Long runs remain exposed to this: keep
   the 10-min snapshot loop + prefer shorter runs.

## 6. Operational notes (add to M1 §5)

- **Restart the shim/proxy only by PID from the listening port**
  (`fuser 4001/tcp`, `fuser 4000/tcp`) — never `pkill -f` / `ps | grep`
  with a pattern that appears in your own shell's command line (two
  restarts SIGTERM'd the shell itself this session, same root cause as
  the M1 `pkill -f serve.py` incident).
- **Kill a run by explicit PIDs via the port:** `fuser 8766/tcp` →
  serve.py PID → parent chain (`ps -o ppid`). Killing the `sh -c`
  parent does NOT kill serve.py (own session); kill all three PIDs
  (serve, sh, mini_eval) and verify the port is free.
- **Kill rule used (M1 precedent):** kill a wind run after ~20 min of
  zero on-disk progress. Applied twice in M2 (26:45 and ~42 min).
