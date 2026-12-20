"""
AŞAMA 3 TESTİ - İki görüntüden kamera pozu ve 3B nokta
======================================================
E matrisini, R ve t'yi, inlier oranını ve geri izdüşüm hatasını yazdırır; epipolar doğru
görselini ve üçgenlenmiş PLY dosyasını üretir. Kendi SVD + cheirality çözümümüz
cv2.recoverPose ile karşılaştırılır; iki sonuç aynı olmalıdır.

Kullanım:
    python scripts/03_two_view.py
    python scripts/03_two_view.py --images a.jpg b.jpg --features orb --name deneme
"""
import argparse
import pathlib
import sys

KOK = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(KOK))

import cv2  # noqa: E402
import numpy as np  # noqa: E402

from src import features, geometry as geo, pointcloud, preprocessing as pre  # noqa: E402

ORNEK = KOK / "data/sample/SceauxCastle/images"


def main() -> None:
    sys.stdout.reconfigure(encoding="utf-8")
    np.set_printoptions(precision=4, suppress=True)
    ap = argparse.ArgumentParser(description="İki görüntü geometrisi")
    ap.add_argument("--images", nargs=2, default=[ORNEK / "100_7100.JPG", ORNEK / "100_7101.JPG"])
    ap.add_argument("--features", choices=["sift", "orb"], default="sift")
    ap.add_argument("--name", default="sceaux")
    a = ap.parse_args()

    g1, g2 = (pre.yukle(p) for p in a.images)
    print(f"f = {g1.K[0, 0]:.1f} px ({g1.f_kaynagi}), görüntü {g1.bgr.shape[1]}x{g1.bgr.shape[0]}")
    o1, o2 = features.cikar(g1, a.features), features.cikar(g2, a.features)
    m = features.eslestir(o1, o2)
    p1, p2 = o1.xy[m[:, 0]], o2.xy[m[:, 1]]
    E, ok = geo.essential_bul(p1, p2, g1.K, g2.K)
    if E is None:
        sys.exit("HATA: E matrisi bulunamadı (yeterli eşleşme yok).")
    print(f"Eşleşme: {len(m)}, inlier: {ok.sum()}, inlier oranı: {ok.mean():.3f}")
    print("E =\n", E)

    p1, p2 = p1[ok], p2[ok]
    x1, x2 = geo.normalize_et(p1, g1.K), geo.normalize_et(p2, g2.K)
    R, t, _, oylar = geo.poz_sec(E, x1, x2)
    print("Cheirality testi, dört adayda iki kameranın da önündeki nokta sayısı:", oylar)
    print("R =\n", R, "\nt =", t, f"\ndönme açısı = {np.degrees(np.linalg.norm(cv2.Rodrigues(R)[0])):.2f} derece")
    Rcv, tcv = cv2.recoverPose(E, x1, x2, np.eye(3))[1:3]
    fark = max(np.abs(R - Rcv).max(), np.abs(t - tcv.ravel()).max())
    print(f"cv2.recoverPose ile en büyük fark: {fark:.1e}", "(aynı)" if fark < 1e-6 else "(FARKLI!)")

    birim = (np.eye(3), np.zeros(3))
    X = geo.ucgenle([x1, x2], [birim, (R, t)])
    e1 = geo.geri_izdusum_hatasi(X, p1, *birim, g1.K)
    e2 = geo.geri_izdusum_hatasi(X, p2, R, t, g2.K)
    aci = geo.ucgenleme_acisi(X, np.zeros(3), -R.T @ t)
    derin = (X[:, 2] > 0) & ((X @ R.T + t)[:, 2] > 0)
    iyi = derin & (np.maximum(e1, e2) < 2) & (aci > 1)
    print(f"Üçgenleme: {len(X)} nokta, filtreden geçen {iyi.sum()}, ortanca açı {np.median(aci):.2f} derece")
    print(f"Ortalama geri izdüşüm hatası: {np.concatenate([e1[iyi], e2[iyi]]).mean():.3f} px")

    F = geo.f_matrisi(E, g1.K, g2.K)
    yol = pre.goruntu_yaz(KOK / f"outputs/03_{a.name}_epipolar.jpg",
                          geo.epipolar_ciz(g1.bgr, g2.bgr, p1[iyi], p2[iyi], F))
    print("yazıldı:", yol.relative_to(KOK))
    xy = np.rint(p1[iyi]).astype(int)
    h, w = g1.bgr.shape[:2]
    renk = g1.bgr[xy[:, 1].clip(0, h - 1), xy[:, 0].clip(0, w - 1), ::-1]
    yol = pointcloud.ply_kaydet(KOK / f"outputs/03_{a.name}_iki_goruntu.ply", X[iyi], renk)
    print("yazıldı:", yol.relative_to(KOK))


if __name__ == "__main__":
    main()
