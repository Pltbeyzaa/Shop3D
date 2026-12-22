"""
AŞAMA 6a - Etkileşimli 3B görselleştirme (Plotly)
==================================================

NE YAPAR?
    Nokta bulutunu kendi renkleriyle, kamera konumlarını ayrı işaretlerle çizer.

NEDEN HİZALAMA GEREKİYOR?
    SfM'in dünya koordinatı keyfidir: ilk kameraya göre kurulur ve yukarı yönü bilinmez.
    Görüntüde y ekseni aşağı baktığından her kameranın dünya koordinatındaki "yukarı"
    vektörü -R^T e_y'dir. Bunların ortalaması z eksenine döndürülür, bulutun ortancası
    başlangıç noktasına taşınır ve boyut 1'e ölçeklenir. Bu bir benzerlik dönüşümüdür;
    şekil değişmez.
"""
from __future__ import annotations

import base64
from pathlib import Path

import cv2
import numpy as np
import plotly.graph_objects as go

from .geometry import Rekonstruksiyon

EN_COK_NOKTA = 60_000
MODEL_VIEWER = Path(__file__).resolve().parent.parent / "assets/model-viewer.min.js"


def model_html(glb: bytes, yukseklik: int = 620, arka: str = "#f4f5f7", golge: bool = True) -> str:
    """Dokulu modeli döndürülebilir gösteren, kendi kendine yeten HTML. Hem <model-viewer> kodu hem
    GLB sayfaya gömülür; internet gerekmez. Ortam ışığı model-viewer'ın yerleşik "neutral"
    ortamıdır (dosya indirmez). Malzeme ışıksız olduğundan ışık yalnızca gölgeyi etkiler."""
    veri = base64.b64encode(glb).decode()
    golge_attr = 'shadow-intensity="1" shadow-softness="0.8"' if golge else ""
    return f"""<!doctype html><html lang="tr"><meta charset="utf-8">
<style>html,body{{margin:0;background:{arka}}}model-viewer{{width:100%;height:{yukseklik}px;--poster-color:transparent;
--progress-bar-color:#6d28d9}}</style>
<model-viewer alt="Ürünün döndürülebilir dokulu 3B modeli" src="data:model/gltf-binary;base64,{veri}"
 camera-controls auto-rotate auto-rotate-delay="1500" rotation-per-second="18deg" {golge_attr}
 environment-image="neutral" exposure="1" camera-orbit="30deg 70deg auto" min-camera-orbit="auto 0deg auto"
 max-camera-orbit="auto 180deg auto" interaction-prompt="none" touch-action="pan-y"></model-viewer>
<script type="module">{MODEL_VIEWER.read_text(encoding="utf-8")}</script></html>"""


def hizala(noktalar: np.ndarray, rec: Rekonstruksiyon) -> tuple[np.ndarray, np.ndarray]:
    """Noktaları ve kamera merkezlerini z yukarı olacak biçimde hizalar ve ölçekler."""
    yukari = np.mean([-R[1] for R, _ in rec.pozlar.values()], axis=0)
    yukari /= max(np.linalg.norm(yukari), 1e-12)
    z = np.array([0.0, 0.0, 1.0])
    eksen, c = np.cross(yukari, z), float(yukari @ z)
    s = np.linalg.norm(eksen)
    if s < 1e-9:
        Q = np.eye(3) if c > 0 else np.diag([1.0, -1.0, -1.0])
    else:
        Q = cv2.Rodrigues(eksen / s * np.arctan2(s, c))[0]
    merkez = np.median(noktalar, axis=0)
    olcek = max(np.percentile(np.linalg.norm(noktalar - merkez, axis=1), 95), 1e-12)
    return (noktalar - merkez) @ Q.T / olcek, (rec.kamera_merkezleri - merkez) @ Q.T / olcek


def figur(noktalar: np.ndarray, renkler: np.ndarray, rec: Rekonstruksiyon,
          kameralar: bool = True, nokta_boyu: float = 2.0, yukseklik: int = 650) -> go.Figure:
    P, C = hizala(noktalar, rec)
    if len(P) > EN_COK_NOKTA:  # tarayıcıyı yormamak için yalnızca çizimde seyreltilir
        sec = np.random.default_rng(0).choice(len(P), EN_COK_NOKTA, replace=False)
        P, renkler = P[sec], renkler[sec]
    fig = go.Figure(go.Scatter3d(
        x=P[:, 0], y=P[:, 1], z=P[:, 2], mode="markers", name=f"3B noktalar ({len(noktalar)})",
        marker=dict(size=nokta_boyu, color=[f"rgb({r},{g},{b})" for r, g, b in renkler]),
        hoverinfo="skip"))
    if kameralar:
        fig.add_trace(go.Scatter3d(
            x=C[:, 0], y=C[:, 1], z=C[:, 2], mode="markers", name=f"kameralar ({len(C)})",
            marker=dict(size=4, color="#d62728", symbol="diamond"),
            text=list(rec.pozlar), hovertemplate="%{text}<extra></extra>"))
    gizli = dict(visible=False)
    fig.update_layout(
        height=yukseklik, margin=dict(l=0, r=0, t=0, b=0), paper_bgcolor="#f4f5f7",
        scene=dict(aspectmode="data", xaxis=gizli, yaxis=gizli, zaxis=gizli, bgcolor="#f4f5f7",
                   camera=dict(up=dict(x=0, y=0, z=1), eye=dict(x=1.3, y=1.3, z=0.7))),
        legend=dict(x=0.01, y=0.99, font=dict(color="#222"), itemsizing="constant"))
    return fig
