"""Lapisan sumber data: menormalkan TE (atau data demo) ke tabel baku.

Tabel baku yang dihasilkan `muat_data()`:
  obs      : negara_id, indikator_id, periode, nilai, frekuensi, simbol, last_update, diambil_utc
  meta     : negara_id, indikator_id, kategori_te, tersedia, sumber_asal, url_sumber,
             satuan_te, frekuensi_te, penyesuaian, simbol, tanggal_terakhir
  kalender : negara_id, indikator_id, kategori, tanggal_rilis_utc, referensi, aktual,
             konsensus, teforecast, sebelumnya, revisi, satuan, diambil_utc
  pasar    : kelompok, simbol, nama, negara_id, tanggal, last, ch_w, ch_m, ch_y,
             pct_w, pct_m, pct_y, satuan, diambil_utc
  status   : daftar {komponen, status, pesan} — kegagalan tampil jelas, bukan angka nol.
"""
from __future__ import annotations

import re
from datetime import date, timedelta

import numpy as np
import pandas as pd

from . import konfigurasi as K
from .kualitas import periode_akhir
from .te_client import TEClient, TEError

FREK_TE = {"daily": "D", "weekly": "W", "monthly": "M", "bimonthly": "B", "quarterly": "Q",
           "biannually": "A", "yearly": "A", "annual": "A"}

KOLOM_OBS = ["negara_id", "indikator_id", "periode", "nilai", "frekuensi", "simbol",
             "last_update", "diambil_utc"]


def _angka(x):
    """Ubah string angka kalender TE ('3.2%', '1.5K', '-0.4') menjadi float; kosong -> NaN."""
    if x is None:
        return np.nan
    if isinstance(x, (int, float)):
        return float(x)
    s = str(x).strip().replace(",", "")
    if s == "":
        return np.nan
    pengali = {"K": 1e3, "M": 1e6, "B": 1e9, "T": 1e12}
    m = re.match(r"^([-+]?\d*\.?\d+)\s*([KMBT]?)", s)
    if not m:
        return np.nan
    return float(m.group(1)) * pengali.get(m.group(2), 1)


def _peta_negara() -> dict:
    ng = K.negara()
    return {n.lower(): i for n, i in zip(ng["te_nama"], ng["id"])}


def _peta_kategori() -> dict:
    ind = K.indikator()
    return {k.lower(): i for k, i in zip(ind["te_kategori"], ind["id"])}


