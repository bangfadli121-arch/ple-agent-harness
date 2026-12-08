#!/usr/bin/env python3
"""Local grader for mini-eval runs (programmatic checks + LLM judge).

Two parts:
  1. grade_checks(workdir, spec): deterministic checks from a spec JSON —
     file exists, validate via harness/verify_tools.py, CSV recomputation,
     column constraints, required strings. Score 0.0–1.0 (mean of checks,
     weighted when the spec says so).
  2. judge_rubric(...): one OpenAI-compatible judge call (env JUDGE_BASE_URL,
     JUDGE_API_KEY, JUDGE_MODEL) that scores a deliverable against a rubric
     text and returns {score, rationale}. The official judge is Claude Opus
     5.5; locally the judge is whatever JUDGE_MODEL points at — the model
     used is always printed in the result so a local score is never mistaken
     for an official one.

Usage:
  python3 grade_local.py --workdir <dir> --spec fixtures/task-checks-01/spec.json
  python3 grade_local.py --workdir <dir> --spec <spec> --judge --rubric "text..."
"""

import argparse
import json
import os
import re
import subprocess
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from harness.verify_tools import (  # noqa: E402
    check_csv,
    recompute_csv,
    validate_file,
)

VERIFY_TOOLS = os.path.join(
    os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
    "harness", "verify_tools.py",
)


def grade_checks(workdir, spec):
    """Run the spec's checks against `workdir`. Returns {score, checks}."""
    results = []
    for check in spec.get("checks", []):
        kind = check["kind"]
        weight = float(check.get("weight", 1.0))
        try:
            if kind == "file_exists":
                path = os.path.join(workdir, check["path"])
                ok = os.path.isfile(path) and os.path.getsize(path) > 0
                detail = "exists" if ok else "missing or empty"
            elif kind == "validate":
                path = os.path.join(workdir, check["path"])
                r = validate_file(path)
                ok, detail = r["ok"], r["detail"]
            elif kind == "recompute":
                path = os.path.join(workdir, check["path"])
                r = recompute_csv(path, check["formula"], check["out"],
                                  float(check.get("tol", 0.01)))
                ok, detail = r["ok"], r["detail"]
            elif kind == "constraints":
                path = os.path.join(workdir, check["path"])
                rs = check_csv(path, check["checks"])
                ok = all(r["ok"] for r in rs)
                detail = "; ".join(
                    f"{r['check']}: {r['detail']}" for r in rs)
            elif kind == "contains":
                path = os.path.join(workdir, check["path"])
                with open(path, encoding="utf-8", errors="replace") as f:
                    text = f.read()
                missing = [s for s in check["strings"] if s not in text]
                ok = not missing
                detail = f"missing: {missing}" if missing else "all strings present"
            elif kind == "lightest_valid":
                ok, detail = lightest_valid(workdir, check)
            else:
                ok, detail = False, f"unknown check kind {kind!r}"
        except Exception as exc:  # noqa: BLE001 - a check failure is a score, not a crash
            ok, detail = False, f"{type(exc).__name__}: {exc}"
        results.append({"name": check.get("name", kind), "kind": kind,
                        "weight": weight, "ok": ok, "detail": detail})
    total_w = sum(r["weight"] for r in results) or 1.0
    score = sum(r["weight"] for r in results if r["ok"]) / total_w
    return {"score": round(score, 4), "checks": results}


