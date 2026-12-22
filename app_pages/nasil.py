"""Nasıl çalışır? Sistemin 8 adımı, her biri bir cümle ve mevcut çıktılardan bir görselle (sunum sayfası)."""
import json
from pathlib import Path

import numpy as np
import plotly.graph_objects as go
import streamlit as st
from PIL import Image

from src import arayuz

KOK = arayuz.KOK
CIKTI = KOK / "outputs"
ORNEK = "planter_cc4b362e_36"   # terrazzo saksı: bütün adımların görseli bu üründen ya da Sceaux'dan


@st.cache_data(show_spinner=False)
def kirp(yol: str, kutu: tuple[float, float, float, float], en: int = 1400) -> Image.Image:
    """Görselin bir bölümünü (oransal kutu: sol, üst, sağ, alt) alıp küçültür."""
    g = Image.open(yol).convert("RGB")
    w, h = g.size
    g = g.crop((int(kutu[0] * w), int(kutu[1] * h), int(kutu[2] * w), int(kutu[3] * h)))
    g.thumbnail((en, en))
    return g


@st.cache_data(show_spinner=False)
def kucult(yol: str, en: int = 1400) -> Image.Image:
    g = Image.open(yol).convert("RGB")
    g.thumbnail((en, en))
    return g


@st.cache_data(show_spinner=False)
def yuzey_figuru(glb_yol: str) -> go.Figure:
    """Kayıtlı GLB'nin geometrisi, dokusuz ve gölgeli (yeni hesaplama yok, yalnızca çizim)."""
    import trimesh
    m = trimesh.load(glb_yol, force="mesh", process=False)
    v, f = np.asarray(m.vertices), np.asarray(m.faces)
    # yalnızca çizim için seyreltme (ızgara kümeleme): ~120 bin üçgen tarayıcıda yavaş, ~20 bin yeterli
    adim = float((v.max(0) - v.min(0)).max()) / 75
    _, ilk, ters = np.unique(np.round(v / adim), axis=0, return_index=True, return_inverse=True)
    v, f = v[ilk], ters.reshape(-1)[f]
    f = f[(f[:, 0] != f[:, 1]) & (f[:, 1] != f[:, 2]) & (f[:, 0] != f[:, 2])]
    if len(f):  # aynı üçgenin kopyalarını at; köşe sırası (yüzey yönü) korunur
        f = f[np.sort(np.unique(np.sort(f, axis=1), axis=0, return_index=True)[1])]
    fig = go.Figure(go.Mesh3d(x=v[:, 0], y=-v[:, 2], z=v[:, 1], i=f[:, 0], j=f[:, 1], k=f[:, 2],
                              color="#c9c4d8", flatshading=False, hoverinfo="skip",
                              lighting=dict(ambient=0.35, diffuse=0.85, specular=0.15, roughness=0.8),
                              lightposition=dict(x=200, y=-300, z=400)))
    fig.update_layout(scene=dict(xaxis_visible=False, yaxis_visible=False, zaxis_visible=False, aspectmode="data",
                                 camera=dict(eye=dict(x=1.4, y=-1.4, z=0.9))),
                      margin=dict(l=0, r=0, t=0, b=0), height=330, paper_bgcolor="rgba(0,0,0,0)")
    return fig


def sayi(yol: Path, anahtar: str) -> int | None:
    try:
        return int(json.loads(yol.read_text(encoding="utf-8"))[anahtar])
    except (OSError, KeyError, ValueError):
        return None


st.html("""<style>
.akis { display: flex; flex-wrap: wrap; align-items: center; gap: .5rem; margin: .4rem 0 1.6rem; }
.akis .dugum { display: inline-flex; align-items: center; gap: .5rem; background: #fff; border: 1px solid #E2E8F0;
  border-radius: 999px; padding: .45rem .95rem .45rem .5rem; font-size: 15px; font-weight: 600; color: #0F172A; }
.akis .dugum b { width: 26px; height: 26px; border-radius: 50%; display: grid; place-items: center; background: #4F46E5;
  color: #fff; font-size: 14px; }
.akis .ok { color: #4F46E5; font-weight: 700; font-size: 18px; }
[class*="st-key-adim_"] { position: relative; background: #fff; border: 1px solid #E2E8F0 !important; border-radius: 18px !important;
  box-shadow: 0 1px 2px rgba(15,23,42,.04); transition: transform .2s ease, box-shadow .2s ease; overflow: visible !important; }
[class*="st-key-adim_"]:hover { transform: translateY(-3px); box-shadow: 0 14px 28px rgba(15,23,42,.08); }
[class*="st-key-adim_"] img { border-radius: 12px; }
.st-key-adim_1::after, .st-key-adim_3::after, .st-key-adim_5::after, .st-key-adim_7::after { content: "→"; position: absolute;
  right: -19px; top: 50%; transform: translateY(-50%); z-index: 3; width: 22px; text-align: center; font-size: 20px;
  font-weight: 700; color: #4F46E5; background: #F8FAFC; }
.kart-bas { display: flex; align-items: center; gap: .8rem; margin-bottom: .2rem; }
.kart-bas .no { flex: none; width: 40px; height: 40px; border-radius: 12px; display: grid; place-items: center;
  background: rgba(79,70,229,.09); color: #4F46E5; font-size: 16px; font-weight: 800; }
</style>""")
arayuz.sayfa_basligi("Nasıl çalışır", 'Fotoğraftan <span class="vurgulu">3B modele</span> sekiz adım',
                     "Ürünün etrafında çekilmiş fotoğraflar sırayla bu adımlardan geçer. Her kartta adımın ne yaptığı ve "
                     "terrazzo saksı örneğinden gerçek bir ara çıktı var.")
