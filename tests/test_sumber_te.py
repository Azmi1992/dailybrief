"""Uji parsing jalur TE dengan respons tiruan (tanpa jaringan)."""
import pandas as pd

from src import sumber, te_client


def _palsu(self, jalur, params=None, paksa=False):
    if jalur.startswith("/country/"):
        return ([{"Country": "Indonesia", "Category": "Inflation Rate", "Source": "Statistics Indonesia",
                  "SourceURL": "https://www.bps.go.id", "Unit": "percent", "Frequency": "Monthly",
                  "Adjustment": "NSA", "HistoricalDataSymbol": "IDCPIY", "LatestValueDate": "2026-11-30T00:00:00"}],
                "2026-12-17T07:00:00+00:00")
    if jalur.startswith("/historical/"):
        if jalur.endswith("/indicator/Inflation%20Rate"):
            return ([{"Country": "Indonesia", "Category": "Inflation Rate", "DateTime": f"2026-{m:02d}-01T00:00:00",
                      "Value": 2 + m / 10, "Frequency": "Monthly", "HistoricalDataSymbol": "IDCPIY",
                      "LastUpdate": "2026-12-01T05:00:00"} for m in range(1, 12)], "2026-12-17T07:00:00+00:00")
        return ([], "x")
    if jalur.startswith("/calendar/"):
        return ([{"Country": "Indonesia", "Category": "Inflation Rate", "Event": "Inflation Rate YoY",
                  "Date": "2026-12-01T04:00:00", "Reference": "Nov", "Actual": "3.1%", "Forecast": "",
                  "TEForecast": "3.0%", "Previous": "3.0%", "Revised": "", "Unit": "%"}], "t")
    if jalur.startswith("/markets/"):
        return ([{"Symbol": "USDIDR:CUR", "Name": "USDIDR", "Country": "Indonesia", "Date": "2026-12-16",
                  "Last": 16000, "WeeklyPercentualChange": 0.5, "MonthlyPercentualChange": 1.0,
                  "YearlyPercentualChange": 3.0}], "t")
    return ([], "t")


def test_muat_te_parsing(monkeypatch, tmp_path):
    monkeypatch.setattr(te_client.TEClient, "get", _palsu)
    monkeypatch.setattr(te_client.TEClient, "simpan_snapshot", lambda self, df, j: None)
    d = sumber.muat_te("kunci-uji", kelompok_negara=["Asia"])
    o = d["obs"]
    assert set(o["indikator_id"]) == {"cpi_yoy"}
    assert (o["periode"].dt.is_month_end).all()          # dinormalkan ke akhir periode
    k = d["kalender"].dropna(subset=["indikator_id"])
    assert k.iloc[0]["aktual"] == 3.1 and pd.isna(k.iloc[0]["konsensus"])   # Forecast kosong tetap NaN
    m = d["meta"]
    assert m[(m.negara_id == "IDN") & (m.indikator_id == "cpi_yoy")]["sumber_asal"].iloc[0] == "Statistics Indonesia"
    assert not d["pasar"].empty


def test_seri_di_luar_katalog_tetap_ditarik(monkeypatch):
    """PMI tidak tercantum di katalog /country tetapi dikirim endpoint historis -> harus masuk."""
    def palsu2(self, jalur, params=None, paksa=False):
        if jalur.startswith("/country/"):
            return ([{"Country": "Indonesia", "Category": "Inflation Rate", "Frequency": "Monthly"}], "t")
        if jalur.endswith("/indicator/Manufacturing%20PMI"):
            return ([{"Country": "Indonesia", "Category": "Manufacturing PMI", "DateTime": f"2026-{m:02d}-01T00:00:00",
                      "Value": 50 + m / 10, "Frequency": "Monthly", "HistoricalDataSymbol": "INPMI"}
                     for m in range(1, 12)], "t")
        return ([], "t")
    monkeypatch.setattr(te_client.TEClient, "get", palsu2)
    monkeypatch.setattr(te_client.TEClient, "simpan_snapshot", lambda self, df, j: None)
    d = sumber.muat_te("kunci-uji", kelompok_negara=["Asia"])
    assert "pmi_mfg" in set(d["obs"]["indikator_id"])
    m = d["meta"]
    assert bool(m[(m.negara_id == "IDN") & (m.indikator_id == "pmi_mfg")]["tersedia"].iloc[0])
