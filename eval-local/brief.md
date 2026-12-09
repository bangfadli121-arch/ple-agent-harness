# BRIEF — Building A2 wind diaphragm & shear walls (wind-diaphragm-shear)

Lateral package, data hall, Northern Divide Data Campus, MT.
Work ONLY from this brief; open a source only to spot-check ONE number. Full tables in
`runs/wind-m2-5/scripts/parsed_data.json` (315 Cp, 63 panels, 12 zones, 16 deck, 10 chord) and
`runs/wind-m2-5/panel_data.json` (63 as-built panels).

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
- Ke=exp(−0.0000362·zg), zg=3940 → Ke=0.8671. q(z)=0.00256·Kz·Kzt·Kd·Ke·V², Kz=2.01·(z/900)^(2/9.5),
  z≥15 ft. q_h (z=28, deck)=28.75 psf; q_p(31)=29.37; q_p(36)=30.31 psf.
  Wall p=q_h·Cp; parapet p=q_p·GCpn.
- Cp: `project/40_wind/WT-2026-07_Cp_by_azimuth.csv` (2,520 rows), full table in `cp_dict`. Bands B1 0–7, B2 7–14, B3 14–21, B4 21–28 ft, P = parapet strip; azimuths 0/45/90/135/180/225/270/315° (FROM,
  clockwise from N); patch = FULL panel length.
| band | min | max |
|---|---|---|
| B1 | -1.0546 | 0.6368 |
| B2 | -1.0623 | 0.7056 |
| B3 | -1.0868 | 0.8004 |
| B4 | -1.0699 | 0.8996 |
| P | -1.0000 | 1.5000 |
- Parapet GCpn (net, both faces, P rows): +1.5 windward, −1.0 leeward, 0.0 at 90°/270° (WT §6.3 — use CSV). Re-entrant suction already IN the Cp (§6.2).
- Scenarios (§4.5): W01–W08: azimuths 000/045/090/135/180/225/270/315 full pressure. W09/W10: 000° ±0.15B;
  W11/W12: 090° ±0.15B torsional: line loads ×0.75 + M_T=e·B·|F| (B=240 N/S, 180 E/W), nodal forces ∝ trib.
  area × r, ⊥ to r, moment=M_T. Lines: S (y=0), E (x=240), N1 (y=180), W (x=0),
  N2 (y=140), E2 (x=180); load acts along the INWARD normal (§6.5).

## 4. Geometry — AS-BUILT governs (§5.3); the 2024 drawings are NOT the building

- Roof outline (A-101 RevC): L-shape (0,0)-(240,0)-(240,140)-(180,140)-(180,180)-(0,180); gross 40,800 sf;
  well x 100–140, y 100–130 (1,200 sf) → net 39,600 sf.
- Deck h=28 ft; parapet top 31 ft; screen-wall top 36 ft on N, x=96–168 ft (8 ft above deck).
- Panels: 63 as-built (IFC + PC-S02 Rev2; DXF P-PANEL 63). f'c 5000 psi, Ec 4030 ksi, G=0.40·Ec,
  150 pcf. 8 in except 7 ten-inch: S06, S08, S10, N203, N107, N108, N109.
| line | n | stations | top |
|---|---|---|---|
| S | 17 | 0..240 | 31 |
| W | 15 | 0..180 | 31 |
| N1 | 12 | 0..180 | 31/36 |
| N2 | 4 | 180..240 | 31 |
| E | 11 | 0..140 | 31 |
| E2 | 4 | 140..180 | 31 |
- 2024 schedule (PC-S01) also lists 63 panels, same marks/stations; TOPS differ only: N108–N111 31→36 ft
  (screen wall; never reissued).
- 2024 openings (10): S06/S08/S10/N203/N107/N108/N109 16×14 ft; E06 12×12 ft; W04/W12 4×8 ft. Pressures on GROSS area (§6.3).
- PLUS S14 field-cut opening (IFC S14-O1, missing from 2024): 8×12 ft, sill 0/head 12 ft, station 194.5–202.5 ft
  → legs 2.5 + 1.5 ft; 1.5 ft leg NEGLECTED (§5.4, <2.0 ft). Total 11.
