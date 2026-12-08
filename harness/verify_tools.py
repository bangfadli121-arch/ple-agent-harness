"""Domain verification without a model (PLE harness).

Self-contained, standard-library only: the harness copies this file into the
task container with write_file and runs it there, so it must not import
anything from the harness package.

What it does (all deterministic, no LLM):
  - validate_file(path): format check by extension
    (.csv/.xlsx/.docx/.ifc/.pdf/.txt/.md/.json/.yaml/.py)
  - recompute_csv(path, formula, out_col, tol): re-evaluate a formula per row
    (column names as variables, safe AST eval) and compare with a column
  - check_csv(path, checks): column constraint checks (<=, <, >=, >, ==, !=)
  - scan_units(text): inventory of (number, unit) pairs, grouped by unit,
    so a reviewer can spot a kN/N or MPa/kPa mix-up
  - check_constraints(values, limits): numeric limits check

CLI (also how the harness calls it inside a task container):
  python3 verify_tools.py validate <path>...
  python3 verify_tools.py recompute <csv> --formula "w*L**2/8" --out M_kNm --tol 0.01
  python3 verify_tools.py constraints <csv> --check "stress_MPa<=250" --check "defl_mm<=12"
  python3 verify_tools.py scan-units <file>

Every command prints one JSON object on stdout and exits 0 when all checks
pass, 1 otherwise. A non-zero exit never deletes anything; it only reports.
"""

import ast
import csv
import json
import math
import os
import re
import sys
import zipfile
from xml.etree import ElementTree as ET

# ---------------------------------------------------------------------------
# safe formula evaluation (AST, no builtins, no attribute access, no calls
# except a small whitelist of math helpers)
# ---------------------------------------------------------------------------

_ALLOWED_FUNCS = {
    "abs": abs, "min": min, "max": max, "round": round,
    "sqrt": math.sqrt, "sin": math.sin, "cos": math.cos, "tan": math.tan,
    "pi": math.pi, "exp": math.exp, "log": math.log,
}


def _eval(node, variables):
    if isinstance(node, ast.Expression):
        return _eval(node.body, variables)
    if isinstance(node, ast.Constant):
        if isinstance(node.value, (int, float)):
            return float(node.value)
        raise ValueError(f"constant {node.value!r} is not a number")
    if isinstance(node, ast.Name):
        if node.id in variables:
            return float(variables[node.id])
        if node.id in _ALLOWED_FUNCS and isinstance(_ALLOWED_FUNCS[node.id], float):
            return _ALLOWED_FUNCS[node.id]
        raise ValueError(f"unknown name {node.id!r}")
    if isinstance(node, ast.BinOp):
        left, right = _eval(node.left, variables), _eval(node.right, variables)
        if isinstance(node.op, ast.Add):
            return left + right
        if isinstance(node.op, ast.Sub):
            return left - right
        if isinstance(node.op, ast.Mult):
            return left * right
        if isinstance(node.op, ast.Div):
            return left / right
        if isinstance(node.op, ast.Pow):
            return left ** right
        if isinstance(node.op, ast.Mod):
            return left % right
        raise ValueError(f"operator {type(node.op).__name__} not allowed")
    if isinstance(node, ast.UnaryOp):
        value = _eval(node.operand, variables)
        if isinstance(node.op, ast.USub):
            return -value
        if isinstance(node.op, ast.UAdd):
            return value
        raise ValueError(f"unary {type(node.op).__name__} not allowed")
    if isinstance(node, ast.Call):
        if not isinstance(node.func, ast.Name) or node.func.id not in _ALLOWED_FUNCS:
            raise ValueError("only abs/min/max/round/sqrt/sin/cos/tan/exp/log calls allowed")
        fn = _ALLOWED_FUNCS[node.func.id]
        if not callable(fn):
            raise ValueError(f"{node.func.id} is not callable here")
        return fn(*[_eval(a, variables) for a in node.args])
    if isinstance(node, ast.Compare):
        left = _eval(node.left, variables)
        result = 1.0
        for op, comparator in zip(node.ops, node.comparators):
            right = _eval(comparator, variables)
            if isinstance(op, ast.Lt):
                ok = left < right
            elif isinstance(op, ast.LtE):
                ok = left <= right
            elif isinstance(op, ast.Gt):
                ok = left > right
            elif isinstance(op, ast.GtE):
                ok = left >= right
            elif isinstance(op, ast.Eq):
                ok = left == right
            elif isinstance(op, ast.NotEq):
                ok = left != right
            else:
                raise ValueError(f"comparison {type(op).__name__} not allowed")
            result = result and ok
            left = right
        return 1.0 if result else 0.0
    if isinstance(node, ast.BoolOp):
        values = [_eval(v, variables) for v in node.values]
        if isinstance(node.op, ast.And):
            return 1.0 if all(values) else 0.0
        if isinstance(node.op, ast.Or):
            return 1.0 if any(values) else 0.0
        raise ValueError(f"boolean {type(node.op).__name__} not allowed")
    raise ValueError(f"node {type(node).__name__} not allowed")


