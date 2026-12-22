"""
AŞAMA 10b - Gerçek modele göre doğruluk (sentetik GSO görüntüleri için)
=====================================================================

NE YAPAR?
    Render'dan gelen GERÇEK kamera pozları ve taranmış GERÇEK mesh elimizdeyken iki şeyi ölçer:
      1. Kamera açı hatası: her kamera çifti için tahmin edilen ve gerçek göreli dönme arasındaki
         açı farkı, bütün çiftlerin ortalaması (derece). Galeri kapısıyla aynı sınır: < 1°.
      2. Yüzey doğruluğu: bizim mesh'i taranmış mesh'e hizalar ve aradaki uzaklığı ürün boyutuna
         (gerçek mesh'in sınır kutusu köşegeni) oranla verir.

NEDEN ÖLÇEK DE BULUNUYOR?
    Fotoğraflardan yapılan rekonstrüksiyonun ölçeği belirsizdir: kameraları ve noktaları aynı
    katsayıyla büyütmek görüntüleri değiştirmez. Bu yüzden hizalama bir benzerlik dönüşümüdür
    (s, R, t): y = s R x + t.

YÖNTEM
    a) Başlangıç: Umeyama (1991). Kamera merkezleri iki tarafta da bilinir (C = -R^T t). İki nokta
       kümesinin ağırlık merkezleri çıkarılır, kovaryans Σ = (1/n) Σ (y_i - ȳ)(x_i - x̄)^T'nin
       SVD'si Σ = U D V^T alınır; R = U S V^T (S yansımayı önler), s = iz(D S) / σ_x²,
       t = ȳ - s R x̄. Kapalı biçimli, en küçük kareler anlamında en iyi çözüm.
    b) İnce ayar: ölçekli ICP. Bizim yüzeyden örneklenen her noktaya gerçek yüzeydeki en yakın nokta
       eşlenir, en uzak %10'luk eşler (gerçekte olmayan parçalar) atılır, Umeyama yeniden çözülür;
       değişim durana kadar yinelenir.
    c) Uzaklık: iki yüzeyden de yoğun örnek alınır.
       - doğruluk (bizim -> gerçek): ürettiğimiz yüzey gerçeğe ne kadar yakın?
       - tamlık (gerçek -> bizim): gerçek yüzeyin ne kadarını kapsadık?
       Ortalama ve %90'lık değer, köşegene oranla (yüzde) raporlanır.
"""
from __future__ import annotations

import numpy as np
from scipy.spatial import cKDTree


def umeyama(x: np.ndarray, y: np.ndarray, olcek: bool = True) -> tuple[float, np.ndarray, np.ndarray]:
    """y ≈ s R x + t olacak (s, R, t). x, y: (n, 3)."""
    mx, my = x.mean(0), y.mean(0)
    xc, yc = x - mx, y - my
    sigma = yc.T @ xc / len(x)
    U, D, Vt = np.linalg.svd(sigma)
    S = np.eye(3)
    if np.linalg.det(U) * np.linalg.det(Vt) < 0:
        S[2, 2] = -1
    R = U @ S @ Vt
    s = float(np.trace(np.diag(D) @ S) / (xc ** 2).sum(1).mean()) if olcek else 1.0
    return s, R, my - s * R @ mx


def uygula(p: np.ndarray, s: float, R: np.ndarray, t: np.ndarray) -> np.ndarray:
    return s * p @ R.T + t


def poz_hatasi(tahmin: dict[str, tuple[np.ndarray, np.ndarray]], gercek: dict[str, np.ndarray]) -> float:
    """Ortak kameraların bütün çiftlerinde göreli dönme farkının ortalaması (derece).
    tahmin: ad -> (R, t) dünya->kamera; gercek: ad -> R (OpenCV kuralı, dünya->kamera)."""
    ad = [a for a in tahmin if a in gercek]
    Rt = np.array([tahmin[a][0] for a in ad])
    Rg = np.array([gercek[a] for a in ad])
    i, j = np.triu_indices(len(ad), 1)
    # göreli dönme Ri Rj^T; fark = (Ri Rj^T)_tahmin^T (Ri Rj^T)_gerçek
    gt = Rt[i] @ np.transpose(Rt[j], (0, 2, 1))
    gg = Rg[i] @ np.transpose(Rg[j], (0, 2, 1))
    iz = np.einsum("nij,nij->n", gt, gg)           # iz(A^T B)
    return float(np.degrees(np.arccos(np.clip((iz - 1) / 2, -1, 1))).mean())


def yuzey_dogrulugu(bizim, gercek, C_bizim: np.ndarray, C_gercek: np.ndarray,
                    n_ornek: int = 200_000, tekrar: int = 30, kirp: float = 0.9) -> dict:
    """bizim, gercek: trimesh.Trimesh. C_*: aynı sırada kamera merkezleri (n, 3)."""
    s, R, t = umeyama(C_bizim, C_gercek)
    baslangic = (s, R, t)
    rng = np.random.default_rng(0)
    G = gercek.sample(n_ornek * 2, seed=1) if _seed_var(gercek) else gercek.sample(n_ornek * 2)
    B = bizim.sample(n_ornek, seed=2) if _seed_var(bizim) else bizim.sample(n_ornek)
    agac_g = cKDTree(G)
    kosegen = float(np.linalg.norm(gercek.bounds[1] - gercek.bounds[0]))

    alt = B[rng.choice(len(B), min(30_000, len(B)), replace=False)]
    onceki = np.inf
    for _ in range(tekrar):
        p = uygula(alt, s, R, t)
        d, k = agac_g.query(p)
        tut = d <= np.quantile(d, kirp)
        s, R, t = umeyama(alt[tut], G[k[tut]])
        ort = float(d[tut].mean())
        if abs(onceki - ort) < 1e-6 * kosegen:
            break
        onceki = ort

    Bh = uygula(B, s, R, t)
    d_dogru = agac_g.query(Bh)[0]
    d_tam = cKDTree(Bh).query(G)[0]
    yuzde = lambda v: float(100 * v / kosegen)  # noqa: E731
    return {
        "kosegen_m": kosegen,
        "dogruluk_ort_yuzde": yuzde(d_dogru.mean()), "dogruluk_p90_yuzde": yuzde(np.quantile(d_dogru, 0.9)),
        "tamlik_ort_yuzde": yuzde(d_tam.mean()), "tamlik_p90_yuzde": yuzde(np.quantile(d_tam, 0.9)),
        "dogruluk_ort_mm": float(1000 * d_dogru.mean()), "dogruluk_p90_mm": float(1000 * np.quantile(d_dogru, 0.9)),
        "olcek": s, "baslangic_olcek": baslangic[0],
        "icp_donme_duzeltmesi_der": float(np.degrees(np.arccos(np.clip((np.trace(R @ baslangic[1].T) - 1) / 2, -1, 1)))),
    }


def _seed_var(mesh) -> bool:
    import inspect
    return "seed" in inspect.signature(mesh.sample).parameters
