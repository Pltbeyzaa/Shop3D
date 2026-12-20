"""
AŞAMA 4-5 - Tam rekonstrüksiyon hattı (komut satırı)
====================================================
Görüntü klasöründen nokta bulutu üretir: ön işleme -> SfM -> temizlik -> PLY.
Ham ve temizlenmiş PLY ile üstten/yandan görünüm resmi outputs/ altına yazılır.

Kullanım:
    python scripts/04_reconstruct.py --input data/sample/SceauxCastle/images --method colmap
    python scripts/04_reconstruct.py --input data/abo/planter_cc4b362e --method opencv --step 2
Seçenekler:
    --features sift|orb   yalnızca opencv yönteminde geçerlidir (COLMAP her zaman SIFT kullanır)
    --step N              her N'inci görüntüyü kullan (ABO için 2 = 36 görüntü, 10 derece)
    --sequential          kareler tam tur boyunca sırayla çekildi; yalnızca komşuları eşleştir
                          (ABO klasörlerinde info.json görülünce kendiliğinden açılır)
    --max-side N          uzun kenar sınırı (varsayılan: ABO'da 1200, diğerlerinde 1600)
    --dbscan              yalnızca en büyük kümeyi (ürünü) tut
    --no-ba               opencv yönteminde bundle adjustment'ı kapat
    --show                sonucu Open3D penceresinde göster
"""
import argparse
import json
import pathlib
import sys
import time

KOK = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(KOK))

import matplotlib  # noqa: E402

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
import numpy as np  # noqa: E402

from src import pointcloud, preprocessing as pre, visualize  # noqa: E402


def onizleme(yol: pathlib.Path, P, renk, rec, baslik: str) -> None:
    """Bulutun yandan (x-z) ve üstten (x-y) dik izdüşümü; kameralar kırmızı."""
    N, C = visualize.hizala(P, rec)
    fig, eks = plt.subplots(1, 3, figsize=(15, 5.2))
    for ax, (i, j, d), ad, kam in zip(eks, [(0, 2, 1), (1, 2, 0), (0, 1, 2)],
                                      ["yandan", "önden", "üstten (kameralarla)"], [0, 0, 1]):
        sira = N[:, d].argsort() if d == 2 else (-N[:, d] if d == 1 else N[:, d]).argsort()
        ax.scatter(N[sira, i], N[sira, j], s=2.5, c=renk[sira] / 255.0, linewidths=0)
        if kam:
            ax.scatter(C[:, 0], C[:, 1], s=22, c="#d62728", marker="D")
        else:
            ax.set_xlim(-1.5, 1.5), ax.set_ylim(-1.5, 1.5)
        ax.set_aspect("equal"), ax.set_title(ad), ax.axis("off")
    fig.suptitle(baslik, y=0.99)
    fig.tight_layout(rect=(0, 0, 1, 0.95))
    fig.savefig(yol, dpi=110, facecolor="#f4f5f7")
    plt.close(fig)


def aci_hatasi(rec) -> float:
    """ABO'da dosya adı (00-71) gerçek dönüş açısını verir: kare başına 5 derece. Bütün kamera
    çiftlerinde tahmin edilen ve gerçek göreli dönme açısı farkının ortalaması (derece)."""
    ad = list(rec.pozlar)
    R = np.array([rec.pozlar[a][0] for a in ad])
    aci = np.array([int(pathlib.Path(a).stem) * 5 for a in ad])
    iz = np.einsum("aij,bij->ab", R, R)                       # iz(Ra Rb^T) = 1 + 2 cos(açı)
    tahmin = np.degrees(np.arccos(np.clip((iz - 1) / 2, -1, 1)))
    fark = np.abs(aci[:, None] - aci[None])
    gercek = np.minimum(fark, 360 - fark)
    ust = np.triu_indices(len(ad), 1)
    return float(np.abs(tahmin - gercek)[ust].mean())


