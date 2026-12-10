#!/usr/bin/env python3
"""Regression test for the M3 harness changes in serve.py.

Covers:
  - _heredoc_targets: `> path <<TAG` / `>> path <<TAG` are file writes;
    `python3 - <<'PY'` writes nothing; `2>err.log` is not a heredoc.
  - _reads_input: input-set paths match exactly / as suffix / as a
    substring of a bash command; own files do not match.
  - run_tool: a successful heredoc bash call records its target in
    `written` (so the domain checks see bash-written files); a failed
    one does not. With block_reads on, read_file / bash touching the
    input set are refused; own scripts and outputs stay allowed.

Run: .venv/bin/python eval-local/test_m3_checkpoint.py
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

    def __init__(self, exit_code=0):
        self.files = {}
        self.exit_code = exit_code
        self.exec_calls = []

    async def write_file(self, path, data, append=False):
        if isinstance(data, str):
            data = data.encode()
        old = self.files.get(path, b"") if append else b""
        self.files[path] = old + data
        return len(self.files[path])

    async def exec(self, command, timeout_sec=None):
        self.exec_calls.append(command)
        return {"exit_code": self.exit_code, "output": ""}

    async def read_file(self, path):
        return self.files[path]

    async def http(self, url, method="POST", headers=None, body=b"",
                   timeout_sec=120):
        return {"status": 501, "body": b""}


def call(name, **args):
    import json
    return {"name": name, "arguments": json.dumps(args)}


def check(name, got, want):
    status = "PASS" if got == want else "FAIL"
    print(f"[{status}] {name}: got {got!r}, want {want!r}")
    return got == want


def main():
    ok = True
    # --- _heredoc_targets ---
    ok &= check("heredoc write",
                serve._heredoc_targets("cat > scripts/a.py <<'PY'\nprint(1)\nPY"),
                ["scripts/a.py"])
    ok &= check("heredoc append",
                serve._heredoc_targets("cat >> output/notes.txt <<EOF\nx\nEOF"),
                ["output/notes.txt"])
    ok &= check("heredoc double-quoted tag",
                serve._heredoc_targets('cat > /tmp/x.txt << "EOF"\nhi\nEOF'),
                ["/tmp/x.txt"])
    ok &= check("stdin heredoc writes nothing",
                serve._heredoc_targets("python3 - <<'PY'\nprint(1)\nPY"), [])
    ok &= check("stderr redirect is not a heredoc",
                serve._heredoc_targets("python3 x.py 2>err.log"), [])
    ok &= check("plain redirect is not a heredoc",
                serve._heredoc_targets("echo hi > out.txt"), [])
    ok &= check("two heredocs in one command",
                serve._heredoc_targets(
                    "cat > a.py <<'PY'\n1\nPY\ncat > b.json <<'JSON'\n{}\nJSON"),
                ["a.py", "b.json"])
    ok &= check("heredoc after && chain",
                serve._heredoc_targets("mkdir -p scripts && cat > scripts/c.py <<'PY'\npass\nPY"),
                ["scripts/c.py"])
    # --- _reads_input ---
    inputs = {"task.md", "project/10_drawings/a.dxf", "library/README.txt",
              "templates/lateral_schedule_template.xlsx"}
    ok &= check("exact path", serve._reads_input("task.md", inputs), True)
    ok &= check("absolute path suffix",
                serve._reads_input("/filesystem/wind_x/task.md", inputs), True)
    ok &= check("bash cat of input",
                serve._reads_input("cat project/10_drawings/a.dxf | head", inputs),
                True)
    ok &= check("bash grep of input",
                serve._reads_input("grep -r V library/README.txt", inputs), True)
    ok &= check("own script not input",
                serve._reads_input("python3 scripts/01_parse_inputs.py", inputs),
                False)
    ok &= check("own json not input",
                serve._reads_input("scripts/parsed_data.json", inputs), False)
    ok &= check("empty input set", serve._reads_input("task.md", set()), False)
    ok &= check("None input set", serve._reads_input("task.md", None), False)
    ok &= check("unrelated path",
                serve._reads_input("output/submission.zip", inputs), False)
    # --- run_tool: heredoc tracking + read block ---
    written = set()
    session = FakeSession(exit_code=0)
    out = asyncio.run(serve.run_tool(
        session, call("bash", command="cat > scripts/a.py <<'PY'\nprint(1)\nPY"),
        written=written))
    ok &= check("heredoc bash ok", "exit code 0" in out, True)
    ok &= check("heredoc target recorded", written, {"scripts/a.py"})

    written2 = set()
    session2 = FakeSession(exit_code=1)
    asyncio.run(serve.run_tool(
        session2, call("bash", command="cat > scripts/b.py <<'PY'\nbad(\nPY"),
        written=written2))
    ok &= check("failed heredoc not recorded", written2, set())

    session3 = FakeSession()
    out = asyncio.run(serve.run_tool(
        session3, call("read_file", path="task.md"),
        block_reads=True, input_paths=inputs))
    ok &= check("blocked read_file", "SKELETON CHECKPOINT" in out, True)
    out = asyncio.run(serve.run_tool(
        session3, call("read_file", path="scripts/parsed_data.json"),
        block_reads=True, input_paths=inputs))
    ok &= check("own read allowed", "SKELETON CHECKPOINT" not in out, True)
    out = asyncio.run(serve.run_tool(
        session3, call("bash", command="cat project/10_drawings/a.dxf"),
        block_reads=True, input_paths=inputs))
    ok &= check("blocked bash read", "SKELETON CHECKPOINT" in out, True)
    ok &= check("blocked bash not executed",
                "cat project/10_drawings/a.dxf" not in session3.exec_calls, True)
    out = asyncio.run(serve.run_tool(
        session3, call("bash", command="python3 scripts/a.py"),
        block_reads=True, input_paths=inputs))
    ok &= check("own script run allowed", "SKELETON CHECKPOINT" not in out, True)
    # --- skeleton_order target parameterization (M3 stage fix) ---
    ok &= check("default target is the zip",
                serve.SKELETON_TARGET, "output/submission.zip")
    order = serve.skeleton_order("scripts/parsed_data.json")
    ok &= check("order names stage target",
                "scripts/parsed_data.json" in order, True)
    ok &= check("order does not demand a zip for a stage",
                "submission.zip" not in order, True)
    order_zip = serve.skeleton_order("output/submission.zip")
    ok &= check("order names zip for full task",
                "output/submission.zip" in order_zip, True)
    # --- SKELETON_BLOCK_READS=0 (M3 retry): parse stage keeps reads open ---
    order_open = serve.skeleton_order("scripts/parsed_data.json",
                                      block_reads=False)
    ok &= check("open order keeps reads open",
                "stay OPEN" in order_open, True)
    ok &= check("open order does not claim blocked",
                "BLOCKED" not in order_open, True)
    order_blocked = serve.skeleton_order("scripts/parsed_data.json",
                                         block_reads=True)
    ok &= check("blocked order still claims blocked",
                "BLOCKED" in order_blocked, True)
    ok &= check("default block_reads is on",
                serve.SKELETON_BLOCK_READS, True)

    print("ALL PASS" if ok else "FAILURES PRESENT")
    return 0 if ok else 1


if __name__ == "__main__":
    raise SystemExit(main())