def eval_formula(formula, variables):
    """Evaluate `formula` with column names as variables. Safe AST eval."""
    tree = ast.parse(formula, mode="eval")
    return _eval(tree, variables)


# ---------------------------------------------------------------------------
# file validation
# ---------------------------------------------------------------------------

def _read_text(path, limit=2_000_000):
    with open(path, "r", encoding="utf-8", errors="replace") as f:
        return f.read(limit)


def validate_csv(path):
    rows = []
    with open(path, newline="", encoding="utf-8-sig") as f:
        reader = csv.reader(f)
        header = next(reader, None)
        if header is None:
            return {"ok": False, "kind": "csv", "detail": "empty file"}
        width = len(header)
        for i, row in enumerate(reader, start=2):
            if len(row) != width:
                return {"ok": False, "kind": "csv",
                        "detail": f"row {i} has {len(row)} cells, header has {width}"}
            rows.append(row)
    numeric = {}
    for col in range(width):
        vals = [r[col] for r in rows if r[col].strip() != ""]
        try:
            [float(v) for v in vals]
            numeric[header[col]] = len(vals)
        except ValueError:
            pass
    return {"ok": True, "kind": "csv",
            "detail": f"{len(rows)} rows x {width} cols; numeric cols: {numeric}"}


def _zip_names(path):
    if not zipfile.is_zipfile(path):
        return None
    with zipfile.ZipFile(path) as z:
        return z.namelist()


def validate_xlsx(path):
    names = _zip_names(path)
    if names is None:
        return {"ok": False, "kind": "xlsx", "detail": "not a zip container"}
    if "[Content_Types].xml" not in names or "xl/workbook.xml" not in names:
        return {"ok": False, "kind": "xlsx", "detail": "missing workbook parts"}
    sheets = [n for n in names if n.startswith("xl/worksheets/sheet")]
    return {"ok": True, "kind": "xlsx",
            "detail": f"{len(sheets)} worksheet(s); {len(names)} parts"}


def validate_docx(path):
    names = _zip_names(path)
    if names is None:
        return {"ok": False, "kind": "docx", "detail": "not a zip container"}
    if "word/document.xml" not in names:
        return {"ok": False, "kind": "docx", "detail": "missing word/document.xml"}
    with zipfile.ZipFile(path) as z:
        xml = z.read("word/document.xml").decode("utf-8", "replace")
    text = " ".join(re.findall(r"<w:t[^>]*>(.*?)</w:t>", xml, re.S))
    return {"ok": True, "kind": "docx",
            "detail": f"{len(text.strip())} chars of text"}


def validate_ifc(path):
    text = _read_text(path)
    if not text.startswith("ISO-10303-21;"):
        return {"ok": False, "kind": "ifc", "detail": "missing ISO-10303-21 header"}
    entities = re.findall(r"#(\d+)=([A-Z0-9_]+)\(", text)
    kinds = {}
    for _, kind in entities:
        kinds[kind] = kinds.get(kind, 0) + 1
    missing = [k for k in ("IFCPROJECT", "IFCSITE", "IFCBUILDING") if k not in kinds]
    bad_coords = []
    for m in re.finditer(r"IFCCARTESIANPOINT\(\(([^)]*)\)\)", text):
        try:
            [float(v) for v in m.group(1).split(",")]
        except ValueError:
            bad_coords.append(m.group(0)[:80])
    detail = f"{len(entities)} entities, {len(kinds)} types"
    if missing:
        return {"ok": False, "kind": "ifc", "detail": detail + f"; missing: {missing}"}
    if bad_coords:
        return {"ok": False, "kind": "ifc", "detail": detail + f"; bad coords: {bad_coords[:3]}"}
    return {"ok": True, "kind": "ifc", "detail": detail}


def validate_pdf(path):
    with open(path, "rb") as f:
        head = f.read(8)
        f.seek(-32, os.SEEK_END)
        tail = f.read(32)
    if not head.startswith(b"%PDF-"):
        return {"ok": False, "kind": "pdf", "detail": "missing %PDF- header"}
    if b"%%EOF" not in tail:
        return {"ok": False, "kind": "pdf", "detail": "missing %%EOF marker"}
    return {"ok": True, "kind": "pdf", "detail": f"{os.path.getsize(path)} bytes"}


