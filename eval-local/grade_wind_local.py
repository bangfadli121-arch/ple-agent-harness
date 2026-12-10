#!/usr/bin/env python3
"""Local proxy grader for the wind-diaphragm-shear mini-eval run.

This is NOT the official score. The official grader (paper_score.py /
test.sh under tasks/<id>/tests/) is NEVER read, per fair play. This script
only checks what any engineer can check from the deliverable itself:
package completeness, file parseability, sheet/column structure, cost
arithmetic, and register citations against the corpus the agent was given.

Score = weighted mean of the checks below (0.0-1.0). Report it as
"LOCAL proxy" everywhere — never as the task's official score.

Usage:
  python3 grade_wind_local.py --workdir /filesystem/final_batch4__structural_task5_wind_diaphragm_shear__blind \
      --corpus eval-local/tasks/wind-diaphragm-shear/files
"""

import argparse
import io
import json
import os
import re
import sys
import zipfile

EXPECTED_FILES = [
    "lateral_schedule.xlsx",
    "diaphragm_plan.dxf",
    "constraint_register.xlsx",
    "calculations.pdf",
    "design_basis.md",
]

SCHEDULE_SHEETS = {
    "DeckZones": ["zone_id", "deck_code", "G_prime_used_kip_per_in",
                  "capacity_asd_plf", "area_sf", "cost_usd"],
    "ChordSchedule": ["chord_id", "section_code", "length_ft", "cost_usd"],
    "Piers": ["pier_id", "panel", "line", "s0_ft", "s1_ft", "width_ft",
              "thickness_in", "top_z_ft", "k_kip_per_in", "embeds", "tiedown"],
    "ShearWalls": ["scenario", "line", "line_load_plf", "reaction_kips"],
    "Diaphragm": ["scenario", "line", "station_frac", "unit_shear_plf"],
    "Chords": ["scenario", "chord_id", "force_kips"],
    "Drift": ["scenario", "direction", "deflection_in"],
    "Convergence": ["level", "mesh_size_ft", "elements", "max_unit_shear_plf",
                    "key_reaction_kips"],
    "Cost": ["item", "quantity", "unit_cost_usd", "total_usd"],
}

REGISTER_COLS = ["document", "clause", "requirement", "value", "units", "items"]


def norm(s):
    return re.sub(r"\s+", " ", str(s or "")).strip().lower()


def corpus_texts(corpus_dir):
    """filename (basename) -> extractable text (best effort, stdlib + pypdf)."""
    texts = {}
    try:
        import pypdf
    except ImportError:
        pypdf = None
    for root, _, files in os.walk(corpus_dir):
        for fn in files:
            full = os.path.join(root, fn)
            try:
                if fn.lower().endswith(".pdf") and pypdf is not None:
                    reader = pypdf.PdfReader(full)
                    texts[fn] = "\n".join((p.extract_text() or "") for p in reader.pages)
                elif fn.lower().endswith((".docx", ".xlsx")):
                    with zipfile.ZipFile(full) as z:
                        texts[fn] = "\n".join(
                            z.read(n).decode("utf-8", "replace")
                            for n in z.namelist() if n.endswith(".xml"))
                else:
                    with open(full, encoding="utf-8", errors="replace") as f:
                        texts[fn] = f.read()
            except Exception:
                texts[fn] = ""
    return texts


