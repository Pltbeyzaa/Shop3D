"""
AŞAMA 10c - Ayakkabılar: GSO taramasından render -> SfM -> dokulu model -> doğruluk
==================================================================================

NE YAPAR?
    ABO'da ayakkabı yok. Google Scanned Objects'ten (CC BY 4.0, Google Research) 6 dokulu ayakkabı
    taraması için:
        1. Blender ile 36 sentetik görüntü + gerçek kamera pozları (scripts/10_gso_render.py)
        2. Bildiğimiz hat: COLMAP SfM -> kalite kapısı -> OpenMVS dokulu model (galeri ile aynı)
        3. Kapı: kameraların en az %90'ı yerleşmiş VE gerçek pozlara göre açı hatası < 1°
        4. Ek ölçüm: bizim mesh ile taranmış mesh arasındaki yüzey uzaklığı (src/dogruluk.py)
    Geçenler galeride "Ayakkabı" kategorisinde, "Sentetik görüntü" etiketiyle görünür.

ÖNEMLİ AYRIM
    Görüntüler gerçek fotoğraf değildir: ışık tekdüze, bulanıklık, gürültü ve yansıma yok, kamera
    pozları kusursuz bir yörüngede. Bu yüzden bu sonuçlar ABO fotoğraflarıyla aynı tabloda
    karşılaştırılmaz. Kazancımız: gerçek geometri bilindiği için yüzey doğruluğu ölçülebilir.

KESİLİRSE?
    Durum outputs/galeri/ayakkabi_durum.json'a yazılır; yeniden çalıştırınca bitenler atlanır,
    render edilmiş kareler yeniden render edilmez.

Kullanım:
    python scripts/11_gso_uret.py --bekle      # galeri kuyruğu bitene kadar bekle, sonra başla
    python scripts/11_gso_uret.py --tablo      # yalnızca tabloyu yenile
"""
import argparse
import importlib.util
import json
import pathlib
import shutil
import subprocess
import sys
import tempfile
import time
import traceback

import cv2
import numpy as np

KOK = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(KOK))
from src import dogruluk, kayit, mvs_openmvs, preprocessing as pre, sfm_colmap  # noqa: E402

t = importlib.util.spec_from_file_location("galeri", KOK / "scripts/09_galeri_uret.py")
galeri = importlib.util.module_from_spec(t)
t.loader.exec_module(galeri)

BLENDER = KOK / "tools/blender-5.3.1-windows-x64/blender.exe"
GSO, RENDER = KOK / "data/gso", KOK / "data/gso_render"
GALERI, KAYITLI = KOK / "outputs/galeri", KOK / "outputs/kayitli"
DURUM = GALERI / "ayakkabi_durum.json"
EN_AZ_KAMERA, EN_COK_ACI = 0.9, 1.0
EN_COK_YUZ, EN_COK_MB = 120_000, 5.0
BOYUT, KARE = 1024, 36

# GSO adı -> (kısa ad, tür, görünen ad)
AYAKKABILAR = {
    "Cascadia_8_Color_AquariusHibscsBearingSeaBlk_Size_50": ("cascadia8", "Spor ayakkabı", "Brooks Cascadia 8 koşu ayakkabısı"),
    "Ghost_6_Color_MdngtDenmPomBrtePnkSlvBlk_Size_50": ("ghost6", "Spor ayakkabı", "Brooks Ghost 6 koşu ayakkabısı"),
    "Mens_Billfish_Ultra_Lite_Boat_Shoe_in_Dark_Brown_Blue_c6zDZTtRJr6": ("billfish", "Kayık ayakkabısı", "Sperry Billfish kayık ayakkabısı"),
    "NAPA_VALLEY_NAVAJO_SANDAL": ("navajo", "Sandalet", "Jack Rogers Navajo sandalet"),
    "Timberland_Mens_Earthkeepers_Newmarket_6Inch_Cupsole_Boot": ("newmarket", "Bot", "Timberland Newmarket bot"),
    "Womens_Hikerfish_Boot_in_Black_Leopard_ridcCWsv8rW": ("hikerfish", "Bot", "Sperry Hikerfish leopar desenli bot"),
}


def durum_oku() -> dict:
    return json.loads(DURUM.read_text(encoding="utf-8")) if DURUM.exists() else {"urunler": {}}


def durum_yaz(d: dict) -> None:
    d["guncelleme"] = galeri.simdi()
    gecici = DURUM.with_suffix(".tmp")
    gecici.write_text(json.dumps(d, ensure_ascii=False, indent=1), encoding="utf-8")
    gecici.replace(DURUM)
    tablo_yaz(d)


