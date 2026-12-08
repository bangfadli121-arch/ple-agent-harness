#!/bin/bash
# Start LiteLLM proxy (low-effort config) for M1. Run from repo root.
cd "$(dirname "$0")/.."
export NO_PROXY="localhost,127.0.0.1"
export no_proxy="localhost,127.0.0.1"  # lowercase too: httpx parses both and the ambient value holds IPv6 literals ([::1]) that crash its URL parser
# Localhost-only dev proxy: litellm >=1.112 refuses to boot without a master
# key; this flag permits the unset key (no auth, loopback only, no secret).
export LITELLM_DANGEROUSLY_PERMIT_WEAK_OR_UNSET_MASTER_KEY=true
export COARENA_API_KEY="$(python3 -c "
import sys; sys.path.insert(0,'/opt/muse/skills/custom-connector-setup/bin')
from dynamic_credentials import dynamic_credential_entry
print(dynamic_credential_entry('custom.coarena','access_token')['surrogate'])" )"
export GEMINI_API_KEY="$(python3 -c "
import sys; sys.path.insert(0,'/opt/muse/skills/custom-connector-setup/bin')
from dynamic_credentials import dynamic_credential_entry
print(dynamic_credential_entry('custom.gemini','access_token')['surrogate'])" )"
export CROWLLM_API_KEY="$(python3 -c "
import sys; sys.path.insert(0,'/opt/muse/skills/custom-connector-setup/bin')
from dynamic_credentials import dynamic_credential_entry
print(dynamic_credential_entry('custom.crowllm','access_token')['surrogate'])" )"
exec .venv/bin/litellm --config proxy/litellm_config_low.yaml --port 4000
