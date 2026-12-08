# M1 REPORT — ple-recall-harness (8–9 Dec 2026)

**Status:** M1 core DONE. Smoke test re-run to a **confirmed `done` + grade 1.0**
(CrowLLM nemotron, low effort). Harness v1 verified end-to-end. Real dev task
`wind-diaphragm-shear`: **local grade 0.0** — no submission in 36 min
(nemotron low effort stalls on large file writes; see §4). Go/No-Go #2
PASSED on the mini-eval gate; wind is an M2 capability/cost fix.

**Deadline:** submit 6 Jan 2027 06:59 WIB. **Go/No-Go #2 (16 Des):** mini-eval
runs — **PASSED** (see §2). **Go/No-Go #3 (26 Des):** `kit check` on Actions.

## 1. What was built / changed in M1

| File | What it is |
|---|---|
| `proxy/litellm_config_low.yaml` | NEW low-effort proxy config: 3 routes (Coarena Gemini 3.8 Flash, AI Studio `gemini-3-flash-preview`, CrowLLM `nemotron-3-ultra-550b-a55b:free`). No hardcoded `reasoning_effort` — it flows from the caller's `reasoning_effort` param |
| `proxy/start_low.sh` | NEW start script: sanitizes `NO_PROXY`/`no_proxy` (ambient values hold IPv6 literals `[::1]` that crash httpx's URL parser), sets `LITELLM_DANGEROUSLY_PERMIT_WEAK_OR_UNSET_MASTER_KEY=true` (localhost-only, no secret), exports `COARENA_API_KEY` / `GEMINI_API_KEY` / `CROWLLM_API_KEY` surrogates **before** `exec` |
| `data/dev.parquet` | REAL dev split downloaded from HF (144,850 bytes): 29 tasks — 12 `checks`, 14 `rubric`, 3 `checks-judge`. Columns: task_id, title, summary, domain, split, grading, llm_judge, rubric_criteria, agent_timeout_min (all 360), cpus, memory_mb, workdir, deliverables, final_message, mcp_servers, input_files (path/format/bytes only — NO file contents), instruction, harbor_path |
| `eval-local/download_task.py` | NEW: downloads ONLY `instruction.md` + `environment/filesystem/**` (files the agent receives). NEVER touches `tasks/<id>/tests/` (the grader — fair play) |
| `data/tasks/wind-diaphragm-shear/` | First REAL dev task downloaded: `wind-diaphragm-shear` (structural, `checks`, 36 files, 3.5 MB — DXF, IFC, PDF criteria, XLSX, CSV wind, templates). Deliverable: `output/submission.zip` with exactly 5 files; official score = 0.4·p + 0.6·[h=1]·O over 36 constraint families (22 hard); register graded; precision < 0.60 = void |
| `eval-local/tasks/wind-diaphragm-shear/` | Mini-eval task dir (38 files: `instruction.txt` + `files/` with library/, output/, project/, templates/, task.md) |
| `eval-local/grade_wind_local.py` | NEW local proxy grader for the wind task (package completeness, parseability, sheet/column structure, Cost arithmetic, register citations vs corpus, precision ≥ 0.60). Labelled clearly "LOCAL proxy only — NOT the official score" (official grader never read) |
| `.venv` additions | pyarrow 26.0.1, pandas 3.1.2, openpyxl 3.1.5, ezdxf 1.4.5, pypdf 7.3.1 |

## 2. Smoke test — confirmed `done` (M0's open item, now closed)

Fixture `task-checks-01`, low effort, `MAX_OUTPUT_TOKENS=4096`.

### Run 1 — Coarena (Gemini 3.8 Flash), killed by quota
- Worker phase COMPLETED (deliverables `output/beam_design.md` +
  `output/results.csv` written, values correct), then the run stuck retrying
  **429 "Today's free usage is used up. It resets at 00:00 UTC, in 8 h 20 min.
  A smaller max_tokens may still [work]"** in the verifier phase.
- Lesson: the M0 high-effort run (~740k input tokens) drained the $5/day
  budget; `max_tokens=4096` passed early in the run but the remaining
  allowance ran out mid-run. Small `max_tokens` is a *delay*, not a fix,
  once the budget is truly empty. Run killed by PID; workdir kept.

### Run 2 — CrowLLM `nemotron-3-ultra-550b-a55b:free`, DONE
- **Outcome: `done`, duration 513.2 s (8.6 min), verifier: PASS.**
- **Grade (local `grade_local.py`, spec fixture): 1.0** — same as M0.
- Engineering values identical to M0 and to independent hand calculation:
  M=54.0 kN·m, V=36.0 kN, stress=130.1 MPa, δ=15.70 mm, δ_limit=16.67 mm,
  utilisation=0.942, lightest passing section **305x102x33** (32.8 kg/m).
- **Usage: 97,497 input / 13,198 output tokens, 19 model calls, 0 failures.**
  Cost $0 (CrowLLM free tier). Compare M0 (Coarena, high effort): ~740k
  input tokens for the same trivial task — low effort is ~7× cheaper.
- Trajectory saved: `eval-local/runs/smoke-m1-low/trajectories.db`,
  report `eval-local/runs/smoke-m1-low.json`, log
  `eval-local/runs/smoke-m1-low.log`.
- **Harness v1 verified end-to-end by this run:** planner → worker →
  verifier PASS; `verify_tools.py validate` ran inside the workdir;
  SQLite trajectory store written; context compression active (input
  tokens per call stayed ~2–10k despite 19 calls — no runaway growth).

## 3. Quota probes — 3 free routes, empirical (8 Dec ~22:20–23:00 WIB)

| Route | Probe | Result |
|---|---|---|
| Coarena via proxy, Gemini 3.8 Flash, low, max_tokens=512 | "OK" | **WORKS** — 5 in / 1 out / 0 reasoning, 9.6 s. Low effort proven through the proxy (M0 high: 5/93, 92 reasoning) |
| Coarena via proxy, max_tokens=32000 / 4096 (harness default / run) | real run | **429 once daily budget drained** (see §2 run 1). Small max_tokens passes while any allowance remains; not a cure for an empty budget |
| AI Studio direct, `gemini-flash-latest` | 2× | **503 UNAVAILABLE** ("high demand", transient per Google) |
| AI Studio direct, `gemini-3-flash-preview` | "OK" | **WORKS** — 5 prompt / 1 candidate / 42 thought tokens, 3.7 s |
| AI Studio via proxy (`gemini` provider) | "OK" | **BROKEN — 403 PERMISSION_DENIED** (diagnosed, see below) |
| CrowLLM direct, `gemini-3-flash:free` | catalogue | **GONE** (confirmed — no longer listed) |
| CrowLLM direct, `glm-5.3-flash:free` | "OK" | **503 unserved** |
| CrowLLM direct, `nemotron-3-ultra-550b-a55b:free` | "OK" | **WORKS** — 21 in / 26 out, 5.3 s |
| CrowLLM via proxy, nemotron, low, max_tokens=512 | "OK" | **WORKS** — 21 in / 23 out, 8.6 s |

**AI Studio via proxy — root cause (diagnosed, not guessed).** Two bugs, both
fixed in code, but the route still fails:
1. `start_low.sh` appended the `GEMINI_API_KEY` export *after* the `exec`
   line — dead code. Fixed (export moved before `exec`); next error then
   surfaced, proving the key now reaches the proxy.
2. LiteLLM's `gemini` provider sends the key as the **`x-goog-api-key`
   header**. The `custom.gemini` credential is registered for swap ONLY at
   the **`?key=` query parameter** placement (per the connector doc: header
   use returns 400 API_KEY_INVALID). The surrogate therefore reaches Google
   unswapped → **403 PERMISSION_DENIED** on `generativelanguage.googleapis.com`.
   The native `:generateContent` + `?key=` path (gemini_api.py) works, so
   this is a proxy-integration limitation, not a dead key. **Workaround for
   M2:** a tiny local shim that translates OpenAI-format calls to native
   `:generateContent?key=<surrogate>`, or point serve.py at a direct
   Gemini client instead of the proxy for that route. NOT blocking M1:
   Coarena (while budget remains) + CrowLLM nemotron cover the smoke +
   wind runs.

**Standing route map for M2 runs:** primary Coarena Gemini 3.8 Flash
(resets 07:00 WIB daily; keep `MAX_OUTPUT_TOKENS` ≤ 4096 and effort low);
fallback CrowLLM nemotron (free, no known daily cap hit yet — 19 calls /
110k tokens in one run, no 429); AI Studio direct only (proxy route broken
until the shim exists). Judge stand-in remains CrowLLM nemotron — **write
clearly in any report that this is a stand-in, not the official Opus 5.5
judge** (Opus via Infinall has no API, browser chat only).

## 4. Real dev task — `wind-diaphragm-shear` (mini-eval)

- **Run 1 (8 Dec ~23:12 WIB): KILLED BY RUNTIME RESTART at ~23:05 WIB
  (~45 min in).** The agent was still reading documents (pip-installing
  PDF tooling). `/filesystem/` was wiped entirely by the restart —
  workdir + `trajectories.db` lost. Only the 44-line log survived
  (`eval-local/runs/wind-m1-low-killed-by-restart.log`). **Lesson:
  `/filesystem` is NOT persistent; snapshot any long run's workdir into
  the workspace while it runs.**
- **Run 2 (re-run, 8 Dec ~23:10–23:47 WIB): KILLED BY ME at 36:14 elapsed
  after 20 min of zero on-disk progress.** Model
  `crowd/nemotron-3-ultra-550b-a55b:free`, low effort,
  `MAX_OUTPUT_TOKENS=4096`, `--agent-timeout-sec 3600`, port 8766,
  `--keep-workdir /filesystem/final_batch4__structural_task5_wind_diaphragm_shear__blind`.
  Workdir snapshotted every 10 min into the workspace (snapshot loop
  `eval-local/runs/snapshot-wind.sh`); final copy at
  `eval-local/runs/wind-m1-low/` (3.6 MB, incl. `trajectories.db`).
- **Result: local grade 0.0 — no `output/submission.zip` produced.**
  (`grade_wind_local.py`: "submission.zip exists: missing or empty".
  LOCAL proxy only, not the official score.)
- **What the agent did:** read the document set systematically and well
  (criteria PDF, wind/topographic studies, joist/deck catalogues, survey +
  roof-scan PDFs, S-201/PC-S02 drawings via ezdxf, templates), installed
  PDF tooling itself (`pymupdf`, `pdfplumber`, `python-docx`, `ezdxf`),
  then spent the last ~20 min rewriting the same `compute.py` in a loop.
  **On-disk evidence: `compute.py` stayed a 220-byte stub
  (`import numpy/pandas/json` + `print("Hello")`) despite ~15 write
  attempts** — the full file content never landed. The log also shows
  empty tool calls (`bash {}`, `write_file {}`) and a `write_file test.txt`
  ("test") in the same period.
- **Usage (trajectories.db, run `mini-1796746117`): 73 model calls,
  2,008,782 input / 66,279 output tokens, 0 model-call failures, $0.**
  Average ~27.5k input tokens per call — the context is re-sent every
  call and grows with every document read. That is the dominant cost of
  a 36-file task, and it dwarfs the fixture (97k input total).
- **Diagnosis (empirical, not certain):** at low effort +
  `MAX_OUTPUT_TOKENS=4096`, nemotron cannot land the large file writes
  this task needs — long tool-call payloads (thinking + file content)
  appear to truncate or come out malformed/empty, and the agent retries
  the same write instead of switching strategy (e.g. small appends).
  Average output was only ~908 tokens/call, so the cap is not the whole
  story; the huge per-call input context (~27k) at low effort likely
  also degrades tool-call reliability. **M2 fix to test: raise
  `MAX_OUTPUT_TOKENS` to 16384 and/or effort to medium for real tasks,
  and/or split the write into small appends; re-run wind before any
  multi-task eval.**
- **Go/No-Go #2 is still PASSED:** the gate is "mini-eval runs" — it does
  (smoke `done` + 1.0, §2). The wind result is a capability/cost finding
  for M2, not a harness-protocol failure: no protocol errors, no crashes,
  trajectory fully recorded.

## 5. Operational notes (do not repeat M0's mistakes)

- **`/filesystem` is NOT persistent across runtime restarts** (proven
  8 Dec ~23:05 WIB: the whole mount vanished, taking the wind run's
  workdir + trajectories.db). For any run longer than ~15 min, snapshot
  the workdir into the workspace on a timer
  (`eval-local/runs/snapshot-wind.sh` pattern) — never trust a path
  outside `~/workspace` to survive.
- **Kill processes by explicit PID, never `pkill -f <pattern>`.** A
  `pkill -f "serve.py"` matched the exec shell's own command line and
  SIGTERM'd the shell itself (exit 143, kill command unconfirmed). Check
  `ps` first; `kill <pid>` only.
- **Proxy boot takes ~90–120 s** to listen on :4000 (litellm 1.112.3).
  Verify with `ss -ltn | grep 4000` before probing.
- **HF token health check = `hf_api.py file` (expect 302).** `/whoami`
  always 401 even with a valid token (red herring); dataset metadata is
  200 without auth. Use connector `custom.huggingface2` only
  (`custom.huggingface` holds a wrong value).
- **Do NOT run kit/eval commands on the VM** (no Docker/uv). Local eval
  only via `mini_eval.py`; `kit check` stays on GitHub Actions (M3).

## 6. What still blocks / next steps (M2)

1. **Wind re-run with fixed output budget** — re-run wind with
   `MAX_OUTPUT_TOKENS=16384` (and/or effort medium) before any multi-task
   eval. If the agent still cannot land `compute.py`, split writes into
   small appends or switch the worker to bash-heredoc writes. Success
   criterion: a `submission.zip` exists and the local proxy grade is > 0.
2. **AI Studio proxy route** — needs the `?key=` shim (or a direct Gemini
   client path in serve.py) before it can be a real fallback.
3. **Token economics** — the fixture took 97k input tokens at low effort;
   the wind task will take several × that. Before any multi-task eval,
   measure per-task token cost and confirm CrowLLM's free-tier rate/day
   limits empirically (no cap hit yet in ~110k tokens / 19 calls).
4. **Push M1 files to the repo** (`github_api.py put-file` per file, then
   `git fetch origin && git reset --hard origin/main`): `proxy/`,
   `eval-local/download_task.py`, `eval-local/grade_wind_local.py`,
   `eval-local/tasks/wind-diaphragm-shear/` (task dir, not the 36-file
   source dump), `M1-REPORT.md`. Do NOT push `data/dev.parquet` /
   `data/tasks/` (dataset files) or `.venv/`.
5. **Go/No-Go #2 (16 Des): PASSED** — mini-eval runs end-to-end with a
   measured score (smoke `done` + 1.0). The wind 0.0 is a documented M2
   fix (output budget), not a gate failure.
