"""Batas penilaian pada narasi, terpisah dari perhitungan indikator."""
from src.narasi_editorial import susun


def test_pluralitas_bukan_mayoritas_dan_yield_bukan_stance_moneter():
    t = {"kebijakan": {"Menaikkan": 4, "Memangkas": 3, "Menahan": 3}}
    n = susun("inflasi", t)
    assert "lebih dominan" not in n["tiga"][2]
    assert "4 dari 10" in n["tiga"][2]
    t["kebijakan"] = {"Menaikkan": 6, "Memangkas": 3, "Menahan": 1}
    assert "Kenaikan suku bunga lebih dominan" in susun("inflasi", t)["tiga"][2]


def test_turunnya_pengangguran_bukan_bukti_penyerapan():
    t = {"alur_node": [{"label": "Pengangguran", "delta": -0.1, "detail": "Angka sumber."}]}
    n = susun("siklus", t)
    assert n["tiga"][2].startswith("Tekanan pengangguran mereda.")
    assert "penyerapan" not in n["tiga"][2]


def test_komoditas_ekspor_bersyarat_volume_tanpa_klaim_fiskal():
    t = {"mv_data": [{"label": "CPO — Ekspor utama RI", "nilai": 2.2}]}
    n = susun("keuangan", t)
    assert "nilai ekspor" in n["tiga"][2] and "volume ekspor" in n["tiga"][2]
    assert "penerimaan" not in n["tiga"][2] and "fiskal" not in n["tiga"][2]