def main() -> None:
    sys.stdout.reconfigure(encoding="utf-8")
    ap = argparse.ArgumentParser(description="Shop3D rekonstrüksiyon")
    ap.add_argument("--input", required=True, type=pathlib.Path)
    ap.add_argument("--method", choices=["opencv", "colmap"], default="colmap")
    ap.add_argument("--features", choices=["sift", "orb"], default="sift")
    ap.add_argument("--step", type=int, default=1)
    ap.add_argument("--name", help="çıktı ön eki (varsayılan: klasör adı)")
    ap.add_argument("--sequential", action="store_true")
    ap.add_argument("--max-side", type=int)
    ap.add_argument("--dbscan", action="store_true")
    ap.add_argument("--outdir", type=pathlib.Path, default=KOK / "outputs")
    ap.add_argument("--no-ba", action="store_true")
    ap.add_argument("--threads", type=int, default=-1, help="COLMAP iş parçacığı (-1: hepsi)")
    ap.add_argument("--show", action="store_true")
    a = ap.parse_args()
    if a.method == "colmap" and a.features == "orb":
        ap.error("COLMAP hattı yalnızca SIFT kullanır; ORB için --method opencv seçin.")

    t0 = time.perf_counter()
    abo = (a.input / "info.json").exists()
    sirali = True if a.sequential or abo else None
    goruntuler = pre.klasorden_yukle(a.input, a.step, maks_kenar=a.max_side or (1200 if abo else 1600))
    g = goruntuler[0]
    print(f"{len(goruntuler)} görüntü, {g.bgr.shape[1]}x{g.bgr.shape[0]}, f = {g.K[0, 0]:.0f} px "
          f"({g.f_kaynagi}), maske: {'var' if g.maske is not None else 'yok'}")

    def bildir(m: str) -> None:
        print(f"  [{time.perf_counter() - t0:6.1f} s] {m}", flush=True)

    try:
        if a.method == "colmap":
            from src import sfm_colmap
            rec = sfm_colmap.rekonstrukte_et(goruntuler, ilerleme=bildir, sirali=sirali,
                                             is_parcacigi=a.threads)
        else:
            from src import sfm_opencv
            rec = sfm_opencv.rekonstrukte_et(goruntuler, a.features, ba=not a.no_ba,
                                             ilerleme=bildir, sirali=sirali)
    except RuntimeError as hata:
        sys.exit(f"REKONSTRÜKSİYON BAŞARISIZ: {hata}")

    ad = a.name or (a.input.parent.name if a.input.name == "images" else a.input.name)
    taban = a.outdir.resolve() / f"04_{ad}_{rec.yontem}_{len(goruntuler)}"
    P, renk, sayilar = pointcloud.temizle(rec.noktalar, rec.renkler, dbscan=a.dbscan)
    pointcloud.ply_kaydet(f"{taban}_ham.ply", rec.noktalar, rec.renkler)
    pointcloud.ply_kaydet(f"{taban}.ply", P, renk)
    ozet = {**rec.ozet(), "sureler": {k: round(v, 1) for k, v in rec.sureler.items()}, "temizlik": sayilar}
    if abo:
        ozet["aci_hatasi"] = round(aci_hatasi(rec), 3)
    pathlib.Path(f"{taban}.json").write_text(json.dumps(ozet, ensure_ascii=False, indent=2), encoding="utf-8")
    onizleme(pathlib.Path(f"{taban}.png"), P, renk, rec,
             f"{ad} | {rec.yontem} | {len(rec.pozlar)}/{rec.n_goruntu} kamera | {len(P)} nokta | {rec.hata_px:.2f} px")
    print(json.dumps(ozet, ensure_ascii=False))
    print(f"yazıldı: {taban}.ply / _ham.ply / .png / .json")
    if a.show:
        pointcloud.goster(P, renk)


if __name__ == "__main__":
    main()
