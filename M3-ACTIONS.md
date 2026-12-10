# M3 — Aksi push + kit-check (9 Des 2026)

## Push ke GitHub (repo bangfadli121-arch/ple-agent-harness, branch main)

Recon awal (9 Des ~23:05 WIB): `runs` = 0 — kit-check belum pernah jalan.
Cek tree repo: `eval-local/tasks/` belum ada sama sekali di repo, jadi
`wind-stage1-parse/files/` HARUS di-push penuh (bukan cuma instruction.txt).
M2-REPORT.md, M2.5-REPORT.md, eval-local/test_write_chunking.py sudah identik
di repo (blob SHA cocok) — tidak di-push ulang.

Di-push 9 Des 2026 (total 42 file, semua terverifikasi via tree API:
ukuran + blob SHA cocok dengan `git hash-object` lokal):
- M3-REPORT.md (baru, 5973 byte, sha 206ead31dd44)
- serve.py (M3, 36496 byte, sha 3e1f02fea570) — skeleton checkpoint + heredoc tracking
- harness/prompts.py (M3, 3998 byte, sha b96e40d20d36)
- eval-local/test_m3_checkpoint.py (baru, 6314 byte, sha 895d9846f7a7)
- eval-local/tasks/wind-stage1-parse/instruction.txt (baru, 3656 byte, sha b85120523e9b)
- eval-local/tasks/wind-stage1-parse/files/ — 37 file (3,5 MB: task.md,
  library 5 file, project 28 file, templates 4 file, output/.keep),
  semua OK 201, semua SHA cocok.

TIDAK di-push (sesuai larangan): eval-local/runs/*, *.log, workdir run,
trajectories.db, .env / kredensial.

HEAD repo setelah push: commit 1773097a9ae27fb95327e5d8098478d61472efb8
("M3: add wind stage-1 parse task files", 2026-12-09T16:14:54Z).

## Kit-check dispatch

- Dispatch: 9 Des 2026 23:15 WIB (16:15:12Z), workflow_dispatch
  kit-check.yml @ main, input default (no_smoke=false, rebuild=false —
  helper dispatch tidak punya parameter inputs, default workflow sudah
  false/false).
- Run id: **48346643661** (run_number 1, pertama kali workflow ini jalan)
- URL: https://github.com/bangfadli121-arch/ple-agent-harness/actions/runs/48346643661

## BLOKIR YANG SUDAH DIKETAHUI SEBELUM RUN

GET /repos/.../actions/secrets (9 Des ~23:08 WIB) = `{"total_count": 0,
"secrets": []}` — **secret repo COARENA_API_KEY BELUM DI-SET**.
Workflow kit-check.yml butuh secret ini untuk proxy LiteLLM
(langah "Start the model proxy"). Run ini kemungkinan besar gagal di
langkah proxy / model — itu BUKAN salah kode M3.

Perintah tugas: JANGAN set secret itu sendiri (butuh kredensial).
Langkah yang dibutuhkan fadli / main agent:
1. Buka https://github.com/bangfadli121-arch/ple-agent-harness/settings/secrets/actions
2. New repository secret, Name: `COARENA_API_KEY`,
   Value: key Coarena 'wowo' (free tier, dari Secure Vault)
3. Re-run workflow (Actions > kit check > Re-run, atau dispatch ulang).

## Status run

- 23:15 WIB: in_progress (baru mulai).
- 23:25 WIB: **completed / failure** (10 menit). Run id 48346643661.
  - Sukses: Check out this entry, Check out the PLE kit, Install uv,
    Set up Python 3.12, Install LiteLLM.
  - **Gagal: "Start the model proxy"** (setelah 60x retry 5 detik,
    "proxy did not come up", exit 1).
  - Skipped: "Run kit check" — kit check TIDAK PERNAH JALAN.
    "Ready to submit" BELUM terbukti; kode M3 belum teruji sama sekali
    oleh workflow ini.
  - Log lengkap: /tmp/kitcheck-logs.zip (diunduh via `logs`); step 7
    "Start the model proxy" berisi traceback.
  - Artifact kit-check-logs (id 16304974562, 1801 byte) hanya berisi
    /tmp/litellm.log, bukan hasil kit check.

## Penyebab gagal (dari log, terverifikasi — DUA masalah)

1. **Secret `COARENA_API_KEY` belum di-set di repo** (sudah diketahui
   sebelum dispatch: `GET .../actions/secrets` = total_count 0; log
   step 7 menampilkan `COARENA_API_KEY:` kosong). Tanpa ini proxy
   tidak punya key upstream Coarena. BLOKIR — butuh fadli/main agent
   yang set (langkah di atas); subagent TIDAK boleh set secret sendiri.
2. **Bug workflow (independen dari secret — run akan gagal lagi di
   langkah yang sama walau secret sudah di-set):** LiteLLM versi baru
   (>=1.112) menolak boot tanpa master key:
   `litellm.proxy.auth.master_key_boot_check.UnsafeMasterKeyError:
   LiteLLM proxy refused to start: no master key is set... Neither
   general_settings.master_key nor the LITELLM_MASTER_KEY environment
   variable is set.` Config `proxy/litellm_config.yaml` sengaja tanpa
   master_key (kit secret scan menolak file yang mirip API key), dan
   script lokal `proxy/start_low.sh` mengatasinya dengan
   `export LITELLM_DANGEROUSLY_PERMIT_WEAK_OR_UNSET_MASTER_KEY=true`
   — tapi langkah "Start the model proxy" di
   `.github/workflows/kit-check.yml` TIDAK men-set env itu.
   **File yang perlu diperbaiki: `.github/workflows/kit-check.yml`,
   langkah "Start the model proxy": tambah env
   `LITELLM_DANGEROUSLY_PERMIT_WEAK_OR_UNSET_MASTER_KEY: 'true'`
   (satu baris, sama seperti start_low.sh lokal).**
   Perintah tugas: jangan ubah workflow seenaknya — perbaikan ini
   menunggu persetujuan / dikerjakan main agent.
   Setelah (1) secret di-set DAN (2) workflow diperbaiki, re-run
   kit-check (dispatch ulang / Re-run di Actions).
