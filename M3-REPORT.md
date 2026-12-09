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

### 1d. Deterministic briefing (DONE, verified)

`eval-local/make_brief.py` (stdlib only, 357 lines) builds `brief.md`
(178 lines, 12,275 B — in target) from `parsed_data.json` +
`panel_data.json` + `task.md`. Re-run twice, outputs byte-identical.
Spot-checks vs sources, all pass: V=115, Kd=0.85, Kzt=1.19; Cp
samples (S14-B2 az180 = 0.5773, W13-B3 az45 = −0.4143, S09-B3 az225 =
0.6081); 63 P-PANEL in the PC-S02 DXF; 16 deck codes vs CDS-B36; zone
total 39,600 sf; Ke 0.8671; q 28.75/29.37/30.31 psf. Corrections found
while building it: `panels_2024` is 63 panels (not 12 S01–S12 as the
task brief assumed); draft had zones Z41/Z43 swapped (1,200 sf is Z43,
the generator-yard notch — proven by zone rects + S-201 Note 8);
PL10x5/8 compression 113 kips (112.5, round-half-up). Detail:
`eval-local/BRIEF-REPORT.md`. Stage 2/3 work from the brief and open
originals only to spot-check a number — this stops the re-read loop
that burned most of the context in M2.5.

## 2. Tests

- `eval-local/test_m3_checkpoint.py` (NEW): 24 checks, ALL PASS —
  heredoc detection (8 cases), `_reads_input` (9 cases), `run_tool`
  heredoc recording + read blocking (7 cases, FakeSession).
- `eval-local/test_write_chunking.py` (M2.5 regression): 6/6 still pass.
- Proxy: LiteLLM restarted 9 Dec ~23:00 WIB (`proxy/start_low.sh`),
  listening on :4000 with all 3 routes (Coarena Gemini 3.8 Flash, AI
  Studio shim route, CrowLLM nemotron).

## 3. Stage-1 run (launched 9 Dec ~23:05 WIB, KILLED by VM restart, relaunched ~23:14 WIB)

- Script `eval-local/runs/run-wind-m3-s1.sh`, nemotron 16384/medium,
  timeout 1500 s, port 8767.
- **First launch killed:** the VM restarted at ~23:10 WIB (uptime 4 min
  after reboot; `/filesystem` wiped, proxy dead, run dead mid-planner
  while the model was `pip install`-ing pdfplumber/pymupdf/ezdxf).
  The M2.5 run scripts used `/filesystem/...` workdirs — that path is
  ephemeral and does not survive a restart (same failure mode as
  `wind-m1-low-killed-by-restart.log`).
- **Fix:** the run script now uses a home-based workdir
  `eval-local/runs/wind-m3-s1-workdir/` (persistent, 81 GB free on
  /home). The stage-1 instruction already forbids hardcoded
  `/filesystem/...` paths, so nothing else changes.
- **Relaunched ~23:14 WIB** with the home workdir; proxy restarted
  first (`proxy/start_low.sh`, log `proxy-m3-restart.log`, :4000 up with
  all 3 routes). Progress ~23:32 WIB: planner done, worker reading
  documents with code (ezdxf on S-201, pdfplumber on criteria/wind
  studies, python-docx on OBD) — no `scripts/` output yet.
- **KILLED ~23:33 WIB by me (design bug, not the model):** the
  skeleton checkpoint fired and ordered a `submission.zip` — but stage 1
  is parse-only and must NOT write a zip; worse, it blocked input reads
  while the parse still needed them. The checkpoint was hardcoded to
  the full-task zip. **Fix (same night):** `SKELETON_TARGET` env
  (default `output/submission.zip`); `skeleton_order(target)` builds
  the order for the target; `run_tool` block messages name the target;
  stage-1 run script exports
  `SKELETON_TARGET="scripts/parsed_data.json"`. Unit test extended
  (28 checks, ALL PASS). **Relaunched ~23:35 WIB** with the fixed
  harness, fresh home workdir. Outcome, grade, and token counts to be
  added below.

## 4. Kit check on Actions

- Workflow `.github/workflows/kit-check.yml` exists (manual dispatch,
  needs `COARENA_API_KEY` repo secret). Push 9 Dec ~23:15 WIB: 42 files
  verified (tree API, SHA match) — `M3-REPORT.md`, `serve.py` (M3),
  `harness/prompts.py` (M3), `eval-local/test_m3_checkpoint.py`,
  `eval-local/tasks/wind-stage1-parse/` (instruction + all 37 files),
  HEAD `1773097a9ae27fb95327e5d8098478d61472efb8`. Detail:
  `M3-ACTIONS.md`.
- **First kit-check run (id 48346643661, 9 Dec 23:15–23:25 WIB):
  FAILED at "Start the model proxy" — kit check itself never ran, so
  "ready to submit" is NOT proven and the M3 code is untested by this
  workflow.** Two causes, both verified from the run log:
  1. **BLOCKER — repo secret `COARENA_API_KEY` is not set**
     (`GET .../actions/secrets` = `total_count: 0`). Needed: repo
     Settings → Secrets → Actions → New repository secret, name
     `COARENA_API_KEY`, value = Coarena key 'wowo' (free tier, from
     Secure Vault). The Actions subagent did NOT set it (needs the
     credential — parent/main-agent step).
  2. **Workflow bug (fixed 9 Dec ~23:32 WIB, pushed):** LiteLLM ≥1.112
     refuses to boot without a master key
     (`UnsafeMasterKeyError`). The proxy step lacked the flag that local
     `proxy/start_low.sh` sets. Fix pushed (HTTP 200):
     `LITELLM_DANGEROUSLY_PERMIT_WEAK_OR_UNSET_MASTER_KEY: "true"` in
     the "Start the model proxy" step env. The run would have failed
     at the same step even with the secret set.
- **Next:** after the secret is set, re-dispatch kit-check (dispatch
  ulang / Re-run in Actions) and record the result. Go/No-Go #3 is
  26 Des, but the workflow should be green earlier.

## 5. Next steps

1. Stage-1 outcome → if parse JSONs land clean, build stage-2/3 task
   dirs (with `brief.md`) and run them in sequence.
2. Push M3 files + dispatch `kit check` on Actions; record the result
   (Go/No-Go #3 is 26 Dec, but the workflow should be green earlier).
3. Multi-task mini-eval only AFTER a wind `submission.zip` exists (M2
   task order, still unmet).

## 6. Operational notes

- **`/filesystem` is ephemeral — never put run workdirs there.** The VM
  restarted 9 Dec ~23:10 WIB and wiped `/filesystem` + `/tmp` + all
  running processes (proxy, stage-1 run). Home (`~`, 81 GB free)
  survives. All future run workdirs go under
  `eval-local/runs/<name>-workdir/`; proxy logs go under the repo dir,
  not `/tmp`. Long runs must be split short (M3's whole point) — a
  restart can kill any single run without warning.
- Run scripts must not contain a literal API key when retyped: the M2.5
  scripts display `OPENAI_API_KEY=<redacted>` but the files hold the
  real key. New scripts are generated with `sed` from the old file
  (key line verified byte-identical with `diff`), never retyped.
- The stage-1 instruction forbids hardcoded `/filesystem/...` paths:
  M2.5's parse script hardcoded `PROJECT_ROOT =
  Path("/filesystem/wind_m2_5")`, which breaks across runs. Stage
  instructions require relative paths from the workdir.