def lightest_valid(workdir, check):
    """Is the section in results.csv the lightest one that passes all limits?

    spec fields: table (sections csv), results (results csv),
    section_col, mass_col, and limit formulas evaluated per section row.
    The agent's own results row must use the same numbers the table gives.
    """
    import csv as _csv
    table_path = os.path.join(workdir, check["table"])
    results_path = os.path.join(workdir, check["results"])
    with open(table_path, newline="", encoding="utf-8-sig") as f:
        table = list(_csv.DictReader(f))
    with open(results_path, newline="", encoding="utf-8-sig") as f:
        rows = list(_csv.DictReader(f))
    if not rows:
        return False, "results csv is empty"
    chosen = rows[0].get(check["section_col"], "").strip()
    sec_by_name = {r[check["section_col"]].strip(): r for r in table}
    if chosen not in sec_by_name:
        return False, f"chosen section {chosen!r} not in table"
    # evaluate the limit formulas against each table row + the results row
    from harness.verify_tools import eval_formula
    valid = []
    for name, sec in sec_by_name.items():
        variables = {}
        for k, v in sec.items():
            try:
                variables[k] = float(v)
            except (ValueError, TypeError):
                pass
        for k, v in rows[0].items():
            try:
                variables.setdefault(k, float(v))
            except (ValueError, TypeError):
                pass
        try:
            if all(eval_formula(formula, variables) for formula in check["limits"]):
                valid.append((float(sec[check["mass_col"]]), name))
        except (ValueError, TypeError, ZeroDivisionError):
            continue
    if not valid:
        return False, "no section in the table passes the limits"
    valid.sort()
    lightest = valid[0][1]
    if chosen == lightest:
        return True, f"lightest valid section {lightest}"
    return False, (
        f"chose {chosen} ({sec_by_name[chosen][check['mass_col']]} kg/m) but"
        f" lightest valid is {lightest} ({valid[0][0]} kg/m)"
    )


def judge_rubric(deliverable_paths, rubric, workdir):
    """One judge call. Returns {score, rationale, judge_model} or an error."""
    import openai
    base_url = os.environ.get("JUDGE_BASE_URL")
    api_key = os.environ.get("JUDGE_API_KEY")
    model = os.environ.get("JUDGE_MODEL", "")
    if not base_url or not api_key or not model:
        return {"error": "JUDGE_BASE_URL / JUDGE_API_KEY / JUDGE_MODEL not all set"}
    texts = []
    for p in deliverable_paths:
        full = os.path.join(workdir, p)
        if not os.path.isfile(full):
            texts.append(f"[{p}: MISSING]")
            continue
        if full.endswith(".csv"):
            with open(full, encoding="utf-8", errors="replace") as f:
                texts.append(f"[{p}]\n{f.read()[:4000]}")
        else:
            with open(full, encoding="utf-8", errors="replace") as f:
                texts.append(f"[{p}]\n{f.read()[:8000]}")
    client = openai.OpenAI(base_url=base_url, api_key=api_key, timeout=600)
    reply = client.chat.completions.create(
        model=model,
        messages=[
            {"role": "system", "content":
             "You are a strict engineering design reviewer. Score the deliverable"
             " 0.0-1.0 against the rubric. Reply with exactly two lines:\n"
             "SCORE: <number>\nRATIONALE: <one paragraph, specific gaps only>"},
            {"role": "user", "content":
             f"RUBRIC:\n{rubric}\n\nDELIVERABLES:\n" + "\n\n".join(texts)},
        ],
        max_tokens=1024,
    )
    text = reply.choices[0].message.content or ""
    m = re.search(r"SCORE:\s*([0-9.]+)", text)
    score = float(m.group(1)) if m else None
    usage = reply.usage.model_dump() if reply.usage else {}
    return {"score": score, "rationale": text.strip()[:1000],
            "judge_model": model, "usage": usage}


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--workdir", required=True)
    ap.add_argument("--spec", required=True)
    ap.add_argument("--judge", action="store_true")
    ap.add_argument("--rubric", default="")
    args = ap.parse_args()
    with open(args.spec) as f:
        spec = json.load(f)
    result = grade_checks(args.workdir, spec)
    print(json.dumps(result, indent=2))
    if args.judge:
        rubric = args.rubric or spec.get("rubric", "")
        deliverables = spec.get("judge_files", [])
        jr = judge_rubric(deliverables, rubric, args.workdir)
        print(json.dumps({"judge": jr}, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
