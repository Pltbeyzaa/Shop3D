"""Yeni model: fotoğraf yükleme, adım adım ilerleme (Kameralar -> Yoğun bulut -> Yüzey -> Doku) ve sonuç."""
import io
import json
import logging
import tempfile
import time
from pathlib import Path

import streamlit as st

from src import arayuz, mvs_openmvs, preprocessing as pre, sfm_colmap, sfm_opencv, urun_adlari

AZ_FOTO = 20  # bunun altında uyarı gösterilir; işlem engellenmez (05 deneyleri: 9-18 fotoğrafta başarı düşük)

KOK = arayuz.KOK
COLMAP, OPENCV = "COLMAP (dokulu model)", "Kendi OpenCV hattımız (yalnızca nokta bulutu)"
gunluk = logging.getLogger("shop3d")


def hazir_setler() -> dict[str, Path]:
    """Örnek fotoğraf setleri (yerel ABO verisi): kısa Türkçe adla, terrazzo saksı başta."""
    setler = {}
    for bilgi in sorted((KOK / "data/abo").glob("*/info.json")):
        b = json.loads(bilgi.read_text(encoding="utf-8"))
        tur = arayuz.KATEGORI_AD.get(b["product_type"], b["product_type"].title())
        ad = urun_adlari.kisa_ad(f"{bilgi.parent.name}_36", b["item_name"][:50])
        setler[f"{ad} ({tur})"] = bilgi.parent
    return dict(sorted(setler.items(), key=lambda kv: (kv[1].name != "planter_cc4b362e", kv[0])))


def sonucu_temizle() -> None:
    for k in ("yeni_sonuc", "yeni_hata"):
        st.session_state.pop(k, None)


ONERILER = [("zemin", "Sade zemin", "Tek renkli, desensiz bir masa ya da kâğıt; ürün zeminden ayrışsın."),
            ("tur", "Tam tur", "Ürünün etrafında dolaşın; ardışık fotoğraflar %70 örtüşsün."),
            ("foto", "25–40 fotoğraf", "Daha azında model çoğu zaman kurulamıyor; 36 idealdir."),
            ("isik", "İyi ışık", "Gölgesiz, yumuşak gün ışığı; parlama ve flaştan kaçının.")]

arayuz.sayfa_basligi("Yeni model", 'Fotoğraflarınızı <span class="vurgulu">3B modele</span> çevirin',
                     "Fotoğrafları yükleyin ve “3B model oluştur”a basın. Sistem dört adımda çalışır; her adımda ne "
                     "yapıldığını ve kalan süreyi aşağıda görürsünüz.")
gosterge = st.empty()
gosterge.html(arayuz.adim_html(-1))

