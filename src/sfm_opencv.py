"""
AŞAMA 4A - Kendi artımlı (incremental) SfM hattımız
====================================================

NE YAPAR?
    Kütüphanelerin arka planda yaptığı işi açıkça gösterir:
    eşleştirme -> izler (track) -> başlangıç çifti -> PnP ile kamera ekleme ->
    üçgenleme -> filtreleme -> bundle adjustment.

ADIMLAR
    1. EŞLEŞTİRME: Görüntü çiftleri eşleştirilir, E matrisi RANSAC ile kestirilip yanlış
       eşleşmeler atılır.
    2. İZLER: "A'daki 5 = B'deki 9" ve "B'deki 9 = C'deki 2" ise üçü aynı fiziksel
       noktadır. Eşleşmeler bir çizgenin kenarı sayılır, bağlı bileşenler izleri verir.
       Aynı görüntüde iki farklı noktası olan iz çelişkilidir ve atılır.
    3. BAŞLANGIÇ ÇİFTİ: Çok inlier ve yeterli üçgenleme açısı birlikte aranır. Ardışık iki
       karede inlier çoktur ama açı küçüktür; derinlik belirsiz kalır.
    4. PnP: 3B'si bilinen noktaların yeni görüntüdeki yerlerinden kamera pozu bulunur:
           min_{R,t}  toplam_j || x_j - pi(K (R X_j + t)) ||^2
       En az 3 nokta (P3P) yeter; RANSAC yanlış eşleşmeleri ayıklar.
    5. ÜÇGENLEME: En az iki kayıtlı kamerada görünen yeni izler DLT ile 3B'ye çevrilir.
    6. FİLTRE: Derinlik > 0, geri izdüşüm hatası < eşik, üçgenleme açısı > 2 derece.
    7. BUNDLE ADJUSTMENT: Bütün kameralar, noktalar ve ortak f birlikte iyileştirilir:
           min  toplam_ij  rho( || x_ij - pi(f, R_i, t_i, X_j) ||^2 )
       Artımlı eklemede biriken kayma (drift) böyle dağıtılır.

BA NEDEN SEYREK JACOBIAN İSTER?
    Bir gözlemin hatası yalnızca bir kameraya (6 parametre), bir noktaya (3) ve f'ye (1)
    bağlıdır. 36 kamera ve 5000 nokta için 15 000'den çok sütun varken satır başına yalnızca
    10 eleman sıfırdan farklıdır. Bu yapı scipy'ye bildirilince türevler gruplanarak
    birkaç fonksiyon çağrısıyla hesaplanır ve sistem seyrek çözücüyle (LSMR) çözülür.

ODAK UZAKLIĞI İKİ AŞAMADA
    f başlangıcı tam tur koşulundan geldiyse model büyürken sabit tutulur, son BA'larda serbest
    bırakılır. Az kameralı erken BA'lar f ile kamera uzaklığını ayırt edemez.

BELİRSİZLİK (GAUGE)
    Bütün sahneyi döndürmek, taşımak ya da ölçeklemek hatayı değiştirmez. İlk kamera sabit
    tutularak dönme ve öteleme belirlenir; ölçek keyfi kalır.
"""
from __future__ import annotations

import time
from concurrent.futures import ThreadPoolExecutor
from typing import Callable

import cv2
import numpy as np
from scipy.optimize import least_squares
from scipy.sparse import coo_matrix
from scipy.sparse.csgraph import connected_components

from . import features, geometry as geo
from .geometry import Rekonstruksiyon
from .preprocessing import Goruntu

HATA_ESIGI = 4.0       # piksel: gözlem filtresi ve PnP RANSAC
MIN_ACI = 2.0          # derece: üçgenleme açısı
MIN_PNP = 15           # bir görüntüyü eklemek için en az inlier
MIN_CIFT = 20          # geçerli sayılan görüntü çifti için en az inlier
SIRALI_ESIK = 40       # bundan çok görüntüde yalnızca komşu kareler eşleştirilir
PENCERE = 5            # sıralı çekimde her kare çevresindeki en çok +-5 kareyle (en çok 45 derece) eşleşir


def cift_listesi(n: int, sirali: bool) -> list[tuple[int, int]]:
    """Sırasız çekimde bütün çiftler; döner tabla turunda halka şeklinde komşu kareler
    (son kare ilk kareyle de eşleşir). 36 karede 630 çift yerine 144 çift."""
    if not sirali:
        return [(i, j) for i in range(n) for j in range(i + 1, n)]
    return sorted({tuple(sorted((i, (i + d) % n))) for i in range(n) for d in range(1, features.tur_penceresi(n, PENCERE) + 1)})


