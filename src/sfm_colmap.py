"""
AŞAMA 4B - pycolmap ile artımlı SfM (asıl ve sağlam sonuç)
===========================================================

NE YAPAR?
    COLMAP'in seyrek rekonstrüksiyon hattını Python'dan çalıştırır:
    extract_features -> match_exhaustive / match_sequential -> incremental_mapping.

COLMAP ARKA PLANDA NE YAPIYOR?
    1. Her görüntüde SIFT çıkarır ve SQLite veritabanına yazar.
    2. Görüntü çiftlerini oran testi + karşılıklı kontrolle eşleştirir; E, F ve homografiyi
       RANSAC ile kestirip eşleşmeleri doğrular.
    3. Çok inlier'lı ve yeterli üçgenleme açılı bir başlangıç çifti seçer.
    4. Sıradaki görüntüyü PnP + RANSAC ile ekler, yeni noktaları üçgenler.
    5. Her eklemeden sonra yerel, model büyüdükçe global bundle adjustment yapar:

           min            toplam_ij  rho( || x_ij - pi(K, R_i, t_i, X_j) ||^2 )
        K, R_i, t_i, X_j

       rho aykırı değerlerin etkisini sınırlayan robust kayıptır. Normal denklemler Schur
       tümleyeni ile önce kameralar, sonra noktalar için çözülür; seyreklik hız sağlar.
    6. Hatalı gözlemleri siler, eksik izleri tamamlar ve yeniden üçgenler.
    Kendi hattımız (sfm_opencv.py) aynı adımların sade hâlidir.

ÖNEMLİ AYARLAR
    * Kamera modeli SIMPLE_RADIAL (f, cx, cy, k). f sabitlenmez, BA ile iyileştirilir.
    * Tam tur çekiminde f iki aşamalı iyileştirilir: model büyürken başlangıç değerinde tutulur,
      bütün kameralar yerleşince global BA ile serbest bırakılır. Uzun odakta az kameralı erken
      BA'lar f ile uzaklığı ayırt edemez; f baştan serbestken 36 kameranın 19'u yerleşti ve f
      5450'ye kaydı, iki aşamalı çözümde 36/36 kamera yerleşti (terrazzo saksı).
    * Bütün görüntüler aynı boyuttaysa tek kamera varsayılır: f'yi daha çok gözlem belirler.
    * Döner tabla çekiminde (sirali=True) ve 40'tan çok görüntüde match_sequential kullanılır:
      her kare sonraki en çok 8 kareyle (en çok 45 derece) eşleşir. Tur kapalı bir halka olduğundan son ve ilk kareler
      (35-0 gibi) ayrıca eşleştirilir (döngü kapatma). 36 karede çift sayısı 630'dan 144'e iner.
    * Özellik çıkarımı 4 iş parçacığıyla sınırlıdır: her parçacık kendi Gauss piramidini tutar.
      1600 px görüntüde 12 parçacık 8 GB bellek istedi ve program bellek yetmeyince çöktü
      (segmentation fault); 4 parçacık 3,2 GB ile çalışır.
    * Özellik sayısı: CPU'da eşleştirme süresi özellik sayısının karesiyle artar (görüntü başına
      7650 özellikle 288 çift 156 s sürdü). COLMAP normalde görüntüyü 2 kat büyütüp çıkarır;
      burada önce büyütmeden çıkarılır, ortalama 1500'ün altındaysa büyütmeyle yinelenir.
    * COLMAP'in yoğun MVS'i (patch_match_stereo) CUDA ister; yoğun adım OpenMVS ile CPU'da yapılır.
"""
from __future__ import annotations

import shutil
import tempfile
import time
from pathlib import Path
from typing import Callable

import numpy as np
import pycolmap

from . import features
from .geometry import Rekonstruksiyon
from .preprocessing import Goruntu, goruntu_yaz

pycolmap.logging.minloglevel = 2  # yalnızca hatalar; ayrıntılı günlük arayüzü boğar

SIRALI_ESIK = 40
ORTUSME = 8
CIKARIM_PARCACIGI = 4
AZ_OZELLIK = 1500


def _halka_ciftleri(adlar: list[str], pencere: int) -> str:
    """Turun son karelerini ilk karelerle eşleyen çift listesi."""
    n = len(adlar)
    return "\n".join(f"{adlar[i]} {adlar[(i + d) % n]}"
                     for i in range(n) for d in range(1, pencere + 1) if i + d >= n)