st.html('<div class="akis">' + '<span class="ok">→</span>'.join(
    f'<span class="dugum"><b>{i}</b>{a}</span>' for i, a in enumerate(
        ["Fotoğraflar", "Özellikler", "Eşleştirme", "Kamera pozu", "Yoğun bulut", "Yüzey", "Doku", "3B model"], 1))
    + "</div>")

glb = KOK / "outputs/kayitli" / f"{ORNEK}.glb"
olcum = KOK / "outputs/kayitli" / f"{ORNEK}_mvs.json"
seyrek = None
try:
    from src import kayit
    seyrek = len(kayit.yukle(KOK / "outputs/kayitli" / f"{ORNEK}.npz")[0].noktalar)
except Exception:  # noqa: BLE001 - görsel sayfa; sayı yoksa kart yine görünür
    pass
yogun = sayi(olcum, "yogun_nokta")
yuz = sayi(olcum, "yuz")


def kart(no: int, baslik: str, cumle: str, icerik) -> None:
    with st.container(border=True, key=f"adim_{no}", height="stretch"):
        st.html(f'<div class="kart-bas"><span class="no">{no:02d}</span><h3 class="h3">{baslik}</h3></div>'
                f'<p class="govde" style="font-size:16px">{cumle}</p>')
        icerik()


def fotograflar():
    fotolar = sorted((KOK / "outputs/galeri" / f"{ORNEK}_fotolar").glob("*.jpg"))
    if fotolar:
        with st.grid(4, min_column_width=60, gap="small"):
            for i, f in enumerate(fotolar[:4]):
                st.image(str(f), width="stretch", alt=f"Terrazzo saksının {i + 1}. fotoğrafı")
    st.caption("Terrazzo saksı: 36 fotoğraf, her biri 10° arayla.")


def gorsel(dosya: str, alt: str, kutu=None, not_=None):
    def ciz():
        yol = CIKTI / dosya
        if not yol.exists():
            st.info("Görsel bulunamadı.", icon=":material/image_not_supported:")
            return
        st.image(kirp(str(yol), kutu) if kutu else kucult(str(yol)), width="stretch", alt=alt)
        if not_:
            st.caption(not_)
    return ciz


def yogun_bulut():
    if seyrek and yogun:
        with st.grid(2, min_column_width=120, gap="small"):
            st.metric("Seyrek bulut (SfM)", f"{seyrek:,}".replace(",", "."))
            st.metric("Yoğun bulut (PatchMatch)", f"{yogun:,}".replace(",", "."), delta=f"{yogun / seyrek:.0f} kat",
                      delta_color="off", delta_arrow="off")
    gorsel("04_planter_cc4b362e_colmap_36.png", "Saksının seyrek nokta bulutu, yandan ve önden",
           not_="Görselde kamera adımının seyrek bulutu var; yoğun bulut bunu her pikselde derinlik bularak doldurur.")()


def yuzey():
    if glb.exists():
        st.plotly_chart(yuzey_figuru(str(glb)), width="stretch", key="nasil_yuzey",
                        config={"displaylogo": False, "modeBarButtonsToRemove": ["toImage"]})
        st.caption(f"Dokusuz yüzey: modelde {yuz // 1000 if yuz else '?'} bin üçgen var, burada çizim için seyreltildi. "
                   "Sürükleyerek döndürün.")


def model():
    if glb.exists():
        st.iframe(arayuz.goruntuleyici_html(arayuz.glb_oku(str(glb), glb.stat().st_mtime), 330), height=330,
                  alt="Terrazzo saksının dokulu 3B modeli")


ADIMLAR = [
    ("Fotoğraflar", "Ürünün çevresinde tam tur atarak çekilmiş, birbiriyle örtüşen 25–40 fotoğraf.", fotograflar),
    ("Özellikler", "SIFT her fotoğrafta ölçek ve dönmeden etkilenmeyen ayırt edici noktalar bulur.",
     gorsel("02_sceaux_sift_eslesme.jpg", "Bir fotoğrafta bulunan SIFT noktaları", kutu=(0, 0.04, 0.5, 1))),
    ("Eşleştirme", "Aynı nokta iki fotoğrafta eşlenir; RANSAC tutarsız eşleşmeleri (kırmızı) eler.",
     gorsel("02_sceaux_sift_eslesme.jpg", "İki fotoğraf arasındaki SIFT eşleşmeleri: yeşil doğrulanmış, kırmızı elenmiş")),
    ("Kamera pozu", "Eşleşmelerden esas matris ve epipolar doğrular, oradan her kameranın yeri ve yönü bulunur.",
     gorsel("03_sceaux_epipolar.jpg", "Eşleşen noktalar ve epipolar doğrular")),
    ("Yoğun bulut", "PatchMatch, bilinen kameralarla her pikselin derinliğini bulup noktaları birleştirir.", yogun_bulut),
    ("Yüzey", "Delaunay üçgenlemesi ve graph cut, noktalardan kapalı bir yüzey çıkarır.", yuzey),
    ("Doku", "Her üçgene onu en iyi gören fotoğraftan renk kaplanır.",
     gorsel("07_terrazzo_saksi_model.png", "Dokulu terrazzo saksı, dört açıdan")),
    ("3B model", "Sonuç tarayıcıda döndürülebilen, 5 MB'tan küçük bir GLB dosyası.", model),
]

with st.grid(2, min_column_width=420, gap="large"):
    for i, (baslik, cumle, icerik) in enumerate(ADIMLAR, 1):
        kart(i, baslik, cumle, icerik)
