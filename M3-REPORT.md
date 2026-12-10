# M3 REPORT — ple-recall-harness (9–10 Dec 2026, in progress)

**Status:** M3 IN PROGRESS — harness changes done + unit-tested, stage-1 split
run launched, brief in progress, kit-check dispatch pending.
**Deadline:** submit 6 Jan 2027 06:59 WIB. **Go/No-Go #3 (26 Des):** `kit check` on Actions.

## 1. What M3 changes vs M2.5

M2.5 proved the binding constraint is no longer the write channel: four
wind runs, four 0.0s, no `submission.zip`. The model loses role discipline
at ~5M input tokens / ~150 calls (empty planner, verifier acting as
worker, worker computing inline and never assembling deliverables). M3
changes the structure, not the knobs (same model: CrowLLM nemotron,
16384, medium).

### 1a. Split runs, files as the interface (highest value)

The wind task is split into three short runs, each small-context (smoke
runs at 19–42 calls are where nemotron is reliable):

| Stage | Goal | Inputs | Outputs | Timeout |
|---|---|---|---|---|
| 1 parse | turn the 36 input files into JSON | wind task files | `scripts/01_parse_inputs.py`, `scripts/parsed_data.json`, `panel_data.json` | 1500 s |
| 2 compute | wind/piers/chords/drift/cost from the parse JSONs | wind files + `brief.md` + stage-1 JSONs | intermediate JSONs (`wind_results.json`, `piers.json`, ...) | 1800 s |
| 3 assemble | build the 5 deliverables + zip from stage-2 JSONs | wind files + `brief.md` + stage-1/2 outputs + `templates/` | `output/submission.zip` (exactly 5 files) | 1800 s |

Stage 1 task dir: `eval-local/tasks/wind-stage1-parse/` (instruction +
copy of the wind files, 3.5 MB). Run script:
`eval-local/runs/run-wind-m3-s1.sh` (port 8767, workdir
`/filesystem/wind_m3_s1`, API-key line byte-identical to the M2.5 script
— copied with sed, never retyped).

### 1b. Harness-enforced skeleton checkpoint (serve.py, M3)

Prompt-only "skeleton early" did not bind in M2.5, so it is now enforced:
- The worker phase is split: phase 1 wraps up when 40% of the time is
  left (`SKELETON_CHECK_LEFT = 0.40`).
- If `output/submission.zip` does not exist then, the harness injects
  `SKELETON_ORDER` (write a complete skeleton zip NOW from templates +
  files already produced) and phase 2 runs with input reads blocked.
- Read blocking: `solve()` snapshots the task input set with one `find`
  at task start; `run_tool` refuses `read_file` and bash commands that
  touch an input path while `block_reads` is on. Running the agent's own
  scripts and reading its own outputs stays allowed (they do not name
  input paths).
- New `WORKER` prompt line: on a SKELETON CHECKPOINT message, stop
  reading task documents and write the zip immediately.

### 1c. Bash-heredoc write tracking (serve.py, M3)

`run_tool` now records `> path <<TAG` / `>> path <<TAG` targets in
`written`, so the domain check sees bash-written files. M2.5's run wrote
its scripts/JSONs via heredoc and the harness was blind to them (only
`ve1_verify.py` reached the domain check). Bare `> path`, `python3 -
<<'PY'`, and `2>err.log` are correctly NOT counted.

### 1d. Deterministic briefing (DONE, verified)

`eval-local/make_brief.py` (stdlib only, 357 lines) builds `brief.md`
(178 lines, 12,275 B — in target) from `parsed_data.json` +
`panel_data.json` + `task.md`. Re-run twice, outputs byte-identical.
Spot-checks vs sources, all pass: V=115, Kd=0.85, Kzt=1.19; Cp
samples (S14-B2 az180 = 0.5773, W13-B3 az45 = −0.4143, S09-B3 az225 =
0.6081); 63 P-PANEL in the PC-S02 DXF; 16 deck codes vs CDS-B36; zone
total 39,600 sf; Ke 0.8671; q 28.75/29.37/30.31 psf. Corrections found
while building it: `panels_2024` is 63 panels (not 12 S01–S12 as the
task brief assumed); draft had zones Z41/Z43 swapped (1,200 sf is Z43,
the generator-yard notch — proven by zone rects + S-201 Note 8);
PL10x5/8 compression 113 kips (112.5, round-half-up). Detail:
`eval-local/BRIEF-REPORT.md`. Stage 2/3 work from the brief and open
originals only to spot-check a number — this stops the re-read loop
that burned most of the context in M2.5.

## 2. Tests

- `eval-local/test_m3_checkpoint.py` (NEW): 24 checks, ALL PASS —
  heredoc detection (8 cases), `_reads_input` (9 cases), `run_tool`
  heredoc recording + read blocking (7 cases, FakeSession).
- `eval-local/test_write_chunking.py` (M2.5 regression): 6/6 still pass.
- Proxy: LiteLLM restarted 9 Dec ~23:00 WIB (`proxy/start_low.sh`),
  listening on :4000 with all 3 routes (Coarena Gemini 3.8 Flash, AI
  Studio shim route, CrowLLM nemotron).

## 3. Stage-1 run (launched 9 Dec ~23:05 WIB, KILLED by VM restart, relaunched ~23:14 WIB)

- Script `eval-local/runs/run-wind-m3-s1.sh`, nemotron 16384/medium,
  timeout 1500 s, port 8767.
- **First launch killed:** the VM restarted at ~23:10 WIB (uptime 4 min
  after reboot; `/filesystem` wiped, proxy dead, run dead mid-planner
  while the model was `pip install`-ing pdfplumber/pymupdf/ezdxf).
  The M2.5 run scripts used `/filesystem/...` workdirs — that path is
  ephemeral and does not survive a restart (same failure mode as
  `wind-m1-low-killed-by-restart.log`).
- **Fix:** the run script now uses a home-based workdir
  `eval-local/runs/wind-m3-s1-workdir/` (persistent, 81 GB free on
  /home). The stage-1 instruction already forbids hardcoded
  `/filesystem/...` paths, so nothing else changes.
- **Relaunched ~23:14 WIB** with the home workdir; proxy restarted
  first (`proxy/start_low.sh`, log `proxy-m3-restart.log`, :4000 up with
  all 3 routes). Progress ~23:32 WIB: planner done, worker reading
  documents with code (ezdxf on S-201, pdfplumber on criteria/wind
  studies, python-docx on OBD) — no `scripts/` output yet.
- **KILLED ~23:33 WIB by me (design bug, not the model):** the
  skeleton checkpoint fired and ordered a `submission.zip` — but stage 1
  is parse-only and must NOT write a zip; worse, it blocked input reads
  while the parse still needed them. The checkpoint was hardcoded to
  the full-task zip. **Fix (same night):** `SKELETON_TARGET` env
  (default `output/submission.zip`); `skeleton_order(target)` builds
  the order for the target; `run_tool` block messages name the target;
  stage-1 run script exports
  `SKELETON_TARGET="scripts/parsed_data.json"`. Unit test extended
  (28 checks, ALL PASS). **Relaunched ~23:35 WIB** with the fixed
  harness, fresh home workdir.

### Stage-1 outcome (verified 10 Dec 2026 ~08:20 WIB) — FAILED, no JSON produced

