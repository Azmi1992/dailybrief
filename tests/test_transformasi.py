import numpy as np
import pandas as pd
import pytest

from src import transformasi as T
from src.sumber import _angka, muat_demo


def test_saar_ke_qoq():
    assert T.saar_ke_qoq(4.0) == pytest.approx(0.9853, abs=1e-4)


def test_momentum_indeks_sa_formula():
    x = pd.Series([100, 101, 102, 103, 104, 105], dtype=float)
    m = T.momentum(x, "indeks_sa", "M")
    assert m.iloc[-1] == pytest.approx(100 * (np.mean([105, 104, 103]) / np.mean([102, 101, 100]) - 1))
    assert m.iloc[:5].isna().all()


def test_momentum_laju_selisih_poin():
    x = pd.Series([1, 1, 1, 2, 2, 2], dtype=float)
    assert T.momentum(x, "laju_yoy", "M").iloc[-1] == pytest.approx(1.0)


def test_momentum_tidak_lintas_celah():
    obs = pd.DataFrame({"negara_id": "A", "indikator_id": "ip_yoy",
                        "periode": pd.to_datetime(["2024-01-31", "2024-02-29", "2024-03-31",
                                                   "2024-05-31", "2024-06-30", "2024-07-31"]),
                        "nilai": [1, 1, 1, 2, 2, 2.0]})
    from src import konfigurasi as K
    mom = T.tabel_momentum(obs, K.indikator())
    assert mom["momentum"].isna().all()   # April hilang -> tidak ada momentum yang sah


def test_breadth_penyebut_dan_tanpa_data_tidak_dihitung():
    mom = pd.DataFrame({"negara_id": ["A", "B", "C"], "indikator_id": "ip_yoy",
                        "periode": pd.Timestamp("2024-06-30"), "skor_arah": [1.0, -1.0, np.nan]})
    b = T.breadth_periode_sama(mom, "ip_yoy", ["A", "B", "C", "D"])
    r = b.iloc[0]
    assert r["n_layak"] == 2 and r["n_positif"] == 1 and r["breadth"] == 50 and r["cakupan_persen"] == 50


def test_kejutan_konsensus_kosong_na_dan_tanpa_lookahead():
    kal = pd.DataFrame({"negara_id": "A", "indikator_id": "cpi_yoy",
                        "tanggal_rilis_utc": pd.date_range("2020-01-01", periods=20, freq="MS"),
                        "aktual": np.arange(20, dtype=float), "konsensus": np.arange(20, dtype=float) - 0.1,
                        "teforecast": 99.0})
    kal.loc[19, "konsensus"] = np.nan
    k = T.kejutan(kal, minimum=5, jendela=10)
    assert np.isnan(k["kejutan"].iloc[-1])           # tidak diganti TEForecast
    assert k["kejutan_std"].iloc[:5].isna().all()    # belum cukup rilis terdahulu


def test_kurs_orientasi():
    assert T.nilai_domestik_vs_usd("USDIDR:CUR", 10.0) == pytest.approx(-9.0909, abs=1e-3)
    assert T.nilai_domestik_vs_usd("EURUSD:CUR", 2.0) == pytest.approx(2.0)


def test_angka_kalender():
    assert _angka("3.2%") == 3.2 and _angka("1.5K") == 1500 and np.isnan(_angka(""))


def test_demo_lengkap_dan_berlabel():
    d = muat_demo()
    assert d["mode"] == "demo" and not d["obs"].empty and d["status"][0]["status"] == "demo"


def test_setarakan_qoq():
    obs = pd.DataFrame({"negara_id": ["USA", "JPN"], "indikator_id": "gdp_qoq",
                        "periode": pd.Timestamp("2024-06-30"), "nilai": [4.0, 1.0]})
    r = T.setarakan_qoq(obs)
    assert r.loc[0, "nilai"] == pytest.approx(0.9853, abs=1e-4) and r.loc[0, "dikonversi"]
    assert r.loc[1, "nilai"] == 1.0


def test_html_demo_tiga_tab():
    from src.laporan_html import bangun
    h = bangun(muat_demo(), plotly_cdn=True)
    assert h.count("<section") == 3 and "MODE DEMO" in h and "Kejutan rilis" in h


def test_infografis_demo():
    from src.infografis import bangun_infografis, angka
    h = bangun_infografis(muat_demo())
    assert "Monitor Ekonomi Global Harian" in h and "MODE DEMO" in h
    assert angka(18440.7, 0) == "18.441" and angka(-0.2, 2, True) == "-0,20"


def test_dailybrief_demo_tiga_tab_konsep():
    from src.dailybrief import bangun_dailybrief
    h = bangun_dailybrief(muat_demo())
    for t in ["Siklus Ekonomi", "Inflasi &amp; Kebijakan", "Keuangan &amp; Risiko", "Asesmen Utama", "Indikator Domestik Terkini", "Alur Transmisi", "MODE DEMO"]:
        assert t in h
    assert "cdn.tailwindcss" not in h and "chart.js" not in h.lower()


def test_bersihkan_kunci():
    from src.te_client import bersihkan_kunci
    assert bersihkan_kunci("# komentar\n\nabc:def\n") == "abc:def"
    assert bersihkan_kunci('TE_API_KEY = "x:y"') == "x:y"
    assert bersihkan_kunci("isi_kunci_anda_di_sini") is None
