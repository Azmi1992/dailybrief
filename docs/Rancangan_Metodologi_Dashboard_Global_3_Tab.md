# Rancangan metodologi dashboard makro global berbasis Trading Economics

Tanggal: 17 Desember 2026. Cakupan dikonfirmasi pengguna: pemantauan ekonomi global lintas negara. Tahap pekerjaan: riset dan rancangan; belum membangun dashboard atau menarik data berlangganan.

## Tujuan dan tiga tab

**Dashboard harus menjelaskan posisi siklus, tekanan harga, dan perubahan kondisi pembiayaan lintas negara.** Tiga tab berikut merupakan satu alur analisis: kegiatan ekonomi → inflasi dan respons kebijakan → kondisi keuangan dan risiko. Setiap tab memiliki ringkasan analitis, bukti utama, perbandingan negara, serta panel metode dan kualitas data yang dapat dibuka. Tidak ada tab keempat atau kumpulan subtab yang mengulang seluruh navigasi.

| Tab utama | Pertanyaan analitis | Isi inti | Keluaran yang dibaca pimpinan |
|---|---|---|---|
| **1. Siklus Ekonomi** | Ekonomi negara mana yang menguat atau melemah, dan seberapa luas perubahannya? | PDB riil, produksi industri, penjualan ritel riil, survei kegiatan usaha, tenaga kerja, perdagangan riil bila tersedia. | Peta momentum lintas negara; sebaran ekspansi; pergeseran dibanding rilis sebelumnya; faktor yang konsisten/bertentangan. |
| **2. Inflasi dan Kebijakan** | Apakah tekanan harga mereda, dan bagaimana arah respons moneter? | Inflasi umum/inti, momentum harga, suku bunga kebijakan, riwayat keputusan; konsensus pra-rilis dan prakiraan dipisahkan. | Disinflasi versus kenaikan kembali tekanan harga; perbandingan inflasi dan sasaran yang definisinya cocok; arah penyesuaian suku bunga. |
| **3. Kondisi Keuangan dan Risiko** | Apakah pembiayaan melonggar atau mengetat, dan dari mana tekanan global muncul? | Imbal hasil, spread jika tersedia, kurs, ekuitas, volatilitas, harga komoditas; kerentanan eksternal/fiskal terpilih sebagai konteks. | Perubahan biaya pendanaan dan harga risiko; lokasi tekanan; komoditas yang berubah; penjelasan keterbatasan sinyal. |

Nama Inggris opsional pada judul kecil: **Growth & Business Cycle; Inflation & Policy; Financial Conditions & Risks**. Nama negara, variabel, unit, dan periode selalu terlihat. Narasi menyampaikan implikasi yang didukung data, bukan mengulang nama indikator.

## 1. Pisahkan data, metode, dan kesimpulan

Trading Economics (TE) digunakan sebagai saluran data, bukan sebagai pengganti metodologi ekonomi. Simpan sumber resmi asal setiap seri. Ketersediaan satu jenis indikator pada TE belum membuktikan cakupannya lengkap untuk semua negara atau paket akses pengguna.

- **Data aktual:** angka yang diumumkan institusi asal; tandai preliminary/revised jika tersedia.
- **Konsensus:** ekspektasi sebelum rilis, bukan aktual dan bukan TEForecast.
- **TEForecast:** prakiraan vendor dengan horizon dan waktu pembentukan yang perlu dicatat.
- **Hasil olahan:** momentum, indeks, sinyal, atau proyeksi tim; jelaskan metode dan cakupannya.
- **Penilaian analis:** interpretasi atas beberapa bukti; tidak mengubah korelasi menjadi sebab-akibat.