- Piers (§5.4–5.5): openings split a panel into full-height legs; leg <2.0 ft → no stiffness, no shear. Leg =
  cantilever pier, fixed at foundation, free at deck, h = 28 ft: k = 1/(h³/(3EcI) + 1.2h/(GA))
  kip/in, I = tL³/12, A = tL (h,t,L in inches). Parapet: NO in-plane stiffness. Panel shear = Σ legs' shears. Joints transfer NO shear.
- Stability (§5.8, ASD 0.6D+0.6W): overturning = ASD panel shear × deck elevation; resisting = 0.6 × self-weight
  (GROSS area) × half length. Shortfall → T1 tie-down (88 kips ASD, lever arm = panel length).

## 5. Deck zones, catalogue, framing

- 12 zones S-201 (60×60 grid). Net sf: Z11–Z13/Z21/Z31/Z41/Z42 3600; Z22/Z32 3200; Z23/Z33 3400;
  Z43 1200; total 39,600.
- ONE deck type per zone (§7.1); ≤ 4 distinct types on the roof (OBD §4.6).
- Deck catalogue CDS-B36 (full table + $/sf in `deck_catalogue`; code = gauge-pattern-sidelaps;
  nominal plf / G'):
D22-36/4-2 980/17.8, D22-36/4-4 1240/22.9
D22-36/7-2 1610/25.4, D22-36/7-4 1980/32.6
D20-36/4-2 1290/21.6, D20-36/7-2 2050/30.9
D20-36/7-4 2530/39.7, D20-36/9-4 2980/46.1
D18-36/7-2 2640/38.2, D18-36/7-4 3280/49.4
D18-36/9-4 3870/57.8, D18-36/9-5 4210/63.5
D16-36/7-4 3910/58.9, D16-36/9-4 4620/69.3
D16-36/9-5 5060/76.4, D16-36/9-6 5390/82.1
- ASD capacity = nominal / omega_d, omega_d = 2.35 (CDS-B36 Note 2; LRFD phi_d = 0.80 NOT used). G' tabulated
  at 6 ft span; at 4 ft span ×1.15 — stiffness ONLY, never strength (Note 4). Deck spans 6 ft generally;
  in Z22 joists doubled (4 ft o.c.) → span 4 ft → G' ×1.15 in Z22.
- Framing (SJ-201): 26K9 joists N-S, 5 ft o.c., 40/60 ft, A=2.4 in²; W24x62 girders E-W, 40 ft o.c., 40 ft,
  A=4.0 in². Smeared rigidity (§9.2, Es=29,000 ksi): EAx=2900 kip/ft; EAy=13920 kip/ft.
  Deck: NO axial rigidity.

## 6. Chords, collectors, connections

- Chord/collector lines, S-201 (`chords` + `collectors`; one bar per mesh interval, §9.3). C- = chord,
  K-/O- = collector; lengths ft:
C-S 180, C-N1 60, C-N2 140, C-E 40, C-E2 180, K-N2 140, K-E2 40, O-S 40, O-N 30, O-W 30
  K-lines drag shear into the generator-yard walls; O-lines carry shear around the well (§10.3). ONE section
  per line over its full length (§10.1).
- Chord sections KRS-CH (ASD allowables include the safety factor — compare directly; area in²,
  allow T/C kips; wt plf = 3.4 × area):
PL3x3/8 1.125, 34/20, PL4x3/8 1.5, 45/27
PL5x1/2 2.5, 75/45, PL6x1/2 3, 90/54
PL8x1/2 4, 120/72, PL8x5/8 5, 150/90
PL10x5/8 6.25, 188/113, PL10x3/4 7.5, 225/135
PL12x3/4 9, 270/162, PL12x1 12, 360/216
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
