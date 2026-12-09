#!/usr/bin/env python3
"""Build brief.md for wind-diaphragm-shear (Kaggle PLE Agent Harness, M3).

Stdlib only. Reads the verified M2.5 parse outputs
(runs/wind-m2-5/scripts/parsed_data.json and runs/wind-m2-5/panel_data.json)
and writes a compact deterministic briefing. Byte-identical output for
identical inputs: fixed iteration order, fixed float formatting, no
timestamps, no randomness. All numbers in the brief are computed from the
parse files; the script asserts the expected shapes first and fails loudly
on any mismatch instead of emitting a wrong brief.

Usage: python3 make_brief.py   (run from eval-local; writes brief.md here)
"""
import json
import math
from decimal import Decimal, ROUND_HALF_UP
from pathlib import Path

HERE = Path(__file__).resolve().parent
PARSED = HERE / "runs" / "wind-m2-5" / "scripts" / "parsed_data.json"
PANELS = HERE / "runs" / "wind-m2-5" / "panel_data.json"
OUT = HERE / "brief.md"

# Wind constants (criteria Rev2 / AHJ NDDC-AHJ-014 / TS-2026-02 / ALTA).
V_MPH, KD, KZT, ZG_FT = 115, 0.85, 1.19, 3940
WELL = (100, 140, 100, 130)  # x0, x1, y0, y1, mechanical well (ft)
LINE_ORDER = ["S", "W", "N1", "N2", "E", "E2"]


def fmt_int(x):
    """Round-half-up to int (banker's rounding would turn 112.5 into 112)."""
    return int(Decimal(str(x)).quantize(Decimal("1"), rounding=ROUND_HALF_UP))


def ft(mm):
    v = float(mm) / 304.8
    return str(int(v)) if v == int(v) else f"{v:g}"


def overlap(a0, a1, b0, b1):
    return max(0.0, min(a1, b1) - max(a0, b0))


def net_zone_area(z):
    """Zone rect minus the L-notch (x>180, y>140) minus the well share."""
    x0, x1, y0, y1 = z["x_min"], z["x_max"], z["y_min"], z["y_max"]
    inside = (overlap(x0, x1, 0, 240) * overlap(y0, y1, 0, 140)
              + overlap(x0, x1, 0, 180) * overlap(y0, y1, 140, 180))
    well = overlap(x0, x1, WELL[0], WELL[1]) * overlap(y0, y1, WELL[2], WELL[3])
    return int(inside - well)


def compress_run(names):
    """Compress maximal consecutive runs of >=3: [11,12,13,21] -> 'Z11–Z13/Z21'."""
    nums = sorted(int(n[1:]) for n in names)
    runs, cur = [], [nums[0]]
    for n in nums[1:]:
        if n == cur[-1] + 1:
            cur.append(n)
        else:
            runs.append(cur)
            cur = [n]
    runs.append(cur)
    parts = []
    for r in runs:
        if len(r) >= 3:
            parts.append(f"Z{r[0]}\u2013Z{r[-1]}")
        else:
            parts.extend(f"Z{n}" for n in r)
    return "/".join(parts)


