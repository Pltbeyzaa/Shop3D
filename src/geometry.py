"""
AŞAMA 3 - İki görüntü geometrisi
================================

NE YAPAR?
    Eşleşmelerden essential matrisi (E), ondan göreli kamera pozunu (R, t), pozdan da
    üçgenlemeyle 3B noktaları hesaplar. Geri izdüşüm hatasıyla sonucu ölçer.

EPİPOLAR KISIT
    X noktası, iki kamera merkezi C1, C2 ile bir düzlem oluşturur. Normalize koordinatta
    (x^ = K^-1 x) bu üç vektörün aynı düzlemde olması şudur:

        x2^^T E x1^ = 0,    E = [t]_x R          (essential matrix, 5 serbestlik derecesi)
        x2^T  F x1  = 0,    F = K^-T E K^-1      (fundamental matrix, 7 serbestlik derecesi)

    Dolayısıyla E = K^T F K. F piksellerle, E kalibre edilmiş ışınlarla çalışır.
    l2 = F x1, birinci görüntüdeki noktanın ikinci görüntüdeki epipolar doğrusudur:
    eşleşme bütün görüntüde değil, bu doğru üzerinde aranır.

RANSAC
    Rastgele en küçük örnek (E için 5 nokta) seçilir, model kurulur, modele uyan nokta
    sayısı (inlier) sayılır, en iyi model tutulur. Inlier oranı w, örnek boyu s ise p
    güven için gereken deneme:  N = log(1-p) / log(1 - w^s).
    w = 0.5, s = 5, p = 0.999 için N yaklaşık 218'dir.

E'DEN POZ: DÖRT ÇÖZÜM
    E = U diag(1,1,0) V^T ve W = [[0,-1,0],[1,0,0],[0,0,1]] ile
        R = U W V^T  ya da  U W^T V^T,     t = +u3 ya da -u3
    dört aday vardır. Yalnızca birinde noktalar İKİ kameranın da önündedir (derinlik > 0).
    Bu seçime cheirality testi denir. t'nin uzunluğu bulunamaz: ölçek belirsizdir.

DLT ÜÇGENLEME
    P = [R | t] ve x^ = (u, v, 1) için x^ ile PX paraleldir:
        u (P3 X) - P1 X = 0,    v (P3 X) - P2 X = 0
    Her görüntü iki satır verir; AX = 0 sisteminin ||X|| = 1 altındaki en küçük kareler
    çözümü, A^T A matrisinin en küçük özdeğerine ait özvektördür.

GERİ İZDÜŞÜM HATASI
    e = || x - pi(K (R X + t)) ||  piksel. Rekonstrüksiyonun temel kalite ölçüsüdür.
"""
from __future__ import annotations

from dataclasses import dataclass, field

import cv2
import numpy as np


@dataclass
class Rekonstruksiyon:
    """İki yöntemin (OpenCV ve pycolmap) ortak sonuç yapısı."""
    noktalar: np.ndarray                                 # (N, 3)
    renkler: np.ndarray                                  # (N, 3) RGB, 0-255
    pozlar: dict[str, tuple[np.ndarray, np.ndarray]]     # ad -> (R, t), dünya -> kamera
    n_goruntu: int
    hata_px: float                                       # ortalama geri izdüşüm hatası
    f_px: float                                          # iyileştirilmiş odak uzaklığı
    yontem: str
    sureler: dict[str, float] = field(default_factory=dict)

    @property
    def kamera_merkezleri(self) -> np.ndarray:
        """C = -R^T t : kameranın dünya koordinatındaki yeri."""
        return np.array([-R.T @ t for R, t in self.pozlar.values()]).reshape(-1, 3)

    def ozet(self) -> dict:
        return {"yontem": self.yontem, "goruntu": self.n_goruntu, "kamera": len(self.pozlar),
                "nokta": len(self.noktalar), "hata_px": round(self.hata_px, 3),
                "f_px": round(self.f_px, 1), "sure_s": round(sum(self.sureler.values()), 1)}


