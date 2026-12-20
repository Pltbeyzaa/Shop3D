"""
AŞAMA 5 - Nokta bulutu iyileştirme (Open3D)
============================================

NE YAPAR?
    Seyrek nokta bulutundaki hatalı noktaları üç adımda temizler ve sonucu PLY kaydeder.

NEDEN?
    Yanlış eşleşmeler ve küçük üçgenleme açısı, yüzeyden uzakta tek tük noktalar üretir.
    Bunlar hem görüntüyü bozar hem de modelin sınırlarını şişirir.

MATEMATİK
    1) İstatistiksel temizlik: Her noktanın k en yakın komşusuna ortalama uzaklığı d_i
       bulunur. Bütün bulutta bu değerin ortalaması mu, standart sapması s ise
       d_i > mu + a*s olan noktalar atılır. (k = 20, a = 2)
    2) Yarıçap temizliği: r yarıçapında yeterli komşusu olmayan nokta atılır. SfM'in
       ölçeği keyfi olduğu için r sabit olamaz; ortanca en yakın komşu uzaklığının
       katı olarak seçilir.
    3) DBSCAN (isteğe bağlı): eps yarıçapında en az min_pts komşusu olan noktalar "çekirdek"
       sayılır, birbirine ulaşan çekirdekler aynı kümeye girer. En büyük küme üründür;
       kopuk arka plan parçaları atılır.
"""
from __future__ import annotations

from pathlib import Path

import numpy as np
import open3d as o3d


def bulut_olustur(noktalar: np.ndarray, renkler: np.ndarray) -> o3d.geometry.PointCloud:
    pc = o3d.geometry.PointCloud(o3d.utility.Vector3dVector(np.asarray(noktalar, np.float64)))
    pc.colors = o3d.utility.Vector3dVector(np.asarray(renkler, np.float64) / 255.0)
    return pc


def temizle(noktalar: np.ndarray, renkler: np.ndarray, dbscan: bool = False, k: int = 20,
            std_orani: float = 2.0, yaricap_kati: float = 6.0, min_komsu: int = 4
            ) -> tuple[np.ndarray, np.ndarray, dict[str, int]]:
    """Temizlenmiş (noktalar, renkler) ve her adımdan sonra kalan nokta sayıları."""
    sayilar = {"ham": len(noktalar)}
    if len(noktalar) < k + 1:  # komşuluk istatistiği için yeterli nokta yok
        return noktalar, renkler, sayilar
    pc = bulut_olustur(noktalar, renkler)
    pc, _ = pc.remove_statistical_outlier(nb_neighbors=k, std_ratio=std_orani)
    sayilar["istatistiksel"] = len(pc.points)
    olcek = max(float(np.median(pc.compute_nearest_neighbor_distance())), 1e-9)
    aday, _ = pc.remove_radius_outlier(nb_points=min_komsu, radius=yaricap_kati * olcek)
    if len(aday.points):
        pc = aday
    sayilar["yaricap"] = len(pc.points)
    if dbscan:
        etiket = np.asarray(pc.cluster_dbscan(eps=3 * yaricap_kati * olcek, min_points=8))
        if (etiket >= 0).any():
            en_buyuk = np.bincount(etiket[etiket >= 0]).argmax()
            pc = pc.select_by_index(np.flatnonzero(etiket == en_buyuk))
        sayilar["dbscan"] = len(pc.points)
    return (np.asarray(pc.points).copy(),
            np.rint(np.asarray(pc.colors) * 255).astype(np.uint8), sayilar)


def ply_kaydet(yol: str | Path, noktalar: np.ndarray, renkler: np.ndarray) -> Path:
    yol = Path(yol)
    yol.parent.mkdir(parents=True, exist_ok=True)
    if not o3d.io.write_point_cloud(str(yol), bulut_olustur(noktalar, renkler)):
        raise RuntimeError(f"PLY yazılamadı: {yol}")
    return yol


def ply_oku(yol: str | Path) -> tuple[np.ndarray, np.ndarray]:
    pc = o3d.io.read_point_cloud(str(yol))
    return np.asarray(pc.points), np.rint(np.asarray(pc.colors) * 255).astype(np.uint8)


def goster(noktalar: np.ndarray, renkler: np.ndarray) -> None:
    """Yerel Open3D penceresi (yalnızca komut satırından, isteğe bağlı)."""
    o3d.visualization.draw_geometries([bulut_olustur(noktalar, renkler)], window_name="Shop3D")
