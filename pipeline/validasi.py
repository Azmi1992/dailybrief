"""Pemeriksaan kelengkapan, satuan, periode, dan konsistensi sebelum hasil diterbitkan.

Setiap temuan berlevel 'galat' (menghentikan penerbitan; hasil valid terakhir dipertahankan)
atau 'peringatan' (diterbitkan, tetapi dicatat dan ditampilkan di halaman status).
"""
from __future__ import annotations

import numpy as np
import pandas as pd


def _t(level, cek, pesan):
    return {"level": level, "cek": cek, "pesan": pesan}


def periksa(D: dict, lama_obs: pd.DataFrame | None, lama_meta: pd.DataFrame | None, jadwal: dict,
            sekarang: pd.Timestamp | None = None) -> list[dict]:
    v = jadwal["validasi"]
    sekarang = sekarang or pd.Timestamp.utcnow().tz_localize(None)
    obs, meta, pas = D["obs"], D.get("meta"), D.get("pasar")
    temuan = []

    # ---------- kelengkapan
    if obs is None or obs.empty:
        return [_t("galat", "kelengkapan", "Tidak ada observasi makro yang termuat.")]
    for iid in v["indikator_wajib"]:
        n = obs.loc[obs["indikator_id"] == iid, "negara_id"].nunique()
        if n == 0:
            temuan.append(_t("galat", "kelengkapan", f"Indikator wajib {iid} kosong."))
    if lama_obs is not None and not lama_obs.empty:
        baru_n = obs.groupby("indikator_id")["negara_id"].nunique()
        lama_n = lama_obs.groupby("indikator_id")["negara_id"].nunique()
        for iid, n0 in lama_n.items():
            n1 = int(baru_n.get(iid, 0))
            if n0 >= 4 and n1 < n0 * (1 - v["cakupan_turun_maks_persen"] / 100):
                temuan.append(_t("galat", "kelengkapan",
                                 f"Cakupan {iid} turun dari {n0} ke {n1} negara (> {v['cakupan_turun_maks_persen']}%)."))
            elif n1 < n0:
                temuan.append(_t("peringatan", "kelengkapan", f"Cakupan {iid} turun dari {n0} ke {n1} negara."))

    # ---------- periode
    dup = obs.duplicated(["negara_id", "indikator_id", "periode"]).sum()
    if dup:
        temuan.append(_t("galat", "periode", f"{dup} baris periode ganda."))
    batas_depan = sekarang + pd.Timedelta(days=40)
    depan = obs[(obs["periode"] > batas_depan) & (obs["frekuensi"].isin(["M", "Q", "A", "B"]))]
    if len(depan):
        contoh = depan.iloc[0]
        temuan.append(_t("galat", "periode", f"{len(depan)} observasi berperiode di masa depan "
                                             f"(mis. {contoh['negara_id']} {contoh['indikator_id']} {contoh['periode']:%Y-%m})."))
    if lama_obs is not None and not lama_obs.empty:
        akhir_baru = obs.groupby(["negara_id", "indikator_id"])["periode"].max()
        akhir_lama = lama_obs.groupby(["negara_id", "indikator_id"])["periode"].max()
        gabung = pd.concat([akhir_lama.rename("lama"), akhir_baru.rename("baru")], axis=1).dropna()
        mundur = gabung[gabung["baru"] < gabung["lama"]]
        if len(mundur):
            temuan.append(_t("galat", "periode", f"{len(mundur)} seri periode terbarunya mundur dibanding terbitan "
                                                 f"sebelumnya (mis. {mundur.index[0]})."))

    # ---------- satuan
    if lama_meta is not None and not lama_meta.empty and meta is not None and "satuan_te" in meta and "satuan_te" in lama_meta:
        g = meta[["negara_id", "indikator_id", "satuan_te"]].merge(
            lama_meta[["negara_id", "indikator_id", "satuan_te"]], on=["negara_id", "indikator_id"], suffixes=("", "_lama"))
        g = g.dropna(subset=["satuan_te", "satuan_te_lama"])
        beda = g[g["satuan_te"].astype(str).str.lower() != g["satuan_te_lama"].astype(str).str.lower()]
        for r in beda.head(10).itertuples():
            temuan.append(_t("peringatan", "satuan", f"Satuan {r.negara_id} {r.indikator_id} berubah: "
                                                     f"'{r.satuan_te_lama}' → '{r.satuan_te}'."))

    # ---------- konsistensi nilai
    if not np.isfinite(obs["nilai"].astype(float)).all():
        temuan.append(_t("galat", "konsistensi", "Ada nilai tak hingga/tidak valid."))
    for iid, (lo, hi) in v.get("rentang_wajar", {}).items():
        terakhir = obs[obs["indikator_id"] == iid].sort_values("periode").groupby("negara_id").tail(1)
        luar = terakhir[(terakhir["nilai"] < lo) | (terakhir["nilai"] > hi)]
        for r in luar.itertuples():
            temuan.append(_t("galat", "konsistensi", f"{r.negara_id} {iid} = {r.nilai} di luar rentang wajar [{lo}, {hi}]."))
    # loncatan ekstrem pada observasi terakhir (median absolute deviation 24 observasi)
    for (nid, iid), s in obs.sort_values("periode").groupby(["negara_id", "indikator_id"]):
        x = s["nilai"].tail(25).astype(float)
        if len(x) < 13:
            continue
        sejarah, akhir = x.iloc[:-1], x.iloc[-1]
        mad = (sejarah - sejarah.median()).abs().median()
        if mad > 0 and abs(akhir - sejarah.median()) > 12 * mad:
            temuan.append(_t("peringatan", "konsistensi", f"Loncatan besar {nid} {iid}: {akhir:.2f} "
                                                          f"(median 24 obs. {sejarah.median():.2f})."))

    # ---------- pasar
    if pas is None or not isinstance(pas, pd.DataFrame) or pas.empty:
        temuan.append(_t("galat", "pasar", "Data pasar kosong."))
    else:
        simbol = set(pas["simbol"].astype(str).str.upper())
        for s_ in v["pasar_wajib"]:
            if s_.upper() not in simbol:
                temuan.append(_t("galat", "pasar", f"Instrumen wajib {s_} tidak ada."))
        p = pas[pas["simbol"].astype(str).str.upper().isin([x.upper() for x in v["pasar_wajib"]])]
        if len(p) and (p["last"] <= 0).any():
            temuan.append(_t("galat", "pasar", "Harga instrumen wajib ≤ 0."))
        t = pd.to_datetime(p["tanggal"], errors="coerce", utc=True).dt.tz_localize(None).max() if len(p) else pd.NaT
        if pd.notna(t) and (sekarang - t).days > v["pasar_umur_maks_hari"]:
            temuan.append(_t("peringatan", "pasar", f"Data pasar terakhir {t:%Y-%m-%d} (> {v['pasar_umur_maks_hari']} hari)."))
    return temuan


def bandingkan(lama: pd.DataFrame | None, baru: pd.DataFrame) -> tuple[pd.DataFrame, pd.DataFrame]:
    """Kembalikan (revisi, periode_baru). Revisi = nilai periode yang sama berubah."""
    kunci = ["negara_id", "indikator_id", "periode"]
    if lama is None or lama.empty:
        return pd.DataFrame(columns=kunci + ["nilai_lama", "nilai_baru"]), baru[kunci + ["nilai"]].copy()
    g = baru[kunci + ["nilai"]].merge(lama[kunci + ["nilai"]], on=kunci, how="left", suffixes=("_baru", "_lama"),
                                      indicator=True)
    revisi = g[(g["_merge"] == "both") & ((g["nilai_baru"] - g["nilai_lama"]).abs() > 1e-6 * (1 + g["nilai_lama"].abs()))]
    periode_baru = g[g["_merge"] == "left_only"][kunci + ["nilai_baru"]].rename(columns={"nilai_baru": "nilai"})
    return revisi[kunci + ["nilai_lama", "nilai_baru"]], periode_baru
