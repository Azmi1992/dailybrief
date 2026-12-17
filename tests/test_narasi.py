import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from src import narasi_ai as N
from src.sumber import muat_demo


class Resp:
    def __init__(self, kode, data):
        self.status_code, self._d = kode, data
        self.text = json.dumps(data)

    def json(self):
        return self._d


def _palsu(monkeypatch, pembuat):
    monkeypatch.setattr(N.requests, "get", lambda *a, **k: Resp(200, {"data": [{"id": "gpt-4o-mini"}]}))
    terkirim = []

    def post(url, headers=None, json=None, timeout=None):
        terkirim.append(json)
        fakta = json["messages"][1]["content"]
        return Resp(200, {"choices": [{"message": {"content": __import__("json").dumps(pembuat(fakta))}}]})
    monkeypatch.setattr(N.requests, "post", post)
    return terkirim


def test_periksa_angka_asing_ditolak():
    f = "- PDB Indonesia 5,47% yoy; median 2,9%"
    ok = {"headline": "PDB Indonesia tumbuh 5,47% di atas median 2,9%", "deck": "x", "tiga": ["a", "b", "c"]}
    assert N.periksa(ok, f) == []
    buruk = dict(ok, headline="PDB Indonesia tumbuh 5,6% tahun depan")
    assert any("angka" in m for m in N.periksa(buruk, f))
    assert any("terlarang" in m for m in N.periksa(dict(ok, deck="pangsa industri"), f))


def test_narasi_ai_masuk_halaman_dan_tersimpan(monkeypatch, tmp_path):
    def buat(fakta):
        acuan = next(b.split("=", 1)[1] for b in fakta.splitlines() if b.startswith("ACUAN_EDITORIAL_JSON="))
        return json.loads(acuan)
    kirim = _palsu(monkeypatch, buat)
    from src.dailybrief import bangun_dailybrief
    p = N.PenulisNarasi("sk-uji", tmp_path / "narasi.json")
    h = bangun_dailybrief(muat_demo(), penulis=p)
    assert "Asesmen Utama" in h and "Narasi disusun AI" in h and "sk-uji" not in h
    assert len(kirim) == 3 and "pangsa" in kirim[0]["messages"][0]["content"]
    p.simpan()
    # panggilan kedua: fakta sama -> tanpa API
    p2 = N.PenulisNarasi("sk-uji", tmp_path / "narasi.json")
    bangun_dailybrief(muat_demo(), penulis=p2)
    assert len(kirim) == 3 and all(x["hasil"] == "ai" for x in p2.log)


def test_cadangan_bila_angka_karangan(monkeypatch, tmp_path):
    _palsu(monkeypatch, lambda f: {"headline": "Pertumbuhan 987,65% luar biasa", "deck": "d", "tiga": ["a", "b", "c"]})
    from src.dailybrief import bangun_dailybrief
    p = N.PenulisNarasi("sk-uji", tmp_path / "n.json")
    h = bangun_dailybrief(muat_demo(), penulis=p)
    assert "987,65" not in h and all(x["hasil"] == "otomatis" for x in p.log)


def test_tanpa_kunci_otomatis(tmp_path):
    from src.dailybrief import bangun_dailybrief
    p = N.PenulisNarasi(None, tmp_path / "n.json")
    h = bangun_dailybrief(muat_demo(), penulis=p)
    assert "Narasi disusun AI" not in h and "belum dipasang" in p.log[0]["keterangan"]


def test_judul_asesmen_tanpa_angka_dan_batas_bukti():
    fakta = "PDB Indonesia 5,47% yoy pada TW3 2026; median 2,9% pada periode sama."
    hasil = {"headline": "Pertumbuhan Indonesia menguat di tengah momentum pembanding yang beragam",
             "deck": "PDB Indonesia 5,47% yoy pada TW3 2026.",
             "tiga": ["Sinyal pertumbuhan berbeda antarnegara.", "Data domestik memberi gambaran ekspansi.",
                      "Perkembangan produksi perlu dibaca menurut periode rilisnya."]}
    assert N.periksa(hasil, fakta) == []
    assert any("angka" in m for m in N.periksa(dict(hasil, deck="Pertumbuhan pada 2029."), fakta))
    for kata in ("porsi", "proporsi", "andil"):
        assert any("terlarang" in m for m in N.periksa(dict(hasil, deck=kata), fakta))
    assert any("deck" in m for m in N.periksa(dict(hasil, deck="kata " * 80), fakta))
    assert N.periksa(dict(hasil, tiga=[{"inti": "a"}, "b", "c"]), fakta)


def test_sidik_mencakup_perubahan_gaya_dan_konfigurasi(monkeypatch):
    monkeypatch.setattr(N, "pedoman", lambda: "asesmen awal")
    s1 = N.sidik("fakta tetap")
    monkeypatch.setattr(N, "pedoman", lambda: "asesmen diperbaiki")
    assert N.sidik("fakta tetap") != s1
    s2 = N.sidik("fakta tetap")
    monkeypatch.setattr(N, "kfg", lambda: {"panjang": {"headline_kata": 12}})
    assert N.sidik("fakta tetap") != s2


def test_pesan_berubah_bersama_arah_data():
    from src.narasi_editorial import susun
    def node(label, raw, delta):
        return {"label": label, "raw": raw, "delta": delta, "detail": f"{label}: bukti uji."}
    tab = {"bukti_utama": {"nilai": 5, "delta": 1, "teks": "Bukti PDB uji."},
           "donut": {"items": [("Menguat", 6, ""), ("Campuran", 5, ""), ("Melemah", 6, "")]},
           "alur_node": [node("Pengangguran", 5, 0.1)]}
    assert "menguat" in susun("siklus", tab)["headline"]
    tab["bukti_utama"]["nilai"] = -1
    assert "terkontraksi" in susun("siklus", tab)["headline"]
    inflasi = {"alur_node": [node("Inflasi umum", 3, -0.2)]}
    assert "mereda" in susun("inflasi", inflasi)["headline"]
    inflasi["alur_node"][0].update(raw=-0.1, delta=-0.3)
    hasil = susun("inflasi", inflasi)
    assert "turun secara tahunan" in hasil["headline"] and "Disinflasi" not in hasil["tiga"][0]
    dana = {"alur_node": [node("SBN 10Y", 8, 53), node("US Treasury 10Y", 5, -12)]}
    assert "Kenaikan yield" in susun("keuangan", dana)["headline"]
    dana["alur_node"][0]["delta"] = -10
    assert "Penurunan yield" in susun("keuangan", dana)["headline"]


def test_inti_asesmen_tidak_boleh_diganti_model():
    dasar = {"headline": "Tekanan inflasi mereda", "deck": "Inflasi 3,01% yoy.",
             "tiga": ["Inflasi inti turun. Bukti 2,41% yoy.", "Harga produsen naik.", "Arah suku bunga beragam."]}
    fakta = "Inflasi 3,01% yoy; inti 2,41% yoy.\nACUAN_EDITORIAL_JSON=" + json.dumps(dasar)
    assert N.periksa(dasar, fakta) == []
    salah = dict(dasar, headline="Pertumbuhan sangat tinggi")
    assert "pertahankan headline asesmen acuan" in N.periksa(salah, fakta)
    salah = dict(dasar, tiga=["Risiko fiskal meningkat."] + dasar["tiga"][1:])
    assert any("kalimat inti" in m for m in N.periksa(salah, fakta))