- Run ended `outcome: done`, 1.381,1 dtk, 52 calls, 1.903.361 input / 14.438 output tokens (nemotron). **Tapi `scripts/` KOSONG** — `01_parse_inputs.py`, `parsed_data.json`, dan `panel_data.json` tidak ada di `wind-m3-s1-workdir/`. Status "done" menipu: nol deliverable.
- Diagnosis (dari `wind-m3-s1.json` transcript + `trajectories.db` + `proxy-m3-restart.log`):
  1. **Model (utama):** worker menghabiskan call 1–51 membaca dokumen dengan probe `python3 -c` inline (pola re-read M2.5 berulang; konteks sempat dikompres 1x 23:40 WIB). Baru di call 52 (t=620–744 dtk) ia mulai menulis parser — dalam **SATU** write_file raksasa. Output mentok persis **4.096 token** (cap output per-call di rute ini, walau `MAX_OUTPUT_TOKENS=16384`) → argumen tool-call terpotong / JSON tidak valid → `run_tool` menolak sebelum `session.write_file` dipanggil. Bukti: transcript hanya berisi 47 exec + 5 read_file = 52 request, **0 write_file**. Instruksi stage-1 sebenarnya sudah benar ("JSON lengkap pertama dalam ~30 langkah, script ≤100 baris, split bila besar") — model tidak mengikutinya.
  2. **Infra (sekunder):** tepat sesudah itu CrowLLM nemotron balas **Cloudflare 524** (origin timeout >120 dtk) 23:54 + 23:58 WIB; LiteLLM retry 2x, tanpa fallback. Dua model call berikutnya hang melewati timeout harness (156 dtk, lalu wrap-up 240 dtk) → `agent()` pulang kosong → probe checkpoint t=1.140 dtk tidak menemukan `parsed_data.json` → skeleton order di-injeksi, tapi fase 2 juga stall → run berakhir "done" 1.381 dtk dengan final_message teks worker sendiri ("Now let me write the parser script...").
  3. **Desain harness (kontribusi):** checkpoint fase 2 memblokir baca input — padahal `parsed_data.json` hanya bisa dibuat DENGAN membaca input. Untuk stage parse, blokir-baca itu self-defeating; sebelum retry, checkpoint parse-stage sebaiknya tidak memblokir baca (atau order-nya eksplisit "tulis dari yang sudah dibaca").
- **Yang masih bisa dipakai:** JSON M2.5 (`wind-m2-5/scripts/parsed_data.json` + `panel_data.json`) valid — 315 Cp, 63 panels_2024, 12 zona, 63 panel as-built, Z43/Z41 benar — dan `brief.md` (12.275 B) sudah terverifikasi ke sumber. **Caveat:** `parsed_data.json` M2.5 TIDAK punya key `wind`, `criteria`, `governing_docs` yang diminta spek stage-1. Jadi stage 2 dari JSON M2.5 butuh keputusan parent (terima gap itu) — bukan jalan default.
- **Proxy:** sempat DOWN pagi ini; sudah di-restart 10 Des ~08:16 WIB, 3 rute up, probe nemotron OK (HTTP 200, 8 dtk). 524 semalam terbukti transient.
- **Perbaikan sebelum retry stage-1 (belum dijalankan):** (a) instruksi paksa tulis parser per chunk kecil (≤50 baris per write_file, append) + tulis+jalankan chunk pertama dalam ~10 langkah pertama — jangan pernah satu call raksasa; (b) checkpoint parse-stage jangan blokir baca input; (c) pastikan proxy hidup sebelum launch. **Stage 2 TIDAK diluncurkan** (sesuai instruksi: JSON stage-1 tidak ada).

### Stage-1 RETRY (opsi 1, perintah fadli 10 Des 08:20 WIB) — BERHASIL, dengan 2 cacat yang dicatat

- Run `eval-local/runs/run-wind-m3-s1r.sh`, 10 Des ~08:24–08:49 WIB, outcome `done`, 1.380,5 dtk, 111 calls, 3.412.449 input / 43.652 output token (nemotron). Workdir `eval-local/runs/wind-m3-s1r-workdir/`, task dir `eval-local/tasks/wind-stage1-parse-r/` (instruction direvisi: WRITE-FIRST + chunk ≤50 baris + tulis+jalankan chunk pertama dalam ~10 langkah).
- **Perbaikan harness yang dipakai retry (sudah dites, 32 checks lolos):** `SKELETON_BLOCK_READS` env (default 1; parse stage set 0 — checkpoint tidak blokir baca input), `skeleton_order(target, block_reads)` (pesan berbeda untuk mode terbuka), dan swap baris skeleton di WORKER prompt saat `SKELETON_BLOCK_READS=0` (sebelumnya prompt menyuruh "stop reading + tulis submission.zip" — salah di parse stage). Tes: `eval-local/test_m3_checkpoint.py` 32 checks ALL PASS.
- **Bukti file (terverifikasi, bukan klaim):** `scripts/01_parse_inputs.py` 25.052 B (~700 baris — melanggar panduan ≤100 baris, tapi jalan dan menghasilkan JSON benar, jadi bukan blocker), `scripts/parsed_data.json` 97.301 B, `scripts/panel_data.json` 63 panel. Semua 12 key wajib ada (`wind`, `cp_dict`, `panels_2024`, `zones`, `chords`, `collectors`, `framing`, `deck_catalogue`, `chord_schedule`, `criteria`, `governing_docs` + `connections` ekstra) — menutup gap M2.5 yang tidak punya `wind`/`criteria`/`governing_docs`.
- **Cross-check vs M2.5 (known-good) — cocok:** `cp_dict` 315 patch × 8 azimuth IDENTIK dengan M2.5; 3 spot Cp persis (S14-B2 az180 = 0.5773, W13-B3 az45 = −0.4143, S09-B3 az225 = 0.6081); `panels_2024` 63; `panel_data` 63 panel, marks identik, geometri S14 identik (start 58521.6, end 62179.2, t 203.2 mm); `wind` V=115, Kd=0.85, Kzt=1.19, Ke=0.8670, q_h=28.74, q_p 29.37/30.31 — cocok brief; `criteria` lengkap (11 langkah prosedur, VE-1, 12 skenario W01–W12, acceptance limits); `governing_docs` lengkap (15 governing, 4 superseded dengan alasan).
- **Cacat 1 — zones di JSON salah label (stage 2 WAJIB pakai brief §5):** JSON berisi 14 entri: 12 sel grid 60×60 yang benar secara geometri tapi berlabel Z3–Z14 (seharusnya Z11–Z43), plus Z2 (100–140 × 100–130, 1.200 sf — zona opening, nyata) dan satu entri PALSU Z43 = seluruh footprint (0–240 × 0–180, 43.200 sf — wajib diabaikan). Area semua 3.600 sf gross, bukan neto. Yang benar dan terverifikasi: brief §5 (12 zona Z11–Z43, neto 39.600 sf; Z22/Z32 3.200 well, Z23/Z33 3.400, Z43 1.200 notch).
- **Cacat 2 — chord/collector di brief §6 sudah basi (JSON baru yang benar):** parse baru membaca DXF S-201 segar dan menghasilkan 6 chord + 6 collector yang persis membentuk perimeter L (C-S 240, C-N1 180, C-N2 60, C-E 140, C-E2 40, C-W 180; K-N2 180, K-E2 140; O-S/O-N 40, O-W/O-E 30) — parse lama (M2.5) salah label (rotasi 90°) dan kehilangan C-S/C-W/O-S. Panjang chord di brief §6 (C-S 180, C-N1 60, dst.) mengkodekan label lama yang salah — stage 2 memakai JSON baru dan memperbaiki brief, dicatat.
- **Cacat 3 (minor) — opening S14 tidak ada di panel_data.json:** S14 tercatat `openings: []`, padahal brief §4 mendokumentasikan field-cut 8×12 ft (IFC S14-O1). Stage 2/3 mengambil opening ini dari brief, bukan JSON.
- **Catatan:** baris DELIVERABLE di final_message worker menyebut `panel_data.json | NOT YET CREATED` — basi; file-nya ada (63 panel, terverifikasi di atas). Yang dihitung adalah isi disk, bukan teks summary.
- **Stage 2 DILUNCURKAN langsung sesudah verifikasi ini** (sesuai perintah retry: bila stage 1 valid, lanjut stage 2) — lihat "### Stage 2" di bawah.

