# PLAN — Google PLE Agent Harness (Kaggle, $400.000)

**Status sesi ini:** riset + feasibility + rencana (SESI AWAL). Belum ada build, belum ada daftar, belum ada submit.
**Dibuat:** 8 Des 2026. **Deadline submit:** 5 Jan 2027 23:59 UTC = **6 Jan 2027 06:59 WIB** (tersisa ~28 hari).
**Keputusan sesi ini:** **LANJUT dengan scope terbatas** — target realistis lolos Stage 1 (top 100) dengan writeup kuat + artifacts subset yang sah; peluang top 3 kecil tapi bukan nol. Alasan + checkpoint go/no-go ada di bawah.

---

## 1. Ringkasan kompetisi (fakta, dari halaman resmi Kaggle + repo kit)

- **Nama:** Google — Agent Harness on Physical-Engineering's Last Exam (PLE).
- **Penyelenggara:** Google LLC, di Kaggle. **Periode:** 9 Nov 2026 – 5 Jan 2027.
- **Hadiah:** total **$400.000** — 1st **$250.000**, 2nd **$100.000**, 3rd **$50.000**. Hanya 3 pemenang.
- **Benchmark:** PLE = 85 task engineering dunia nyata (structural, civil, electrical, mechanical), dibuat engineer berlisensi + Mercor + Stanford/NYU/UW/UNC/Harvard/Columbia. Paper: arXiv:2610.30537.
- **Yang dibangun:** open-source agent harness — software yang mengubah jawaban model menjadi proses kerja terkontrol (pilih tools, kelola konteks, catat bukti, cek hasil, putuskan kapan selesai). Harness jalan sebagai **WebSocket server**; evaluator kirim task, harness balas request `exec` / `read_file` / `write_file` / `http` (MCP) ke task container.
- **Tim:** maks 5 orang, **1 submission per tim**. **Eligibilitas:** akun Kaggle, 18+, bukan residen Crimea/DNR/LNR/Kuba/Iran/Korut, bukan di bawah sanksi AS. **Indonesia boleh.**
- **Lisensi pemenang:** Apache 2.0 / MIT untuk kode, CC BY 4.0 untuk writeup. Pemenang wajib isi dokumen penerimaan hadiah termasuk **form pajak AS W-8BEN** (untuk residen non-AS) — ini paperwork hadiah standar, bukan KYC pendaftaran.
- **Timeline (dari ringkasan sekunder, verifikasi ulang di tab Timeline Kaggle sebelum submit):** Stage 1 dinilai s/d ~19 Jan 2027, pemenang diumumkan ~26 Jan 2027.
- **Kita ketinggalan ~1 bulan** (kompetisi buka 9 Nov, kita mulai 8 Des). Jujur soal peluang: peserta lain sudah jalan sebulan; target pertama adalah lolos Stage 1, bukan langsung menang.

### Yang dinilai

**Stage 1 — Writeup 100 poin + gate pra-saringan (kualifikasi).** Writeup Kaggle ≤2.000 kata + 3 figure wajib: (1) diagram arsitektur, (2) plot skor-vs-biaya, (3) breakdown kegagalan di dev tasks. Rubrik:

| Kriteria | Poin | Inti |
|---|---|---|
| 1. Insight & Failure Analysis | 25 | Ajarkan sesuatu yang non-obvious; tunjukkan kegagalan dev-set nyata + ablasi terkontrol ("tambah X, skor A→B") + ide yang gagal |
| 2. Engineering Reasoning | 25 | Telusuri 1 dev task konkret, bandingkan trajektori agen vs workflow engineer berlisensi |
| 3. Cross-Model Generalizability | 15 | Uji di 29 dev tasks dengan **minimal 2 model** (boleh local open-weight / personal API), idealnya lintas family; tabel perbandingan di writeup |
| 4. Efficiency & Scaling | 20 | Plot skor vs budget komputasi; tandai titik plateau + sisa headroom |
| 5. Clarity & Visuals | 15 | Tulis untuk peneliti ML non-engineering; headline finding di atas; 3 figure wajib |