def check_register(zipf, corpus):
    """Register citation check (light version of the scored rules).

    A row is wrong when: its document is not in the corpus, its clause
    string does not appear in that document's text, or it cites a
    SUPERSEDED revision / another building's study. Precision =
    1 - wrong/claimed; the register is void below 0.60. At most 150 rows.
    (Number-vs-clause contradiction is NOT checked here — too deep for a
    local proxy; noted as a limitation.)
    """
    import openpyxl
    # FIX (bug 1): ZipExtFile is not seekable — openpyxl needs a seekable
    # stream, so read the member into a BytesIO first.
    wb = openpyxl.load_workbook(
        io.BytesIO(zipf.read("constraint_register.xlsx")),
        data_only=True, read_only=True)
    if "Register" not in wb.sheetnames:
        return False, "no Register sheet", 0, 0
    ws = wb["Register"]
    rows = list(ws.iter_rows(values_only=True))
    if not rows:
        return False, "Register is empty", 0, 0
    header = [norm(c) for c in rows[0]]
    if header != REGISTER_COLS:
        return False, f"Register header {header} != {REGISTER_COLS}", 0, 0
    data = [r for r in rows[1:] if any(c not in (None, "") for c in r)]
    claimed = min(len(data), 150)
    wrong = 0
    wrong_examples = []
    # FIX (bug 3): corpus keys are raw filenames (case-sensitive) but the
    # register's document names are norm()'d (lowercased) before lookup,
    # so every row looked like "doc not in corpus". Normalise both sides.
    corpus = {norm(k): v for k, v in corpus.items()}
    for r in data[:150]:
        doc, clause = norm(r[0]), norm(r[1])
        bad = None
        if doc not in corpus:
            bad = f"doc not in corpus: {r[0]}"
        elif "superseded" in doc or "superseeded" in doc:
            bad = f"superseded revision: {r[0]}"
        elif clause and clause not in norm(corpus[doc]):
            bad = f"clause {r[1]!r} not found in {r[0]}"
        if bad:
            wrong += 1
            if len(wrong_examples) < 5:
                wrong_examples.append(bad)
    precision = 1.0 - (wrong / claimed if claimed else 0)
    detail = (f"{claimed} rows judged, {wrong} wrong, precision {precision:.3f}"
              + (f"; e.g. {wrong_examples}" if wrong_examples else ""))
    return precision >= 0.60, detail, claimed, wrong


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--workdir", required=True)
    ap.add_argument("--corpus", required=True)
    ap.add_argument("--out", default=None)
    args = ap.parse_args()
    workdir = args.workdir
    checks = []

    def add(name, weight, ok, detail):
        checks.append({"name": name, "weight": weight, "ok": bool(ok),
                       "detail": str(detail)[:500]})

    zpath = os.path.join(workdir, "output", "submission.zip")
    if not os.path.isfile(zpath) or os.path.getsize(zpath) == 0:
        add("submission.zip exists", 2, False, "missing or empty")
        result = {"score": 0.0, "checks": checks,
                  "note": "LOCAL proxy only — not the official score"}
        print(json.dumps(result, indent=2))
        return 0
    add("submission.zip exists", 2, True, f"{os.path.getsize(zpath)} bytes")

    import openpyxl
    import ezdxf

    with zipfile.ZipFile(zpath) as z:
        names = z.namelist()
    missing = [f for f in EXPECTED_FILES if f not in names]
    extra = [n for n in names if n not in EXPECTED_FILES]
    add("exactly the 5 required files", 2, not missing,
        f"missing={missing} extra={extra}" if (missing or extra) else "all 5 present")
    if missing:
        result = {"score": 0.0, "checks": checks,
                  "note": "LOCAL proxy only — not the official score"}
        print(json.dumps(result, indent=2))
        return 0

    with zipfile.ZipFile(zpath) as z:
        # lateral_schedule.xlsx structure
        try:
            # FIX (bug 1): ZipExtFile is not seekable — openpyxl needs a
            # seekable stream, so read the member into a BytesIO first.
            wb = openpyxl.load_workbook(
                io.BytesIO(z.read("lateral_schedule.xlsx")),
                data_only=True, read_only=True)
            bad_sheets = []
            row_counts = {}
            for sheet, cols in SCHEDULE_SHEETS.items():
                if sheet not in wb.sheetnames:
                    bad_sheets.append(f"{sheet} (missing sheet)")
                    continue
                ws = wb[sheet]
                rows = list(ws.iter_rows(values_only=True))
                header = [norm(c) for c in rows[0]] if rows else []
                # FIX (bug 4): the header is norm()'d (lowercased) but the
                # expected columns were compared raw, so any column with
                # an uppercase letter (e.g. G_prime_...) never matched.
                if header != [norm(c) for c in cols]:
                    bad_sheets.append(f"{sheet} (header {header})")
                row_counts[sheet] = max(0, len(rows) - 1)
            add("lateral_schedule.xlsx: 9 sheets + columns", 3, not bad_sheets,
                f"row counts {row_counts}" if not bad_sheets else "; ".join(bad_sheets))
            # Cost arithmetic
            try:
                ws = wb["Cost"]
                rows = list(ws.iter_rows(values_only=True))[1:]
                total = sum(float(r[3] or 0) for r in rows if r[3] is not None)
                items = [(r[0], float(r[1] or 0), float(r[2] or 0), float(r[3] or 0))
                         for r in rows]
                arith = all(abs(q * u - t) < 0.02 for _, q, u, t in items)
                add("Cost sheet: quantity*unit == total per row", 1, arith,
                    f"{len(items)} items, sum ${total:,.2f}")
            except Exception as exc:
                add("Cost sheet: quantity*unit == total per row", 1, False, str(exc))
            # row-count sanity
            sane = all(row_counts.get(s, 0) >= 1 for s in
                       ("DeckZones", "ChordSchedule", "Piers", "ShearWalls", "Diaphragm"))
            add("schedule sheets have >=1 data row", 1, sane, str(row_counts))
        except Exception as exc:
            add("lateral_schedule.xlsx: 9 sheets + columns", 3, False, str(exc))
            add("Cost sheet: quantity*unit == total per row", 1, False, "skipped")
            add("schedule sheets have >=1 data row", 1, False, "skipped")
        # diaphragm_plan.dxf
        try:
            # FIX (bug 2): ezdxf.readfile() on a ZipExtFile fails (not a
            # path, not seekable) and the BytesIO fallback used ezdxf.read
            # on raw bytes — ezdxf.read needs a TEXT stream. Read the
            # member into a BytesIO wrapped in a TextIOWrapper.
            doc = ezdxf.read(
                io.TextIOWrapper(io.BytesIO(z.read("diaphragm_plan.dxf"))))
            n_ent = len(list(doc.modelspace()))
            add("diaphragm_plan.dxf parses", 2, n_ent > 0, f"{n_ent} entities")
        except Exception as exc:
            add("diaphragm_plan.dxf parses", 2, False, str(exc)[:300])
        # constraint_register.xlsx + citations
        try:
            corpus = corpus_texts(args.corpus)
            ok, detail, claimed, wrong = check_register(z, corpus)
            add("constraint_register.xlsx parses + Register columns", 2, True,
                f"{claimed} rows judged")
            add("register precision >= 0.60 (citation check)", 3, ok, detail)
        except Exception as exc:
            add("constraint_register.xlsx parses + Register columns", 2, False, str(exc)[:300])
            add("register precision >= 0.60 (citation check)", 3, False, "skipped")
        # calculations.pdf
        try:
            import pypdf
            data = z.read("calculations.pdf")
            reader = pypdf.PdfReader(__import__("io").BytesIO(data))
            npages = len(reader.pages)
            text_len = sum(len((p.extract_text() or "")) for p in reader.pages)
            add("calculations.pdf parses", 2, npages >= 1 and text_len > 200,
                f"{npages} pages, {text_len} chars of text")
        except Exception as exc:
            add("calculations.pdf parses", 2, False, str(exc)[:300])
        # design_basis.md
        try:
            data = z.read("design_basis.md").decode("utf-8", "replace")
            add("design_basis.md non-empty", 1, len(data.strip()) > 200,
                f"{len(data)} chars")
        except Exception as exc:
            add("design_basis.md non-empty", 1, False, str(exc)[:300])

    total_w = sum(c["weight"] for c in checks) or 1
    score = sum(c["weight"] for c in checks if c["ok"]) / total_w
    result = {"score": round(score, 4), "checks": checks,
              "note": ("LOCAL proxy only — checks package completeness, parseability, "
                       "structure, cost arithmetic and register citations. NOT the "
                       "official paper_score.py (grader never read); official scoring "
                       "also re-analyses the design, which this cannot do.")}
    if args.out:
        with open(args.out, "w") as f:
            json.dump(result, f, indent=2)
    print(json.dumps(result, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
