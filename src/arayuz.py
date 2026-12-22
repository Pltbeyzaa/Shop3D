"""
AŞAMA 9 - Arayüzün ortak parçaları
==================================

NE YAPAR?
    Galeri, model ve yeni model sayfalarının ortak kullandığı parçalar: kayıtlı modellerin
    listesi, tema CSS'i, başlık bandı, adım göstergesi, model görünümü (3B görüntüleyici,
    fotoğraflar, ölçüm kartları, GLB indirme) ve nokta bulutu için teknik görünüm.
    Fotoğraf <-> Model: bir fotoğrafa tıklanınca görüntüleyici o fotoğrafın kamera açısına döner.

NEDEN CSS?
    Renk, yazı tipi ve köşeler .streamlit/config.toml'dadır. CSS yalnızca temanın veremediği
    şeyler içindir: kart gölgesi ve hover efekti, degrade başlık bandı, büyük yükleme alanı.
    Seçiciler Streamlit'in iç sınıflarına değil, key= ile verilen .st-key-* sınıflarına ve
    data-testid özniteliklerine dayanır.
"""
from __future__ import annotations

import base64
import io
import json
import tempfile
from dataclasses import dataclass, field
from pathlib import Path

import streamlit as st

from . import kayit, pointcloud, urun_adlari, visualize
from .geometry import Rekonstruksiyon

KOK = Path(__file__).resolve().parent.parent
KAYITLI, GALERI, ORNEK = KOK / "outputs/kayitli", KOK / "outputs/galeri", KOK / "outputs/ornek"
KATEGORI_AD = {"PLANTER": "Saksı", "VASE": "Vazo", "PILLOW": "Yastık", "OTTOMAN": "Puf",
               "LAMP": "Lamba", "STORAGE_BOX": "Saklama", "STOOL_SEATING": "Oturma", "SHOE": "Ayakkabı", "BASKET": "Sepet", "CHAIR": "Sandalye", "ORNEK": "Örnek sahne"}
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


@st.cache_data(max_entries=4, show_spinner=False)
def goruntuleyici_html(veri: bytes, yukseklik: int) -> str:
    return visualize.model_html(veri, yukseklik, arka="#ffffff")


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