def tablo_yaz(d: dict) -> None:
    s = ["| Ayakkabı | Tür | Durum | Kamera | Açı hatası (°) | Render (s) | SfM (s) | MVS (s) | Üçgen | GLB (MB) "
         "| Doğruluk ort / %90 (% köşegen) | Tamlık ort / %90 (% köşegen) | Neden |",
         "|---|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---|"]
    for ad, u in d["urunler"].items():
        f = lambda k, b="{:.2f}": b.format(u[k]) if u.get(k) is not None else ""  # noqa: E731
        y = u.get("yuzey") or {}
        dg = f"{y['dogruluk_ort_yuzde']:.2f} / {y['dogruluk_p90_yuzde']:.2f}" if y else ""
        tm = f"{y['tamlik_ort_yuzde']:.2f} / {y['tamlik_p90_yuzde']:.2f}" if y else ""
        s.append(f"| {u.get('gorunen', ad)} | {u.get('tur', '')} | {u['durum']} | {u.get('kamera', '')} | {f('aci')} | "
                 f"{f('render_s', '{:.0f}')} | {f('sfm_s', '{:.0f}')} | {f('mvs_s', '{:.0f}')} | {u.get('yuz', '')} | "
                 f"{f('glb_mb', '{:.1f}')} | {dg} | {tm} | {u.get('neden', '')} |")
    (GALERI / "ayakkabi_sonuclar.md").write_text(
        f"# Ayakkabılar (sentetik görüntü, GSO taramasından render)\n\nGüncelleme: {d.get('guncelleme', '')}.\n\n"
        "Kapı: kameraların en az %90'ı ve gerçek pozlara göre açı hatası < 1°. Doğruluk: bizim yüzeyden gerçek "
        "taramaya uzaklık; tamlık: gerçek taramadan bizim yüzeye uzaklık. İkisi de ürünün sınır kutusu köşegenine "
        "oranla (%). Ölçüm tabanı (aynı yüzeyi iki kez örnekleme) yaklaşık %0,2'dir.\n\n"
        + "\n".join(s) + "\n", encoding="utf-8")