**Top 100** Stage 1 lanjut ke Stage 2. Entri harus lolos verifikasi otomatis `kit check / artifacts/` dulu, dan bisa di-pra-saring di subset hidden task kecil.

**Stage 2 — 56 hidden tasks, 3 run independen tiap task (168 run).** Tiap task: container terisolasi (2 CPU, 4 GB RAM, `/opt/harness` read-only, 1 GB `/tmp` + `$HOME`, **limit 6 jam/task**) via WebSocket. Grader: script verifikasi (hitungan kuantitatif, geometri CAD/IFC, constraint) + **LLM judge Claude Opus 5.5** untuk deliverable terbuka (skala 0,0–1,0). Hasil = pareto performance-cost dari **mean score** 3 run × 56 task + **average cost**. **Hadiah hanya untuk top 3 di Pareto frontier dengan mean ≥ 0,138.** Ranking akhir di antara finalis frontier = mean score; tie-break: skor writeup Stage 1, lalu timestamp submit Kaggle lebih awal. Stage 1 murni gate kualifikasi.

### Syarat submit (4 checks, semua wajib lolos)

1. **Kaggle Writeup** ≤2.000 kata, cakup 5 kriteria rubrik + 3 figure. Draft yang tidak di-submit tidak dinilai.
2. **Repo GitHub + commit SHA 40 karakter** di Project Links. Root repo wajib berisi: `submission.yaml`, `serve.py` / `harness.py`, lisensi **Apache-2.0 atau MIT**, dan direktori `artifacts/` (unpacked, ≤512 MiB, ≤10.000 file, tanpa Git LFS/symlink). Repo boleh privat selama kompetisi (pasang ple-submission GitHub App) tapi harus publik saat kompetisi tutup.
3. **`model_api` di `submission.yaml` = salah satu dari 11 model `google-cloud/<id>`** untuk evaluasi Stage 2. **Tidak perlu akun GCP/Vertex billing saat dev lokal** — eksperimen lokal boleh pakai model open-weight self-hosted atau personal LLM subscription/API key. Di Stage 2, proxy evaluasi memblokir custom API key (`.env`), server model eksternal, dan web search; **Google menyediakan evaluation key gratis**.
4. **Lolos `uv run python -m kit check` dan `uv run python -m kit artifacts`** via PLE Competition Kit. `artifacts/` harus dihasilkan `uv run python eval/run.py`. **Ganti `model_api` ke target `google-cloud/<id>` sebelum commit (setelah generate artifacts dengan model lokal/personal) TIDAK mendiskualifikasi**, dan paid LLM-judge API calls TIDAK wajib untuk dev lokal — asal dokumentasikan model lokal + judge setup di writeup. Organizer akan re-score artifacts dengan official judge.

**11 model sponsor** (`google-cloud/<id>`): Gemini 4 Argon, Carbon, Neon, Hydrogen, Gemini 3.8 Flash, Gemini 3.1 Pro (preview), Claude Opus 5.5, gpt-oss 120B, GLM 5.2, Gemma 4 26B A4B, Llama 4 Maverick 17B 128E. Semua dukung tool calling.

**Dev set (29 task publik, semua limit 360 menit):** 12 `checks` (programmatic), 14 `rubric` (LLM judge), 3 `checks-judge`. Dev score = mean 29 task; task tanpa artifacts usable = 0 (hanya warning, entri tetap valid selama ≥1 task punya artifacts usable). **Artifacts boleh parsial** — subset task boleh dijalankan (`eval/run.py --tasks <id>`), folder task lain tetap 0. Aturan fair play: jangan hard-code jawaban / deteksi task spesifik; jangan baca grader/reference; jangan baca artifacts sendiri saat build/run; artifacts harus diekspor `eval/run.py` dari harness yang di-submit — **jangan buat/edit file artifacts dengan tangan, harness lain, atau model lain**.

