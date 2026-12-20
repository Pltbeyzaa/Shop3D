"""
AŞAMA 2 TESTİ - SIFT ve ORB karşılaştırması (iki görüntü)
=========================================================
İki görüntüde SIFT ve ORB ile nokta bulur, eşleştirir, RANSAC ile doğrular; sayıları tablo,
eşleşmeleri görsel olarak outputs/ altına yazar. "Inlier oranı", oran testinden geçen
eşleşmelerin ne kadarının epipolar geometriye uyduğudur.

Kullanım:
    python scripts/02_features_demo.py
    python scripts/02_features_demo.py --images a.jpg b.jpg --name deneme
"""
import argparse
import pathlib
import sys
import time

KOK = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(KOK))

import pandas as pd  # noqa: E402

from src import features, preprocessing as pre  # noqa: E402

ORNEK = KOK / "data/sample/SceauxCastle/images"


def main() -> None:
    sys.stdout.reconfigure(encoding="utf-8")
    ap = argparse.ArgumentParser(description="SIFT / ORB karşılaştırması")
    ap.add_argument("--images", nargs=2, default=[ORNEK / "100_7100.JPG", ORNEK / "100_7101.JPG"])
    ap.add_argument("--name", default="sceaux", help="çıktı dosyalarının ön eki")
    a = ap.parse_args()

    g1, g2 = (pre.yukle(p) for p in a.images)
    satirlar = []
    for yontem in ("sift", "orb"):
        t0 = time.perf_counter()
        o1, o2 = features.cikar(g1, yontem), features.cikar(g2, yontem)
        t1 = time.perf_counter()
        m = features.eslestir(o1, o2)
        t2 = time.perf_counter()
        p1, p2 = o1.xy[m[:, 0]], o2.xy[m[:, 1]]
        _, ok = features.geometrik_dogrula(p1, p2)
        satirlar.append({"yöntem": yontem.upper(), "nokta 1": len(o1.xy), "nokta 2": len(o2.xy),
                         "eşleşme": len(m), "inlier": int(ok.sum()),
                         "inlier oranı": round(float(ok.mean()) if len(m) else 0.0, 3),
                         "çıkarım (s)": round(t1 - t0, 3), "eşleştirme (s)": round(t2 - t1, 3)})
        baslik = f"{yontem.upper()}: {len(m)} eslesme, {ok.sum()} inlier (yesil), {(~ok).sum()} elenen (kirmizi)"
        yol = pre.goruntu_yaz(KOK / f"outputs/02_{a.name}_{yontem}_eslesme.jpg",
                              features.eslesme_ciz(g1, g2, p1, p2, ok, baslik))
        print("yazıldı:", yol.relative_to(KOK))
    tablo = pd.DataFrame(satirlar)
    tablo.to_csv(KOK / f"outputs/02_{a.name}_tablo.csv", index=False, encoding="utf-8-sig")
    print(tablo.to_markdown(index=False))


if __name__ == "__main__":
    main()
