"""
AŞAMA 8b - Galeri modellerini kuyrukla üretme (arka planda, kaldığı yerden devam eder)
====================================================================================

NE YAPAR?
    outputs/galeri/adaylar.json'daki ürünleri sırayla işler:
        36 kare indir -> COLMAP SfM -> kalite kapısı -> OpenMVS dokulu model -> küçük resim
    Kalite kapısı: kameraların en az %90'ı yerleşmiş VE gerçek dönüş açılarına göre hata < 1°.
    Geçen ürün outputs/kayitli/<tip>_<spin>_36.{npz,glb,_mvs.json} olarak kaydedilir; küçük resim
    outputs/galeri/<tip>_<spin>_36.png, örnek fotoğraflar outputs/galeri/<tip>_<spin>_36_fotolar/.

KESİLİRSE?
    Her ürünün durumu outputs/galeri/durum.json'a hemen yazılır. Yeniden çalıştırınca "gecti",
    "kaldi" ve "hata" olanlar atlanır, yarıda kalan ürün baştan işlenir. --tekrar hata
    olanları yeniden dener. Özet tablo: outputs/galeri/sonuclar.md.

GLB sınırı: 5 MB, en çok 120 bin üçgen, doku 2048 px (gerekirse JPEG kalitesi düşer).

Kullanım:
    python scripts/09_galeri_uret.py                 # kuyruğu işle
    python scripts/09_galeri_uret.py --tablo         # yalnızca sonuclar.md'yi yenile
"""
import argparse
import base64
import datetime
import importlib.util
import json
import pathlib
import sys
import tempfile
import time
import traceback
from concurrent.futures import ThreadPoolExecutor

import cv2
import numpy as np

KOK = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(KOK))
from src import kayit, mvs_openmvs, preprocessing as pre, sfm_colmap  # noqa: E402


def _yukle(ad: str, dosya: str):
    t = importlib.util.spec_from_file_location(ad, KOK / "scripts" / dosya)
    m = importlib.util.module_from_spec(t)
    t.loader.exec_module(m)
    return m


abo = _yukle("abo", "00_download_abo.py")
betik04 = _yukle("rek", "04_reconstruct.py")

GALERI, KAYITLI = KOK / "outputs/galeri", KOK / "outputs/kayitli"
DURUM = GALERI / "durum.json"
EN_AZ_KAMERA, EN_COK_ACI = 0.9, 1.0
EN_COK_YUZ, EN_COK_MB = 120_000, 5.0
IS_PARCACIGI = 8          # 12 çekirdeğin 8'i: arayüz geliştirme ve testlere yer kalsın
TERCUME = {"bekliyor": "bekliyor", "indiriliyor": "kareler indiriliyor", "sfm": "kameralar hesaplanıyor",
           "mvs": "dokulu model üretiliyor"}


def simdi() -> str:
    return datetime.datetime.now().isoformat(timespec="seconds")


def durum_oku() -> dict:
    return json.loads(DURUM.read_text(encoding="utf-8")) if DURUM.exists() else {"urunler": {}}


def durum_yaz(d: dict) -> None:
    d["guncelleme"] = simdi()
    gecici = DURUM.with_suffix(".tmp")
    gecici.write_text(json.dumps(d, ensure_ascii=False, indent=1), encoding="utf-8")
    gecici.replace(DURUM)  # yarım yazılmış dosya kalmaz
    tablo_yaz(d)


def tablo_yaz(d: dict) -> None:
    satir = ["| Ürün | Kategori | Durum | Kamera | Açı hatası (°) | SfM (s) | MVS (s) | Üçgen | GLB (MB) | Neden |",
             "|---|---|---|---:|---:|---:|---:|---:|---:|---|"]
    for sid, u in d["urunler"].items():
        f = lambda k, b="{:.2f}": b.format(u[k]) if u.get(k) is not None else ""  # noqa: E731
        satir.append(f"| {u.get('ad', '')[:45]} ({sid}) | {u.get('kategori', '')} | {u['durum']} | {u.get('kamera', '')} | "
                     f"{f('aci')} | {f('sfm_s', '{:.0f}')} | {f('mvs_s', '{:.0f}')} | {u.get('yuz', '')} | "
                     f"{f('glb_mb', '{:.1f}')} | {u.get('neden', '')} |")
    sayim = {k: sum(u["durum"] == k for u in d["urunler"].values()) for k in ("gecti", "kaldi", "hata")}
    (GALERI / "sonuclar.md").write_text(
        f"# Galeri üretimi\n\nGüncelleme: {d.get('guncelleme', '')}. Geçti {sayim['gecti']}, kaldı {sayim['kaldi']}, "
        f"hata {sayim['hata']}, toplam {len(d['urunler'])}.\n\nKapı: kameraların en az %90'ı ve açı hatası < 1°.\n\n"
        + "\n".join(satir) + "\n", encoding="utf-8")


