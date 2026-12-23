from red_tematik.narasi_red import isi, kunci, periksa, susun_fakta

SP = {"periode": "Triwulan II-2026", "pdb": 5.2887,
      "pengeluaran": [{"k": "rt", "l": "Konsumsi rumah tangga", "g": 5.06, "andil": 2.67, "kurang": False},
                      {"k": "investasi", "l": "Investasi (PMTB)", "g": 6.87, "andil": 2.06, "kurang": False},
                      {"k": "pemerintah", "l": "Konsumsi pemerintah", "g": 15.97, "andil": 1.07, "kurang": False},
                      {"k": "ekspor", "l": "Ekspor barang dan jasa", "g": 4.13, "andil": 0.99, "kurang": False},
                      {"k": "impor", "l": "Impor (pengurang)", "g": 8.82, "andil": -1.77, "kurang": True}],
      "lapangan_usaha": [{"k": "manufaktur", "l": "Manufaktur", "g": 4.52, "andil": 0.9}]}
FAKTA, TEKS = susun_fakta(SP)
BAIK = {"judul": "Permintaan domestik menopang pertumbuhan, basis produksi perlu diperkuat",
        "paragraf": "Permintaan domestik menjadi penopang utama perekonomian, sementara kapasitas produksi belum mengimbanginya. "
                    "Ekonomi tumbuh {pdb} pada {periode}, dengan andil konsumsi rumah tangga {rt_andil} dan investasi {investasi_andil}. "
                    "Manufaktur tumbuh {manufaktur_tumbuh}, lebih lambat daripada PDB, dan ekspor neto menahan pertumbuhan dengan andil {neto_andil}. "
                    "Perluasan kapasitas industri dan pemasok domestik menentukan seberapa besar permintaan itu dipenuhi produksi dalam negeri."}


def ganti(a, b):
    return {**BAIK, "paragraf": BAIK["paragraf"].replace(a, b)}


def test_naskah_baik_lolos_dan_terisi():
    assert periksa(BAIK, FAKTA) == []
    t = isi(BAIK["paragraf"], FAKTA)
    assert "tumbuh 5,29% pada Triwulan II-2026" in t and "−0,78 pp" in t and "{" not in t


def test_angka_tulisan_model_ditolak():
    assert periksa(ganti("{rt_andil}", "2,67 pp"), FAKTA)


def test_angka_salah_objek_atau_ukuran_ditolak():
    assert periksa(ganti("{manufaktur_tumbuh}", "{pemerintah_tumbuh}"), FAKTA)
    assert periksa(ganti("{pdb}", "{impor_andil}"), FAKTA)


def test_klaim_perubahan_dan_satuan_ganda_ditolak():
    assert periksa(ganti("Ekonomi tumbuh", "Ekonomi menguat dan tumbuh"), FAKTA)
    assert periksa(ganti("{pdb}", "{pdb} persen"), FAKTA)


def test_kunci_mengikuti_data():
    assert kunci(SP) != kunci({**SP, "pdb": 5.47})
