"""
AŞAMA 7 - Yoğun MVS, yüzey ve doku (OpenMVS)
=============================================

NE YAPAR?
    COLMAP'in bulduğu kamera konumlarından dokulu bir 3B model (GLB) üretir:
    undistort_images -> InterfaceCOLMAP -> DensifyPointCloud -> ReconstructMesh
    -> (isteğe bağlı) RefineMesh -> TextureMesh -> GLB düzenleme.

NEDEN?
    SfM yalnızca köşe gibi ayırt edici noktaları üçgenler; aralarındaki yüzey boş kalır.
    Kameralar bilindiğine göre artık her pikselin derinliği aranabilir.

MATEMATİK
    1) Yoğunlaştırma (PatchMatch): Her piksele rastgele bir derinlik d ve normal n verilir.
       Bu düzlem, pikselin çevresindeki yamayı komşu görüntüye taşıyan homografiyi belirler:

           H = K2 (R + t n^T / d) K1^-1        (birinci kamerada n^T X = d düzlemi için)

       Benzerlik, parlaklık farkından etkilenmeyen NCC ile ölçülür. İyi tahminler komşu
       piksellere yayılır, küçük rastgele değişikliklerle iyileştirilir. Sonra derinlik
       haritaları birleştirilir; en az birkaç görüntünün uyuştuğu noktalar kalır.
    2) Yüzey: Noktalar Delaunay ile dörtyüzlülere bölünür. Kameradan noktaya giden ışının
       geçtiği dörtyüzlü "dışarı", noktanın hemen arkası "içeri" oyu alır. En küçük kesim
       (graph cut) iki kümeyi ayırır; aradaki üçgenler yüzeydir.
    3) Doku: Her üçgene en iyi gören fotoğraf seçilir, komşu üçgenlerde fotoğraf değişimi
       cezalandırılır. Kalan dikişlerin renk farkı ayrıca dengelenebilir (bizde kapalı, aşağıya bakın).

ÖNEMLİ AYARLAR
    * Maske: Ürün maskesi varsa arka plan pikselleri hiç hesaplanmaz. Maske yoksa yüzey,
      temizlenmiş seyrek bulutun yönlü sınır kutusuna (%10 payla) kırpılır.
    * Hız: Derinlik haritası yarım çözünürlükte hesaplanır (doku yine tam çözünürlükten alınır).
      OpenMVS'in varsayılan 640 px alt sınırı 800 px'lik ABO karelerinde küçültmeyi sessizce iptal
      ediyordu. Beton saksıda görüntü başına süre 23 s'den 3,3 s'ye indi (alt sınır 320 px ve
      varsayılan "normalin altı" yerine normal süreç önceliği; 40 s'lik ölçümler).
    * Dikiş dengeleme KAPALIDIR: hazır OpenMVS v2.4.0 Windows sürümünde global ya da yerel
      dengeleme açılınca dokunun %28-52'si siyah çıkıyor (SceauxCastle; ikisi de kapalıyken %0).
    * Uydurma kapaklar: Yoğun buluttan uzak ve YATAY (normali yukarıyla <30°) üçgenler silinir
      (bkz. _desteksizleri_sil). Eskiden yön bakılmıyordu; dokusuz düz yan yüzeylerde (siyah bot)
      yoğun nokta az olduğundan yan yüzeyin büyük üçgenleri de siliniyor, delik açılıyordu.
    * Yüzey temizliği (_parcalari_temizle, _kucuk_delikleri_doldur): ana parçanın alanının %5'inden
      küçük kopuk parçalar silinir; yarıçapı köşegenin DELIK_ORANI katından küçük delikler kapatılır
      (saksı ağzı, ayakkabı ağzı gibi büyük açıklıklar kalır). İkisi de dokulamadan önce yapılır.
    * tower-mode kapalıdır: açıkken OpenMVS, çember çizen kameralarda sahnenin ortasına yapay
      bir silindir ekleyebilir.
    * GLB: y ekseni yukarı, boyut 1, ışıksız (unlit) malzeme. Fotoğraftaki ışık dokuya zaten
      işlenmiştir; ikinci kez ışıklandırılırsa renkler değişir.
"""
from __future__ import annotations

