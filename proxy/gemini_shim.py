#!/usr/bin/env python3
"""Gemini `?key=` shim — M2 fix for the AI Studio proxy route.

Problem (M1-REPORT §3): LiteLLM's `gemini` provider sends the API key as
the `x-goog-api-key` header, but the `custom.gemini` credential is
registered for swap ONLY at the `?key=` query parameter — so the surrogate
reaches Google unswapped and every call fails 403 PERMISSION_DENIED.

This shim sits between LiteLLM and Google and translates:
  OpenAI chat-completions (POST /v1/chat/completions, incl. function tools)
    -> native Gemini :generateContent?key=<surrogate> (via curl, same
       pattern as custom.gemini/bin/gemini_api.py — curl, not urllib,
       because urllib breaks on this VM's proxy)
    -> OpenAI-format response (content + tool_calls + usage)

Design notes:
- Stdlib only (http.server). Listens on 127.0.0.1:4001 (env GEMINI_SHIM_PORT).
- The surrogate is fetched fresh from dynamic_credentials per request
  (cached 30 min; refreshed once and retried on 400/401/403). The real key
  is never stored, logged, or written anywhere.
- Stateless translation: the full OpenAI message list is re-translated on
  every call (the OpenAI API is stateless, so is this shim).
- Gemini requires strictly alternating user/model roles: consecutive
  same-role messages are merged; tool results become user-role
  functionResponse parts (name resolved from the preceding assistant
  message's tool_calls in the same request).
- OpenAI function schemas are sanitised for Gemini's schema subset
  (drops `additionalProperties` / `$schema`, which Gemini rejects).
- `reasoning_effort` maps to thinkingConfig.thinkingBudget:
  low=1024, medium=4096, high=8192, max=16384.
- Non-streaming only; a stream=true request gets a clear 400.

LiteLLM route (proxy/litellm_config_low.yaml):
  - model_name: dev/gemini-3-flash-preview
    litellm_params:
      model: openai/gemini-3-flash-preview
      api_base: http://127.0.0.1:4001/v1
      api_key: not-needed-locally

Usage:
  .venv/bin/python proxy/gemini_shim.py [--port 4001]
  curl -s http://127.0.0.1:4001/health
"""
import argparse
import json
import subprocess
import sys
import time
import uuid
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

sys.path.insert(0, "/opt/muse/skills/custom-connector-setup/bin")

BASE = "https://generativelanguage.googleapis.com/v1beta"
THINKING_BUDGET = {"low": 1024, "medium": 4096, "high": 8192, "max": 16384}

_surrogate = {"value": None, "at": 0.0}
# tool_call_id -> thoughtSignature fallback cache (see _to_gemini_contents).
_sig_cache = {}


def surrogate(force=False):
    """Fresh hsurr: surrogate for custom.gemini (swapped for the real key
    by the runtime only when it travels as ?key=)."""
    now = time.time()
    if not force and _surrogate["value"] and now - _surrogate["at"] < 1800:
        return _surrogate["value"]
    from dynamic_credentials import dynamic_credential_entry
    val = dynamic_credential_entry("custom.gemini", "access_token")["surrogate"]
    _surrogate["value"] = val
    _surrogate["at"] = now
    return val


def gemini_call(model, body, fresh_key=False):
    """One :generateContent call via curl (pattern copied from
    custom.gemini/bin/gemini_api.py). Returns (status, parsed_json)."""
    url = f"{BASE}/models/{model}:generateContent?key={surrogate(force=fresh_key)}"
    cmd = ["curl", "-s", "-m", "600", "-w", "\n__HTTP__:%{http_code}",
           "-H", "User-Agent: Mozilla/5.0",
           "-H", "Content-Type: application/json",
           "-X", "POST", "--data", json.dumps(body), url]
    r = subprocess.run(cmd, capture_output=True, text=True)
    out = r.stdout
    if "\n__HTTP__:" in out:
        payload, _, code = out.rpartition("\n__HTTP__:")
        status = int(code.strip())
    else:
        payload, status = out, 0
    try:
        return status, json.loads(payload)
    except json.JSONDecodeError:
        return status, {"error": {"message": f"non-JSON from Gemini: {payload[:300]}"}}


# --- OpenAI -> Gemini translation -------------------------------------------

def _clean_schema(node):
    """Strip JSON-schema keys Gemini's function-declaration subset rejects."""
    if isinstance(node, dict):
        return {k: _clean_schema(v) for k, v in node.items()
                if k not in ("additionalProperties", "$schema")}
    if isinstance(node, list):
        return [_clean_schema(v) for v in node]
    return node


