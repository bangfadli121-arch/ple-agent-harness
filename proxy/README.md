# proxy/ — LiteLLM routing for local dev

## What it is

`litellm_config.yaml` routes the declared model name
`google-cloud/gemini-3.8-flash` to the free Coarena endpoint
(`https://coarena.ai/api/v1`, model `gemini-3-8-flash`) — the same model,
different path. The competition docs allow this explicitly: any
OpenAI-compatible proxy serving that name works. The Stage 2 evaluator uses
Google's own proxy + evaluation key; this config is local-dev only.

## Start

```bash
# COARENA_API_KEY from the environment — locally, get the surrogate from the
# custom.coarena credential helper (never paste a real key into a file):
export COARENA_API_KEY="$(python3 -c "
import sys; sys.path.insert(0,'/opt/muse/skills/custom-connector-setup/bin')
from dynamic_credentials import dynamic_credential_entry
print(dynamic_credential_entry('custom.coarena','access_token')['surrogate'])" )"
.venv/bin/litellm --config proxy/litellm_config.yaml --port 4000
```

## Test

```bash
.venv/bin/python proxy/proxy_test.py
# expect: reply 'OK' + usage with reasoning_tokens split
```

## Measured (8 Dec 2026)

- Direct OpenAI-SDK call to Coarena (no proxy): reply `OK` in ~11 s;
  usage 5 prompt / 65 completion tokens, of which **64 are hidden
  reasoning tokens**. The model thinks hard even for a trivial prompt —
  token budgets must count reasoning effort, not visible text.
- Via this proxy (`proxy_test.py`, 8 Dec 2026 ~13:43 WIB): reply `OK`,
  exit 0, ~22 s; usage 5 prompt / **93 completion, of which 92 are hidden
  reasoning tokens** (99%). Same behaviour as direct — the proxy passes
  usage through unchanged.
- Proxy boot notes: needs `litellm[proxy]` extras (fastapi/uvicorn); the
  VM's `NO_PROXY` contains IPv6 literals (`[::1]`, `[fd8b:...]`) that break
  httpx URL parsing inside LiteLLM — the start script sanitizes NO_PROXY
  to `localhost,127.0.0.1` (egress proxy still used for coarena.ai).