def validate_file(path):
    """Validate one file by extension. Returns a result dict."""
    if not os.path.isfile(path):
        return {"path": path, "ok": False, "kind": "missing", "detail": "file not found"}
    if os.path.getsize(path) == 0:
        return {"path": path, "ok": False, "kind": "empty", "detail": "0 bytes"}
    ext = os.path.splitext(path)[1].lower()
    try:
        if ext == ".csv":
            r = validate_csv(path)
        elif ext == ".xlsx":
            r = validate_xlsx(path)
        elif ext == ".docx":
            r = validate_docx(path)
        elif ext == ".ifc":
            r = validate_ifc(path)
        elif ext == ".pdf":
            r = validate_pdf(path)
        elif ext == ".json":
            json.loads(_read_text(path))
            r = {"ok": True, "kind": "json", "detail": "parses"}
        elif ext in (".yaml", ".yml"):
            r = {"ok": True, "kind": "yaml",
                 "detail": "text readable (no yaml parser in stdlib)"}
            _read_text(path)
        elif ext == ".py":
            compile(_read_text(path), path, "exec")
            r = {"ok": True, "kind": "py", "detail": "compiles"}
        else:
            text = _read_text(path)
            r = {"ok": True, "kind": "text",
                 "detail": f"{len(text)} chars, {text.count(chr(10)) + 1} lines"}
    except Exception as exc:  # noqa: BLE001 - report any failure as a check result
        return {"path": path, "ok": False, "kind": ext.lstrip(".") or "file",
                "detail": f"{type(exc).__name__}: {exc}"}
    return {"path": path, **r}


# ---------------------------------------------------------------------------
# numeric checks on CSVs
# ---------------------------------------------------------------------------

_OPS = {
    "<=": lambda a, b: a <= b,
    ">=": lambda a, b: a >= b,
    "<": lambda a, b: a < b,
    ">": lambda a, b: a > b,
    "==": lambda a, b: a == b,
    "!=": lambda a, b: a != b,
}

_CHECK_RE = re.compile(
    r"^\s*([A-Za-z_][A-Za-z0-9_]*)\s*(<=|>=|==|!=|<|>)\s*"
    r"([A-Za-z_][A-Za-z0-9_]*|-?[0-9.eE+-]+)\s*$"
)


def parse_check(spec):
    m = _CHECK_RE.match(spec)
    if not m:
        raise ValueError(f"bad check spec {spec!r} (want COL<=number or COL<=COL)")
    rhs = m.group(3)
    try:
        limit = float(rhs)
        return m.group(1), m.group(2), limit, None
    except ValueError:
        return m.group(1), m.group(2), None, rhs


def read_csv_rows(path):
    with open(path, newline="", encoding="utf-8-sig") as f:
        reader = csv.DictReader(f)
        if reader.fieldnames is None:
            raise ValueError("empty csv")
        return reader.fieldnames, list(reader)


def check_csv(path, specs):
    fields, rows = read_csv_rows(path)
    results = []
    for spec in specs:
        col, op, limit, rhs_col = parse_check(spec)
        if col not in fields:
            results.append({"check": spec, "ok": False, "detail": f"column {col} not in {fields}"})
            continue
        if rhs_col is not None and rhs_col not in fields:
            results.append({"check": spec, "ok": False, "detail": f"column {rhs_col} not in {fields}"})
            continue
        bad = []
        for i, row in enumerate(rows, start=2):
            raw = (row.get(col) or "").strip()
            if raw == "":
                continue
            try:
                value = float(raw)
                bound = limit if limit is not None else float((row.get(rhs_col) or "").strip())
            except ValueError:
                bad.append(f"row {i}: not a number {raw!r}")
                continue
            if not _OPS[op](value, bound):
                bad.append(f"row {i}: {value} {op} {bound} fails")
        results.append({"check": spec, "ok": not bad,
                        "detail": "; ".join(bad[:5]) or f"{len(rows)} rows pass"})
    return results


def _formula_names(formula):
    """Column names a formula needs (Name nodes minus whitelisted funcs)."""
    tree = ast.parse(formula, mode="eval")
    names = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Name) and node.id not in _ALLOWED_FUNCS:
            names.add(node.id)
    return names