import io
import os
import shutil
import subprocess
import time
from dataclasses import dataclass, field
from pathlib import Path
from typing import Callable

import cv2
import numpy as np
import pycolmap

from . import pointcloud
from .preprocessing import goruntu_yaz

KOK = Path(__file__).resolve().parent.parent
ARAC_KOKU = KOK / "tools/openmvs"
EN_COK_YUZ = 200_000
EN_COK_DOKU = 2048
EN_COK_MB = 50
EN_AZ_DERINLIK, EN_COK_DERINLIK = 320, 640   # derinlik haritasının uzun kenar sınırları (piksel)
ASAMA_SINIRI_S = 1800
DESTEK_ORANI = 0.015
KAPAK_ACISI = 30.0     # derece: normali yukarı yönle bundan küçük açı yapan üçgen "yatay" sayılır
PARCA_ORANI = 0.05     # ana parçanın alanına göre: bundan küçük kopuk parçalar silinir
DELIK_ORANI = 0.02     # köşegene göre: yarıçapı bundan küçük delikler kapatılır
# Yüzey kalite kapısı (yuzey_kalitesi): kayıtlı 26 model ve 5 eski sürümü ölçülüp görsel kontrolle seçildi
KAPI_YASSI = 0.3       # kopuk parçanın en küçük / en büyük yayılımı bundan küçükse "yaprak" (bozuk parça)
KAPI_DELIK = 8.0       # toplam açık kenar uzunluğu / sqrt(alan) en çok (delikli eskiler 8,4-11,7; iyiler <= 7,2)
KAPI_DOKUSUZ = 0.01    # dokusuz (BOS_RENK) üçgenlerin alan payı en çok
BOS_RENK = 0x9A9A9A   # hiçbir fotoğrafın görmediği üçgenler (OpenMVS varsayılanı turuncu)


@dataclass
class DokuluModel:
    glb: Path
    sureler: dict[str, float] = field(default_factory=dict)   # aşama -> saniye
    sayilar: dict[str, int] = field(default_factory=dict)     # yoğun nokta, yüz, doku boyutu, bayt

    def ozet(self) -> dict:
        return {"sureler": {k: round(v, 1) for k, v in self.sureler.items()},
                "toplam_s": round(sum(self.sureler.values()), 1), **self.sayilar}


def arac(ad: str) -> Path | None:
    """OpenMVS programının yolu; kurulu değilse None."""
    uzanti = ".exe" if os.name == "nt" else ""
    return next(iter(sorted(ARAC_KOKU.rglob(ad + uzanti))), None)


def kurulu() -> bool:
    return all(arac(a) for a in ("InterfaceCOLMAP", "DensifyPointCloud", "ReconstructMesh", "TextureMesh"))