def normalize_et(xy: np.ndarray, K: np.ndarray) -> np.ndarray:
    """Pikselden normalize koordinata: x^ = K^-1 x."""
    return (xy - K[[0, 1], 2]) / K[[0, 1], [0, 1]]


def izdusur(X: np.ndarray, R: np.ndarray, t: np.ndarray, K: np.ndarray
            ) -> tuple[np.ndarray, np.ndarray]:
    """3B noktaları piksele izdüşürür. (piksel, derinlik) döndürür."""
    Xc = X @ R.T + t
    z = Xc[:, 2]
    guvenli = np.where(np.abs(z) < 1e-12, 1e-12, z)
    return Xc[:, :2] / guvenli[:, None] * K[[0, 1], [0, 1]] + K[[0, 1], 2], z


def geri_izdusum_hatasi(X, xy, R, t, K) -> np.ndarray:
    return np.linalg.norm(izdusur(X, R, t, K)[0] - xy, axis=1)


def carpim_matrisi(t: np.ndarray) -> np.ndarray:
    """[t]_x : [t]_x v = t x v olan ters simetrik matris."""
    x, y, z = np.ravel(t)
    return np.array([[0, -z, y], [z, 0, -x], [-y, x, 0]], dtype=np.float64)


def essential_bul(p1, p2, K1, K2, esik_px: float = 1.5) -> tuple[np.ndarray | None, np.ndarray]:
    """5 nokta algoritması + RANSAC. İki kameranın K'si farklı olabildiği için noktalar
    önce normalize edilir, piksel eşiği de ortalama odak uzaklığına bölünür."""
    if len(p1) < 8:
        return None, np.zeros(len(p1), bool)
    f = (K1[0, 0] + K2[0, 0]) / 2
    x1, x2 = normalize_et(p1, K1), normalize_et(p2, K2)
    cv2.setRNGSeed(0)
    # RANSAC'ın seçtiği 5 noktanın hepsi iki görüntüde de aynı yerdeyse (x1 = x2) denklem
    # belirsizdir ve OpenCV istisna fırlatır. Örnekleme sırası OpenCV içinde sabit olduğundan
    # noktalar karıştırılıp yeniden denenir; yine olmazsa çift elenir.
    rng, sira = np.random.default_rng(0), np.arange(len(p1))
    for _ in range(10):
        try:
            E, m = cv2.findEssentialMat(x1[sira], x2[sira], np.eye(3),
                                        method=cv2.RANSAC, prob=0.999, threshold=esik_px / f)
            break
        except cv2.error:
            sira = rng.permutation(len(p1))
    else:
        return None, np.zeros(len(p1), bool)
    if E is None or E.shape[0] < 3:
        return None, np.zeros(len(p1), bool)
    ic = np.zeros(len(p1), bool)
    ic[sira] = m.ravel().astype(bool)
    return E[:3], ic


def e_ayristir(E: np.ndarray) -> list[tuple[np.ndarray, np.ndarray]]:
    """E matrisinden dört (R, t) adayı (SVD ile)."""
    U, _, Vt = np.linalg.svd(E)
    W = np.array([[0, -1, 0], [1, 0, 0], [0, 0, 1]], dtype=np.float64)
    adaylar = []
    for Wi in (W, W.T):
        R = U @ Wi @ Vt
        R = R * np.sign(np.linalg.det(R))  # dönme matrisinde det = +1 olmalı
        adaylar += [(R, U[:, 2]), (R, -U[:, 2])]
    return adaylar


