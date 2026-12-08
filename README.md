# ple-recall-harness

Open-source agent harness for the Google PLE (Physical-Engineering's Last
Exam) Kaggle competition ($400.000; deadline 5 Jan 2027 23:59 UTC).
Fork of the competition kit's `plan-verify` sample (Apache-2.0) with:

- **Planner → worker → verifier** roles per task (plan-verify pattern).
- **Domain verification without a model**: after the verifier passes,
  `harness/verify_tools.py` is copied into the task container and run over
  every deliverable — format validation (CSV/XLSX/DOCX/IFC/PDF/JSON), formula
  recomputation from the worker's machine-checkable summary lines, and
  constraint checks. Failures go back to the worker for one fix round.
- **Context compression** (`harness/context.py`): long tool results are
  summarized once the conversation passes a budget (model call when a client
  is available, deterministic cut otherwise).
- **Trajectory store** (`harness/memory.py`, SQLite, ContextCon Recall
  pattern): turns, token usage, failures and deliverables per run — for
  post-hoc writeup analysis ONLY. Nothing recorded is ever fed back into
  another task's agent (each task is isolated; fair play).
- **MCP hub** (`harness/mcp_client.py`): connects the task's MCP servers
  once; the worker gets the tool catalog and an `http` tool to call them.

## Layout

```
serve.py                 WebSocket server (kit entry point)
taskbridge.py            serve-protocol plumbing (kit sample, Apache-2.0)
submission.yaml          name + model_api (google-cloud/gemini-3.8-flash)
requirements.txt         openai + websockets (pinned)
harness/                 planner/worker/verifier prompts, verify_tools,
                         context compression, trajectory store, MCP client
eval-local/              mini-evaluator (no Docker) + local grader +
                         fixtures. Output here is NEVER artifacts/.
proxy/                   LiteLLM config routing google-cloud/gemini-3.8-flash
                         to the free Coarena endpoint (local dev only)
PLAN.md                  research, feasibility, milestones M0–M5
M0-REPORT.md             what M0 built + verification results
```

## Local dev (no Docker, no HF token needed for M0)

```bash
python3 -m venv .venv && .venv/bin/pip install -r requirements.txt
# 1. start the model proxy (needs COARENA_API_KEY in env — see proxy/README)
# 2. run the smoke test against the fixture task:
.venv/bin/python eval-local/mini_eval.py --task-dir eval-local/fixtures/task-checks-01 \
  --harness-cmd "$PWD/.venv/bin/python serve.py" \
  --proxy-cmd "$PWD/.venv/bin/litellm --config $PWD/proxy/litellm_config.yaml --port 4000" \
  --report eval-local/runs/task-checks-01-smoke.json
.venv/bin/python eval-local/grade_local.py --workdir <mini-eval workdir> \
  --spec eval-local/fixtures/task-checks-01/spec.json
```

## Fair play notes

- `eval-local/` output is NOT `artifacts/` — official artifacts only come
  from `eval/run.py` (run later in GitHub Actions, M3).
- The harness never reads graders, reference answers, or its own artifacts
  at run time; each task run is isolated.
- Dev model (Coarena Gemini 3.8 Flash via a LiteLLM proxy) is the same model
  family as the declared `model_api`; the docs allow any OpenAI-compatible
  proxy serving that name. The judge for local runs is whatever
  `JUDGE_*` points at — printed in every judge result.

## Status

M0 (8 Dec 2026): harness fork + verify_tools + context + memory + MCP +
mini-evaluator + fixture task + proxy config. Still blocked: HF dataset
token (fadli), GitHub repo creation (fadli's "ya"), `kit check` /
`eval/run.py` (needs Docker — GitHub Actions, M3).
