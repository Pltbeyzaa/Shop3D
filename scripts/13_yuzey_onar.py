"""
AŞAMA 13 - Kayıtlı pozlarla MVS'i yeniden çalıştırma (SfM tekrarlanmaz) ve yüzey teşhisi
========================================================================================

NE YAPAR?
    Kayıtlı bir modelin (outputs/kayitli/<kok>.npz) kamera pozlarını ve odak uzaklığını SABİT
    tutarak COLMAP çalışma klasörünü yeniden kurar: görüntüler ve maskeler yerel önbellekten
    (data/abo, data/gso_render) aynı ön işlemle okunur, SIFT + eşleştirme yapılır, noktalar
    bilinen pozlarla üçgenlenir (pycolmap.triangulate_points: poz çözülmez, yalnızca nokta).
    Sonra mvs_openmvs.olustur çalışır; ara dosyalar data/onarim/<kok>/ altında kalır.

    --teshis: filtre öncesi ham yüzeyi de saklar ve şu ölçümleri yazar:
        * kapak filtresinin sildiği üçgen sayısı ve bu üçgenlerin normal-yukarı açı dağılımı
        * dokusuz (BOS_RENK) üçgen sayısı
        * bağlantısız bileşen sayısı ve alanları

    Ara çıktı yalnızca data/onarim/ altına yazılır; outputs/kayitli'ye dokunulmaz.

    --uygula: yeni modeli eskisiyle yüzey kalite ölçütleriyle (mvs_openmvs.yuzey_kalitesi)
    karşılaştırır. Yeni model yalnızca daha iyiyse eskisinin yerine geçer; eski GLB, ölçüm ve küçük
    resim önce data/onarim/yedek/ altına kopyalanır. Kapı sonucu <kok>_mvs.json'a yazılır; kapıyı
    geçemeyen modeli arayüz galeride göstermez. Ayakkabılarda yüzey doğruluğu yeniden ölçülür.
    Sonuçlar outputs/galeri/yuzey_onarim.md'ye eklenir.

ÇALIŞTIRMA
    python scripts/13_yuzey_onar.py shoe_hikerfish_36 lamp_43b343f1_36 --teshis
    python scripts/13_yuzey_onar.py --hepsi --uygula
"""
from __future__ import annotations

import argparse
import json
import pathlib
import shutil
import sys
import time

import numpy as np

KOK = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(KOK))
from src import kayit, mvs_openmvs, preprocessing as pre  # noqa: E402
from src.preprocessing import goruntu_yaz  # noqa: E402

ONARIM = KOK / "data/onarim"


def kaynak(kok: str, bilgi: dict) -> tuple[pathlib.Path, int, int]:
    """(kare klasörü, adım, en uzun kenar) - üretimdeki ön işlemle aynı."""
    if bilgi.get("sentetik"):
        return KOK / "data/gso_render" / bilgi["gso_model"], 1, 1024
    tur, sid = kok.rsplit("_", 1)[0].rsplit("_", 1)
    klasor = KOK / "data/abo" / f"{tur}_{sid}"
    return klasor, (2 if len(list(klasor.glob("[0-9][0-9].jpg"))) == 72 else 1), 1200


