#!/usr/bin/env python3
"""Mini-evaluator: speaks the evaluator side of the PLE serve protocol (v1)
against a locally-running harness, with NO Docker.

It is the harness's sparring partner for fast iteration + failure analysis.
Its output is NOT an export of eval/run.py and must NEVER be committed as
artifacts/ (fair play: artifacts only come from the official evaluator).

Usage:
  python3 mini_eval.py --task-dir fixtures/task-checks-01 \\
      --harness-cmd "/path/to/venv/bin/python serve.py" \\
      --report runs/task-checks-01-<ts>.json [--grade]

The harness command runs with env: PORT, MODEL_NAME, OPENAI_BASE_URL,
OPENAI_API_KEY, PLE_MEMORY_DB (a temp DB per run). The proxy (LiteLLM) must
already be running at OPENAI_BASE_URL, or pass --proxy-cmd to start it.

Protocol implemented (docs/protocol.md v1): task message, exec / read_file /
write_file / http requests, log / usage one-way messages, done / error.
Local exec runs `bash -c` in the task workdir; http always fails (no MCP
servers in local fixtures).
"""

import argparse
import asyncio
import base64
import json
import os
import shutil
import signal
import subprocess
import sys
import tempfile
import time

import websockets

MAX_FRAME = 16 << 20
MAX_OUTPUT_BYTES = 100_000
MAX_READ_BYTES = 10_000_000


def truncate_output(text, limit=MAX_OUTPUT_BYTES):
    """Keep head + tail past the limit, like the real evaluator."""
    raw = text.encode("utf-8", "replace")
    if len(raw) <= limit:
        return text, False
    head = int(limit * 0.6)
    tail = limit - head
    return (
        raw[:head].decode("utf-8", "replace")
        + f"\n[... {len(raw) - limit} bytes cut ...]\n"
        + raw[-tail:].decode("utf-8", "replace"),
        True,
    )


