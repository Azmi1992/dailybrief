"""Narasi Beranda portal RED Tematik, ditulis ChatGPT dari data portal yang sudah terbit.

Alur:
  1. Baca objek P di index.html portal (repositori publik red-tematik) dan susun FAKTA.
  2. Bila data berubah sejak narasi terakhir, minta ChatGPT menulis judul dan paragraf.
     Model TIDAK menulis angka: ia menulis penanda seperti {rt_andil}, lalu program
     mengisi nilainya dari data. Angka yang ditulis sendiri membuat naskah ditolak.
  3. Setiap penanda harus berada dalam kalimat yang menyebut objek dan ukurannya, sehingga
     andil konsumsi, misalnya, tidak dapat tertulis sebagai pertumbuhan investasi.
  4. Naskah yang lolos disimpan ke narasi.json. Portal memakainya hanya bila `kunci`
     sama dengan data yang sedang ditampilkan; selain itu portal memakai kalimat bawaannya.

Pakai: python red_tematik/narasi_red.py <index.html portal> [--fakta | --uji]
--uji menampilkan tiga naskah tanpa menyimpan, untuk menyetel gaya.md.
Kunci API dibaca dari variabel lingkungan OPENAI_API_KEY.
"""
from __future__ import annotations

import hashlib
import json
import os
import re
import sys
from datetime import datetime, timezone
from pathlib import Path

SINI = Path(__file__).resolve().parent
sys.path.insert(0, str(SINI.parent))
KELUAR = SINI / "narasi.json"
VERSI = "beranda-4-azmi-style"
PERCOBAAN = 3
MAKS_ANGKA = 4
MODEL = ["gpt-6.2-sol", "gpt-6.1-sol", "gpt-5.1"]   # dicoba berurutan menurut yang tersedia di akun
PENANDA = re.compile(r"\{(\w+)\}")
OBJEK = {
    "rt": r"konsumsi rumah tangga",
    "investasi": r"investasi|pmtb|pembentukan modal",
    "pemerintah": r"konsumsi pemerintah|belanja pemerintah",
    "ekspor": r"ekspor(?! neto)",
    "impor": r"impor",
}
ANDIL = r"andil|menyumbang|kontribusi|menahan|mengurangi"
TUMBUH = r"tumbuh|pertumbuhan|naik|meningkat|kenaikan|laju"
PERUBAHAN = re.compile(r"\b(menguat|melambat|berakselerasi|akselerasi|melemah|membaik|memburuk|pulih|pemulihan|proyeksi|diproyeksikan|diperkirakan)\b", re.I)


GENERIK = re.compile(r"\b(pangsa|signifikan|tercatat|mencapai|hal ini|dengan demikian|karena itu|oleh karena itu|semakin baik|perlu dipantau|menjadi perhatian|sinergi|optimalisasi|mengoptimalkan|bukan sekadar|berkelanjutan)\b", re.I)


def baca_portal(berkas: Path) -> dict:
    html = berkas.read_text(encoding="utf-8")
    awal = "const P={"
    if html.count(awal) != 1:
        raise SystemExit("Objek P tidak ditemukan tepat sekali di portal; susunan portal mungkin berubah.")
    return json.JSONDecoder().raw_decode(html, html.index(awal) + len(awal) - 1)[0]


def idn(v: float, tanda: bool = False) -> str:
    s = f"{abs(v):.2f}".replace(".", ",")
    return ("−" if v < 0 else "+" if tanda else "") + s


def kunci(sp: dict) -> str:
    """Pengenal data. Dihitung dengan cara sama di navigasi_v6.js (kunciNarasi)."""
    baris = [sp["periode"], f"{sp['pdb']:.2f}"]
    for x in sp["pengeluaran"] + sp["lapangan_usaha"]:
        baris.append(f"{x['k']}:{x['g']:.2f}:{x['andil']:.2f}")
    return "|".join(baris)