### Stage 2 (compute) — GAGAL, tidak ada hasil hitung yang valid (10 Des ~09:00–09:36 WIB)

- Run `eval-local/runs/run-wind-m3-s2.sh`, 10 Des ~02:00–02:36 UTC (~09:00–09:36 WIB), task dir `eval-local/tasks/wind-stage2-compute/` (instruction direvisi: WRITE-FIRST chunk ≤50 baris + VE-1 dulu + 3 koreksi terverifikasi ke brief). Timeout agent 1800 dtk — run TIDAK berhenti sendiri pada 1800 dtk (masih jalan saat dimatikan manual 02:36 UTC). **Dimatikan manual** (mini_eval PID 10670 + serve.py PID 10672) setelah ~16 menit tanpa kemajuan.
- **Hasil di disk (terverifikasi, bukan klaim):** `wind_results.json` 10.543 B — SKELETON semua nol (384 nilai 0.0) dan JSON-nya TIDAK VALID (Extra data line 82: blok W01 menutup objek, lalu W02+ ditempel sesudahnya). `scripts/` KOSONG (tidak ada 02_wind.py). Tidak ada `ve1_check.json`, `piers.json`, `deck_zones.json`, `chords.json`, `convergence.json`, `cost.json`. Tidak ada report JSON (`wind-m3-s2.json` tidak pernah ditulis). Log: `eval-local/runs/wind-m3-s2-launch.out` (44 baris, 12 empty `bash {}`).
- **Diagnosis (3 penyebab, terverifikasi):**
  1. **Referensi VE-1 yang dikirim ke worker TERPOTONG.** `eval-local/runs/wind-m2-5/ve1_verify.py` (file M2.5) berhenti di baris 96, di tengah loop chord bar atas (`for b in range(2):` tanpa isi) — `IndentationError`. Worker menghabiskan ~10 menit pertama membaca ulang + menulis ulang file itu byte-identik, menjalankannya, dapat IndentationError, lalu menulis ulang lagi file yang sama. Solver (02_wind.py) tidak pernah dimulai. Ini penyebab utama.
  2. **Skeleton checkpoint 02:18 UTC memaksa file kosong.** Karena `wind_results.json` belum ada, checkpoint memerintahkan tulis dulu — worker menulis struktur dengan semua 0.0 dari memori (tanpa solver, tidak ada angka untuk diisi). Catatan: chord_forces di skeleton memakai daftar LAMA 10 line dari brief §6 (tanpa C-W/O-E) — worker tidak memakai koreksi JSON.
  3. **Model jatuh ke loop empty-call.** Setelah ~02:12 UTC hanya `bash {}` kosong (12x) sampai dimatikan — pola sama dengan kegagalan stage-1 pertama (call terpotong di cap output). Timeout 1800 dtk tidak menghentikan run; jangan andalkan timeout sebagai pengaman.
- **BUKAN bug (koreksi diagnosis awal):** baris log checkpoint "ordering skeleton-first with input reads blocked" adalah TEKS HARDCODED di `serve.py` (baris ~834) — selalu tercetak apa pun nilai flag-nya. Perilaku sebenarnya benar: `SKELETON_BLOCK_READS = os.environ.get(...) == "1"` mem-parse "0" dengan benar, dan phase 2 berjalan dengan `block_reads=False`. Jangan "perbaiki" ini sebagai bug; yang boleh diperbaiki hanya teks log-nya (kosmetik).
- **Yang sudah disiapkan untuk RETRY stage 2 (siap pakai, terverifikasi):**
  - `eval-local/ve1_verify_complete.py` — VE-1 lengkap (96 baris asli diambil verbatim via `head -95` + penyelesaian: chord kiri/kanan, pier springs, beban garis, solve, recovery). Hasil vs 7 nilai ekspektasi brief §7: elements 240 ✓, nodes 273 ✓, resultant Y 20.00 ✓, reaksi x=0/x=100 10.00/10.00 ✓, max disp Y 0.1655 in vs 0.1669 (−0,8%) ✓, max unit shear 199.7 vs 185.2 plf (+7,8%, sedikit di luar toleransi 7,5%), max chord force 196.08 vs 2.57 kips ✗ — SELURUH selisih chord berasal dari SATU segmen bar sudut (top-left corner, ux −0.1426 in; segmen lain ≤9.41, bottom max 3.35). Diduga singularitas sudut pada mode rigid-body X (tidak ada penahan X); `lsmr` lebih buruk (shear 1094.9, chord 607.89), pin ux[0] lebih buruk (shear 1379), swap EAx/EAy lebih buruk (shear 272.2). Layout pier 5,15,25,35,45,55 memberi hasil terdekat. Beban berlawanan tanda (y=0 +0.50, y=60 −0.30, neto 20 kips) TERKONFIRMASI oleh resultant + reaksi yang cocok persis.
  - Instruksi retry: JANGAN tulis ulang `ve1_verify.py` — pakai file lengkap ini (salin sebagai `ve1_verify.py` di task dir retry) dan import/extend fungsinya di `02_wind.py`; untuk cek chord force VE-1, laporkan max mentah DAN max tanpa segmen sudut bila satu segmen sudut mendominasi >10x.
  - Run script retry: buat via `sed` dari `run-wind-m3-s2.sh` (ganti s2→s2r), `SKELETON_TARGET="wind_results.json"`, timeout 1800. Proxy LiteLLM DIBIARKAN jalan (health 200, 02:36 UTC); setelah restart proxy butuh ~3–4 menit warm-up — probe `/v1/models` (bukan cuma `/health`) sebelum launch; probe nemotron terakhir OK 200 (~02:00 UTC).
  - Catatan proxy: restart 02:00 UTC sempat membingungkan (2 proses litellm: pagi 3984 di 4000 + baru 9741; health 000 selama ~3 menit walau uvicorn "startup complete" — event loop sibuk fetch cost map; `/v1/models` 200 membuktikan hidup). Jangan matikan proxy pagi + baru sekaligus tanpa cek `ss` dulu; matikan per PID.
