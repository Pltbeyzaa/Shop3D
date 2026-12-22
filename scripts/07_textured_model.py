"""
AŞAMA 7b - Komut satırından dokulu model
=========================================
Bir klasördeki fotoğraflardan COLMAP + OpenMVS ile dokulu GLB üretir; süreleri ve boyutları yazar.

Kullanım:
    python scripts/07_textured_model.py --input data/sample/SceauxCastle/images
    python scripts/07_textured_model.py --input data/abo/planter_fb7790b9 --step 2
"""
import argparse
import json
import pathlib
import sys
import tempfile
import time

KOK = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(KOK))

from src import mvs_openmvs, preprocessing as pre, sfm_colmap  # noqa: E402


def main() -> None:
    sys.stdout.reconfigure(encoding="utf-8")
    ap = argparse.ArgumentParser(description="Dokulu 3B model üret")
    ap.add_argument("--input", required=True, type=pathlib.Path)
    ap.add_argument("--step", type=int, default=1)
    ap.add_argument("--resolution-level", type=int, default=1, help="derinlik haritası için küçültme sayısı")
    ap.add_argument("--refine", action="store_true", help="RefineMesh adımını da çalıştır")
    ap.add_argument("--threads", type=int, default=0, help="OpenMVS iş parçacığı (0: hepsi)")
    a = ap.parse_args()

    abo = (a.input / "info.json").exists()
    ad = a.input.parent.name if a.input.name == "images" else a.input.name
    goruntuler = pre.klasorden_yukle(a.input, a.step, maks_kenar=1200 if abo else 1600)
    t0 = time.perf_counter()

    def bildir(m: str) -> None:
        print(f"[{time.perf_counter() - t0:6.1f} s] {m}", flush=True)

    with tempfile.TemporaryDirectory(prefix="shop3d_", ignore_cleanup_errors=True) as d:
        try:
            rec = sfm_colmap.rekonstrukte_et(goruntuler, calisma=d, ilerleme=bildir, sirali=True if abo else None)
            cikti = KOK / f"outputs/07_{ad}_{len(goruntuler)}.glb"
            sonuc = mvs_openmvs.olustur(d, cikti, bildir, a.resolution_level, a.refine, a.threads)
        except RuntimeError as hata:
            sys.exit(f"MODEL ÜRETİLEMEDİ: {hata}")
    ozet = {"sfm": rec.ozet(), "mvs": sonuc.ozet()}
    cikti.with_suffix(".json").write_text(json.dumps(ozet, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps(ozet, ensure_ascii=False))
    print("yazıldı:", cikti.relative_to(KOK))


if __name__ == "__main__":
    main()