def kareleri_hazirla(aday: dict) -> tuple[pathlib.Path, int]:
    """Ürün klasörü ve adım. 72 kare zaten varsa her ikincisi kullanılır; yoksa yalnızca
    çift açılı 36 kare indirilir (00, 02, ..., 70: dosya adı açı sırasıdır, 5° x ad)."""
    klasor = KOK / "data/abo" / f"{aday['product_type'].lower()}_{aday['spin_id']}"
    mevcut = sorted(klasor.glob("[0-9][0-9].jpg")) if klasor.exists() else []
    if len(mevcut) == 72:
        return klasor, 2
    kareler = abo.spinleri_oku()[aday["spin_id"]]
    isler = [(f"{abo.TABAN}/spins/original/{k['path']}", klasor / f"{int(k['azimuth']):02d}.jpg")
             for k in kareler if int(k["azimuth"]) % 2 == 0]
    with ThreadPoolExecutor(abo.ESZAMANLI) as havuz:   # 4 eşzamanlı, dosya başına 3 deneme (abo.indir)
        list(havuz.map(lambda i: abo.indir(*i), isler))
    (klasor / "info.json").write_text(json.dumps(
        {"spin_id": aday["spin_id"], "product_type": aday["product_type"], "item_name": aday["item_name"],
         "goruntu_sayisi": len(isler), "kaynak": "Data: Amazon Berkeley Objects, Amazon.com (CC BY 4.0)"},
        ensure_ascii=False, indent=2), encoding="utf-8")
    return klasor, 1


def kucuk_resim(glb: pathlib.Path, png: pathlib.Path, ilk_kare: pathlib.Path) -> str:
    """GLB'yi tarayıcıda (internetsiz <model-viewer>) çizip saydam PNG yapar. Tarayıcı yoksa ilk kare."""
    try:
        from playwright.sync_api import sync_playwright
        js = (KOK / "assets/model-viewer.min.js").read_text(encoding="utf-8")
        veri = base64.b64encode(glb.read_bytes()).decode()
        html = (f"<!doctype html><meta charset=utf-8><body style='margin:0;background:transparent'>"
                f"<model-viewer style='width:480px;height:480px' camera-orbit='30deg 70deg auto' "
                f"interaction-prompt=none shadow-intensity=1 environment-image=neutral></model-viewer>"
                f"<script type=module>{js}</script><script>const m=document.querySelector('model-viewer');"
                f"m.src='data:model/gltf-binary;base64,{veri}'</script>")
        with tempfile.TemporaryDirectory() as d, sync_playwright() as p:
            sayfa = pathlib.Path(d) / "k.html"
            sayfa.write_text(html, encoding="utf-8")
            tarayici = p.chromium.launch(channel="chrome")
            try:
                s = tarayici.new_page(viewport={"width": 480, "height": 480})
                s.route("**/*", lambda r: r.continue_() if r.request.url.startswith(("file:", "data:", "blob:"))
                        else r.abort())
                s.goto(sayfa.as_uri())
                s.wait_for_function("document.querySelector('model-viewer').loaded", timeout=60000)
                s.wait_for_timeout(1500)
                s.screenshot(path=str(png), omit_background=True)
            finally:
                tarayici.close()
        return "model"
    except Exception:  # tarayıcı yoksa ya da çizim başarısızsa galeri yine çalışsın
        r = cv2.imdecode(np.fromfile(ilk_kare, np.uint8), cv2.IMREAD_COLOR)
        cv2.imencode(".png", cv2.resize(r, (480, int(480 * r.shape[0] / r.shape[1]))))[1].tofile(png)
        return "fotoğraf"


def fotograflari_kaydet(klasor: pathlib.Path, hedef: pathlib.Path) -> None:
    """Model sayfası için 0°, 90°, 180°, 270° karelerinden küçük kopyalar (depoda veri olmadan da görünsün)."""
    hedef.mkdir(parents=True, exist_ok=True)
    for i, aci in enumerate((0, 18, 36, 54)):  # kare adı = açı / 5
        r = cv2.imdecode(np.fromfile(klasor / f"{aci:02d}.jpg", np.uint8), cv2.IMREAD_COLOR)
        o = 360 / max(r.shape[:2])
        cv2.imencode(".jpg", cv2.resize(r, None, fx=o, fy=o, interpolation=cv2.INTER_AREA),
                     [cv2.IMWRITE_JPEG_QUALITY, 85])[1].tofile(hedef / f"{i}.jpg")


