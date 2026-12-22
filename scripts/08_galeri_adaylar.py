"""
AŞAMA 8a - Galeri için ürün adaylarını seçme
=============================================

NE YAPAR?
    ABO'nun 360° çekimli ürünlerinden, dokulu model çıkma olasılığı yüksek olanları seçer ve
    ilk karelerinin kolajını outputs/aday_kolaj.png olarak kaydeder. Liste
    outputs/galeri/adaylar.json dosyasına yazılır; üretimi scripts/09_galeri_uret.py yapar.

NASIL SEÇİYOR?
    1. Ad süzgeci: beyaz, siyah, cam, metal, ayna ve parlak ürünler elenir. MVS bu yüzeylerde
       eşleşecek doku bulamaz (bkz. docs/SUNUM_NOTLARI.md bölüm 18).
    2. Her adayın yalnızca ilk karesi indirilir ve beyaz zemin maskesiyle ürün ayrılır.
       Ölçütler (yalnızca ürün piksellerinde):
         doku      = maske içindeki SIFT sayısı / 1000 piksel
         beyaz     = en küçük kanalı > 225 olan piksel oranı
         koyu      = en büyük kanalı < 40 olan piksel oranı
         doluluk   = maske alanı / maskenin sınır kutusu alanı (ince bacaklı ürünlerde düşük)
       puan = doku x (1 - beyaz - koyu). Doluluğu 0,45'in altındakiler ve ürünün karenin
       %8'inden azını kapladığı kareler elenir.
    3. Aynı ürünün renk seçenekleri (adın virgülden önceki kısmı aynı) tek sayılır.

Kullanım:
    python scripts/08_galeri_adaylar.py            # tablo + seçim + kolaj
    python scripts/08_galeri_adaylar.py --list     # yalnızca kategori tablosu
"""
import argparse
import collections
import importlib.util
import json
import pathlib
import re
import sys
from concurrent.futures import ThreadPoolExecutor

import cv2
import numpy as np

KOK = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(KOK))
from src.preprocessing import beyaz_zemin_maskesi  # noqa: E402

_t = importlib.util.spec_from_file_location("abo", KOK / "scripts/00_download_abo.py")
abo = importlib.util.module_from_spec(_t)
_t.loader.exec_module(abo)

GALERI = KOK / "outputs/galeri"
ON_KARE = KOK / "data/abo/_ilk_kareler"
ISTENEN = {  # kullanıcının sorduğu kategoriler: görünen ad -> product_type deseni
    "ayakkabı": r"SHOE|BOOT|SANDAL|SNEAKER|SLIPPER|FOOTWEAR",
    "çanta": r"HANDBAG|BACKPACK|LUGGAGE|PURSE|WALLET|TOTE|CARRYING_CASE_OR_BAG",
    "vazo": r"^VASE$",
    "şişe": r"BOTTLE|FLASK|DECANTER|JUG",
    "bilgisayar": r"^COMPUTER$|LAPTOP|NOTEBOOK_COMPUTER|TABLET_COMPUTER",
    "telefon": r"CELLULAR_PHONE$|SMARTPHONE|^PHONE$",
}
# Seçilen kategoriler ve her birinden alınacak yeni ürün sayısı. Saksı ve vazoda galeride
# zaten olan ürünler (terrazzo, beton saksı, beyaz vazo) ayrıca eklenir.
KATEGORI = {"PLANTER": 3, "VASE": 4, "PILLOW": 6, "OTTOMAN": 5, "LAMP": 5, "STORAGE_BOX": 3,
            "STOOL_SEATING": 3}
# Kolaja bakılarak elle elenenler (ölçütün yakalamadığı durumlar).
ELLE_ELENEN = {
    "27e2e74f": "galerideki terrazzo saksının küçük boyu",
    "1a44faa1": "sırlı, parlak yüzey",
    "3929f829": "yatak: beyaz çarşaf",
    "0c9f242a": "ince, düz duvar rafı",
    "0b3ab21e": "koyu, parlak deri",
    "01b9fd3e": "siyah ince bacaklar",
}
HAZIR = ["cc4b362e", "fb7790b9", "c07a3bcf"]
YASAK = re.compile(r"\b(white|black|glass|clear|mirror\w*|chrome|metal\w*|gold|silver|brass|gloss\w*|"
                   r"acrylic|lucite|wire|ivory|cream|crystal|lacquer\w*|mercury|nickel|ebony|onyx)\b", re.I)
EN_AZ_DOLULUK, EN_AZ_ALAN = 0.45, 0.08


def kategori_tablosu(urunler: dict) -> str:
    sayim = collections.Counter(u["product_type"] for u in urunler.values())
    satir = ["| Sorulan kategori | ABO product_type | Ürün |", "|---|---|---:|"]
    for ad, desen in ISTENEN.items():
        bulunan = [(t, n) for t, n in sayim.most_common() if re.search(desen, t)]
        satir.append(f"| {ad} | {', '.join(t for t, _ in bulunan) or '—'} | {sum(n for _, n in bulunan)} |")
    satir += ["", "| En kalabalık 10 kategori | Ürün |", "|---|---:|"]
    satir += [f"| {t} | {n} |" for t, n in sayim.most_common(10)]
    return "\n".join(satir)