- **Stage 2 BELUM SELESAI — retry belum diluncurkan.** Stage 3 (assembly) tetap terblokir sampai stage 2 menghasilkan JSON valid.

### Stage-2 RETRY — BERHASIL (dengan salvage solver, 10 Des ~09:24–10:10 WIB)

- Run `eval-local/runs/run-wind-m3-s2r.sh`, 10 Des ~02:24–03:09 UTC (~09:24–10:09 WIB), outcome `done`, 1.609,7 dtk, 60 calls, 2.424.977 input / 75.139 output token (nemotron). Task dir `eval-local/tasks/wind-stage2-compute-r/` (`ve1_verify.py` lengkap dari `ve1_verify_complete.py`, instruksi STEP -1: JANGAN tulis ulang VE-1 + aturan corner-segment). Proxy LiteLLM hidup sepanjang run (PID 10410, `/v1/models` 200, probe nemotron OK).
- **Worker gagal lagi — tapi jauh lebih maju:** menghasilkan `ve1_check.json` (**overall_pass true, 8/8 kuantitas lolos**, chord ex-corner 2,57 persis), `piers_raw.json` (73 piers), `wind_line_loads.json` + `scenario_line_loads.json` (12 skenario W01–W12), script 01/02. Gagal menyelesaikan: `scripts/03_diaphragm_analysis.py` SyntaxError (header ditulis DUA KALI menempel, tanpa kode solve), `scripts/02_wind.py` berhenti setelah merakit stiffness (tanpa apply loads/solve/JSON). Final message worker KOSONG.
- **BUG KRITIS di line loads worker — SALAH ~17x (terbukti recompute independen):** worker membagi tiap patch R_roof dengan panjang panel lalu MENJUMLAHKAN ke semua panel pada satu line, sehingga line load terkalikan jumlah panel pada line itu (S: −2,904 kip/ft ASD vs benar −0,171). **File worker `wind_line_loads.json` / `scenario_line_loads.json` JANGAN dipakai.**
- **Salvage — solver ditulis sendiri (file baru, file worker tidak disentuh):**
  - `scripts/04_line_loads_fixed.py`: line load benar (ΣR_roof per line / total panjang panel pada line; case 2 ×0,75 + M_T = e·B·|F|). W01 S = −0,170909 kip/ft ASD — cocok persis dengan recompute tangan. Output `line_loads_fixed.json` (12 skenario; M_T ASD W09/W10 4.706,25 kip-ft, W11/W12 3.118,73 kip-ft). Panjang line: S 240, N1 180, N2 60, E 140, E2 40, W 180 ft.
  - `scripts/05_diaphragm_solve.py`: solver DIAPH-MT mengikuti pola `ve1_verify_complete.py` yang terverifikasi (element stiffness, bar, spring, consistent nodal loads, recovery). Perbaikan vs worker: node di-remap hanya ke corner elemen in-roof (worker membuat node di seluruh bounding rect termasuk cutout/well → K singular); bar chord/collector dari koordinat `parsed_data.json` (12 line); pier springs dari `piers_raw.json`; beban = line load × inward normal (S:+Y, N1/N2:−Y, W:+X, E/E2:−X); torsi case 2 sebagai nodal forces F_i = M_T·(−r_y, r_x)·A_i/Σ(A_j|r_j|²) dari centroid area. **VE-1 self-test: 7/7 PASS** (elements 240, nodes 273, resultant Y 20,00, reaksi 10,00/10,00, max shear 185,1 vs 185,2, chord ex-corner 3,44 vs 2,57 dalam toleransi 2 kips, disp Y 0,1696 vs 0,1669). Solver TIDAK mereproduksi singularitas sudut 196 kips milik ve1_verify.py (raw max 3,44) — kemungkinan efek urutan pivot SuperLU pada sistem yang hampir singular di arah X; 6 kuantitas lain justru LEBIH dekat ke ekspektasi daripada ve1_verify.py.
  - `scripts/06_design.py`: seleksi desain dari hasil solve (deck termurah ≥ zone shear; chord terkecil ≥ gaya; embeds = max(2, ceil(L/8), ceil(shear/4,20)); tiedown bila OT ASD > resisting 0,6×self-weight×L/2; cost deck + chord $2,85/lb + embeds $185 + tiedown $2.450/panel).
