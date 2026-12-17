"""Bangkitkan Dashboard Makro Global sebagai satu berkas HTML (dijalankan dari CMD).

Contoh (dari folder proyek, di Anaconda Prompt / CMD):
  python buat_dashboard.py                      data Trading Economics, buka di browser
  python buat_dashboard.py --demo               data sintetis untuk menguji tampilan
  python buat_dashboard.py --kelompok Asia      hanya kelompok Asia
  python buat_dashboard.py --tarik-ulang        abaikan cache, tarik ulang dari TE
  python buat_dashboard.py --help               semua opsi

Kunci API TE dibaca berurutan dari: --kunci, variabel lingkungan TE_API_KEY, lalu berkas kunci_te.txt
di folder ini. Tanpa kunci: akses tamu TE (cakupan sangat terbatas).
Hasil: output/Dashboard_Makro_Global_<tanggal_jam>.html dan output/Dashboard_Makro_Global_terbaru.html
"""
from __future__ import annotations

import argparse
import os
import sys
import time
import webbrowser
from datetime import datetime
from pathlib import Path

AKAR = Path(__file__).resolve().parent
sys.path.insert(0, str(AKAR))

try:  # konsol CMD Windows kadang bukan UTF-8
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    sys.stderr.reconfigure(encoding="utf-8", errors="replace")
except Exception:
    pass


PLACEHOLDER = {"isi_kunci_anda_di_sini", ""}
SUMBER_KUNCI = {"asal": None}


def _kunci_dari_berkas(f: Path) -> str | None:
    if not f.exists():
        return None
    for baris in f.read_text(encoding="utf-8-sig", errors="ignore").splitlines():
        baris = baris.strip().strip('"').strip("'")
        if baris.upper().startswith("TE_API_KEY"):
            baris = baris.split("=", 1)[-1].strip().strip('"').strip("'")
        if baris and not baris.startswith("#") and baris not in PLACEHOLDER:
            return baris
    return None


def baca_kunci(arg: str | None) -> str | None:
    """Urutan: --kunci, TE_API_KEY, kunci_te.txt, kunci_te.txt.txt, kunci_te.txt.contoh (bila sudah diisi).
    Nilai kunci tidak pernah dicetak ke layar atau log."""
    if arg:
        SUMBER_KUNCI["asal"] = "argumen --kunci"
        return arg.strip()
    if os.environ.get("TE_API_KEY"):
        SUMBER_KUNCI["asal"] = "variabel lingkungan TE_API_KEY"
        return os.environ["TE_API_KEY"].strip()
    for nama in ["kunci_te.txt", "kunci_te.txt.txt", "kunci_te.txt.contoh"]:
        k = _kunci_dari_berkas(AKAR / nama)
        if k:
            SUMBER_KUNCI["asal"] = f"berkas {nama}"
            return k
    return None


LOG: list[str] = []


def cetak(teks: str = "") -> None:
    """Tampilkan di CMD sekaligus simpan untuk log .txt."""
    print(teks)
    LOG.append(teks)


def simpan_log(folder: Path, cap: str, akhiran: str) -> Path:
    berkas = folder / f"log_CMD_{cap}{akhiran}.txt"
    berkas.write_text("\n".join(LOG) + "\n", encoding="utf-8-sig")
    (folder / f"log_CMD_terbaru{akhiran}.txt").write_text("\n".join(LOG) + "\n", encoding="utf-8-sig")
    return berkas