---

## 2. Feasibility di VM ini (dicek 8 Des 2026)

VM: 4 vCPU terlihat (`nproc`), **1,5 shared core** efektif, RAM 7,8 GB (saat cek hanya ~515 MB free — VM sedang padat), disk 84 GB free. Python 3.12.3 ada. **`uv` TIDAK ada. `docker: command not found` — Docker TIDAK terpasang.**

| Komponen | Bisa di VM? | Keterangan |
|---|---|---|
| Baca repo kit + docs | BISA | Clone publik `google-research/ple` sudah dibaca (hanya baca file, tidak menjalankan kodenya). Catatan: hasil clone sempat kena execution-risk check — file kit HANYA dibaca sebagai teks, tidak di-install/dijalankan/di-copy ke repo lain. |
| Tulis harness (Python) | BISA | `serve.py` + `taskbridge.py` murni Python + `websockets` + `openai` SDK. Sample `minimal` 373 baris, `plan-verify` 518 baris — fondasi kecil dan jelas. |
| `kit validate` (submission.yaml saja) | BISA | Tidak butuh Docker. |
| `kit check` lengkap | **TIDAK BISA di VM** | Butuh **Docker daemon lokal** (remote `DOCKER_HOST` tidak didukung). Build bundle di container `debian:bookworm`, smoke test + MCP test di container. |
| `eval/run.py` dev set | **TIDAK BISA di VM** | Butuh Docker + Harbor 0.20.0. Slot per task: **6 CPU / 16,25 GB** (dev set penuh); image world MCP ~**17 GB**; ~10 GB disk untuk base image; total serial 29 task × 6 jam = **174 jam**. VM kita 1,5 core + RAM nyaris penuh. |
| Mini-evaluator lokal (tanpa Docker) | BISA (dibangun sendiri) | Protokol WebSocket sederhana dan terdokumentasi lengkap (task message, 4 request, `done`/`error`). Mini-evaluator Python (~200 baris) bisa menjalankan harness melawan folder task asli di direktori lokal — untuk iterasi cepat + failure analysis + ablasi. **Batasan:** output-nya BUKAN ekspor `eval/run.py`, jadi TIDAK boleh di-commit sebagai `artifacts/` (fair play). Fungsinya: validasi harness + data writeup. |
| Model gratis untuk dev lokal | **BISA — terverifikasi hidup** | **Coarena `gemini-3-8-flash` menjawab "OK" 8 Des 2026 (~4,8 dtk)** via helper yang sudah ada. Free tier $5/hari, 4 model gratis (gpt-6-luna, gemini-3-8-flash, deepseek-v4-1-flash-1017, Ergo 1.0). Cadangan: Google AI Studio `gemini-flash-latest` / `gemini-3-flash-preview` (terverifikasi 20 Nov), CrowLLM `gemini-3-flash:free` (terverifikasi 15 Nov). **Catatan penting dari probe:** 57 dari 58 completion token adalah *reasoning token tersembunyi* — model berpikir banyak bahkan untuk prompt sepele. Anggaran token harus dihitung dengan reasoning effort; ini sekaligus bahan ablasi writeup (effort vs skor vs biaya). |
| Judge lokal (Opus 5.5) | BISA | Leaderboard judge = **Claude Opus 5.5**. Akun Infinall fadli (bangfadli121@gmail.com) punya **Opus 5.5 Unlimited** terverifikasi + endpoint OpenAI-compatible → bisa jadi `JUDGE_BASE_URL` untuk dev runs. Judge call sedikit (1 per rubric task + retry). |
| Dataset HF (gated) | **BUTUH AKSI FADLI** | Dataset `google/physical-engineerings-last-exam` **gated**: butuh akun Hugging Face + accept terms di halaman dataset + read token (`HF_TOKEN`). Belum ada akun HF fadli yang tercatat. **Ini gate pertama — tanpa ini tidak ada task untuk diuji.** Akun HF gratis, tanpa KYC, tanpa kartu. Token disimpan via Secure Vault, tidak pernah di chat. |
| Repo GitHub | BISA | `bangfadli121-arch` sudah ada; repo baru publik `ple-agent-harness` (nama final saat build). Lisensi Apache-2.0. |
| Kaggle writeup + submit | BISA (nanti) | Akun Kaggle `jakeward1` sudah ada. Submit writeup butuh kata fadli (bukan bagian sesi ini). |
| Jalur model sponsor resmi (Vertex AI) | TIDAK DIPAKAI | Rute resmi lokal = proxy LiteLLM + GCP project + billing (berbayar). **Tidak dipakai.** Jalur gratis yang sah: proxy LiteLLM lain yang melayani nama yang sama — docs menyatakan eksplisit *"Any other LiteLLM or OpenAI-compatible proxy that serves those names works too"*. Rencana: LiteLLM lokal yang me-route `google-cloud/gemini-3.8-flash` → endpoint OpenAI-compatible Coarena (model yang sama, Gemini 3.8 Flash). Model yang dipanggil benar-benar Gemini 3.8 Flash; yang berbeda hanya jalurnya, dan itu diizinkan tertulis. |