def calisma_kur(kok: str, calisma: pathlib.Path, log) -> None:
    import pycolmap
    rec_k, bilgi = kayit.yukle(KOK / "outputs/kayitli" / f"{kok}.npz")
    klasor, adim, kenar = kaynak(kok, bilgi)
    goruntuler = {g.ad: g for g in pre.klasorden_yukle(klasor, adim, maks_kenar=kenar)}
    eksik = [a for a in rec_k.pozlar if a not in goruntuler]
    if eksik:
        raise RuntimeError(f"önbellekte olmayan kareler: {eksik[:3]}")
    shutil.rmtree(calisma, ignore_errors=True)
    resimler, maskeler, model = calisma / "images", calisma / "masks", calisma / "model"
    for p in (resimler, maskeler, model):
        p.mkdir(parents=True)
    adlar = sorted(rec_k.pozlar)
    for ad in adlar:
        g = goruntuler[ad]
        goruntu_yaz(resimler / ad, g.bgr)
        if g.maske is not None:
            goruntu_yaz(maskeler / f"{ad}.png", g.maske)
    h, w = goruntuler[adlar[0]].bgr.shape[:2]

    vt = calisma / "database.db"
    okuyucu = pycolmap.ImageReaderOptions()
    okuyucu.camera_model = "SIMPLE_RADIAL"
    okuyucu.camera_params = f"{bilgi['f_px']},{w / 2},{h / 2},0"
    if any(maskeler.iterdir()):
        okuyucu.mask_path = maskeler
    pycolmap.extract_features(vt, resimler, image_names=adlar, reader_options=okuyucu,
                              camera_mode=pycolmap.CameraMode.SINGLE)
    pycolmap.match_exhaustive(vt)

    # Bilinen pozlarla metin modeli (COLMAP biçimi), görüntü/kamera kimlikleri veritabanından
    metin = calisma / "bilinen"
    metin.mkdir()
    with pycolmap.Database.open(vt) as d:
        kameralar, goruntu_kayit = d.read_all_cameras(), d.read_all_images()
    with open(metin / "cameras.txt", "w") as f:
        for k in kameralar:
            f.write(f"{k.camera_id} SIMPLE_RADIAL {w} {h} {bilgi['f_px']} {w / 2} {h / 2} 0\n")
    with open(metin / "images.txt", "w") as f:
        for im in goruntu_kayit:
            R, t = rec_k.pozlar[im.name]
            q = pycolmap.Rotation3d(np.asarray(R, float)).quat  # x, y, z, w
            t = np.asarray(t, float).reshape(3)
            f.write(f"{im.image_id} {q[3]} {q[0]} {q[1]} {q[2]} {t[0]} {t[1]} {t[2]} {im.camera_id} {im.name}\n\n")
    (metin / "points3D.txt").write_text("")
    rec = pycolmap.Reconstruction(metin)
    sonuc = pycolmap.triangulate_points(rec, vt, resimler, model, clear_points=True, refine_intrinsics=False)
    log(f"  {kok}: {sonuc.num_reg_images()} kamera, {sonuc.num_points3D()} nokta (sabit pozlarla üçgenleme)")


