#!/usr/bin/env python3
"""Download ONE dev task's agent-facing files from the gated HF dataset.

Downloads ONLY what the agent itself receives in the task container:
  - tasks/<id>/instruction.md
  - tasks/<id>/environment/filesystem/** (input files + output template)

NEVER downloads tasks/<id>/tests/ (grader code) or any reference solution.
Fair play: the grader is never read, and downloaded files are the agent's
own inputs, not scoring material.

Auth: the stored custom.huggingface2 credential via its surrogate (the
runtime swaps in the real token on approved requests to huggingface.co).
Downloads follow the 302 redirect to the file CDN (curl -L).

Usage:
  python3 download_task.py --task-id wind-diaphragm-shear [--out data/tasks]
"""
import argparse
import json
import os
import subprocess
import sys

sys.path.insert(0, "/opt/muse/skills/custom-connector-setup/bin")
from dynamic_credentials import dynamic_credential_entry

REPO = "google/physical-engineerings-last-exam"
API = "https://huggingface.co/api/datasets/" + REPO
RESOLVE = "https://huggingface.co/datasets/" + REPO + "/resolve/main/"


def token():
    return dynamic_credential_entry("custom.huggingface2", "access_token")["surrogate"]


def api_list(path):
    """List one tree level of the repo (JSON)."""
    tok = token()
    cmd = ["curl", "-s", "-m", "60", "-H", "User-Agent: Mozilla/5.0",
           "-H", f"Authorization: Bearer {tok}", API + "/tree/main/" + path]
    r = subprocess.run(cmd, capture_output=True, text=True)
    try:
        out = json.loads(r.stdout)
    except json.JSONDecodeError:
        raise RuntimeError(f"tree list failed for {path}: HTTP? {r.stdout[:200]}")
    if isinstance(out, dict) and "error" in out:
        raise RuntimeError(f"tree list failed for {path}: {out}")
    return out


def download(repo_path, dest):
    """Download one repo file (follows CDN redirect)."""
    tok = token()
    os.makedirs(os.path.dirname(dest), exist_ok=True)
    cmd = ["curl", "-s", "-m", "300", "-L", "-o", dest,
           "-w", "%{http_code} %{size_download}",
           "-H", "User-Agent: Mozilla/5.0",
           "-H", f"Authorization: Bearer {tok}", RESOLVE + repo_path]
    r = subprocess.run(cmd, capture_output=True, text=True)
    code, _, size = r.stdout.strip().partition(" ")
    if code != "200":
        raise RuntimeError(f"download {repo_path} -> HTTP {code}")
    return int(size)


def walk_files(repo_path, out_root, prefix):
    """Recursively list + download files under repo_path into out_root."""
    total_files, total_bytes = 0, 0
    for e in api_list(repo_path):
        p = e["path"]
        if e["type"] == "directory":
            f, b = walk_files(p, out_root, prefix)
            total_files += f
            total_bytes += b
        elif e["type"] == "file":
            rel = p[len(prefix):] if p.startswith(prefix) else p
            dest = os.path.join(out_root, rel)
            n = download(p, dest)
            total_files += 1
            total_bytes += n
            print(f"  {rel} ({n} bytes)")
    return total_files, total_bytes


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--task-id", required=True)
    ap.add_argument("--out", default="data/tasks")
    args = ap.parse_args()
    tid = args.task_id
    root = os.path.join(args.out, tid)
    os.makedirs(root, exist_ok=True)
    # 1. instruction.md (agent-facing)
    n = download(f"tasks/{tid}/instruction.md", os.path.join(root, "instruction.md"))
    print(f"instruction.md ({n} bytes)")
    # 2. environment/filesystem/** (task container inputs)
    fs_prefix = f"tasks/{tid}/environment/filesystem/"
    print("files:")
    nf, nb = walk_files(fs_prefix.rstrip("/"), root, fs_prefix)
    print(f"done: {tid}: instruction + {nf} files, {nb} bytes -> {root}")


if __name__ == "__main__":
    main()
