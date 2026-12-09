# M3 REPORT — ple-recall-harness (9–10 Dec 2026, in progress)

**Status:** M3 IN PROGRESS — harness changes done + unit-tested, stage-1 split
run launched, brief in progress, kit-check dispatch pending.
**Deadline:** submit 6 Jan 2027 06:59 WIB. **Go/No-Go #3 (26 Des):** `kit check` on Actions.

## 1. What M3 changes vs M2.5

M2.5 proved the binding constraint is no longer the write channel: four
wind runs, four 0.0s, no `submission.zip`. The model loses role discipline
at ~5M input tokens / ~150 calls (empty planner, verifier acting as
worker, worker computing inline and never assembling deliverables). M3
changes the structure, not the knobs (same model: CrowLLM nemotron,
16384, medium).

### 1a. Split runs, files as the interface (highest value)

The wind task is split into three short runs, each small-context (smoke
runs at 19–42 calls are where nemotron is reliable):

| Stage | Goal | Inputs | Outputs | Timeout |
|---|---|---|---|---|
| 1 parse | turn the 36 input files into JSON | wind task files | `scripts/01_parse_inputs.py`, `scripts/parsed_data.json`, `panel_data.json` | 1500 s |
| 2 compute | wind/piers/chords/drift/cost from the parse JSONs | wind files + `brief.md` + stage-1 JSONs | intermediate JSONs (`wind_results.json`, `piers.json`, ...) | 1800 s |
| 3 assemble | build the 5 deliverables + zip from stage-2 JSONs | wind files + `brief.md` + stage-1/2 outputs + `templates/` | `output/submission.zip` (exactly 5 files) | 1800 s |

Stage 1 task dir: `eval-local/tasks/wind-stage1-parse/` (instruction +
copy of the wind files, 3.5 MB). Run script:
`eval-local/runs/run-wind-m3-s1.sh` (port 8767, workdir
`/filesystem/wind_m3_s1`, API-key line byte-identical to the M2.5 script
— copied with sed, never retyped).

### 1b. Harness-enforced skeleton checkpoint (serve.py, M3)

Prompt-only "skeleton early" did not bind in M2.5, so it is now enforced:
- The worker phase is split: phase 1 wraps up when 40% of the time is
  left (`SKELETON_CHECK_LEFT = 0.40`).
- If `output/submission.zip` does not exist then, the harness injects
  `SKELETON_ORDER` (write a complete skeleton zip NOW from templates +
  files already produced) and phase 2 runs with input reads blocked.
- Read blocking: `solve()` snapshots the task input set with one `find`
  at task start; `run_tool` refuses `read_file` and bash commands that
  touch an input path while `block_reads` is on. Running the agent's own
  scripts and reading its own outputs stays allowed (they do not name
  input paths).
- New `WORKER` prompt line: on a SKELETON CHECKPOINT message, stop
  reading task documents and write the zip immediately.

### 1c. Bash-heredoc write tracking (serve.py, M3)

`run_tool` now records `> path <<TAG` / `>> path <<TAG` targets in
`written`, so the domain check sees bash-written files. M2.5's run wrote
its scripts/JSONs via heredoc and the harness was blind to them (only
`ve1_verify.py` reached the domain check). Bare `> path`, `python3 -
<<'PY'`, and `2>err.log` are correctly NOT counted.

### 1d. Deterministic briefing (in progress, subagent)

`eval-local/make_brief.py` (stdlib only) builds `brief.md` (~150–250
lines) from `parsed_data.json` + `panel_data.json` + `task.md`: wind
parameters, as-built geometry (63 panels vs 12 in the 2024 schedule),
deck/chord/collector catalogues, governing vs superseded docs, criteria
procedure + VE-1, and the 5-deliverable spec. Key numbers spot-checked
against source files (V=115, Kd=0.85, Kzt=1.19; Cp samples; panel
count). Stage 2/3 work from the brief and open originals only to
spot-check a number — this stops the re-read loop that burned most of
the context in M2.5.

## 2. Tests

- `eval-local/test_m3_checkpoint.py` (NEW): 24 checks, ALL PASS —
  heredoc detection (8 cases), `_reads_input` (9 cases), `run_tool`
  heredoc recording + read blocking (7 cases, FakeSession).
- `eval-local/test_write_chunking.py` (M2.5 regression): 6/6 still pass.
- Proxy: LiteLLM restarted 9 Dec ~23:00 WIB (`proxy/start_low.sh`),
  listening on :4000 with all 3 routes (Coarena Gemini 3.8 Flash, AI
  Studio shim route, CrowLLM nemotron).

## 3. Stage-1 run (launched 9 Dec ~23:05 WIB)

- Script `eval-local/runs/run-wind-m3-s1.sh`, nemotron 16384/medium,
  timeout 1500 s, port 8767, workdir `/filesystem/wind_m3_s1`.
- Early log: planner inspecting files (find project/library/templates,
  pdfplumber checks on the criteria PDF). Run in progress at report
  time — outcome, grade, and token counts to be added below.

## 4. Kit check on Actions (pending)

- Workflow `.github/workflows/kit-check.yml` exists (manual dispatch,
  needs `COARENA_API_KEY` repo secret). M2.5 §5.3 push list + M3 files
  to push before dispatch: `M2-REPORT.md`, `M2.5-REPORT.md`,
  `M3-REPORT.md`, `serve.py`, `harness/prompts.py`,
  `eval-local/test_write_chunking.py`, `eval-local/test_m3_checkpoint.py`,
  `eval-local/tasks/wind-stage1-parse/` (instruction + files).
- NEVER push: `eval-local/runs/run-*.sh` (carry the proxy
  `OPENAI_API_KEY` inline), run logs, workdirs, `trajectories.db`.

## 5. Next steps

1. Stage-1 outcome → if parse JSONs land clean, build stage-2/3 task
   dirs (with `brief.md`) and run them in sequence.
2. Push M3 files + dispatch `kit check` on Actions; record the result
   (Go/No-Go #3 is 26 Dec, but the workflow should be green earlier).
3. Multi-task mini-eval only AFTER a wind `submission.zip` exists (M2
   task order, still unmet).

## 6. Operational notes

- Run scripts must not contain a literal API key when retyped: the M2.5
  scripts display `OPENAI_API_KEY=<redacted>` but the files hold the
  real key. New scripts are generated with `sed` from the old file
  (key line verified byte-identical with `diff`), never retyped.
- The stage-1 instruction forbids hardcoded `/filesystem/...` paths:
  M2.5's parse script hardcoded `PROJECT_ROOT =
  Path("/filesystem/wind_m2_5")`, which breaks across runs. Stage
  instructions require relative paths from the workdir.