def izleri_kur(xy: list[np.ndarray], eslesmeler: dict) -> np.ndarray:
    """(görüntü x iz) tablosu: T[i, k] = k. izin i. görüntüdeki nokta sırası, yoksa -1."""
    bas = np.concatenate([[0], np.cumsum([len(p) for p in xy])])
    kenar = np.vstack([m + [bas[i], bas[j]] for (i, j), m in eslesmeler.items()])
    N = bas[-1]
    _, etiket = connected_components(
        coo_matrix((np.ones(len(kenar)), (kenar[:, 0], kenar[:, 1])), shape=(N, N)), directed=False)
    dugum = np.unique(kenar)                       # en az bir eşleşmesi olan noktalar
    gor = np.searchsorted(bas, dugum, side="right") - 1
    _, iz = np.unique(etiket[dugum], return_inverse=True)
    T = np.full((len(xy), iz.max() + 1), -1, dtype=np.int64)
    sayac = np.zeros(T.shape, dtype=np.int32)
    np.add.at(sayac, (gor, iz), 1)
    T[gor, iz] = dugum - bas[gor]
    return T[:, sayac.max(axis=0) == 1]            # çelişkili izler atılır


class ArtimliSfM:
    def __init__(self, goruntuler: list[Goruntu], yontem: str = "sift", n_ozellik: int = 4000,
                 ba: bool = True, ilerleme: Callable[[str], None] = lambda m: None,
                 sirali: bool | None = None):
        self.sirali = len(goruntuler) > SIRALI_ESIK if sirali is None else sirali
        self.g, self.yontem, self.n_ozellik = goruntuler, yontem, n_ozellik
        self.ba_acik, self.bildir = ba, ilerleme
        self.K = [g.K.copy() for g in goruntuler]
        # Aynı boyuttaki görüntüler tek kameradan gelmiş sayılır ve ortak f iyileştirilir.
        self.ortak_f = len({g.bgr.shape for g in goruntuler}) == 1
        if self.ortak_f:
            K = np.median(self.K, axis=0)
            self.K = [K.copy() for _ in goruntuler]
        self.poz: dict[int, tuple[np.ndarray, np.ndarray]] = {}
        self.sureler: dict[str, float] = {}

    # ---------- 1-2: özellikler, eşleşmeler, izler ----------
    def eslestir(self) -> None:
        t0 = time.perf_counter()
        features.odak_baslat(self.g, self.sirali, self.bildir)
        if self.ortak_f:
            self.K = [g.K.copy() for g in self.g]
        self.bildir(f"{self.yontem.upper()} özellikleri çıkarılıyor ({len(self.g)} görüntü)")
        with ThreadPoolExecutor(4) as h:
            oz = list(h.map(lambda g: features.cikar(g, self.yontem, self.n_ozellik), self.g))
        self.sureler["ozellik"] = time.perf_counter() - t0

        t0 = time.perf_counter()
        ciftler = cift_listesi(len(self.g), self.sirali)
        self.bildir(f"{len(ciftler)} görüntü çifti eşleştiriliyor")

        def isle(c):
            i, j = c
            m = features.eslestir(oz[i], oz[j])
            if len(m) < MIN_CIFT:
                return c, None, None
            E, ok = geo.essential_bul(oz[i].xy[m[:, 0]], oz[j].xy[m[:, 1]], self.K[i], self.K[j], 2.0)
            return (c, E, m[ok]) if E is not None and ok.sum() >= MIN_CIFT else (c, None, None)

        with ThreadPoolExecutor(4) as h:
            sonuc = [s for s in h.map(isle, ciftler) if s[1] is not None]
        self.sureler["eslestirme"] = time.perf_counter() - t0
        if not sonuc:
            raise RuntimeError("Görüntüler arasında yeterli eşleşme yok. Daha çok örtüşen ya da "
                               "daha dokulu fotoğraflar gerekli.")
        self.E = {c: E for c, E, _ in sonuc}
        self.esl = {c: m for c, _, m in sonuc}
        self.T = izleri_kur([o.xy for o in oz], self.esl)
        # Gözlem tablosu: piksel konumu (görüntü x iz x 2); görünmeyenler NaN.
        self.obs = np.full((*self.T.shape, 2), np.nan)
        for i, o in enumerate(oz):
            v = self.T[i] >= 0
            self.obs[i, v] = o.xy[self.T[i, v]]
        self.X = np.full((self.T.shape[1], 3), np.nan)

    # ---------- 3: başlangıç çifti ----------
    def baslat(self) -> None:
        en_iyi, en_puan = None, 0.0
        for c in sorted(self.esl, key=lambda c: -len(self.esl[c]))[:60]:
            i, j = c
            ortak = np.flatnonzero(np.isfinite(self.obs[i, :, 0]) & np.isfinite(self.obs[j, :, 0]))
            if len(ortak) < MIN_CIFT:
                continue
            x1, x2 = self._norm(i, ortak), self._norm(j, ortak)
            R, t, onde, _ = geo.poz_sec(self.E[c], x1, x2)
            if onde.sum() < MIN_CIFT:
                continue
            X = geo.ucgenle([x1[onde], x2[onde]], [(np.eye(3), np.zeros(3)), (R, t)])
            aci = np.median(geo.ucgenleme_acisi(X, np.zeros(3), -R.T @ t))
            # 15 dereceye kadar açı ödüllendirilir, sonrası inlier sayısına bırakılır.
            puan = onde.sum() * min(aci / 15.0, 1.0) ** 2
            if puan > en_puan:
                en_iyi, en_puan = (i, j, R, t), puan
        if en_iyi is None:
            raise RuntimeError("Başlangıç için yeterli eşleşme ve açıya sahip görüntü çifti yok.")
        i, j, R, t = en_iyi
        self.poz = {i: (np.eye(3), np.zeros(3)), j: (R, t)}
        self.bildir(f"Başlangıç çifti: {self.g[i].ad} - {self.g[j].ad}")
        self.ucgenle_yeni()

    def _norm(self, i: int, izler) -> np.ndarray:
        return geo.normalize_et(self.obs[i, izler], self.K[i])

    # ---------- 5-6: üçgenleme ve filtre ----------
    def _kalite(self, X: np.ndarray, izler: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
        """Her (kayıtlı kamera, iz) için hata (görünmüyorsa NaN) ve izin en büyük açısı."""
        kam = list(self.poz)
        hata = np.full((len(kam), len(izler)), np.nan)
        isin = np.full((len(kam), len(izler), 3), np.nan)
        for a, i in enumerate(kam):
            R, t = self.poz[i]
            p, z = geo.izdusur(X, R, t, self.K[i])
            e = np.linalg.norm(p - self.obs[i, izler], axis=1)   # gözlem yoksa NaN kalır
            hata[a] = np.where(np.isfinite(e) & (z <= 0), np.inf, e)
            v = -R.T @ t - X
            v /= np.maximum(np.linalg.norm(v, axis=1, keepdims=True), 1e-12)
            isin[a] = np.where((hata[a] < HATA_ESIGI)[:, None], v, np.nan)
        en_kucuk_cos = np.ones(len(izler))
        for a in range(len(kam) - 1):
            c = np.einsum("nk,mnk->mn", isin[a], isin[a + 1:])
            en_kucuk_cos = np.fmin(en_kucuk_cos, np.fmin.reduce(c, axis=0))
        return hata, np.degrees(np.arccos(np.clip(en_kucuk_cos, -1, 1)))

    def ucgenle_yeni(self) -> None:
        """Henüz 3B'si olmayan ve en az iki kayıtlı kamerada görünen izleri üçgenler."""
        kam = list(self.poz)
        gorulme = np.isfinite(self.obs[kam, :, 0]).sum(axis=0)
        izler = np.flatnonzero(np.isnan(self.X[:, 0]) & (gorulme >= 2))
        if len(izler) == 0:
            return
        X = geo.ucgenle([self._norm(i, izler) for i in kam], [self.poz[i] for i in kam])
        hata, aci = self._kalite(X, izler)
        iyi = (np.nanmax(hata, axis=0) < HATA_ESIGI) & (aci > MIN_ACI)
        self.X[izler[iyi]] = X[iyi]

    def filtrele(self) -> None:
        """Hatalı gözlemleri siler; iki gözlemi ya da yeterli açısı kalmayan noktayı atar."""
        izler = np.flatnonzero(np.isfinite(self.X[:, 0]))
        if len(izler) == 0:
            return
        hata, aci = self._kalite(self.X[izler], izler)
        for a, i in enumerate(self.poz):
            self.obs[i, izler[hata[a] >= HATA_ESIGI]] = np.nan    # NaN >= eşik yanlıştır
        kotu = ((hata < HATA_ESIGI).sum(axis=0) < 2) | (aci <= MIN_ACI)
        self.X[izler[kotu]] = np.nan

    # ---------- 4: PnP ----------
    def kamera_ekle(self, i: int) -> bool:
        izler = np.flatnonzero(np.isfinite(self.X[:, 0]) & np.isfinite(self.obs[i, :, 0]))
        if len(izler) < MIN_PNP:
            return False
        cv2.setRNGSeed(0)
        tamam, rv, tv, ic = cv2.solvePnPRansac(
            self.X[izler], self.obs[i, izler], self.K[i], None, iterationsCount=1000,
            reprojectionError=HATA_ESIGI * 1.5, confidence=0.999, flags=cv2.SOLVEPNP_EPNP)
        if not tamam or ic is None or len(ic) < max(MIN_PNP, 0.25 * len(izler)):
            return False
        ic = ic.ravel()
        rv, tv = cv2.solvePnPRefineLM(self.X[izler[ic]], self.obs[i, izler[ic]], self.K[i], None, rv, tv)
        self.poz[i] = (cv2.Rodrigues(rv)[0], tv.ravel())
        return True

    # ---------- 7: bundle adjustment ----------
    def bundle_adjustment(self, maks_adim: int, en_cok_iz: int, f_serbest: bool) -> None:
        """BA en uzun en_cok_iz izle yapılır: pozları en çok onlar belirler. Kalan noktalar silinir
        ve iyileşmiş kameralarla yeniden üçgenlenir (bkz. _iyilestir)."""
        kam = list(self.poz)
        izler = np.flatnonzero(np.isfinite(self.X[:, 0]))
        if len(izler) > en_cok_iz:
            uzunluk = np.isfinite(self.obs[np.ix_(kam, izler)][:, :, 0]).sum(axis=0)
            izler = np.sort(izler[np.argsort(-uzunluk, kind="stable")[:en_cok_iz]])
        if len(kam) < 2 or len(izler) < 10:
            return
        gk, gn = np.nonzero(np.isfinite(self.obs[np.ix_(kam, izler)][:, :, 0]))
        hedef = self.obs[np.array(kam)[gk], izler[gn]]
        fk = np.array([self.K[i][0, 0] for i in kam])
        c = np.array([self.K[i][[0, 1], 2] for i in kam])[gk]
        nk, nn = len(kam), len(izler)
        # Parametreler: [f çarpanı | kamera 1..nk-1 (rvec, t) | noktalar]. Kamera 0 sabittir.
        sabit = np.concatenate([cv2.Rodrigues(self.poz[kam[0]][0])[0].ravel(), self.poz[kam[0]][1]])
        p0 = np.concatenate(
            [[1.0]] + [np.concatenate([cv2.Rodrigues(self.poz[i][0])[0].ravel(), self.poz[i][1]])
                       for i in kam[1:]] + [self.X[izler].ravel()])
        nb = 1 + 6 * (nk - 1)

        def ac(p):
            return p[0], np.vstack([sabit, p[1:nb].reshape(-1, 6)]), p[nb:].reshape(-1, 3)

        def artik(p):
            s, kp, X = ac(p)
            s = s if f_serbest else 1.0
            R = np.array([cv2.Rodrigues(r)[0] for r in kp[:, :3]])
            Xc = np.einsum("nij,nj->ni", R[gk], X[gn]) + kp[gk, 3:]
            z = np.where(np.abs(Xc[:, 2]) < 1e-9, 1e-9, Xc[:, 2])
            return (Xc[:, :2] / z[:, None] * (s * fk[gk])[:, None] + c - hedef).ravel()

        # Jacobian'ın seyreklik deseni (satır: gözlem x/y, sütun: parametre)
        sat, sut = [], []
        r = np.arange(len(gk))
        for e in (0, 1):
            if f_serbest:
                sat.append(2 * r + e), sut.append(np.zeros_like(r))
            hk = gk > 0
            for d in range(6):
                sat.append(2 * r[hk] + e), sut.append(1 + 6 * (gk[hk] - 1) + d)
            for d in range(3):
                sat.append(2 * r + e), sut.append(nb + 3 * gn + d)
        sat, sut = np.concatenate(sat), np.concatenate(sut)
        desen = coo_matrix((np.ones(len(sat), dtype=np.int8), (sat, sut)), shape=(2 * len(r), len(p0)))

        cozum = least_squares(artik, p0, jac_sparsity=desen.tocsr(), method="trf", x_scale="jac",
                              loss="soft_l1", f_scale=1.0, ftol=1e-4, xtol=1e-6, max_nfev=maks_adim,
                              tr_solver="lsmr", tr_options={"maxiter": 150})
        s, kp, X = ac(cozum.x)
        if f_serbest:
            for K in self.K:
                K[0, 0] *= s
                K[1, 1] *= s
        for i, v in zip(kam, kp):
            self.poz[i] = (cv2.Rodrigues(v[:3])[0], v[3:].copy())
        self.X[:] = np.nan
        self.X[izler] = X

    # ---------- bütün hat ----------
    def calistir(self) -> Rekonstruksiyon:
        self.eslestir()
        t0 = time.perf_counter()
        self.baslat()
        self._iyilestir()
        son_ba = len(self.poz)
        while len(self.poz) < len(self.g):
            var = np.isfinite(self.X[:, 0])
            adaylar = sorted((i for i in range(len(self.g)) if i not in self.poz),
                             key=lambda i: -int((var & np.isfinite(self.obs[i, :, 0])).sum()))
            eklenen = next((i for i in adaylar if self.kamera_ekle(i)), None)
            if eklenen is None:
                break
            self.bildir(f"Kamera eklendi: {self.g[eklenen].ad} ({len(self.poz)}/{len(self.g)})")
            self.ucgenle_yeni()
            if len(self.poz) >= son_ba * 1.25:     # model %25 büyüdükçe global BA
                self._iyilestir()
                son_ba = len(self.poz)
        for _ in range(2):
            self._iyilestir(30, 4000, son=True)
        self.sureler["sfm"] = time.perf_counter() - t0
        return self._sonuc()

    def _iyilestir(self, adim: int = 12, en_cok_iz: int = 1500, son: bool = False) -> None:
        if self.ba_acik:
            self.bildir(f"Bundle adjustment ({len(self.poz)} kamera)")
            f_serbest = self.ortak_f and (son or self.g[0].f_kaynagi != "tam tur")
            self.bundle_adjustment(adim, en_cok_iz, f_serbest)
        self.filtrele()
        self.ucgenle_yeni()

    def _sonuc(self) -> Rekonstruksiyon:
        izler = np.flatnonzero(np.isfinite(self.X[:, 0]))
        if len(izler) == 0:
            raise RuntimeError("Filtrelerden geçen 3B nokta kalmadı.")
        X = self.X[izler]
        hata, _ = self._kalite(X, izler)
        # Renk: noktanın görüldüğü kameralardaki piksel renklerinin ortalaması
        toplam, sayi = np.zeros((len(izler), 3)), np.zeros(len(izler))
        for i in self.poz:
            v = np.flatnonzero(np.isfinite(self.obs[i, izler, 0]))
            xy = np.rint(self.obs[i, izler[v]]).astype(int)
            h, w = self.g[i].bgr.shape[:2]
            toplam[v] += self.g[i].bgr[xy[:, 1].clip(0, h - 1), xy[:, 0].clip(0, w - 1), ::-1]
            sayi[v] += 1
        renk = np.rint(toplam / sayi[:, None]).astype(np.uint8)
        pozlar = {self.g[i].ad: self.poz[i] for i in sorted(self.poz)}
        return Rekonstruksiyon(X, renk, pozlar, len(self.g), float(np.nanmean(hata)),
                               float(np.mean([self.K[i][0, 0] for i in self.poz])),
                               f"opencv-{self.yontem}", self.sureler)


def rekonstrukte_et(goruntuler: list[Goruntu], yontem: str = "sift", n_ozellik: int = 4000,
                    ba: bool = True, ilerleme: Callable[[str], None] = lambda m: None,
                    sirali: bool | None = None) -> Rekonstruksiyon:
    """Görüntülerden kendi artımlı SfM hattımızla nokta bulutu ve kamera pozları üretir."""
    if len(goruntuler) < 2:
        raise ValueError("En az 2 görüntü gerekli.")
    return ArtimliSfM(goruntuler, yontem, n_ozellik, ba, ilerleme, sirali).calistir()