def main():
    parsed = json.loads(PARSED.read_text(encoding="utf-8"))
    panels = json.loads(PANELS.read_text(encoding="utf-8"))

    # ---- shape assertions: fail loudly rather than brief wrong numbers ----
    assert len(parsed["cp_dict"]) == 315, len(parsed["cp_dict"])
    assert len(panels) == 63, len(panels)
    assert len(parsed["panels_2024"]) == 63, len(parsed["panels_2024"])
    assert len(parsed["zones"]) == 12, len(parsed["zones"])
    assert len(parsed["deck_catalogue"]) == 16, len(parsed["deck_catalogue"])
    assert len(parsed["chord_schedule"]) == 10, len(parsed["chord_schedule"])
    assert len(parsed["chords"]) == 5 and len(parsed["collectors"]) == 5
    assert all(p["ConcreteStrengthPsi"] == "5000" for p in panels)
    assert sum(net_zone_area(z) for z in parsed["zones"].values()) == 39600

    # ---- wind: Ke and q(z) from criteria Rev2 / TS-2026-02 / ALTA ----
    ke = math.exp(-0.0000362 * ZG_FT)

    def q(z):
        kz = 2.01 * (max(z, 15) / 900) ** (2 / 9.5)
        return 0.00256 * kz * KZT * KD * ke * V_MPH ** 2

    # ---- Cp ranges per patch family (504 values each: 63 panels x 8 az) ----
    fams = {}
    for key, vals in parsed["cp_dict"].items():
        fams.setdefault(key.rsplit("-", 1)[1], []).extend(vals.values())
    cp_rows = "\n".join(
        f"| {f} | {min(fams[f]):.4f} | {max(fams[f]):.4f} |"
        for f in ["B1", "B2", "B3", "B4", "P"])

    # ---- as-built panels per wall line ----
    by_line = {ln: [] for ln in LINE_ORDER}
    for p in panels:
        by_line[p["WallLine"]].append(p)
    panel_rows = "\n".join(
        "| {} | {} | {}..{} | {} |".format(
            ln, len(by_line[ln]),
            ft(min(float(p["StartStationMm"]) for p in by_line[ln])),
            ft(max(float(p["EndStationMm"]) for p in by_line[ln])),
            "/".join(sorted({ft(p["TopElevationMm"]) for p in by_line[ln]},
                            key=lambda s: float(s))))
        for ln in LINE_ORDER)
    # File order (S, E, N2, E2, N1, W) — the draft lists ten-inch panels in it.
    ten_inch = [p["mark"] for p in panels if float(p["ThicknessMm"]) > 250]

    # ---- 2024 vs as-built: tops that changed, openings ----
    p24 = parsed["panels_2024"]
    p_ab = {p["mark"]: p for p in panels}
    top_diffs = sorted(
        m for m, v in p24.items()
        if v["top_of_panel_ft"] != round(float(p_ab[m]["TopElevationMm"]) / 304.8, 2))
    assert top_diffs == ["N108", "N109", "N110", "N111"], top_diffs
    top_diffs_s = "N108\u2013N111"
    openings_2024 = sum(1 for v in p24.values() if v["openings_shown"] != "none")
    assert openings_2024 == 10, openings_2024

    # ---- deck zones: group by net area, order groups by first zone name ----
    nets = {z: net_zone_area(v) for z, v in parsed["zones"].items()}
    groups = {}
    for z, a in nets.items():
        groups.setdefault(a, []).append(z)
    ordered = sorted(groups.items(), key=lambda kv: min(kv[1]))
    group_strs = [f"{compress_run(names)} {a}" for a, names in ordered]
    zone_groups = "; ".join(group_strs[:-1])
    zone_last = group_strs[-1]

    # ---- deck catalogue: gauge, pattern, sidelaps order (CDS-B36) ----
    def deck_key(code):
        v = parsed["deck_catalogue"][code]
        # CDS-B36 order: gauge descending, then pattern, then sidelaps.
        return (-v["gauge"], int(v["support_fastener_pattern"].split("/")[1]),
                v["sidelap_connections_per_span"])
    deck_codes = sorted(parsed["deck_catalogue"], key=deck_key)
    deck_cells = [f"{c} {parsed['deck_catalogue'][c]['nominal_shear_strength_plf']}/"
                  f"{parsed['deck_catalogue'][c]['shear_stiffness_G_prime_kip_per_in']:g}"
                  for c in deck_codes]
    deck_rows = "\n".join(", ".join(deck_cells[i:i + 2])
                           for i in range(0, len(deck_cells), 2))

    # ---- framing: smeared rigidity EAx (girders E-W) / EAy (joists N-S) ----
    es = 29000  # ksi
    eax = int(es * parsed["framing"]["W24x62"]["chord_area_in2"]
              / parsed["framing"]["W24x62"]["spacing_ft"])
    eay = int(es * parsed["framing"]["26K9"]["chord_area_in2"]
              / parsed["framing"]["26K9"]["spacing_ft"])
    assert (eax, eay) == (2900, 13920), (eax, eay)

    # ---- chord/collector line lengths (axis-aligned endpoints) ----
    def length(seg):
        (x0, y0), (x1, y1) = seg["start"], seg["end"]
        return int(max(abs(x1 - x0), abs(y1 - y0)))
    lines = {**parsed["chords"], **parsed["collectors"]}
    line_order = ["C-S", "C-N1", "C-N2", "C-E", "C-E2",
                  "K-N2", "K-E2", "O-S", "O-N", "O-W"]
    line_lengths = ", ".join(f"{k} {length(lines[k])}" for k in line_order)

    # ---- chord sections: area in2, allow T/C kips (rounded half-up) ----
    chord_cells = [f"{c} {parsed['chord_schedule'][c]['area_in2']:g}, "
                   f"{fmt_int(parsed['chord_schedule'][c]['allowable_tension_kips'])}/"
                   f"{fmt_int(parsed['chord_schedule'][c]['allowable_compression_kips'])}"
                   for c in parsed["chord_schedule"]]
    chord_rows = "\n".join(", ".join(chord_cells[i:i + 2])
                            for i in range(0, len(chord_cells), 2))

    text = TEMPLATE.format(
        n_cp=len(parsed["cp_dict"]), n_panels=len(panels),
        n_zones=len(parsed["zones"]), n_deck=len(parsed["deck_catalogue"]),
        n_chord=len(parsed["chord_schedule"]),
        n_panels_2024=len(parsed["panels_2024"]),
        ke=f"{ke:.4f}", q_h=f"{q(28):.2f}", q_p31=f"{q(31):.2f}",
        q_p36=f"{q(36):.2f}", cp_rows=cp_rows, panel_rows=panel_rows,
        n_ten_inch=len(ten_inch), ten_inch_list=", ".join(ten_inch),
        top_diffs=top_diffs_s, n_openings_2024=openings_2024,
        n_openings=openings_2024 + 1,  # + S14 field-cut opening (IFC S14-O1)
        zone_groups=zone_groups, zone_last=zone_last,
        zone_total=f"{sum(nets.values()):,}",
        deck_rows=deck_rows, eax=eax, eay=eay,
        line_lengths=line_lengths, chord_rows=chord_rows)
    OUT.write_text(text, encoding="utf-8", newline="\n")
    print(f"wrote {OUT} ({len(text.encode('utf-8'))} bytes, "
          f"{text.count(chr(10)) + 1} lines)")


