# Dashboard Makro Global — Pokja Pertumbuhan

Dashboard pemantauan ekonomi global lintas negara berbasis Trading Economics (TE), mengikuti
`docs/Rancangan_Metodologi_Dashboard_Global_3_Tab.md` (17 Des 2026). Tepat tiga tab:

| Tab | Pertanyaan | Isi versi ini (baseline deskriptif) |
|---|---|---|
| 1 · Siklus Ekonomi | Ekonomi mana yang menguat/melemah, seberapa luas? | Peta momentum negara × indikator, breadth (periode sama & snapshot terbaru) dengan penyebut, ringkasan momentum bobot sama per kelompok, grafik seri, PDB qoq disetarakan dari SAAR |
| 2 · Inflasi dan Kebijakan | Apakah tekanan harga mereda, ke mana arah moneter? | Inflasi umum/inti/mtm/PPI, suku bunga kebijakan + keputusan terakhir, bunga riil *ex post* (berlabel), kejutan rilis vs konsensus (TEForecast terpisah) |
| 3 · Kondisi Keuangan dan Risiko | Pembiayaan melonggar/mengetat, tekanan dari mana? | Yield 10Y (bps), kurs dinormalkan ke nilai mata uang domestik thd USD, indeks saham, VIX, komoditas per kelompok, kerentanan (utang, transaksi berjalan) sebagai konteks |

Setiap tab memiliki ringkasan analitis otomatis yang hanya berubah bila data berubah, dan panel
**Metode dan kualitas data** (formula, rujukan, freshness, metadata sumber asal). Model lanjutan
(nowcasting DFM/MIDAS, FCI, warning) sengaja **belum** dipasang — menunggu audit data dan uji benchmark (§10).

## Menjalankan lewat CMD (keluaran: satu berkas HTML)

Setiap kali dijalankan, dihasilkan dua berkas di folder `output\`:
- **`DailyBrief_terbaru.html`** — DAILYBRIEF gaya editorial (dibuka otomatis), tiga tab mengikuti konsep: Siklus Ekonomi · Inflasi & Kebijakan · Keuangan & Risiko. Tiap tab: sorotan berperingkat dengan median, *The One Number*, distribusi (donut), top movers, catatan kilat Indonesia, dan pita indikator kunci.
- **`Infografis_Harian_terbaru.html`** — satu halaman ringkas gaya laporan pasar harian, siap cetak A4: sorotan hari ini, Indonesia hari ini (rupiah, SBN 10Y, IHSG, BI-Rate), pasar global, mata uang kawasan, yield 10Y, komoditas relevan RI, tabel makro sekilas, dan rilis data 7 hari terakhir. Siap dicetak ke PDF A4 (Ctrl+P).
- **`Dashboard_Makro_Global_terbaru.html`** — dashboard rinci tiga tab (buka dengan `--buka-dashboard`).

Dashboard rinci dibangkitkan sebagai **satu berkas HTML mandiri** di folder `output\` — dapat dibuka di browser apa pun,
dikirim lewat email/Teams, atau dicetak, tanpa server. Grafik tetap interaktif (hover, zoom, klik legenda,
dropdown pilihan seri), dan tab berpindah tanpa memuat ulang.

**Sekali saja (persiapan)** — di CMD atau Anaconda Prompt:
```
cd /d "C:\Users\KEMENKEU\OneDrive - Kemenkeu\Aggregate dan Sektoral - Aggregate\Pokja Pertumbuhan\Dashboard_Makro_Global"
pip install -r requirements.txt
copy kunci_te.txt.contoh kunci_te.txt
notepad kunci_te.txt
```
(isi kunci API Trading Economics di `kunci_te.txt`; berkas ini jangan dibagikan)

**Membangkitkan dashboard:**
```
python buat_dashboard.py                         data TE terbaru, langsung dibuka di browser
python buat_dashboard.py --demo                  data sintetis (uji tampilan, tanpa internet)
python buat_dashboard.py --kelompok Asia         hanya kelompok Asia (pisahkan koma untuk beberapa)
python buat_dashboard.py --semua-negara          termasuk negara di luar cohort tetap
python buat_dashboard.py --mulai 2015            tampilan grafik mulai 2015 (data tetap ditarik sejak awal)
python buat_dashboard.py --tarik-ulang           abaikan cache, tarik ulang dari TE
python buat_dashboard.py --tanpa-buka            simpan saja, tidak membuka browser
python buat_dashboard.py --help                  semua opsi
```
Hasil: `output\Dashboard_Makro_Global_<tanggal_jam>.html` (arsip) dan `output\Dashboard_Makro_Global_terbaru.html`.
Plotly ditanam di dalam berkas (±5–6 MB) agar bisa dibuka tanpa internet; `--cdn` membuat berkas jauh lebih kecil
tetapi perlu internet saat dibuka.

**Klik ganda (tanpa mengetik)** — setiap .bat otomatis mengaktifkan Anaconda bila `python` belum dikenali CMD:
`buat_dashboard.bat` · `buat_dashboard_demo.bat` · `audit_katalog.bat` · `tarik_data.bat` (tarik data + HTML, untuk Task Scheduler).
Argumen juga bisa diteruskan: `buat_dashboard.bat --kelompok Asia`.

**Kunci API** dibaca berurutan dari `--kunci`, variabel `TE_API_KEY`, lalu `kunci_te.txt`. Tanpa kunci: akses tamu TE
(cakupan sangat terbatas). Bila jaringan kantor memakai proxy, set dulu `set HTTPS_PROXY=http://alamat-proxy:port`.
Bila koneksi ke TE gagal berulang, pemuatan dihentikan cepat dan dashboard tetap dibuat dengan peringatan yang jelas.