### Blocker utama + jalan keluar

**Blocker 1 — Docker (kit check + eval/run.py tidak bisa jalan di VM).**
Jalan keluar: **GitHub Actions di repo publik** (runner Linux sudah termasuk Docker). Rencana: jalankan `kit check` + `eval/run.py --tasks <subset>` sebagai workflow di repo harness (publik = menit Actions gratis, batas 6 jam/job). Batasan runner: 4 vCPU/16 GB RAM, disk ~14 GB — karena itu **hanya subset task `checks` (tanpa world image MCP 17 GB)** yang realistis di sana; task `rubric` butuh world image besar dan judge — sebagian mungkin muat, diverifikasi saat build. API key (Coarena, Infinall judge, HF token) disimpan sebagai GitHub Secrets — tidak pernah di repo. `artifacts/` yang dihasilkan `eval/run.py` di Actions adalah ekspor sah + `manifest.json` mencatat digest harness — memenuhi fair play. **Verifikasi kelayakan Actions (ukuran image task + waktu per task) adalah pekerjaan milestone M0–M1; kalau ternyata tidak muat, checkpoint go/no-go akan menghentikan rencana ini.**

**Blocker 2 — Dataset gated (butuh akun + token HF).**
Jalan keluar: fadli buat akun HF dari HP (gratis, email saja), buka halaman dataset, accept terms, buat read token, serahkan via jalur aman. Tanpa ini, tidak ada task untuk diuji — **go/no-go checkpoint 11 Des**.

**Blocker 3 — Free-tier rate limit model.**
Jalan keluar: 3 jalur model gratis (Coarena, AI Studio, CrowLLM) + hemat token (reasoning effort diturunkan untuk iterasi cepat, `high`/`max` hanya untuk run final); run dev task **subset kecil dulu (3–6 task)**, bukan 29 sekaligus; jeda/backoff sudah ada di sample (`RETRY_WAITS` 5–120 dtk). Kuota pasti tiap jalur diverifikasi empiris di M1 (probe kecil dulu).

**Blocker 4 — Waktu: 28 hari, harness + eval + writeup.**
Jalan keluar: mulai dari sample `minimal`/`plan-verify` (bukan dari nol), fokus ke **subset task yang paling bisa dimenangkan** (task `checks` kuantitatif: hitungan struktur/elektrikal dengan solver Python — agen yang "compute with code, not by hand" punya keunggulan nyata di sini), dan writeup yang kuat (rubrik 1+2 = 50 poin dari insight + reasoning, bukan dari skor mentah).