sol, sag = st.columns([3, 2], gap="large")
abo = False
with sol:
    kaynak_turu = st.segmented_control("Kaynak", ["Kendi fotoğraflarım", "Örnek fotoğraflarla dene"],
                                       default="Kendi fotoğraflarım", key="kaynak_turu", label_visibility="collapsed",
                                       on_change=sonucu_temizle)
    if kaynak_turu == "Örnek fotoğraflarla dene":
        setler = hazir_setler()
        if not setler:
            st.warning("Örnek veri bu bilgisayarda yok. Önce `python scripts/00_download_abo.py` çalıştırın.",
                       icon=":material/warning:")
            st.stop()
        klasor = setler[st.selectbox("Örnek ürün", list(setler), key="hazir_urun", on_change=sonucu_temizle,
                                     help="Döner tablada çekilmiş gerçek ürün fotoğrafları (Amazon Berkeley Objects).")]
        abo = (klasor / "info.json").exists()
        yollar = pre.goruntu_yollari(klasor, 72 // 36 if abo and len(list(klasor.glob("*.jpg"))) == 72 else 1)
        kaynaklar, adlar = yollar, [p.name for p in yollar]
        st.caption(f"{len(adlar)} örnek fotoğraf hazır. Aşağıdaki “3B model oluştur” düğmesiyle başlatın.")
    else:
        with st.container(key="yukleme"):
            dosyalar = st.file_uploader("Fotoğrafları buraya sürükleyip bırakın ya da bilgisayarınızdan seçin",
                                        accept_multiple_files=True, type=[u[1:] for u in sorted(pre.UZANTILAR)],
                                        key="dosyalar", on_change=sonucu_temizle, label_visibility="collapsed")
        dosyalar = sorted(dosyalar or [], key=lambda d: d.name)
        kaynaklar, adlar = [io.BytesIO(d.getvalue()) for d in dosyalar], [d.name for d in dosyalar]
with sag, st.container(key="panel_oneriler", border=True):
    st.html('<span class="etiket">Çekim önerileri</span><h3 class="h3" style="margin-bottom:1rem">İyi bir model için</h3>'
            '<div class="oneriler">' + "".join(
                f'<div class="oneri"><span class="simge">{arayuz.simge(s)}</span><div><b>{b}</b><span>{m}</span></div></div>'
                for s, b, m in ONERILER) + "</div>")

with st.expander("Gelişmiş ayarlar", icon=":material/tune:"):
    yontem = st.radio("Kamera hesabı", [COLMAP, OPENCV], key="yontem", on_change=sonucu_temizle)
    sirali = st.checkbox("Fotoğraflar tam tur boyunca sırayla çekildi", value=abo, key=f"sirali_{abo}",
                         help="Yalnızca komşu kareler eşleştirilir; daha hızlı ve tekrarlı desende daha güvenlidir. "
                              "Dosya adları çekim sırasında olmalıdır.")

if not adlar and "yeni_sonuc" not in st.session_state:
    st.html(f'<div class="bos-durum"><div class="simge">{arayuz.simge("foto", 26)}</div>'
            '<h3 class="h3">Henüz fotoğraf yok</h3><p class="aciklama">Ürününüzün etrafında dolaşarak çektiğiniz '
            'fotoğrafları yukarıdaki alana bırakın ya da “Örnek fotoğraflarla dene”yi seçin.</p></div>')
if 0 < len(adlar) < AZ_FOTO:
    st.warning(f"{len(adlar)} fotoğraf seçildi. En az 20–25 fotoğraf önerilir: deneylerde 9 ya da 18 fotoğrafla "
               "model çoğu zaman doğru kurulamadı. Yine de devam edebilirsiniz.", icon=":material/photo_camera:")

if adlar:
    with st.expander(f"Önizleme ({len(adlar)} fotoğraf)", icon=":material/photo_library:"):
        with st.grid("auto", min_column_width=110, gap="small"):
            for k, ad in list(zip(kaynaklar, adlar))[:24]:
                try:
                    st.image(str(k) if isinstance(k, Path) else k.getvalue(), caption=ad, width="stretch")
                except Exception:  # bozuk ya da görüntü olmayan dosya: sayfayı düşürmesin
                    st.caption(f":material/broken_image: {ad} okunamadı")
        if len(adlar) > 24:
            st.caption(f"... ve {len(adlar) - 24} fotoğraf daha")

with st.container(horizontal=True, vertical_alignment="center", gap="medium"):
    with st.container(key="buyuk_dugme", width=320):
        basla = st.button("3B model oluştur", type="primary", icon=":material/auto_awesome:", key="basla",
                          disabled=len(adlar) < 3, width="stretch")
    if len(adlar) >= 3:
        st.caption(f"{len(adlar)} fotoğraf · tahmini süre yaklaşık {round(arayuz.tahmini_sure_dk(len(adlar)))} dakika")
    elif "yeni_sonuc" not in st.session_state:
        st.caption("Başlamak için en az 3 fotoğraf gerekli.")


def calistir() -> None:
    sonucu_temizle()
    t0, adim = time.perf_counter(), [0]
    n = len(kaynaklar)
    gosterge.html(arayuz.adim_html(0, n_foto=n))
    with st.status("Kameralar hesaplanıyor...", expanded=True) as durum:
        def bildir(m: str) -> None:
            m = m.strip()
            yeni = next((i for i, a in ((1, "düzeltiliyor"), (1, "Yoğun"), (2, "Yüzey"), (3, "Doku")) if a in m), None)
            if yeni is not None and yeni != adim[0]:
                adim[0] = yeni
                gosterge.html(arayuz.adim_html(yeni, n_foto=n))
            if not m.startswith(("hazirlik", "yogun", "yuzey", "doku", "iyilestirme")):
                durum.update(label=m, expanded=True)
            durum.write(f"`{time.perf_counter() - t0:5.0f} s` {m}")

        try:
            for k in kaynaklar:
                if hasattr(k, "seek"):
                    k.seek(0)
            goruntuler = [pre.yukle(k, ad=a, maks_kenar=1200 if abo else 1600) for k, a in zip(kaynaklar, adlar)]
        except Exception:
            gunluk.exception("Fotoğraflar okunamadı")
            st.session_state.yeni_hata = "Fotoğraflar okunamadı. Dosyaların bozuk olmadığından ve görüntü olduğundan emin olun."
            gosterge.html(arayuz.adim_html(0, hata=True))
            durum.update(label="Fotoğraflar okunamadı", state="error", expanded=False)
            return
        calisma = tempfile.TemporaryDirectory(prefix="shop3d_", ignore_cleanup_errors=True)
        try:
            if yontem == COLMAP:
                rec = sfm_colmap.rekonstrukte_et(goruntuler, calisma=calisma.name, ilerleme=bildir, sirali=sirali)
            else:
                rec = sfm_opencv.rekonstrukte_et(goruntuler, "sift", ba=True, ilerleme=bildir, sirali=sirali)
        except Exception:
            gunluk.exception("SfM başarısız")
            st.session_state.yeni_hata = ("Kamera konumları bulunamadı. 25–40 fotoğraf çekin, kareler arasında %70 "
                                          "örtüşme bırakın; düz renkli ürünün altına desenli bir zemin koyun.")
            gosterge.html(arayuz.adim_html(0, hata=True))
            durum.update(label="Kameralar hesaplanamadı", state="error", expanded=False)
            calisma.cleanup()
            return
        aci = None
        if abo:
            from importlib.util import module_from_spec, spec_from_file_location
            t = spec_from_file_location("rek", KOK / "scripts/04_reconstruct.py")
            b = module_from_spec(t)
            t.loader.exec_module(b)
            aci = b.aci_hatasi(rec)
        sonuc = {"rec": rec, "kamera": f"{len(rec.pozlar)}/{rec.n_goruntu}", "aci": aci,
                 "sure": sum(rec.sureler.values()), "glb": None}
        sec = [round(i * len(kaynaklar) / 4) for i in range(4)] if len(kaynaklar) >= 4 else range(len(kaynaklar))
        sonuc["fotolar"] = [k.read_bytes() if isinstance(k, Path) else k.getvalue() for k in (kaynaklar[i] for i in sec)]
        sonuc["kareler"] = [adlar[i] for i in sec]
        if yontem == COLMAP:
            if not mvs_openmvs.kurulu():
                st.session_state.yeni_hata = "OpenMVS kurulu değil; yalnızca nokta bulutu üretildi. README'deki kurulum adımına bakın."
            else:
                try:
                    m = mvs_openmvs.olustur(calisma.name, Path(calisma.name) / "model.glb", bildir)
                    sonuc.update(glb=m.glb.read_bytes(), yuz=m.sayilar["yuz"], sure=sonuc["sure"] + sum(m.sureler.values()))
                except Exception:
                    gunluk.exception("MVS başarısız")
                    st.session_state.yeni_hata = ("Kameralar bulundu ama dokulu model oluşturulamadı. Nokta bulutu "
                                                  "\"Teknik görünüm\" sekmesinde. Parlak ve düz renkli yüzeylerden kaçının.")
        calisma.cleanup()
        st.session_state.yeni_sonuc = sonuc
        durum.update(label=f"Tamamlandı ({time.perf_counter() - t0:.0f} s)", state="complete", expanded=False)
    st.rerun()


if basla:
    calistir()

if hata := st.session_state.get("yeni_hata"):
    st.warning(hata, icon=":material/warning:")
if sonuc := st.session_state.get("yeni_sonuc"):
    gosterge.html(arayuz.adim_html(4 if sonuc["glb"] else 1, bitti=bool(sonuc["glb"]), hata=not sonuc["glb"]))
    if sonuc["glb"]:
        arayuz.bolum("Sonuç", "Modeliniz hazır")
        baslik = ('<div class="rozetler"><span class="rozet">Yeni model</span></div><h3 class="h3" style="font-size:22px">'
                  'Döndürün, fotoğraflarla karşılaştırın, indirin</h3>')
        arayuz.urun_gorunumu(sonuc["glb"], sonuc["fotolar"], sonuc.get("kareler"), sonuc["rec"], baslik,
                             arayuz.olcumler_html(sonuc["kamera"], sonuc["aci"], sonuc["sure"], sonuc.get("yuz")),
                             "shop3d_model.glb", "yeni")
    else:
        arayuz.teknik_gorunum(sonuc["rec"], "yeni")
