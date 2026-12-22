"""
AŞAMA 6c - Arayüz için "kayıtlı sonuç" üretme
=============================================
Bir ABO ürününü COLMAP ile yeniden kurar ve açı hatası sınırın altındaysa outputs/kayitli/
altına yazar. Çarpık modeller kaydedilmez; betik en çok --tries kez dener ve
sınırı geçen ilk modeli kaydeder.

Kullanım:
    python scripts/06_save_model.py --input data/abo/planter_cc4b362e --step 2 --texture

--texture verilirse OpenMVS ile dokulu model de üretilir (<ad>.glb ve ölçümleri <ad>_mvs.json).
"""
import argparse
import importlib.util
import json
import pathlib
import sys
import tempfile

KOK = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(KOK))

from src import kayit, mvs_openmvs, preprocessing as pre, sfm_colmap  # noqa: E402

_tanim = importlib.util.spec_from_file_location("rekonstruksiyon_betigi", KOK / "scripts/04_reconstruct.py")
_betik = importlib.util.module_from_spec(_tanim)
_tanim.loader.exec_module(_betik)


def main() -> None:
    sys.stdout.reconfigure(encoding="utf-8")
    ap = argparse.ArgumentParser(description="Kayıtlı sonuç üret")
    ap.add_argument("--input", required=True, type=pathlib.Path)
    ap.add_argument("--step", type=int, default=2)
    ap.add_argument("--tries", type=int, default=3)
    ap.add_argument("--max-error", type=float, default=1.0, help="kabul edilen en büyük açı hatası (derece)")
    ap.add_argument("--texture", action="store_true", help="dokulu GLB de üret")
    a = ap.parse_args()
    with tempfile.TemporaryDirectory(prefix="shop3d_", ignore_cleanup_errors=True) as calisma:
        uret(a, calisma)


def uret(a: argparse.Namespace, calisma: str) -> None:
    urun = json.loads((a.input / "info.json").read_text(encoding="utf-8"))
    en_iyi, en_hata = None, a.max_error
    for k in range(1, a.tries + 1):
        goruntuler = pre.klasorden_yukle(a.input, a.step, maks_kenar=1200)
        rec = sfm_colmap.rekonstrukte_et(goruntuler, calisma=calisma, sirali=True)
        hata = _betik.aci_hatasi(rec)
        print(f"deneme {k}: {json.dumps(rec.ozet(), ensure_ascii=False)} açı hatası {hata:.3f}", flush=True)
        if hata <= en_hata and len(rec.pozlar) == rec.n_goruntu:
            en_iyi, en_hata = rec, hata
            break  # sınırı geçen ilk model yeterli
    if en_iyi is None:
        sys.exit("Hiçbir deneme doğruluk sınırını geçmedi; kayıt yapılmadı.")
    baslik = f"{urun['item_name'][:60]} ({en_iyi.n_goruntu} görüntü)"
    yol = kayit.kaydet(KOK / f"outputs/kayitli/{a.input.name}_{en_iyi.n_goruntu}.npz", en_iyi, baslik, en_hata)
    print("yazıldı:", yol.relative_to(KOK))
    if a.texture:
        sonuc = mvs_openmvs.olustur(calisma, yol.with_suffix(".glb"), lambda m: print(m, flush=True))
        yol.with_name(f"{yol.stem}_mvs.json").write_text(json.dumps(sonuc.ozet(), indent=2), encoding="utf-8")
        print("yazıldı:", yol.with_suffix(".glb").relative_to(KOK), json.dumps(sonuc.ozet()))


if __name__ == "__main__":
    main()