@st.cache_data(max_entries=4, show_spinner=False)
def karsilastirma_html(veri: bytes, fotolar: tuple, yorungeler: tuple, yukseklik: int) -> str:
    """Görüntüleyici + tıklanabilir fotoğraflar tek sayfada (Streamlit görselleri iframe'e ulaşamaz)."""
    dugmeler = "".join(
        f'<button class="foto" type="button" data-orbit="{o}" aria-pressed="false" '
        f'aria-label="Fotoğraf {i + 1}: modeli bu fotoğrafın açısına döndür">'
        f'<img src="data:image/jpeg;base64,{_kucuk_jpeg(f)}" alt=""></button>'
        if o else
        f'<button class="foto" type="button" disabled title="Bu fotoğrafın kamerası yerleşmedi">'
        f'<img src="data:image/jpeg;base64,{_kucuk_jpeg(f)}" alt="Fotoğraf {i + 1}"></button>'
        for i, (f, o) in enumerate(zip(fotolar, yorungeler)))
    sayfa = visualize.model_html(veri, yukseklik, arka="#ffffff")
    bas, son = sayfa.split("<model-viewer ", 1)
    govde, betik = son.split("</model-viewer>", 1)
    stil = f"""<style>
body{{font-family:Inter,system-ui,sans-serif;color:#1e1b2e}}
.duzen{{display:grid;grid-template-columns:minmax(0,3fr) minmax(180px,1fr);gap:28px;align-items:start}}
.yan h4{{margin:4px 0 4px;font-size:15px;font-weight:600}} .yan p{{margin:0 0 12px;font-size:13px;color:#6b6780;line-height:1.4}}
.fotolar{{display:grid;grid-template-columns:1fr 1fr;gap:8px}}
.foto{{padding:0;border:2px solid transparent;border-radius:12px;background:#f4f3f8;cursor:pointer;overflow:hidden;
  aspect-ratio:1;transition:border-color .15s,transform .15s}}
.foto img{{width:100%;height:100%;object-fit:cover;display:block}}
.foto:hover:not(:disabled){{transform:translateY(-2px);border-color:#c4b5fd}}
.foto:focus-visible{{outline:3px solid #6d28d9;outline-offset:2px}}
.foto[aria-pressed=true]{{border-color:#6d28d9}} .foto:disabled{{cursor:not-allowed;opacity:.45}}
#serbest{{margin-top:12px;width:100%;padding:8px 10px;border-radius:10px;border:1px solid #e4e1ee;background:#fff;
  font:inherit;font-size:13px;color:#1e1b2e;cursor:pointer}} #serbest:hover{{border-color:#6d28d9;color:#6d28d9}}
#serbest[hidden]{{display:none}}
@media (max-width:640px){{.duzen{{grid-template-columns:1fr;gap:12px}} .fotolar{{grid-template-columns:repeat(4,1fr)}}
  model-viewer{{height:{yukseklik - 170}px!important}}}}
</style>"""
    js = """<script>
const mv = document.querySelector('model-viewer'), serbest = document.getElementById('serbest');
const dugmeler = document.querySelectorAll('.foto[data-orbit]');
dugmeler.forEach(b => b.addEventListener('click', () => {
  mv.autoRotate = false; mv.resetTurntableRotation(0);
  mv.cameraTarget = 'auto auto auto'; mv.cameraOrbit = b.dataset.orbit;
  dugmeler.forEach(x => x.setAttribute('aria-pressed', x === b)); serbest.hidden = false;
}));
serbest.addEventListener('click', () => {
  dugmeler.forEach(x => x.setAttribute('aria-pressed', false)); serbest.hidden = true;
  mv.cameraOrbit = '35deg 70deg auto'; mv.autoRotate = true;
});
</script>"""
    return (bas.replace("</style>", "</style>" + stil, 1) + '<div class="duzen"><model-viewer ' + govde
            + '</model-viewer><div class="yan"><h4>Orijinal fotoğraflar</h4>'
            '<p>Bir fotoğrafa tıklayın: model o fotoğrafın çekildiği açıya döner.</p>'
            f'<div class="fotolar">{dugmeler}</div>'
            '<button id="serbest" type="button" hidden>Kendiliğinden dönmeye devam et</button></div></div>'
            + betik.replace("</html>", js + "</html>"))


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


