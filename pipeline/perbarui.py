"""Pembaruan otomatis DAILYBRIEF (dijalankan terjadwal oleh GitHub Actions; bisa juga manual).

Alur satu kali jalan:
  1. PERIKSA  — tarik katalog /country (sidik rilis per seri) dan harga pasar; bandingkan dengan sidik terbitan lalu.
  2. TARIK    — seri yang sidiknya berubah (rilis baru/revisi) ditarik ulang seluruh riwayatnya; seri lain dari cache.
                Hari sapuan penuh (config/jadwal.yaml): semua seri ditarik ulang untuk menangkap revisi lama.
  3. VALIDASI — kelengkapan, satuan, periode, konsistensi, pasar (pipeline/validasi.py).
  4. OLAH     — bangun DAILYBRIEF, infografis, dashboard rinci ke folder sementara.
  5. TERBIT   — hanya bila validasi lolos: ganti isi site/ secara utuh, simpan data/terbit/.
  6. ULANG    — gangguan sumber dicoba ulang (jeda di jadwal.yaml); kegagalan yang tersisa dicatat.
  7. CADANGAN — bila gagal: site/ lama dipertahankan; status.json memicu banner keterlambatan di halaman.

Tiga waktu dibedakan di status.json:
  waktu_pemeriksaan_terakhir  — kapan sumber terakhir diperiksa (apa pun hasilnya)
  waktu_pembaruan_berhasil    — kapan hasil baru terakhir diterbitkan
  periode_data_terbaru        — periode referensi data yang tampil (hanya berubah bila data terbit berubah)
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import shutil
import sys
import tempfile
import time
import traceback
from datetime import datetime, timezone
from pathlib import Path

import pandas as pd
import yaml

AKAR = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(AKAR))

from pipeline.validasi import bandingkan, periksa  # noqa: E402
from src import konfigurasi as K  # noqa: E402
from src.kualitas import label_periode  # noqa: E402

TERBIT = AKAR / "data" / "terbit"
SITE = AKAR / "site"
STATUS_F = SITE / "status.json"
RIWAYAT_MAKS = 60
BULAN = ["Jan", "Feb", "Mar", "Apr", "Mei", "Jun", "Jul", "Agu", "Sep", "Okt", "Nov", "Des"]


class GagalSumber(RuntimeError):
    pass


def utc_now() -> datetime:
    return datetime.now(timezone.utc).replace(microsecond=0)


def iso(t: datetime | None) -> str | None:
    return t.isoformat() if t else None


def sidik_editorial() -> str:
    """Perubahan bahasa harus terbit meskipun observasi sumber tetap sama."""
    akar = Path(__file__).resolve().parents[1]
    h = hashlib.sha256()
    for nama in ("config/gaya_narasi.md", "config/narasi.yaml", "src/narasi_ai.py",
                 "src/narasi_editorial.py", "src/signalbrief.py", "src/dailybrief.py",
                 "src/rilis_harian.py", "src/sumber.py", "pipeline/perbarui.py"):
        h.update(nama.encode())
        h.update((akar / nama).read_bytes())
    return h.hexdigest()[:20]


def jadwal() -> dict:
    with open(K.CONFIG / "jadwal.yaml", encoding="utf-8") as f:
        return yaml.safe_load(f)


def baca_status() -> dict:
    for f in [STATUS_F, AKAR / "state" / "status.json"]:
        if f.exists():
            try:
                return json.loads(f.read_text(encoding="utf-8"))
            except Exception:
                pass
    return {"riwayat": [], "kegagalan_terbuka": [], "gagal_beruntun": 0}


def tulis_status(st: dict) -> None:
    st["riwayat"] = st.get("riwayat", [])[-RIWAYAT_MAKS:]
    teks = json.dumps(st, ensure_ascii=False, indent=1, default=str)
    SITE.mkdir(exist_ok=True)
    STATUS_F.write_text(teks, encoding="utf-8")
    (AKAR / "state").mkdir(exist_ok=True)
    (AKAR / "state" / "status.json").write_text(teks, encoding="utf-8")
    (SITE / "status.html").write_text(halaman_status(st), encoding="utf-8")


# ------------------------------------------------------------------ penyimpanan terbitan
def baca_terbit():
    def rd(n, **kw):
        f = TERBIT / n
        try:
            return pd.read_csv(f, **kw) if f.exists() else None
        except (pd.errors.EmptyDataError, ValueError):
            return None
    obs = rd("obs.csv.gz", parse_dates=["periode"])
    meta = rd("meta.csv")
    sidik = rd("katalog_sidik.csv", dtype=str)
    return obs, meta, sidik


def baca_rilis() -> dict:
    f = AKAR / "state" / "rilis_harian.json"
    if f.exists():
        try:
            return json.loads(f.read_text(encoding="utf-8"))
        except (ValueError, OSError):
            pass
    return {}


def simpan_terbit(D: dict, sidik: pd.DataFrame) -> None:
    TERBIT.mkdir(parents=True, exist_ok=True)
    D["obs"].sort_values(["negara_id", "indikator_id", "periode"]).to_csv(
        TERBIT / "obs.csv.gz", index=False, compression={"method": "gzip", "mtime": 0})  # deterministik: tanpa commit sia-sia
    D["meta"].to_csv(TERBIT / "meta.csv", index=False)
    if isinstance(D.get("pasar"), pd.DataFrame):
        D["pasar"].to_csv(TERBIT / "pasar.csv", index=False)
    if isinstance(D.get("pasar_hist"), pd.DataFrame) and len(D["pasar_hist"]):
        D["pasar_hist"].to_csv(TERBIT / "pasar_hist.csv.gz", index=False, compression={"method": "gzip", "mtime": 0})
    sidik.to_csv(TERBIT / "katalog_sidik.csv", index=False)


def sidik_katalog(katalog: pd.DataFrame) -> pd.DataFrame:
    kol = ["negara_id", "Category", "LatestValueDate", "LatestValue", "PreviousValueDate", "PreviousValue"]
    if katalog is None or katalog.empty:
        return pd.DataFrame(columns=kol)
    k = katalog.reindex(columns=kol).astype(str)
    return k.drop_duplicates(["negara_id", "Category"])


def sidik_data(D: dict) -> str:
    h = hashlib.sha256()
    o = D["obs"][["negara_id", "indikator_id", "periode", "nilai"]].sort_values(["negara_id", "indikator_id", "periode"])
    o = o.assign(nilai=o["nilai"].astype(float).round(6))
    h.update(pd.util.hash_pandas_object(o, index=False).values.tobytes())
    p = D.get("pasar")
    if isinstance(p, pd.DataFrame) and not p.empty:
        h.update(pd.util.hash_pandas_object(p[["simbol", "last"]].astype(str), index=False).values.tobytes())
    return h.hexdigest()[:16]


# ------------------------------------------------------------------ penarikan dengan deteksi rilis & ulang
def tarik(kunci: str | None, demo: bool, sapuan_penuh: bool, sidik_lama: pd.DataFrame | None, catatan: dict) -> dict:
    from src.sumber import muat_demo, muat_te
    if demo:
        D = muat_demo(seed=int(os.environ.get("DEMO_SEED", "7")))
        D["katalog"] = pd.DataFrame()
        catatan["sidik_berubah"] = []
        return D
    peta_kat = {k_.lower(): i for k_, i in zip(K.indikator()["te_kategori"], K.indikator()["id"])}

    def pemeriksa(katalog: pd.DataFrame) -> set:
        if sapuan_penuh:
            catatan["alasan_tarik"] = "sapuan revisi penuh terjadwal"
            return set(K.indikator()["id"])
        baru = sidik_katalog(katalog)
        if sidik_lama is None or sidik_lama.empty:
            catatan["alasan_tarik"] = "belum ada sidik terbitan (jalan pertama)"
            return set(K.indikator()["id"])
        g = baru.merge(sidik_lama, on=["negara_id", "Category"], how="left", suffixes=("", "_lama"), indicator=True)
        cols = ["LatestValueDate", "LatestValue", "PreviousValueDate", "PreviousValue"]
        beda = g[(g["_merge"] == "left_only") | (g[cols].values != g[[c + "_lama" for c in cols]].values).any(axis=1)]
        beda = beda[beda["Category"].str.lower().isin(peta_kat)]
        catatan["sidik_berubah"] = [
            {"negara_id": r.negara_id, "indikator": r.Category,
             "jenis": ("rilis baru" if r.LatestValueDate != getattr(r, "LatestValueDate_lama") else "revisi/nilai berubah"),
             "periode": r.LatestValueDate[:10]} for r in beda.itertuples()]
        catatan["alasan_tarik"] = f"{len(beda)} seri berubah sidiknya"
        return {peta_kat[c.lower()] for c in beda["Category"]}

    D = muat_te(kunci, ttl_historis_jam=24 * 60, ttl_katalog_jam=0, pemeriksa=pemeriksa)
    gagal = [s for s in D["status"] if s["status"] == "gagal" and not s["komponen"].startswith("Kalender")]
    katalog_gagal = sum(1 for s in gagal if s["komponen"].startswith("Katalog"))
    pasar_gagal = sum(1 for s in gagal if s["komponen"].startswith("Pasar"))
    if D["obs"].empty or katalog_gagal >= len(K.negara()) // 2 or pasar_gagal >= 3:
        raise GagalSumber("; ".join(f"{s['komponen']}: {s['pesan'][:120]}" for s in gagal[:5]) or "Data kosong dari sumber.")
    catatan["peringatan_sumber"] = [f"{s['komponen']}: {s['pesan'][:160]}" for s in gagal]
    catatan["cache"] = D.get("cache")
    return D


def tarik_dengan_ulang(fn, jeda: list[int], log: list) -> dict:
    for i in range(len(jeda) + 1):
        try:
            return fn()
        except GagalSumber as e:
            log.append(f"percobaan {i + 1} gagal: {e}")
            if i < len(jeda):
                time.sleep(jeda[i])
    raise GagalSumber(" | ".join(log))


# ------------------------------------------------------------------ periode data terbaru & keterlambatan rilis
def periode_terbaru(obs: pd.DataFrame, pasar_per: str | None) -> dict:
    ind = K.indikator().set_index("id")
    hasil = {}
    for iid, g in obs.groupby("indikator_id"):
        if iid not in ind.index:
            continue
        akhir = g.groupby("negara_id")["periode"].max()
        f = g["frekuensi"].mode().iloc[0]
        t = akhir.max()
        lbl = label_periode(t, f)
        for i, en in enumerate(["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"]):
            lbl = lbl.replace(en, BULAN[i])
        hasil[iid] = {"nama": ind.loc[iid, "nama"], "periode": lbl.replace("T", "TW", 1) if f == "Q" else lbl,
                      "periode_iso": t.strftime("%Y-%m-%d"), "negara_pada_periode_ini": int((akhir == t).sum()),
                      "negara_total": int(akhir.size)}
    hasil["_pasar"] = {"nama": "Harga pasar", "periode": pasar_per}
    return hasil


def rilis_terlambat(obs: pd.DataFrame, jd: dict, hari_ini: pd.Timestamp) -> list[dict]:
    jeda = jd["jeda_rilis_hari"]
    out = []
    for (nid, iid), g in obs.groupby(["negara_id", "indikator_id"]):
        f = g["frekuensi"].iloc[-1]
        if f not in ("M", "Q", "A"):
            continue
        akhir = g["periode"].max()
        berikut = akhir + {"M": pd.offsets.MonthEnd(1), "Q": pd.offsets.QuarterEnd(1), "A": pd.offsets.YearEnd(1)}[f]
        jatuh_tempo = berikut + pd.Timedelta(days=jeda.get(f, 60))
        if hari_ini > jatuh_tempo:
            out.append({"negara_id": nid, "indikator_id": iid, "periode_terakhir": akhir.strftime("%Y-%m"),
                        "lewat_hari": int((hari_ini - jatuh_tempo).days)})
    return sorted(out, key=lambda x: -x["lewat_hari"])


# ------------------------------------------------------------------ HTML: pita status + halaman status
def pita_status(repo: str | None) -> str:
    tombol = (f"<a class='sb-btn' href='https://github.com/{repo}/actions/workflows/perbarui.yml' target='_blank' "
              "title='Khusus pengelola: buka halaman GitHub Actions lalu klik Run workflow'>Perbarui Data</a>") if repo else ""
    return """
