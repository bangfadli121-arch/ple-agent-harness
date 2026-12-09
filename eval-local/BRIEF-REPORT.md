# BRIEF-REPORT — wind-diaphragm-shear (M3, Kaggle PLE Agent Harness)

Tanggal: 9 Des 2026. Script + brief dibuat tanpa model (deterministic, stdlib only).

## File yang dibuat

| File | Ukuran | Keterangan |
|---|---|---|
| `~/workspace/kaggle-ple-agent-harness/eval-local/make_brief.py` | 20.151 B | stdlib only; baca `parsed_data.json` + `panel_data.json`, tulis `brief.md` |
| `~/workspace/kaggle-ple-agent-harness/eval-local/brief.md` | **12.275 B, 179 baris** | target < 12.288 B dan 150–250 baris: TERPENUHI |
| `~/workspace/kaggle-ple-agent-harness/eval-local/BRIEF-REPORT.md` | file ini | ringkasan + spot-check + koreksi |

## Determinisme

- `python3 make_brief.py` dijalankan 2x, `cmp` kedua output: **byte-identik**.
- Output script byte-identik dengan draft final yang sudah dikompres tangan.
- Script meng-assert bentuk input sebelum menulis (315 Cp, 63 panel, 63 panel 2024,
  12 zona, 16 deck, 10 chord, 5+5 chord/collector, f'c 5000, total zona 39.600 sf)
  dan gagal keras bila ada yang tidak cocok, bukan menulis brief yang salah.
- Semua angka di brief dihitung script dari file parse (bukan hardcode): rentang Cp,
  baris panel per wall line, luas neto zona, baris deck/chord, panjang line,
  EAx/EAy, Ke dan q(z).

## Isi brief (sesuai tugas a–g)

1. Tujuan + 5 deliverable + spek sheet/kolom + skoring (0.4p + 0.6[h=1]O, register ≤150 baris).
2. Angin: V=115 mph, Kd=0.85, Kzt=1.19, Ke=0.8671, q_h=28.75 / q_p(31)=29.37 /
   q_p(36)=30.31 psf, rentang Cp per keluarga (B1–B4, P), 12 skenario W01–W12.
3. Geometri as-built: 63 panel, 6 wall line, beda vs schedule 2024, opening S14.
4. Deck catalogue (16 kode) + chord/collector (10 line, 10 section) + koneksi + cost cap.
5. Governing vs superseded vs bangunan lain (Hall B/A1).
6. Prosedur DIAPH-MT 1.0 (§9) + VE-1 (7 nilai ekspektasi) + lokasi file.
7. Instruksi kerja: kerjakan dari brief; buka sumber hanya untuk spot-check satu angka;
   SOURCE menang bila ada selisih.

## Hasil spot-check (langsung ke file sumber, bukan percaya parse buta)

| Cek | Hasil |
|---|---|
| V=115, Kd=0.85, Kzt=1.19 | Cocok dengan AHJ NDDC-AHJ-014 §2, kriteria Rev2 §4.2, TS-2026-02 §4 (verifikasi sesi M2.5) |
| Cp acak vs CSV sumber (2.520 baris) | S14-B2 az180 = 0.5773; W13-B3 az45 = −0.4143; S09-B3 az225 = 0.6081 — ketiganya cocok persis dengan parse |
| Jumlah panel 63 vs DXF | P-PANEL LWPOLYLINE di PC-S02 DXF = 63; panel_data.json = 63 |
| Deck catalogue 16 kode vs CDS-B36 | Kode + nominal plf + G' cocok (contoh: D22-36/4-2 980/17.8) |
| Zona | Total neto 39.600 sf; Z22/Z32 3.200 (well), Z23/Z33 3.400, Z43 1.200 (notch) |
| q / Ke (hitung ulang) | Ke = exp(−0.0000362·3940) = 0.8671; q28 = 28.75, q31 = 29.37, q36 = 30.31 psf |
| EAx / EAy (hitung ulang) | 29.000×4.0/40 = 2.900; 29.000×2.4/5 = 13.920 kip/ft |
| Panjang chord/collector | 10 line terhitung dari endpoint JSON, semua cocok (C-S 180 … O-W 30 ft) |
| Opening 2024 | 10 panel (`openings_shown` ≠ none), cocok dengan daftar draft |

## Koreksi terhadap premis / draft lama

1. **Premis tugas salah — `panels_2024` berisi 63 panel, bukan 12 panel S01–S12.**
   Dikonfirmasi ke PC-S01 xlsx (64 baris = header + 63). Brief menulis 63.
2. **BARU (ditemukan saat konversi draft → script): zona Z41/Z43 tertukar di draft.**
   Draft lama menulis "Z42/Z43 3600; Z41 1200". Yang benar: **Z43 = 1.200 sf**
   (zona notch), Z41 = 3.600 sf. Bukti ganda: rect zona di `parsed_data.json`
   (Z43 = x180–240, y120–180, neto 1.200) + S-201 Note 8:
   "ZONE Z43 IS BOUNDED BY THE GENERATOR YARD NOTCH". Brief final sudah benar.
3. **Pembulatan chord PL10x5/8: kompresi 113 kips, bukan 112.**
   Nilai sumber 112,5 kips; script lama membulatkan banker's (112). Brief memakai
   round-half-up (113), konsisten dengan tension 187,5 → 188. Nilai sumber tetap
   112,5 di `parsed_data.json`.
4. **Opening S14 (field-cut 8×12 ft, IFC S14-O1) dipertahankan** sebagai satu-satunya
   opening as-built yang tidak ada di schedule 2024 — total opening as-built 11.
   PC-S01 Note 4 mengonfirmasi field opening tidak tampil di schedule 2024.

## Yang sengaja dipangkas demi < 12 KB (data lengkap tetap di JSON)

- $/sf deck dan berat plf chord (ada di `deck_catalogue` / `chord_schedule`).
- Endpoint lengkap chord/collector (ada di `chords` / `collectors`).
- Kolom "n" tabel Cp (n = 504 per keluarga, derivable: 63 panel × 8 azimuth).
- Kolom tebal panel per line (tebal dinyatakan di intro panel; 7 panel 10-inci disebut).

## Siap untuk stage 2/3?

**Ya.** Brief 12.275 B / 179 baris, semua angka kunci terverifikasi ke sumber,
script deterministik dan bisa di-run ulang. Stage 2/3 bekerja dari brief +
`parsed_data.json` + `panel_data.json`; bila butuh angka yang dipangkas di atas,
ambil dari JSON, bukan dari sumber mentah.

## Yang TIDAK dilakukan (sesuai batasan tugas)

- Tidak menjalankan mini_eval / run wind / model apa pun.
- Tidak mengubah `serve.py` atau file harness lain.
- Tidak push ke GitHub.
- Tidak membaca grader/tests.