def susun_fakta(sp: dict, mesin: str | None = None) -> tuple[dict, str]:
    """{penanda: (teks, arti, pola wajib dalam kalimat)} dan teks FAKTA untuk model."""
    f = {
        "periode": (sp["periode"], "periode seluruh angka", []),
        "pdb": (idn(sp["pdb"]) + "%", "pertumbuhan PDB, yoy", [r"ekonomi|pdb", TUMBUH]),
    }
    kel = {x["k"]: x for x in sp["pengeluaran"]}
    for k, pola in OBJEK.items():
        x = kel[k]
        f[f"{k}_tumbuh"] = (idn(x["g"]) + "%", f"pertumbuhan {x['l']}, yoy", [pola, TUMBUH])
        f[f"{k}_andil"] = (idn(x["andil"]) + " pp", f"andil {x['l']} terhadap pertumbuhan PDB", [pola, ANDIL])
    neto = kel["ekspor"]["andil"] + kel["impor"]["andil"]
    f["neto_andil"] = (idn(neto) + " pp", "andil ekspor neto (ekspor dikurangi impor) terhadap pertumbuhan PDB", [r"ekspor neto", ANDIL])
    lu = {x["k"]: x for x in sp["lapangan_usaha"]}
    m = lu["manufaktur"]
    f["manufaktur_tumbuh"] = (idn(m["g"]) + "%", "pertumbuhan manufaktur, yoy", [r"manufaktur|industri pengolahan", TUMBUH])
    f["manufaktur_andil"] = (idn(m["andil"]) + " pp", "andil manufaktur terhadap pertumbuhan PDB", [r"manufaktur|industri pengolahan", ANDIL])

    urut = sorted((x for x in sp["pengeluaran"] if not x["kurang"]), key=lambda x: -x["andil"])
    dn = sum(x["andil"] for x in urut if x["k"] != "ekspor")
    f["domestik_andil"] = (idn(dn) + " pp", "andil permintaan domestik (konsumsi rumah tangga, investasi, konsumsi pemerintah) terhadap pertumbuhan PDB", [r"permintaan domestik", ANDIL])
    if mesin:
        f["mesin_tumbuh"] = (mesin, "pertumbuhan investasi mesin dan perlengkapan, yoy; bagian dari investasi (PMTB)", [r"mesin", TUMBUH])
    hubungan = [
        "DIAGNOSIS, dasar judul dan tesis; ungkapkan dengan kalimat sendiri: " + diagnosis(dn, neto, m["g"], sp["pdb"], kel["investasi"]["g"], mesin),
        "Urutan andil komponen pengeluaran, terbesar ke terkecil: " + ", ".join(x["l"] for x in urut) + ".",
        "Manufaktur tumbuh " + ("lebih lambat" if m["g"] < sp["pdb"] else "lebih cepat") + " daripada PDB.",
        "Ekspor neto " + ("menahan" if neto < 0 else "menopang") + " pertumbuhan PDB; impor tumbuh "
        + ("lebih cepat" if kel["impor"]["g"] > kel["ekspor"]["g"] else "lebih lambat") + " daripada ekspor.",
        "Lapangan usaha menurut andil, terbesar ke terkecil: "
        + ", ".join(x["l"] for x in sorted(sp["lapangan_usaha"], key=lambda x: -x["andil"])) + ".",
    ]
    teks = "\n".join(f"{{{k}}} = {v[0]} ({v[1]})" for k, v in f.items()) + "\n" + "\n".join("- " + h for h in hubungan)
    return f, teks


def diagnosis(domestik: float, neto: float, manufaktur: float, pdb: float, investasi: float, mesin: str | None) -> str:
    """Arah kesimpulan ditentukan data, bukan model; model membangun argumennya."""
    d = ["sumber pertumbuhan adalah " + ("permintaan domestik" if domestik > neto else "ekspor neto")
         + (", sedangkan ekspor neto menjadi pengurang" if neto < 0 else "")]
    d.append("manufaktur tumbuh " + ("di bawah" if manufaktur < pdb else "di atas") + " PDB")
    if mesin:
        g = float(mesin.strip("%").replace("−", "-").replace(",", "."))
        d.append("investasi mesin tumbuh " + ("jauh di bawah" if g < investasi / 2 else "di bawah" if g < investasi else "di atas") + " investasi keseluruhan")
        if manufaktur < pdb and g < investasi:
            d.append("persoalannya adalah apakah kapasitas produksi dalam negeri mampu mengikuti permintaan")
    return "; ".join(d) + "."


