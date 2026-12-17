"""Transformasi dan metode baseline (Rancangan §4–§7, §11).

Semua fungsi murni (tanpa I/O) agar dapat diuji. Parameter berasal dari config/parameter.yaml.
"""
from __future__ import annotations

import numpy as np
import pandas as pd

from . import konfigurasi as K

# --------------------------------------------------------------- konversi basis
def saar_ke_qoq(saar: float | pd.Series):
    """qoq = 100 × [(1 + SAAR/100)^(1/4) − 1]  (Rancangan §4.6). Hanya bila basis SAAR terbukti."""
    return 100 * ((1 + np.asarray(saar, dtype=float) / 100) ** 0.25 - 1)


# --------------------------------------------------------------- momentum
def _jendela(frekuensi: str) -> int:
    return K.parameter()["momentum"]["jendela_bulan"] if frekuensi == "M" else 1


def momentum(seri: pd.Series, konsep: str, frekuensi: str) -> pd.Series:
    """Momentum jangka pendek sesuai konsep seri.

    indeks_sa (level riil positif, SA): m_t = 100 × [mean(x_t..x_t−2) / mean(x_t−3..x_t−5) − 1]   (%)
    laju_*/tingkat/difusi             : mean(x_t..x_t−2) − mean(x_t−3..x_t−5)                     (poin)
    Untuk seri triwulanan/tahunan jendela = 1 (perubahan terhadap periode sebelumnya).
    Seri harus berurutan menurut periode dan TIDAK berisi celah yang diisi.
    """
    w = _jendela(frekuensi)
    rata = seri.rolling(w, min_periods=w).mean()
    sebelum = rata.shift(w)
    if konsep == "indeks_sa":
        if (seri <= 0).any():
            return pd.Series(np.nan, index=seri.index)
        return 100 * (rata / sebelum - 1)
    return rata - sebelum


def satuan_momentum(konsep: str) -> str:
    return "%" if konsep == "indeks_sa" else ("poin" if konsep in ("difusi", "survei") else "pp")


def tabel_momentum(obs: pd.DataFrame, indikator: pd.DataFrame) -> pd.DataFrame:
    """Hitung momentum per negara–indikator; kolom 'skor_arah' = momentum × arah (positif = menguat)."""
    hasil = []
    info = indikator.set_index("id")
    for (nid, iid), g in obs.sort_values("periode").groupby(["negara_id", "indikator_id"]):
        if iid not in info.index:
            continue
        i = info.loc[iid]
        g = g.copy()
        f = g["frekuensi"].dropna().iloc[-1] if "frekuensi" in g and g["frekuensi"].notna().any() else i["frekuensi"]
        # celah periode -> jangan dihitung lintas celah (momentum hanya bila periode berurutan)
        frek = {"M": "ME", "Q": "QE", "A": "YE"}.get(f)
        if frek:
            g = g.drop_duplicates("periode", keep="last").set_index("periode").asfreq(frek).reset_index()
            g["negara_id"], g["indikator_id"] = nid, iid
        g["frekuensi"] = f
        g["momentum"] = momentum(g["nilai"], i["konsep"], f)
        g["skor_arah"] = g["momentum"] * (i["arah"] if pd.notna(i["arah"]) else 0)
        hasil.append(g.dropna(subset=["nilai"]))
    if not hasil:
        return pd.DataFrame({"negara_id": pd.Series(dtype=str), "indikator_id": pd.Series(dtype=str),
                             "periode": pd.Series(dtype="datetime64[ns]"), "nilai": pd.Series(dtype=float),
                             "momentum": pd.Series(dtype=float), "skor_arah": pd.Series(dtype=float)})
    return pd.concat(hasil, ignore_index=True)


def posisi(nilai: float, acuan) -> float:
    """+1 di atas acuan, −1 di bawah, NaN bila acuan tidak didefinisikan."""
    if acuan is None or pd.isna(acuan) or pd.isna(nilai):
        return np.nan
    return float(np.sign(nilai - acuan))


# --------------------------------------------------------------- breadth
def breadth_periode_sama(mom: pd.DataFrame, indikator_id: str, negara_ids: list[str],
                         ambang: float | None = None) -> pd.DataFrame:
    """Common-period breadth B_t = 100 × #(skor_arah > ambang) / #(negara memenuhi syarat), per periode.

    Penyebut (n_layak) dan cakupan (n_cohort) selalu ikut. Negara tanpa data tidak dihitung
    sebagai stagnan (Rancangan §2, §11A).
    """
    ambang = K.parameter()["momentum"]["ambang_netral"] if ambang is None else ambang
    d = mom[(mom["indikator_id"] == indikator_id) & (mom["negara_id"].isin(negara_ids))].dropna(subset=["skor_arah"])
    if "frekuensi" in d and not d.empty:  # periode sama = frekuensi utama kamus; seri triwulanan tidak dicampur
        utama = K.indikator().set_index("id").loc[indikator_id, "frekuensi"]
        d = d[d["frekuensi"] == utama]
    if d.empty:
        return pd.DataFrame(columns=["periode", "breadth", "n_positif", "n_layak", "n_cohort", "cakupan_persen"])
    g = d.groupby("periode")
    r = pd.DataFrame({"n_positif": g["skor_arah"].apply(lambda s: int((s > ambang).sum())),
                      "n_layak": g["skor_arah"].size()}).reset_index()
    r["n_cohort"] = len(negara_ids)
    r["breadth"] = 100 * r["n_positif"] / r["n_layak"]
    r["cakupan_persen"] = 100 * r["n_layak"] / r["n_cohort"]
    return r.sort_values("periode")


