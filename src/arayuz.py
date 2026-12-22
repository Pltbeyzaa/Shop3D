"""
AŞAMA 9 - Arayüzün ortak parçaları
==================================

NE YAPAR?
    Galeri, model ve yeni model sayfalarının ortak kullandığı parçalar: kayıtlı modellerin
    listesi, tema CSS'i, başlık bandı, adım göstergesi, model görünümü (3B görüntüleyici,
    fotoğraflar, ölçüm kartları, GLB indirme) ve nokta bulutu için teknik görünüm.
    Fotoğraf <-> Model: bir fotoğrafa tıklanınca görüntüleyici o fotoğrafın kamera açısına döner.

NEDEN CSS?
    Renk, yazı tipi ve köşeler .streamlit/config.toml'dadır. CSS temanın veremediği şeyler içindir:
    sabit üst bant ve alt bilgi, yazı hiyerarşisi, kart gölgesi ve hover efektleri, büyük yükleme alanı.
    Seçiciler Streamlit'in iç sınıflarına değil, key= ile verilen .st-key-* sınıflarına ve
    data-testid özniteliklerine dayanır.
"""
from __future__ import annotations

import base64
import io
import json
import tempfile
from collections.abc import Callable
from dataclasses import dataclass, field
from pathlib import Path

import streamlit as st

from . import kayit, pointcloud, urun_adlari, visualize
from .geometry import Rekonstruksiyon

KOK = Path(__file__).resolve().parent.parent
KAYITLI, GALERI, ORNEK = KOK / "outputs/kayitli", KOK / "outputs/galeri", KOK / "outputs/ornek"
KATEGORI_AD = {"PLANTER": "Saksı", "VASE": "Vazo", "PILLOW": "Yastık", "OTTOMAN": "Puf",
               "LAMP": "Lamba", "STORAGE_BOX": "Şifonyer", "STOOL_SEATING": "Oturma", "SHOE": "Ayakkabı", "BASKET": "Sepet",
               "CHAIR": "Oturma", "ORNEK": "Örnek sahne"}   # sandalye ve tabure aynı galeri kategorisinde
SENTETIK = "Sentetik görüntü (taranmış modelden render)"
ADIMLAR = ["Kameralar", "Yoğun bulut", "Yüzey", "Doku"]


@dataclass
class Model:
    kimlik: str                     # dosya kökü, ör. planter_cc4b362e_36
    ad: str                         # kısa Türkçe ad (src/urun_adlari.py)
    kategori: str                   # ABO product_type ya da ORNEK
    glb: Path
    olcum: dict                     # <kimlik>_mvs.json (MVS süreleri ve boyutları)
    bilgi: dict = field(default_factory=dict)   # npz içindeki bilgi (SfM ölçümleri)
    npz: Path | None = None
    kucuk: Path | None = None
    fotolar: list[Path] = field(default_factory=list)
    orijinal_ad: str = ""               # ABO'daki özgün ad

    @property
    def sentetik(self) -> bool:
        return bool(self.bilgi.get("sentetik"))

    @property
    def foto_kareleri(self) -> list[str]:
        """Galeri fotoğraflarının (0-3.jpg) kayıttaki görüntü adları."""
        return list(self.bilgi.get("foto_kareleri") or (AYAKKABI_FOTO_KARELERI if self.sentetik else FOTO_KARELERI))

    @property
    def kategori_ad(self) -> str:
        return KATEGORI_AD.get(self.kategori, self.kategori.replace("_", " ").title())


def _model(glb: Path, ornek: bool = False) -> Model | None:
    kimlik = glb.stem
    olcum_yol = glb.with_name(f"{kimlik}_mvs.json")
    npz = glb.with_suffix(".npz")
    if not olcum_yol.exists() or (not ornek and not npz.exists()):
        return None  # üretim yarıda: dosyaların hepsi yazılınca görünür
    olcum = json.loads(olcum_yol.read_text(encoding="utf-8"))
    if olcum.get("yuzey_kalitesi", {}).get("gecti") is False:
        return None  # yüzey kalite kapısını geçemedi (kopuk parça / delik / dokusuz; 13_yuzey_onar.py)
    bilgi = {}
    if npz.exists():
        bilgi = kayit.yukle(npz)[1]
    ad = olcum.get("ad") or bilgi.get("baslik", kimlik).rsplit(" (", 1)[0]
    ad = " ".join(ad.replace("*", " ").split())  # ABO adlarındaki ** işaretleri
    orijinal_ad, ad = ad, urun_adlari.kisa_ad(kimlik, ad)
    kategori = "ORNEK" if ornek else bilgi.get("kategori") or kimlik.split("_")[0].upper()
    kucuk = next((p for p in (GALERI / f"{kimlik}.png", glb.with_suffix(".png")) if p.exists()), None)
    fotolar = sorted((GALERI / f"{kimlik}_fotolar").glob("*.jpg")) or sorted(glb.parent.glob(f"{kimlik}_fotolar/*.jpg"))
    spin = None if ornek or bilgi.get("sentetik") else bilgi.get("spin_id") or kimlik.split("_")[1]
    if not fotolar and spin:  # eski kayıtlar: fotoğraflar yerel veri klasöründen okunur
        klasor = next((KOK / "data/abo").glob(f"*_{spin}"), None)
        fotolar = [klasor / f"{a:02d}.jpg" for a in (0, 18, 36, 54)] if klasor else []
        fotolar = [f for f in fotolar if f.exists()]
    return Model(kimlik, ad, kategori, glb, olcum, bilgi, npz if npz.exists() else None, kucuk, fotolar, orijinal_ad)


@st.cache_data(ttl=30, show_spinner=False)
def modeller() -> list[Model]:
    """Dokulu GLB'si olan kayıtlı modeller (arka plan üretimi bittikçe 30 s içinde görünür)."""
    sonuc = [_model(g) for g in sorted(KAYITLI.glob("*.glb")) if ".tmp" not in g.name]
    return [m for m in sonuc if m is not None]


@st.cache_data(ttl=300, show_spinner=False)
def ornekler() -> list[Model]:
    return [m for g in sorted(ORNEK.glob("*.glb")) if (m := _model(g, ornek=True))]


def bul(kimlik: str) -> Model | None:
    # Örnek sahne (SceauxCastle) arayüzde gösterilmiyor: yalnızca ön cephe kabuğu var, yandan kötü görünüyor.
    return next((m for m in modeller() if m.kimlik == kimlik), None)


@st.cache_data(max_entries=4, show_spinner=False)
def glb_oku(yol: str, _degisim: float) -> bytes:
    return Path(yol).read_bytes()