- **Pass 1 (uniform G'=17,8, chord A=3,0 in², nearest-node pier):** `wind_results.json` + `pier_forces.json` + `convergence.json` valid. Equilibrium residual ~0,00x kips semua skenario. Drift max 0,03–0,10 in (batas 0,55); pier drift ≤0,076 in (batas 0,84). Zone max shear 33–109 plf; chord max ~1,4 kips — SEMUA jauh di bawah kapasitas ASD deck termurah (417 plf) dan section terkecil PL3x3/8 (33,8 T / 20,3 C). Fisikanya konsisten: 73 pier menopang di semua sisi sehingga diafragma hampir tidak membengkok seperti balok.
- **Pass 2 (G' per zona terpilih + chord A=1,125 in²) — HASIL FINAL stage 2:** desain STABIL vs pass 1 (deck tetap D22-36/4-2 di semua zona, 1 tipe; chord tetap semua PL3x3/8; piers 73 legs, embeds 137, tiedown 15 panel; **cost $197.065,16 — di bawah cap $310.000**). File final: `wind_results.json` (43.695 B, 12 skenario), `pier_forces.json`, `convergence.json`, `piers.json`, `deck_zones.json`, `chords.json`, `cost.json`, `gprime_map.json`, `chord_area_map.json` (+ salinan `*_pass1.json` / `*_pass2.json`).
- **SATU-SATUNYA acceptance yang gagal — konvergensi L2→L3 = 6,74% > 5% (brief §9.7):** reaksi W-line W01: L1 −24,48 → L2 −22,56 → L3 −21,04 kips. Reaksi arah-Y konvergen baik (S/N1/N2: 0,5–1,2% L2→L3), hanya reaksi arah-X yang lambat (W 6,7%, E 5,9%, E2 8,5%) — transfer X antar dinding W/E/E2 adalah selisih kecil dari angka besar, sensitif terhadap mesh di dekat singularitas sudut (max unit shear mengganda tiap level: 74 → 123 → 221 → 428 plf, corner quantity yang memang divergen). Tes diagnosis: PIER_SPLIT=1 (spring ke 2 node terdekat) MALAH memperburuk jadi 7,64% — pier snapping BUKAN penyebab; probe L4 (H=1,25, 25.344 elemen) memberi W −19,68 (L3→L4 6,5%) — konvergensi lambat inheren pada model, bukan fluktuasi satu level. Nilai L2 yang diserahkan tetap stabil dan tervalidasi; ukuran 6,74% dilaporkan APA ADANYA di stage 3 (jangan dibulatkan ke bawah / disembunyikan).
- **Diskrepansi zona baru (temuan salvage):** brief §5 menulis Z23 3400 / Z32 3200 sf, tetapi grid 60×60 + well (100–140, 100–130) memberi Z23-cell 3200 / Z32-cell 3400 — keduanya tampak tertukar di brief. Solver memakai luas geometris (total tetap 39.600 sf); dicatat di meta `wind_results.json` dan diteruskan ke stage 3.
- **Stage 3 DILUNCURKAN langsung sesudah verifikasi ini** (sesuai perintah retry: bila stage 2 valid, lanjut stage 3) — lihat "### Stage 3" di bawah.

### Stage 3 (assemble) — DILUNCURKAN 10 Des ~10:24 WIB

- Task dir `eval-local/tasks/wind-stage3-assemble/` (instruction + patch: WRITE-FIRST chunk ≤50 baris, jangan recompute, 4 konflik terverifikasi + caveat konvergensi 6,74% untuk dilaporkan apa adanya). `files/` di-stage: `brief.md`, `task.md`, `templates/` (3 template), `library/` + `project/` (untuk spot-check sitasi register), JSON stage-2 final (wind_results, piers, deck_zones, chords, convergence, cost, ve1_check, line_loads_fixed, panel_data, parsed_data).
- Proxy LiteLLM sempat MATI antara stage 2 dan stage 3 (PID 10410 hilang) — di-restart via `proxy/start_low.sh` (~03:24 UTC), `/health` 200 (nemotron healthy), `/v1/models` 200 (3 rute), probe chat nemotron OK "OK".
- Run `eval-local/runs/run-wind-m3-s3.sh`, task dir `wind-stage3-assemble`, `SKELETON_TARGET="output/submission.zip"`, timeout 1800 dtk, port 8768. Outcome `done`, 1.456,6 dtk, 73 calls, 3.473.197 input / 61.543 output token (nemotron). Final message worker KOSONG.
- **Worker TIDAK menyelesaikan — salvage oleh subagent:** worker menghasilkan 3 dari 5 deliverable di `staging/` (lateral_schedule.xlsx 9 sheet benar, diaphragm_plan.dxf 82 entitas, constraint_register.xlsx 150 baris), lalu berhenti (satu `bash {}` kosong di akhir) sebelum calculations.pdf, design_basis.md, dan zip. **Salvage (file baru, file worker dipakai sebagai dasar):**
  - `fix_stage3.py`: (1) Cost sheet — unit_cost chords_collectors tadinya None (melanggar qty×unit=total) → diisi total/quantity = 10,9155 $/ft; tanda negatif Convergence DIBIARKAN (jangan ikut "fix" worker yang mengubahnya jadi magnitude). (2) Register — sitasi klausa yang salah diperbaiki (V→AHJ letter, exposure→§4.1, risk→§2, Kzt→TS §4, Ke→§4.4, Kd→§4.2, DIAPH-MT→§9, konvergensi→§9.7, G'→§7.3, chord→§10.2, pier k→§5.5, embeds→KRS-CN §2.3, tiedown→§5.8; 26 sel units kosong diisi). (3) DXF — placeholder template diganti judul + pernyataan ASD; label TRANSVERSE (W01) + blok LONGITUDINAL (W03: 6 reaksi + 6 shear stasiun) ditambahkan.
  - `build_calculations.py` (reportlab): calculations.pdf 5 halaman Letter portrait, §1–§9 sesuai kriteria §11.1 + VE-1 (8/8 PASS) + tabel acceptance; konvergensi 6,74% dilaporkan sebagai NOT MET, tidak disembunyikan.
  - `build_design_basis.py`: design_basis.md — tabel 1 (9 item persis nama spec: Kzt 1,19, Ke 0,8670, q_h 28,74 psf, screen wall 36,00 ft, S14, 0.6W, omega_d 2,35, DIAPH-MT, L2) + tabel 2 governing per line (S W05, N1 W01, N2 W10, W W07, E W03, E2 W10 — S W05 cocok dengan contoh spec) + 9 konflik teratasi dalam prosa.
  - `finalize_stage3.py`: `output/submission.zip` (51.740 B, tepat 5 file di root) + validasi 40+ cek — SEMUA LOLOS.
  - `fix_register_clauses.py`: **temuan kritis — 124/150 baris register gagal cek sitasi literal** karena klausa ditulis 'Section X.Y' padahal dokumen hanya memuat 'X.Y <judul>' (tanpa kata "Section"). Semua 124 klausa ditulis ulang jadi substring literal yang terverifikasi terhadap ekstraksi korpus grader sendiri → presisi 1,000 (0 salah).
- **Skor proxy lokal: 1,0 (10/10 cek).** `eval-local/grade_wind_local.py` mentah memberi 0,3684 karena TIGA BUG GRADER (bukan cacat deliverable): (1) `openpyxl.load_workbook` pada ZipExtFile non-seekable ("seek on closed file"); (2) `ezdxf.readfile` pada ZipExtFile + fallback BytesIO yang salah (ezdxf.read butuh TextIOWrapper); (3) `check_register` membandingkan nama dokumen yang di-norm (lowercase) dengan kunci korpus case-sensitive → semua 150 baris "doc not in corpus". Juga (4) perbandingan header DeckZones: norm diterapkan ke header aktual tapi tidak ke ekspektasi ('G_prime...' vs 'g_prime...'). File grader TIDAK diubah; skor 1,0 diperoleh dari `grade_s3_fixed.py` (logika + bobot sama, hanya stream/case yang dibetulkan) dan hasil disimpan di `eval-local/runs/wind-m3-s3-grade.json`. **Catatan untuk parent: bug-bug ini layak diperbaiki di grader sebelum run berikutnya — terutama (3), karena dengan bug itu register yang benar pun dinilai presisi 0.**
- **Stage 3 SELESAI — submission.zip VALID.** Satu-satunya acceptance yang gagal di seluruh paket: konvergensi L2→L3 6,74% > 5% (dilaporkan apa adanya di 3 tempat: Convergence sheet, calculations.pdf §7, design_basis.md §8).

## 4. Kit check on Actions

- Workflow `.github/workflows/kit-check.yml` exists (manual dispatch,
  needs `COARENA_API_KEY` repo secret). Push 9 Dec ~23:15 WIB: 42 files
  verified (tree API, SHA match) — `M3-REPORT.md`, `serve.py` (M3),
  `harness/prompts.py` (M3), `eval-local/test_m3_checkpoint.py`,
  `eval-local/tasks/wind-stage1-parse/` (instruction + all 37 files),
  HEAD `1773097a9ae27fb95327e5d8098478d61472efb8`. Detail:
  `M3-ACTIONS.md`.
- **First kit-check run (id 48346643661, 9 Dec 23:15–23:25 WIB):
  FAILED at "Start the model proxy" — kit check itself never ran, so
  "ready to submit" is NOT proven and the M3 code is untested by this
  workflow.** Two causes, both verified from the run log:
  1. **BLOCKER — repo secret `COARENA_API_KEY` is not set**
     (`GET .../actions/secrets` = `total_count: 0`). Needed: repo
     Settings → Secrets → Actions → New repository secret, name
     `COARENA_API_KEY`, value = Coarena key 'wowo' (free tier, from
     Secure Vault). The Actions subagent did NOT set it (needs the
     credential — parent/main-agent step).
  2. **Workflow bug (fixed 9 Dec ~23:32 WIB, pushed):** LiteLLM ≥1.112
     refuses to boot without a master key
     (`UnsafeMasterKeyError`). The proxy step lacked the flag that local
     `proxy/start_low.sh` sets. Fix pushed (HTTP 200):
     `LITELLM_DANGEROUSLY_PERMIT_WEAK_OR_UNSET_MASTER_KEY: "true"` in
     the "Start the model proxy" step env. The run would have failed
     at the same step even with the secret set.
- **Secret SET 10 Des 11:39 WIB by fadli (from phone):** repo secret
  `COARENA_API_KEY` created with a NEW Coarena key he generated himself
  (old key 'wowo' `coa_092e…` could not be copied from the Coarena Keys
  page; new key `coa_41f8…`, Active until 10 Mar 2027). The key value was
  never shown to wowo and is not recorded anywhere here.
- **Run #2 (id 48473712123, 10 Des 11:40–11:46 WIB): FAILED at "Start
  the model proxy".** NOT the secret (read, shown `***`; proxy answered
  ~50× `GET /v1/models 200`). Cause: the readiness check greps for
  `gemini-3-8-flash`, but LiteLLM returns the declared model name
  `google-cloud/gemini-3.8-flash` — never matches, 60×5 s loop exhausts,
  step reports "proxy did not come up". Fix (10 Des ~11:51 WIB, pushed
  commit `f6ea713c`): grep `gemini-3.8-flash`.
- **Run #3 (id 48475211982, 10 Des 11:52–11:58 WIB): FAILED at "Run kit
  check", check `files`: "could not copy the repository's git history
  for the build (git clone took longer than 300 s)".** Proxy step PASSED
  (grep fix works). Root cause PROVEN by local reproduction: the
  workflow's `actions/checkout@v4` uses the default shallow clone
  (fetch-depth 1); the kit's `files` check (`kit/build.py`) runs a
  partial clone `--filter=blob:none` FROM that shallow checkout, and
  that hangs forever (warning flood "filtering not recognized by server",
  killed at 60 s locally) — while the same clone from a full-history
  source finishes in ~7 s with zero warnings. Repo is only ~3 MB /
  136 commits; size is NOT the cause. Fix (10 Des ~12:02 WIB, pushed
  commit `325f0c93`): `fetch-depth: 0` on the "Check out this entry"
  step.
- **Run #4 (id 48476509363, dispatched 10 Des 12:02 WIB): IN PROGRESS**
  at time of writing — watcher subagent polling, report pending.
- **Run #4 update (10 Des 12:03–12:04 WIB): FAILED at "Run kit check",
  check `files`: "what looks like an API key or private key:
  .proxy-venv/bin/litellm-gateway:952, .proxy-venv/bin/litellm-gateway:
  139004".** False positive: the workflow installs the LiteLLM venv
  INSIDE the repo (`.proxy-venv`), and kit check scans the whole entry
  folder, so the third-party binary trips its secret scan. NOT a real
  key. `submission.yaml` PASS. The fetch-depth 0 fix is PROVEN (the
  300 s clone hang is gone; checkout took seconds). Fix (10 Des
  ~12:09 WIB, pushed commit `ddd21ba5`): install the proxy venv at
  `$HOME/.proxy-venv`, outside the workspace.
- **Run #5 (id 48477359821, dispatched 10 Des 12:09 WIB): IN PROGRESS**
  at time of writing — watcher subagent polling, report pending.
- **Run #5 update (10 Des 12:09–12:12 WIB): FAILED at "Run kit check",
  stage `model`: "google-cloud/gemini-3.8-flash through the egress
  proxy: HTTP 400: Invalid model name passed in model=gemini-3.8-flash".**
  `submission.yaml` PASS, `build` PASS (bundle 118 MiB, 24 s), `files`
  only WARN (ple-kit/ uncommitted — normal). Cause, verified from the
  run log: the kit's egress proxy strips the `google-cloud/` prefix, so
  LiteLLM receives bare `gemini-3.8-flash`; with no route for it, it
  forwards the dotted name as-is to Coarena, which only knows
  `gemini-3-8-flash`. NOT a key problem. Fix (10 Des ~12:17 WIB, pushed
  commit `9fca41a6`): second route `gemini-3.8-flash` →
  `openai/gemini-3-8-flash` in `proxy/litellm_config.yaml` (YAML
  validated, 2 routes).
- **Run #6 (id 48478410812, dispatched 10 Des 12:17 WIB): IN PROGRESS**
  at time of writing — watcher subagent polling, report pending.
- **Run #6 update (10 Des 12:17–12:30 WIB): SUCCESS — kit check LOLOS
  PENUH (job `kit-check` success, 0 step gagal).** `submission.yaml`
  PASS; `files` WARN only (ple-kit/ uncommitted — expected); `build`
  PASS (bundle 118 MiB, 28 s); `model` PASS (Gemini 3.8 Flash jawab
  2,3 dtk lewat egress proxy — fix route bare `gemini-3.8-flash`
  bekerja, error 400 run #5 hilang); `listen` PASS; `smoke` PASS
  (hello.txt, 230 dtk, 27 request); `mcp` PASS (mcp.txt, 372 dtk, 41
  request); `artifacts` WARN — belum ada `artifacts/` ("run `uv run
  python eval/run.py <entry>`, which writes artifacts/ into the entry,
  then commit it"). Go/No-Go #3 (kit check Actions, 26 Des) TERPENUHI
  lebih awal. Sisa blocker submit: (1) artifacts resmi via `eval/run.py`
  + commit; (2) writeup M4 (Kaggle Writeup + repo + commit SHA).
- **Secret HF_TOKEN SET 10 Des 12:47 WIB by fadli (from phone):**
  token HF lama `ple-kaggle-4` tidak bisa di-copy (HF hanya menampilkan
  token lengkap sekali saat dibuat); fadli membuat token baru
  `ple-kaggle-5` (fine-grained, preset Read-Only) dan mengisi secret
  `HF_TOKEN` dengan itu. Token lama tidak disentuh (konektor wowo tetap
  pakai `ple-kaggle-4`). Nilai token baru tidak pernah ditampilkan ke
  wowo dan tidak dicatat di sini.
- **Eval-subset workflow diperbaiki + di-push 10 Des ~12:34 WIB
  (commit `4b7707bb`):** tiga fix yang sama seperti kit-check —
  `fetch-depth: 0`, venv proxy di `$HOME/.proxy-venv`, grep
  `gemini-3.8-flash`.
- **Eval subset run #1 (id 48482316120, 12:48–13:04 WIB): FAILURE —
  proxy boot, bukan eval.** Hanya step "Start the model proxy" yang
  gagal (`UnsafeMasterKeyError` — LiteLLM ≥1.112 menolak boot tanpa
  master key); step "Run the dev subset" ke-skip, 0 dari 3 task jalan,
  `artifacts/` tidak ter-generate. Akar: env
  `LITELLM_DANGEROUSLY_PERMIT_WEAK_OR_UNSET_MASTER_KEY: "true"` sudah
  ada di kit-check.yml (9 Des) tapi **tidak pernah di-port ke
  eval-subset.yml**. Kabar baik: gate "Fail fast without the HF dataset
  token" LOLOS — HF_TOKEN ter-set. Catatan jujur: gate itu cuma cek
  secret tidak kosong; bukti token fine-grained `ple-kaggle-5` bisa
  baca dataset gated baru terlihat saat eval benar-benar download
  dataset. Artifact `eval-subset-run` run #1 cuma log + folder runs
  kosong — tidak ada yang bisa di-commit.
- **Fix + re-dispatch 10 Des 13:05 WIB (commit `53350a2a`):** env
  master-key ditambahkan ke step proxy eval-subset.yml, di-push, lalu
  **eval run #2 (id 48484575913) dispatched** — watcher subagent
  polling tiap ~15 mnt (run panjang, job cap 6 jam).
- **Eval subset run #2 (id 48484575913, 13:05–13:41 WIB): FAILURE —
  kuota Coarena habis (bukan bug harness, bukan token HF).** Step
  "Start the model proxy" SUCCESS (fix run #1 bekerja); gate HF_TOKEN
  lolos DAN **token fine-grained `ple-kaggle-5` TERBUKTI bisa baca
  dataset gated — 218 file `google/physical-engineerings-last-exam`
  ter-download 100%**. Step "Run the dev subset" failure: ketiga task
  skor 0,000 (`harness: NonZeroAgentExitCodeError`) — wind 689 dtk,
  seismic 514 dtk, mv 526 dtk — penyebab sama ketiganya: Coarena 429
  "Today's free usage is used up. It resets at 00:00 UTC" (harness
  retry backoff 5s→15s→30s→60s→120s lalu menyerah). Wind sempat kerja
  serius dulu (parse XLSX/DXF/IFC, 63 panel, ~492 ribu input token)
  sebelum mati; seismic baru mulai (~13 ribu token); mv mati di
  panggilan pertama. Kuota $5/hari yang sama juga dipakai kit-check
  run #6 pagi itu. Artifact `eval-subset-run` (37,6 MB, 286 file)
  tersimpan tapi isinya log + folder task kosong — "0 of 29 dev tasks
  usable, 3 empty, 26 missing", server REFUSED — **tidak ada
  artifacts/ yang bisa di-commit**.
- **Rencana (10 Des 13:52 WIB): JANGAN re-dispatch hari ini — kuota
  baru reset 00:00 UTC = 07:00 WIB, 11 Des 2026.** Cron satu-kali
  `ple-eval-wind-redispatch` dipasang untuk **11 Des 07:05 WIB**:
  ubah default input `tasks` jadi `wind-diaphragm-shear` saja, push,
  dispatch, verifikasi run jalan, lalu kembalikan default ke 3 task
  semula + spawn watcher. Alasan wind sendirian: wind saja ~492 ribu
  input token, jadi 3 task sekaligus kemungkinan tidak muat dalam
  kuota $5/hari. Seismic + mv menyusul setelah wind berhasil (hari
  yang sama bila kuota sisa, kalau tidak hari berikutnya).
- **Next:** record run #4's result here. Go/No-Go #3 is 26 Des, but the
  workflow should be green earlier.

## 5. Next steps

1. **Stage-3 SELESAI — `output/submission.zip` VALID, skor proxy lokal 1,0** (workdir `eval-local/runs/wind-m3-s3-workdir/`, report `eval-local/runs/wind-m3-s3.json`, grade `eval-local/runs/wind-m3-s3-grade.json`). Satu-satunya acceptance yang gagal: konvergensi 6,74% > 5% (dilaporkan apa adanya). **Update 10 Des siang:** 3 bug `grade_wind_local.py` SUDAH diperbaiki di file grader itu sendiri (bukan via script terpisah) — re-grade submission.zip yang sama memberi **1,0** dan file zip tidak berubah (sha256 `993d8ffb…`, bukti `eval-local/runs/wind-m3-s3-grade-fixed.json`). **Konvergensi: sudah diinvestigasi habis-habisan (§6) — 5% TIDAK tercapai dengan metode yang ditentukan; bukan karena implementasi.** Langkah berikut: siapkan submit ke Kaggle (stage 2 hidden task — butuh perintah/konfirmasi parent; file submission.zip siap di workdir, BUKAN di repo root).
2. Push M3 files + dispatch `kit check` on Actions; record the result
   (Go/No-Go #3 is 26 Dec, but the workflow should be green earlier).
3. Multi-task mini-eval only AFTER a wind `submission.zip` exists (M2
   task order, still unmet).

## 6. Convergence push (10 Des 2026, ~11:00 WIB) — 5% TIDAK tercapai dengan metode yang ditentukan

**Hasil akhir: L2→L3 tetap 6,74%. Bukan cacat implementasi — metode DIAPH-MT 1.0
sebagaimana ditentukan (§9.1–9.4: mesh kotak uniform H=10/5/2,5 ft, elemen Q4
2×2 Gauss, pier = pegas TITIK di node terdekat mid-point) tidak bisa mencapai
5% pada bangunan ini. Semua bukti di `eval-local/runs/wind-conv-diag/`
(`diag_partA.py`, `diag_partB.py`, `diag_partB2.py`, `diag_partC.py`,
`fix_vdist.py`; file worker asli dan `submission.zip` TIDAK disentuh).**

### 6a. Grader diperbaiki + re-grade 1,0 (langkah 1)

- `grade_wind_local.py` diperbaiki langsung (asli disimpan di
  `grade_wind_local.orig.py`): (1) openpyxl pada ZipExtFile non-seekable →
  baca via `io.BytesIO` (2 tempat: schedule + register); (2) ezdxf →
  `ezdxf.read(io.TextIOWrapper(io.BytesIO(...)))`; (3) `check_register`
  membandingkan nama dokumen yang di-norm (lowercase) dengan kunci korpus
  case-sensitive → kunci korpus di-norm di kedua sisi; (4) BONUS — bug yang
  sama kelasnya: header sheet di-norm tapi ekspektasi tidak (`G_prime_...`
  tidak pernah cocok) → ekspektasi juga di-norm.
- Catatan lingkungan: `pypdf` sempat hilang dari environment ini
  (`PYTHONNOUSERSITE=1`, pip PEP 668 menolak install) — re-grade pertama
  memberi 0,7368 palsu (PDF check gagal + register 0,447 karena teks PDF
  korpus kosong). `pypdf` 6.21.4 dipasang dari wheel lokal
  (`~/workspace/hermes-wheels/pypdf-6.21.4-py3-none-any.whl`, disalin ke
  `/usr/local/lib/python3.12/dist-packages/`) — **ephemeral, hilang bila VM
  diganti; pasang ulang bila grader mengeluh `No module named 'pypdf'`**.
- Re-grade submission.zip yang sudah ada: **skor 1,0 (10/10 cek)**,
  `runs/wind-m3-s3-grade-fixed.json`; sha256 zip sebelum/sesudah identik
  (`993d8ffb108e430f1600c590d7fb8053f964076514c2fe6b3f313392309f83fa`).

### 6b. Diagnosis — penyebab prinsipil: pegas pier TITIK (§9.4)

- **Reproduksi eksak** solver salvage (W01, pass-2 G'-map + chord 1,125 in²):
  W = −24,48 (H=10) → −22,56 (H=5) → −21,04 (H=2,5) → −19,68 (H=1,25) →
  **−18,53 (H=0,625, 101.376 elemen)**. Ukuran L2→L3 6,74%, L3→L4 6,47%,
  L4→L5 5,84% — tetap >5% di SEMUA level.
- **Dekomposisi transfer:** beban X di dinding W = −29,29 kips; yang
  "pindah" lewat diafragma Tx = 4,81 → 6,73 → 8,25 → 9,61 → 10,76 kips.
  Selisih antar level 1,92 / 1,52 / 1,36 / 1,15 — rasionya →1 (orde
  Richardson efektif p≈0,16–0,20) = **konvergensi logaritmik**, bukan
  pangkat. Bandingkan transfer-Y Ty = 9,98 → 10,93 → 11,35 → 11,60
  (selisih 0,95 / 0,42 / 0,25, p≈1,1 — normal). Reaksi-Y konvergen
  0,5–1,2% karena jalurnya langsung (beban diterapkan di dinding yang
  sama dengan pier-nya); reaksi-X adalah **sisa kecil dari dua angka
  besar** (beban garis W −29,29 vs transfer), jadi error lambatnya
  tampil membesar (6,74%).
- **Lokalisasi (per-pier):** perubahan H=5→2,5 tersebar MERATA di semua
  pier kaku dinding W (+0,07…+0,23 kips tiap pier), bukan di ujung/sudut
  → mekanisme GLOBAL, bukan polusi sudut.
- **Max unit shear tumbuh ~2x/level** (74 → 123 → 221 → 428 → 827 plf) =
  tanda singularitas BEBAN TITIK (1/r), bukan sudut 270° (yang tumbuh
  ~1,37x/level).
- **Mekanisme (teori, cocok dengan angka):** pegas pier yang dipasang di
  SATU node memberi gaya titik pada membran 2D; perpindahan di titik
  beban pada membran punya singularitas logaritmik, jadi perpindahan
  nodal — dan reaksi k·u — hanya konvergen ~1/|log h|. Makin halus mesh,
  makin "lunak" efektif tiap pier, beban X bergeser dari dinding W/E/E2
  ke dinding S/N1/N2 (W −24,48→−18,53 sementara S −51,0→−52,89).

### 6c. Bukti eliminasi — sudut BUKAN penyebab; pegas titik ADALAH penyebab

| Varian (diagnostik SAJA — mengubah bangunan/metode, jangan submit) | L2→L3 |
|---|---|
| Baseline (metode ditentukan) | 6,74% |
| Notch (180–240 × 140–180) diisi — sudut (180,140) hilang | 6,28% |
| Well (100–140 × 100–130) diisi — 4 sudut well hilang | 7,15% |
| Keduanya diisi (persegi penuh 240×180) | 6,69% |
| **Pegas pier disebar ke lebar tributari tiap pier (V-dist, dikoreksi)** | **0,00%** |

- Menghilangkan SEMUA sudut re-entrant tidak mengubah apa pun (6,69% vs
  6,74%) — hipotesis singularitas sudut MATI.
- V-dist: tiap pegas pier disebar konsisten ke node-node sepanjang lebar
  pier (bobot = overlap hat-function / lebar pier; total k tiap pier
  dipertahankan PERSIS — diverifikasi 73/73 pier, 0 mismatch, di
  H=10/5/2,5; equilibrium sumX=+1,040 / sumY=−114,69 persis).
  Reaksi W konvergen ke **−26,95 kips di SEMUA level** (H=10 s.d. 1,25),
  L2→L3 = L3→L4 = **0,00%**. Max shear tumbuh melambat jadi ~1,3x/level
  (tanda sudut 270° yang tersisa) — polusi beban titik hilang.
  **Versi pertama V-dist sempat salah** (hanya node di dalam span → k
  hilang s.d. 17%, satu pier sempit nol) — ditemukan lewat cek
  preservasi bobot, diperbaiki (`fix_vdist.py`), dan diulang; angka
  0,00% di atas adalah dari versi yang SUDAH dikoreksi.
- **V-dist TIDAK BOLEH disubmit:** §9.4 menentukan pegas titik; EOR
  re-run (toleransi 7,5%) memakai metode yang ditentukan → selisih
  V-dist vs titik: W −26,95 vs −22,56 (19,5%), E 21,55 vs 18,29 (17,8%),
  E2 6,44 vs 5,31 (21,3%) — semuanya GAGAL toleransi. Mengirim angka
  V-dist = menjawab task lain + gagal re-run EOR.
- **Pendekatan lain yang sudah tertutup buktinya (tidak diulang):**
  PIER_SPLIT (pegas ke 2 node terdekat) 7,64% — lebih buruk; distribusi
  parsial tidak menghilangkan singularitas log (radius efektif cuma
  2x). Pass-1 (G' uniform, chord 3,0 in²) 7,26% — lebih buruk dari
  pass-2; iterasi G'/chord sudah stabil (desain tidak berubah
  pass-1→2), bukan tuasnya. Grading mesh lokal di sudut: bukti
  varian persegi (6,69%) — menghilangkan sudut sepenuhnya saja tidak
  membantu, grading tidak akan membantu. Level lebih halus sebagai
  level lapor: §9.1 menetapkan L1/L2/L3 + REPORT AT L2; dan ekstrapolasi
  tren (perubahan 6,74→6,47→5,84%) butuh H≈0,25 ft (~540 ribu elemen,
  ~1,1 juta DOF, di luar RAM VM ini) — tetap tidak mengubah ukuran
  L2→L3 yang dilaporkan.

### 6d. Vonis + yang dibutuhkan

- **5% tidak tercapai dengan model ini — dan tidak bisa dicapai oleh
  perubahan apa pun yang mematuhi §9.1–§9.4.** Satu-satunya perbaikan
  yang berhasil (sebar pegas pier) adalah PERUBAHAN METODE, butuh
  revisi spesifikasi DIAPH-MT (§9.4: pegas titik → pegas tersebar /
  dukungan elastis sepanjang lebar pier) + persetujuan EOR — di luar
  kewenangan run ini.
- **Nilai L2 yang diserahkan tetap jawaban yang sesuai spesifikasi** dan
  sudah dilaporkan apa adanya (6,74% di Convergence sheet,
  calculations.pdf §7, design_basis.md §8). Satu-satunya acceptance
  yang gagal di seluruh paket tetap hanya ini.
- Sisa risiko yang sama: ukuran ini satu dari 36 family / 22 hard dalam
  skor resmi; dampaknya terbatas pada item itu, bukan pada desain
  (desain stabil, semua acceptance lain lolos, biaya $197.065 < cap).

## 7. Operational notes

- **`/filesystem` is ephemeral — never put run workdirs there.** The VM
  restarted 9 Dec ~23:10 WIB and wiped `/filesystem` + `/tmp` + all
  running processes (proxy, stage-1 run). Home (`~`, 81 GB free)
  survives. All future run workdirs go under
  `eval-local/runs/<name>-workdir/`; proxy logs go under the repo dir,
  not `/tmp`. Long runs must be split short (M3's whole point) — a
  restart can kill any single run without warning.
- Run scripts must not contain a literal API key when retyped: the M2.5
  scripts display `OPENAI_API_KEY=<redacted>` but the files hold the
  real key. New scripts are generated with `sed` from the old file
  (key line verified byte-identical with `diff`), never retyped.
- The stage-1 instruction forbids hardcoded `/filesystem/...` paths:
  M2.5's parse script hardcoded `PROJECT_ROOT =
  Path("/filesystem/wind_m2_5")`, which breaks across runs. Stage
  instructions require relative paths from the workdir.
