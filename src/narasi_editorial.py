"""Asesmen ringkas dari data tab; tetap dipakai saat layanan AI tidak tersedia.

Tidak menambah berita, sasaran kebijakan, atau sebab-akibat. Arah pesan berubah
bersama tanda data. Angka rinci tetap berada pada grafik dan kartu indikator.
"""
from __future__ import annotations

from .infografis import angka

def _arah(v, naik="naik", turun="turun", tetap="tetap"):
    if v is None or v != v:
        return "belum dapat dibandingkan"
    return naik if v > 0 else turun if v < 0 else tetap


def _node(t, nama):
    return next((n for n in t.get("alur_node", []) if n["label"] == nama), {})


def _bukti(n):
    return n.get("detail", "Data pembanding belum tersedia.")


def _ringkas(n):
    return n.get("detail_singkat") or _bukti(n)


def _hitung(t):
    return {l.split(" (")[0]: int(v) for l, v, _ in t.get("donut", {}).get("items", [])}


def susun(kode: str, t: dict) -> dict:
    """Satu asesmen, satu bukti utama, tiga pesan berbeda; tanpa panggilan API."""
    if kode == "siklus":
        it = _hitung(t)
        kuat, lemah = it.get("Menguat", 0), it.get("Melemah", 0)
        campur = it.get("Campuran", 0)
        total = kuat + lemah + campur
        if kuat and lemah:
            global_judul = "Divergensi siklus ekonomi masih berlangsung"
            global_pesan = "Penguatan aktivitas belum merata antarnegara."
        elif kuat and not lemah:
            global_judul = "Penguatan aktivitas meluas lintas negara"
            global_pesan = "Sinyal siklus cenderung menguat pada negara yang terpantau."
        elif lemah:
            global_judul = "Momentum aktivitas lintas negara masih tertahan"
            global_pesan = "Pelemahan aktivitas masih terlihat pada negara dan kawasan yang dipantau."
        else:
            global_judul = "Arah siklus ekonomi belum cukup jelas"
            global_pesan = "Cakupan data belum menunjukkan penguatan siklus yang tegas."
        if total:
            global_pesan += f" Sebanyak {kuat} dari {total} negara menguat dan {lemah} melemah menurut ringkasan indikator terakhir."
        pdb = t.get("bukti_utama", {})
        if pdb.get("nilai") is None:
            judul, deck = global_judul, "Data PDB Indonesia belum tersedia untuk menilai posisi pertumbuhan domestik."
        else:
            arah = _arah(pdb.get("delta"), "menguat", "melambat", "stabil")
            if pdb["nilai"] < 0:
                inti = "Ekonomi Indonesia masih terkontraksi"
            elif pdb["nilai"] == 0:
                inti = "Pertumbuhan Indonesia tertahan"
            else:
                inti = f"Pertumbuhan Indonesia {arah}"
            judul = (inti + " di tengah divergensi siklus ekonomi" if kuat and lemah
                     else inti + "; " + global_judul[0].lower() + global_judul[1:])
            deck = pdb.get("teks", "")
        usaha, produksi, kerja = (_node(t, x) for x in ("Keyakinan bisnis", "Produksi industri", "Pengangguran"))
        a, b = usaha.get("delta"), produksi.get("delta")
        if a is not None and b is not None and b > 0 and a < 0:
            domestik = "Perbaikan laju produksi belum disertai penguatan keyakinan usaha."
        elif a is not None and b is not None and b < 0 and a > 0:
            domestik = "Keyakinan usaha membaik di tengah perlambatan laju produksi."
        elif a is not None and b is not None and a > 0 and b > 0:
            domestik = "Penguatan laju produksi disertai perbaikan keyakinan usaha."
        elif a is not None and b is not None and a < 0 and b < 0:
            domestik = "Laju pertumbuhan produksi dan keyakinan usaha sama-sama melemah."
        else:
            domestik = "Perkembangan produksi dan keyakinan usaha belum menunjukkan penguatan yang seragam."
        domestik += " " + _ringkas(produksi) + " " + _ringkas(usaha)
        kd = kerja.get("delta")
        if kd is None:
            tenaga = "Perkembangan ketenagakerjaan belum cukup terpantau."
        elif kd > 0:
            tenaga = ("Penguatan pertumbuhan belum disertai penurunan pengangguran."
                      if pdb.get("delta") is not None and pdb["delta"] > 0
                      else "Kenaikan pengangguran menunjukkan tekanan pada kondisi ketenagakerjaan.")
        elif kd < 0:
            tenaga = "Tekanan pengangguran mereda."
        else:
            tenaga = "Pengangguran belum menunjukkan perubahan meski aktivitas ekonomi bergerak."
        tenaga += " " + _ringkas(kerja)
        return {"headline": judul, "deck": deck, "tiga": [global_pesan, domestik, tenaga]}

    if kode == "inflasi":
        umum, inti, produsen, bi = (_node(t, x) for x in ("Inflasi umum", "Inflasi inti", "Harga produsen", "BI-Rate"))
        delta = umum.get("delta")
        if umum.get("raw") is not None and umum["raw"] < 0:
            judul = "Harga konsumen Indonesia turun secara tahunan"
        else:
            judul = "Tekanan inflasi Indonesia " + _arah(delta, "meningkat", "mereda", "relatif stabil")
        keb = t.get("kebijakan", {})
        aktif = sum(v > 0 for v in keb.values())
        if aktif > 1:
            judul += "; arah suku bunga lintas negara beragam"
        deck = _ringkas(umum) + " " + _ringkas(bi)
        di = inti.get("delta")
        if delta is not None and di is not None and delta < 0 and di < 0 and umum.get("raw", -1) > 0:
            pertama = "Disinflasi domestik disertai penurunan inflasi inti."
        elif delta is not None and di is not None and delta > 0 and di > 0:
            pertama = "Peningkatan inflasi umum disertai penguatan tekanan harga inti."
        elif delta is not None and di is not None and delta * di < 0:
            pertama = "Inflasi umum dan inti memberikan sinyal berbeda."
        else:
            pertama = "Tekanan harga yang mendasari inflasi tercermin pada perkembangan inflasi inti."
        pertama += " " + _ringkas(inti)
        dp = produsen.get("delta")
        if dp is not None and dp > 0 and delta is not None and delta < 0:
            kedua = "Laju perubahan harga produsen meningkat, sementara inflasi konsumen menurun. "
        elif dp is not None and dp > 0:
            kedua = "Tekanan harga di tingkat produsen meningkat. "
        elif dp is not None and dp < 0:
            kedua = "Tekanan harga di tingkat produsen mereda. "
        else:
            kedua = "Harga produsen memberi konteks bagi perkembangan biaya produksi. "
        kedua += _ringkas(produsen)
        # Angka ini berasal dari penyesuaian terakhir yang teramati dalam enam
        # bulan, bukan rekaman seluruh keputusan rapat bank sentral.
        if keb:
            terbanyak = max(keb, key=keb.get)
            if keb[terbanyak] > sum(keb.values()) / 2:
                pesan = {"Menaikkan": "Kenaikan suku bunga lebih dominan lintas negara.",
                         "Memangkas": "Penurunan suku bunga lebih dominan lintas negara.",
                         "Menahan": "Sebagian besar bank sentral tidak mencatat perubahan suku bunga dalam jendela pengamatan."}[terbanyak]
            else:
                pesan = "Arah penyesuaian suku bunga lintas negara belum didominasi satu kelompok."
            aksi = {"Menaikkan": "menaikkan suku bunga", "Memangkas": "menurunkan suku bunga",
                    "Menahan": "tidak mencatat perubahan suku bunga"}[terbanyak]
            ketiga = (pesan + f" Sebanyak {keb[terbanyak]} dari {sum(keb.values())} bank sentral {aksi}, "
                      "berdasarkan penyesuaian terakhir dalam enam bulan.")
        else:
            ketiga = "Cakupan data belum cukup untuk menilai arah suku bunga negara dan kawasan yang dipantau."
        return {"headline": judul, "deck": deck, "tiga": [pertama, kedua, ketiga]}

    sbn, ust, rupiah = (_node(t, x) for x in ("SBN 10Y", "US Treasury 10Y", "Rupiah (USD/IDR)"))
    ds, du, dk = sbn.get("delta"), ust.get("delta"), rupiah.get("delta")
    if ds is not None and ds > 0:
        judul = "Kenaikan yield SBN menambah tekanan pada biaya penerbitan utang baru"
    elif ds is not None and ds < 0:
        judul = "Penurunan yield SBN memberi peluang penurunan biaya penerbitan utang baru"
    else:
        judul = "Pergerakan yield dan rupiah menentukan arah tekanan pembiayaan domestik"
    if ds is not None and du is not None and ds * du < 0:
        pertama = ("Penurunan yield US Treasury belum tercermin pada SBN domestik."
                   if ds > 0 else "Yield SBN menurun di tengah kenaikan yield US Treasury.")
    else:
        pertama = "Pergerakan obligasi pemerintah lintas negara memberi konteks bagi pembiayaan domestik."
    it = _hitung(t)
    total = sum(it.values())
    if total:
        pertama += f" Yield naik di {it.get('Yield naik', 0)} dari {total} pasar obligasi yang dipantau dalam sebulan."
    pertama += " " + _ringkas(ust)
    if dk is None:
        kedua = "Pergerakan rupiah belum cukup terpantau."
    elif dk < 0:
        kedua = "Depresiasi rupiah meningkatkan nilai kewajiban valas dalam rupiah."
    elif dk > 0:
        kedua = "Apresiasi rupiah menurunkan nilai kewajiban valas dalam rupiah."
    else:
        kedua = "Rupiah relatif stabil terhadap dolar AS dalam periode pengamatan."
    kedua += " " + _ringkas(rupiah)
    kom = sorted([x for x in t.get("mv_data", []) if x.get("nilai") is not None and x["nilai"] == x["nilai"]],
                 key=lambda x: abs(x["nilai"]), reverse=True)
    if kom:
        x = kom[0]
        if "ekspor" in x["label"].lower():
            inti_kom = ("Kenaikan harga komoditas ekspor berpotensi menopang nilai ekspor."
                        if x["nilai"] > 0 else "Koreksi harga komoditas ekspor berisiko menahan nilai ekspor.")
            syarat = "Realisasinya juga ditentukan volume ekspor."
        elif "impor" in x["label"].lower():
            inti_kom = ("Kenaikan harga komoditas impor berpotensi menambah biaya produksi."
                        if x["nilai"] > 0 else "Penurunan harga komoditas impor memberi peluang penurunan biaya produksi.")
            syarat = "Dampaknya bergantung pada kebutuhan impor dan kontrak pembelian."
        else:
            inti_kom = "Perubahan harga komoditas memengaruhi nilai perdagangan dan biaya input."
            syarat = "Dampaknya berbeda bagi eksportir dan importir."
        ketiga = f"{inti_kom} {x['label']} {_arah(x['nilai'])} {angka(abs(x['nilai']), 2)}% hari ini. {syarat}"
    else:
        ketiga = ("Perubahan yield belum langsung mengubah beban bunga seluruh utang eksisting. "
                  "Dampak pembiayaan bergantung pada penerbitan baru dan utang yang perlu dibiayai kembali.")
    return {"headline": judul, "deck": _bukti(sbn),
            "tiga": [pertama, kedua, ketiga]}