# Galeri fotoğrafları 0-3.jpg, ABO döner tablasının 0°, 90°, 180°, 270° kareleridir (09_galeri_uret.py)
FOTO_KARELERI = ("00.jpg", "18.jpg", "36.jpg", "54.jpg")
# Ayakkabı fotoğrafları 0-3.jpg: render kareleri yan, ön-yan, arka, üstten (11_gso_uret.py)
AYAKKABI_FOTO_KARELERI = ("00.jpg", "05.jpg", "09.jpg", "23.jpg")


def kamera_yorungeleri(rec: Rekonstruksiyon | None, kareler) -> list[str | None]:
    """Her fotoğraf için model-viewer camera-orbit değeri ("θ φ auto"), kayıtlı kamera pozlarından.
    GLB, mvs_openmvs._glb_duzenle'de kameraların ortalama yukarı yönü +y olacak biçimde döndürülüp
    kutusunun ortasına taşınmıştır; aynı dönme burada kamera merkezlerine uygulanır. Kutunun ortası
    seyrek buluttan (%1-%99 aralığı) kestirilir. model-viewer'da kamera = (r sinφ sinθ, r cosφ, r sinφ cosθ).
    Pozu olmayan fotoğraf için None."""
    if rec is None or not kareler or len(rec.pozlar) < 2 or len(rec.noktalar) < 10:
        return [None] * len(kareler or [])
    import numpy as np
    import trimesh
    yukari = np.mean([-R[1, :3] for R, _ in rec.pozlar.values()], axis=0)
    D = trimesh.geometry.align_vectors(yukari / max(np.linalg.norm(yukari), 1e-12), [0.0, 1.0, 0.0])[:3, :3]
    p = np.asarray(rec.noktalar) @ D.T
    merkez = (np.percentile(p, 1, axis=0) + np.percentile(p, 99, axis=0)) / 2
    sonuc = []
    for ad in kareler:
        if ad not in rec.pozlar:
            sonuc.append(None)
            continue
        R, t = rec.pozlar[ad]
        d = D @ (-np.asarray(R).T @ np.asarray(t).reshape(3)) - merkez
        r = float(np.linalg.norm(d))
        if r < 1e-9:
            sonuc.append(None)
            continue
        teta, fi = np.degrees(np.arctan2(d[0], d[2])), np.degrees(np.arccos(np.clip(d[1] / r, -1, 1)))
        sonuc.append(f"{teta:.1f}deg {fi:.1f}deg auto")
    return sonuc


def _kucuk_jpeg(foto, kenar: int = 360) -> str:
    from PIL import Image
    g = Image.open(foto if isinstance(foto, Path) else io.BytesIO(foto)).convert("RGB")
    g.thumbnail((kenar, kenar))
    tampon = io.BytesIO()
    g.save(tampon, "JPEG", quality=85)
    return base64.b64encode(tampon.getvalue()).decode()


def galeri_aciklamasi(liste: list[Model]) -> str:
    """Galerinin açıklama satırı, o an var olan modellere göre (ör. ayakkabı yoksa onlardan söz etmez)."""
    if not liste:
        return "Henüz model yok."
    sayim: dict[str, int] = {}
    for m in liste:
        sayim[m.kategori_ad] = sayim.get(m.kategori_ad, 0) + 1
    kategoriler = " · ".join(f"{k} {v}" for k, v in sorted(sayim.items(), key=lambda x: (-x[1], x[0])))
    sentetik = sum(bool(m.bilgi.get("sentetik")) for m in liste)
    if sentetik == 0:
        kaynak = "Hepsi ABO ürün fotoğraflarından hesaplandı"
    elif sentetik == len(liste):
        kaynak = "Hepsi taranmış modellerden render edilen sentetik görüntülerden hesaplandı"
    else:
        kaynak = ("Ürünler ABO fotoğraflarından, ayakkabılar taranmış modellerden render edilen sentetik "
                  "görüntülerden hesaplandı")
    return f"{len(liste)} dokulu model ({kategoriler}). {kaynak}; her birinin kamera doğruluğu ölçüldü."