class MiniEvaluator:
    def __init__(self, workdir, instruction, timeout_sec, session_id):
        self.workdir = workdir
        self.instruction = instruction
        self.timeout_sec = timeout_sec
        self.session_id = session_id
        self.logs = []
        self.usage = {}
        self.transcript = []
        self.final_message = ""
        self.outcome = "unknown"
        self.started = time.time()

    def _record(self, direction, message):
        self.transcript.append({
            "t": round(time.time() - self.started, 2),
            "dir": direction,
            "type": message.get("type"),
            "id": message.get("id"),
            "summary": str(message)[:500],
        })

    async def handle_exec(self, msg):
        command = msg.get("command") or ""
        timeout = min(int(msg.get("timeout_sec") or 120), 600)
        try:
            proc = subprocess.run(
                ["bash", "-c", command],
                cwd=self.workdir,
                capture_output=True, text=True, timeout=timeout,
            )
            output, truncated = truncate_output(proc.stdout + proc.stderr)
            return {"type": "result", "id": msg["id"],
                    "exit_code": proc.returncode, "output": output,
                    "truncated": truncated, "timed_out": False}
        except subprocess.TimeoutExpired as exc:
            out, truncated = truncate_output(
                (exc.stdout or b"").decode("utf-8", "replace")
                + (exc.stderr or b"").decode("utf-8", "replace")
                if isinstance(exc.stdout, bytes) else (exc.stdout or "") + (exc.stderr or "")
            )
            return {"type": "result", "id": msg["id"],
                    "exit_code": 124, "output": out,
                    "truncated": truncated, "timed_out": True}

    async def handle_read_file(self, msg):
        path = msg.get("path") or ""
        full = path if os.path.isabs(path) else os.path.join(self.workdir, path)
        if not os.path.isfile(full):
            return {"type": "result", "id": msg["id"], "ok": False,
                    "error": f"no such file: {path}"}
        with open(full, "rb") as f:
            data = f.read()
        truncated = len(data) > MAX_READ_BYTES
        if truncated:
            data = data[:MAX_READ_BYTES]
        return {"type": "result", "id": msg["id"], "ok": True,
                "content_b64": base64.b64encode(data).decode(),
                "size": os.path.getsize(full), "truncated": truncated}

    async def handle_write_file(self, msg):
        path = msg.get("path") or ""
        full = path if os.path.isabs(path) else os.path.join(self.workdir, path)
        try:
            data = base64.b64decode(msg.get("content_b64") or "")
        except ValueError:
            return {"type": "result", "id": msg["id"], "ok": False,
                    "error": "content_b64 is not base64"}
        os.makedirs(os.path.dirname(full) or ".", exist_ok=True)
        mode = "ab" if msg.get("append") else "wb"
        with open(full, mode) as f:
            f.write(data)
        return {"type": "result", "id": msg["id"], "ok": True,
                "size": os.path.getsize(full)}

    async def handle_http(self, msg):
        return {"type": "result", "id": msg["id"], "ok": False,
                "error": "mini-eval: no MCP servers in this local task"}

    async def run(self, ws_url):
        async with websockets.connect(ws_url, max_size=MAX_FRAME,
                                      ping_interval=None) as ws:
            task = {
                "type": "task",
                "protocol": 1,
                "session": self.session_id,
                "instruction": self.instruction,
                "workdir": self.workdir,
                "limits": {
                    "agent_timeout_sec": self.timeout_sec,
                    "exec_timeout_sec": 600,
                    "max_output_bytes": MAX_OUTPUT_BYTES,
                    "max_write_bytes": MAX_READ_BYTES,
                },
                "mcp_servers": [],
            }
            await ws.send(json.dumps(task))
            self._record("out", task)
            while True:
                raw = await ws.recv()
                try:
                    msg = json.loads(raw)
                except ValueError:
                    continue
                if not isinstance(msg, dict):
                    continue
                self._record("in", msg)
                mtype = msg.get("type")
                if mtype == "exec":
                    await ws.send(json.dumps(await self.handle_exec(msg)))
                elif mtype == "read_file":
                    await ws.send(json.dumps(await self.handle_read_file(msg)))
                elif mtype == "write_file":
                    await ws.send(json.dumps(await self.handle_write_file(msg)))
                elif mtype == "http":
                    await ws.send(json.dumps(await self.handle_http(msg)))
                elif mtype == "log":
                    self.logs.append(msg.get("text", ""))
                    print(f"[harness-log] {msg.get('text', '')[:300]}", flush=True)
                elif mtype == "usage":
                    model = msg.get("model") or "?"
                    entry = self.usage.setdefault(model, {"input": 0, "output": 0, "calls": 0})
                    entry["input"] += msg.get("input_tokens") or 0
                    entry["output"] += msg.get("output_tokens") or 0
                    entry["calls"] += 1
                elif mtype == "done":
                    self.final_message = msg.get("final_message", "")
                    self.outcome = "done"
                    break
                elif mtype == "error":
                    self.final_message = msg.get("message", "")
                    self.outcome = "error"
                    break
                elif mtype == "cancel":
                    self.outcome = "cancelled"
                    break
        return self.report()

    def report(self):
        return {
            "session": self.session_id,
            "outcome": self.outcome,
            "final_message": self.final_message,
            "duration_sec": round(time.time() - self.started, 1),
            "usage": self.usage,
            "logs": self.logs,
            "transcript": self.transcript,
            "workdir": self.workdir,
        }


async def wait_for_port(port, timeout=120):
    deadline = time.time() + timeout
    while time.time() < deadline:
        try:
            reader, writer = await asyncio.open_connection("127.0.0.1", port)
            writer.close()
            return True
        except OSError:
            await asyncio.sleep(1)
    return False


