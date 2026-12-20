"""
AŞAMA 2a - Görüntü ön işleme ve kamera iç parametreleri
========================================================

NE YAPAR?
    Fotoğrafı yükler, EXIF yönünü düzeltir, uzun kenarı en çok 1600 piksele indirir,
    ürün maskesini çıkarır, CLAHE ile kontrastı iyileştirir ve K matrisini tahmin eder.

NEDEN?
    * EXIF yönü: Telefonlar görüntüyü yan kaydedip "90 derece döndür" etiketi koyar.
      Düzeltilmezse genişlik/yükseklik ve asal nokta (cx, cy) yanlış olur.
    * Küçültme: SIFT'in süresi piksel sayısıyla artar; 1600 px yeterli ayrıntı verir.
    * CLAHE: Histogram eşitlemeyi görüntünün tamamında değil küçük karolarda yapar ve
      histogramı sınırlar (clip limit). Koyu bölgedeki doku belirginleşir, gürültü
      aşırı büyümez. Yalnızca özellik çıkarımında kullanılır; nokta renkleri
      orijinal görüntüden okunur.
    * Maske: Ürün dışındaki noktalar (özellikle döner tabla çekiminde) yanlış bilgi taşır.
      Alfa kanalı varsa maske odur. Yoksa ve görüntünün kenarı tamamen beyazsa, kenardan
      başlayan taşma doldurma (flood fill) ile beyaz zemin ayrılır. Maske biraz
      aşındırılır; çünkü siluet kenarındaki noktalar gerçek yüzey noktası değildir,
      kamera döndükçe yüzey üzerinde kayarlar.

MATEMATİK - İĞNE DELİĞİ (PINHOLE) MODELİ
    Dünya noktası X, kamera koordinatına Xc = R X + t ile geçer; piksele izdüşümü:

        s [u, v, 1]^T = K (R X + t),      K = [[f, 0, cx],
                                               [0, f, cy],
                                               [0, 0,  1]]

    f piksel cinsinden odak uzaklığıdır. EXIF'teki 35 mm eşdeğeri, 36 mm genişliğindeki
    film karesine göre verildiğinden:  f_px = f35 / 36 * max(w, h).
    EXIF yoksa f = 1.2 * max(w, h) alınır (yaklaşık 45 derecelik görüş açısı) ve bundle
    adjustment sırasında düzeltilir. cx, cy görüntü merkezidir.
"""
from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

import cv2
import numpy as np
from PIL import Image, ImageOps

UZANTILAR = {".jpg", ".jpeg", ".png", ".bmp", ".tif", ".tiff", ".webp"}
EXIF_IFD, EXIF_F35 = 0x8769, 0xA405


@dataclass
class Goruntu:
    """Ön işlenmiş tek görüntü."""
    ad: str
    bgr: np.ndarray            # renkli görüntü (nokta renkleri buradan okunur)
    gri: np.ndarray            # CLAHE uygulanmış gri görüntü (özellik çıkarımı için)
    maske: np.ndarray | None   # 255 = ürün, 0 = arka plan; None = maske yok
    K: np.ndarray              # 3x3 iç parametre matrisi
    f_kaynagi: str             # "EXIF" ya da "varsayım"


def k_tahmin(w: int, h: int, f35: float | None) -> tuple[np.ndarray, str]:
    """İç parametre matrisini EXIF'ten ya da 1.2*max(w,h) varsayımından kurar."""
    buyuk = max(w, h)
    f, kaynak = (f35 / 36.0 * buyuk, "EXIF") if f35 else (1.2 * buyuk, "varsayım")
    return np.array([[f, 0, w / 2], [0, f, h / 2], [0, 0, 1]], dtype=np.float64), kaynak


