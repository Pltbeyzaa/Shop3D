"""
AŞAMA 1 - ABO (Amazon Berkeley Objects) veri indirme betiği
============================================================

NE YAPAR?
    1. spins.csv.gz dosyasını indirir. Bu tablo, döner tablada çekilmiş her ürünün
       (spin_id) 72 karesinin açısını (azimuth) ve dosya yolunu tutar.
    2. abo-listings.tar dosyasını indirir. Burada ürünlerin adı ve tipi bulunur.
       Arşiv diske AÇILMAZ; içindeki JSON satırları doğrudan okunur.
    3. spin_id'si olan ürünleri tipe göre sayar ve tablo olarak gösterir.
    4. Seçilen ürünlerin görüntülerini tek tek (paralel) indirir.

NEDEN 40 GB'LIK ARŞİVİ İNDİRMİYORUZ?
    Bize 3-5 ürün yeter. S3 üzerindeki her görüntünün kendi adresi olduğundan
    yalnızca gereken birkaç yüz dosyayı almak mümkündür.

DÖNER TABLA GEOMETRİSİ
    Kamera sabit, ürün R_z(theta) ile dönüyor olsun. Ürün üzerindeki X noktası:
        x ~ K (R_c R_z(theta) X + t_c)
    Bu ifade, ürünü sabit tutup kamerayı R = R_c R_z(theta), t = t_c pozuna
    koymakla AYNIDIR. Arka planda özellik noktası yoksa SfM iki durumu ayırt
    edemez ve "ürünün etrafında dönen kamera" çözümünü bulur.

KULLANIM
    python scripts/00_download_abo.py --list            # yalnızca tip tablosu
    python scripts/00_download_abo.py --show SHOES      # bir tipteki ürünleri listele
    python scripts/00_download_abo.py                   # varsayılan ürünleri indir
    python scripts/00_download_abo.py --spins ID1 ID2   # belirli ürünleri indir

Kaynak: Amazon Berkeley Objects, Amazon.com (CC BY 4.0)
"""
import argparse
import collections
import csv
import gzip
import json
import pathlib
import re
import sys
import tarfile
import time
import urllib.error
import urllib.request
from concurrent.futures import ThreadPoolExecutor

KOK = pathlib.Path(__file__).resolve().parent.parent
ABO = KOK / "data" / "abo"
META = ABO / "_metadata"
TABAN = "https://amazon-berkeley-objects.s3.amazonaws.com"
ESZAMANLI, DENEME = 4, 3   # yavaş bağlantıda 16 eşzamanlı istek zaman aşımı üretti
AYAKKABI = re.compile(r"SHOE|BOOT|SANDAL|SNEAKER|SLIPPER|FOOTWEAR")
YEDEK = re.compile(r"HANDBAG|BACKPACK|LUGGAGE|WATCH|VASE|PLANTER|LAMP")

# 360° alt kümesinde ayakkabı YOK, el çantası yalnızca 2 adet. Bu yüzden bir çanta ve
# sabit geometrili küçük ürünler (saksı, vazo) seçildi. Ölçüt: ilk karedeki SIFT sayısı ve
# görünürde tekrarsız doku. Sonradan ölçüldü ki saksıların dokusu da çevresel olarak tekrar
# ediyor (terrazzo: ~80 derecede bir); bkz. docs/SUNUM_NOTLARI.md, Sınırlılıklar.
VARSAYILAN_URUNLER: list[str] = [
    "cc4b362e",  # terrazzo saksı + ahşap ayak: benekli doku
    "3ac49adb",  # taş saksı: renk geçişli, ince çapraz doku
    "fb7790b9",  # beton saksı: el boyaması desen
    "61200078",  # siyah laptop çantası: öncelikli kategori, koyu kumaş
    "c07a3bcf",  # beyaz vazo: SINIRLILIK örneği (tek renkli yüzey)
]


def indir(url: str, hedef: pathlib.Path) -> pathlib.Path:
    """Dosyayı indirir. Yarım dosya kalmaması için önce .part adıyla yazar."""
    if hedef.exists() and hedef.stat().st_size > 0:
        return hedef
    hedef.parent.mkdir(parents=True, exist_ok=True)
    gecici = hedef.with_name(hedef.name + ".part")
    istek = urllib.request.Request(url, headers={"User-Agent": "python-urllib"})
    for deneme in range(1, DENEME + 1):
        try:
            with urllib.request.urlopen(istek, timeout=60) as cevap, open(gecici, "wb") as f:
                while parca := cevap.read(1 << 20):
                    f.write(parca)
            break
        except Exception as hata:
            kalici = isinstance(hata, urllib.error.HTTPError) and hata.code in (403, 404)
            if kalici or deneme == DENEME:  # 403/404 tekrar denemekle düzelmez
                raise RuntimeError(f"İndirme hatası ({deneme}. deneme): {url}\n"
                                   f"  {type(hata).__name__}: {hata}") from hata
            time.sleep(2 * deneme)
    gecici.replace(hedef)
    return hedef