def teshis(yogun: pathlib.Path, yukari: np.ndarray) -> dict:
    import open3d as o3d
    import trimesh
    sonuc = {}
    ham, son = yogun / "yuzey_ham.ply", yogun / "yuzey.ply"
    if ham.exists():
        a, b = o3d.io.read_triangle_mesh(str(ham)), o3d.io.read_triangle_mesh(str(son))
        A = np.asarray(a.vertices)[np.asarray(a.triangles)]
        Bm = np.asarray(b.vertices)[np.asarray(b.triangles)].mean(1)
        from scipy.spatial import cKDTree
        silinen = cKDTree(Bm).query(A.mean(1))[0] > 1e-9
        n = np.cross(A[:, 1] - A[:, 0], A[:, 2] - A[:, 0])
        alan = np.linalg.norm(n, axis=1) / 2
        n = n / np.maximum(np.linalg.norm(n, axis=1, keepdims=True), 1e-18)
        u = yukari / np.linalg.norm(yukari)
        aci = np.degrees(np.arccos(np.clip(np.abs(n @ u), 0, 1)))   # 0 = yatay yüzey, 90 = dikey
        s = silinen
        sonuc["filtre"] = {
            "ham_yuz": int(len(A)), "kalan_yuz": int(len(b.triangles)), "silinen_yuz": int(s.sum()),
            "silinen_alan_orani": float(alan[s].sum() / alan.sum()),
            "silinen_yatay(<30°)": int((s & (aci < 30)).sum()), "silinen_egik(30-60°)": int((s & (aci >= 30) & (aci < 60)).sum()),
            "silinen_dikey(>=60°)": int((s & (aci >= 60)).sum()),
            "ham_sinir_kenar": _sinir_kenar(np.asarray(a.triangles)), "son_sinir_kenar": _sinir_kenar(np.asarray(b.triangles)),
        }
    glb = trimesh.load(yogun / "dokulu.glb", force="mesh", process=False)
    uv, img = glb.visual.uv, np.asarray(glb.visual.material.baseColorTexture.convert("RGB"))
    hh, ww = img.shape[:2]
    m = uv[glb.faces].mean(1)
    renk = img[np.clip(((1 - m[:, 1]) * hh).astype(int), 0, hh - 1), np.clip((m[:, 0] * ww).astype(int), 0, ww - 1)].astype(int)
    bos = np.array([(mvs_openmvs.BOS_RENK >> 16) & 255, (mvs_openmvs.BOS_RENK >> 8) & 255, mvs_openmvs.BOS_RENK & 255])
    bos_m = (np.abs(renk - bos) <= 2).all(1)
    beyaz = (renk >= 235).all(1)
    alan = glb.area_faces
    sonuc["doku"] = {"yuz": int(len(glb.faces)), "dokusuz_yuz": int(bos_m.sum()), "dokusuz_alan_orani": float(alan[bos_m].sum() / alan.sum()),
                     "beyaza_yakin_yuz": int(beyaz.sum()), "beyaz_alan_orani": float(alan[beyaz].sum() / alan.sum())}
    sonuc["bilesen"] = bilesenler(glb.vertices, glb.faces)
    return sonuc


def bilesenler(V: np.ndarray, F: np.ndarray) -> dict:
    """Bağlantısız parçalar (UV dikişlerinde bölünmüş köşeler önce konumca birleştirilir)."""
    import open3d as o3d
    m = o3d.geometry.TriangleMesh(o3d.utility.Vector3dVector(V), o3d.utility.Vector3iVector(F))
    m.merge_close_vertices(1e-9)
    kume, _, alanlar = m.cluster_connected_triangles()
    alanlar = np.sort(np.asarray(alanlar))[::-1]
    ana = alanlar[0]
    return {"sayi": int(len(alanlar)), "ana_alan_orani": float(ana / alanlar.sum()),
            "en_buyuk_10_alan_ana_orani": [round(float(a / ana), 4) for a in alanlar[:10]],
            "ana_%5_ustu": int((alanlar >= 0.05 * ana).sum()), "sinir_kenar": _sinir_kenar(np.asarray(m.triangles))}


def _sinir_kenar(F: np.ndarray) -> int:
    k = np.sort(np.concatenate([F[:, [0, 1]], F[:, [1, 2]], F[:, [2, 0]]]), axis=1)
    _, say = np.unique(k, axis=0, return_counts=True)
    return int((say == 1).sum())


def _daha_iyi(yeni: dict, eski: dict) -> bool:
    """Yeni model kapıyı geçip eskisi geçmiyorsa ya da hiçbir ölçütte kötüleşmeyip en az birinde
    iyileşiyorsa daha iyidir."""
    if yeni["gecti"] != eski["gecti"]:
        return yeni["gecti"]
    olcut = ("yaprak", "delik", "dokusuz")
    tolerans = {"yaprak": 0, "delik": 0.3, "dokusuz": 0.0005}
    kotu = any(yeni[k] > eski[k] + tolerans[k] for k in olcut)
    iyi = any(yeni[k] < eski[k] - tolerans[k] for k in olcut)
    return iyi and not kotu