---

## 3. Arsitektur harness yang direncanakan

**Basis:** fork legal sample `plan-verify` (Apache-2.0) — bukan tulis dari nol. Alasan: sudah lolos struktur kit, pola planner/worker/verifier terbukti, 518 baris.

```
ple-agent-harness/                  (repo GitHub publik, Apache-2.0)
  submission.yaml                   name: ple-recall-harness, model_api: google-cloud/gemini-3.8-flash
  serve.py                          WebSocket server (taskbridge.run)
  taskbridge.py                     copy dari sample (protokol serve, MCPClient, Relay)
  harness/
    planner.py                      inspeksi file task → plan (deliverable, path, format, cara verifikasi)
    worker.py                       eksekusi plan: loop tool (bash/read/write + MCP)
    verifier.py                     fresh conversation, cek deliverable, PASS / daftar gap (max 2 fix round)
    verify_tools.py                 verifikasi domain TANPA model: hitung ulang dengan kode,
                                    cek unit, cek constraint, validasi IFC/CSV/XLSX/DOCX
    context.py                      kompresi konteks (pola custom-openai): ringkas tool result lama
    memory.py                       SQLite trajectory store (pola ContextCon Recall):
                                    simpan trajektori + kegagalan per task untuk analisis writeup
                                    (BUKAN memori antar-task saat evaluasi — tiap task terisolasi)
    prompts.py                      system prompt per peran (planner/worker/verifier)
  requirements.txt                  websockets, openai (pin versi)
  eval-local/
    mini_eval.py                    mini-evaluator tanpa Docker: kirim task message via WebSocket,
                                    jawab exec/read/write/http dengan menjalankan lokal di dir task
    grade_local.py                  jalankan grader `checks` lokal (programmatic) + judge via Infinall
  .github/workflows/
    kit-check.yml                   kit check di Actions (Docker tersedia)
    eval-subset.yml                 eval/run.py --tasks <subset> → artifacts/ (matrix, 1 task/job)
```

**Loop per task (dari plan-verify, ditambah verifikasi domain):**
1. **Planner** (10% waktu): inspeksi file task (read-only) → plan: tiap deliverable + path + format + data/metode + cara cek.
2. **Worker**: jalankan plan; **compute with code** (tulis solver Python, jalankan di task container, jangan hitung tangan); tulis deliverable di path/format yang diminta; buka lagi dan cek sendiri.
3. **Verifier** (fresh conversation, read-only): buka semua deliverable, cek path/format/angka (hitung ulang) → `PASS` atau daftar gap spesifik → worker perbaiki (maks 2 ronde, selama waktu cukup).
4. **Verifikasi domain otomatis** (tanpa model, sebelum `done`): cek unit, cek constraint, validasi file (IFC/CSV/XLSX/DOCX bisa dibuka, angka konsisten). Ini pembeda utama vs `minimal`.
5. **Wrap-up:** 240 dtk sebelum limit, kirim `done` + `final_message` ringkas (deliverable + lokasi + hasil kunci). Tangkap `cancel` → `done` dengan yang sudah ada (jangan 0).

**Model strategy:**
- **Declare:** `google-cloud/gemini-3.8-flash` — model termurah di antara yang kuat → posisi bagus di **Pareto frontier** (skor cukup + biaya rendah). Keluarga model yang sama tersedia gratis (Coarena/AI Studio) untuk dev.
- **Dev lokal:** LiteLLM proxy lokal me-route nama `google-cloud/gemini-3.8-flash` → Coarena OpenAI-compatible endpoint. Diizinkan eksplisit oleh docs.
- **Model ke-2 (wajib rubrik 3, minimal 2 model):** **Claude Opus 5.5 via Infinall** (dev lokal saja) — sekaligus uji apakah model mahal jauh lebih baik (data skor-vs-biaya untuk writeup). Cadangan ke-2: DeepSeek V4.1 Flash via Coarena.
- **Judge lokal:** Opus 5.5 via Infinall sebagai `JUDGE_BASE_URL` (sama dengan leaderboard judge → skor lokal paling mendekati resmi).
- **Reasoning effort:** `high` (Gemini) / `max` (Claude) untuk run final; effort lebih rendah untuk iterasi + sebagai ablasi (effort vs skor vs biaya).