def ortalama_hata(rec: pycolmap.Reconstruction) -> float:
    """Nokta başına geri izdüşüm hatalarının ortalaması (piksel). Bir kamerada derinliği <= 0
    olan noktaya COLMAP sonsuz yerine çok büyük bir sayı (~1e154) yazar; tek bir tanesi bile
    ortalamayı anlamsızlaştırdığından bu noktalar dışlanır."""
    hata = np.array([p.error for p in rec.points3D.values() if p.has_error()])
    hata = hata[hata < 1e6]
    return float(hata.mean()) if len(hata) else float("nan")


def rekonstrukte_et(goruntuler: list[Goruntu], calisma: str | Path | None = None,
                    ilerleme: Callable[[str], None] = lambda m: None, n_ozellik: int = 4096,
                    is_parcacigi: int = -1, sirali: bool | None = None) -> Rekonstruksiyon:
    """Görüntülerden seyrek nokta bulutu ve kamera pozları üretir.
    sirali: kareler tam tur boyunca sırayla çekildiyse True. None: görüntü sayısına göre."""
    if sirali is None:
        sirali = len(goruntuler) > SIRALI_ESIK
    if calisma is not None:
        return _calistir(goruntuler, Path(calisma), ilerleme, n_ozellik, is_parcacigi, sirali)
    with tempfile.TemporaryDirectory(prefix="shop3d_", ignore_cleanup_errors=True) as gecici:
        return _calistir(goruntuler, Path(gecici), ilerleme, n_ozellik, is_parcacigi, sirali)