def render_et(gso_ad: str, log) -> pathlib.Path:
    hedef = RENDER / gso_ad
    poz = hedef / "pozlar.json"
    if poz.exists() and len(json.loads(poz.read_text(encoding="utf-8"))["kareler"]) == KARE:
        return hedef
    shutil.rmtree(hedef, ignore_errors=True)
    komut = [str(BLENDER), "-b", "--factory-startup", "--python-exit-code", "1", "-P",
             str(KOK / "scripts/10_gso_render.py"), "--", "--model", str(GSO / gso_ad), "--cikti", str(hedef),
             "--boyut", str(BOYUT), "--azimut", str(KARE // 2)]
    with open(GALERI / "ayakkabi_blender.log", "a", encoding="utf-8") as g:
        sonuc = subprocess.run(komut, stdout=g, stderr=subprocess.STDOUT, timeout=3600,
                               creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
    if sonuc.returncode != 0 or not poz.exists():
        raise RuntimeError(f"Blender render başarısız (kod {sonuc.returncode}); ayakkabi_blender.log")
    return hedef


def isle(gso_ad: str, u: dict, d: dict, log) -> None:
    import trimesh

    kisa, tur, gorunen = AYAKKABILAR[gso_ad]
    kok_ad = f"shoe_{kisa}_36"

    def asama(ad: str, ileti: str) -> None:
        u.update(durum=ad, baslangic=u.get("baslangic") or galeri.simdi())
        durum_yaz(d)
        log(f"{kisa}: {ileti}")

    asama("render", "render ediliyor")
    t0 = time.perf_counter()
    klasor = render_et(gso_ad, log)
    u["render_s"] = u.get("render_s") or time.perf_counter() - t0
    pozlar = json.loads((klasor / "pozlar.json").read_text(encoding="utf-8"))
    gercek_R = {k["ad"]: np.array(k["R"]) for k in pozlar["kareler"]}
    gercek_C = {k["ad"]: np.array(k["C"]) for k in pozlar["kareler"]}

    asama("sfm", "kameralar hesaplanıyor")
    goruntuler = pre.klasorden_yukle(klasor, 1, maks_kenar=BOYUT)
    with tempfile.TemporaryDirectory(prefix="shop3d_", ignore_cleanup_errors=True) as calisma:
        t0 = time.perf_counter()
        # iki halka: sıralı eşleştirme halkalar arasını bağlamaz, bütün çiftler eşleştirilir
        rec = sfm_colmap.rekonstrukte_et(goruntuler, calisma=calisma, sirali=False)
        aci, oran = dogruluk.poz_hatasi(rec.pozlar, gercek_R), len(rec.pozlar) / rec.n_goruntu
        u.update(sfm_s=time.perf_counter() - t0, aci=aci, kamera=f"{len(rec.pozlar)}/{rec.n_goruntu}",
                 f_px=rec.f_px, f_gercek=pozlar["K"][0][0] * min(1.0, BOYUT / pozlar["boyut"]))
        if oran < EN_AZ_KAMERA or aci >= EN_COK_ACI:
            neden = []
            if oran < EN_AZ_KAMERA:
                neden.append(f"kameraların %{100 * oran:.0f}'i yerleşti (en az %90)")
            if aci >= EN_COK_ACI:
                neden.append(f"açı hatası {aci:.1f}° (sınır 1°)")
            u.update(durum="kaldi", neden="; ".join(neden), bitis=galeri.simdi())
            return
        asama("mvs", "dokulu model üretiliyor")
        glb = KAYITLI / f"{kok_ad}.glb"
        sonuc = mvs_openmvs.olustur(calisma, glb.with_suffix(".tmp.glb"), lambda m: None,
                                    en_cok_yuz=EN_COK_YUZ, en_cok_mb=EN_COK_MB)
        asama("olcum", "yüzey doğruluğu ölçülüyor")
        # ham doku modeli SfM koordinatlarındadır (GLB ise ortalanmış ve ölçeklenmiş)
        bizim = trimesh.load(pathlib.Path(calisma) / "mvs/dokulu.glb", force="mesh", process=False)
        gercek = trimesh.load(pozlar["mesh"], force="mesh", process=False)
        ortak = list(rec.pozlar)
        Cb = np.array([-R.T @ t for R, t in (rec.pozlar[a] for a in ortak)])
        yuzey = dogruluk.yuzey_dogrulugu(bizim, gercek, Cb, np.array([gercek_C[a] for a in ortak]))
    glb.with_suffix(".tmp.glb").replace(glb)
    ozet = sonuc.ozet()
    (KAYITLI / f"{kok_ad}_mvs.json").write_text(json.dumps(ozet, indent=2), encoding="utf-8")
    kayit.kaydet(KAYITLI / f"{kok_ad}.npz", rec, f"{gorunen} ({rec.n_goruntu} görüntü)", aci,
                 {"kategori": "SHOE", "tur": tur, "sentetik": True, "gso_model": gso_ad,
                  "kaynak": "Google Scanned Objects (CC BY 4.0, Google Research)", "yuzey": yuzey})
    fotolar = GALERI / f"{kok_ad}_fotolar"
    shutil.rmtree(fotolar, ignore_errors=True)
    fotolar.mkdir(parents=True)
    for i, ad in enumerate(("00.jpg", "05.jpg", "09.jpg", "23.jpg")):   # yan, ön-yan, arka, üstten
        r = cv2.imdecode(np.fromfile(klasor / ad, np.uint8), cv2.IMREAD_COLOR)
        o = 360 / max(r.shape[:2])
        cv2.imencode(".jpg", cv2.resize(r, None, fx=o, fy=o, interpolation=cv2.INTER_AREA),
                     [cv2.IMWRITE_JPEG_QUALITY, 85])[1].tofile(fotolar / f"{i}.jpg")
    tur_k = galeri.kucuk_resim(glb, GALERI / f"{kok_ad}.png", klasor / "00.jpg")
    u.update(durum="gecti", mvs_s=ozet["toplam_s"], yuz=sonuc.sayilar["yuz"], glb_mb=sonuc.sayilar["glb_bayt"] / 1e6,
             yuzey=yuzey, kucuk_resim=tur_k, bitis=galeri.simdi(), neden="")


def galeri_bitti() -> bool:
    d = galeri.durum_oku()
    return bool(d["urunler"]) and all(u["durum"] in ("gecti", "kaldi", "hata") for u in d["urunler"].values())


def main() -> None:
    sys.stdout.reconfigure(encoding="utf-8")
    ap = argparse.ArgumentParser(description="GSO ayakkabıları")
    ap.add_argument("--bekle", action="store_true", help="galeri kuyruğu bitene kadar bekle")
    ap.add_argument("--tablo", action="store_true")
    ap.add_argument("--tekrar", action="store_true", help="hata olanları yeniden dene")
    a = ap.parse_args()
    d = durum_oku()
    if a.tablo:
        return tablo_yaz(d)
    gunluk = open(GALERI / "uretim.log", "a", encoding="utf-8")

    def log(m: str) -> None:
        satir = f"[{galeri.simdi()}] ayakkabı {m}"
        print(satir, flush=True)
        gunluk.write(satir + "\n")
        gunluk.flush()

    if a.bekle and not galeri_bitti():
        log("galeri kuyruğunun bitmesi bekleniyor")
        while not galeri_bitti():
            time.sleep(60)
    for gso_ad, (kisa, tur, gorunen) in AYAKKABILAR.items():
        d["urunler"].setdefault(gso_ad, {"durum": "bekliyor"}).update(tur=tur, gorunen=gorunen, kisa=kisa)
    durum_yaz(d)
    bitti = {"gecti", "kaldi"} | (set() if a.tekrar else {"hata"})
    for gso_ad in AYAKKABILAR:
        u = d["urunler"][gso_ad]
        if u["durum"] in bitti:
            continue
        u.update(baslangic=None, neden="")
        t0 = time.perf_counter()
        try:
            isle(gso_ad, u, d, log)
        except Exception as hata:
            u.update(durum="hata", neden=f"{type(hata).__name__}: {str(hata).splitlines()[0][:150]}",
                     bitis=galeri.simdi())
            log(traceback.format_exc())
        u["toplam_s"] = time.perf_counter() - t0
        durum_yaz(d)
        log(f"{u['kisa']}: {u['durum']} ({u['toplam_s']:.0f} s) {u.get('neden', '')}")
    log("kuyruk bitti")


if __name__ == "__main__":
    main()