def olc(yol: pathlib.Path) -> dict | None:
    bgr = cv2.imdecode(np.fromfile(yol, np.uint8), cv2.IMREAD_COLOR)
    maske = beyaz_zemin_maskesi(bgr) if bgr is not None else None
    if maske is None or (maske > 0).mean() < EN_AZ_ALAN:
        return None
    ic = maske > 0
    x, y, w, h = cv2.boundingRect(maske)
    gri = cv2.cvtColor(bgr, cv2.COLOR_BGR2GRAY)
    nokta = cv2.SIFT_create().detect(gri, maske)
    p = bgr[ic]
    beyaz, koyu = float((p.min(1) > 225).mean()), float((p.max(1) < 40).mean())
    doku = 1000 * len(nokta) / ic.sum()
    return {"doku": round(doku, 2), "beyaz": round(beyaz, 3), "koyu": round(koyu, 3),
            "doluluk": round(float(ic.sum() / (w * h)), 3), "puan": round(doku * max(0.0, 1 - beyaz - koyu), 2)}


def kolaj(secim: list[dict], yol: pathlib.Path) -> None:
    hucre, sutun = 150, 8
    satir = -(-len(secim) // sutun)
    tuval = np.full((satir * (hucre + 34), sutun * hucre, 3), 255, np.uint8)
    for i, s in enumerate(secim):
        r = cv2.imdecode(np.fromfile(s["ilk_kare"], np.uint8), cv2.IMREAD_COLOR)
        o = hucre / max(r.shape[:2])
        r = cv2.resize(r, (int(r.shape[1] * o), int(r.shape[0] * o)), interpolation=cv2.INTER_AREA)
        y0, x0 = (i // sutun) * (hucre + 34), (i % sutun) * hucre
        tuval[y0:y0 + r.shape[0], x0 + (hucre - r.shape[1]) // 2:][:, :r.shape[1]] = r
        for j, metin in enumerate((s["product_type"][:18], s["spin_id"] + (" *" if s["hazir"] else ""))):
            cv2.putText(tuval, metin, (x0 + 4, y0 + hucre + 13 + 14 * j), cv2.FONT_HERSHEY_SIMPLEX, 0.38,
                        (40, 40, 40), 1, cv2.LINE_AA)
    yol.parent.mkdir(parents=True, exist_ok=True)
    cv2.imencode(".png", tuval)[1].tofile(yol)


def main() -> None:
    sys.stdout.reconfigure(encoding="utf-8")
    ap = argparse.ArgumentParser(description="Galeri adaylarını seç")
    ap.add_argument("--list", action="store_true")
    ap.add_argument("--per-category", type=int, default=40, help="kategori başına ölçülen aday")
    a = ap.parse_args()
    spinler = abo.spinleri_oku()
    urunler = {k: v for k, v in abo.urunleri_oku().items() if len(spinler.get(k, [])) == 72}
    tablo = kategori_tablosu(urunler)
    print(tablo)
    if a.list:
        return

    adaylar = []
    for tip in KATEGORI:
        gorulen = set()
        for sid, u in sorted(urunler.items()):
            kok_ad = u["item_name"].split(",")[0].lower()
            if u["product_type"] != tip or sid in HAZIR or sid in ELLE_ELENEN or YASAK.search(u["item_name"]) or kok_ad in gorulen:
                continue
            gorulen.add(kok_ad)
            adaylar.append({"spin_id": sid, **u, "ilk_kare": str(ON_KARE / f"{sid}.jpg"),
                            "url": f"{abo.TABAN}/spins/original/{spinler[sid][0]['path']}"})
            if sum(x["product_type"] == tip for x in adaylar) >= a.per_category:
                break
    with ThreadPoolExecutor(abo.ESZAMANLI) as havuz:
        list(havuz.map(lambda x: abo.indir(x["url"], pathlib.Path(x["ilk_kare"])), adaylar))
    for x in adaylar:
        x["olcum"] = olc(pathlib.Path(x["ilk_kare"]))

    secim = []
    for sid in HAZIR:
        u = urunler[sid]
        yol = next((KOK / "data/abo").glob(f"*_{sid}/00.jpg"))
        secim.append({"spin_id": sid, **u, "ilk_kare": str(yol), "hazir": True, "olcum": olc(yol)})
    for tip, n in KATEGORI.items():
        uygun = [x for x in adaylar if x["product_type"] == tip and x["olcum"]
                 and x["olcum"]["doluluk"] >= EN_AZ_DOLULUK]
        uygun.sort(key=lambda x: -x["olcum"]["puan"])
        secim += [{**x, "hazir": False} for x in uygun[:n]]
        print(f"{tip}: {sum(x['product_type'] == tip for x in adaylar)} aday ölçüldü, "
              f"{len(uygun)} uygun, {min(n, len(uygun))} seçildi")
    GALERI.mkdir(parents=True, exist_ok=True)
    (GALERI / "adaylar.json").write_text(json.dumps(secim, ensure_ascii=False, indent=1), encoding="utf-8")
    (GALERI / "kategori_tablosu.md").write_text(tablo + "\n", encoding="utf-8")
    kolaj(secim, KOK / "outputs/aday_kolaj.png")
    print(f"{len(secim)} ürün seçildi (* = galeride zaten olan). Kolaj: outputs/aday_kolaj.png")
    for s in secim:
        print(f"  {s['product_type']:<14} {s['spin_id']} puan {s['olcum']['puan'] if s['olcum'] else '-':>6} | "
              f"{s['item_name'][:70]}")


if __name__ == "__main__":
    main()
