"""
AŞAMA 2b - Özellik çıkarımı ve eşleştirme (SIFT / ORB)
=======================================================

NE YAPAR?
    Her görüntüde ayırt edici noktaları bulur, bunları betimler (descriptor), iki
    görüntünün betimleyicilerini eşleştirir ve eşleşmeleri epipolar geometriyle doğrular.

NEDEN?
    3B konum ancak aynı fiziksel noktanın en az iki görüntüdeki yeri biliniyorsa
    hesaplanabilir. Sonraki bütün aşamalar bu eşleşmelerin doğruluğuna dayanır.

SIFT
    Ölçek uzayı: L(x,y,s) = G(s) * I.  Aday noktalar Gauss farkının
    D = L(k s) - L(s) konum ve ölçekteki uç değerleridir. Baskın gradyan yönü atanır,
    4x4 hücre x 8 yön = 128 boyutlu gradyan histogramı çıkarılır. Ölçek ve dönmeye
    değişmezdir. Uzaklık ölçüsü L2'dir. Burada RootSIFT kullanılır: vektör L1 ile
    normalize edilip karekökü alınır; böylece L2 uzaklığı, histogramlar için daha uygun
    olan Hellinger uzaklığına dönüşür.

ORB
    Noktalar FAST köşe testiyle, yön ise yama ağırlık merkeziyle bulunur. Betimleyici
    (döndürülmüş BRIEF) 256 piksel çiftinin "hangisi parlak?" sonucudur: 256 bit.
    Uzaklık Hamming'dir (farklı bit sayısı). SIFT'ten çok hızlıdır, ama ölçek ve bakış
    açısı değişimine daha az dayanıklıdır.

ORAN TESTİ (Lowe) VE KARŞILIKLI KONTROL
    En yakın komşu d1, ikinci en yakın d2 ise yalnızca d1 < r * d2 olan eşleşme tutulur.
    Doğru eşleşme belirgin biçimde daha yakındır; tekrarlı dokuda d1 ile d2 yakın çıkar
    ve eşleşme reddedilir. Karşılıklı kontrol A'nın en iyisi B iken B'nin en iyisinin de
    A olmasını ister.

HIZLI UZAKLIK HESABI
    Birim vektörlerde ||a-b||^2 = 2 - 2 a.b olur. ORB bitleri -1/+1 yazılırsa
    Hamming = (256 - a.b) / 2 olur. Yani iki yöntemde de bütün uzaklıklar tek bir matris
    çarpımıyla bulunur; sonuç kaba kuvvet eşleştirici (BFMatcher) ile aynıdır.

GEOMETRİK DOĞRULAMA
    Görünüşü benzeyen ama yanlış eşleşmeler, x2^T F x1 = 0 epipolar kısıtını sağlayan en
    büyük grubu bulan RANSAC ile elenir (bkz. geometry.py).

TAM TURDAN ODAK UZAKLIĞI (tam_tur_odagi)
    Kamera ürüne bakarak dönüyorsa f iki görüntüden BELİRLENEMEZ: optik eksenler aynı noktada
    kesişir ve her f için epipolar kısıtı aynı derecede sağlayan bir E vardır (deneyde inlier
    oranı f = 1.2-9 kat aralığında hep 0.966 çıktı). Tahmin edilen dönme açısı ise f ile
    orantılı büyür. Fotoğrafların tam bir tur attığı biliniyorsa ardışık dönme açılarının
    toplamı 360 derece olmalıdır; bu koşulu sağlayan f ikiye bölme ile bulunur. Değer yalnızca
    BAŞLANGIÇTIR, bundle adjustment onu serbestçe düzeltir. ABO görüntüleri uzun odakla çekilip
    kırpıldığından gerçek f yaklaşık 4*max(w,h)'dir; 1.2 varsayımıyla SfM parçalanır ya da çarpılır.
"""
from __future__ import annotations

from dataclasses import dataclass

from typing import Callable

import cv2
import numpy as np

from . import geometry as geo
from .preprocessing import Goruntu

ORAN = 0.80
AZAMI_ACI = 45.0   # derece: tam turda eşleştirilecek en uzak kare


@dataclass
class Ozellik:
    xy: np.ndarray       # (N, 2) piksel konumları
    tanim: np.ndarray    # (N, D) float32, birim uzunluklu betimleyiciler
    yontem: str