# =====================================================================  TE
def muat_te(kunci: str | None, tahun_mulai: int | None = None, kelompok_negara: list[str] | None = None,
            paksa: bool = False, ttl_historis_jam: float | None = None, ttl_katalog_jam: float | None = None,
            segarkan: set | None = None, pemeriksa=None) -> dict:
    """segarkan: set indikator_id yang seri historisnya wajib ditarik ulang (rilis baru/revisi terdeteksi).
    pemeriksa: fungsi(katalog_df) -> set indikator_id; dipanggil setelah katalog ditarik (untuk pipeline otomatis)."""
    p = K.parameter()
    te = TEClient(kunci, umur_cache_jam=0 if paksa else p["cache"]["umur_maks_jam"])
    if not paksa:
        te.ttl_pasar = 60 * p["cache"].get("pasar_menit", 15)
        te.ttl_kalender = 3600 * p["cache"].get("kalender_jam", 1)
    if ttl_historis_jam is not None:
        te.ttl_historis = ttl_historis_jam * 3600
    if ttl_katalog_jam is not None:
        te.ttl_katalog = ttl_katalog_jam * 3600
    segarkan = set(segarkan or ())
    katalog_semua = []
    ng = K.negara()
    if kelompok_negara:
        ng = ng[ng["kelompok"].apply(lambda k: any(x in kelompok_negara for x in k))]
    ind = K.indikator()
    peta_ng, peta_kat = _peta_negara(), _peta_kategori()
    status, obs, meta, kal, pas = [], [], [], [], []

    # 1) Ringkasan per negara -> metadata & ketersediaan
    for _, n in ng.iterrows():
        try:
            df = te.ringkasan_negara(n["te_nama"])
        except TEError as e:
            status.append({"komponen": f"Katalog {n['nama']}", "status": "gagal", "pesan": str(e)})
            continue
        if df.empty or "Category" not in df:
            status.append({"komponen": f"Katalog {n['nama']}", "status": "kosong",
                           "pesan": "Tidak ada indikator yang dikembalikan (cek paket akses)."})
            continue
        df["_kat"] = df["Category"].str.lower()
        katalog_semua.append(df.assign(negara_id=n["id"]))
        for _, i in ind.iterrows():
            baris = df[df["_kat"] == i["te_kategori"].lower()]
            if baris.empty:
                meta.append({"negara_id": n["id"], "indikator_id": i["id"], "kategori_te": i["te_kategori"],
                             "tersedia": False})
                continue
            b = baris.iloc[0]
            meta.append({"negara_id": n["id"], "indikator_id": i["id"], "kategori_te": i["te_kategori"],
                         "tersedia": True, "sumber_asal": b.get("Source"), "url_sumber": b.get("SourceURL"),
                         "satuan_te": b.get("Unit"), "frekuensi_te": b.get("Frequency"),
                         "penyesuaian": b.get("Adjustment"), "simbol": b.get("HistoricalDataSymbol"),
                         "tanggal_terakhir": b.get("LatestValueDate")})
    meta = pd.DataFrame(meta)
    for kol in ["sumber_asal", "url_sumber", "satuan_te", "frekuensi_te", "penyesuaian", "simbol", "tanggal_terakhir"]:
        meta[kol] = meta[kol].astype(object) if kol in meta else pd.Series([None] * len(meta), dtype=object)
    # frekuensi asli per seri (mis. pengangguran Indonesia triwulanan) — bukan asumsi kamus
    peta_frek = {}
    if not meta.empty and "frekuensi_te" in meta:
        for n_, i_, f_ in zip(meta["negara_id"], meta["indikator_id"], meta["frekuensi_te"]):
            kode = FREK_TE.get(str(f_).strip().lower())
            if kode:
                peta_frek[(n_, i_)] = kode

    katalog = pd.concat(katalog_semua, ignore_index=True) if katalog_semua else pd.DataFrame()
    if pemeriksa is not None:
        segarkan |= set(pemeriksa(katalog))

    # 2) Seri historis per indikator (negara digabung per permintaan)
    d1 = f"{tahun_mulai}-01-01" if tahun_mulai else str(p.get("data", {}).get("tanggal_mulai", "1900-01-01"))
    for _, i in ind.iterrows():
        if meta.empty:
            break
        # Minta untuk SEMUA negara, bukan hanya yang tercantum di katalog /country: sebagian seri
        # (mis. PMI S&P Global yang dilisensikan) tidak tercantum di katalog tetapi bisa tersedia.
        nama_te = ng["te_nama"].tolist()
        hasil = []
        for k in range(0, len(nama_te), 8):
            potong = nama_te[k:k + 8]
            try:
                hasil.append(te.historis(potong, i["te_kategori"], d1, paksa=i["id"] in segarkan))
            except TEError as e:
                if "403" not in str(e) and "Akses ditolak" not in str(e):
                    status.append({"komponen": f"Historis {i['nama']}", "status": "gagal", "pesan": str(e)})
                    continue
                ditolak = []
                for n_ in potong:  # satu negara ditolak tidak boleh menggagalkan seluruh potongan
                    try:
                        hasil.append(te.historis([n_], i["te_kategori"], d1, paksa=i["id"] in segarkan))
                    except TEError:
                        ditolak.append(n_)
                if ditolak:
                    status.append({"komponen": f"Historis {i['nama']}", "status": "ditolak",
                                   "pesan": f"Akses ditolak paket TE untuk: {', '.join(ditolak)}"})
        for df in hasil:
            if df.empty or "Value" not in df:
                continue
            df = df.rename(columns={"Country": "negara", "DateTime": "periode", "Value": "nilai",
                                    "Frequency": "frekuensi_te", "HistoricalDataSymbol": "simbol",
                                    "LastUpdate": "last_update"})
            df["negara_id"] = df["negara"].str.lower().map(peta_ng)
            df["indikator_id"] = i["id"]
            df = df.dropna(subset=["negara_id"])
            frek_df = df.groupby("negara_id")["frekuensi_te"].last().map(lambda x: FREK_TE.get(str(x).strip().lower()))
            df["frekuensi"] = [peta_frek.get((n_, i["id"])) or frek_df.get(n_) or i["frekuensi"] for n_ in df["negara_id"]]
            for n_ in df["negara_id"].unique():  # seri yang tidak tercantum di katalog tetapi terkirim
                pilih = (meta["negara_id"] == n_) & (meta["indikator_id"] == i["id"])
                if pilih.any() and not bool(meta.loc[pilih, "tersedia"].iloc[0]):
                    meta.loc[pilih, "tersedia"] = True
                    meta.loc[pilih, "sumber_asal"] = "tidak tercantum di katalog TE — ditarik langsung"
                    meta.loc[pilih, "frekuensi_te"] = df.loc[df["negara_id"] == n_, "frekuensi_te"].iloc[-1]
                    meta.loc[pilih, "simbol"] = df.loc[df["negara_id"] == n_, "simbol"].iloc[-1]
            t = pd.to_datetime(df["periode"]).dt.tz_localize(None)
            df["periode"] = t
            for f_ in df["frekuensi"].unique():
                pilih = df["frekuensi"] == f_
                df.loc[pilih, "periode"] = periode_akhir(t[pilih], f_ if f_ in ("M", "Q", "A") else "D")
            obs.append(df.reindex(columns=KOLOM_OBS))
    # 2b) Cadangan: hitung yoy dari LEVEL bila kategori utama tidak tersedia (mis. Exports YoY -> Exports)
    if not meta.empty and "cadangan" in ind:
        for _, i in ind[ind["cadangan"].notna()].iterrows():
            kurang = meta[(meta["indikator_id"] == i["id"]) & (~meta["tersedia"].astype(bool))]["negara_id"].tolist()
            if not kurang:
                continue
            nama_te = ng.loc[ng["id"].isin(kurang), "te_nama"].tolist()
            for k in range(0, len(nama_te), 8):
                try:
                    df = te.historis(nama_te[k:k + 8], i["cadangan"], d1)
                except TEError as e:
                    status.append({"komponen": f"Historis {i['nama']} (cadangan)", "status": "gagal", "pesan": str(e)})
                    continue
                if df.empty or "Value" not in df:
                    continue
                for negara, g in df.groupby("Country"):
                    nid = peta_ng.get(str(negara).lower())
                    if nid is None:
                        continue
                    f_ = FREK_TE.get(str(g["Frequency"].iloc[0]).strip().lower(), i["frekuensi"])
                    if f_ not in ("M", "Q"):
                        continue
                    g = g.assign(periode=periode_akhir(pd.to_datetime(g["DateTime"]).dt.tz_localize(None), f_))
                    g = g.drop_duplicates("periode", keep="last").set_index("periode")["Value"].astype(float)
                    g = g.asfreq("ME" if f_ == "M" else "QE")
                    lag = 12 if f_ == "M" else 4
                    yoy = (100 * (g / g.shift(lag) - 1)).where((g > 0) & (g.shift(lag) > 0)).dropna()
                    if yoy.empty:
                        continue
                    obs.append(pd.DataFrame({"negara_id": nid, "indikator_id": i["id"], "periode": yoy.index,
                                             "nilai": yoy.round(3).values, "frekuensi": f_,
                                             "simbol": f"dihitung:{i['cadangan']}", "last_update": None,
                                             "diambil_utc": df["diambil_utc"].iloc[0]}).reindex(columns=KOLOM_OBS))
                    pilih = (meta["negara_id"] == nid) & (meta["indikator_id"] == i["id"])
                    meta.loc[pilih, "tersedia"] = True
                    meta.loc[pilih, "penyesuaian"] = f"dihitung dari level {i['cadangan']} (yoy)"
                    meta.loc[pilih, "frekuensi_te"] = f_
                    meta.loc[pilih, "sumber_asal"] = "Trading Economics — diolah (yoy dari level)"

    obs = pd.concat(obs, ignore_index=True) if obs else pd.DataFrame(columns=KOLOM_OBS)
    obs = obs.dropna(subset=["negara_id", "nilai"]).drop_duplicates(["negara_id", "indikator_id", "periode"], keep="last")

    # 3) Kalender 13 bulan terakhir + 1 bulan ke depan (konsensus & TEForecast dipisah)
    hari_ini = date.today()
    d1k, d2k = (hari_ini - timedelta(days=400)).isoformat(), (hari_ini + timedelta(days=31)).isoformat()
    try:
        bagian = []
        for k in range(0, len(ng), 5):  # URL lebih pendek; bila 403 di potongan pertama -> paket tidak mencakup
            try:
                bagian.append(te.kalender(ng["te_nama"].iloc[k:k + 5].tolist(), d1k, d2k))
            except TEError as e:
                if "403" in str(e):
                    # coba satu negara dan endpoint kalender umum sebelum menyimpulkan
                    alt = None
                    for jalur in [f"/calendar/country/{ng['te_nama'].iloc[k].replace(' ', '%20')}/{d1k}/{d2k}",
                                  f"/calendar/country/all/{d1k}/{d2k}"]:
                        try:
                            data, diambil = te.get(jalur)
                            alt = pd.DataFrame(data)
                            alt["diambil_utc"] = diambil
                            break
                        except TEError:
                            continue
                    if alt is None:
                        raise TEError("Akses ditolak (403) untuk kalender per kelompok negara, per satu negara, maupun "
                                      "kalender umum: paket langganan TE tidak mencakup kalender ekonomi — kejutan "
                                      "rilis terhadap konsensus tidak dapat dihitung.") from None
                    if "Country" in alt:
                        alt = alt[alt["Country"].str.lower().isin(set(ng["te_nama"]))]
                    bagian.append(alt)
                    if jalur.endswith(f"{d1k}/{d2k}") and "/all/" in jalur:
                        break
                status.append({"komponen": "Kalender rilis (sebagian)", "status": "gagal", "pesan": str(e)[:160]})
        df = pd.concat(bagian, ignore_index=True) if bagian else pd.DataFrame()
        if not df.empty:
            te.simpan_snapshot(df, "kalender")
            kal = pd.DataFrame({
                "negara_id": df["Country"].str.lower().map(peta_ng),
                "indikator_id": df["Category"].str.lower().map(peta_kat),
                "kategori": df["Category"], "acara": df.get("Event"),
                "calendar_id": df.get("CalendarId", df.get("CalendarID")),
                "presisi_waktu": df.get("DateSpan"),
                "sumber": df.get("Source"), "url_sumber": df.get("SourceURL"),
                "periode_referensi": pd.to_datetime(df.get("ReferenceDate"), errors="coerce", utc=True),
                "tanggal_rilis_utc": pd.to_datetime(df["Date"], errors="coerce"),
                "referensi": df.get("Reference"),
                "aktual": df["Actual"].map(_angka), "konsensus": df["Forecast"].map(_angka),
                "teforecast": df["TEForecast"].map(_angka), "sebelumnya": df["Previous"].map(_angka),
                "revisi": df.get("Revised", pd.Series(index=df.index, dtype=object)).map(_angka),
                "satuan": df.get("Unit"), "diambil_utc": df["diambil_utc"]})
    except TEError as e:
        status.append({"komponen": "Kalender rilis", "status": "gagal", "pesan": str(e)})
    if not isinstance(kal, pd.DataFrame):
        kal = pd.DataFrame()

    # 4) Pasar
    for kel, spec in K.pasar()["kelompok"].items():
        try:
            df = te.pasar(spec["endpoint"])
        except TEError as e:
            status.append({"komponen": f"Pasar {spec['judul']}", "status": "gagal", "pesan": str(e)})
            continue
        if df.empty:
            continue
        te.simpan_snapshot(df, f"pasar_{kel}")
        df = df.copy()
        df["kelompok"] = kel
        df["negara_id"] = df.get("Country", pd.Series(dtype=str)).astype(str).str.lower().map(peta_ng)
        pas.append(pd.DataFrame({
            "kelompok": kel, "simbol": df.get("Symbol"), "nama": df.get("Name"),
            "negara_id": df["negara_id"], "tanggal": pd.to_datetime(df.get("Date"), errors="coerce"),
            "last": pd.to_numeric(df.get("Last"), errors="coerce"),
            "ch_w": pd.to_numeric(df.get("WeeklyChange"), errors="coerce"),
            "ch_m": pd.to_numeric(df.get("MonthlyChange"), errors="coerce"),
            "ch_y": pd.to_numeric(df.get("YearlyChange"), errors="coerce"),
            "pct_w": pd.to_numeric(df.get("WeeklyPercentualChange"), errors="coerce"),
            "pct_m": pd.to_numeric(df.get("MonthlyPercentualChange"), errors="coerce"),
            "pct_y": pd.to_numeric(df.get("YearlyPercentualChange"), errors="coerce"),
            "ch_d": pd.to_numeric(df.get("DailyChange"), errors="coerce"),
            "pct_d": pd.to_numeric(df.get("DailyPercentualChange"), errors="coerce"),
            "satuan_harga": df.get("unit"),
            "pct_ytd": pd.to_numeric(df.get("YTDPercentualChange"), errors="coerce"),
            "kelompok_te": df.get("Group"),
            "yesterday": pd.to_numeric(df.get("yesterday"), errors="coerce"),
            "lastWeek": pd.to_numeric(df.get("lastWeek"), errors="coerce"),
            "lastMonth": pd.to_numeric(df.get("lastMonth"), errors="coerce"),
            "lastYear": pd.to_numeric(df.get("lastYear"), errors="coerce"),
            "startYear": pd.to_numeric(df.get("startYear"), errors="coerce"),
            "satuan": df.get("Unit"), "diambil_utc": df.get("diambil_utc")}))
    pas = pd.concat(pas, ignore_index=True) if pas else pd.DataFrame()

    # 5) Riwayat harga pasar terpilih (2 tahun) untuk grafik utama
    import yaml as _y
    with open(K.CONFIG / "indikator.yaml", encoding="utf-8") as _f:
        _rw = (_y.safe_load(_f).get("infografis", {}) or {}).get("riwayat_pasar", [])
    hist = []
    d1p = (hari_ini - timedelta(days=760)).isoformat()
    for simbol in _rw:
        try:
            h = te.pasar_historis(simbol, d1p)
        except TEError as e:
            status.append({"komponen": f"Riwayat pasar {simbol}", "status": "gagal", "pesan": str(e)[:160]})
            continue
        if h.empty or "Close" not in h:
            continue
        hist.append(pd.DataFrame({"simbol": simbol,
                                  "tanggal": pd.to_datetime(h["Date"], dayfirst=True, errors="coerce"),
                                  "close": pd.to_numeric(h["Close"], errors="coerce")}).dropna())
    pas_hist = pd.concat(hist, ignore_index=True) if hist else pd.DataFrame(columns=["simbol", "tanggal", "close"])

    if te.tamu:
        status.insert(0, {"komponen": "Akses", "status": "terbatas",
                          "pesan": "Memakai kunci tamu TE: cakupan negara/indikator sangat terbatas. "
                                   "Isi TE_API_KEY untuk akses sesuai langganan."})
    cache = {"n_cache": te.n_cache, "n_baru": te.n_baru, "cache_tertua": te.cache_tertua, "segarkan": sorted(segarkan)}
    return {"obs": obs, "meta": meta, "kalender": kal, "pasar": pas, "status": status, "cache": cache, "katalog": katalog,
            "pasar_hist": pas_hist,
            "mode": "te", "label": "Trading Economics API" + (" (kunci tamu)" if te.tamu else "")}