<style>
#sb{font:11.5px 'JetBrains Mono',Consolas,monospace;background:#0B0F17;color:#94A3B8;border-bottom:1px solid #1E293B;padding:6px 18px;
 display:flex;flex-wrap:wrap;gap:4px 18px;align-items:center}
#sb b{color:#E2E8F0;font-weight:600} #sb a{color:#38BDF8} #sb .sb-btn{margin-left:auto;border:1px solid #334155;border-radius:99px;padding:2px 11px;
 text-decoration:none;color:#CBD5E1;font-size:11px;background:#111827}
#sb-telat{display:none;font:600 12.5px 'Inter','Segoe UI',Arial,sans-serif;padding:8px 18px;border-bottom:1px solid}
#sb-telat.kuning{display:block;background:#2A1E05;color:#FCD34D;border-color:#B45309}
#sb-telat.merah{display:block;background:#2A0E0E;color:#FCA5A5;border-color:#B91C1C}
@media print{#sb .sb-btn{display:none}}
</style>
<div id="sb-telat"></div>
<div id="sb"><span>Pemeriksaan sumber terakhir: <b id="sb-cek">…</b></span>
<span>Pembaruan berhasil terakhir: <b id="sb-ok">…</b></span>
<span>Periode data terbaru: <b id="sb-per">…</b></span>
<a href="status.html">Status &amp; riwayat</a>""" + tombol + """</div>
<script>
(function(){
 function wib(s){if(!s)return'—';var d=new Date(s);if(isNaN(d))return s;
  var b=['Jan','Feb','Mar','Apr','Mei','Jun','Jul','Agu','Sep','Okt','Nov','Des'];
  var w=new Date(d.getTime()+7*3600e3);function p(n){return(n<10?'0':'')+n}
  return w.getUTCDate()+' '+b[w.getUTCMonth()]+' '+w.getUTCFullYear()+' '+p(w.getUTCHours())+':'+p(w.getUTCMinutes())+' WIB';}
 function isi(st){
  document.getElementById('sb-cek').textContent=wib(st.waktu_pemeriksaan_terakhir)+((st.label_hasil||st.hasil_pemeriksaan_terakhir)?' ('+(st.label_hasil||st.hasil_pemeriksaan_terakhir)+')':'');
  document.getElementById('sb-ok').textContent=wib(st.waktu_pembaruan_berhasil);
  var p=st.periode_data_terbaru||{},a=[];
  [['gdp_yoy','PDB'],['cpi_yoy','Inflasi'],['policy','Suku bunga']].forEach(function(x){if(p[x[0]])a.push(x[1]+' '+p[x[0]].periode)});
  if(p._pasar&&p._pasar.periode)a.push('Pasar '+wib(p._pasar.periode));
  document.getElementById('sb-per').textContent=a.join(' · ')||'—';
  var t=document.getElementById('sb-telat');t.className='';t.textContent='';var jam=(Date.now()-new Date(st.waktu_pemeriksaan_terakhir))/3600e3;
  if(st.hasil_pemeriksaan_terakhir&&st.hasil_pemeriksaan_terakhir.indexOf('gagal')===0){
   t.className='merah';t.textContent='Pembaruan gagal sejak '+wib(st.gagal_sejak||st.waktu_pemeriksaan_terakhir)+
   ' — halaman menampilkan hasil valid terakhir ('+wib(st.waktu_pembaruan_berhasil)+'). Penyebab: '+(st.pesan_kegagalan||'lihat halaman status').replace(/\.+$/,'')+'.';}
  else if(jam>(st.batas_terlambat_jam||3)){t.className='kuning';
   t.textContent='Penanda keterlambatan: sumber belum diperiksa selama '+Math.floor(jam)+' jam (jadwal otomatis mungkin tertunda).';}
 }
 if(window.STATUS_TERTANAM)isi(window.STATUS_TERTANAM);
 fetch('status.json?t='+Date.now(),{cache:'no-store'}).then(function(r){return r.json()}).then(isi).catch(function(){});
})();
</script>"""


def sisipkan_pita(html: str, st: dict, repo: str | None) -> str:
    tanam = f"<script>window.STATUS_TERTANAM={json.dumps(st, ensure_ascii=False, default=str)};</script>"
    return html.replace("<body>", "<body>" + tanam + pita_status(repo), 1)


def halaman_status(st: dict) -> str:
    import html as H
    baris = "".join(
        f"<tr class='{'g' if r.get('hasil', '').startswith('gagal') else ''}'><td>{H.escape(str(r.get('waktu', ''))[:16].replace('T', ' '))}</td>"
        f"<td>{H.escape(r.get('pemicu', ''))}</td><td>{H.escape(r.get('label', r.get('hasil', '')))}</td>"
        f"<td>{H.escape(str(r.get('ringkas', '')))}</td><td>{r.get('durasi_detik', '')}</td></tr>"
        for r in reversed(st.get("riwayat", [])))
    per = "".join(f"<tr><td>{H.escape(v.get('nama', k))}</td><td>{H.escape(str(v.get('periode')))}</td>"
                  f"<td>{v.get('negara_pada_periode_ini', '')}/{v.get('negara_total', '')}</td></tr>"
                  for k, v in (st.get("periode_data_terbaru") or {}).items())
    gagal = "".join(f"<li>{H.escape(str(g))}</li>" for g in st.get("kegagalan_terbuka", [])) or "<li>Tidak ada.</li>"
    telat = "".join(f"<li>{H.escape(t['negara_id'])} {H.escape(t['indikator_id'])}: periode terakhir {t['periode_terakhir']}, "
                    f"lewat {t['lewat_hari']} hari dari jeda rilis normal</li>" for t in st.get("rilis_terlambat", [])[:25]) or "<li>Tidak ada.</li>"
    temuan = "".join(f"<li><b>{H.escape(t['level'])}</b> [{H.escape(t['cek'])}] {H.escape(t['pesan'])}</li>"
                     for t in st.get("temuan_validasi_terakhir", [])) or "<li>Tidak ada.</li>"
    narasi = "".join(f"<tr><td>{H.escape(n.get('tab', ''))}</td>"
                     f"<td>{'AI' if n.get('hasil') == 'ai' else 'Asesmen otomatis dari data'}</td>"
                     f"<td>{H.escape(n.get('keterangan', ''))}</td></tr>" for n in st.get("narasi", []))
    return f"""<!DOCTYPE html><html lang="id"><head><meta charset="utf-8"><title>Status pembaruan DAILYBRIEF</title>
<style>body{{font:14px 'Segoe UI',Arial,sans-serif;margin:0;background:#f7f6f2;color:#111827}} main{{max-width:1100px;margin:0 auto;padding:20px}}
h1{{font-family:Georgia,serif}} table{{border-collapse:collapse;width:100%;background:#fff;font-size:13px;margin:8px 0 20px}}
td,th{{border-bottom:1px solid #e2e0d8;padding:6px 8px;text-align:left}} th{{background:#eef1f5}} tr.g td{{background:#fdecea}}
.k{{display:grid;grid-template-columns:repeat(3,1fr);gap:12px}} .k div{{background:#fff;border:1px solid #e2e0d8;padding:12px}}
.k b{{display:block;font-size:18px;margin-top:4px}}</style></head><body><main>
<p><a href="index.html">← DAILYBRIEF</a> · <a href="infografis.html">Infografis</a> · <a href="dashboard.html">Dashboard rinci</a></p>
<h1>Status pembaruan otomatis</h1>
<div class="k"><div>Pemeriksaan sumber terakhir<b>{H.escape(str(st.get('waktu_pemeriksaan_terakhir')))}</b>{H.escape(st.get('label_hasil', ''))}</div>
<div>Pembaruan berhasil terakhir<b>{H.escape(str(st.get('waktu_pembaruan_berhasil')))}</b>{H.escape(st.get('pemicu_terbit', '') or '')}</div>
<div>Gagal berturut-turut<b>{st.get('gagal_beruntun', 0)}</b>{H.escape(st.get('pesan_kegagalan', '') or '')}</div></div>
<p>Waktu dalam UTC (WIB = UTC+7). Jadwal: <code>{H.escape(st.get('jadwal_cron', ''))}</code> UTC melalui GitHub Actions.</p>
<h2>Status narasi per tab</h2><table><tr><th>Tab</th><th>Penulisan</th><th>Keterangan</th></tr>{narasi}</table>
<h2>Periode data terbaru yang tampil</h2><table><tr><th>Indikator</th><th>Periode terbaru</th><th>Negara pada periode itu / total</th></tr>{per}</table>
<h2>Kegagalan yang belum terselesaikan</h2><ul>{gagal}</ul>
<h2>Temuan validasi terakhir</h2><ul>{temuan}</ul>
<h2>Rilis yang terlambat dari jeda normal</h2><ul>{telat}</ul>
<h2>Riwayat jalan</h2><table><tr><th>Waktu (UTC)</th><th>Pemicu</th><th>Hasil</th><th>Ringkasan</th><th>Durasi (dtk)</th></tr>{baris}</table>
</main></body></html>"""


def bangun_ulang_dari_terbit(repo: str | None, st: dict) -> bool:
    """Bila folder site/ kosong (runner baru, cache hilang), susun ulang halaman dari data terbitan terakhir yang valid."""
    obs, meta, _ = baca_terbit()
    if obs is None or (SITE / "index.html").exists():
        return False
    pas = pd.read_csv(TERBIT / "pasar.csv") if (TERBIT / "pasar.csv").exists() else pd.DataFrame()
    ph = (pd.read_csv(TERBIT / "pasar_hist.csv.gz", parse_dates=["tanggal"]) if (TERBIT / "pasar_hist.csv.gz").exists()
          else pd.DataFrame(columns=["simbol", "tanggal", "close"]))
    D = {"obs": obs, "meta": meta if meta is not None else pd.DataFrame(), "kalender": pd.DataFrame(), "pasar": pas,
         "pasar_hist": ph, "status": [], "mode": "te", "label": "Trading Economics API (terbitan valid terakhir)"}
    from src.dailybrief import bangun_dailybrief
    from src.infografis import bangun_infografis
    from src.laporan_html import bangun
    SITE.mkdir(exist_ok=True)
    ringkasan = baca_rilis().get("ringkasan")
    if ringkasan is not None:
        D["rilis_harian"] = ringkasan  # tanggal terbitan lama dipertahankan
    from src.narasi_ai import PenulisNarasi
    penulis = PenulisNarasi(None, AKAR / "state" / "narasi.json")  # hanya narasi tersimpan
    for nama, fn in [("index.html", lambda: bangun_dailybrief(D, penulis=penulis)), ("infografis.html", lambda: bangun_infografis(D)),
                     ("dashboard.html", lambda: bangun(D, plotly_cdn=True))]:
        (SITE / nama).write_text(sisipkan_pita(fn(), st, repo), encoding="utf-8")
    return True


# ------------------------------------------------------------------ jalan utama
def jalankan(demo=False, paksa_sapuan=False, pemicu=None) -> dict:
    jd = jadwal()
    mulai = utc_now()
    pemicu = pemicu or os.environ.get("GITHUB_EVENT_NAME", "manual")
    pemicu = {"schedule": "jadwal otomatis", "workflow_dispatch": "tombol Perbarui Data (pengelola)"}.get(pemicu, pemicu)
    repo = os.environ.get("GITHUB_REPOSITORY")
    st = baca_status()
    st.update({"jadwal_cron": jd["cron_utc"], "batas_terlambat_jam": jd["penanda_terlambat"]["pemeriksaan_jam"]})
    lama_obs, lama_meta, sidik_lama = baca_terbit()
    try:
        if bangun_ulang_dari_terbit(repo, st):
            print("site/ disusun ulang dari data terbitan terakhir yang valid.")
    except Exception as e:  # noqa: BLE001
        print(f"Gagal menyusun ulang site dari terbitan: {e}")
    sapuan = paksa_sapuan or (mulai.weekday() == jd["pemeriksaan"]["sapu_revisi_penuh_hari"]
                              and mulai.hour == jd["pemeriksaan"]["sapu_revisi_jam_utc"])
    catatan, log = {}, []
    entri = {"waktu": iso(mulai), "pemicu": pemicu}

    def selesai(hasil, label, ringkas):
        st.update({"waktu_pemeriksaan_terakhir": iso(mulai), "hasil_pemeriksaan_terakhir": hasil, "label_hasil": label})
        entri.update({"hasil": hasil, "label": label, "ringkas": ringkas,
                      "durasi_detik": int((utc_now() - mulai).total_seconds())})
        st.setdefault("riwayat", []).append(entri)
        if hasil.startswith("gagal"):
            st["gagal_beruntun"] = st.get("gagal_beruntun", 0) + 1
            st.setdefault("gagal_sejak", iso(mulai))
            st["pesan_kegagalan"] = ringkas[:300]
            st["kegagalan_terbuka"] = (st.get("kegagalan_terbuka", []) + [f"{iso(mulai)} — {ringkas[:300]}"])[-20:]
        else:
            st.update({"gagal_beruntun": 0, "gagal_sejak": None, "pesan_kegagalan": None, "kegagalan_terbuka": []})
        tulis_status(st)
        # pita status di halaman lama tetap membaca status.json terbaru (banner keterlambatan)
        return st

    # 1–2. periksa & tarik, dengan percobaan ulang
    try:
        from src.te_client import bersihkan_kunci
        mentah = os.environ.get("TE_API_KEY")
        kunci = bersihkan_kunci(mentah)
        # diagnosis tanpa membuka nilai kunci
        st["diagnosis_kunci"] = ({"ada": bool(kunci), "panjang": len(kunci or ""), "format_kunci_rahasia": ":" in (kunci or ""),
                                  "baris_di_secret": len([b for b in (mentah or "").splitlines() if b.strip()])}
                                 if not demo else None)
        if not demo and not kunci:
            raise GagalSumber("TE_API_KEY tidak tersedia (atur sebagai GitHub Secret).")
        D = tarik_dengan_ulang(lambda: tarik(kunci, demo, sapuan, sidik_lama, catatan),
                               [] if demo else jd["percobaan_ulang"]["jeda_detik"], log)
    except GagalSumber as e:
        return selesai("gagal_sumber", "gagal: sumber tidak dapat diakses", str(e))
    except Exception as e:  # noqa: BLE001
        return selesai("gagal_sumber", "gagal: galat tak terduga", f"{type(e).__name__}: {e} | {traceback.format_exc()[-400:]}")

    # 3. validasi
    temuan = periksa(D, lama_obs, lama_meta, jd)
    st["temuan_validasi_terakhir"] = temuan
    galat = [t for t in temuan if t["level"] == "galat"]
    if galat:
        return selesai("gagal_validasi", "gagal: data tidak lolos pemeriksaan",
                       "; ".join(t["pesan"] for t in galat[:5]))

    revisi, periode_baru = bandingkan(lama_obs, D["obs"])
    from src import rilis_harian
    ringkasan, ledger_rilis = rilis_harian.siapkan(D, lama_obs, baca_rilis(), mulai,
                                                   perubahan=(revisi, periode_baru))
    D["rilis_harian"] = ringkasan
    sidik_rilis = rilis_harian.sidik(ringkasan)
    sidik = sidik_data(D)
    pas = D.get("pasar")
    t_pasar = pd.to_datetime(pas["tanggal"], errors="coerce", utc=True).max() if isinstance(pas, pd.DataFrame) and len(pas) else None
    pasar_per = t_pasar.isoformat() if t_pasar is not None and pd.notna(t_pasar) else None
    sidik_makro = sidik_data({"obs": D["obs"]})

    versi_editorial = sidik_editorial()
    if (sidik == st.get("sidik_data") and versi_editorial == st.get("sidik_editorial")
            and sidik_rilis == st.get("sidik_rilis")
            and (SITE / "index.html").exists()):
        return selesai("berhasil_tanpa_perubahan", "berhasil, tidak ada rilis atau harga baru",
                       "Sumber diperiksa; data identik dengan terbitan terakhir — label periode tidak berubah.")

    # 4. olah ke folder sementara
    from src.dailybrief import bangun_dailybrief
    from src.infografis import bangun_infografis
    from src.laporan_html import bangun
    try:
        tmp = Path(tempfile.mkdtemp(prefix="site_"))
        st_baru = dict(st)
        st_baru.update({"waktu_pemeriksaan_terakhir": iso(mulai), "waktu_pembaruan_berhasil": iso(mulai),
                        "periode_data_terbaru": periode_terbaru(D["obs"], pasar_per),
                        "hasil_pemeriksaan_terakhir": "berhasil_terbit", "label_hasil": "berhasil, diterbitkan",
                        "gagal_beruntun": 0, "gagal_sejak": None, "pesan_kegagalan": None})
        from src.narasi_ai import PenulisNarasi
        penulis = PenulisNarasi(os.environ.get("OPENAI_API_KEY"), AKAR / "state" / "narasi.json")
        halaman = {"index.html": bangun_dailybrief(D, penulis=penulis), "infografis.html": bangun_infografis(D),
                   "dashboard.html": bangun(D, plotly_cdn=True)}
        st_baru["narasi"] = penulis.log
        for nama, isi in halaman.items():
            (tmp / nama).write_text(sisipkan_pita(isi, st_baru, repo), encoding="utf-8")
    except Exception as e:  # noqa: BLE001
        return selesai("gagal_olah", "gagal: pengolahan/visualisasi", f"{type(e).__name__}: {e}")

    # 5. terbit (ganti utuh)
    SITE.mkdir(exist_ok=True)
    for f in tmp.iterdir():
        shutil.copy2(f, SITE / f.name)
    shutil.rmtree(tmp, ignore_errors=True)
    simpan_terbit(D, sidik_katalog(D.get("katalog")))
    penulis.simpan()
    ledger_rilis["ringkasan"] = ringkasan
    (AKAR / "state" / "rilis_harian.json").write_text(
        json.dumps(ledger_rilis, ensure_ascii=False, indent=1), encoding="utf-8")
    st["narasi"] = penulis.log
    if len(revisi):
        (AKAR / "data" / "revisi").mkdir(parents=True, exist_ok=True)
        revisi.assign(terdeteksi=iso(mulai)).to_csv(AKAR / "data" / "revisi" / f"revisi_{mulai:%Y%m%dT%H%M}.csv", index=False)
    ada_makro = sidik_makro != st.get("sidik_makro")
    st.update({"sidik_data": sidik, "sidik_makro": sidik_makro, "sidik_editorial": versi_editorial,
               "sidik_rilis": sidik_rilis,
               "ringkasan_rilis": {"tanggal_wib": ringkasan["hari"], "kalender": ringkasan["cakupan"],
                                    "rilis": len(ringkasan["rilis"]), "terdeteksi": len(ringkasan["deteksi"]),
                                    "revisi": len(ringkasan["revisi"])},
               "waktu_pembaruan_berhasil": iso(mulai),
               "pemicu_terbit": pemicu, "periode_data_terbaru": periode_terbaru(D["obs"], pasar_per),
               "rilis_terlambat": rilis_terlambat(D["obs"], jd, pd.Timestamp(mulai).tz_localize(None)),
               "seri_berubah": catatan.get("sidik_berubah", [])[:50], "revisi_terdeteksi": int(len(revisi)),
               "observasi_baru": int(len(periode_baru)), "peringatan_sumber": catatan.get("peringatan_sumber", [])})
    if ada_makro:
        st["waktu_data_makro_berubah"] = iso(mulai)
    label = ("berhasil, rilis/revisi baru diterbitkan" if ada_makro else "berhasil, harga pasar diperbarui (tanpa rilis makro baru)")
    ringkas = (f"{catatan.get('alasan_tarik', '')}; {len(periode_baru)} observasi baru; {len(revisi)} revisi; "
               f"{len(temuan)} peringatan validasi; cache {catatan.get('cache', {}).get('n_baru', '-')} tarikan baru")
    return selesai("berhasil_terbit", label, ringkas)


def main():
    p = argparse.ArgumentParser(description="Pembaruan otomatis DAILYBRIEF")
    p.add_argument("--demo", action="store_true")
    p.add_argument("--sapuan-penuh", action="store_true", help="tarik ulang semua riwayat (menangkap revisi lama)")
    a = p.parse_args()
    st = jalankan(demo=a.demo, paksa_sapuan=a.sapuan_penuh or os.environ.get("SAPUAN_PENUH") == "true")
    print(json.dumps({k: st.get(k) for k in ["hasil_pemeriksaan_terakhir", "label_hasil", "waktu_pemeriksaan_terakhir",
                                              "waktu_pembaruan_berhasil", "gagal_beruntun"]}, ensure_ascii=False, indent=1))
    gh = os.environ.get("GITHUB_OUTPUT")
    if gh:
        with open(gh, "a", encoding="utf-8") as f:
            f.write(f"hasil={st.get('hasil_pemeriksaan_terakhir')}\n")
            f.write(f"gagal_beruntun={st.get('gagal_beruntun', 0)}\n")


if __name__ == "__main__":
    main()