def _to_gemini_contents(messages):
    """Returns (system_instruction, contents, tool_id_to_name)."""
    system_parts = []
    contents = []
    tool_names = {}

    def push(role, parts):
        if not parts:
            return
        if contents and contents[-1]["role"] == role:
            contents[-1]["parts"].extend(parts)
        else:
            contents.append({"role": role, "parts": list(parts)})

    for msg in messages:
        role = msg.get("role")
        if role == "system":
            text = msg.get("content")
            if isinstance(text, str) and text:
                system_parts.append({"text": text})
            continue
        if role == "user":
            content = msg.get("content")
            parts = []
            if isinstance(content, str) and content:
                parts.append({"text": content})
            elif isinstance(content, list):
                for p in content:
                    if isinstance(p, dict) and p.get("type") == "text":
                        parts.append({"text": p.get("text", "")})
            push("user", parts)
            continue
        if role == "assistant":
            parts = []
            content = msg.get("content")
            if isinstance(content, str) and content:
                parts.append({"text": content})
            for tc in msg.get("tool_calls") or []:
                fn = tc.get("function") or {}
                name = fn.get("name") or ""
                tool_names[tc.get("id")] = name
                try:
                    args = json.loads(fn.get("arguments") or "{}")
                except json.JSONDecodeError:
                    args = {}
                fc = {"name": name, "args": args}
                # Gemini 3 REQUIRES thoughtSignature on a functionCall sent
                # back in history (400 without it). It is a SIBLING of the
                # functionCall object in the part (not inside it). It
                # round-trips as an extra field on the OpenAI tool_call
                # (the SDK preserves extras through model_dump); the server
                # cache is the fallback if it was dropped (e.g. by context
                # compression).
                sig = tc.get("thoughtSignature") or _sig_cache.get(tc.get("id"))
                part = {"functionCall": fc}
                if sig:
                    part["thoughtSignature"] = sig
                parts.append(part)
            push("model", parts)
            continue
        if role == "tool":
            name = tool_names.get(msg.get("tool_call_id")) or "unknown_tool"
            content = msg.get("content") or ""
            try:
                result = json.loads(content) if isinstance(content, str) else content
            except json.JSONDecodeError:
                result = {"result": content}
            if not isinstance(result, dict):
                result = {"result": result}
            push("user", [{"functionResponse": {"name": name, "response": result}}])
            continue
        # unknown role: treat as user text
        content = msg.get("content")
        if isinstance(content, str) and content:
            push("user", [{"text": content}])
    system = {"parts": system_parts} if system_parts else None
    return system, contents


def _to_gemini_body(req):
    system, contents = _to_gemini_contents(req.get("messages") or [])
    body = {"contents": contents}
    if system:
        body["systemInstruction"] = system
    tools = []
    for t in req.get("tools") or []:
        fn = (t or {}).get("function") or {}
        if not fn.get("name"):
            continue
        decl = {"name": fn["name"]}
        if fn.get("description"):
            decl["description"] = fn["description"]
        if fn.get("parameters"):
            decl["parameters"] = _clean_schema(fn["parameters"])
        tools.append(decl)
    if tools:
        body["tools"] = [{"functionDeclarations": tools}]
    gen = {}
    max_tokens = req.get("max_completion_tokens") or req.get("max_tokens")
    if max_tokens:
        gen["maxOutputTokens"] = int(max_tokens)
    if req.get("temperature") is not None:
        gen["temperature"] = float(req["temperature"])
    effort = req.get("reasoning_effort")
    if effort in THINKING_BUDGET:
        gen["thinkingConfig"] = {"thinkingBudget": THINKING_BUDGET[effort]}
    if gen:
        body["generationConfig"] = gen
    return body


# --- Gemini -> OpenAI translation -------------------------------------------

_FINISH = {"STOP": "stop", "MAX_TOKENS": "length",
           "SAFETY": "content_filter", "RECITATION": "content_filter"}