def beyaz_zemin_maskesi(bgr: np.ndarray, esik: int = 245) -> np.ndarray | None:
    """Kenar piksellerinin en az %95'i beyazsa kenara bağlı beyaz bölgeyi arka plan sayar."""
    beyaz = (bgr.min(axis=2) >= esik).astype(np.uint8)
    kenar = np.concatenate([beyaz[0], beyaz[-1], beyaz[:, 0], beyaz[:, -1]])
    if kenar.mean() < 0.95:
        return None
    # 1 piksellik beyaz çerçeve, tek noktadan başlatılan dolgunun tüm kenarı gezmesini sağlar.
    dolgu = cv2.copyMakeBorder(beyaz, 1, 1, 1, 1, cv2.BORDER_CONSTANT, value=1)
    cv2.floodFill(dolgu, None, (0, 0), 2)
    return np.where(dolgu[1:-1, 1:-1] == 2, 0, 255).astype(np.uint8)


def yukle(kaynak, ad: str | None = None, maks_kenar: int = 1600, clahe: bool = True,
          maskele: bool = True) -> Goruntu:
    """Dosya yolundan ya da açık dosyadan (Streamlit yüklemesi) görüntü okur."""
    with Image.open(kaynak) as ham:
        f35 = ham.getexif().get_ifd(EXIF_IFD).get(EXIF_F35)
        resim = ImageOps.exif_transpose(ham)
        saydam = "A" in resim.getbands() or "transparency" in resim.info
        resim = resim.convert("RGBA" if saydam else "RGB")
    if max(resim.size) > maks_kenar:
        oran = maks_kenar / max(resim.size)
        resim = resim.resize((round(resim.width * oran), round(resim.height * oran)),
                             Image.Resampling.LANCZOS)
    dizi = np.asarray(resim)
    maske = None
    if saydam:
        alfa = dizi[..., 3:].astype(np.float32) / 255
        dizi = (dizi[..., :3] * alfa + 255 * (1 - alfa)).round().astype(np.uint8)
        if alfa.min() < 0.5:
            maske = np.where(alfa[..., 0] > 0.5, 255, 0).astype(np.uint8)
    bgr = cv2.cvtColor(dizi, cv2.COLOR_RGB2BGR)
    if maskele and maske is None:
        maske = beyaz_zemin_maskesi(bgr)
    if not maskele:
        maske = None
    if maske is not None:
        maske = cv2.erode(maske, np.ones((7, 7), np.uint8), borderType=cv2.BORDER_CONSTANT,
                          borderValue=0)
    gri = cv2.cvtColor(bgr, cv2.COLOR_BGR2GRAY)
    if clahe:
        gri = cv2.createCLAHE(clipLimit=2.0, tileGridSize=(8, 8)).apply(gri)
    K, f_kaynagi = k_tahmin(bgr.shape[1], bgr.shape[0], float(f35) if f35 else None)
    return Goruntu(ad or Path(str(kaynak)).name, bgr, gri, maske, K, f_kaynagi)


def goruntu_yollari(klasor: str | Path, adim: int = 1) -> list[Path]:
    """Klasördeki görüntüleri ada göre sıralar ve her adim'ıncısını döndürür."""
    yollar = sorted(p for p in Path(klasor).iterdir() if p.suffix.lower() in UZANTILAR)
    if not yollar:
        raise FileNotFoundError(f"Klasörde görüntü yok: {klasor}")
    return yollar[::adim]


def klasorden_yukle(klasor: str | Path, adim: int = 1, **secenek) -> list[Goruntu]:
    return [yukle(p, **secenek) for p in goruntu_yollari(klasor, adim)]


def goruntu_yaz(yol: str | Path, bgr: np.ndarray) -> Path:
    """cv2.imwrite Windows'ta Türkçe karakterli yollarda başarısız olabildiği için
    görüntü bellekte kodlanıp dosyaya Python ile yazılır."""
    yol = Path(yol)
    yol.parent.mkdir(parents=True, exist_ok=True)
    secenek = [cv2.IMWRITE_JPEG_QUALITY, 97] if yol.suffix.lower() in (".jpg", ".jpeg") else []
    tamam, tampon = cv2.imencode(yol.suffix, bgr, secenek)
    if not tamam:
        raise RuntimeError(f"Görüntü kodlanamadı: {yol}")
    yol.write_bytes(tampon.tobytes())
    return yol