# ---------------------------------------------------------------- görünüm (arayüz v2)
# Renkler: arka plan #F8FAFC, yüzey #FFFFFF, kenarlık #E2E8F0, ana #4F46E5, vurgu #F97316,
# başarı #16A34A, uyarı #D97706, metin #0F172A, ikincil #475569 / #64748B.
# Yazı: H1 48 px/800, H2 30 px/700 (+ büyük harfli etiket), H3 19 px/600, gövde 16 px #334155,
# açıklama 14 px #64748B. 14 px'ten küçük yazı yok.
CSS = """
<style>
:root { --ana: #4F46E5; --vurgu: #F97316; --metin: #0F172A; --govde: #334155; --ikincil: #475569;
  --soluk: #64748B; --kenar: #E2E8F0; --zemin: #F8FAFC; --yuzey: #FFFFFF; --basari: #16A34A; --uyari: #D97706; }
/* Streamlit izleri */
header[data-testid="stHeader"], [data-testid="stToolbar"], [data-testid="stDecoration"], #MainMenu, footer:not(.alt-bilgi),
[data-testid="stStatusWidget"], [data-testid="stAppDeployButton"] { display: none !important; }
[data-testid="stMain"] { overflow-x: hidden; }
[data-testid="stMainBlockContainer"] { max-width: 1240px; padding: 0 2.5rem 0 !important; margin: 0 auto; }
/* yumuşak beliriş */
[data-testid="stMainBlockContainer"] > div > [data-testid="stVerticalBlock"] > div { animation: belir .28s ease both; }
@keyframes belir { from { opacity: 0; transform: translateY(6px); } to { opacity: 1; transform: none; } }
/* yazı */
[data-testid="stMarkdownContainer"] p, [data-testid="stMarkdownContainer"] li { font-size: 16px; color: var(--govde); line-height: 1.6; }
[data-testid="stCaptionContainer"], [data-testid="stCaptionContainer"] p { font-size: 14px !important; color: var(--soluk) !important; }
[data-testid="stWidgetLabel"] p { font-size: 14px !important; color: var(--ikincil) !important; font-weight: 500; }
button p, [data-testid="stPageLink"] p, [data-baseweb="tab"] p { font-size: 15px !important; }
.etiket { display: inline-block; font-size: 14px; font-weight: 700; letter-spacing: .08em; color: var(--ana);
  text-transform: uppercase; margin-bottom: .35rem; }
.h1 { font-size: 52px; line-height: 1.08; font-weight: 800; color: var(--metin); letter-spacing: -.025em; margin: 0 0 1rem; }
.h1.orta { font-size: 44px; }
.h1 .vurgulu { background: linear-gradient(90deg, var(--ana), var(--vurgu)); -webkit-background-clip: text;
  background-clip: text; color: transparent; }
.h2 { font-size: 30px; line-height: 1.2; font-weight: 700; color: var(--metin); letter-spacing: -.015em; margin: 0 0 .5rem; }
.h3 { font-size: 19px; line-height: 1.3; font-weight: 600; color: var(--metin); margin: 0; }
.govde { font-size: 17px; color: var(--govde); line-height: 1.6; margin: 0; max-width: 62ch; }
.aciklama { font-size: 14px; color: var(--soluk); line-height: 1.5; margin: 0; }
.bolum { margin: 2.6rem 0 1.1rem; }
.bolum .govde { font-size: 16px; }
/* üst bant */
.st-key-ust_bant { position: sticky !important; top: 0; z-index: 1000; width: 100vw !important; max-width: 100vw !important;
  margin-left: calc(50% - 50vw) !important; padding: .7rem max(2.5rem, calc(50vw - 620px + 2.5rem)) !important; background: rgba(255,255,255,.82); backdrop-filter: blur(12px);
  -webkit-backdrop-filter: blur(12px); border-bottom: 1px solid var(--kenar); box-shadow: 0 1px 12px rgba(15,23,42,.05);
  margin-bottom: 1.6rem; }
.st-key-ust_bant > div { max-width: 1240px; margin: 0 auto; }
.st-key-logo [data-testid="stPageLink"] a { padding: 0; background: none !important; }
.st-key-logo [data-testid="stPageLink"] p { font-size: 22px !important; font-weight: 800; color: var(--metin); letter-spacing: -.02em; }
.st-key-logo [data-testid="stPageLink"] span[data-testid="stIconMaterial"] { color: var(--ana); font-size: 28px; }
[class*="st-key-menu_"] [data-testid="stPageLink"] a { background: none !important; border-radius: 0; padding: .35rem .2rem;
  border-bottom: 2px solid transparent; transition: color .15s ease, border-color .15s ease; }
[class*="st-key-menu_"] [data-testid="stPageLink"] p { font-size: 16px !important; font-weight: 500; color: var(--ikincil); }
[class*="st-key-menu_"] [data-testid="stPageLink"] a:hover p { color: var(--ana); }
[class*="st-key-menu_aktif"] [data-testid="stPageLink"] a { border-bottom-color: var(--ana); }
[class*="st-key-menu_aktif"] [data-testid="stPageLink"] p { color: var(--ana); font-weight: 600; }
/* ana eylem bağlantısı (buton görünümlü page_link) */
[class*="st-key-eylem"] [data-testid="stPageLink"] a { background: var(--ana) !important; border-radius: 10px;
  padding: .6rem 1.15rem; box-shadow: 0 6px 16px rgba(79,70,229,.28); transition: transform .15s ease, box-shadow .15s ease; }
[class*="st-key-eylem"] [data-testid="stPageLink"] a:hover { transform: translateY(-1px); box-shadow: 0 10px 22px rgba(79,70,229,.36); }
[class*="st-key-eylem"] [data-testid="stPageLink"] p, [class*="st-key-eylem"] [data-testid="stPageLink"] span { color: #fff !important; font-weight: 600; }
[class*="st-key-ikincil"] [data-testid="stPageLink"] a, a.dugme-ikincil { background: var(--yuzey) !important; border: 1px solid var(--kenar);
  border-radius: 10px; padding: .6rem 1.15rem; transition: border-color .15s ease, transform .15s ease; }
[class*="st-key-ikincil"] [data-testid="stPageLink"] a:hover, a.dugme-ikincil:hover { border-color: var(--ana); transform: translateY(-1px); }
[class*="st-key-ikincil"] [data-testid="stPageLink"] p { color: var(--metin) !important; font-weight: 600; }
a.dugme-ikincil { display: inline-flex; align-items: center; gap: .4rem; color: var(--metin) !important; font-weight: 600;
  font-size: 15px; text-decoration: none !important; }
/* butonlar */
.stButton button, .stDownloadButton button { transition: transform .15s ease, box-shadow .15s ease, border-color .15s ease; }
.stButton button[kind="primary"], .stDownloadButton button[kind="primary"] { box-shadow: 0 6px 16px rgba(79,70,229,.28); }
.stButton button[kind="primary"]:hover, .stDownloadButton button[kind="primary"]:hover { transform: translateY(-1px);
  box-shadow: 0 10px 22px rgba(79,70,229,.36); }
.stButton button[kind="secondary"]:hover { border-color: var(--ana); color: var(--ana); }
.stButton button:disabled { box-shadow: none !important; transform: none !important; }
.st-key-buyuk_dugme button, .st-key-indir button { min-height: 3.2rem; }
.st-key-buyuk_dugme button p, .st-key-indir button p { font-size: 17px !important; font-weight: 600; }
/* giriş bölümü */
.st-key-giris { position: relative; padding: .6rem 0 1rem; }
.st-key-giris::before { content: ""; position: absolute; inset: -40px -60px auto auto; width: 620px; height: 520px; z-index: -1;
  background: radial-gradient(closest-side, rgba(79,70,229,.13), rgba(79,70,229,0)); pointer-events: none; }
.st-key-giris::after { content: ""; position: absolute; inset: 0 0 0 40%; z-index: -1; pointer-events: none; opacity: .5;
  background-image: radial-gradient(rgba(79,70,229,.22) 1px, transparent 1px); background-size: 22px 22px;
  -webkit-mask-image: radial-gradient(closest-side, #000, transparent); mask-image: radial-gradient(closest-side, #000, transparent); }
.ipucu-satir { display: flex; gap: 1.2rem; flex-wrap: wrap; margin-top: 1.2rem; }
.ipucu-satir span { font-size: 14px; color: var(--soluk); display: inline-flex; align-items: center; gap: .4rem; }
.ipucu-satir b { color: var(--metin); font-weight: 600; }
/* istatistik ve kartlar */
.istatistikler { display: grid; grid-template-columns: repeat(3, 1fr); gap: 1rem; margin: 1.2rem 0 .4rem; }
.istatistik { background: var(--yuzey); border: 1px solid var(--kenar); border-radius: 16px; padding: 1.2rem 1.4rem;
  box-shadow: 0 1px 2px rgba(15,23,42,.04); }
.istatistik .deger { font-size: 34px; font-weight: 800; color: var(--metin); letter-spacing: -.02em; line-height: 1.1; }
.istatistik .deger small { font-size: 18px; font-weight: 700; color: var(--ikincil); margin-left: .2rem; }
.istatistik .ad { font-size: 14px; color: var(--soluk); margin-top: .25rem; }
.adim-serit { display: grid; grid-template-columns: repeat(3, 1fr); gap: 1rem; }
.adim-kart { position: relative; background: var(--yuzey); border: 1px solid var(--kenar); border-radius: 16px; padding: 1.3rem 1.4rem;
  height: 100%; box-sizing: border-box; }
.adim-kart .simge { width: 44px; height: 44px; border-radius: 12px; display: grid; place-items: center;
  background: rgba(79,70,229,.09); color: var(--ana); margin-bottom: .8rem; }
.adim-kart .no { position: absolute; top: 1.1rem; right: 1.2rem; font-size: 14px; font-weight: 700; color: var(--soluk); }
.adim-kart .aciklama { margin-top: .35rem; }
[class*="st-key-adimkol_"] { position: relative; }
.st-key-adimkol_0::after, .st-key-adimkol_1::after { content: "→"; position: absolute; right: -15px; top: 2.4rem; z-index: 2;
  font-size: 18px; font-weight: 700; color: var(--ana); background: var(--zemin); width: 22px; text-align: center; }
[class*="st-key-kart_"] { background: var(--yuzey); border: 1px solid var(--kenar) !important; border-radius: 16px !important;
  box-shadow: 0 1px 2px rgba(15,23,42,.04); transition: transform .2s ease, box-shadow .2s ease, border-color .2s ease; }
[class*="st-key-kart_"]:hover { transform: translateY(-4px); box-shadow: 0 16px 32px rgba(15,23,42,.10); border-color: #C7D2FE !important; }
[class*="st-key-gorsel_"] { position: relative; border-radius: 12px; overflow: hidden; aspect-ratio: 1;
  background: radial-gradient(circle at 50% 42%, #FFFFFF, #F1F5F9); }
[class*="st-key-gorsel_"] > div { position: absolute !important; inset: 0; margin: 0 !important; }
[class*="st-key-gorsel_"] img { width: 100% !important; height: 100% !important; aspect-ratio: 1; object-fit: contain; border-radius: 12px; }
[class*="st-key-gorsel_"] > div:nth-child(2) { opacity: 0; transition: opacity .25s ease; }
[class*="st-key-gorsel_"] > div:nth-child(2) img { object-fit: cover; }
[class*="st-key-kart_"]:hover [class*="st-key-gorsel_"] > div:nth-child(2) { opacity: 1; }
[class*="st-key-gorsel_"] > div:last-child { inset: auto auto 10px 10px; z-index: 2; }
.rozet-3b { display: inline-flex; align-items: center; gap: .3rem; font-size: 14px; font-weight: 700; color: var(--ana);
  background: rgba(255,255,255,.92); border: 1px solid #C7D2FE; border-radius: 999px; padding: .15rem .6rem;
  box-shadow: 0 2px 8px rgba(79,70,229,.15); transition: box-shadow .2s ease; }
[class*="st-key-kart_"]:hover .rozet-3b { box-shadow: 0 0 0 4px rgba(79,70,229,.15), 0 2px 8px rgba(79,70,229,.25); }
.rozetler { display: flex; gap: .4rem; flex-wrap: wrap; margin: .2rem 0 .45rem; }
.rozet { display: inline-flex; align-items: center; gap: .3rem; font-size: 14px; font-weight: 600; border-radius: 999px;
  padding: .12rem .65rem; color: var(--ana); background: rgba(79,70,229,.08); }
.rozet.sentetik { color: #C2410C; background: rgba(249,115,22,.12); }
.kart-alt { font-size: 14px; color: var(--soluk); margin-top: .3rem; }
/* panel ve ölçümler */
[class*="st-key-panel_"] { background: var(--yuzey); border: 1px solid var(--kenar) !important; border-radius: 18px !important;
  box-shadow: 0 1px 2px rgba(15,23,42,.04); }
.olcumler { display: grid; grid-template-columns: 1fr 1fr; gap: .75rem; margin: 1rem 0; }
.olcum { background: var(--zemin); border: 1px solid var(--kenar); border-radius: 14px; padding: .8rem 1rem; }
.olcum .deger { font-size: 28px; font-weight: 800; color: var(--metin); letter-spacing: -.02em; line-height: 1.15; }
.olcum .ad { font-size: 14px; color: var(--soluk); display: flex; align-items: center; gap: .35rem; }
.soru { position: relative; display: inline-grid; place-items: center; width: 18px; height: 18px; border-radius: 50%;
  border: 1px solid #CBD5E1; color: var(--soluk); font-size: 14px; font-weight: 700; cursor: help; line-height: 1; }
.soru .balon { position: absolute; bottom: calc(100% + 8px); left: 50%; transform: translateX(-50%) translateY(4px);
  width: 240px; background: var(--metin); color: #F8FAFC; font-size: 14px; font-weight: 400; line-height: 1.45;
  padding: .6rem .75rem; border-radius: 10px; opacity: 0; pointer-events: none; transition: opacity .15s ease, transform .15s ease;
  z-index: 50; text-align: left; box-shadow: 0 10px 24px rgba(15,23,42,.25); }
.soru:hover .balon, .soru:focus .balon { opacity: 1; transform: translateX(-50%); }
.fotolar-baslik { font-size: 15px; font-weight: 600; color: var(--metin); margin: .4rem 0 .2rem; }
.foto-izgara { display: grid; grid-template-columns: repeat(4, 1fr); gap: .5rem; margin: .5rem 0 .4rem; }
.foto-aci { padding: 0; border: 2px solid var(--kenar); border-radius: 12px; background: var(--zemin); cursor: pointer; overflow: hidden;
  aspect-ratio: 1; transition: border-color .15s ease, transform .15s ease, box-shadow .15s ease; }
.foto-aci img { width: 100%; height: 100%; object-fit: cover; display: block; }
.foto-aci:hover:not(:disabled) { transform: translateY(-2px); border-color: #A5B4FC; }
.foto-aci[aria-pressed="true"] { border-color: var(--ana); box-shadow: 0 0 0 3px rgba(79,70,229,.18); }
.foto-aci:disabled { cursor: not-allowed; opacity: .45; }
.foto-serbest { font: inherit; font-size: 14px; color: var(--ana); background: none; border: none; padding: .2rem 0; cursor: pointer; }
.foto-serbest:hover { text-decoration: underline; }
/* yükleme alanı */
.st-key-yukleme [data-testid="stFileUploaderDropzone"] { flex-direction: column; align-items: center; justify-content: center; gap: .9rem;
  min-height: 300px; border: 2px dashed #A5B4FC; border-radius: 20px; background: linear-gradient(180deg, #FFFFFF, #EEF2FF);
  transition: background .2s ease, border-color .2s ease; text-align: center; }
.st-key-yukleme [data-testid="stFileUploaderDropzone"]:hover { border-color: var(--ana); background: #EEF2FF; }
.st-key-yukleme [data-testid="stFileUploaderDropzone"]::before { content: ""; width: 64px; height: 64px; border-radius: 18px;
  background: rgba(79,70,229,.1) url("data:image/svg+xml,%3Csvg xmlns='http://www.w3.org/2000/svg' width='30' height='30' viewBox='0 0 24 24' fill='none' stroke='%234F46E5' stroke-width='2' stroke-linecap='round' stroke-linejoin='round'%3E%3Cpath d='M12 16V4m0 0-4 4m4-4 4 4'/%3E%3Cpath d='M4 16v2a2 2 0 0 0 2 2h12a2 2 0 0 0 2-2v-2'/%3E%3C/svg%3E") center no-repeat; }
.st-key-yukleme [data-testid="stFileUploaderDropzoneInstructions"] { display: none !important; }
.st-key-yukleme [data-testid="stFileUploaderDropzone"]::before { order: 1; }
.st-key-yukleme [data-testid="stFileUploaderDropzone"]::after { order: 2; white-space: pre-line; line-height: 1.6;
  content: "Fotoğrafları buraya sürükleyip bırakın\A Ürünün etrafında tam tur, 25–40 fotoğraf · JPG, PNG, WEBP";
  font-size: 16px; font-weight: 500; color: var(--govde); }
.st-key-yukleme [data-testid="stFileUploaderDropzone"] > span, .st-key-yukleme [data-testid="stFileUploaderDropzone"] button { order: 3; }
.st-key-yukleme [data-testid="stFileUploaderDropzone"] button { font-size: 0 !important; background: var(--ana) !important;
  border: none !important; border-radius: 10px !important; padding: .55rem 1.2rem !important; box-shadow: 0 6px 16px rgba(79,70,229,.28); }
.st-key-yukleme [data-testid="stFileUploaderDropzone"] button * { display: none !important; }
.st-key-yukleme [data-testid="stFileUploaderDropzone"] button::after { content: "Bilgisayardan seç"; font-size: 15px; font-weight: 600; color: #fff; }
.oneriler { display: grid; gap: .8rem; }
.oneri { display: flex; gap: .8rem; align-items: flex-start; }
.oneri .simge { flex: none; width: 40px; height: 40px; border-radius: 12px; display: grid; place-items: center;
  background: rgba(79,70,229,.09); color: var(--ana); }
.oneri b { display: block; font-size: 16px; color: var(--metin); font-weight: 600; }
.oneri span { font-size: 14px; color: var(--soluk); line-height: 1.45; }
.bos-durum { text-align: center; padding: 2rem 1rem; border: 1px dashed var(--kenar); border-radius: 16px; background: var(--yuzey); }
.bos-durum .simge { width: 52px; height: 52px; margin: 0 auto .7rem; border-radius: 14px; display: grid; place-items: center;
  background: rgba(79,70,229,.09); color: var(--ana); }
.bos-durum .h3 { margin-bottom: .3rem; }
/* adım göstergesi */
.adimlar { display: grid; grid-template-columns: repeat(4, 1fr); gap: .7rem; margin: .4rem 0 .6rem; }
.adim { position: relative; background: var(--yuzey); border: 1px solid var(--kenar); border-radius: 14px; padding: .8rem 1rem; }
.adim .ust { display: flex; align-items: center; gap: .55rem; font-size: 16px; font-weight: 600; color: var(--ikincil); }
.adim .no { width: 28px; height: 28px; border-radius: 50%; display: grid; place-items: center; background: #F1F5F9;
  font-size: 14px; font-weight: 700; color: var(--soluk); flex: none; }
.adim .ne { font-size: 14px; color: var(--soluk); margin-top: .3rem; line-height: 1.4; }
.adim.simdi { border-color: var(--ana); box-shadow: 0 0 0 4px rgba(79,70,229,.10); }
.adim.simdi .ust { color: var(--metin); }
.adim.simdi .no { background: var(--ana); color: #fff; animation: nabiz 1.2s infinite; }
.adim.bitti .no { background: var(--basari); color: #fff; }
.adim.bitti .ust { color: var(--basari); }
.adim.hata { border-color: #FDBA74; }
.adim.hata .no { background: var(--uyari); color: #fff; }
.kalan { font-size: 15px; color: var(--ikincil); margin: .2rem 0 .8rem; }
.kalan b { color: var(--metin); }
@keyframes nabiz { 50% { box-shadow: 0 0 0 6px rgba(79,70,229,.18); } }
/* metrik (deneyler, teknik görünüm) */
[data-testid="stMetric"] { background: var(--yuzey); border-radius: 16px; padding: 1rem 1.2rem; border: 1px solid var(--kenar); }
[data-testid="stMetricLabel"] p { font-size: 14px !important; color: var(--soluk) !important; }
[data-testid="stMetricValue"] { font-size: 30px !important; }
[data-testid="stMetricDelta"], [data-testid="stMetricDelta"] * { white-space: normal !important; overflow: visible !important;
  text-overflow: clip !important; height: auto !important; font-size: 14px !important; }
[data-testid="stExpander"] details { background: var(--yuzey); border-radius: 14px; }
[data-testid="stExpander"] summary p { font-size: 16px !important; font-weight: 600; }
/* alt bilgi */
.alt-bilgi { width: 100vw; max-width: 100vw; margin: 4rem 0 0 calc(50% - 50vw); box-sizing: border-box; background: #0F172A; color: #CBD5E1; }
.alt-bilgi .ic { max-width: 1240px; margin: 0 auto; padding: 3rem 2.5rem 1.4rem; box-sizing: border-box; }
.alt-bilgi .sutunlar { display: grid; grid-template-columns: 1.1fr 1.3fr 1fr; gap: 2.5rem; }
.alt-bilgi .logo { font-size: 22px; font-weight: 800; color: #F8FAFC; display: flex; align-items: center; gap: .5rem; letter-spacing: -.02em; }
.alt-bilgi h4 { font-size: 14px; font-weight: 700; letter-spacing: .08em; text-transform: uppercase; color: #F8FAFC; margin: 0 0 .7rem; }
.alt-bilgi p, .alt-bilgi li { font-size: 15px; line-height: 1.65; color: #CBD5E1; margin: 0; }
.alt-bilgi ul { list-style: none; padding: 0; margin: 0; }
.alt-bilgi a { color: #C7D2FE !important; text-decoration: none; }
.alt-bilgi a:hover { text-decoration: underline; }
.alt-bilgi .telif { border-top: 1px solid rgba(203,213,225,.15); margin-top: 2.2rem; padding-top: 1.1rem; font-size: 14px; color: #94A3B8; }
[data-testid="stMainBlockContainer"] > div > [data-testid="stVerticalBlock"] > div:last-child { animation: none; }
@media (max-width: 1100px) {
  .h1 { font-size: 42px; } .h1.orta { font-size: 38px; }
  .st-key-ust_bant { padding-left: 1.2rem; padding-right: 1.2rem; }
}
</style>
"""