def _to_openai_response(model, gemini):
    cand = (gemini.get("candidates") or [{}])[0]
    content = cand.get("content") or {}
    parts = content.get("parts") or []
    text = "".join(p.get("text", "") for p in parts if "text" in p)
    tool_calls = []
    for p in parts:
        fc = p.get("functionCall")
        if not fc:
            continue
        tc_id = "call_" + uuid.uuid4().hex[:24]
        tc = {
            "id": tc_id,
            "type": "function",
            "function": {
                "name": fc.get("name", ""),
                "arguments": json.dumps(fc.get("args") or {}),
            },
        }
        # Carry Gemini's thoughtSignature through the OpenAI tool_call so
        # the next turn can send it back (required, see _to_gemini_contents).
        # NOTE: the signature is a SIBLING of functionCall in the part.
        sig = p.get("thoughtSignature")
        if sig:
            tc["thoughtSignature"] = sig
            _sig_cache[tc_id] = sig
            while len(_sig_cache) > 500:
                _sig_cache.pop(next(iter(_sig_cache)))
        tool_calls.append(tc)
    finish = _FINISH.get(cand.get("finishReason") or "STOP", "stop")
    if tool_calls:
        finish = "tool_calls"
    usage = gemini.get("usageMetadata") or {}
    prompt = usage.get("promptTokenCount") or 0
    total = usage.get("totalTokenCount") or 0
    # candidatesTokenCount excludes thought tokens; total - prompt counts
    # them as output (same convention as Coarena's reasoning-token split).
    completion = max(total - prompt, 0) if total else (
        usage.get("candidatesTokenCount") or 0)
    return {
        "id": "chatcmpl-" + uuid.uuid4().hex[:24],
        "object": "chat.completion",
        "created": int(time.time()),
        "model": model,
        "choices": [{
            "index": 0,
            "message": {"role": "assistant", "content": text or None,
                        "tool_calls": tool_calls or None},
            "finish_reason": finish,
        }],
        "usage": {"prompt_tokens": prompt,
                  "completion_tokens": completion,
                  "total_tokens": total or prompt + completion},
    }


class Handler(BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"

    def log_message(self, fmt, *args):
        sys.stderr.write(f"[{time.strftime('%H:%M:%S')}] {fmt % args}\n")
        sys.stderr.flush()

    def _send(self, status, obj):
        data = json.dumps(obj).encode()
        self.send_response(status)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def _error(self, status, message, code="shim_error"):
        self._send(status, {"error": {"message": message, "type": code,
                                      "code": status}})

    def do_GET(self):
        if self.path in ("/health", "/v1/health"):
            self._send(200, {"status": "ok", "shim": "gemini-?key="})
        elif self.path in ("/v1/models", "/models"):
            self._send(200, {"object": "list", "data": [
                {"id": "gemini-3-flash-preview", "object": "model",
                 "owned_by": "gemini-shim"},
                {"id": "gemini-flash-latest", "object": "model",
                 "owned_by": "gemini-shim"},
            ]})
        else:
            self._error(404, f"unknown path: {self.path}", "not_found")

    def do_POST(self):
        if self.path not in ("/v1/chat/completions", "/chat/completions"):
            self._error(404, f"unknown path: {self.path}", "not_found")
            return
        try:
            length = int(self.headers.get("Content-Length") or 0)
            req = json.loads(self.rfile.read(length) or b"{}")
        except (ValueError, OSError) as exc:
            self._error(400, f"bad request body: {exc}", "bad_request")
            return
        if req.get("stream"):
            self._error(400, "gemini shim does not support streaming "
                             "(serve.py never streams)", "bad_request")
            return
        model = (req.get("model") or "gemini-3-flash-preview").replace("models/", "")
        body = _to_gemini_body(req)
        status, resp = gemini_call(model, body)
        if status in (400, 401, 403) and "API key not valid" in json.dumps(resp):
            # Surrogate may be stale: refresh once and retry.
            status, resp = gemini_call(model, body, fresh_key=True)
        if status >= 400:
            err = resp.get("error") or {}
            msg = err.get("message") or json.dumps(resp)[:600]
            self._error(status, f"Gemini {status}: {msg}",
                        "gemini_error" if status != 429 else "rate_limit")
            return
        if status == 0:
            self._error(502, "no response from generativelanguage.googleapis.com",
                        "upstream_unreachable")
            return
        try:
            self._send(200, _to_openai_response(model, resp))
        except (KeyError, TypeError, ValueError) as exc:
            self._error(502, f"could not translate Gemini response: {exc}",
                        "translate_error")


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--port", type=int,
                    default=int(__import__("os").environ.get("GEMINI_SHIM_PORT", "4001")))
    args = ap.parse_args()
    srv = ThreadingHTTPServer(("127.0.0.1", args.port), Handler)
    print(f"gemini ?key= shim listening on 127.0.0.1:{args.port}", flush=True)
    srv.serve_forever()


if __name__ == "__main__":
    main()