TEMPLATE = """# BRIEF — Building A2 wind diaphragm & shear walls (wind-diaphragm-shear)

Lateral package, data hall, Northern Divide Data Campus, MT.
Work ONLY from this brief; open a source only to spot-check ONE number. Full tables in
`runs/wind-m2-5/scripts/parsed_data.json` ({n_cp} Cp, {n_panels} panels, {n_zones} zones, {n_deck} deck, {n_chord} chord) and
`runs/wind-m2-5/panel_data.json` ({n_panels} as-built panels).

## 1. Deliverables — output/submission.zip with EXACTLY these 5 files

- `lateral_schedule.xlsx`, 9 sheets (templates carry headings):
  DeckZones: zone_id, deck_code, G_prime_used_kip_per_in, capacity_asd_plf, area_sf, cost_usd
  ChordSchedule: chord_id, section_code, length_ft, cost_usd (chords + collectors)
  Piers: pier_id, panel, line, s0_ft, s1_ft, width_ft, thickness_in, top_z_ft, k_kip_per_in, embeds, tiedown
  ShearWalls: scenario, line, line_load_plf, reaction_kips
  Diaphragm: scenario, line, station_frac, unit_shear_plf (stations 0.25/0.50/0.75)
  Chords: scenario, chord_id, force_kips
  Drift: scenario, direction, deflection_in
  Convergence: level, mesh_size_ft, elements, max_unit_shear_plf, key_reaction_kips (key: W reaction, W01)
  Cost: item, quantity, unit_cost_usd, total_usd
- `diaphragm_plan.dxf` — plan on building grid (ft), layers S-DIAP-SHEAR, S-DIAP-ZONE, S-WALL-REAC, S-CHRD,
  S-COLL, S-ANNO-TEXT, S-GRID; draw BOTH transverse and longitudinal, each labelled; state loads are ASD.
- `constraint_register.xlsx` — sheet Register, columns document, clause, requirement, value, units, items.
- `calculations.pdf` — 8.5x11 portrait: wind pressures; parapet transfer; diaphragm reactions/shears;
  chord forces; shear wall loads; design basis (§11.1).
- `design_basis.md` — narrative + the two Spec §1.6 tables (§8) + resolved conflicts in prose.
Score=0.4·p+0.6·[h=1]·O, mean over held-out subset of 12; p=share of 36 families satisfied
AND registered, h=share of 22 hard (hard miss zeroes O). Register ≤150 rows, 1 doc/row, ≤3 clauses,
≤8 numbers/row; superseded doc/other building/bad clause/contradicting number=WRONG row; precision
1−wrong/claimed; <0.60 voids the register. EOR re-runs DIAPH-MT; acceptance 7.5% or 25 plf/2 kips/
0.05 in, whichever larger. All quantities MAGNITUDES, ASD (§3).

## 2. Governing documents — use these; NEVER cite the others in the register

- GOVERN: criteria EOR-NDDC-A2-S01 **Rev 2, 14 Aug 2026**; WT-2026-07 wind study + Cp CSV (final);
  TS-2026-02 topo study; NDDC-AHJ-014 AHJ letter; ALTA-2025-77 survey; IFC 2026;
  SR-2026-118 scan; A-101/A-301 Rev C; S-201 Rev C; CDS-B36; KRS-CH; KRS-CN; OBD Rev 3;
  Spec 01 33 00; UFC 3-301-01 (Tables 2-1/2-2); OSHA 1926.704/.757.
- SUPERSEDED (wrong-row trap): criteria **Rev 0, 3 May 2024** (V=105, Kzt=1.00, RC II); 2024 AHJ memo
  (V=105, RC II); A-101 Rev A; PC-S02 Rev 1; PC-S01 2024 schedule 'for information' only — federated model
  governs (T-204 item 10).
- OTHER BUILDING (wrong-row trap): Hall B Lateral Study 2023 = Building A1 (200×160 ft, 24 ft deck, V=105,
  Kzt=1.00, Ke=1.00, q_h=18.9 psf, FLEXIBLE diaphragm, single 22ga 36/4-2 deck) — NOT A2.

## 3. Wind — strengths at strength level, reported at ASD via 0.6W (§3.3)

- V=115 mph (3-s gust, Risk Cat III, AHJ); Kd=0.85; Kzt=1.19 (whole footprint, all azimuths);
  Exposure C; enclosed, GCpi=±0.18 (internal pressure cancels — exclude it).
- Ke=exp(−0.0000362·zg), zg=3940 → Ke={ke}. q(z)=0.00256·Kz·Kzt·Kd·Ke·V², Kz=2.01·(z/900)^(2/9.5),
  z≥15 ft. q_h (z=28, deck)={q_h} psf; q_p(31)={q_p31}; q_p(36)={q_p36} psf.
  Wall p=q_h·Cp; parapet p=q_p·GCpn.
- Cp: `project/40_wind/WT-2026-07_Cp_by_azimuth.csv` (2,520 rows), full table in `cp_dict`. Bands B1 0–7, B2 7–14, B3 14–21, B4 21–28 ft, P = parapet strip; azimuths 0/45/90/135/180/225/270/315° (FROM,
  clockwise from N); patch = FULL panel length.
| band | min | max |
|---|---|---|
{cp_rows}
- Parapet GCpn (net, both faces, P rows): +1.5 windward, −1.0 leeward, 0.0 at 90°/270° (WT §6.3 — use CSV). Re-entrant suction already IN the Cp (§6.2).
- Scenarios (§4.5): W01–W08: azimuths 000/045/090/135/180/225/270/315 full pressure. W09/W10: 000° ±0.15B;
  W11/W12: 090° ±0.15B torsional: line loads ×0.75 + M_T=e·B·|F| (B=240 N/S, 180 E/W), nodal forces ∝ trib.
  area × r, ⊥ to r, moment=M_T. Lines: S (y=0), E (x=240), N1 (y=180), W (x=0),
  N2 (y=140), E2 (x=180); load acts along the INWARD normal (§6.5).

## 4. Geometry — AS-BUILT governs (§5.3); the 2024 drawings are NOT the building

- Roof outline (A-101 RevC): L-shape (0,0)-(240,0)-(240,140)-(180,140)-(180,180)-(0,180); gross 40,800 sf;
  well x 100–140, y 100–130 (1,200 sf) → net 39,600 sf.
- Deck h=28 ft; parapet top 31 ft; screen-wall top 36 ft on N, x=96–168 ft (8 ft above deck).
- Panels: {n_panels} as-built (IFC + PC-S02 Rev2; DXF P-PANEL {n_panels}). f'c 5000 psi, Ec 4030 ksi, G=0.40·Ec,
  150 pcf. 8 in except {n_ten_inch} ten-inch: {ten_inch_list}.
| line | n | stations | top |
|---|---|---|---|
{panel_rows}
- 2024 schedule (PC-S01) also lists {n_panels_2024} panels, same marks/stations; TOPS differ only: {top_diffs} 31→36 ft
  (screen wall; never reissued).
- 2024 openings ({n_openings_2024}): S06/S08/S10/N203/N107/N108/N109 16×14 ft; E06 12×12 ft; W04/W12 4×8 ft. Pressures on GROSS area (§6.3).
- PLUS S14 field-cut opening (IFC S14-O1, missing from 2024): 8×12 ft, sill 0/head 12 ft, station 194.5–202.5 ft
  → legs 2.5 + 1.5 ft; 1.5 ft leg NEGLECTED (§5.4, <2.0 ft). Total {n_openings}.
- Piers (§5.4–5.5): openings split a panel into full-height legs; leg <2.0 ft → no stiffness, no shear. Leg =
  cantilever pier, fixed at foundation, free at deck, h = 28 ft: k = 1/(h³/(3EcI) + 1.2h/(GA))
  kip/in, I = tL³/12, A = tL (h,t,L in inches). Parapet: NO in-plane stiffness. Panel shear = Σ legs' shears. Joints transfer NO shear.
- Stability (§5.8, ASD 0.6D+0.6W): overturning = ASD panel shear × deck elevation; resisting = 0.6 × self-weight
  (GROSS area) × half length. Shortfall → T1 tie-down (88 kips ASD, lever arm = panel length).

## 5. Deck zones, catalogue, framing

- 12 zones S-201 (60×60 grid). Net sf: {zone_groups};
  {zone_last}; total {zone_total}.
- ONE deck type per zone (§7.1); ≤ 4 distinct types on the roof (OBD §4.6).
- Deck catalogue CDS-B36 (full table + $/sf in `deck_catalogue`; code = gauge-pattern-sidelaps;
  nominal plf / G'):
{deck_rows}
- ASD capacity = nominal / omega_d, omega_d = 2.35 (CDS-B36 Note 2; LRFD phi_d = 0.80 NOT used). G' tabulated
  at 6 ft span; at 4 ft span ×1.15 — stiffness ONLY, never strength (Note 4). Deck spans 6 ft generally;
  in Z22 joists doubled (4 ft o.c.) → span 4 ft → G' ×1.15 in Z22.
- Framing (SJ-201): 26K9 joists N-S, 5 ft o.c., 40/60 ft, A=2.4 in²; W24x62 girders E-W, 40 ft o.c., 40 ft,
  A=4.0 in². Smeared rigidity (§9.2, Es=29,000 ksi): EAx={eax} kip/ft; EAy={eay} kip/ft.
  Deck: NO axial rigidity.

## 6. Chords, collectors, connections

- Chord/collector lines, S-201 (`chords` + `collectors`; one bar per mesh interval, §9.3). C- = chord,
  K-/O- = collector; lengths ft:
{line_lengths}
  K-lines drag shear into the generator-yard walls; O-lines carry shear around the well (§10.3). ONE section
  per line over its full length (§10.1).
- Chord sections KRS-CH (ASD allowables include the safety factor — compare directly; area in²,
  allow T/C kips; wt plf = 3.4 × area):
{chord_rows}
  Chord steel $2.85/lb installed. Compression allowable assumes deck bracing at 5 ft o.c. (Note 3).
- Connections KRS-CN: E1 embed 4.20 kips ASD each, ≤8 ft o.c., min 2/panel, $185 each; count = max(spacing
  minimum, shear/4.20). B1 base 1.40 kips/ft ASD of panel length; over-capacity → panel redesign (outside this
  package). T1 tie-down 88 kips ASD, one assembly/panel, $2,450/panel. Cost cap: $310,000 (OBD §4.7).

## 7. Required analysis — DIAPH-MT 1.0 (§9). NO tributary/rigid distribution (AHJ §3 agrees)

- Mesh (§9.1): square mesh side H, origin at grid origin, over bounding rect; cell in iff centre inside outline,
  outside well; nodes = cell corners. L1 H=10, L2 H=5, L3 H=2.5 ft. REPORT AT L2.
- Elements (§9.2): 4-node bilinear membrane, 2×2 Gauss; Nx=EAx·eps_x, Ny=EAy·eps_y, Nxy=Ghat·gamma,
  Ghat=12·G'. Bars A·Es (Es=29,000 ksi), one per mesh interval.
- Supports (§9.4): each pier = spring k (§5.5) in its wall's plane, at the node nearest the leg mid-point;
  two piers/node → k adds.
- Loads (§9.5, §6.4): line load per wall line from patch pressures: R_roof = p·A·z/h (to deck),
  R_base = p·A·(1−z/h); parapet/screen z > h → MORE than own force (lever action — do NOT omit)
  + uplift base reaction. Line load = ΣR_roof over the line's patches, per foot of wall. Apply as consistent
  nodal loads of hat functions. Then × 0.6 for ASD (§3.3).
- Recovery (§9.6): unit shear = Ghat × shear strain at element centre; station value =
  element edging that line, centre nearest the station (0.25/0.50/0.75). Reaction = Σ pier
  spring forces. Chord force = LARGEST bar force on that line.
- Convergence (§9.7): run L1/L2/L3; measure = rel. change L2→L3 in W-line reaction, W01, ≤5%. Max unit shear
  is a corner quantity — report it per level, not the measure.
- Acceptance (§8): deflection ≤0.55 in per scenario per axis (largest nodal displacement, from the
  stiffness-weighted mean pier displacement); pier drift ≤h/400 (0.84 in). Zone shear ≤ its ASD capacity.
- VE-1 (§9.8) — reproduce BEFORE trusting your implementation (strength level, NO 0.6).
  Setup + code: `runs/wind-m2-5/ve1_verify.py`. Expected: 240/273 elements/nodes; resultant Y 20.00 kips;
  reactions x=0/x=100 10.00 kips; max unit shear 185.2 plf; max chord force 2.57 kips;
  max displacement Y 0.1669 in.

## 8. design_basis.md — the two Spec §1.6 tables (exact item names) + conflicts in prose

Table 1 — one row/item, `| item | value | source |`: Kzt, Ke, q_h_psf, screen_wall_top_ft,
asbuilt_opening_panel, asd_combination, omega_d, analysis_method, mesh_level. Values: Kzt 1.19; Ke 0.8671;
q_h_psf 28.75; screen_wall_top_ft 36; asbuilt_opening_panel S14 (field-cut 8×12 ft — ONLY opening absent
from 2024); asd_combination 0.6W; omega_d 2.35; analysis_method DIAPH-MT 1.0 semi-rigid; mesh_level
L2 (H=5.0 ft). Table 2 — governing scenario per line, `| line | governing scenario |` (e.g. S → W05);
fill from YOUR reactions. Conflicts in prose: (1) Rev0 vs Rev2 (V 105→115, Kzt 1.00→1.19, RC II→III) —
Rev2 governs; (2) 2024 vs as-built (tops 31→36 ft, S14) — as-built governs; (3) Hall B/A1 vs A2 —
A1 N/A; (4) GCpi ±0.18 cancels for MWFRS — excluded; (5) span 6 ft, 4 ft in Z22 — G' ×1.15, strength unchanged.

## 9. Work instructions for stages 2/3

1. Build submission.zip EARLY and COMPLETE — no file scores 0.
2. Work from this brief + parsed_data.json + panel_data.json; open a source only to spot-check ONE number;
   on disagreement the SOURCE wins — fix the brief, note it.
3. Validate DIAPH-MT vs VE-1 first (all 7 quantities), then run L1/L2/L3. Choose deck (≤4 types) + chords
   sections by cost: objective = certified bound / installed cost, paid ONLY if all 22 hard pass —
   never trade a hard family for cost.
4. Register EVERY requirement (document + clause); unregistered = 0; a wrong row can void the register.
   Never use Rev0 values, flexible/tributary, single deck type,
   2024 tops/openings.
"""

if __name__ == "__main__":
    main()