SIMGE = {  # 24 px çizgi simgeler (yerel SVG, internet gerekmez)
    "kup": '<path d="M12 2 3 7v10l9 5 9-5V7z"/><path d="M3 7l9 5 9-5M12 12v10"/>',
    "yukle": '<path d="M12 16V4m0 0-4 4m4-4 4 4"/><path d="M4 16v2a2 2 0 0 0 2 2h12a2 2 0 0 0 2-2v-2"/>',
    "islem": '<path d="M12 2v4M12 18v4M4.9 4.9l2.8 2.8M16.3 16.3l2.8 2.8M2 12h4M18 12h4M4.9 19.1l2.8-2.8M16.3 7.7l2.8-2.8"/>',
    "dondur": '<path d="M21 12a9 9 0 1 1-3-6.7"/><path d="M21 4v5h-5"/>',
    "zemin": '<rect x="3" y="3" width="18" height="18" rx="3"/><path d="M3 15h18"/>',
    "tur": '<circle cx="12" cy="12" r="8"/><path d="M12 4a8 8 0 0 1 8 8"/><path d="m20 12-2.5-2M20 12l2-2.5"/>',
    "foto": '<rect x="3" y="6" width="18" height="14" rx="2"/><circle cx="12" cy="13" r="3.5"/><path d="M8 6l1.5-2h5L16 6"/>',
    "isik": '<circle cx="12" cy="12" r="4"/><path d="M12 2v2M12 20v2M2 12h2M20 12h2M5 5l1.4 1.4M17.6 17.6 19 19M5 19l1.4-1.4M17.6 6.4 19 5"/>',
    "imlec": '<path d="M5 3l14 8-6 2-2 6z"/>',
    "github": '<path d="M9 19c-4 1.5-4-2-6-2.5m12 5v-3.5c0-1 .1-1.4-.5-2 2.8-.3 5.5-1.4 5.5-6a4.6 4.6 0 0 0-1.3-3.2 4.2 4.2 0 0 0-.1-3.2s-1.1-.3-3.5 1.3a12 12 0 0 0-6.2 0C6.5 2.8 5.4 3.1 5.4 3.1a4.2 4.2 0 0 0-.1 3.2A4.6 4.6 0 0 0 4 9.5c0 4.6 2.7 5.7 5.5 6-.6.6-.6 1.2-.5 2V21"/>',
}