`app.py` (versi Streamlit) masih disertakan sebagai opsi, tetapi jalur utama kini HTML.

## Urutan kerja yang disarankan (Rancangan §10)

1. **Audit data** — `python scripts\audit_katalog.py` (atau `audit_katalog.bat`) → `docs/audit/` berisi katalog TE, matriks ketersediaan
   negara × indikator (sumber asal, unit, frekuensi, SA/NSA, simbol, tanggal terakhir) dan templat kamus data.
   Kolom `PERLU_VERIFIKASI` diisi manual terhadap institusi asal.
2. **Sesuaikan config** dengan hasil audit: `config/negara.yaml` (cakupan, cohort tetap),
   `config/indikator.yaml` (kategori TE, konsep, arah, masuk_skor), `config/parameter.yaml` (ambang kandidat,
   daftar negara PDB SAAR).
3. **Tarik data terjadwal** — `tarik_data.bat` di Task Scheduler (menarik data lalu membangkitkan HTML terbaru) menyimpan cache,
   snapshot kalender/pasar ber-cap waktu UTC, dan tabel olahan. Arsip vintage dimulai sejak sistem berjalan.
4. **Uji** — `python -m pytest tests`.

## Struktur folder

```
Dashboard_Makro_Global/
├─ buat_dashboard.py          CLI: bangkitkan dashboard HTML (3 tab)
├─ *.bat                      peluncur CMD (buat_dashboard, demo, audit, tarik_data)
├─ kunci_te.txt.contoh        templat kunci API
├─ output/                    berkas HTML hasil
├─ app.py                     opsional: versi Streamlit
├─ requirements.txt
├─ config/                    negara.yaml · indikator.yaml · parameter.yaml (semua KANDIDAT)
├─ src/
│  ├─ te_client.py            klien API TE: cache, retry, snapshot, kunci tidak pernah dilog
│  ├─ sumber.py               normalisasi TE → tabel baku (obs, meta, kalender, pasar, status) + data demo
│  ├─ transformasi.py         momentum, breadth, ringkasan momentum, SAAR→qoq, kejutan, bps, orientasi kurs
│  ├─ laporan_html.py         penyusun HTML: ringkasan, heatmap, grafik, tabel, panel metode
│  ├─ kualitas.py             periode referensi, freshness per frekuensi, matriks ketersediaan
│  └─ konfigurasi.py
├─ scripts/                   audit_katalog.py · tarik_data.py
├─ tests/                     uji metode & parsing TE (tanpa jaringan)
├─ data/                      raw (cache JSON) · snapshot (vintage) · olahan · log
└─ docs/                      rancangan metodologi · matriks kandidat indikator · audit/
```

## Aturan metode yang dijaga kode

- Data aktual, konsensus, TEForecast, hasil olahan, dan penilaian analis dipisahkan; konsensus kosong → n.a.
- Setiap angka membawa periode referensinya; freshness dinilai per frekuensi (bukan satu batas hari).
- Negara tanpa data tidak dihitung sebagai stagnan; penyebut breadth selalu tampil; ringkasan tidak tampil bila
  cakupan di bawah ambang publikasi.
- Momentum tidak dihitung melintasi celah data; tidak ada interpolasi PDB menjadi bulanan.
- Kawasan euro diperlakukan sebagai agregat; anggotanya tidak dimasukkan ke breadth yang sama.
- Warna inflasi/komoditas menunjukkan arah, bukan baik/buruk; tidak ada skor gabungan pertumbuhan-inflasi-risiko.
- Semua ambang/bobot di `config/parameter.yaml` berstatus kandidat sampai dikalibrasi.

## Yang perlu diverifikasi sebelum dipakai untuk pimpinan

- Nama kategori TE dan ketersediaannya per negara pada paket langganan (jalankan audit).
- Basis PDB qoq (SAAR vs qoq biasa), riil vs nominal penjualan ritel, SA/NSA inflasi mtm.
- Satuan perubahan yield di endpoint pasar TE (diasumsikan poin persen → dikali 100 menjadi bps).
- Kemampuan point-in-time kalender TE untuk vintage konsensus pada akses Anda.
- Hak distribusi data sesuai lisensi TE sebelum dashboard dibagikan di luar unit.