# ---------------------------------------------------------------- görünüm
CSS = """
<style>
.st-key-baslik_bandi { background: linear-gradient(120deg, #4f46e5 0%, #7c3aed 55%, #c026d3 100%);
  border-radius: 24px; padding: 1.6rem 2rem; box-shadow: 0 12px 32px rgba(91, 33, 182, .25); }
.st-key-baslik_bandi * { color: #fff !important; }
.st-key-baslik_bandi h1 { font-size: 2.1rem; letter-spacing: -.02em; margin: 0; padding: 0; }
.st-key-baslik_bandi p { opacity: .9; margin: 0; }
[class*="st-key-kart_"] { background: #fff; border: 1px solid #ece9f5 !important; border-radius: 20px !important;
  box-shadow: 0 4px 16px rgba(30, 27, 46, .06); transition: transform .18s ease, box-shadow .18s ease; }
[class*="st-key-kart_"]:hover { transform: translateY(-4px); box-shadow: 0 14px 30px rgba(91, 33, 182, .16); }
[class*="st-key-kart_"] img { aspect-ratio: 1; object-fit: contain; border-radius: 14px; background: radial-gradient(circle at 50% 40%, #fbfaff, #f1eef9); }
[class*="st-key-panel_"] { background: #fff; border: 1px solid #ece9f5 !important; border-radius: 20px !important;
  box-shadow: 0 4px 16px rgba(30, 27, 46, .06); }
[data-testid="stMetric"] { background: #fff; border-radius: 18px; padding: .9rem 1.1rem;
  box-shadow: 0 4px 14px rgba(30, 27, 46, .06); border: 1px solid #ece9f5; }
[data-testid="stMetricDelta"], [data-testid="stMetricDelta"] * { white-space: normal !important;
  overflow: visible !important; text-overflow: clip !important; height: auto !important; }
.stButton button[kind="primary"], .stDownloadButton button[kind="primary"] {
  background: linear-gradient(120deg, #4f46e5, #7c3aed); border: none; box-shadow: 0 6px 16px rgba(91, 33, 182, .3);
  transition: transform .15s ease, box-shadow .15s ease; }
.stButton button[kind="primary"]:hover, .stDownloadButton button[kind="primary"]:hover {
  transform: translateY(-1px); box-shadow: 0 10px 22px rgba(91, 33, 182, .38); }
.stButton button[kind="primary"]:disabled { background: #d9d4ea; color: #7a7591; box-shadow: none; transform: none; }
.st-key-yukleme [data-testid="stFileUploaderDropzone"] { flex-direction: column; align-items: center; gap: .8rem; min-height: 230px; border: 2px dashed #a78bfa;
  border-radius: 22px; background: linear-gradient(180deg, #fbfaff, #f3effe); justify-content: center;
  transition: background .2s ease, border-color .2s ease; }
.st-key-yukleme [data-testid="stFileUploaderDropzone"]::before { content: "⬆"; font-size: 2.2rem; color: #7c3aed; }
.st-key-yukleme [data-testid="stFileUploaderDropzone"]:hover { border-color: #6d28d9; background: #efe9fe; }
.adimlar { display: flex; gap: .6rem; align-items: center; flex-wrap: wrap; margin: .4rem 0 1rem; }
.adim { display: flex; align-items: center; gap: .5rem; padding: .55rem 1rem; border-radius: 999px;
  background: #fff; border: 1px solid #e2def0; color: #6b6780; font-weight: 600; font-size: .92rem; }
.adim .no { width: 1.6rem; height: 1.6rem; border-radius: 50%; display: grid; place-items: center;
  background: #eeecf7; font-size: .8rem; }
.adim.simdi { border-color: #7c3aed; color: #4c1d95; box-shadow: 0 0 0 4px rgba(124, 58, 237, .12); }
.adim.simdi .no { background: linear-gradient(120deg, #4f46e5, #7c3aed); color: #fff; animation: nabiz 1.2s infinite; }
.adim.bitti { color: #166534; border-color: #bbf7d0; background: #f0fdf4; }
.adim.bitti .no { background: #22c55e; color: #fff; }
.adim.hata { color: #991b1b; border-color: #fecaca; background: #fef2f2; }
.adim.hata .no { background: #ef4444; color: #fff; }
.ok { color: #c4bfd6; font-weight: 700; }
@keyframes nabiz { 50% { box-shadow: 0 0 0 6px rgba(124, 58, 237, .18); } }
</style>
"""


def stil_ve_bant() -> None:
    st.html(CSS)
    with st.container(key="baslik_bandi"):
        st.markdown("# Shop3D")
        st.markdown("Ürün fotoğraflarından döndürülebilir, gerçek renkli 3B model")


def adim_html(simdi: int, hata: bool = False, bitti: bool = False) -> str:
    """Adım göstergesi. simdi: üzerinde çalışılan adımın sırası (0-3); -1 henüz başlamadı."""
    parca = []
    for i, ad in enumerate(ADIMLAR):
        sinif = "bitti" if bitti or i < simdi else ("hata" if hata else "simdi") if i == simdi else ""
        isaret = "✓" if sinif == "bitti" else ("!" if sinif == "hata" else i + 1)
        parca.append(f'<div class="adim {sinif}"><span class="no">{isaret}</span>{ad}</div>')
    return '<div class="adimlar">' + '<span class="ok">→</span>'.join(parca) + "</div>"


def _sure(s: float | None) -> str:
    if not s:
        return "—"
    return f"{s:.0f} s" if s < 90 else f"{s / 60:.1f} dk".replace(".", ",")