def simge(ad: str, boyut: int = 22, renk: str = "#4F46E5") -> str:
    """Çizgi simge, veri URI'li <img> olarak (st.html satır içi SVG'yi temizler)."""
    from urllib.parse import quote
    svg = (f'<svg xmlns="http://www.w3.org/2000/svg" width="{boyut}" height="{boyut}" viewBox="0 0 24 24" fill="none" '
           f'stroke="{renk}" stroke-width="2" stroke-linecap="round" stroke-linejoin="round">{SIMGE[ad]}</svg>')
    return (f'<img src="data:image/svg+xml,{quote(svg)}" width="{boyut}" height="{boyut}" alt="" '
            f'style="display:inline-block;vertical-align:middle">')


def stil() -> None:
    st.html(CSS)


SAYFALAR = [("app_pages/galeri.py", "Galeri"), ("app_pages/nasil.py", "Nasıl çalışır?"), ("app_pages/deneyler.py", "Deneyler")]


def ust_bant(aktif: str) -> None:
    """Her sayfada üstte sabit bant: logo, sayfa bağlantıları, ana eylem."""
    with st.container(key="ust_bant", horizontal=True, vertical_alignment="center", gap="large"):
        with st.container(key="logo", width="content"):
            st.page_link("app_pages/galeri.py", label="Shop3D", icon=":material/deployed_code:")
        with st.container(key="ust_menu", horizontal=True, horizontal_alignment="center", gap="medium"):
            for i, (yol, ad) in enumerate(SAYFALAR):
                with st.container(key=f"menu_{'aktif' if ad == aktif else 'pasif'}_{i}", width="content"):
                    st.page_link(yol, label=ad)
        with st.container(key="eylem_ust", width="content"):
            st.page_link("app_pages/yeni.py", label="Yeni model oluştur", icon=":material/add_a_photo:")