def uygula(kok: str, calisma: pathlib.Path, yeni_glb: pathlib.Path, sonuc, log) -> dict:
    import importlib.util
    KAYITLI, GALERI = KOK / "outputs/kayitli", KOK / "outputs/galeri"
    eski_glb, olcum_yol = KAYITLI / f"{kok}.glb", KAYITLI / f"{kok}_mvs.json"
    eski, yeni = mvs_openmvs.yuzey_kalitesi(eski_glb), mvs_openmvs.yuzey_kalitesi(yeni_glb)
    degisti = _daha_iyi(yeni, eski)
    olcum = json.loads(olcum_yol.read_text(encoding="utf-8"))
    rec, bilgi = kayit.yukle(KAYITLI / f"{kok}.npz")
    if degisti:
        yedek = ONARIM / "yedek"
        yedek.mkdir(parents=True, exist_ok=True)
        for f in (eski_glb, olcum_yol, GALERI / f"{kok}.png", KAYITLI / f"{kok}.npz"):
            if f.exists() and not (yedek / f.name).exists():
                shutil.copy2(f, yedek / f.name)
        if bilgi.get("sentetik"):   # ayakkabı: yüzey doğruluğu yeni yüzeyle yeniden ölçülür
            import trimesh
            from src import dogruluk
            pozlar = json.loads((KOK / "data/gso_render" / bilgi["gso_model"] / "pozlar.json").read_text(encoding="utf-8"))
            gercek_C = {k["ad"]: np.array(k["C"]) for k in pozlar["kareler"]}
            ortak = [a for a in rec.pozlar if a in gercek_C]
            Cb = np.array([-R.T @ t for R, t in (rec.pozlar[a] for a in ortak)])
            bilgi["yuzey"] = dogruluk.yuzey_dogrulugu(
                trimesh.load(calisma / "mvs/dokulu.glb", force="mesh", process=False),
                trimesh.load(pozlar["mesh"], force="mesh", process=False), Cb, np.array([gercek_C[a] for a in ortak]))
            ek = {k: v for k, v in bilgi.items() if k not in ("baslik", "aci_hatasi", "adlar", "n_goruntu", "hata_px",
                                                              "f_px", "yontem", "sureler")}
            kayit.kaydet(KAYITLI / f"{kok}.npz", rec, bilgi["baslik"], bilgi["aci_hatasi"], ek)
        shutil.copy2(yeni_glb, eski_glb)
        olcum = {**sonuc.ozet(), "onarim": "kayıtlı pozlarla MVS yeniden (13_yuzey_onar.py)"}
        spec = importlib.util.spec_from_file_location("galeri09", KOK / "scripts/09_galeri_uret.py")
        g09 = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(g09)
        klasor, _, _ = kaynak(kok, bilgi)
        g09.kucuk_resim(eski_glb, GALERI / f"{kok}.png", klasor / "00.jpg")
    olcum["yuzey_kalitesi"] = yeni if degisti else eski
    olcum_yol.write_text(json.dumps(olcum, indent=2, ensure_ascii=False), encoding="utf-8")
    satir = {"kok": kok, "eski": eski, "yeni": yeni, "degisti": degisti, "galeride": (yeni if degisti else eski)["gecti"]}
    log(f"  {kok}: {'YENİ' if degisti else 'eski kaldı'} | eski {eski} | yeni {yeni}")
    return satir