def investasi_mesin(P: dict) -> str | None:
    """Pertumbuhan investasi mesin dari agenda strategi portal, hanya bila periodenya sama dengan PDB."""
    for x in P.get("strategi_pendek", []):
        if x.get("id") == "mesin" and x.get("ket", "").startswith("pertumbuhan investasi mesin, " + P["sumber_pertumbuhan"]["periode"]) \
                and re.fullmatch(r"−?\d+,\d+%", x.get("v", "")):
            return x["v"]
    return None


def periksa(hasil, fakta: dict) -> list[str]:
    """Daftar masalah pada naskah berpenanda; kosong berarti lolos."""
    if not isinstance(hasil, dict) or not all(isinstance(hasil.get(k), str) and hasil[k].strip() for k in ("judul", "paragraf")):
        return ["keluaran harus objek JSON dengan judul dan paragraf berupa teks"]
    j, p = hasil["judul"].strip(), hasil["paragraf"].strip()
    masalah = []
    if len(j.split()) > 13:
        masalah.append(f"judul {len(j.split())} kata, paling banyak 13")
    if not 50 <= len(p.split()) <= 90:
        masalah.append(f"paragraf {len(p.split())} kata, harus 50–90")
    kata = [k for k in j.split()[1:] if len(k) > 4]
    if len(kata) > 2 and sum(k[0].isupper() for k in kata) > len(kata) / 2:
        masalah.append("judul memakai huruf kapital hanya di awal dan pada nama diri")
    if PENANDA.search(j):
        masalah.append("judul tidak memuat penanda")
    asing = sorted(set(PENANDA.findall(p)) - set(fakta))
    if asing:
        masalah.append("penanda tidak dikenal: " + ", ".join(asing))
    dipakai = PENANDA.findall(p)
    if len([k for k in dipakai if k != "periode"]) > MAKS_ANGKA:
        masalah.append(f"terlalu banyak angka; paling banyak {MAKS_ANGKA}, pilih yang membuktikan pesan utama")
    ganda = sorted({k.split("_")[0] for k in dipakai if k.endswith("_tumbuh")} & {k.split("_")[0] for k in dipakai if k.endswith("_andil")})
    if ganda or len(dipakai) != len(set(dipakai)):
        masalah.append("satu objek cukup satu angka, sekali saja: " + ", ".join(ganda or sorted({k for k in dipakai if dipakai.count(k) > 1})))
    sisa = PENANDA.sub("", j + " " + p)
    if re.search(r"\d", sisa):
        masalah.append("ada angka yang ditulis sendiri (" + ", ".join(re.findall(r"\S*\d\S*", sisa)[:6]) + "); ganti dengan penanda dalam kurung kurawal, misalnya {pdb}")
    if re.search(r"[{}<>*_#]", sisa):
        masalah.append("ada tanda baca format atau kurung kurawal yang tersisa")
    if "{periode}" not in p or "{pdb}" not in p:
        masalah.append("paragraf wajib memuat {periode} dan {pdb}")
    if PENANDA.search(re.split(r"(?<=[.!?])\s+", p)[0]):
        masalah.append("kalimat pertama adalah tesis tanpa angka")
    if GENERIK.search(sisa):
        masalah.append(f"ganti ungkapan '{GENERIK.search(sisa).group(0)}'")
    if PERUBAHAN.search(sisa):
        masalah.append(f"FAKTA hanya satu triwulan; hapus kata '{PERUBAHAN.search(sisa).group(0)}'")
    for kalimat in re.split(r"(?<=[.!?])\s+", p):
        for k in PENANDA.findall(kalimat):
            for pola in fakta.get(k, ("", "", []))[2]:
                if not re.search(pola, kalimat, re.I):
                    masalah.append(f"kalimat dengan {{{k}}} harus menyebut {fakta[k][1]}")
                    break
    if re.search(r"\}\s*(pp|%|persen|poin)", p):
        masalah.append("satuan sudah termasuk dalam penanda; jangan ditulis lagi")
    return masalah