def alt_bilgi() -> None:
    st.html(f"""<footer class="alt-bilgi"><div class="ic"><div class="sutunlar">
<div><div class="logo">{simge('kup', 24, '#A5B4FC')} Shop3D</div>
<p style="margin-top:.7rem">Ürünün etrafında çekilmiş fotoğraflardan döndürülebilir, gerçek renkli 3B model üreten bilgisayarlı görü projesi.</p></div>
<div><h4>Proje</h4><ul><li>Fırat Üniversitesi Teknoloji Fakültesi · Yazılım Mühendisliği</li><li>Hazırlayan: Beyza Polat</li>
<li>Ders sorumluları: Prof. Dr. Engin Avcı, Arş. Gör. Ömer Miraç Kökçam</li></ul></div>
<div><h4>Teknolojiler</h4><ul><li>COLMAP · kamera konumları</li><li>OpenMVS · yoğun bulut, yüzey, doku</li><li>OpenCV · öznitelik ve geometri</li>
<li style="margin-top:.6rem"><a href="https://github.com/Pltbeyzaa/Shop3D" target="_blank" rel="noopener" style="display:inline-flex;gap:.4rem;align-items:center">{simge('github', 18, '#C7D2FE')} GitHub deposu</a></li></ul></div>
</div><div class="telif">© 2026 Shop3D</div></div></footer>""")


def bolum(etiket: str, baslik: str, aciklama: str | None = None, kimlik: str | None = None) -> None:
    """Bölüm başlığı: küçük büyük harfli etiket + H2 + isteğe bağlı açıklama."""
    st.html(f'<div class="bolum"{f" id={kimlik!r}" if kimlik else ""}><span class="etiket">{etiket}</span>'
            f'<h2 class="h2">{baslik}</h2>{f"<p class=govde>{aciklama}</p>" if aciklama else ""}</div>')


def sayfa_basligi(etiket: str, baslik_html: str, aciklama: str) -> None:
    st.html(f'<div style="padding:1.6rem 0 .6rem"><span class="etiket">{etiket}</span>'
            f'<h1 class="h1 orta">{baslik_html}</h1><p class="govde">{aciklama}</p></div>')


def soru(metin: str) -> str:
    return f'<span class="soru" tabindex="0" aria-label="{metin}">?<span class="balon">{metin}</span></span>'


def rozetler_html(m: "Model") -> str:
    r = f'<span class="rozet">{m.kategori_ad}</span>'
    if m.sentetik:
        r += f'<span class="rozet sentetik" title="{SENTETIK}">{simge("kup", 14)} Sentetik</span>'
    return f'<div class="rozetler">{r}</div>'


