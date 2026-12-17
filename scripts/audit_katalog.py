"""Tahap 1 — Audit katalog Trading Economics (Rancangan §10.1).

Menghasilkan, di folder docs/audit/:
  katalog_TE_<tanggal>.csv          seluruh indikator yang dikembalikan TE per negara (apa adanya)
  matriks_ketersediaan_<tanggal>.csv negara × indikator kandidat: tersedia?, sumber asal, unit, frekuensi,
                                     penyesuaian (SA/NSA), simbol, tanggal terakhir, freshness
  kamus_data_<tanggal>.csv           templat kamus data (Rancangan §3) — kolom yang tidak bisa diisi
                                     otomatis ditandai PERLU_VERIFIKASI

Pemakaian (dari folder proyek):
  set TE_API_KEY=kunci_anda            (Windows)   |   export TE_API_KEY=kunci_anda   (macOS)
  python scripts/audit_katalog.py
"""
from __future__ import annotations

import sys
from datetime import date
from pathlib import Path

import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
try:
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
except Exception:
    pass
from src import konfigurasi as K  # noqa: E402
from src.kualitas import status_freshness  # noqa: E402
from src.te_client import TEClient, TEError  # noqa: E402

FREK = {"daily": "D", "weekly": "W", "monthly": "M", "quarterly": "Q", "yearly": "A", "annual": "A"}


def main():
    sys.path.insert(0, str(K.AKAR))
    from buat_dashboard import baca_kunci
    te = TEClient(baca_kunci(None), umur_cache_jam=0)
    if te.tamu:
        print("PERINGATAN: TE_API_KEY tidak ditemukan — memakai kunci tamu (cakupan sangat terbatas).")
    keluar = K.AKAR / "docs" / "audit"
    keluar.mkdir(parents=True, exist_ok=True)
    tgl = date.today().isoformat()
    ng, ind = K.negara(), K.indikator()

    semua, gagal = [], []
    for _, n in ng.iterrows():
        try:
            df = te.ringkasan_negara(n["te_nama"])
            df["negara_id"] = n["id"]
            semua.append(df)
            print(f"  {n['nama']:<18} {len(df):>4} indikator")
        except TEError as e:
            gagal.append((n["nama"], str(e)))
            print(f"  {n['nama']:<18} GAGAL: {e}")
    if not semua:
        print("Tidak ada katalog yang berhasil diambil.")
        return
    kat = pd.concat(semua, ignore_index=True)
    kat.to_csv(keluar / f"katalog_TE_{tgl}.csv", index=False, encoding="utf-8-sig")

    kat["_k"] = kat["Category"].str.lower()
    baris = []
    for _, n in ng.iterrows():
        for _, i in ind.iterrows():
            m = kat[(kat["negara_id"] == n["id"]) & (kat["_k"] == i["te_kategori"].lower())]
            if m.empty:
                baris.append({"negara_id": n["id"], "negara": n["nama"], "indikator_id": i["id"],
                              "indikator": i["nama"], "te_kategori": i["te_kategori"], "tersedia": False})
                continue
            b = m.iloc[0]
            f = FREK.get(str(b.get("Frequency", "")).lower(), i["frekuensi"])
            baris.append({"negara_id": n["id"], "negara": n["nama"], "indikator_id": i["id"], "indikator": i["nama"],
                          "te_kategori": i["te_kategori"], "tersedia": True, "judul_te": b.get("Title"),
                          "sumber_asal": b.get("Source"), "url_sumber": b.get("SourceURL"), "unit": b.get("Unit"),
                          "frekuensi_te": b.get("Frequency"), "penyesuaian": b.get("Adjustment"),
                          "simbol": b.get("HistoricalDataSymbol"), "nilai_pertama": b.get("FirstValueDate"),
                          "tanggal_terakhir": b.get("LatestValueDate"),
                          "freshness": status_freshness(pd.to_datetime(b.get("LatestValueDate"), errors="coerce"), f),
                          "frekuensi_sesuai_kamus": f == i["frekuensi"]})
    mat = pd.DataFrame(baris)
    mat.to_csv(keluar / f"matriks_ketersediaan_{tgl}.csv", index=False, encoding="utf-8-sig")

    kamus = mat[mat["tersedia"]].copy()
    for kol in ["konsep_stok_arus_indeks_laju", "riil_nominal", "tahun_dasar", "cakupan",
                "basis_qoq_saar", "waktu_rilis_utc", "status_preliminary_final", "putus_seri"]:
        kamus[kol] = "PERLU_VERIFIKASI"
    kamus["konsep_kandidat"] = kamus["indikator_id"].map(ind.set_index("id")["konsep"])
    kamus.to_csv(keluar / f"kamus_data_{tgl}.csv", index=False, encoding="utf-8-sig")

    ringkas = mat.pivot(index="negara", columns="indikator", values="tersedia").sum()
    print("\nKetersediaan per indikator (jumlah negara):")
    print(ringkas.sort_values().to_string())
    if gagal:
        print("\nGagal:", gagal)
    print(f"\nBerkas tersimpan di {keluar}")


if __name__ == "__main__":
    main()