def _calistir(goruntuler, kok, ilerleme, n_ozellik, is_parcacigi, sirali) -> Rekonstruksiyon:
    pycolmap.set_random_seed(0)
    resimler, maskeler, model = kok / "images", kok / "masks", kok / "sparse"
    vt = kok / "database.db"
    for p in (resimler, maskeler, model):  # önceki çalışmanın kalıntıları karışmasın
        shutil.rmtree(p, ignore_errors=True)
        p.mkdir(parents=True)
    vt.unlink(missing_ok=True)

    adlar = []
    for i, g in enumerate(goruntuler):  # sade adlar: boşluk ve Türkçe karakter sorunu olmaz
        ad = f"{i:04d}.jpg"
        goruntu_yaz(resimler / ad, g.bgr)
        if g.maske is not None:
            goruntu_yaz(maskeler / f"{ad}.png", g.maske)
        adlar.append(ad)

    sureler = {}
    t0 = time.perf_counter()
    features.odak_baslat(goruntuler, sirali, ilerleme)
    ilerleme(f"SIFT özellikleri çıkarılıyor ({len(adlar)} görüntü)")
    okuyucu = pycolmap.ImageReaderOptions()
    okuyucu.camera_model = "SIMPLE_RADIAL"
    if any(g.maske is not None for g in goruntuler):
        okuyucu.mask_path = maskeler
    ayni = len({g.bgr.shape for g in goruntuler}) == 1
    if ayni:
        K = np.median([g.K for g in goruntuler], axis=0)
        okuyucu.camera_params = f"{K[0, 0]},{K[0, 2]},{K[1, 2]},0"
    cikarim = pycolmap.FeatureExtractionOptions()
    cikarim.num_threads = CIKARIM_PARCACIGI if is_parcacigi < 0 else min(is_parcacigi, CIKARIM_PARCACIGI)
    if max(goruntuler[0].bgr.shape[:2]) > 1200:
        cikarim.sift.first_octave = 0   # büyük görüntüde 2 kat büyütme gereksiz ve 4 kat pahalı
    cikarim.sift.max_num_features = n_ozellik
    for oktav in (0, -1):
        # Önce büyütmesiz dene; doku zayıfsa (az nokta) 2 kat büyütülmüş görüntüyle yinele.
        vt.unlink(missing_ok=True)
        cikarim.sift.first_octave = oktav
        pycolmap.extract_features(
            vt, resimler, image_names=adlar, reader_options=okuyucu, extraction_options=cikarim,
            camera_mode=pycolmap.CameraMode.SINGLE if ayni else pycolmap.CameraMode.PER_IMAGE)
        with pycolmap.Database.open(vt) as veri:
            ortalama = veri.num_keypoints() / len(adlar)
        if ortalama >= AZ_OZELLIK:
            break
    sureler["ozellik"] = time.perf_counter() - t0

    t0 = time.perf_counter()
    esleme = pycolmap.FeatureMatchingOptions()
    esleme.num_threads = is_parcacigi
    if sirali:
        komsu = features.tur_penceresi(len(adlar), ORTUSME)
        ilerleme("Görüntüler sıralı olarak eşleştiriliyor")
        pencere = pycolmap.SequentialPairingOptions()
        pencere.overlap = komsu
        pencere.quadratic_overlap = False   # açıksa 16, 32... uzaklıktaki kareleri de ekler
        pycolmap.match_sequential(vt, matching_options=esleme, pairing_options=pencere)
        cift_dosyasi = kok / "halka.txt"
        cift_dosyasi.write_text(_halka_ciftleri(adlar, komsu), encoding="utf-8")
        halka = pycolmap.ImportedPairingOptions()
        halka.match_list_path = cift_dosyasi
        pycolmap.match_image_pairs(vt, matching_options=esleme, pairing_options=halka)
    else:
        ilerleme("Bütün görüntü çiftleri eşleştiriliyor")
        pycolmap.match_exhaustive(vt, matching_options=esleme)
    sureler["eslestirme"] = time.perf_counter() - t0

    t0 = time.perf_counter()
    ilerleme("Kamera konumları ve 3B noktalar hesaplanıyor (artımlı SfM)")
    hat = pycolmap.IncrementalPipelineOptions()
    hat.min_model_size = 3      # varsayılan 10, az görüntülü denemeleri engeller
    hat.num_threads = is_parcacigi
    hat.random_seed = 0
    hat.ba_global_frames_ratio = hat.ba_global_points_ratio = 1.3  # model %30 büyüyünce global BA
    # Sürenin neredeyse tamamı BA'dadır ama yinelemeleri kısmak doğruluğu bozar: denemede kamera
    # açısı hatası 0.04 dereceden 68 dereceye çıktı. Bu yüzden yalnızca tekrar sayısı sınırlıdır.
    hat.ba_global_max_refinements = 2
    hat.ba_local_function_tolerance = hat.ba_global_function_tolerance = 1e-5
    tam_tur = all(g.f_kaynagi == "tam tur" for g in goruntuler)
    if tam_tur:
        hat.ba_refine_focal_length = hat.ba_refine_extra_params = False
        hat.mapper.abs_pose_refine_focal_length = hat.mapper.abs_pose_refine_extra_params = False
        hat.mapper.init_min_tri_angle = 8.0
    modeller = pycolmap.incremental_mapping(vt, resimler, model, options=hat)
    if not modeller:
        raise RuntimeError("COLMAP model kuramadı: görüntüler arasında yeterli ortak nokta yok. "
                           "Daha çok örtüşen ya da daha dokulu fotoğraflar gerekli.")
    rec = max(modeller.values(), key=lambda r: (r.num_reg_images(), r.num_points3D()))
    if tam_tur:
        ilerleme("Global bundle adjustment (odak uzaklığı serbest)")
        ba = pycolmap.BundleAdjustmentOptions()
        ba.refine_focal_length, ba.refine_extra_params, ba.print_summary = True, False, False
        pycolmap.bundle_adjustment(rec, ba)
        rec.update_point_3d_errors()
    sureler["sfm"] = time.perf_counter() - t0

    # MVS hattı (mvs_openmvs.py) son modeli ve görüntüleri çalışma klasöründen okur.
    son = kok / "model"
    shutil.rmtree(son, ignore_errors=True)
    son.mkdir()
    rec.write(son)

    noktalar = np.array([p.xyz for p in rec.points3D.values()]).reshape(-1, 3)
    renkler = np.array([p.color for p in rec.points3D.values()], dtype=np.uint8).reshape(-1, 3)
    pozlar = {}
    for i in sorted(rec.reg_image_ids(), key=lambda i: rec.image(i).name):
        im = rec.image(i)
        M = im.cam_from_world().matrix()
        pozlar[goruntuler[int(Path(im.name).stem)].ad] = (M[:, :3].copy(), M[:, 3].copy())
    f = float(np.mean([c.params[0] for c in rec.cameras.values()]))
    return Rekonstruksiyon(noktalar, renkler, pozlar, len(goruntuler),
                           ortalama_hata(rec), f, "colmap", sureler)