def kart(m: "Model", on: str = "") -> None:
    """Galeri kartı: küçük resim (üzerine gelince ürünün başka açıdan fotoğrafı), rozetler, ad, tek düğme."""
    with st.container(border=True, key=f"kart_{on}{m.kimlik}", height="stretch", gap="small"):
        with st.container(key=f"gorsel_{on}{m.kimlik}", gap=None):
            if m.kucuk:
                st.image(str(m.kucuk), width="stretch", alt=f"{m.ad} 3B modeli")
            if len(m.fotolar) > 1:
                st.image(str(m.fotolar[1]), width="stretch", alt=f"{m.ad} ürününün fotoğrafı")
            st.html(f'<span class="rozet-3b">{simge("kup", 14)} 3B</span>')
        st.html(rozetler_html(m) + f'<h3 class="h3">{m.ad}</h3>')
        st.space("stretch")
        if st.button("Modeli incele", key=f"ac_{on}{m.kimlik}", icon=":material/view_in_ar:", width="stretch"):
            st.switch_page("app_pages/model.py", query_params={"m": m.kimlik})


# ---------------------------------------------------------------- 3B görüntüleyici
IPUCU_CSS = """<style>
.ipucu-3b{position:absolute;left:50%;bottom:18px;transform:translateX(-50%);display:flex;align-items:center;gap:8px;
  background:rgba(15,23,42,.82);color:#F8FAFC;font:500 14px Inter,system-ui,sans-serif;padding:8px 14px;border-radius:999px;
  pointer-events:none;transition:opacity .3s ease;white-space:nowrap}
.ipucu-3b.gizli{opacity:0}
body{position:relative}
</style>"""
IPUCU_JS = """<script>
(() => {
  const mv = document.querySelector('model-viewer'), ip = document.querySelector('.ipucu-3b');
  const gizle = () => ip && ip.classList.add('gizli');
  ['pointerdown', 'wheel', 'touchstart'].forEach(o => mv.addEventListener(o, gizle, {passive: true}));
  window.__gizle = gizle;
  const P = (() => { try { return window.parent.document; } catch (e) { return null; } })();
  if (!P || !document.body.dataset.panel) return;
  const bagla = () => {
    P.querySelectorAll('.foto-aci[data-orbit]').forEach(b => {
      if (b.dataset.bagli) return; b.dataset.bagli = '1';
      b.addEventListener('click', () => {
        mv.autoRotate = false; mv.resetTurntableRotation(0); mv.cameraTarget = 'auto auto auto';
        mv.cameraOrbit = b.dataset.orbit; gizle();
        P.querySelectorAll('.foto-aci').forEach(x => x.setAttribute('aria-pressed', x === b));
      });
    });
    P.querySelectorAll('.foto-serbest').forEach(b => {
      if (b.dataset.bagli) return; b.dataset.bagli = '1';
      b.addEventListener('click', () => {
        P.querySelectorAll('.foto-aci').forEach(x => x.setAttribute('aria-pressed', false));
        mv.cameraOrbit = '35deg 70deg auto'; mv.autoRotate = true;
      });
    });
  };
  bagla(); setInterval(bagla, 600);
})();
</script>"""


@st.cache_data(max_entries=6, show_spinner=False)
def goruntuleyici_html(veri: bytes, yukseklik: int, panel: bool = False, arka: str = "#FFFFFF") -> str:
    """Otomatik dönen model + ilk açılışta "Sürükleyerek döndürün" ipucu (etkileşimle kaybolur).
    panel=True: aynı sayfadaki .foto-aci düğmeleri (Streamlit iframe'i aynı kökenden) modeli döndürür."""
    html = visualize.model_html(veri, yukseklik, arka=arka)
    ipucu = f'<div class="ipucu-3b">{simge("imlec", 16, "#F8FAFC")} Sürükleyerek döndürün · Tekerlekle yakınlaştırın</div>'
    html = html.replace("</style>", "</style>" + IPUCU_CSS, 1).replace("</model-viewer>", "</model-viewer>" + ipucu, 1)
    if panel:
        html = html.replace("<model-viewer ", '<body data-panel="1"><model-viewer ', 1)
    return html.replace("</html>", IPUCU_JS + "</html>")


def foto_paneli_html(fotolar: list, yorungeler: list) -> str:
    """Bilgi panelindeki tıklanabilir fotoğraf açıları (görüntüleyici iframe'i bunlara bağlanır)."""
    if not fotolar:
        return ""
    dugmeler = "".join(
        f'<button class="foto-aci" type="button" data-orbit="{o}" aria-pressed="false" '
        f'aria-label="Fotoğraf {i + 1}: modeli bu açıya döndür"><img src="data:image/jpeg;base64,{_kucuk_jpeg(f, 240)}" alt=""></button>'
        if o else
        f'<button class="foto-aci" type="button" disabled title="Bu fotoğrafın kamera konumu bulunamadı">'
        f'<img src="data:image/jpeg;base64,{_kucuk_jpeg(f, 240)}" alt="Fotoğraf {i + 1}"></button>'
        for i, (f, o) in enumerate(zip(fotolar, yorungeler)))
    baslik = ("Bir fotoğrafa tıklayın, model o açıya dönsün" if any(yorungeler)
              else "Orijinal fotoğraflar")
    serbest = '<button class="foto-serbest" type="button">↻ Kendiliğinden dönmeye devam et</button>' if any(yorungeler) else ""
    return f'<div class="fotolar-baslik">{baslik}</div><div class="foto-izgara">{dugmeler}</div>{serbest}'


ACIKLAMA = {
    "kamera": "Kaç fotoğrafın kamera konumunun bulunduğu. Hepsi bulunduysa model en eksiksiz hâlindedir.",
    "aci": "Kameraların gerçek konumlarına göre ne kadar saptığı (derece). Küçük olması iyidir; 1°'nin altı çok iyi.",
    "sure": "Kamera hesabı ve dokulu model üretiminin toplam süresi.",
    "ucgen": "Yüzeyi oluşturan üçgen sayısı. Ayrıntı düzeyini gösterir; dosya 5 MB'ın altında tutulur.",
    "uzaklik": "Ürettiğimiz yüzeyin taranmış gerçek üründen ortalama uzaklığı, ürün boyuna oranla. Küçük olması iyidir.",
}


def _sure(s: float | None) -> str:
    if not s:
        return "—"
    return f"{s:.0f} s" if s < 90 else f"{s / 60:.1f} dk".replace(".", ",")


