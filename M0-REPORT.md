# M0 REPORT — ple-recall-harness (8 Dec 2026)

**Status:** M0 local work complete. Harness fork + verify_tools + context +
memory + MCP + mini-evaluator + fixture task + LiteLLM proxy config +
GitHub Actions workflows (draft, unrun). Pushed to
`bangfadli121-arch/ple-agent-harness` (public).

**Deadline:** submit 6 Jan 2027 06:59 WIB. **Go/No-Go #1 (11 Des):** HF token.

## 1. What was built

| File | What it is |
|---|---|
| `serve.py` | Fork of kit sample `plan-verify` (Apache-2.0): planner→worker→verifier + domain-check step + context compression + trajectory store + MCP hub + `http` tool for MCP |
| `taskbridge.py`, `harness/taskbridge.py` | Kit protocol plumbing, copied verbatim (Apache-2.0) |
| `harness/verify_tools.py` | Domain verification, stdlib-only (shipped into the task container): validate CSV/XLSX/DOCX/IFC/PDF/JSON, safe-AST formula recompute, column constraints (incl. column-vs-column), unit inventory |
| `harness/context.py` | Context compression: middle-clip + model summarization of old tool results (deterministic fallback) |
| `harness/memory.py` | SQLite trajectory store (ContextCon Recall pattern): runs/turns/failures/artifacts; writeup analysis only, never fed back into another task |
| `harness/prompts.py` | Role prompts (plan-verify + PLE additions: machine-checkable DELIVERABLE lines, CHECKED lines) |
| `harness/mcp_client.py` | MCP hub: connect all task MCP servers, list tools, call |
| `eval-local/mini_eval.py` | Mini-evaluator: evaluator side of the serve protocol, no Docker (exec/read/write/http/log/usage/done/error) |
| `eval-local/grade_local.py` | Local grader: programmatic checks (incl. lightest-valid-section) + OpenAI-compatible judge client |
| `eval-local/fixtures/task-checks-01/` | Synthetic `checks` task: steel beam design (M/V/delta/stress, lightest valid section), spec.json grader |
| `eval-local/fixtures/judge-sample/` | Synthetic deliverable (NOT harness output) for judge-plumbing tests only |
| `proxy/litellm_config.yaml` | LiteLLM: `google-cloud/gemini-3.8-flash` → Coarena `gemini-3-8-flash` (local dev only) |
| `proxy/proxy_test.py`, `proxy/README.md` | Proxy test + measured results + boot notes |
| `submission.yaml` | Draft: name `ple-recall-harness`, model `google-cloud/gemini-3.8-flash` |
| `.github/workflows/kit-check.yml` | `kit check` on Actions (manual only; needs COARENA_API_KEY secret) — NOT RUN YET |
| `.github/workflows/eval-subset.yml` | `eval/run.py` on 3 `checks` tasks (manual only; hard-fails without HF_TOKEN secret) — NOT RUN YET |
| `.venv/` | Local venv (openai 3.26.1, websockets 15.0.1, litellm 1.112.3 + proxy extras). NOT committed |

## 2. Verification results (M0 task items)

### Item 1 — Harness fork + architecture
- All modules parse + import cleanly. `serve.py` helpers unit-tested
  (`verdict_is_pass` 6 assertions; `parse_deliverable_lines` /
  `parse_checked_lines` correct).
- Smoke run (mini-eval, fixture task-checks-01, Gemini 3.8 Flash via
  proxy, high effort): planner 8 calls, worker 21 calls, verifier rounds.
  The harness produced **correct engineering work**: M=54.0 kN·m, V=36.0 kN,
  stress=130.12 MPa, delta=15.70 mm, utilization=0.942, lightest valid
  section **305x102x33** — all matching independent hand calculation.
- **Caveat (honest): the smoke run never reached a confirmed `done`.**
  A runtime restart at ~14:06 UTC killed the run mid-verifier-round and
  wiped `/tmp` (workdir + trajectory DB + the mini_eval report JSON were
  lost). What survives as evidence: the grade-1.0 result below (graded
  live from the workdir before the restart) + the trajectory counts read
  during the run. The smoke test must be re-run after the Coarena reset
  (M1) to get a confirmed `done` + report JSON.

### Item 2 — Mini-evaluator (no Docker)
- Protocol implemented and exercised live: task message, exec/read/write,
  log/usage capture, done/error handling. The harness talked to it for
  ~30 min / 50+ model calls without a protocol error.
- Output is NOT `eval/run.py` export — never committed as `artifacts/`.

### Item 3 — LiteLLM proxy → Coarena
- **PASSED live** (8 Dec ~13:43 WIB): `proxy_test.py` exit 0, reply `OK`
  via `google-cloud/gemini-3.8-flash`. Usage: 5 prompt / 93 completion,
  **92 of 93 completion tokens are hidden reasoning** (99%). Direct SDK
  call earlier the same day: 5 / 65, 64 reasoning. Budgets must count
  reasoning effort.
- Boot notes: needs `litellm[proxy]` extras; the VM's `NO_PROXY` contains
  IPv6 literals (`[::1]`, `[fd8b:...]`) that break httpx URL parsing
  inside LiteLLM — the start script sanitizes NO_PROXY to
  `localhost,127.0.0.1`. The proxy config holds NO master key on purpose
  (kit secret scan).