def isi(teks: str, fakta: dict) -> str:
    return PENANDA.sub(lambda m: fakta[m.group(1)][0], teks.strip())


def pesan_sistem() -> str:
    return (SINI / "gaya.md").read_text(encoding="utf-8") + """
Keluaran
Balas HANYA objek JSON {"judul": "...", "paragraf": "..."}.
- judul: paling banyak 13 kata, tanpa angka, tanpa titik di akhir.
- paragraf: 5 kalimat, 65–85 kata; kalimat pertama tanpa penanda.
- Jangan pernah menulis angka. Tulis penanda dari FAKTA persis, termasuk kurung kurawalnya; program menggantinya dengan nilai dan satuan. Jangan menambah %, persen, atau pp sesudah penanda.
- Paragraf wajib memuat {periode} dan {pdb}, serta dua atau tiga angka lain yang paling membuktikan tesis.
- Kalimat yang memuat penanda harus menyebut objek dan ukurannya (tumbuh atau andil).
- Satu objek cukup dibuktikan dengan satu ukuran; jangan menulis pertumbuhan dan andil komponen yang sama sekaligus.
"""


def main() -> None:
    berkas = next((a for a in sys.argv[1:] if not a.startswith("--")), None)
    if not berkas:
        raise SystemExit(__doc__)
    P = baca_portal(Path(berkas))
    sp = P["sumber_pertumbuhan"]
    fakta, teks = susun_fakta(sp, investasi_mesin(P))
    if "--fakta" in sys.argv:
        print(kunci(sp) + "\n" + teks)
        return
    sidik = hashlib.sha256((VERSI + pesan_sistem() + teks).encode("utf-8")).hexdigest()[:16]
    lama = json.loads(KELUAR.read_text(encoding="utf-8")) if KELUAR.exists() else {}
    uji = "--uji" in sys.argv
    if lama.get("sidik") == sidik and not uji:
        print("Data tidak berubah; narasi lama tetap dipakai.")
        return

    from src.narasi_ai import PenulisNarasi  # pemilihan model dan panggilan API milik DAILYBRIEF
    penulis = PenulisNarasi(os.environ.get("OPENAI_API_KEY"))
    if not penulis.kunci:
        raise SystemExit("OPENAI_API_KEY tidak tersedia.")
    dasar = [{"role": "system", "content": pesan_sistem()}, {"role": "user", "content": "FAKTA\n" + teks}]
    galat = "tidak ada model yang dapat dipakai"
    penulis.c = {**penulis.c, "model": MODEL}
    for model in penulis._pilih_model()[:1 if uji else None]:
        pesan = list(dasar)
        for ke in range(1, PERCOBAAN + 1):
            try:
                hasil = penulis._panggil(model, pesan)
            except Exception as e:  # noqa: BLE001 - jaringan, kuota, atau model; coba lagi lalu model berikutnya
                galat = f"{type(e).__name__}: {str(e)[:200]}"
                print(f"{model} percobaan {ke}: {galat}")
                continue
            masalah = periksa(hasil, fakta)
            print(f"{model} percobaan {ke}: " + ("; ".join(masalah) or "lolos"))
            if uji:
                print("  " + str(hasil.get("judul")) + "\n  " + str(hasil.get("paragraf")) if isinstance(hasil, dict) else hasil)
                continue
            if not masalah:
                KELUAR.write_text(json.dumps({
                    "sidik": sidik, "kunci": kunci(sp), "model": model,
                    "dibuat": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%MZ"),
                    "judul": isi(hasil["judul"], fakta), "paragraf": isi(hasil["paragraf"], fakta),
                    "naskah": {"judul": hasil["judul"], "paragraf": hasil["paragraf"]},
                }, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
                return
            galat = "; ".join(masalah)
            pesan = dasar + [{"role": "assistant", "content": json.dumps(hasil, ensure_ascii=False)},
                             {"role": "user", "content": f"Perbaiki: {galat}."}]
    if uji:
        return
    raise SystemExit(f"Narasi baru tidak lolos pemeriksaan; portal memakai kalimat bawaannya. Terakhir: {galat}")


if __name__ == "__main__":
    main()