async def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--task-dir", required=True)
    ap.add_argument("--port", type=int, default=8765)
    ap.add_argument("--agent-timeout-sec", type=int, default=1800)
    ap.add_argument("--harness-cmd", required=True,
                    help="shell command that starts serve.py")
    ap.add_argument("--proxy-cmd", default=None,
                    help="optional shell command that starts the model proxy")
    ap.add_argument("--report", default=None)
    ap.add_argument("--keep-workdir", default=None,
                    help="keep the task workdir at this path instead of a temp dir")
    args = ap.parse_args()

    task_dir = os.path.abspath(args.task_dir)
    with open(os.path.join(task_dir, "instruction.txt")) as f:
        instruction = f.read()
    files_dir = os.path.join(task_dir, "files")
    if args.keep_workdir:
        workdir = os.path.abspath(args.keep_workdir)
        os.makedirs(workdir, exist_ok=True)
    else:
        workdir = tempfile.mkdtemp(prefix="ple-mini-eval-")
    if os.path.isdir(files_dir):
        shutil.copytree(files_dir, workdir, dirs_exist_ok=True)

    session_id = f"mini-{int(time.time())}"
    env = dict(os.environ)
    env["PORT"] = str(args.port)
    env.setdefault("MODEL_NAME", "google-cloud/gemini-3.8-flash")
    env.setdefault("OPENAI_BASE_URL", "http://127.0.0.1:4000/v1")
    env.setdefault("OPENAI_API_KEY", "not-needed-locally")
    env["PLE_MEMORY_DB"] = os.path.join(workdir, "trajectories.db")

    proxy_proc = None
    if args.proxy_cmd:
        proxy_proc = subprocess.Popen(args.proxy_cmd, shell=True, env=env,
                                      stdout=subprocess.PIPE,
                                      stderr=subprocess.STDOUT, text=True)
        print("proxy starting...", flush=True)
        await asyncio.sleep(8)

    harness = subprocess.Popen(args.harness_cmd, shell=True, env=env,
                               cwd=os.path.dirname(os.path.abspath(__file__)) + "/..",
                               stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                               text=True, start_new_session=True)
    try:
        if not await wait_for_port(args.port, timeout=120):
            out = ""
            try:
                out, _ = harness.communicate(timeout=5)
            except subprocess.TimeoutExpired:
                harness.kill()
            print("harness did not listen on port in 120s", file=sys.stderr)
            print(out[-3000:], file=sys.stderr)
            return 2
        ev = MiniEvaluator(workdir, instruction, args.agent_timeout_sec, session_id)
        try:
            report = await asyncio.wait_for(
                ev.run(f"ws://127.0.0.1:{args.port}"),
                timeout=args.agent_timeout_sec + 300,
            )
        except asyncio.TimeoutError:
            report = ev.report()
            report["outcome"] = "mini-eval-timeout"
        report["task_dir"] = task_dir
        if args.report:
            os.makedirs(os.path.dirname(os.path.abspath(args.report)), exist_ok=True)
            with open(args.report, "w") as f:
                json.dump(report, f, indent=2)
            print(f"report: {args.report}")
        print(f"outcome: {report['outcome']}  duration: {report['duration_sec']}s")
        print(f"usage: {json.dumps(report['usage'])}")
        print(f"final message:\n{report['final_message'][:2000]}")
        return 0 if report["outcome"] == "done" else 1
    finally:
        try:
            os.killpg(harness.pid, signal.SIGTERM)
        except (ProcessLookupError, PermissionError):
            pass
        try:
            harness.wait(timeout=10)
        except subprocess.TimeoutExpired:
            try:
                os.killpg(harness.pid, signal.SIGKILL)
            except (ProcessLookupError, PermissionError):
                pass
        if proxy_proc is not None:
            proxy_proc.terminate()
            try:
                proxy_proc.wait(timeout=10)
            except subprocess.TimeoutExpired:
                proxy_proc.kill()


if __name__ == "__main__":
    raise SystemExit(asyncio.run(main()))