# =====================================================================  DEMO
def muat_demo(seed: int = 7) -> dict:
    """Data SINTETIS untuk menguji tampilan & alur metode. Bukan data ekonomi.

    Sengaja memuat kasus sulit: seri hilang, seri usang, konsensus kosong,
    serta GDP qoq annualised (AS) agar aturan penyetaraan basis teruji.
    """
    rng = np.random.default_rng(seed)
    ng, ind = K.negara(), K.indikator()
    akhir = (pd.Timestamp.today().normalize() - pd.offsets.MonthEnd(1))
    bulan = pd.date_range("2016-01-31", akhir, freq="ME")
    triw = pd.date_range("2016-03-31", akhir - pd.offsets.QuarterEnd(1), freq="QE")
    tahun = pd.date_range("2016-12-31", akhir - pd.offsets.YearEnd(1), freq="YE")
    obs, meta = [], []

    def ar1(n, mu, rho, sd, x0=None):
        x = np.empty(n)
        x[0] = mu if x0 is None else x0
        for t in range(1, n):
            x[t] = mu + rho * (x[t - 1] - mu) + rng.normal(0, sd)
        return x

    siklus = np.sin(np.linspace(0, 6 * np.pi, len(bulan)))  # siklus global bersama (sintetis)
    for _, n in ng.iterrows():
        beban = rng.uniform(0.4, 1.2)
        tren = rng.uniform(1, 6)
        for _, i in ind.iterrows():
            if rng.random() < 0.08 and i["id"] not in ("cpi_yoy", "policy", "gdp_yoy"):
                meta.append({"negara_id": n["id"], "indikator_id": i["id"], "kategori_te": i["te_kategori"],
                             "tersedia": False})
                continue
            f = i["frekuensi"]
            idx = {"M": bulan, "Q": triw, "A": tahun, "D": bulan}[f]
            m = len(idx)
            c = np.interp(np.linspace(0, len(bulan) - 1, m), np.arange(len(bulan)), siklus)
            if i["id"] in ("ip_yoy", "rs_yoy", "exp_yoy"):
                v = tren * 0.6 + 3 * beban * c + ar1(m, 0, 0.6, 1.5)
            elif i["id"] == "gdp_yoy":
                v = tren + 1.5 * beban * c + ar1(m, 0, 0.5, 0.4)
            elif i["id"] == "gdp_qoq":
                v = (tren + 1.5 * beban * c) / 4 + ar1(m, 0, 0.2, 0.3)
                if n["id"] == "USA":
                    v = 100 * ((1 + v / 100) ** 4 - 1)  # dilaporkan SAAR
            elif i["id"] in ("pmi_mfg", "pmi_svc"):
                v = 50.5 + 2.5 * beban * c + ar1(m, 0, 0.5, 0.8)
            elif i["id"] == "unemp":
                v = np.clip(5 - 0.8 * beban * c + ar1(m, 0, 0.9, 0.1), 1.5, None)
            elif i["id"] in ("cpi_yoy", "core_yoy"):
                base = tren * 0.7 + 1
                v = np.clip(base + ar1(m, 0, 0.95, 0.25) + (2.5 * np.exp(-((np.arange(m) - m * 0.72) / (m * 0.08)) ** 2)), -1, None)
                if i["id"] == "core_yoy":
                    v = 0.7 * v + 0.3 * base
            elif i["id"] == "cpi_mtm":
                v = ar1(m, 0.25, 0.3, 0.2)
            elif i["id"] == "ppi_yoy":
                v = 1 + 4 * c + ar1(m, 0, 0.8, 1.2)
            elif i["id"] == "policy":
                v = np.round(np.clip(2 + tren * 0.6 + np.cumsum(rng.choice([0, 0, 0, 0, 0.25, -0.25], m)), 0, None) * 4) / 4
            elif i["id"] == "debt_gdp":
                v = rng.uniform(30, 110) + np.cumsum(rng.normal(0.5, 1.5, m))
            elif i["id"] == "ca_gdp":
                v = rng.normal(0, 3) + ar1(m, 0, 0.7, 0.8)
            else:
                v = ar1(m, 0, 0.5, 1)
            potong = m - (rng.integers(3, 8) if rng.random() < 0.07 and f == "M" else 0)  # seri usang
            df = pd.DataFrame({"negara_id": n["id"], "indikator_id": i["id"], "periode": idx[:potong],
                               "nilai": np.round(v[:potong], 2), "frekuensi": f,
                               "simbol": f"DEMO:{n['id']}:{i['id']}", "last_update": akhir.isoformat(),
                               "diambil_utc": pd.Timestamp.now(tz="UTC").isoformat(timespec="seconds")})
            obs.append(df)
            meta.append({"negara_id": n["id"], "indikator_id": i["id"], "kategori_te": i["te_kategori"],
                         "tersedia": True, "sumber_asal": "DEMO SINTETIS", "url_sumber": "",
                         "satuan_te": i["satuan"], "frekuensi_te": f,
                         "penyesuaian": "SAAR" if (i["id"] == "gdp_qoq" and n["id"] == "USA") else "demo",
                         "simbol": f"DEMO:{n['id']}:{i['id']}", "tanggal_terakhir": idx[potong - 1]})
    obs = pd.concat(obs, ignore_index=True)

    # kalender: rilis bulanan dengan konsensus, sebagian kosong
    kal = []
    for (nid, iid), g in obs[obs["indikator_id"].isin(["cpi_yoy", "core_yoy", "ip_yoy", "pmi_mfg", "rs_yoy", "unemp"])].groupby(["negara_id", "indikator_id"]):
        g = g.tail(30)
        for _, r in g.iterrows():
            kons = r["nilai"] + rng.normal(0, 0.3 if "cpi" in iid or iid == "core_yoy" else 1.0)
            kal.append({"negara_id": nid, "indikator_id": iid, "kategori": iid,
                        "tanggal_rilis_utc": r["periode"] + pd.Timedelta(days=int(rng.integers(5, 30))),
                        "referensi": r["periode"].strftime("%b %Y"), "aktual": r["nilai"],
                        "konsensus": np.nan if rng.random() < 0.15 else round(kons, 1),
                        "teforecast": round(r["nilai"] + rng.normal(0, 0.5), 1),
                        "sebelumnya": np.nan, "revisi": np.nan, "satuan": "", "diambil_utc": ""})
    kal = pd.DataFrame(kal)

    # pasar
    pas = []
    for _, n in ng.iterrows():
        y = rng.uniform(1, 9)
        pas.append({"kelompok": "biaya_pendanaan", "simbol": f"DEMO{n['id']}10Y", "nama": f"{n['id']} 10Y",
                    "negara_id": n["id"], "last": round(y, 3), "ch_w": rng.normal(0, 0.08),
                    "ch_m": rng.normal(0, 0.2), "ch_y": rng.normal(0, 0.6)})
        if n["kode_mata_uang"] != "USD":
            simbol = f"{n['kode_mata_uang']}USD" if n["kode_mata_uang"] in ("EUR", "GBP", "AUD") else f"USD{n['kode_mata_uang']}"
            pas.append({"kelompok": "nilai_tukar", "simbol": simbol + ":CUR", "nama": simbol, "negara_id": n["id"],
                        "last": 1.0, "pct_w": rng.normal(0, 0.8), "pct_m": rng.normal(0, 2), "pct_y": rng.normal(0, 6)})
        pas.append({"kelompok": "aset_risiko", "simbol": f"DEMO{n['id']}IDX", "nama": f"Indeks saham {n['id']}",
                    "negara_id": n["id"], "last": 1000.0, "pct_w": rng.normal(0, 1.5), "pct_m": rng.normal(0.5, 4),
                    "pct_y": rng.normal(6, 12)})
    kom = K.pasar()["komoditas_pilihan"]
    for kel, daftar in kom.items():
        for nama in daftar:
            pas.append({"kelompok": "komoditas", "simbol": nama.upper().replace(" ", ""), "nama": nama,
                        "negara_id": None, "last": 100.0, "pct_w": rng.normal(0, 2), "pct_m": rng.normal(0, 5),
                        "pct_y": rng.normal(0, 15)})
    pas.append({"kelompok": "aset_risiko", "simbol": "VIX:IND", "nama": "VIX", "negara_id": None,
                "last": round(rng.uniform(12, 25), 2), "pct_w": rng.normal(0, 8), "pct_m": rng.normal(0, 15),
                "pct_y": rng.normal(0, 25)})
    # instrumen yang dipakai DAILYBRIEF/infografis (level indikatif, sintetis)
    import yaml as _y
    with open(K.CONFIG / "indikator.yaml", encoding="utf-8") as _f:
        _inf = _y.safe_load(_f).get("infografis", {})
    level = {"USDIDR:CUR": 16500, "GIDN10YR:GOV": 6.8, "JCI:IND": 7200, "USGG10YR:IND": 4.2, "DXY:CUR": 103,
             "SPX:IND": 6000, "VIX:IND": 16, "SX5E:IND": 5000, "NKY:IND": 39000, "SHCOMP:IND": 3300,
             "XAL1:COM": 120, "PLO:COM": 4200, "LN1:COM": 16000, "LMSNDS03:COM": 32000, "JN1:COM": 170,
             "CO1:COM": 75, "XAUUSD:CUR": 2600, "W 1:COM": 550}
    ada = {str(r["simbol"]).upper() for r in pas}
    simbol_inf = ([_inf.get("indonesia", {}).get(k_) for k_ in ("rupiah", "sbn10", "ihsg")]
                  + [g["simbol"] for g in _inf.get("global", [])] + list(_inf.get("mata_uang_kawasan", []))
                  + [c["simbol"] for c in _inf.get("komoditas", [])])
    for s_ in [x for x in simbol_inf if x and x.upper() not in ada]:
        kel = ("biaya_pendanaan" if s_.endswith(":GOV") or "GG10" in s_ else "nilai_tukar" if s_.endswith(":CUR")
               and s_.startswith(("USD", "DXY")) else "komoditas" if s_.endswith(":COM") or s_.startswith("XAU") else "aset_risiko")
        nid = "IDN" if s_ in ("USDIDR:CUR", "GIDN10YR:GOV", "JCI:IND") else None
        pas.append({"kelompok": kel, "simbol": s_, "nama": ("Indonesia 10Y" if s_ == "GIDN10YR:GOV" else s_.split(":")[0]),
                    "negara_id": nid, "last": float(level.get(s_, 100)) * float(rng.uniform(0.97, 1.03)),
                    "ch_w": rng.normal(0, 0.05), "ch_m": rng.normal(0, 0.15), "ch_y": rng.normal(0, 0.5),
                    "pct_w": rng.normal(0, 1), "pct_m": rng.normal(0, 3), "pct_y": rng.normal(0, 10)})
        ada.add(s_.upper())
    pas = pd.DataFrame(pas)
    pas["tanggal"] = pd.Timestamp.today().normalize()
    for c in ["ch_w", "ch_m", "ch_y", "pct_w", "pct_m", "pct_y"]:
        if c not in pas:
            pas[c] = np.nan
    pas["pct_d"] = rng.normal(0, 0.8, len(pas)).round(2)
    pas["ch_d"] = rng.normal(0, 0.04, len(pas)).round(3)
    pas["yesterday"] = pas["last"] / (1 + pas["pct_d"] / 100)
    pas["lastWeek"] = pas["last"] / (1 + pas["pct_w"].fillna(0) / 100)
    pas["lastMonth"] = pas["last"] / (1 + pas["pct_m"].fillna(0) / 100)
    pas["lastYear"] = pas["last"] / (1 + pas["pct_y"].fillna(0) / 100)
    pas["startYear"] = (pas["lastYear"] + pas["lastMonth"]) / 2
    pas["pct_ytd"] = 100 * (pas["last"] / pas["startYear"] - 1)
    pas["satuan"] = ""
    pas["diambil_utc"] = ""

    ph = []
    for _, r in pas[pas["simbol"].isin(_inf.get("riwayat_pasar", []))].iterrows():
        t = pd.bdate_range(pd.Timestamp.today().normalize() - pd.Timedelta(days=730), pd.Timestamp.today().normalize())
        jalan = np.cumsum(rng.normal(0, 0.006, len(t)))
        ph.append(pd.DataFrame({"simbol": r["simbol"], "tanggal": t, "close": r["last"] * np.exp(jalan - jalan[-1])}))
    pas_hist = pd.concat(ph, ignore_index=True) if ph else pd.DataFrame(columns=["simbol", "tanggal", "close"])
    return {"obs": obs, "meta": pd.DataFrame(meta), "kalender": kal, "pasar": pas, "pasar_hist": pas_hist,
            "status": [{"komponen": "Mode demo", "status": "demo",
                        "pesan": "Seluruh angka adalah DATA SINTETIS untuk menguji tampilan dan metode — "
                                 "bukan kondisi ekonomi sebenarnya."}],
            "mode": "demo", "label": "DEMO SINTETIS"}