Dokumentasi [calendar schema](https://docs.tradingeconomics.com/economic_calendar/schema/) secara eksplisit membedakan Forecast (konsensus) dan TEForecast (prakiraan TE). Historical endpoint mencantumkan periode observasi, frekuensi, identitas seri dan LastUpdate; jangan menganggap LastUpdate selalu sama dengan waktu rilis awal. [Dokumentasi historical](https://docs.tradingeconomics.com/indicators/historical/).

## 2. Cakupan negara dan pembandingan

Mulai dari kelompok ekonomi yang relevan terhadap kegiatan, perdagangan, pembiayaan, dan komoditas global: negara besar, kelompok pembanding Asia, serta eksportir/importir komoditas terpilih. Daftar final mengikuti matriks ketersediaan dan kesetaraan definisi, bukan sekadar jumlah negara terbanyak.

- Perlakukan **kawasan euro** sebagai agregat regional; jangan menjumlahkan kembali negara anggotanya dalam total yang sama.
- Tampilkan jumlah negara yang datanya memenuhi syarat pada setiap perbandingan. Negara tanpa data tidak dihitung sebagai stagnan atau tidak berisiko.
- **Breadth berbobot sama** menjelaskan sebaran antarnegara, bukan laju PDB dunia. Jangan menamainya pertumbuhan global.
- Agregat berbobot ukuran ekonomi hanya ditambahkan bila bobot, tahun dasar, konsep (misalnya PPP versus nominal), cakupan negara, dan aturan pembaruannya tersedia dan dijelaskan. Jangan menjumlahkan laju pertumbuhan nasional tanpa pembobotan.
- Pilih cohort pembanding yang stabil untuk pembacaan perubahan waktu; tampilkan perubahan cakupan agar komposisi sampel tidak menyerupai perubahan ekonomi.

## 3. Kamus data sebelum grafik

Untuk setiap kombinasi negara–indikator, dokumentasikan:

| Elemen | Informasi minimum |
|---|---|
| Identitas | ID internal, ticker/ID TE yang benar-benar diverifikasi, nama indikator, negara/agregat, institusi asal dan URL. |
| Konsep | Stok/arus/indeks/laju/rasio; nominal/riil; mata uang; skala; harga berlaku/konstan; tahun dasar; cakupan sektor/populasi. |
| Waktu | Frekuensi asli, periode referensi, waktu rilis UTC, waktu pembaruan vendor, waktu pengambilan, tanggal keputusan bila relevan. |
| Penyesuaian | SA/NSA, penyesuaian hari kerja, qoq biasa/qoq annualised, yoy/mtm/ytd; jangan menebak dari judul singkat. |
| Status | Aktual/prakiraan/konsensus; preliminary/final/revised; vintage; putus seri; data hilang; akses tersedia/tidak tersedia. |
| Pengolahan | Formula, arah interpretasi, pilihan agregasi, periode estimasi, bobot, versi metode, serta syarat kelayakan sinyal. |

Tanggal terbaru keseluruhan dashboard tidak menggantikan tanggal setiap angka. Simpan data mentah dan hasil olahan secara terpisah; setiap nilai hasil olahan harus dapat ditelusuri ke observasi sumber.

## 4. Aturan transformasi dan penyelarasan

1. **Pertahankan frekuensi asli untuk tampilan dasar.** Tanggal rilis dan periode ekonomi merupakan dua sumbu waktu berbeda. Grafik indikator menggunakan periode referensi; kalender berita menggunakan waktu rilis.
2. **Pilih agregasi menurut konsep.** Arus bulanan dapat dijumlahkan menjadi arus triwulanan; stok menggunakan posisi akhir atau rata-rata sesuai pertanyaan. Harga harian menjadi rata-rata atau penutupan periode sesuai tujuan. Jangan menjumlahkan indeks, harga, rasio, atau suku bunga.
3. **Jangan mengisi PDB triwulanan dengan interpolasi lalu menyebutnya data bulanan.** Jika dilakukan nowcasting, hasil estimasi diberi label dan interval ketidakpastian.
4. **Pisahkan level dari momentum.** Level yang lebih tinggi dari negara lain tidak membuktikan pertumbuhan lebih cepat. Pertumbuhan yoy digunakan bersama ukuran jangka pendek yang dapat dibandingkan, bukan sendirian.
5. **Gunakan momentum jangka pendek hanya pada seri yang sesuai.** Untuk level riil positif dan telah SA, pilihan kandidat adalah perubahan rata-rata tiga bulan terhadap tiga bulan sebelumnya: m_t = 100 × [(mean(x_t,x_t−1,x_t−2) / mean(x_t−3,x_t−4,x_t−5)) − 1]. Bandingkan dengan mtm SA dan rilis resmi; ini bukan formula universal untuk rasio, survei, atau data NSA.
6. **Konversi qoq annualised bila diperlukan dan basisnya terbukti.** qoq = 100 × [(1 + saar/100)^(1/4) − 1]. Nilai hasil konversi diberi label; jangan disamakan dengan yoy.
7. **Bersihkan kesalahan, pertahankan guncangan ekonomi nyata.** Revisi tahun dasar, pandemi, perang, dan perubahan definisi ditandai; pemotongan outlier hanya untuk model bila dibenarkan dan diuji. Grafik aktual tidak diam-diam dihaluskan.
8. **Data usang tidak menjadi data terkini.** Penilaian freshness menggunakan jadwal/frekuensi seri, periode terbaru dan keterlambatan rilis; bukan satu batas hari untuk semua variabel.

## 5. Metodologi tab Siklus Ekonomi

### Baseline: indikator asli, momentum, dan breadth

Tampilkan PDB riil sebagai jangkar triwulanan dan indikator bulanan sebagai bukti kondisi terbaru. Pisahkan survei kegiatan usaha dari realisasi produksi/penjualan. PMI di atas 50 menunjukkan persepsi ekspansi menurut desain survei, bukan pertumbuhan produksi sebesar angka indeksnya.

Gunakan dua lapis perbandingan:

- **Posisi:** indikator di atas atau di bawah acuan yang relevan, misalnya PMI terhadap 50 atau pertumbuhan riil terhadap nol sesuai konsep.
- **Arah:** momentum membaik atau memburuk dibanding periode pembanding yang sama, setelah memperhitungkan volatilitas dan revisi.

Indeks awal harus dinamai **ringkasan momentum**, bukan otomatis leading indicator, output gap, probabilitas resesi, atau ukuran kesejahteraan. Untuk seri yang tidak memiliki acuan ekonomi yang sama, tampilkan terpisah sampai orientasi dan normalisasinya teruji.

Definisi kandidat breadth: B_t = 100 × jumlah negara dengan momentum positif dan data memenuhi syarat / jumlah negara dengan data memenuhi syarat. Tampilkan penyebut dan perbandingan cohort tetap. Untuk breadth indikator dalam negara, gunakan kelompok produksi, permintaan, survei dan tenaga kerja agar banyaknya seri sejenis tidak mendominasi. Bobot sama per kelompok merupakan baseline transparan untuk diuji, bukan temuan empiris paling unggul.

Jika normalisasi diperlukan, z_i,t = (x_i,t − μ_i,train) / σ_i,train. Parameter hanya dari data yang tersedia pada jendela estimasi, bukan keseluruhan sejarah termasuk masa depan. Uji normalisasi robust (median/MAD) sebagai alternatif; perubahan tanda atau skala harus terdokumentasi.

### Pengembangan bersyarat: dynamic factor dan mixed-frequency nowcasting

Uji model terhadap benchmark sederhana (misalnya autoregresif dan bridge equation). Pilih model berdasarkan akurasi di luar sampel, stabilitas, kebutuhan data, dan kemudahan menjelaskan perubahan proyeksi setelah rilis. Model kompleks tidak wajib untuk membuka dashboard. Leading power harus dibuktikan terhadap target dan horizon; tidak cukup karena garis terlihat mendahului PDB.

OECD membedakan growth cycle dari resesi dalam arti penurunan level aktivitas; sinyal perlambatan tidak otomatis berarti resesi. [OECD CLI](https://www.oecd.org/en/data/datasets/oecd-composite-leading-indicators-clis.html), [FAQ metodologi dan revisi](https://www.oecd.org/en/data/insights/data-explainers/2024/04/composite-leading-indicators-frequently-asked-questions.html).

## 6. Metodologi tab Inflasi dan Kebijakan

- Bandingkan inflasi umum dan inti dengan definisi yang jelas. Indeks inti berbeda antarnegara dan tidak selalu mengeluarkan komponen yang sama.
- Pasangkan yoy dengan momentum harga SA jika tersedia untuk membaca base effects. Tidak membuat mtm SA dari yoy saja.
- Selisih terhadap sasaran inflasi hanya dihitung jika sasaran eksplisit, periode, rentang, serta indeks acuannya terverifikasi. Tanpa itu tampilkan inflasi aktual tanpa skor pencapaian sasaran.
- Suku bunga kebijakan ditampilkan sebagai level, perubahan keputusan, dan tanggal berlaku. Perbandingan tingkat bunga nominal saja tidak menentukan ketat-longgarnya stance lintas negara.
- Suku bunga riil ex ante memerlukan ekspektasi inflasi dengan horizon yang sesuai. Suku bunga kebijakan dikurangi inflasi yoy terkini dapat ditampilkan sebagai pendekatan ex post, bukan otomatis real policy stance atau selisih terhadap r-star.
- Warna inflasi tidak dinilai baik/buruk hanya dari tanda perubahan: penurunan inflasi menuju sasaran berbeda dari deflasi, begitu pula suku bunga naik/turun bergantung konteks.

### Kejutan rilis

Surprise = actual first release − consensus frozen before release, dengan unit dan horizon sama. Standardised surprise = surprise / standar deviasi forecast errors pada jendela historis yang hanya memakai rilis terdahulu. Konsensus kosong → N/A, bukan nol; tidak diganti TEForecast. Kejutan inflasi positif berarti di atas ekspektasi, bukan kabar positif. Jangan mencampur besar kejutan dengan besar pertumbuhan aktual.

Revisi atas rilis sebelumnya dicatat terpisah dari kejutan rilis baru. Rata-rata kejutan lintas indikator tidak ditampilkan sampai definisi, normalisasi, pembobotan dan vintage tersedia.

## 7. Metodologi tab Kondisi Keuangan dan Risiko

Kelompokkan bukti menjadi biaya pendanaan, harga risiko/likuiditas, nilai tukar dan aset, serta komoditas. Bedakan kondisi keuangan mengetat dari stres, dan bedakan keduanya dari kerentanan jangka panjang. Tingkat utang atau cadangan devisa dapat menjelaskan kerentanan, tetapi tidak menjadi bukti stres harian.

- Tampilkan perubahan yield/spread dalam bps, harga dalam persen sesuai horizon, serta level yang relevan. Kurs harus mempunyai konvensi yang jelas agar apresiasi/depresiasi tidak terbalik.
- Harga komoditas naik tidak diberi satu penilaian universal; maknanya berbeda bagi eksportir, importir, inflasi, dan pendapatan fiskal.
- Jangan menyamakan VIX, dolar AS, yield AS dan ekuitas AS sebagai empat bukti independen. Indeks komposit harus menguji korelasi dan konsentrasi faktor yang sama.
- Baseline menampilkan komponen dan ringkasan per kelompok. FCI berbasis PCA/dynamic factor ditambahkan setelah cakupan seri cukup dan interpretasi tanda/loading stabil; indeks AS tidak dinamai global tanpa menjelaskan bahwa itu proksi terbatas.
- Kalibrasi alert terhadap definisi kejadian dan kerugian salah sinyal. Persentil atau deviasi standar hanya label posisi relatif sebelum kinerja prediktifnya diuji, bukan probabilitas krisis.

Metode FCI memiliki tujuan yang berbeda: komponen statistik bersama tidak otomatis sama dengan dampak pada pertumbuhan. [Federal Reserve, FCI-G](https://www.federalreserve.gov/econres/notes/feds-notes/a-new-index-to-measure-us-financial-conditions-20230630.html?stream=business), [BIS, financial conditions](https://www.bis.org/publications/aer-2025/financial-conditions-changing-global-financial-system).

## 8. Data real-time dan revisi

Simpan setidaknya empat waktu: periode referensi, waktu rilis, waktu pembaruan vendor, dan waktu pengambilan. Snapshot di masa depan tidak boleh dipakai untuk merekonstruksi apa yang diketahui pada tanggal lampau tanpa bukti vintage.

Dokumentasi TE menyediakan [calendar point-in-time](https://docs.tradingeconomics.com/economic_calendar/point-in-time/). Namun contoh endpoint dan rentang tanggal saja belum membuktikan bahwa seluruh vintage konsensus/aktual setiap indikator dapat direkonstruksi pada akses pengguna. Uji satu kasus revisi yang diketahui dan satu konsensus pra-rilis, verifikasi parameter/perilaku serta hak akses; bedakan layanan kalender dari arsip vintage seri historis yang lengkap.

[Series changes](https://docs.tradingeconomics.com/indicators/changes/) dapat membantu pemutakhiran, tetapi daftar perubahan bukan pengganti penyimpanan seluruh nilai sebelum revisi. Arsip snapshot dimulai sejak sistem beroperasi; keterbatasan sejarah harus dilaporkan.

## 9. Validasi sebelum sinyal digunakan

| Pengujian | Syarat keputusan |
|---|---|
| Kesetaraan data | Periksa definisi, unit, musim, basis tahun, tanggal dan nilai sampel terhadap institusi asal; buat daftar seri yang tidak layak dibandingkan. |
| Backtest waktu nyata | Gunakan vintage dan kalender ketersediaan yang benar. Jika memakai data final dengan jadwal rilis simulasi, sebut pseudo-real-time dengan data revisi, bukan real-time penuh. |
| Model proyeksi | Rolling/expanding origin; semua normalisasi, imputasi, pemilihan variabel, parameter dan tuning menggunakan data yang tersedia saat itu. Bandingkan RMSE/MAE dan bias per horizon/negara. |
| Sinyal titik balik | Definisikan target dan kronologi acuan per negara; ukur lead/lag, sinyal terlambat, kejadian terlewat dan false alarms. Jangan menyalin tanggal resesi AS untuk seluruh negara. |
| Robustness | Uji cohort stabil, alternatif bobot, kehilangan satu kelompok data, pandemi, perubahan rezim dan sensitivitas normalisasi. |
| Revisi dan ketidakpastian | Ukur perubahan sinyal saat data direvisi; bedakan ketidakpastian model dari data yang belum rilis. |
| Kegagalan operasional | Data terlambat/akses gagal/seri berganti harus menghasilkan status jelas, bukan grafik berhenti diam-diam atau angka nol. |

Tidak ada ambang warna, bobot atau jumlah minimum observasi yang diperlakukan sebagai hasil riset sebelum dikalibrasi. Kandidat parameter harus diberi label dan ditetapkan dalam konfigurasi yang dapat diaudit.

## 10. Tahapan pelaksanaan dan hasil yang diperlukan

1. **Audit data:** matriks negara–indikator, metadata, panjang seri, akses, missingness dan jadwal rilis.
2. **Dashboard deskriptif:** tepat tiga tab; indikator aktual dan perubahan yang sah; tidak menunggu semua model selesai.
3. **Ringkasan momentum dan kejutan rilis:** setelah cakupan stabil, konsensus pra-rilis serta vintage terbukti.
4. **Model lanjutan:** nowcasting dan FCI hanya bila lolos benchmark/robustness dan dapat dijelaskan.
5. **Operasional:** pembaruan mengikuti rilis; cache, logging, versioning dan arsip revisi; jadwal mengikuti batas akses dan frekuensi, bukan janji semua indikator real-time.

Sebelum implementasi masih diperlukan: paket akses TE yang tersedia, negara prioritas final, ketersediaan ticker/seri, dan kesepakatan distribusi dashboard. Tahap riset ini tidak membaca kunci API, tidak membeli layanan, dan tidak mengubah portal atau otomasi yang dikerjakan pihak lain.

## Status riset Undermind

Riset khusus **selesai** pada 17 Desember 2026: [Metodologi Dashboard Makro Global Tiga Tab](https://app.undermind.ai/projects/479ea9e3-dc26-4c87-8689-86ea86f366a8?path=/Metodologi%20Dashboard%20Makro%20Global%20Tiga%20Tab). Hasil pencarian menampilkan 291 rujukan; laporan sintesis dan 12 ringkasan teratas diperiksa, disertai pembacaan teks penuh terarah terhadap Bräuning–Koopman (2014) dan Arrigoni–Bobașu–Venditti (2022) melalui Undermind. Tidak mengklaim seluruh rujukan dibaca penuh. Hasil riset memperkuat rancangan transparan di atas, dengan penajaman berikut. Kelayakan empiris pada data TE pengguna belum diuji.

## 11. Penajaman setelah hasil riset

### A. Breadth harus memakai periode dan indikator yang sama

Bedakan dua produk yang sah tetapi menjawab pertanyaan berbeda:

- **Common-period breadth:** misalnya persentase negara dengan momentum produksi industri positif pada satu bulan referensi yang sama. Ini bukan persentase negara dengan PDB berekspansi; seri produksi tidak mewakili seluruh ekonomi.
- **Latest-available snapshot:** memakai data terbaru yang layak pada setiap negara, tetapi periode negara dapat berbeda. Tampilkan rentang tanggal dan distribusi usia data; jangan memberinya satu label bulan yang menyesatkan.

Jangan mengganti produksi industri yang belum rilis dengan PMI agar heatmap terlihat lengkap. Breadth PMI disajikan sebagai ukuran berbeda dengan acuan surveinya sendiri. Sinyal titik balik juga berbeda dari warning sebelum kejadian; metode yang baik mengklasifikasikan masa lalu belum tentu memberi peringatan tepat waktu.

Rujukan: Grossman, Mack dan Martínez-García (2014), **A New Database of Global Economic Indicators**, [DOI](https://doi.org/10.3233/JEM-140391) — metadata/abstrak dalam hasil pencarian, teks penuh belum tersedia; Stekler dan Zhao (2020), **Predicting U.S. Business Cycle Turning Points Using Real-Time Diffusion Indexes Based on a Large Data Set**, [DOI](https://doi.org/10.1007/s41549-020-00046-y) — ringkasan laporan Undermind dari teks penuh, bukan replikasi penulis.

### B. Model global berbasis survei layak menjadi pembanding, bukan langsung dipasang

**Composite global indicators from survey data: the Global Economic Barometers** menunjukkan jalur membangun indikator global dari survei dengan pengujian terhadap benchmark. Namun ragam tujuan, sampel, timing dan vintage harus dibedakan. Rancangan dashboard tidak menyalin bobot, horizon lead, atau akurasi penelitian ke data TE tanpa pengujian. [Abberger dkk., 2022, DOI](https://doi.org/10.1007/s10290-021-00449-8); dukungan dibaca dari laporan Undermind berbasis teks penuh yang tersedia.

### C. Indeks sederhana merupakan benchmark yang serius, dengan syarat desainnya lengkap

**Measuring Financial Conditions using Equal Weights Combination** menemukan hasil yang kompetitif bagi equal weights dalam sejumlah pengujian lintas negara, tetapi tidak membuktikan keunggulan pada semua negara, target atau jenis krisis. Penelitian memakai sign alignment dan standardisasi; beberapa detail jendela normalisasi serta missingness tidak menjadi resep real-time lengkap. Sejumlah seri juga menggunakan centered moving average yang melibatkan observasi sesudah titik yang diukur. [Arrigoni, Bobașu dan Venditti, 2022, DOI](https://doi.org/10.1057/s41308-022-00170-y). Pembacaan teks penuh terarah tersedia pada catatan bukti.

Untuk implementasi dashboard, **rata-rata per kelompok lalu antarkelompok** adalah pilihan desain penulis untuk mengurangi dominasi kelompok yang memiliki banyak seri, bukan salinan metode equal weight per indikator dalam paper tersebut. Tanda kurs tidak dipukul rata; kurs tetap di luar skor baseline sampai saluran pembiayaan/perdagangan yang relevan dapat dibenarkan. Semua pemulusan sinyal terkini harus one-sided; jangan menyalin centered smoothing untuk dashboard real-time.

Skor baseline FCI hanya dihitung jika kelompok wajib yang ditetapkan sebelumnya tersedia. Jika tidak, tampilkan komponen tanpa skor; jangan mengubah komposisi bobot diam-diam. Uji alternatif tanda, bobot, cohort dan penghapusan seri berkorelasi.

### D. Kejutan konsensus berbeda dari news model

Kejutan konsensus adalah aktual dikurangi ekspektasi survei sebelum rilis. **News model** adalah aktual dikurangi ekspektasi bersyarat model. Keduanya dapat berbeda dan tidak dijumlahkan sebagai ukuran yang sama. Surprise yang positif belum tentu aktivitas kuat; ekspektasinya dapat sangat rendah. Jika indeks kejutan menggunakan jendela bergulir, perubahan skor dapat disebabkan rilis lama keluar dari jendela tanpa berita baru. Laporkan mekanisme itu.

Rujukan: Scotti (2016), **Surprise and Uncertainty Indexes: Real-Time Aggregation of Real-Activity Macro Surprises**, dari laporan Undermind berbasis teks penuh. Metadata Undermind mengaitkan entri jurnal dengan [DOI versi SSRN](https://doi.org/10.2139/ssrn.2412159); tautan ini dicatat sebagai versi kerja, bukan dipastikan DOI artikel jurnal.

### E. Ambang publikasi dan ambang peringatan adalah dua hal berbeda

Kelengkapan data menentukan apakah ringkasan boleh ditampilkan. Warning menentukan keputusan menghadapi risiko ekonomi. Batas cakupan yang diajukan laporan adalah kandidat operasional, bukan temuan bahwa risiko meningkat pada angka tertentu. Tetapkan keduanya terpisah dan uji sensitivitas; tidak menyalin ambang contoh dari laporan sebagai parameter final.

### F. Definisi berhasil sebelum implementasi

Versi pertama berhasil bila setiap angka dapat ditelusuri, perbandingan definisinya sah, pembaruan/revisi terlihat, serta ketiga tab menjawab pertanyaan masing-masing dengan jelas. Model lanjutan berhasil bila menambah akurasi atau kualitas keputusan dibanding benchmark pada informasi yang tersedia saat itu. Banyaknya indikator, metode canggih, atau jumlah artikel bukan ukuran keberhasilan dashboard.

## 12. Keputusan desain yang direkomendasikan

- Tetapkan **tiga tab di awal berkas ini** sebagai struktur final konsep.
- Mulai dengan baseline indikator asli, momentum, breadth yang terdefinisi, distribusi negara, dan komponen kondisi keuangan. Tidak ada satu skor gabungan yang merangkum pertumbuhan, inflasi dan risiko menjadi baik/buruk.
- Audit katalog TE sebelum memilih negara, ticker dan skor final. Negara/periode yang tidak memenuhi syarat tetap terlihat sebagai keterbatasan, bukan disamarkan lewat imputasi.
- Pilih nowcasting, FCI dan warning model setelah pengujian; dokumentasi metode dan metadata tetap berada di panel tiap tab.
- Lanjutkan ke prototipe setelah cakupan data dan akses yang benar-benar tersedia diketahui. Riset ini belum menghasilkan dashboard operasional atau menjamin hak distribusi data.