def main():
    p = argparse.ArgumentParser(description="Bangkitkan Dashboard Makro Global (HTML).")
    p.add_argument("--demo", action="store_true", help="pakai data sintetis (tanpa internet)")
    p.add_argument("--kunci", help="kunci API TE (lebih aman lewat TE_API_KEY atau kunci_te.txt)")
    p.add_argument("--kelompok", help="filter kelompok negara, pisahkan koma: 'Asia,Ekonomi besar,Komoditas'")
    p.add_argument("--semua-negara", action="store_true", help="tidak membatasi ke cohort tetap")
    p.add_argument("--mulai", type=int, default=0,
                   help="tahun awal tampilan grafik (bawaan: seluruh sejarah; data selalu ditarik sejak awal)")
    p.add_argument("--tarik-ulang", action="store_true", help="abaikan cache dan tarik ulang dari TE")
    p.add_argument("--keluaran", help="path berkas HTML keluaran (opsional)")
    p.add_argument("--cdn", action="store_true", help="muat Plotly dari internet (berkas lebih kecil, perlu internet saat dibuka)")
    p.add_argument("--buka-dashboard", action="store_true", help="buka dashboard rinci (bawaan: buka DAILYBRIEF)")
    p.add_argument("--tanpa-buka", action="store_true", help="jangan buka browser setelah selesai")
    a = p.parse_args()

    kurang = []
    for modul, paket in [("pandas", "pandas"), ("numpy", "numpy"), ("plotly", "plotly"), ("yaml", "pyyaml"),
                         ("requests", "requests")]:
        try:
            __import__(modul)
        except ImportError:
            kurang.append(paket)
    if kurang:
        cetak("GALAT — pustaka Python belum terpasang: " + ", ".join(kurang))
        cetak(f"Jalankan sekali: pip install {' '.join(kurang)}   (atau klik ganda buat_dashboard.bat)")
        cetak(f"Python yang dipakai: {sys.executable} (versi {sys.version.split()[0]})")
        simpan_log(folder, cap, "_GALAT")
        sys.exit(1)
    from src.laporan_html import bangun
    from src.sumber import muat_demo, muat_te

    t0 = time.time()
    cap = f"{datetime.now():%Y%m%d_%H%M}"
    folder = AKAR / "output"
    folder.mkdir(exist_ok=True)
    akhiran = "_DEMO" if a.demo else ""
    bersih, lewati = [], False
    for x in sys.argv[1:]:  # nilai --kunci tidak pernah ditulis ke layar/log
        if lewati:
            bersih.append("***"); lewati = False; continue
        if x == "--kunci":
            bersih.append(x); lewati = True; continue
        if x.startswith("--kunci="):
            bersih.append("--kunci=***"); continue
        bersih.append(x if " " not in x else f'"{x}"')
    argumen = " ".join(bersih)
    cetak("=" * 72)
    cetak("DASHBOARD MAKRO GLOBAL — log CMD")
    cetak(f"Waktu      : {datetime.now():%d %b %Y %H:%M:%S} (waktu lokal komputer)")
    cetak(f"Perintah   : python buat_dashboard.py {argumen}".rstrip())
    cetak(f"Folder     : {AKAR}")
    cetak(f"Python     : {sys.executable} (versi {sys.version.split()[0]})")
    cetak("=" * 72)
    kelompok = [x.strip() for x in a.kelompok.split(",")] if a.kelompok else None
    if a.demo:
        cetak("Mode DEMO — data sintetis (bukan kondisi ekonomi sebenarnya).")
        D = muat_demo()
    else:
        kunci = baca_kunci(a.kunci)
        if kunci:
            cetak(f"Kunci API TE   : ditemukan dari {SUMBER_KUNCI['asal']} (nilai disembunyikan, "
                  f"{len(kunci)} karakter, format {'kunci:rahasia' if ':' in kunci else 'tanpa titik dua — periksa'})")
        else:
            cetak("Kunci API TE   : TIDAK ditemukan — memakai akses tamu (cakupan sangat terbatas)")
        cetak("Menarik data Trading Economics … (pertama kali bisa beberapa menit)")
        D = muat_te(kunci, kelompok_negara=kelompok, paksa=a.tarik_ulang)
    if D.get("cache"):
        c = D["cache"]
        cetak(f"Kesegaran data : {c['n_baru']} permintaan ditarik baru dari TE, {c['n_cache']} dari cache"
              + (f" (tertua diambil {c['cache_tertua'][:16].replace('T', ' ')} UTC)" if c.get("cache_tertua") else "")
              + ". Paksa tarik semua: buat_dashboard.bat --tarik-ulang")
    cetak("")
    cetak("Status pemuatan:")
    for s in D["status"] or [{"status": "ok", "komponen": "semua komponen", "pesan": "berhasil"}]:
        cetak(f"  [{s['status']}] {s['komponen']}: {s['pesan']}")
    obs = D["obs"]
    cetak("")
    cetak(f"Ringkasan data: {len(obs):,} observasi · {len(D['kalender']) if hasattr(D['kalender'], '__len__') else 0:,} "
          f"baris kalender · {len(D['pasar']) if hasattr(D['pasar'], '__len__') else 0:,} instrumen pasar")
    if len(obs):
        from src import konfigurasi as Kf
        from src.kualitas import label_periode, ringkas_seri
        ind = Kf.indikator().set_index("id")
        r = ringkas_seri(obs)
        cetak("")
        cetak(f"{'Indikator':<30}{'Negara':>7}{'Terkini':>9}{'Usang':>7}  Periode terbaru")
        cetak("-" * 72)
        for iid in ind.index:
            g = r[r["indikator_id"] == iid]
            if g.empty:
                cetak(f"{ind.loc[iid, 'nama'][:29]:<30}{0:>7}{'-':>9}{'-':>7}  tidak tersedia")
                continue
            cetak(f"{ind.loc[iid, 'nama'][:29]:<30}{len(g):>7}{int((g['freshness'] == 'terkini').sum()):>9}"
                  f"{int((g['freshness'] == 'usang').sum()):>7}  "
                  f"{label_periode(g['periode_terakhir'].max(), ind.loc[iid, 'frekuensi'])}")

    halaman = bangun(D, kelompok=kelompok, cohort=not a.semua_negara, tahun_mulai=a.mulai, plotly_cdn=a.cdn)
    tujuan = Path(a.keluaran) if a.keluaran else folder / f"Dashboard_Makro_Global_{cap}{akhiran}.html"
    tujuan.write_text(halaman, encoding="utf-8")
    terbaru = folder / f"Dashboard_Makro_Global_terbaru{akhiran}.html"
    if tujuan.resolve() != terbaru.resolve():
        terbaru.write_text(halaman, encoding="utf-8")
    cetak("")
    cetak(f"Selesai dalam {time.time() - t0:.0f} detik. Berkas HTML:")
    cetak(f"  {tujuan}")
    cetak(f"  {terbaru}")
    from src.infografis import bangun_infografis
    info_html = bangun_infografis(D, kelompok=kelompok, cohort=not a.semua_negara)
    info_f = folder / f"Infografis_Harian_{cap}{akhiran}.html"
    info_f.write_text(info_html, encoding="utf-8")
    (folder / f"Infografis_Harian_terbaru{akhiran}.html").write_text(info_html, encoding="utf-8")
    cetak("Infografis harian:")
    cetak(f"  {info_f}")
    cetak(f"  {folder / f'Infografis_Harian_terbaru{akhiran}.html'}")
    from src.dailybrief import bangun_dailybrief
    db_html = bangun_dailybrief(D, kelompok=kelompok, cohort=not a.semua_negara)
    db_f = folder / f"DailyBrief_{cap}{akhiran}.html"
    db_f.write_text(db_html, encoding="utf-8")
    (folder / f"DailyBrief_terbaru{akhiran}.html").write_text(db_html, encoding="utf-8")
    cetak("DAILYBRIEF:")
    cetak(f"  {db_f}")
    cetak(f"  {folder / f'DailyBrief_terbaru{akhiran}.html'}")
    log = simpan_log(folder, cap, akhiran)
    print(f"Log CMD tersimpan: {log}")
    if not a.tanpa_buka:
        webbrowser.open((tujuan if a.buka_dashboard else db_f).resolve().as_uri())


if __name__ == "__main__":
    try:
        main()
    except SystemExit:
        raise
    except BaseException:  # galat apa pun tetap tercatat di txt agar tidak perlu disalin dari CMD
        import traceback
        cetak("")
        cetak("GALAT — proses berhenti. Rincian teknis:")
        cetak(traceback.format_exc())
        folder = AKAR / "output"
        folder.mkdir(exist_ok=True)
        print(f"Log galat tersimpan: {simpan_log(folder, f'{datetime.now():%Y%m%d_%H%M}', '_GALAT')}")
        sys.exit(1)