def olcum_kartlari(kamera: str, aci: float | None, sure_s: float | None, yuz: int | None) -> None:
    with st.grid(4, min_column_width=160, gap="medium"):
        st.metric("Kamera", kamera)
        st.metric("Açı hatası", f"{aci:.2f}°" if aci is not None else "—",
                  delta=None if aci is not None else "Bu fotoğraflar için gerçek kamera açıları bilinmiyor",
                  delta_color="off", delta_arrow="off",
                  help="Gerçek dönüş açılarına göre ortalama kamera hatası. Yalnızca açısı bilinen "
                       "(döner tablalı) çekimlerde ölçülebilir.")
        st.metric("Süre", _sure(sure_s), help="Kamera hesabı (SfM) ve dokulu model (MVS) toplamı.")
        st.metric("Üçgen", f"{yuz / 1000:.0f} bin" if yuz else "—")


def model_gorunumu(glb: bytes, fotolar: list, kamera: str, aci: float | None, sure_s: float | None,
                   yuz: int | None, rec: Rekonstruksiyon | None, anahtar: str, dosya_adi: str,
                   kareler: list[str] | None = None) -> None:
    """Büyük görüntüleyici + yanında fotoğraflar, altında ölçümler ve indirme; ikinci sekmede nokta bulutu.
    kareler: her fotoğrafın kayıttaki görüntü adı. Verilirse ve pozlar varsa fotoğraflar görüntüleyiciyle
    aynı sayfaya konur; birine tıklamak modeli o fotoğrafın açısına döndürür."""
    model_sekme, teknik = st.tabs([":material/view_in_ar: Model", ":material/scatter_plot: Teknik görünüm"])
    with model_sekme:
        fotolar = list(fotolar)[:4]
        yorungeler = kamera_yorungeleri(rec, list(kareler)[:len(fotolar)]) if fotolar and kareler else []
        if any(yorungeler):
            with st.container(key=f"panel_{anahtar}_model"):
                st.iframe(karsilastirma_html(glb, tuple(fotolar), tuple(yorungeler), 560), height=560,
                          alt="Döndürülebilir dokulu 3B model ve tıklanabilir orijinal fotoğraflar")
            st.caption("Sürükleyerek döndürün, tekerlekle yakınlaştırın.")
        else:
            sol, sag = st.columns([3, 1], gap="large")
            with sol, st.container(key=f"panel_{anahtar}_model"):
                st.iframe(goruntuleyici_html(glb, 560), height=560, alt="Döndürülebilir dokulu 3B model")
            with sag:
                st.markdown("**Orijinal fotoğraflar**")
                if fotolar:
                    with st.grid(2, min_column_width=100, gap="small"):
                        for i, f in enumerate(fotolar):
                            st.image(str(f) if isinstance(f, Path) else f, width="stretch",
                                     alt=f"Ürünün orijinal fotoğrafı {i + 1}")
                else:
                    st.caption("Fotoğraf yok.")
                st.caption("Sürükleyerek döndürün, tekerlekle yakınlaştırın.")
        olcum_kartlari(kamera, aci, sure_s, yuz)
        st.download_button("GLB dosyasını indir", glb, file_name=dosya_adi, mime="model/gltf-binary",
                           type="primary", icon=":material/download:", key=f"indir_{anahtar}")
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
    st.plotly_chart(visualize.figur(P, renk, rec, kameralar=kamera, yukseklik=560), width="stretch",
                    key=f"bulut_{anahtar}")
    if sayilar:
        st.caption("Temizlik: " + " → ".join(f"{k}: {v}" for k, v in sayilar.items()))
    with tempfile.TemporaryDirectory() as d:
        veri = pointcloud.ply_kaydet(Path(d) / "model.ply", P, renk).read_bytes()
    st.download_button("PLY dosyasını indir", veri, file_name="shop3d_nokta_bulutu.ply",
                       mime="application/octet-stream", icon=":material/download:", key=f"ply_{anahtar}")