def ucgenle(gozlem: list[np.ndarray], pozlar: list[tuple[np.ndarray, np.ndarray]]) -> np.ndarray:
    """Çok görüntülü DLT. gozlem[k]: k. kamerada (N, 2) normalize koordinat; noktanın
    görünmediği yerler NaN. Her noktanın 4x4'lük A^T A matrisi biriktirilir."""
    M = np.zeros((len(gozlem[0]), 4, 4))
    for x, (R, t) in zip(gozlem, pozlar):
        P = np.column_stack([R, t])
        gor = np.isfinite(x[:, 0])
        for k in (0, 1):
            a = x[gor, k, None] * P[2] - P[k]
            M[gor] += a[:, :, None] * a[:, None, :]
    _, V = np.linalg.eigh(M)           # özdeğerler küçükten büyüğe sıralıdır
    X = V[:, :, 0]
    w = np.where(np.abs(X[:, 3]) < 1e-12, 1e-12, X[:, 3])
    return X[:, :3] / w[:, None]


def poz_sec(E, x1, x2) -> tuple[np.ndarray, np.ndarray, np.ndarray, list[int]]:
    """Cheirality testi: dört adaydan en çok noktayı iki kameranın önüne koyanı seçer.
    x1, x2 normalize koordinattır. (R, t, önde maskesi, dört adayın oyları) döndürür."""
    sonuc, oylar = [], []
    birim = (np.eye(3), np.zeros(3))
    for R, t in e_ayristir(E):
        X = ucgenle([x1, x2], [birim, (R, t)])
        onde = (X[:, 2] > 0) & ((X @ R.T + t)[:, 2] > 0)
        sonuc.append((R, t, onde))
        oylar.append(int(onde.sum()))
    return (*sonuc[int(np.argmax(oylar))], oylar)


def ucgenleme_acisi(X: np.ndarray, C1: np.ndarray, C2: np.ndarray) -> np.ndarray:
    """X noktasından iki kamera merkezine giden ışınlar arasındaki açı (derece).
    Açı küçükse ışınlar neredeyse paraleldir ve derinlik güvenilmezdir."""
    a, b = C1 - X, C2 - X
    c = (a * b).sum(1) / np.maximum(np.linalg.norm(a, axis=1) * np.linalg.norm(b, axis=1), 1e-12)
    return np.degrees(np.arccos(np.clip(c, -1, 1)))


def f_matrisi(E, K1, K2) -> np.ndarray:
    """F = K2^-T E K1^-1."""
    F = np.linalg.inv(K2).T @ E @ np.linalg.inv(K1)
    return F / np.linalg.norm(F)


def epipolar_ciz(bgr1, bgr2, p1, p2, F, n: int = 14) -> np.ndarray:
    """Solda noktalar, sağda l2 = F x1 doğruları. Nokta kendi renkli doğrusuna düşmelidir."""
    rng = np.random.default_rng(3)
    sol, sag = bgr1.copy(), bgr2.copy()
    h2, w2 = sag.shape[:2]
    for sira, k in enumerate(rng.permutation(len(p1))[:n]):
        ton = np.uint8([[[sira * 180 // n, 230, 200]]])
        renk = cv2.cvtColor(ton, cv2.COLOR_HSV2BGR)[0, 0].tolist()
        a, b, c = F @ np.append(p1[k], 1)
        if abs(b) > 1e-12 and abs(a / b) < 50:
            uc1, uc2 = (0, round(-c / b)), (w2, round(-(c + a * w2) / b))
        else:  # dikeye yakın doğru
            uc1, uc2 = (round(-c / a), 0), (round(-(c + b * h2) / a), h2)
        cv2.line(sag, uc1, uc2, renk, 2, cv2.LINE_AA)
        for resim, p in ((sol, p1[k]), (sag, p2[k])):
            merkez = np.rint(p).astype(int).tolist()
            cv2.circle(resim, merkez, 8, renk, -1, cv2.LINE_AA)
            cv2.circle(resim, merkez, 8, (20, 20, 20), 2, cv2.LINE_AA)
    h = max(sol.shape[0], h2)
    yan = [cv2.copyMakeBorder(r, 0, h - r.shape[0], 0, 0, cv2.BORDER_CONSTANT, value=(255,) * 3)
           for r in (sol, sag)]
    return np.hstack(yan)