def recompute_csv(path, formula, out_col, tol=0.01):
    fields, rows = read_csv_rows(path)
    if out_col not in fields:
        return {"ok": False, "detail": f"column {out_col} not in {fields}"}
    needed = _formula_names(formula)
    missing = [c for c in needed if c not in fields]
    if missing:
        return {"ok": False, "detail": f"formula needs columns {missing} not in {fields}"}
    bad, checked = [], 0
    for i, row in enumerate(rows, start=2):
        variables = {}
        usable = True
        for k in needed:
            try:
                variables[k] = float((row.get(k) or "").strip())
            except (ValueError, AttributeError):
                usable = False
                break
        if not usable:
            continue
        try:
            expected = eval_formula(formula, variables)
            actual = float((row[out_col] or "").strip())
        except (ValueError, TypeError) as exc:
            bad.append(f"row {i}: {exc}")
            continue
        checked += 1
        denom = max(abs(expected), 1e-12)
        if abs(actual - expected) / denom > tol:
            bad.append(f"row {i}: {out_col}={actual} but formula gives {expected:.6g}")
    if checked == 0:
        return {"ok": False, "checked": 0,
                "detail": "no rows had numeric values for the formula columns"}
    return {"ok": not bad, "checked": checked,
            "detail": "; ".join(bad[:5]) or f"{checked} rows match within {tol*100:.0f}% "}


# ---------------------------------------------------------------------------
# unit inventory
# ---------------------------------------------------------------------------

_UNIT_RE = re.compile(
    r"(?<![A-Za-z0-9_])(-?\d+(?:\.\d+)?(?:[eE][+-]?\d+)?)\s*"
    r"(kN|N|MPa|kPa|Pa|GPa|mm|cm|m|km|kg|kN·m|kNm|kN/m|N/m|kN/m²|°|deg|rad|"
    r"m²|m³|mm²|cm²|kW|W|V|A|Hz|s|min|h)\b"
)


def scan_units(text):
    found = {}
    for m in _UNIT_RE.finditer(text):
        value, unit = float(m.group(1)), m.group(2)
        found.setdefault(unit, []).append(value)
    inventory = {}
    for unit, vals in sorted(found.items()):
        inventory[unit] = {
            "count": len(vals),
            "min": min(vals), "max": max(vals),
            "examples": vals[:5],
        }
    flags = []
    if "N" in found and "kN" in found:
        flags.append("both N and kN present — check for a 1000x mix-up")
    if "MPa" in found and "kPa" in found:
        flags.append("both MPa and kPa present — check for a 1000x mix-up")
    if "mm" in found and "m" in found:
        flags.append("both mm and m present — check for a 1000x mix-up")
    return {"units": inventory, "flags": flags}


# ---------------------------------------------------------------------------
# CLI
# ---------------------------------------------------------------------------

def main(argv):
    if len(argv) < 2:
        print(__doc__)
        return 2
    cmd = argv[1]
    try:
        if cmd == "validate":
            results = [validate_file(p) for p in argv[2:]]
            print(json.dumps({"command": "validate", "results": results}, indent=2))
            return 0 if all(r["ok"] for r in results) and results else 1
        if cmd == "recompute":
            path, formula, out_col, tol = argv[2], None, None, 0.01
            i = 3
            while i < len(argv):
                if argv[i] == "--formula":
                    formula = argv[i + 1]; i += 2
                elif argv[i] == "--out":
                    out_col = argv[i + 1]; i += 2
                elif argv[i] == "--tol":
                    tol = float(argv[i + 1]); i += 2
                else:
                    i += 1
            if not formula or not out_col:
                print("recompute needs --formula and --out", file=sys.stderr)
                return 2
            r = recompute_csv(path, formula, out_col, tol)
            print(json.dumps({"command": "recompute", "path": path,
                              "formula": formula, "out": out_col, **r}, indent=2))
            return 0 if r["ok"] else 1
        if cmd == "constraints":
            path = argv[2]
            specs = [argv[i + 1] for i in range(3, len(argv), 2) if argv[i] == "--check"]
            results = check_csv(path, specs)
            print(json.dumps({"command": "constraints", "path": path,
                              "results": results}, indent=2))
            return 0 if all(r["ok"] for r in results) else 1
        if cmd == "scan-units":
            text = _read_text(argv[2])
            print(json.dumps({"command": "scan-units", "path": argv[2],
                              **scan_units(text)}, indent=2))
            return 0
        print(f"unknown command {cmd!r}", file=sys.stderr)
        return 2
    except Exception as exc:  # noqa: BLE001 - CLI must report, not crash silently
        print(json.dumps({"ok": False, "error": f"{type(exc).__name__}: {exc}"}))
        return 1


if __name__ == "__main__":
    raise SystemExit(main(sys.argv))
