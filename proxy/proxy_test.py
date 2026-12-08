#!/usr/bin/env python3
"""Test the LiteLLM proxy route: google-cloud/gemini-3.8-flash -> Coarena.

Sends one trivial prompt ("Reply with exactly: OK") through the proxy and
prints the reply + full usage, including the hidden reasoning-token split
(Coarena reports reasoning_tokens in completion_tokens_details).

Usage:
  COARENA_API_KEY=<key> litellm --config proxy/litellm_config.yaml --port 4000 &
  .venv/bin/python proxy/proxy_test.py [--base-url http://127.0.0.1:4000/v1]

Exit 0 when the reply is exactly "OK".
"""

import argparse
import json
import os
import sys

import openai


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--base-url", default="http://127.0.0.1:4000/v1")
    ap.add_argument("--model", default="google-cloud/gemini-3.8-flash")
    ap.add_argument("--prompt", default="Reply with exactly: OK")
    args = ap.parse_args()

    client = openai.OpenAI(
        base_url=args.base_url,
        api_key=os.environ.get("PROXY_API_KEY", "local-dev"),
        timeout=180,
    )
    reply = client.chat.completions.create(
        model=args.model,
        messages=[{"role": "user", "content": args.prompt}],
        max_tokens=512,
    )
    content = (reply.choices[0].message.content or "").strip()
    usage = reply.usage.model_dump() if reply.usage else {}
    details = usage.get("completion_tokens_details") or {}
    print(f"model: {args.model}")
    print(f"reply: {content!r}")
    print(f"usage: {json.dumps(usage)}")
    print(
        "reasoning share: "
        f"{details.get('reasoning_tokens')}/{usage.get('completion_tokens')} "
        "completion tokens are hidden reasoning"
        if details.get("reasoning_tokens") is not None else
        "reasoning split: not reported by this route"
    )
    return 0 if content == "OK" else 1


if __name__ == "__main__":
    raise SystemExit(main())