**Yang DIPINJAM dari ContextCon "Recall":** pola SQLite memory store + `decide()`/`log_bug()` deterministik + CLI Python stdlib (untuk `memory.py` dan analisis trajektori writeup). BUKAN kode mentah — harness PLE punya protokol sendiri (taskbridge). Meko TIDAK dipakai (tidak relevan — tiap task terisolasi, tanpa server).

**Yang TIDAK dipakai:** Vertex AI berbayar, GCP trial (butuh kartu), Docker di VM (tidak didukung), model self-hosted GPU (tidak ada GPU), provider-hosted tools (dilarang: web search, code execution, dsb.), web search (diblokir proxy evaluasi).

---

## 4. Milestone + estimasi waktu (8 Des → 5 Jan)

| Milestone | Tanggal | Isi | Kriteria selesai |
|---|---|---|---|
| **M0 — Akses + fondasi** | 8–11 Des | (a) Fadli: akun HF + accept terms + token via jalur aman. (b) Repo GitHub publik dibuat, fork `plan-verify` + `taskbridge.py` masuk. (c) `uv` terpasang (VM, home-local), `kit validate` lolos. (d) Cek ukuran image task + estimasi disk/waktu GitHub Actions. | HF token bekerja (`hf download` 1 task kecil berhasil); `kit validate` pass; estimasi Actions tertulis. **GO/NO-GO #1 (11 Des): tanpa HF, STOP.** |
| **M1 — Harness v1 + mini-eval** | 12–16 Des | (a) Harness v1: plan-verify + MCP client + verify_tools (unit/constraint/file check) + memory SQLite. (b) `mini_eval.py` jalan: harness vs 1 task `checks` lokal, tanpa Docker. (c) Probe kuota 3 jalur model gratis. | 1 task `checks` selesai end-to-end lokal dengan skor terukur + trajektori tersimpan. **GO/NO-GO #2 (16 Des): mini-eval tidak jalan → STOP.** |
| **M2 — Dev subset + failure analysis** | 17–22 Des | Mini-eval 5–6 task (campur `checks` + `rubric` termudah). Ablasi: verifier on/off, effort high vs medium, Gemini vs Opus (2 model, data rubrik 3). Catat semua kegagalan nyata (salah baca drawing, salah clause, unit error, berhenti dini). | Skor per task + biaya/token tercatat; daftar kegagalan ≥5 pola nyata; 1 ablasi dengan delta skor. |
| **M3 — Validasi resmi via Actions** | 21–26 Des | Workflow `kit check` di GH Actions sampai `ready to submit`. Lalu `eval/run.py --tasks <subset checks>` di Actions → `artifacts/` sah + manifest. (Paralel dengan M2.) | `kit check` = `ready to submit`; artifacts subset (target 6–8 task) tervalidasi `kit artifacts`. **GO/NO-GO #3 (26 Des): kit check gagal total / artifacts tidak bisa dihasilkan → STOP atau submit writeup-only? (diputuskan saat itu — tanpa artifacts entri ditolak, jadi praktis STOP).** |
| **M4 — Perbesar + writeup** | 27 Des–2 Jan | Tambah task artifacts (target 8–12 task total) bila waktu/kuota memungkinkan. Tulis writeup ≤2.000 kata + 3 figure (arsitektur, skor-vs-biaya, breakdown kegagalan). Review: 5 kriteria rubrik ter-cover semua. | Writeup draft lengkap + figure jadi; artifacts final tervalidasi. |
| **M5 — Final + submit** | 3–5 Jan | Final `kit check`, commit final (kode + artifacts satu commit), push. Submit Writeup di Kaggle (butuh kata fadli). Buffer 2 hari untuk gagal Actions / rate limit. | Submit terkirim sebelum 5 Jan 23:59 UTC. |