def olcumler_html(kamera: str, aci: float | None, sure_s: float | None, yuz: int | None, yuzey: dict | None = None) -> str:
    def kutu(ad, deger, anahtar):
        return f'<div class="olcum"><div class="ad">{ad} {soru(ACIKLAMA[anahtar])}</div><div class="deger">{deger}</div></div>'
    aci_metin = f"{aci:.2f}°".replace(".", ",") if aci is not None else "—"
    k = [kutu("Kamera", kamera, "kamera"), kutu("Açı hatası", aci_metin, "aci"),
         kutu("Süre", _sure(sure_s), "sure"), kutu("Üçgen", f"{yuz / 1000:.0f} bin" if yuz else "—", "ucgen")]
    if yuzey:
        k.append(kutu("Yüzey sapması", f"%{yuzey['dogruluk_ort_yuzde']:.2f}".replace(".", ","), "uzaklik"))
        k.append(f'<div class="olcum"><div class="ad">Gerçek uzaklık</div><div class="deger">{yuzey["dogruluk_ort_mm"]:.1f} mm</div></div>'.replace(".", ",", 1))
    return f'<div class="olcumler">{"".join(k)}</div>'


ADIM_ACIKLAMA = ["Fotoğraflardaki ortak noktalar eşleşir, her kameranın yeri bulunur.",
                 "Her pikselin derinliği hesaplanır, milyonlarca nokta birleşir.",
                 "Noktalardan kapalı bir yüzey çıkarılır.",
                 "Her üçgene onu en iyi gören fotoğraftan renk kaplanır."]
ADIM_PAYI = [0.3, 0.4, 0.18, 0.12]   # 36 fotoğrafta aşamaların toplam süreye oranı (galeri ölçümleri)


def tahmini_sure_dk(n_foto: int) -> float:
    """36 fotoğraf yaklaşık 6 dakika (galeri üretimi ortalaması), fotoğraf sayısıyla orantılı."""
    return max(2.0, 6.0 * n_foto / 36)


def adim_html(simdi: int, hata: bool = False, bitti: bool = False, n_foto: int = 0) -> str:
    """Adım göstergesi. simdi: üzerinde çalışılan adımın sırası (0-3); -1 henüz başlamadı."""
    parca = []
    for i, ad in enumerate(ADIMLAR):
        sinif = "bitti" if bitti or i < simdi else ("hata" if hata else "simdi") if i == simdi else ""
        isaret = "✓" if sinif == "bitti" else ("!" if sinif == "hata" else i + 1)
        parca.append(f'<div class="adim {sinif}"><div class="ust"><span class="no">{isaret}</span>{ad}</div>'
                     f'<div class="ne">{ADIM_ACIKLAMA[i]}</div></div>')
    alt = ""
    if 0 <= simdi < len(ADIMLAR) and not hata and not bitti and n_foto:
        kalan = tahmini_sure_dk(n_foto) * sum(ADIM_PAYI[simdi:])
        alt = (f'<div class="kalan">Şimdi: <b>{ADIM_ACIKLAMA[simdi]}</b> · Tahmini kalan süre: '
               f'<b>yaklaşık {max(1, round(kalan))} dakika</b></div>')
    return '<div class="adimlar">' + "".join(parca) + "</div>" + alt


def urun_gorunumu(glb: bytes, fotolar: list, kareler: list | None, rec: Rekonstruksiyon | None, baslik_html: str,
                  olcum_html: str, dosya_adi: str, anahtar: str, alt: Callable[[], None] | None = None) -> None:
    """Ürün detay düzeni: solda büyük görüntüleyici (~%60), sağda bilgi paneli; ikinci sekmede teknik görünüm."""
    model_sekme, teknik = st.tabs([":material/view_in_ar: Model", ":material/scatter_plot: Teknik görünüm"])
    with model_sekme:
        fotolar = list(fotolar)[:4]
        yorungeler = kamera_yorungeleri(rec, list(kareler)[:len(fotolar)]) if fotolar and kareler else [None] * len(fotolar)
        sol, sag = st.columns([3, 2], gap="large")
        with sol, st.container(key=f"panel_{anahtar}_model"):
            st.iframe(goruntuleyici_html(glb, 600, panel=any(yorungeler)), height=600,
                      alt="Döndürülebilir dokulu 3B model")
        with sag:
            st.html(baslik_html + olcum_html + foto_paneli_html(fotolar, yorungeler))
            with st.container(key="indir"):
                st.download_button("GLB olarak indir", glb, file_name=dosya_adi, mime="model/gltf-binary", type="primary",
                                   icon=":material/download:", key=f"indir_{anahtar}", width="stretch")
            st.caption("GLB dosyası Blender, Windows 3D Görüntüleyici ve web sitelerinde açılır.")
        if alt:
            alt()
    with teknik:
        if rec is None:
            st.info("Bu model için nokta bulutu kaydı yok.", icon=":material/info:")
        else:
            teknik_gorunum(rec, anahtar)


def teknik_gorunum(rec: Rekonstruksiyon, anahtar: str) -> None:
    """Seyrek nokta bulutu ve kameralar (önceki arayüzün nokta bulutu görünümü)."""
    a, b, c = st.columns(3)
    temiz = a.toggle("Aykırı noktaları temizle", True, key=f"temiz_{anahtar}")
    dbscan = b.toggle("Yalnızca en büyük kümeyi tut (DBSCAN)", False, disabled=not temiz, key=f"dbscan_{anahtar}")
    kamera = c.toggle("Kameraları göster", True, key=f"kamera_{anahtar}")
    P, renk, sayilar = rec.noktalar, rec.renkler, {}
    if temiz:
        P, renk, sayilar = pointcloud.temizle(P, renk, dbscan=dbscan)
    with st.grid(3, gap="medium"):
        st.metric("3B nokta", len(P), delta=len(P) - len(rec.noktalar) or None, delta_color="off")
        st.metric("Geri izdüşüm hatası", f"{rec.hata_px:.2f} px")
        st.metric("SfM süresi", _sure(sum(rec.sureler.values())))
    sekil = visualize.figur(P, renk, rec, kameralar=kamera, yukseklik=560)
    sekil.update_layout(font=dict(family="Inter, sans-serif", size=14, color="#0F172A"), legend_font_size=14)
    st.plotly_chart(sekil, width="stretch",
                    key=f"bulut_{anahtar}")
    if sayilar:
        st.caption("Temizlik: " + " → ".join(f"{k}: {v}" for k, v in sayilar.items()))
    with tempfile.TemporaryDirectory() as d:
        veri = pointcloud.ply_kaydet(Path(d) / "model.ply", P, renk).read_bytes()
    st.download_button("PLY dosyasını indir", veri, file_name="shop3d_nokta_bulutu.ply",
                       mime="application/octet-stream", icon=":material/download:", key=f"ply_{anahtar}")