def spinleri_oku() -> dict[str, list[dict]]:
    """spin_id -> azimuth'a göre sıralı kare listesi."""
    yol = indir(f"{TABAN}/spins/metadata/spins.csv.gz", META / "spins.csv.gz")
    spinler = collections.defaultdict(list)
    with gzip.open(yol, "rt", encoding="utf-8") as f:
        for satir in csv.DictReader(f):
            spinler[satir["spin_id"]].append(satir)
    for kareler in spinler.values():
        kareler.sort(key=lambda s: int(s["azimuth"]))
    return spinler


def urunleri_oku() -> dict[str, dict]:
    """spin_id -> {product_type, item_name}. Aynı ürünün tekrar ilanları birleşir."""
    onbellek = META / "spin_urunleri.json"
    if onbellek.exists():
        return json.loads(onbellek.read_text(encoding="utf-8"))
    yol = indir(f"{TABAN}/archives/abo-listings.tar", META / "abo-listings.tar")
    urunler = {}
    with tarfile.open(yol) as tar:
        for uye in tar:
            if not re.search(r"listings_\w+\.json\.gz$", uye.name):
                continue
            with gzip.open(tar.extractfile(uye), "rt", encoding="utf-8") as f:
                for satir in f:
                    ilan = json.loads(satir)
                    if not ilan.get("spin_id"):
                        continue
                    adlar = ilan.get("item_name") or [{"value": "?"}]
                    ad = next((a["value"] for a in adlar
                               if a.get("language_tag", "").startswith("en")), adlar[0]["value"])
                    tip = (ilan.get("product_type") or [{"value": "BILINMIYOR"}])[0]["value"]
                    urunler.setdefault(ilan["spin_id"], {"product_type": tip, "item_name": ad})
    onbellek.write_text(json.dumps(urunler, ensure_ascii=False), encoding="utf-8")
    return urunler


def tablo_yaz(urunler: dict[str, dict], ilk: int = 25) -> None:
    sayim = collections.Counter(u["product_type"] for u in urunler.values())
    print(f"\n360° görüntüsü olan ürün: {len(urunler)}, farklı tip: {len(sayim)}")
    print(f"{'ürün tipi':<36}{'adet':>6}")
    for tip, n in sayim.most_common(ilk):
        print(f"{tip:<36}{n:>6}")
    for baslik, desen in (("Ayakkabı tipleri", AYAKKABI), ("Yedek kategoriler", YEDEK)):
        bulunan = [(t, n) for t, n in sayim.most_common() if desen.search(t)]
        print(f"\n{baslik}: " + (", ".join(f"{t}={n}" for t, n in bulunan) or "YOK"))


def urun_indir(spin_id: str, kareler: list[dict], urun: dict) -> None:
    klasor = ABO / f"{urun['product_type'].lower()}_{spin_id}"
    isler = [(f"{TABAN}/spins/original/{k['path']}",
              klasor / f"{int(k['azimuth']):02d}{pathlib.PurePosixPath(k['path']).suffix}")
             for k in kareler]
    indir(*isler[0])  # önce tek dosya: adres biçimi yanlışsa burada hemen durur
    with ThreadPoolExecutor(ESZAMANLI) as havuz:
        list(havuz.map(lambda i: indir(*i), isler[1:]))
    bilgi = {"spin_id": spin_id, **urun, "goruntu_sayisi": len(isler),
             "kaynak": "Data: Amazon Berkeley Objects, Amazon.com (CC BY 4.0)"}
    (klasor / "info.json").write_text(json.dumps(bilgi, ensure_ascii=False, indent=2),
                                      encoding="utf-8")
    print(f"  {klasor.name}: {len(isler)} görüntü | {urun['item_name'][:70]}")


def main() -> None:
    sys.stdout.reconfigure(encoding="utf-8")
    ap = argparse.ArgumentParser(description="ABO 360° ürün görüntüsü indirici")
    ap.add_argument("--list", action="store_true", help="yalnızca tip tablosunu göster")
    ap.add_argument("--show", metavar="TIP", help="bu tipteki ürünleri listele")
    ap.add_argument("--spins", nargs="+", default=VARSAYILAN_URUNLER, help="indirilecek spin_id'ler")
    a = ap.parse_args()

    with ThreadPoolExecutor(2) as havuz:
        s, u = havuz.submit(spinleri_oku), havuz.submit(urunleri_oku)
        spinler, urunler = s.result(), u.result()
    urunler = {k: v for k, v in urunler.items() if k in spinler}
    if a.show:
        for sid, u in urunler.items():
            if u["product_type"] == a.show:
                print(sid, len(spinler[sid]), f"{spinler[sid][0]['width']}x{spinler[sid][0]['height']}",
                      spinler[sid][0]["path"], u["item_name"][:90], sep=" | ")
        return
    tablo_yaz(urunler)
    if a.list:
        return
    print("\nİndiriliyor:")
    for sid in a.spins:
        if sid not in urunler:
            sys.exit(f"HATA: {sid} metadata içinde yok")
        urun_indir(sid, spinler[sid], urunler[sid])


if __name__ == "__main__":
    main()