### Item 4 — Judge (Opus 5.5 via Infinall)
- **BLOCKED as designed, not as failed:** Infinall (app.infinall.ai) has
  NO public API and NO API key in the workspace — access is browser-chat
  only. Web search only returns *different* services (InferAll,
  Infini-AI, infimal). There is no Infinall connector. So Opus 5.5
  cannot be called programmatically from the VM today.
- Judge plumbing **VERIFIED with a stand-in**: `grade_local.py --judge`
  against CrowLLM `nemotron-3-ultra-550b-a55b:free` (free tier) returned
  SCORE 1.0 + rationale, usage 837 in / 772 out. The judge model is
  always printed in the result — a local score is never mistaken for an
  official Opus 5.5 score. (Note: CrowLLM `gemini-3-flash:free` is GONE
  from the catalog — 503 "no provider serving it"; the free-Gemini route
  via CrowLLM is dead. `gemini-3-pro:free` was already gone per 7 Des.)
- What still needs fadli: check whether app.infinall.ai offers API keys
  for the Opus 5.5 account; otherwise the local judge stays a stand-in
  (documented in the writeup) and official re-scoring happens in Stage 2.

### Item 5 — Repo structure (ready to push)
- `submission.yaml` draft, `serve.py` skeleton, `LICENSE` Apache-2.0,
  README. Repo `bangfadli121-arch/ple-agent-harness` (public) created;
  M0 pushed via API (this report included). No repo created by M0
  itself; no submit; no HF download; no kit/eval command executed on
  the VM (per the execution-risk constraint).

## 3. Bugs found + fixed during M0 (all verified by tests)

1. **PASS-detection bug (serve.py, found live in the smoke run):** the
   verifier's reply was `CHECKED ...\nCHECKED ...\nPASS`, but the old
   check did a whole-string strip — it missed the PASS and sent a
   passing run back for fixes (extra worker-fix + verifier rounds).
   Fixed with `verdict_is_pass()` (strips CHECKED lines first); 6
   assertions pass.
2. **recompute skipped rows with text columns (verify_tools.py):** the
   old code required EVERY column numeric, so a `section` text column
   made it check 0 rows and still report ok. Fixed: only the formula's
   columns are required; 0 rows checked now fails. Grade went 0.875 →
   1.0 on the same deliverables.
3. **Column-vs-column constraints (verify_tools.py):** spec
   `delta_mm<=delta_limit_mm` was rejected (only number RHS allowed).
   Fixed: RHS may be a column name, resolved per row.
4. **LiteLLM boot:** missing `litellm[proxy]` extras (fastapi/uvicorn)
   + NO_PROXY IPv6 literals crashing httpx (see §2 item 3).

## 4. Cost / usage observed (smoke run, before the restart)

- Model: Coarena Gemini 3.8 Flash, high effort. Planner 8 calls
  (14.3k in / 4.8k out), worker 21 calls (561k in / 36k out),
  verifier 21 calls (163k in / 9.5k out) — **~740k input tokens for
  ONE trivial task**, mostly re-sent context. The worker took 13 calls
  before writing its first file. Lesson for M1: iterate with LOW
  reasoning effort + shorter timeouts; reserve high effort for final
  runs. Token counts here are what the proxy reported (completion
  tokens include hidden reasoning).
- **Coarena free tier EXHAUSTED during the run** (429: "Today's free
  usage is used up. It resets at 00:00 UTC"). The verifier's last
  calls failed with 429s. Free-tier budget is a real constraint: one
  high-effort dev task can eat the whole day. M1 must spread runs
  across the 3 free model routes + low effort for iteration.
- Judge stand-in (CrowLLM Nemotron free): 1 call, 837 in / 772 out.

## 5. Still blocked (needs fadli / later milestones)

- **HF_TOKEN** — Hugging Face account + accept dataset terms + read
  token via secure path. Go/No-Go #1 (11 Des). Without it: no real
  dev tasks, no `eval/run.py`, no artifacts.
- **Repo push** — done (M0 files pushed 8 Dec). Workflows exist but
  are UNRUN: `kit-check.yml` needs a `COARENA_API_KEY` repo secret;
  `eval-subset.yml` needs `HF_TOKEN` + `COARENA_API_KEY` and must NOT
  be triggered before the HF gate is satisfied.
- **Smoke re-run** — after the Coarena daily reset (00:00 UTC =
  07:00 WIB 9 Des), re-run mini-eval to get a confirmed `done` +
  report JSON + domain-check step on a live run.
- **Judge** — Opus 5.5 via Infinall needs an API key from the app
  (fadli to check) or stays a stand-in.
- **`kit check` / `eval/run.py`** — cannot run on this VM (no Docker);
  GitHub Actions only (M3), after the HF gate.

## 6. Files pushed (M0)

LICENSE, PLAN.md, README.md, M0-REPORT.md, serve.py, taskbridge.py,
submission.yaml, requirements.txt, .gitignore, harness/* (8 files),
eval-local/mini_eval.py, eval-local/grade_local.py,
eval-local/fixtures/task-checks-01/* (4 files),
eval-local/fixtures/judge-sample/* (4 files),
proxy/* (3 files), .github/workflows/* (2 files). Total 32 files.
`.venv/`, `__pycache__/`, `eval-local/runs/` excluded.
