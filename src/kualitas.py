"""Kualitas data: periode, freshness per frekuensi, dan matriks ketersediaan (Rancangan §3, §4.8, §9)."""
from __future__ import annotations

import pandas as pd

from . import konfigurasi as K

LABEL_FREK = {"D": "harian", "W": "mingguan", "M": "bulanan", "B": "dua bulanan", "Q": "triwulanan", "A": "tahunan"}


def periode_akhir(t: pd.Series, frekuensi: str) -> pd.Series:
    """Normalkan tanggal ke AKHIR periode referensi (bulan/triwulan/tahun)."""
    t = pd.to_datetime(t)
    if frekuensi == "M":
        return t + pd.offsets.MonthEnd(0)
    if frekuensi == "Q":
        return t + pd.offsets.QuarterEnd(0)
    if frekuensi == "A":
        return t + pd.offsets.YearEnd(0)
    return t.dt.normalize() if hasattr(t, "dt") else t.normalize()


def label_periode(t: pd.Timestamp, frekuensi: str) -> str:
    if pd.isna(t):
        return "—"
    t = pd.Timestamp(t)
    if frekuensi in ("M", "B"):
        return t.strftime("%b %Y")
    if frekuensi == "Q":
        return f"T{t.quarter} {t.year}"
    if frekuensi == "A":
        return str(t.year)
    return t.strftime("%d %b %Y")


def status_freshness(periode_terakhir, frekuensi: str, hari_ini: pd.Timestamp | None = None,
                     indikator_id: str | None = None) -> str:
    """'terkini' / 'usang' / 'tidak ada data' — batas per frekuensi dari parameter.yaml."""
    if periode_terakhir is None or pd.isna(periode_terakhir):
        return "tidak ada data"
    hari_ini = hari_ini or pd.Timestamp.today().normalize()
    batas = (K.parameter().get("freshness_indikator") or {}).get(indikator_id) or K.parameter()["freshness"].get(frekuensi, 75)
    umur = (hari_ini - pd.Timestamp(periode_terakhir)).days
    return "terkini" if umur <= batas else "usang"


def ringkas_seri(obs: pd.DataFrame) -> pd.DataFrame:
    """Satu baris per negara–indikator: periode terakhir, nilai, jumlah observasi, freshness."""
    if obs.empty:
        return pd.DataFrame(columns=["negara_id", "indikator_id", "periode_terakhir", "nilai_terakhir",
                                     "n_obs", "frekuensi", "freshness"])
    g = obs.sort_values("periode").groupby(["negara_id", "indikator_id"])
    r = g.agg(periode_terakhir=("periode", "last"), nilai_terakhir=("nilai", "last"),
              n_obs=("nilai", "size"), frekuensi=("frekuensi", "last"),
              last_update=("last_update", "last"), diambil_utc=("diambil_utc", "last")).reset_index()
    r["freshness"] = [status_freshness(p, f, indikator_id=i)
                      for p, f, i in zip(r["periode_terakhir"], r["frekuensi"], r["indikator_id"])]
    return r


def matriks_ketersediaan(obs: pd.DataFrame, meta: pd.DataFrame) -> pd.DataFrame:
    """Negara × indikator dengan status: terkini / usang / tidak tersedia."""
    ng, ind = K.negara(), K.indikator()
    r = ringkas_seri(obs)
    kunci = pd.MultiIndex.from_product([ng["id"], ind["id"]], names=["negara_id", "indikator_id"]).to_frame(index=False)
    m = kunci.merge(r, how="left", on=["negara_id", "indikator_id"])
    m["freshness"] = m["freshness"].fillna("tidak tersedia")
    if meta is not None and not meta.empty:
        m = m.merge(meta.drop(columns=["kategori_te"], errors="ignore"), how="left",
                    on=["negara_id", "indikator_id"])
    return m