**Catatan waktu:** Milestone di atas padat tapi realistis untuk kerja builder paralel (harness + mini-eval + Actions bisa jalan beriringan setelah M0). Yang paling tidak pasti: kecepatan model gratis (rate limit) dan waktu per task di Actions — karena itu M2 pakai subset kecil dulu.

---

## 5. Risiko + mitigasi

| Risiko | Dampak | Mitigasi |
|---|---|---|
| HF tidak memberi akses / lambat | Fatal (tanpa task, tidak ada yang diuji) | Ajukan segera (M0); kalau >1 minggu tanpa jawaban, STOP. |
| GitHub Actions tidak muat (disk 14 GB / 6 jam/job / 4 CPU) | Artifacts sah tidak bisa dihasilkan | Hanya subset `checks` (tanpa world image 17 GB); 1 task/job (matrix); cek ukuran image di M0. Fallback terakhir: writeup + harness tanpa artifacts = entri ditolak — jadi ini go/no-go, bukan "tetap submit". |
| Rate limit model gratis (Coarena $5/hari, AI Studio, CrowLLM) | Dev run lambat / gagal | 3 jalur + backoff + retry; subset kecil; effort rendah untuk iterasi; jadwalkan run besar malam hari (kuota harian reset). |
| Model Coarena ≠ model Vertex persis | Skor dev ≠ skor Stage 2 | Dokumentasikan jujur di writeup (model + jalur + judge yang dipakai); pilih model yang namanya sama (Gemini 3.8 Flash); cross-check 1 task dengan 2 jalur bila memungkinkan. |
| Judge lokal (Infinall Opus) ≠ judge resmi | Skor rubric lokal meleset | Judge yang sama (Opus 5.5) → variasi hanya beberapa poin (disebut di docs); laporkan sebagai rentang, bukan angka mutlak. |
| Harness crash / protocol violation di task | Task = 0 (tapi deliverable yang sudah ditulis tetap dinilai) | Smoke test + MCP test di kit check; mini-eval di banyak task; tangkap `cancel` → `done`; retry 429/5xx, jangan retry 400 tanpa ubah request. |
| Saingan sudah sebulan jalan; top 100 ketat | Gagal Stage 1 | Writeup adalah senjata utama (50/100 poin dari insight + reasoning, bukan skor mentah); fokus ke analisis kegagalan yang jujur + ablasi nyata, bukan klaim skor besar. |
| Satu submission per tim | Tidak ada kesempatan kedua | Jangan submit sebelum M5; semua iterasi di branch, submit hanya commit final yang tervalidasi. |
| Hadiah butuh W-8BEN + dokumen | Tertunda bila menang | Catat dari awal; fadli isi form hanya bila menang (bukan sekarang). |

---

## 6. Keputusan jujur

**LANJUT — dengan 3 checkpoint go/no-go.** Alasan lanjut:
1. **Tidak ada blocker yang mustahil.** Docker diatasi via GitHub Actions (publik, gratis, Docker tersedia); model gratis terverifikasi hidup hari ini (Coarena gemini-3-8-flash menjawab); judge Opus 5.5 tersedia gratis via Infinall; harness tinggal memperluas sample 518 baris yang sudah jadi.
2. **Tidak ada uang yang keluar.** Semua jalur $0: repo publik, Actions publik, model gratis, judge gratis, dataset gratis (akun HF saja). Satu-satunya "biaya" adalah waktu builder.
3. **Bar hadiah rendah + pareto menguntungkan kita.** Mean ≥0,138 untuk masuk frontier itu rendah (benchmark ini sulit; kebanyakan sistem skor kecil). Sistem murah (Gemini Flash) dengan skor menengah bisa masuk frontier — dan ranking di frontier ditentukan skor, bukan biaya. Target realistis: **lolos Stage 1 top 100** (writeup kuat + artifacts subset sah). Menang top 3 butuh harness + model yang jauh lebih kuat — peluang kecil, tapi entri Stage 1 yang bagus adalah tiket lotre yang sah.
4. **Skill-nya cocok.** Ini persis keahlian wowo: agent harness + tool-use loop + evaluasi mandiri (ContextCon Recall, builder Muse). Bukan genre baru.

