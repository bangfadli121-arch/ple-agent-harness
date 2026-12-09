#!/usr/bin/env python3
"""Test the gemini shim end-to-end: plain chat + 2-turn tool round-trip.

Usage: python3 proxy/test_shim.py [base_url]   (default http://127.0.0.1:4001/v1)
"""
import json
import os
import sys
import urllib.request

BASE = (sys.argv[1] if len(sys.argv) > 1 else "http://127.0.0.1:4001/v1").rstrip("/")
MODEL = os.environ.get("SHIM_TEST_MODEL", "gemini-3-flash-preview")


def call(payload):
    req = urllib.request.Request(
        BASE + "/chat/completions",
        data=json.dumps(payload).encode(),
        headers={"Content-Type": "application/json"},
        method="POST",
    )
    with urllib.request.urlopen(req, timeout=300) as r:
        return json.load(r)


TOOLS = [{
    "type": "function",
    "function": {
        "name": "add_numbers",
        "description": "Add two integers.",
        "parameters": {
            "type": "object",
            "properties": {
                "a": {"type": "integer"},
                "b": {"type": "integer"},
            },
            "required": ["a", "b"],
            "additionalProperties": False,
        },
    },
}]

print("== turn 1: ask the model to call add_numbers(19, 23) ==")
msgs = [{"role": "user",
         "content": "Use the add_numbers tool to add 19 and 23. Do not answer in text."}]
r1 = call({"model": MODEL, "messages": msgs,
           "tools": TOOLS, "max_tokens": 1024, "reasoning_effort": "low"})
m1 = r1["choices"][0]["message"]
print("finish:", r1["choices"][0]["finish_reason"], "| usage:", r1["usage"])
print("message:", json.dumps(m1)[:400])
tcs = m1.get("tool_calls") or []
assert tcs, "FAIL: no tool_calls returned"
assert tcs[0]["function"]["name"] == "add_numbers", "FAIL: wrong tool"
args = json.loads(tcs[0]["function"]["arguments"])
print("tool args:", args)
assert args == {"a": 19, "b": 23}, f"FAIL: wrong args {args}"

print("== turn 2: feed the tool result back ==")
msgs.append({"role": "assistant", "content": m1.get("content"),
             "tool_calls": tcs})
msgs.append({"role": "tool", "tool_call_id": tcs[0]["id"],
             "content": json.dumps({"result": 42})})
r2 = call({"model": MODEL, "messages": msgs,
           "tools": TOOLS, "max_tokens": 1024, "reasoning_effort": "low"})
m2 = r2["choices"][0]["message"]
print("finish:", r2["choices"][0]["finish_reason"], "| usage:", r2["usage"])
print("answer:", m2.get("content"))
assert "42" in (m2.get("content") or ""), "FAIL: answer does not contain 42"
print("SHIM TOOL ROUND-TRIP: PASS")