def snapshot_terbaru(mom: pd.DataFrame, indikator_id: str, negara_ids: list[str]) -> pd.DataFrame:
    """Latest-available snapshot: observasi layak terakhir per negara; periode antarnegara boleh berbeda."""
    d = mom[(mom["indikator_id"] == indikator_id) & (mom["negara_id"].isin(negara_ids))].dropna(subset=["skor_arah"])
    if d.empty:
        return d
    return d.sort_values("periode").groupby("negara_id").tail(1)


def ringkas_breadth_snapshot(snap: pd.DataFrame, n_cohort: int, ambang: float = 0.0) -> dict:
    if snap.empty:
        return {"breadth": np.nan, "n_positif": 0, "n_layak": 0, "n_cohort": n_cohort,
                "periode_min": None, "periode_maks": None, "cakupan_persen": 0.0}
    n_layak = len(snap)
    n_pos = int((snap["skor_arah"] > ambang).sum())
    return {"breadth": 100 * n_pos / n_layak, "n_positif": n_pos, "n_layak": n_layak, "n_cohort": n_cohort,
            "periode_min": snap["periode"].min(), "periode_maks": snap["periode"].max(),
            "cakupan_persen": 100 * n_layak / n_cohort}


# --------------------------------------------------------------- ringkasan momentum per negara
def ringkasan_momentum_negara(mom_terbaru: pd.DataFrame, indikator: pd.DataFrame,
                              minimum_kelompok: int = 2) -> pd.DataFrame:
    """Baseline transparan: tanda skor_arah (+1/0/−1) dirata-rata dalam kelompok, lalu antar kelompok
    (bobot sama per kelompok). Nilai −1..+1. BUKAN leading indicator / probabilitas resesi.
    Dihitung hanya bila ≥ minimum_kelompok kelompok tersedia.
    """
    info = indikator.set_index("id")
    d = mom_terbaru[mom_terbaru["indikator_id"].isin(info.index[info["masuk_skor"] == True])].copy()  # noqa: E712
    if d.empty:
        return pd.DataFrame(columns=["negara_id", "ringkasan", "n_kelompok", "kelompok"])
    d["kelompok"] = d["indikator_id"].map(info["kelompok_breadth"])
    d["tanda"] = np.sign(d["skor_arah"])
    per_kel = d.groupby(["negara_id", "kelompok"])["tanda"].mean().reset_index()
    r = per_kel.groupby("negara_id").agg(ringkasan=("tanda", "mean"), n_kelompok=("kelompok", "nunique"),
                                         kelompok=("kelompok", lambda s: ", ".join(sorted(s)))).reset_index()
    r.loc[r["n_kelompok"] < minimum_kelompok, "ringkasan"] = np.nan
    return r


# --------------------------------------------------------------- kejutan rilis
def kejutan(kal: pd.DataFrame, minimum: int | None = None, jendela: int | None = None) -> pd.DataFrame:
    """Surprise = aktual − konsensus (konsensus kosong -> NaN, TIDAK diganti TEForecast).
    Standardised = surprise / SD kejutan pada rilis TERDAHULU saja (tanpa rilis berjalan).
    """
    p = K.parameter()["kejutan"]
    minimum = minimum or p["minimum_rilis_historis"]
    jendela = jendela or p["jendela_rilis"]
    if kal is None or kal.empty:
        return pd.DataFrame()
    d = kal.dropna(subset=["indikator_id", "negara_id"]).sort_values("tanggal_rilis_utc").copy()
    d["kejutan"] = d["aktual"] - d["konsensus"]
    sd = (d.groupby(["negara_id", "indikator_id"])["kejutan"]
            .transform(lambda s: s.shift(1).rolling(jendela, min_periods=minimum).std()))
    d["sd_historis"] = sd
    d["kejutan_std"] = d["kejutan"] / d["sd_historis"]
    d.loc[d["sd_historis"] <= 0, "kejutan_std"] = np.nan
    return d


# --------------------------------------------------------------- pasar
def ke_bps(perubahan_poin_persen):
    return 100 * np.asarray(perubahan_poin_persen, dtype=float)


def nilai_domestik_vs_usd(simbol: str, pct):
    """Ubah % perubahan kurs menjadi % perubahan NILAI mata uang domestik terhadap USD (+ = apresiasi).

    USDXXX (XXX per USD): naik = XXX melemah  -> 100 × [1/(1+p/100) − 1]
    XXXUSD (USD per XXX): naik = XXX menguat  -> p
    """
    s = str(simbol).upper().split(":")[0]
    pct = np.asarray(pct, dtype=float)
    if s.startswith("USD") and len(s) >= 6:
        return 100 * (1 / (1 + pct / 100) - 1)
    if s.endswith("USD"):
        return pct
    return np.full_like(pct, np.nan)


def setarakan_qoq(obs: pd.DataFrame, meta: pd.DataFrame | None = None) -> pd.DataFrame:
    """Konversi PDB qoq SAAR -> qoq biasa untuk negara di parameter.yaml (pdb_qoq.negara_saar)
    atau yang metadatanya menyebut 'annual'. Kolom 'dikonversi' menandai nilai hasil konversi."""
    obs = obs.copy()
    obs["dikonversi"] = False
    daftar = set(K.parameter().get("pdb_qoq", {}).get("negara_saar", []))
    if meta is not None and not meta.empty and "penyesuaian" in meta:
        m = meta[(meta["indikator_id"] == "gdp_qoq") &
                 meta["penyesuaian"].astype(str).str.lower().str.contains("annual|saar", regex=True)]
        daftar |= set(m["negara_id"])
    pilih = (obs["indikator_id"] == "gdp_qoq") & obs["negara_id"].isin(daftar)
    obs.loc[pilih, "nilai"] = saar_ke_qoq(obs.loc[pilih, "nilai"])
    obs.loc[pilih, "dikonversi"] = True
    return obs