def _kos(ad: str, klasor: Path, *arg) -> None:
    """Aracı çalışma klasöründe, göreli dosya adlarıyla çalıştırır (yolda Türkçe karakter sorunu olmaz)."""
    yol = arac(ad)
    if yol is None:
        raise RuntimeError(f"{ad} bulunamadı. OpenMVS'i README'deki adımla tools/openmvs/ altına açın.")
    try:
        s = subprocess.run([str(yol), *map(str, arg)], cwd=klasor, capture_output=True,
                           timeout=ASAMA_SINIRI_S, creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
    except subprocess.TimeoutExpired as hata:
        raise RuntimeError(f"{ad} {ASAMA_SINIRI_S // 60} dakikada bitmedi.") from hata
    if s.returncode != 0:  # OpenMVS iletileri stdout'a değil .log dosyasına yazar
        gunluk = max(klasor.glob(f"{ad}-*.log"), key=lambda p: p.stat().st_mtime, default=None)
        son = gunluk.read_text(errors="replace")[-1500:] if gunluk else ""
        raise RuntimeError(f"{ad} hata verdi (kod {s.returncode}).\n{son}")


def _ply_sayilari(yol: Path) -> dict[str, int]:
    """PLY başlığından nokta ve yüz sayısı."""
    sayi = {}
    with open(yol, "rb") as d:
        for satir in d:
            p = satir.split()
            if p[:1] == [b"element"]:
                sayi[p[1].decode()] = int(p[2])
            if p[:1] == [b"end_header"]:
                break
    return sayi


def _pinhole_yap(model: Path) -> None:
    """Bozulma katsayısı 0 ise COLMAP görüntüyü olduğu gibi kopyalar ve kamerayı SIMPLE_RADIAL
    bırakır; OpenMVS yalnızca PINHOLE okur. Bozulma olmadığından yalnızca model adı değişir."""
    rec = pycolmap.Reconstruction(model)
    for k in rec.cameras.values():
        if k.model != pycolmap.CameraModelId.PINHOLE:
            K = k.calibration_matrix()
            k.model = pycolmap.CameraModelId.PINHOLE
            k.params = [K[0, 0], K[1, 1], K[0, 2], K[1, 2]]
    rec.write(model)


def _maskeleri_hazirla(calisma: Path, model: Path, yogun: Path) -> bool:
    """Maskeleri görüntülerle aynı bozulma düzeltmesinden geçirip <ad>.mask.png olarak yazar."""
    kaynak = calisma / "masks"
    if not kaynak.is_dir() or not any(kaynak.glob("*.png")):
        return False
    ham, duz = calisma / "mvs_maske_ham", calisma / "mvs_maske_duz"
    for p in (ham, duz):
        shutil.rmtree(p, ignore_errors=True)
    for resim in (calisma / "images").iterdir():
        m = cv2.imdecode(np.fromfile(kaynak / f"{resim.name}.png", np.uint8), cv2.IMREAD_GRAYSCALE) \
            if (kaynak / f"{resim.name}.png").exists() else None
        if m is None:  # bu görüntünün maskesi yok: tamamı kullanılır
            r = cv2.imdecode(np.fromfile(resim, np.uint8), cv2.IMREAD_GRAYSCALE)
            m = np.full(r.shape, 255, np.uint8)
        goruntu_yaz(ham / resim.name, cv2.cvtColor(m, cv2.COLOR_GRAY2BGR))
    pycolmap.undistort_images(duz, model, ham, output_type="COLMAP")
    for resim in (yogun / "images").glob("*.jpg"):
        m = cv2.imdecode(np.fromfile(duz / "images" / resim.name, np.uint8), cv2.IMREAD_GRAYSCALE)
        goruntu_yaz(yogun / "images" / f"{resim.stem}.mask.png", np.where(m > 127, 255, 0).astype(np.uint8))
    return True


def _desteksizleri_sil(mesh_yolu: Path, bulut_yolu: Path, yukari: np.ndarray | None = None) -> None:
    """Graph cut kapalı bir hacim arar ve saksının ağzı gibi açıklıkları uydurma üçgenlerle kapatır.
    Merkezi, en yakın yoğun noktaya bulut köşegeninin DESTEK_ORANI katından uzak üçgenler silinir.
    yukari verilirse yalnızca yatay olanlar (kapaklar) silinir; dik yan yüzeylere dokunulmaz."""
    import open3d as o3d
    from scipy.spatial import cKDTree
    mesh = o3d.io.read_triangle_mesh(str(mesh_yolu))
    P = np.asarray(o3d.io.read_point_cloud(str(bulut_yolu)).points)
    alt, ust = np.percentile(P, [1, 99], axis=0)
    merkez = np.asarray(mesh.vertices)[np.asarray(mesh.triangles)].mean(axis=1)
    uzak = cKDTree(P).query(merkez, workers=-1)[0] > DESTEK_ORANI * np.linalg.norm(ust - alt)
    if yukari is not None:
        mesh.compute_triangle_normals()
        n = np.asarray(mesh.triangle_normals)
        u = yukari / max(np.linalg.norm(yukari), 1e-12)
        uzak &= np.abs(n @ u) > np.cos(np.radians(KAPAK_ACISI))
    if uzak.any() and not uzak.all():
        mesh.remove_triangles_by_mask(uzak)
        mesh.remove_unreferenced_vertices()
        o3d.io.write_triangle_mesh(str(mesh_yolu), mesh)


def _parcalari_temizle(mesh_yolu: Path) -> None:
    """Havada kopuk küçük parçaları siler: alanı ana parçanın PARCA_ORANI katından küçük olanlar."""
    import open3d as o3d
    mesh = o3d.io.read_triangle_mesh(str(mesh_yolu))
    kume, _, alan = mesh.cluster_connected_triangles()
    kume, alan = np.asarray(kume), np.asarray(alan)
    if len(alan) < 2:
        return
    mesh.remove_triangles_by_mask(alan[kume] < PARCA_ORANI * alan.max())
    mesh.remove_unreferenced_vertices()
    o3d.io.write_triangle_mesh(str(mesh_yolu), mesh)


def _sinir_halkalari(F: np.ndarray) -> list[list[int]]:
    """Tek yüze ait (sınır) kenarlardan, yüz yönünde dolaşılan kapalı halkalar. Dallanan (manifold
    olmayan) halkalar atlanır."""
    k = np.concatenate([F[:, [0, 1]], F[:, [1, 2]], F[:, [2, 0]]])
    anahtar = np.sort(k, axis=1)
    _, ters, say = np.unique(anahtar, axis=0, return_inverse=True, return_counts=True)
    sinir = k[say[ters.reshape(-1)] == 1]
    sonraki: dict[int, list[int]] = {}
    for a, b in sinir:
        sonraki.setdefault(int(a), []).append(int(b))
    halkalar, gorulen = [], set()
    for bas in list(sonraki):
        if bas in gorulen or len(sonraki[bas]) != 1:
            continue
        halka, v = [], bas
        while v not in gorulen and len(sonraki.get(v, [])) == 1:
            gorulen.add(v)
            halka.append(v)
            v = sonraki[v][0]
        if v == bas and len(halka) >= 3:
            halkalar.append(halka)
    return halkalar


def _kucuk_delikleri_doldur(mesh_yolu: Path) -> None:
    """Yarıçapı köşegenin DELIK_ORANI katından küçük delikleri, halkayı ağırlık merkezine bağlayan
    üçgenlerle kapatır; büyük açıklıklar (saksı ağzı, ayakkabı ağzı, taban) kalır."""
    import open3d as o3d
    mesh = o3d.io.read_triangle_mesh(str(mesh_yolu))
    V, F = np.asarray(mesh.vertices), np.asarray(mesh.triangles)
    sinir = DELIK_ORANI * float(np.linalg.norm(V.max(0) - V.min(0)))
    yeni_v, yeni_f = [V], [F]
    n = len(V)
    for halka in _sinir_halkalari(F):
        P = V[halka]
        merkez = P.mean(axis=0)
        if np.linalg.norm(P - merkez, axis=1).max() > sinir:
            continue
        yeni_v.append(merkez[None])
        yeni_f.append(np.array([[halka[(i + 1) % len(halka)], halka[i], n] for i in range(len(halka))]))
        n += 1
    if len(yeni_v) > 1:
        mesh.vertices = o3d.utility.Vector3dVector(np.concatenate(yeni_v))
        mesh.triangles = o3d.utility.Vector3iVector(np.concatenate(yeni_f).astype(np.int32))
        o3d.io.write_triangle_mesh(str(mesh_yolu), mesh)


def yuzey_kalitesi(glb_yolu: str | Path) -> dict:
    """Bitmiş GLB için basit yüzey ölçütleri ve kapı kararı.
    yaprak: ana parçadan kopuk, alanı ana parçanın PARCA_ORANI katından büyük ama YASSI parça sayısı
            (yayılımların en küçüğü / en büyüğü < KAPI_YASSI). Havada kopuk abajur parçası böyledir;
            sette ayrı duran sepetler ya da ince çubukla bağlı abajur gibi gerçek parçalar hacimlidir.
    kopuk:  ana parça dışındaki parçaların alan payı (bilgi için; setlerde doğal olarak yüksek).
    delik:  toplam açık kenar uzunluğu / sqrt(yüzey alanı) (ölçekten bağımsız; ağız ve taban dahil).
    dokusuz: hiçbir fotoğrafın dokulamadığı (BOS_RENK) üçgenlerin alan payı."""
    import open3d as o3d
    import trimesh
    g = trimesh.load(glb_yolu, force="mesh", process=False)
    uv, resim = g.visual.uv, np.asarray(g.visual.material.baseColorTexture.convert("RGB"))
    h, w = resim.shape[:2]
    orta = uv[g.faces].mean(axis=1)
    renk = resim[np.clip(((1 - orta[:, 1]) * h).astype(int), 0, h - 1),
                 np.clip((orta[:, 0] * w).astype(int), 0, w - 1)].astype(int)
    bos = np.array([(BOS_RENK >> 16) & 255, (BOS_RENK >> 8) & 255, BOS_RENK & 255])
    alanlar = g.area_faces
    dokusuz = float(alanlar[(np.abs(renk - bos) <= 2).all(axis=1)].sum() / alanlar.sum())
    m = o3d.geometry.TriangleMesh(o3d.utility.Vector3dVector(g.vertices), o3d.utility.Vector3iVector(g.faces))
    m.merge_close_vertices(1e-7)   # GLB'de köşeler UV dikişlerinde bölünür; konumca birleştir
    V, F = np.asarray(m.vertices), np.asarray(m.triangles)
    kume, _, parca = m.cluster_connected_triangles()
    kume, parca = np.asarray(kume), np.asarray(parca)
    ana = int(parca.argmax())
    yaprak = 0
    for i in np.flatnonzero(parca >= PARCA_ORANI * parca[ana]):
        if i == ana:
            continue
        P = V[np.unique(F[kume == i])]
        e = np.linalg.svd(P - P.mean(axis=0), compute_uv=False)
        yaprak += int(e.min() / max(e.max(), 1e-12) < KAPI_YASSI)
    k = np.sort(np.concatenate([F[:, [0, 1]], F[:, [1, 2]], F[:, [2, 0]]]), axis=1)
    u, say = np.unique(k, axis=0, return_counts=True)
    acik = u[say == 1]
    delik = float(np.linalg.norm(V[acik[:, 0]] - V[acik[:, 1]], axis=1).sum() / np.sqrt(parca.sum()))
    return {"yaprak": yaprak, "delik": round(delik, 2), "dokusuz": round(dokusuz, 5),
            "kopuk": round(float(1 - parca[ana] / parca.sum()), 4), "parca": int(len(parca)),
            "gecti": yaprak == 0 and delik <= KAPI_DELIK and dokusuz <= KAPI_DOKUSUZ}


def _kutuya_kirp(mesh_yolu: Path, noktalar: np.ndarray, renkler: np.ndarray) -> None:
    """Yüzeyi temizlenmiş seyrek bulutun yönlü sınır kutusuna (%10 pay) kırpar."""
    import open3d as o3d
    P, _, _ = pointcloud.temizle(noktalar, renkler)
    kutu = o3d.geometry.OrientedBoundingBox.create_from_points(o3d.utility.Vector3dVector(P))
    kutu.scale(1.1, kutu.get_center())
    mesh = o3d.io.read_triangle_mesh(str(mesh_yolu))
    kirpik = mesh.crop(kutu)
    if len(kirpik.triangles):
        o3d.io.write_triangle_mesh(str(mesh_yolu), kirpik)


def _glb_duzenle(ham: Path, cikti: Path, yukari: np.ndarray, en_cok_mb: float = EN_COK_MB) -> dict[str, int]:
    """Modeli y yukarı çevirir, ortalar, dokuyu 2048 px'e indirir ve ışıksız malzemeyle yazar.
    Dosya en_cok_mb'yi aşarsa doku JPEG kalitesi 92 -> 82 -> 70 diye düşürülür."""
    import trimesh
    from PIL import Image

    sahne = trimesh.load(ham, force="scene", process=False)
    y = np.array([0.0, 1.0, 0.0])
    donme = trimesh.geometry.align_vectors(yukari / np.linalg.norm(yukari), y)
    sahne.apply_transform(donme)
    alt, ust = sahne.bounds
    T = np.eye(4)
    olcek = 1.0 / max(float((ust - alt).max()), 1e-12)
    T[:3, :3] *= olcek
    T[:3, 3] = -(alt + ust) / 2 * olcek
    sahne.apply_transform(T)

    yuz, kenar, dokular = 0, 0, {}
    for ad, g in sahne.geometry.items():
        yuz += len(g.faces)
        doku = getattr(g.visual.material, "baseColorTexture", None) or getattr(g.visual.material, "image", None)
        if doku is None:
            raise RuntimeError("Doku kaplama adımı renk üretmedi.")
        doku = doku.convert("RGB")
        if max(doku.size) > EN_COK_DOKU:
            doku.thumbnail((EN_COK_DOKU, EN_COK_DOKU), Image.Resampling.LANCZOS)
        dokular[ad] = doku
        kenar = max(kenar, *doku.size)

    def isiksiz(agac: dict) -> None:
        agac["extensionsUsed"] = sorted({*agac.get("extensionsUsed", []), "KHR_materials_unlit"})
        for m in agac.get("materials", []):
            m.setdefault("extensions", {})["KHR_materials_unlit"] = {}

    for kalite in (92, 82, 70):
        for ad, doku in dokular.items():
            tampon = io.BytesIO()
            doku.save(tampon, "JPEG", quality=kalite)
            sahne.geometry[ad].visual.material = trimesh.visual.material.PBRMaterial(
                baseColorTexture=Image.open(tampon), metallicFactor=0.0, roughnessFactor=1.0, doubleSided=True)
        veri = trimesh.exchange.gltf.export_glb(sahne, tree_postprocessor=isiksiz)
        if len(veri) <= en_cok_mb * 1e6:
            break
    else:
        raise RuntimeError(f"GLB {len(veri) / 1e6:.1f} MB; sınır {en_cok_mb} MB.")
    cikti.parent.mkdir(parents=True, exist_ok=True)
    cikti.write_bytes(veri)
    return {"yuz": yuz, "doku_px": kenar, "doku_sayisi": len(sahne.geometry), "glb_bayt": len(veri),
            "jpeg_kalitesi": kalite}


def olustur(calisma: str | Path, cikti: str | Path, ilerleme: Callable[[str], None] = lambda m: None,
            cozunurluk: int = 1, iyilestir: bool = False, is_parcacigi: int = 0,
            en_cok_yuz: int = EN_COK_YUZ, en_cok_mb: float = EN_COK_MB) -> DokuluModel:
    """calisma: sfm_colmap.rekonstrukte_et'in images/, masks/ ve model/ yazdığı klasör."""
    calisma, sonuc = Path(calisma).resolve(), DokuluModel(Path(cikti))
    model, yogun = calisma / "model", calisma / "mvs"
    if not (model / "images.bin").exists():
        raise RuntimeError("COLMAP modeli bulunamadı; önce SfM adımı çalışmalı.")
    shutil.rmtree(yogun, ignore_errors=True)
    rec = pycolmap.Reconstruction(model)
    yukari = np.mean([-im.cam_from_world().matrix()[1, :3] for im in rec.images.values()], axis=0)

    def asama(ad: str, ileti: str, is_: Callable[[], object], ply: str | None = None, oge: str = "vertex"):
        ilerleme(ileti)
        t0 = time.perf_counter()
        deger = is_()
        sonuc.sureler[ad] = time.perf_counter() - t0
        ek = ""
        if ply:
            sonuc.sayilar[f"{ad}_{'yuz' if oge == 'face' else 'nokta'}"] = n = _ply_sayilari(yogun / ply)[oge]
            if n == 0:
                raise RuntimeError(f"{ad}: sonuç boş. Fotoğraflar yeterince örtüşmüyor ya da yüzey dokusuz.")
            ek = f", {n} {'yüz' if oge == 'face' else 'nokta'}"
        ilerleme(f"  {ad}: {sonuc.sureler[ad]:.1f} s{ek}")
        return deger

    ortak = ("--max-threads", is_parcacigi, "--process-priority", 0)

    def hazirla() -> bool:
        pycolmap.undistort_images(yogun, model, calisma / "images", output_type="COLMAP")
        _pinhole_yap(yogun / "sparse")
        maske = _maskeleri_hazirla(calisma, model, yogun)
        _kos("InterfaceCOLMAP", yogun, "-i", ".", "-o", "sahne.mvs", "--image-folder", "images", *ortak)
        return maske

    maskeli = asama("hazirlik", "Görüntüler düzeltiliyor", hazirla)
    # Maske 0 = arka plan. Maske varsa OpenMVS'in kendi ilgi alanı kırpması gereksizdir ve ürünü kesebilir.
    maske_arg = ("--ignore-mask-label", 0) if maskeli else ()
    alan = ("--estimate-roi", 0, "--crop-to-roi", 0) if maskeli else ()
    asama("yogun", "Yoğun nokta bulutu hesaplanıyor (PatchMatch)", lambda: _kos(
        "DensifyPointCloud", yogun, "-i", "sahne.mvs", "-o", "yogun.mvs", "--resolution-level", cozunurluk,
        "--min-resolution", EN_AZ_DERINLIK, "--max-resolution", EN_COK_DERINLIK, "--tower-mode", 0, *maske_arg, *alan, *ortak), "yogun.ply")

    def yuzey() -> None:
        _kos("ReconstructMesh", yogun, "-i", "yogun.mvs", "-p", "yogun.ply", "-o", "yuzey.ply",
             "--target-face-num", en_cok_yuz, *ortak)
        _desteksizleri_sil(yogun / "yuzey.ply", yogun / "yogun.ply", yukari)
        _parcalari_temizle(yogun / "yuzey.ply")
        _kucuk_delikleri_doldur(yogun / "yuzey.ply")
        if not maskeli:
            P = np.array([p.xyz for p in rec.points3D.values()])
            C = np.array([p.color for p in rec.points3D.values()], np.uint8)
            _kutuya_kirp(yogun / "yuzey.ply", P, C)

    asama("yuzey", "Yüzey oluşturuluyor (Delaunay + graph cut)", yuzey, "yuzey.ply", "face")
    mesh = "yuzey.ply"
    if iyilestir:
        asama("iyilestirme", "Yüzey ayrıntıları iyileştiriliyor", lambda: _kos(
            "RefineMesh", yogun, "-i", "yogun.mvs", "-m", mesh, "-o", "ince.ply",
            "--resolution-level", cozunurluk, "--min-resolution", EN_AZ_DERINLIK, *ortak), "ince.ply", "face")
        mesh = "ince.ply"

    def doku() -> dict[str, int]:
        _kos("TextureMesh", yogun, "-i", "yogun.mvs", "-m", mesh, "-o", "dokulu.glb", "--export-type", "glb",
             "--max-texture-size", EN_COK_DOKU, "--empty-color", BOS_RENK,
             "--global-seam-leveling", 0, "--local-seam-leveling", 0, *maske_arg, *ortak)
        return _glb_duzenle(yogun / "dokulu.glb", Path(cikti), yukari, en_cok_mb)

    sonuc.sayilar.update(asama("doku", "Doku kaplanıyor", doku))
    return sonuc