def rapor(satirlar: list[dict]) -> None:
    yol = KOK / "outputs/galeri/yuzey_onarim.md"
    bas = ("# Yüzey onarımı (13_yuzey_onar.py)\n\nKayıtlı kamera pozlarıyla MVS yeniden çalıştırıldı (SfM yok). "
           f"Kapı: yassı kopuk parça (yaprak) = 0, delik <= {mvs_openmvs.KAPI_DELIK}, "
           f"dokusuz <= {mvs_openmvs.KAPI_DOKUSUZ}.\n\n"
           "| Model | Eski yaprak / delik / dokusuz | Yeni yaprak / delik / dokusuz | Seçilen | Galeride |\n|---|---|---|---|---|\n")
    eski = {}
    if yol.exists():
        for l in yol.read_text(encoding="utf-8").splitlines():
            if l.startswith("| ") and not l.startswith("| Model"):
                eski[l.split("|")[1].strip()] = l
    for s in satirlar:
        f = lambda q: f"{q['yaprak']} / {q['delik']:.2f} / {q['dokusuz']:.4f}"  # noqa: E731
        eski[s["kok"]] = (f"| {s['kok']} | {f(s['eski'])} | {f(s['yeni'])} | {'yeni' if s['degisti'] else 'eski'} | "
                          f"{'evet' if s['galeride'] else 'hayır'} |")
    yol.write_text(bas + "\n".join(eski[k] for k in sorted(eski)) + "\n", encoding="utf-8")


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("kokler", nargs="*")
    ap.add_argument("--hepsi", action="store_true", help="outputs/kayitli'deki bütün modeller")
    ap.add_argument("--uygula", action="store_true", help="daha iyiyse kayıtlı modelin yerine koy")
    ap.add_argument("--teshis", action="store_true")
    ap.add_argument("--ek", default="", help="çıktı adına ek (ör. _yeni); çalışma klasörü varsa yeniden kullanılır")
    ap.add_argument("--yalniz-teshis", action="store_true", help="MVS'i yeniden çalıştırma, var olan ara dosyaları ölç")
    a = ap.parse_args()
    log = lambda m: print(m, flush=True)  # noqa: E731
    asil_sil = mvs_openmvs._desteksizleri_sil

    def sakla_sonra_sil(mesh_yolu, bulut_yolu, *ek):
        shutil.copy(mesh_yolu, pathlib.Path(mesh_yolu).with_name("yuzey_ham.ply"))
        asil_sil(mesh_yolu, bulut_yolu, *ek)

    if a.teshis:
        mvs_openmvs._desteksizleri_sil = sakla_sonra_sil
    kokler = a.kokler or sorted(p.stem for p in (KOK / "outputs/kayitli").glob("*.glb") if ".tmp" not in p.name)
    satirlar = []
    for kok in kokler:
        t0 = time.perf_counter()
        calisma = ONARIM / kok
        try:
            _isle(a, kok, calisma, t0, satirlar, log)
        except Exception as e:  # noqa: BLE001 - bir model bütün kuyruğu durdurmasın; eski model yerinde kalır
            log(f"  {kok}: HATA {type(e).__name__}: {e}")
        if a.uygula and not a.teshis:
            shutil.rmtree(calisma / "mvs", ignore_errors=True)   # derinlik haritaları: model başına ~1 GB


def _isle(a, kok: str, calisma: pathlib.Path, t0: float, satirlar: list, log) -> None:
        if not a.yalniz_teshis:
            if not (a.ek and (calisma / "model/images.bin").exists()):
                calisma_kur(kok, calisma, log)
            sonuc = mvs_openmvs.olustur(calisma, calisma / f"{kok}{a.ek}.glb", lambda m: None, en_cok_yuz=120_000, en_cok_mb=5)
            log(f"  {kok}: MVS {time.perf_counter() - t0:.0f} s, {sonuc.sayilar}")
            if a.uygula:
                try:
                    satirlar.append(uygula(kok, calisma, calisma / f"{kok}{a.ek}.glb", sonuc, log))
                    rapor(satirlar)
                except Exception as e:  # noqa: BLE001 - bir model bütün kuyruğu durdurmasın
                    log(f"  {kok}: uygulama hatası {type(e).__name__}: {e}")
        if a.teshis or a.yalniz_teshis:
            import pycolmap
            rec = pycolmap.Reconstruction(calisma / "model")
            yukari = np.mean([-im.cam_from_world().matrix()[1, :3] for im in rec.images.values()], axis=0)
            t = teshis(calisma / "mvs", yukari)
            (calisma / f"teshis{a.ek}.json").write_text(json.dumps(t, indent=2, ensure_ascii=False), encoding="utf-8")
            log(json.dumps({kok: t}, ensure_ascii=False))


if __name__ == "__main__":
    main()
