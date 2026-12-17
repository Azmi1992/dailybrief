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
            global_judul = "Momentum ekonomi pembanding masih beragam"
            global_pesan = "Penguatan aktivitas belum merata antarnegara."
        elif kuat and not lemah:
            global_judul = "Penguatan aktivitas meluas di ekonomi pembanding"
            global_pesan = "Sinyal siklus cenderung menguat pada negara yang terpantau."
        elif lemah:
            global_judul = "Momentum ekonomi pembanding masih tertahan"
            global_pesan = "Pelemahan aktivitas masih terlihat pada ekonomi pembanding."
        else:
            global_judul = "Arah siklus ekonomi pembanding belum cukup jelas"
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
            judul = inti + "; " + global_judul[0].lower() + global_judul[1:]
            deck = pdb.get("teks", "")
        usaha, produksi, kerja = (_node(t, x) for x in ("Keyakinan bisnis", "Produksi industri", "Pengangguran"))
        a, b = usaha.get("delta"), produksi.get("delta")
        if a is not None and b is not None and a * b < 0:
            domestik = "Produksi dan keyakinan usaha memberikan sinyal berbeda."
        else:
            domestik = "Arah ekspansi domestik tercermin pada produksi dan keyakinan usaha."
        domestik += " " + _bukti(produksi) + " " + _bukti(usaha)
        kd = kerja.get("delta")
        if kd is None:
            tenaga = "Perkembangan ketenagakerjaan belum cukup terpantau."
        elif kd > 0:
            tenaga = "Kenaikan pengangguran menjadi catatan bagi kualitas ekspansi ekonomi."
        elif kd < 0:
            tenaga = "Penurunan pengangguran memberi sinyal perbaikan penyerapan tenaga kerja."
        else:
            tenaga = "Pengangguran belum menunjukkan perubahan meski aktivitas ekonomi bergerak."
        tenaga += " " + _bukti(kerja)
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
            judul += "; arah suku bunga pembanding beragam"
        deck = _bukti(umum) + " " + _bukti(bi)
        di = inti.get("delta")
        if delta is not None and di is not None and delta < 0 and di < 0 and umum.get("raw", -1) > 0:
            pertama = "Disinflasi domestik disertai penurunan inflasi inti."
        elif delta is not None and di is not None and delta > 0 and di > 0:
            pertama = "Peningkatan inflasi umum disertai penguatan tekanan harga inti."
        elif delta is not None and di is not None and delta * di < 0:
            pertama = "Inflasi umum dan inti memberikan sinyal berbeda."
        else:
            pertama = "Tekanan harga yang mendasari inflasi tercermin pada perkembangan inflasi inti."
        pertama += " " + _bukti(inti)
        dp = produsen.get("delta")
        if dp is not None and dp > 0:
            kedua = "Tekanan harga di tingkat produsen meningkat. "
        elif dp is not None and dp < 0:
            kedua = "Tekanan harga di tingkat produsen mereda. "
        else:
            kedua = "Harga produsen memberi konteks bagi perkembangan biaya produksi. "
        kedua += _bukti(produsen)
        # Angka ini berasal dari penyesuaian terakhir yang teramati dalam enam
        # bulan, bukan rekaman seluruh keputusan rapat bank sentral.
        if keb:
            terbanyak = max(keb, key=keb.get)
            pesan = {"Menaikkan": "Kenaikan suku bunga masih dominan pada ekonomi pembanding.",
                     "Memangkas": "Pemangkasan suku bunga lebih banyak terlihat pada ekonomi pembanding.",
                     "Menahan": "Banyak ekonomi pembanding tidak mencatat perubahan suku bunga dalam jendela pengamatan."}[terbanyak]
            if sum(v == keb[terbanyak] for v in keb.values()) > 1:
                pesan = "Arah penyesuaian suku bunga pembanding belum didominasi satu kelompok."
            ketiga = (pesan + " Penyesuaian terakhir dalam enam bulan: "
                      + ", ".join(f"{v} {l.lower()}" for l, v in keb.items()) + ".")
        else:
            ketiga = "Cakupan data belum cukup untuk menilai arah suku bunga ekonomi pembanding."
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
        pertama = "Arah yield SBN berbeda dari US Treasury."
    else:
        pertama = "Pergerakan obligasi pemerintah pembanding memberi konteks bagi pembiayaan domestik."
    it = _hitung(t)
    total = sum(it.values())
    if total:
        pertama += f" Yield naik di {it.get('Yield naik', 0)} dari {total} ekonomi pembanding dalam sebulan."
    pertama += " " + _bukti(ust)
    if dk is None:
        kedua = "Pergerakan rupiah belum cukup terpantau."
    elif dk < 0:
        kedua = "Pelemahan rupiah menambah eksposur biaya bagi pelaku dengan kewajiban valuta asing."
    elif dk > 0:
        kedua = "Penguatan rupiah memberi ruang penurunan biaya kewajiban valuta asing dalam rupiah."
    else:
        kedua = "Rupiah relatif stabil terhadap dolar AS dalam periode pengamatan."
    kedua += " " + _bukti(rupiah)
    kom = sorted([x for x in t.get("mv_data", []) if x.get("nilai") is not None and x["nilai"] == x["nilai"]],
                 key=lambda x: abs(x["nilai"]), reverse=True)
    if kom:
        x = kom[0]
        ketiga = ("Pergerakan komoditas memberi eksposur berbeda pada pendapatan ekspor dan biaya input. "
                  f"{x['label']} {_arah(x['nilai'])} {angka(abs(x['nilai']), 2)}% hari ini; "
                  "dampaknya bergantung pada posisi ekspor dan kebutuhan impor.")
    else:
        ketiga = ("Perubahan yield belum langsung mengubah beban bunga seluruh utang eksisting. "
                  "Dampak pembiayaan bergantung pada penerbitan baru dan utang yang perlu dibiayai kembali.")
    return {"headline": judul, "deck": _bukti(sbn),
            "tiga": [pertama, kedua, ketiga]}
