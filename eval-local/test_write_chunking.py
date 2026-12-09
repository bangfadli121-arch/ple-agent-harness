#!/usr/bin/env python3
"""Regression test for the M2.5 server-side write chunking in serve.py.

Covers: oversized content is cut to the first chunk (line boundary) with a
resume ack naming the tail; an empty call gets a precise resume instruction
(path + bytes + tail); a small write lands whole; append continues the
state. Run: .venv/bin/python eval-local/test_write_chunking.py
"""
import asyncio
import os
import sys

os.environ.setdefault("MODEL_NAME", "test/dummy")
os.environ.setdefault("OPENAI_API_KEY", "test-dummy-key")
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import serve  # noqa: E402


class FakeSession:
    """Minimal stand-in for a taskbridge session (in-memory files)."""

    def __init__(self):
        self.files = {}

    async def write_file(self, path, data, append=False):
        if isinstance(data, str):
            data = data.encode()
        old = self.files.get(path, b"") if append else b""
        self.files[path] = old + data
        return len(self.files[path])

    async def exec(self, command):
        return {"exit_code": 0, "output": ""}

    async def read_file(self, path):
        return self.files[path]


def call(name, **args):
    import json
    return {"name": name, "arguments": json.dumps(args)}


async def main():
    session, written, state = FakeSession(), set(), {}
    big = "\n".join(f"line {i} # {'x' * 40}" for i in range(200)) + "\n"
    assert len(big) > serve.WRITE_CHUNK_CHARS, "fixture must exceed the chunk cap"

    # 1. Oversized write: only the first chunk lands, ack names the tail.
    r1 = await serve.run_tool(session, call("write_file", path="a.py",
                                            content=big), written, state)
    assert "CHUNKED WRITE" in r1, r1
    assert "line 0" not in r1.split("ends with:")[-1], r1  # tail is near the cut
    assert state["a.py"]["bytes"] == len(session.files["a.py"])
    assert 0 < state["a.py"]["bytes"] <= serve.WRITE_CHUNK_CHARS
    assert session.files["a.py"].endswith(b"\n"), "chunk cut must be at a line boundary"
    assert "a.py" in written

    # 2. Empty call: precise resume instruction with path + bytes + tail.
    r2 = await serve.run_tool(session, call("write_file", path="a.py"),
                              written, state)
    assert "empty call" in r2 and "a.py" in r2, r2
    assert str(state["a.py"]["bytes"]) in r2, r2
    assert state["a.py"]["tail"] in r2, r2
    assert "Do NOT re-send the whole file" in r2, r2

    # 3. Append continuation: file grows, tail advances.
    chunk2 = "\n".join(f"more {i}" for i in range(30)) + "\n"
    r3 = await serve.run_tool(session, call("write_file", path="a.py",
                                            content=chunk2, append=True),
                              written, state)
    assert "CHUNKED WRITE" not in r3 and "wrote" in r3, r3
    assert session.files["a.py"].endswith(b"more 29\n"), r3
    assert "more 29" in state["a.py"]["tail"], r3

    # 4. Small write lands whole in one call.
    r4 = await serve.run_tool(session, call("write_file", path="b.txt",
                                            content="hello\nworld\n"),
                              written, state)
    assert r4.startswith("wrote 12 bytes"), r4
    assert session.files["b.txt"] == b"hello\nworld\n"

    # 5. Empty bash call gets a specific error (not a bare KeyError).
    r5 = await serve.run_tool(session, call("bash"), written, state)
    assert "no command" in r5, r5

    # 6. Empty write to a fresh path: first-chunk instruction.
    r6 = await serve.run_tool(session, call("write_file", path="c.py"),
                              written, state)
    assert "No bytes recorded" in r6 and "first chunk" in r6, r6

    print("test_write_chunking: 6/6 checks passed")


if __name__ == "__main__":
    asyncio.run(main())