def cikar(g: Goruntu, yontem: str = "sift", n_maks: int = 4000) -> Ozellik:
    """Görüntüden en güçlü n_maks özelliği çıkarır (maske varsa yalnızca ürün üzerinde)."""
    if yontem == "sift":
        dedektor = cv2.SIFT_create(nfeatures=n_maks, contrastThreshold=0.02)
    elif yontem == "orb":
        dedektor = cv2.ORB_create(nfeatures=n_maks, fastThreshold=10)
    else:
        raise ValueError(f"Bilinmeyen yöntem: {yontem} (sift ya da orb olmalı)")
    kp, d = dedektor.detectAndCompute(g.gri, g.maske)
    boyut = 128 if yontem == "sift" else 256
    if d is None or len(kp) == 0:
        return Ozellik(np.empty((0, 2)), np.empty((0, boyut), np.float32), yontem)
    if yontem == "sift":
        d = np.sqrt(d / np.maximum(d.sum(axis=1, keepdims=True), 1e-9))
    else:
        d = (np.unpackbits(d, axis=1).astype(np.float32) * 2 - 1) / 16.0  # sqrt(256) = 16
    xy = np.array([k.pt for k in kp], dtype=np.float64)
    return Ozellik(xy, d.astype(np.float32), yontem)


def _en_iyi_iki(S: np.ndarray) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    """Her satırda en büyük benzerliğin sırası, değeri ve ikinci en büyük değer."""
    satir = np.arange(len(S))
    idx = S.argmax(axis=1)
    en = S[satir, idx].copy()
    S[satir, idx] = -np.inf
    ikinci = S.max(axis=1)
    S[satir, idx] = en  # matris eski hâline döner
    return idx, en, ikinci


def eslestir(a: Ozellik, b: Ozellik, oran: float = ORAN) -> np.ndarray:
    """Oran testi + karşılıklı kontrol. (M, 2) boyutlu indeks çiftleri döndürür."""
    if len(a.xy) < 2 or len(b.xy) < 2:
        return np.empty((0, 2), dtype=np.int64)
    S = a.tanim @ b.tanim.T
    ij, en, ikinci = _en_iyi_iki(S)
    ji = S.argmax(axis=0)
    # Benzerlik -> uzaklık. SIFT: d = sqrt(2-2s) (L2).  ORB: d = 128(1-s) (Hamming).
    if a.yontem == "sift":
        d1, d2 = np.sqrt(np.maximum(2 - 2 * en, 0)), np.sqrt(np.maximum(2 - 2 * ikinci, 0))
    else:
        d1, d2 = 128 * (1 - en), 128 * (1 - ikinci)
    i = np.arange(len(ij))
    tut = (d1 < oran * d2) & (ji[ij] == i)
    return np.column_stack([i[tut], ij[tut]])


def geometrik_dogrula(p1: np.ndarray, p2: np.ndarray, esik: float = 1.5
                      ) -> tuple[np.ndarray | None, np.ndarray]:
    """RANSAC ile temel matris F. (F, inlier maskesi) döndürür."""
    if len(p1) < 8:
        return None, np.zeros(len(p1), bool)
    cv2.setRNGSeed(0)
    F, m = cv2.findFundamentalMat(p1, p2, cv2.FM_RANSAC, esik, 0.999)
    if F is None or F.shape != (3, 3):
        return None, np.zeros(len(p1), bool)
    return F, m.ravel().astype(bool)


def tur_penceresi(n: int, en_cok: int) -> int:
    """Tam turda her karenin eşleşeceği komşu sayısı: en çok en_cok kare ve en çok 45 derece.
    Uzak kareler ürünün farklı yüzlerini görür. Doku ürün çevresinde tekrar ediyorsa RANSAC'ı bile
    geçen YANLIŞ eşleşmeler verirler: terrazzo saksıda gerçek açı 80 derece iken 779 inlier ile
    -4 derece bulundu. Ölçümde tahmin 40 dereceye kadar doğru, 60 derecede bozuktu."""
    return max(1, min(en_cok, int(n * AZAMI_ACI / 360)))