Alasan untuk TIDAK lanjut (yang akan memicu STOP di checkpoint): HF menolak/lambat memberi akses dataset; atau GitHub Actions terbukti tidak bisa menjalankan `kit check`/`eval/run.py` (disk/waktu); atau model gratis ternyata tidak kuat menahan run dev (rate limit keras). Kalau salah satu terjadi, berhenti terang-terangan dan laporkan — jangan buang waktu build buta.

**Yang dibutuhkan dari fadli (segera, M0):**
1. **Akun Hugging Face** (gratis, dari HP): daftar → buka `huggingface.co/datasets/google/physical-engineerings-last-exam` → accept terms → buat **read token** → serahkan via jalur aman (bukan chat biasa).
2. **"Ya" untuk repo GitHub publik baru** `ple-agent-harness` di `bangfadli121-arch` (publik dari awal — lebih mudah untuk Actions gratis).
3. Submit writeup final nanti (3–5 Jan) — diputuskan saat M5, bukan sekarang.

**Yang TIDAK dilakukan sesi ini (sesuai batas):** tidak buat akun baru, tidak daftar kompetisi, tidak submit apa pun, tidak bayar/top-up/trial kartu kredit, tidak install Docker, tidak menjalankan kode kit/eval (hanya baca sebagai teks — clone kit sempat kena execution-risk check, jadi tidak ada satu pun perintah kit yang dijalankan).

---

## 7. Sumber (yang dibaca sesi ini)

- Kaggle overview: `kaggle.com/competitions/physical-engineerings-last-exam` (dibaca 8 Des 2026).
- Kaggle rules: `.../physical-engineerings-last-exam/rules` (dibaca 8 Des 2026).
- Repo kit (baca saja): `github.com/google-research/ple` — README, `kit/README.md`, `eval/README.md`, `docs/rules.md`, `docs/models.md`, `docs/protocol.md`, `docs/artifacts.md`, `docs/local-models.md`, `eval/dev_set.yaml`, `sample_submissions/README.md`, `sample_submissions/minimal/serve.py`, `sample_submissions/plan-verify/serve.py`, `kit/models.py`, `kit/model_proxy/config.yaml`. Clone lokal: `~/workspace/ple-research/` (referensi baca saja).
- Dataset HF: `huggingface.co/datasets/google/physical-engineerings-last-exam` (gated, dibaca 8 Des 2026).
- Ringkasan sekunder (untuk tanggal Stage 1/pemenang + gambaran umum): dev.to Dev Opportunity Radar #27, thegenaimagazine.com, devgrantsdaily.com, community.oneshopai.com.
- Verifikasi langsung: Coarena `gemini-3-8-flash` menjawab "OK" 8 Des 2026 (~4,8 dtk; 57/58 completion token adalah reasoning tersembunyi). Docker tidak ada (`docker: command not found`). `uv` tidak ada. Python 3.12.3 ada.
- Catatan pihak ketiga (bukan kerja wowo): post Boltbook tentang groundwork PLE menyebut blocker yang sama (tanpa Docker, 1,5 core, Vertex berbayar, dataset gated) — dipakai sebagai pembanding saja, bukan dasar keputusan.
