"""Yeni model: fotoğraf yükleme, adım adım ilerleme (Kameralar -> Yoğun bulut -> Yüzey -> Doku) ve sonuç."""
import io
import json
import logging
import tempfile
import time
from pathlib import Path

import streamlit as st

from src import arayuz, mvs_openmvs, preprocessing as pre, sfm_colmap, sfm_opencv

AZ_FOTO = 20  # bunun altında uyarı gösterilir; işlem engellenmez (05 deneyleri: 9-18 fotoğrafta başarı düşük)

KOK = arayuz.KOK
COLMAP, OPENCV = "COLMAP (dokulu model)", "Kendi OpenCV hattımız (yalnızca nokta bulutu)"
gunluk = logging.getLogger("shop3d")


def hazir_setler() -> dict[str, Path]:
    setler = {}
    for bilgi in sorted((KOK / "data/abo").glob("*/info.json")):
        b = json.loads(bilgi.read_text(encoding="utf-8"))
        setler[f"{arayuz.KATEGORI_AD.get(b['product_type'], b['product_type'].title())} – {b['item_name'][:60]}"] = bilgi.parent
    if (ornek := KOK / "data/sample/SceauxCastle/images").exists():
        setler["Örnek sahne – Sceaux Şatosu (11 fotoğraf)"] = ornek
    return setler


def sonucu_temizle() -> None:
    for k in ("yeni_sonuc", "yeni_hata"):
        st.session_state.pop(k, None)


st.markdown("### Yeni model oluştur")
st.info("En iyi sonuç için ürünü sade, tek renkli bir zeminde, etrafında tam tur atarak 25–40 fotoğrafla çekin.",
        icon=":material/photo_camera:")
gosterge = st.empty()
gosterge.html(arayuz.adim_html(-1))

kaynak_turu = st.segmented_control("Kaynak", ["Fotoğraf yükle", "Hazır ürün"], default="Fotoğraf yükle",
                                   key="kaynak_turu", label_visibility="collapsed", on_change=sonucu_temizle)
abo = False
if kaynak_turu == "Hazır ürün":
    setler = hazir_setler()
    if not setler:
        st.warning("Hazır veri yok. Önce `python scripts/00_download_abo.py` çalıştırın.")
        st.stop()
    klasor = setler[st.selectbox("Ürün", list(setler), key="hazir_urun", on_change=sonucu_temizle)]
    abo = (klasor / "info.json").exists()
    yollar = pre.goruntu_yollari(klasor, 72 // 36 if abo and len(list(klasor.glob("*.jpg"))) == 72 else 1)
    kaynaklar, adlar = yollar, [p.name for p in yollar]
else:
    with st.container(key="yukleme"):
        dosyalar = st.file_uploader("Fotoğrafları buraya sürükleyip bırakın ya da seçin", accept_multiple_files=True,
                                    type=[u[1:] for u in sorted(pre.UZANTILAR)], key="dosyalar",
                                    on_change=sonucu_temizle)
    dosyalar = sorted(dosyalar or [], key=lambda d: d.name)
    kaynaklar, adlar = [io.BytesIO(d.getvalue()) for d in dosyalar], [d.name for d in dosyalar]

with st.expander("Gelişmiş ayarlar", icon=":material/tune:"):
    yontem = st.radio("Kamera hesabı", [COLMAP, OPENCV], key="yontem", on_change=sonucu_temizle)
    sirali = st.checkbox("Fotoğraflar tam tur boyunca sırayla çekildi", value=abo, key=f"sirali_{abo}",
                         help="Yalnızca komşu kareler eşleştirilir; daha hızlı ve tekrarlı desende daha güvenlidir. "
                              "Dosya adları çekim sırasında olmalıdır.")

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

basla = st.button("3B model oluştur", type="primary", icon=":material/auto_awesome:", key="basla",
                  disabled=len(adlar) < 3)
if len(adlar) < 3 and "yeni_sonuc" not in st.session_state:
    st.caption("Başlamak için en az 3 fotoğraf gerekli.")



def calistir() -> None:
    sonucu_temizle()
    t0, adim = time.perf_counter(), [0]
    gosterge.html(arayuz.adim_html(0))
    with st.status("Kameralar hesaplanıyor...", expanded=True) as durum:
        def bildir(m: str) -> None:
            m = m.strip()
            yeni = next((i for i, a in ((1, "düzeltiliyor"), (1, "Yoğun"), (2, "Yüzey"), (3, "Doku")) if a in m), None)
            if yeni is not None and yeni != adim[0]:
                adim[0] = yeni
                gosterge.html(arayuz.adim_html(yeni))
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
        arayuz.model_gorunumu(sonuc["glb"], sonuc["fotolar"], sonuc["kamera"], sonuc["aci"], sonuc["sure"],
                              sonuc.get("yuz"), sonuc["rec"], "yeni", "shop3d_model.glb", kareler=sonuc.get("kareler"))
    else:
        arayuz.teknik_gorunum(sonuc["rec"], "yeni")