def tam_tur_odagi(goruntuler: list[Goruntu]) -> float | None:
    """Ardışık karelerin dönme açıları toplamını 360 derece yapan f (piksel); bulunamazsa None."""
    n, buyuk = len(goruntuler), max(goruntuler[0].bgr.shape[:2])
    oz = [cikar(g, "sift", 1500) for g in goruntuler]
    noktalar = []
    for i in range(n):
        a, b = oz[i], oz[(i + 1) % n]
        m = eslestir(a, b)
        _, ok = geometrik_dogrula(a.xy[m[:, 0]], b.xy[m[:, 1]])
        if ok.sum() >= 20:
            noktalar.append((a.xy[m[ok, 0]], b.xy[m[ok, 1]]))
    if len(noktalar) < max(3, n // 3):
        return None

    def toplam_aci(f: float) -> float:
        K = goruntuler[0].K.copy()
        K[0, 0] = K[1, 1] = f
        acilar = []
        for p1, p2 in noktalar:
            E, ok = geo.essential_bul(p1, p2, K, K)
            if E is not None and ok.sum() >= 8:
                R = geo.poz_sec(E, geo.normalize_et(p1[ok], K), geo.normalize_et(p2[ok], K))[0]
                acilar.append(np.degrees(np.arccos(np.clip((np.trace(R) - 1) / 2, -1, 1))))
        return n * float(np.median(acilar)) if acilar else 0.0  # eksik çiftlere ortanca dayanır

    alt, ust = 0.7 * buyuk, 12.0 * buyuk
    if not toplam_aci(alt) < 360 < toplam_aci(ust):
        return None
    for _ in range(7):
        orta = (alt * ust) ** 0.5
        alt, ust = (orta, ust) if toplam_aci(orta) < 360 else (alt, orta)
    return (alt * ust) ** 0.5


def odak_baslat(goruntuler: list[Goruntu], sirali: bool, bildir: Callable[[str], None]) -> None:
    """EXIF'i olmayan tam tur çekiminde bütün görüntülerin K'sini tam_tur_odagi ile günceller."""
    if (not sirali or len(goruntuler) < 6 or any(g.f_kaynagi == "EXIF" for g in goruntuler)
            or len({g.bgr.shape for g in goruntuler}) > 1):
        return
    bildir("Odak uzaklığı tam tur koşulundan kestiriliyor")
    f = tam_tur_odagi(goruntuler)
    if f is None:
        bildir("Odak uzaklığı kestirilemedi; f = 1.2*max(w,h) kullanılacak")
        return
    bildir(f"Başlangıç odak uzaklığı: {f:.0f} px ({f / max(goruntuler[0].bgr.shape[:2]):.1f} x uzun kenar)")
    for g in goruntuler:
        g.K = g.K.copy()
        g.K[0, 0] = g.K[1, 1] = f
        g.f_kaynagi = "tam tur"


def eslesme_ciz(g1: Goruntu, g2: Goruntu, p1: np.ndarray, p2: np.ndarray,
                inlier: np.ndarray, baslik: str, en_cok: int = 250) -> np.ndarray:
    """İki görüntüyü yan yana koyar: yeşil = doğrulanmış, kırmızı = RANSAC'ın elediği."""
    h = max(g1.bgr.shape[0], g2.bgr.shape[0])
    tuval = np.full((h, g1.bgr.shape[1] + g2.bgr.shape[1], 3), 255, np.uint8)
    tuval[:g1.bgr.shape[0], :g1.bgr.shape[1]] = g1.bgr
    tuval[:g2.bgr.shape[0], g1.bgr.shape[1]:] = g2.bgr
    kayma = np.array([g1.bgr.shape[1], 0])
    rng = np.random.default_rng(0)
    for secim, renk in ((~inlier, (60, 60, 230)), (inlier, (60, 180, 40))):
        for k in rng.permutation(np.flatnonzero(secim))[:en_cok]:
            a, b = np.rint(p1[k]).astype(int), np.rint(p2[k] + kayma).astype(int)
            cv2.line(tuval, a.tolist(), b.tolist(), renk, 1, cv2.LINE_AA)
            cv2.circle(tuval, a.tolist(), 3, renk, -1, cv2.LINE_AA)
            cv2.circle(tuval, b.tolist(), 3, renk, -1, cv2.LINE_AA)
    serit = np.full((44, tuval.shape[1], 3), 255, np.uint8)
    cv2.putText(serit, baslik, (10, 30), cv2.FONT_HERSHEY_SIMPLEX, 0.8, (30, 30, 30), 2, cv2.LINE_AA)
    return np.vstack([serit, tuval])
