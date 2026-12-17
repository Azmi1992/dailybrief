# Matriks kandidat indikator — belum merupakan katalog data terverifikasi

Daftar ini menjelaskan kebutuhan analisis, bukan menjamin ketersediaan di TE atau menetapkan seluruh indikator wajib. Ticker final, panjang seri, definisi, unit, akses, dan ketepatan waktu masih perlu diaudit per negara. Satu indikator ditampilkan pada tab utamanya; tab lain dapat merujuknya tanpa menggandakan skor.

| Tab | Kelompok indikator kandidat | Metode pembacaan | Batas perbandingan utama |
|---|---|---|---|
| Siklus Ekonomi | PDB riil | qoq SA yang disetarakan basisnya; yoy sebagai konteks; rilis dan revisi terpisah. | SAAR versus qoq biasa, real versus nominal, tahun dasar dan cakupan. |
| Siklus Ekonomi | Produksi industri | Pertumbuhan riil yoy dan momentum SA bila tersedia. | Industri total versus manufaktur; tidak otomatis mewakili sektor jasa. |
| Siklus Ekonomi | Penjualan ritel | Volume/riil dan momentum SA; cakupan disebut. | Penjualan nominal tidak disandingkan sebagai konsumsi riil tanpa deflator. |
| Siklus Ekonomi | PMI/survei usaha | Level terhadap acuan survei dan perubahan; manufaktur/jasa dipisahkan. | Indeks difusi bukan persen pertumbuhan; keluasan negara/sektor berbeda. |
| Siklus Ekonomi | Tenaga kerja | Perubahan employment, pengangguran dan partisipasi sesuai definisi. | Employment naik dan pengangguran naik dapat bersamaan karena partisipasi. |
| Siklus Ekonomi | Ekspor/impor | Volume atau nilai riil bila tersedia; nilai nominal menjadi tampilan berbeda. | Kurs dan harga komoditas mengubah nilai tanpa perubahan volume. |
| Inflasi dan Kebijakan | CPI umum | yoy dan momentum mtm SA; base effects dibaca eksplisit. | CPI/HICP/PCE, bobot, dan cakupan berbeda. |
| Inflasi dan Kebijakan | Inflasi inti | Tekanan mendasar sesuai definisi nasional. | Pengecualian food/energy/taxes berbeda; bukan definisi universal. |
| Inflasi dan Kebijakan | PPI/harga input | Tekanan biaya dengan jeda dan jalur transmisi yang dijelaskan. | Tidak otomatis diteruskan seluruhnya ke CPI. |
| Inflasi dan Kebijakan | Suku bunga kebijakan | Level, perubahan keputusan, tanggal berlaku. | Instrumen operasional dan rezim berbeda; level bukan ukuran stance universal. |
| Inflasi dan Kebijakan | Ekspektasi/konsensus | Horizon sama; surprise dibanding konsensus yang dibekukan sebelum rilis. | Konsensus dan TEForecast tidak dipertukarkan. |
| Kondisi Keuangan dan Risiko | Yield pemerintah/spread | Level serta perubahan bps; tenor dan benchmark sama. | Likuiditas, premi term dan risiko negara berbeda; yield turun bukan otomatis risiko turun. |
| Kondisi Keuangan dan Risiko | Kurs | Persen perubahan dengan orientasi kutipan jelas. | Bilateral versus indeks efektif; mata uang domestik per USD versus kebalikannya. |
| Kondisi Keuangan dan Risiko | Ekuitas/volatilitas | Perubahan harga dan volatilitas di horizon konsisten. | Price index versus total return, jam penutupan dan komposisi indeks. |
| Kondisi Keuangan dan Risiko | Komoditas energi/logam/pangan | Harga dan perubahan; kelompok komoditas dipisah. | Spot versus futures, rollover, mata uang, unit dan peran ekspor/impor. |
| Kondisi Keuangan dan Risiko | Cadangan, utang, neraca eksternal | Kerentanan sebagai konteks berfrekuensi rendah. | Tidak digabung langsung sebagai bukti stres harian atau skor krisis. |

## Peta layar setiap tab

1. Satu ringkasan utama dengan satu sampai dua bukti paling menentukan; narasi hanya berubah jika datanya berubah.
2. Heatmap negara–indikator dan grafik momentum/level yang dipilih pengguna, dengan periode setiap sel.
3. Bagian perbandingan yang memisahkan kejadian rilis baru dari perubahan ekonomi pada periode yang sama.
4. Panel terbuka/tutup untuk formula, metadata, sumber, revisi, dan kelengkapan data. Ini bagian dari tab, bukan tab keempat.

## Syarat agar seri masuk skor

Definisi dan arah interpretasinya benar; sejarah memadai untuk metode yang dipilih; periode dan freshness memenuhi aturan seri; normalisasi/bobot tercatat; cakupan tidak menggandakan agregat. Jika belum memenuhi syarat, seri dapat tetap ditampilkan sebagai informasi terpisah dengan keterangan, atau tidak ditampilkan. Data hilang tidak dipaksa menjadi nol atau sinyal aman.