def isle(aday: dict, u: dict, d: dict, log) -> None:
    sid, kok_ad = aday["spin_id"], f"{aday['product_type'].lower()}_{aday['spin_id']}_36"

    def asama(ad: str) -> None:
        u.update(durum=ad, baslangic=u.get("baslangic") or simdi())
        durum_yaz(d)
        log(f"{sid}: {TERCUME[ad]}")

    asama("indiriliyor")
    klasor, adim = kareleri_hazirla(aday)
    asama("sfm")
    goruntuler = pre.klasorden_yukle(klasor, adim, maks_kenar=1200)
    with tempfile.TemporaryDirectory(prefix="shop3d_", ignore_cleanup_errors=True) as calisma:
        t0 = time.perf_counter()
        rec = sfm_colmap.rekonstrukte_et(goruntuler, calisma=calisma, sirali=True, is_parcacigi=IS_PARCACIGI)
        aci, oran = betik04.aci_hatasi(rec), len(rec.pozlar) / rec.n_goruntu
        u.update(sfm_s=time.perf_counter() - t0, aci=aci, kamera=f"{len(rec.pozlar)}/{rec.n_goruntu}",
                 nokta=len(rec.noktalar))
        if oran < EN_AZ_KAMERA or aci >= EN_COK_ACI:
            neden = []
            if oran < EN_AZ_KAMERA:
                neden.append(f"kameraların %{100 * oran:.0f}'i yerleşti (en az %90)")
            if aci >= EN_COK_ACI:
                neden.append(f"açı hatası {aci:.1f}° (sınır 1°)")
            u.update(durum="kaldi", neden="; ".join(neden), bitis=simdi())
            return
        asama("mvs")
        glb = KAYITLI / f"{kok_ad}.glb"
        sonuc = mvs_openmvs.olustur(calisma, glb.with_suffix(".tmp.glb"), lambda m: None,
                                    is_parcacigi=IS_PARCACIGI, en_cok_yuz=EN_COK_YUZ, en_cok_mb=EN_COK_MB)
    # Önceki doğrulanmış kayıt yalnızca yeni model kapıyı geçip GLB'si yazıldıktan sonra değişir.
    glb.with_suffix(".tmp.glb").replace(glb)
    (KAYITLI / f"{kok_ad}_mvs.json").write_text(json.dumps(sonuc.ozet(), indent=2), encoding="utf-8")
    kayit.kaydet(KAYITLI / f"{kok_ad}.npz", rec, f"{aday['item_name'][:60]} ({rec.n_goruntu} görüntü)", aci,
                 {"kategori": aday["product_type"], "spin_id": sid})
    fotograflari_kaydet(klasor, GALERI / f"{kok_ad}_fotolar")
    tur = kucuk_resim(glb, GALERI / f"{kok_ad}.png", klasor / "00.jpg")
    u.update(durum="gecti", mvs_s=sonuc.ozet()["toplam_s"], yuz=sonuc.sayilar["yuz"],
             glb_mb=sonuc.sayilar["glb_bayt"] / 1e6, kucuk_resim=tur, bitis=simdi(), neden="")


def main() -> None:
    sys.stdout.reconfigure(encoding="utf-8")
    ap = argparse.ArgumentParser(description="Galeri modellerini üret")
    ap.add_argument("--tablo", action="store_true")
    ap.add_argument("--tekrar", action="store_true", help="hata olanları yeniden dene")
    a = ap.parse_args()
    d = durum_oku()
    if a.tablo:
        return tablo_yaz(d)
    adaylar = json.loads((GALERI / "adaylar.json").read_text(encoding="utf-8"))
    for x in adaylar:
        d["urunler"].setdefault(x["spin_id"], {"durum": "bekliyor", "ad": x["item_name"],
                                               "kategori": x["product_type"]})
    durum_yaz(d)
    gunluk = open(GALERI / "uretim.log", "a", encoding="utf-8")

    def log(m: str) -> None:
        satir = f"[{simdi()}] {m}"
        print(satir, flush=True)
        gunluk.write(satir + "\n")
        gunluk.flush()

    bitti = {"gecti", "kaldi"} | (set() if a.tekrar else {"hata"})
    for aday in adaylar:
        u = d["urunler"][aday["spin_id"]]
        if u["durum"] in bitti:
            continue
        u.update(baslangic=None, neden="")
        t0 = time.perf_counter()
        try:
            isle(aday, u, d, log)
        except Exception as hata:  # bir ürünün hatası kuyruğu durdurmasın
            u.update(durum="hata", neden=f"{type(hata).__name__}: {str(hata).splitlines()[0][:150]}", bitis=simdi())
            log(traceback.format_exc())
        u["toplam_s"] = time.perf_counter() - t0
        durum_yaz(d)
        log(f"{aday['spin_id']}: {u['durum']} ({u['toplam_s']:.0f} s) {u.get('neden', '')}")
    log("kuyruk bitti")


if __name__ == "__main__":
    main()
