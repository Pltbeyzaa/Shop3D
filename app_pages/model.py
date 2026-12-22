"""Model sayfası: büyük 3B görüntüleyici, orijinal fotoğraflar, ölçümler ve teknik görünüm."""
import streamlit as st

from src import arayuz, kayit

kimlik = st.query_params.get("m", "")
model = arayuz.bul(kimlik) if kimlik else None

if st.button("Galeriye dön", icon=":material/arrow_back:", key="geri"):
    st.switch_page("app_pages/galeri.py")

if model is None:
    st.info("Model bulunamadı. Galeriden bir model seçin.", icon=":material/search_off:")
    st.stop()

with st.container(horizontal=True):
    st.badge(model.kategori_ad, color="violet")
    if model.sentetik:
        st.badge(arayuz.SENTETIK, color="orange", icon=":material/deployed_code:")
st.markdown(f"## {model.ad}")
if model.orijinal_ad and model.orijinal_ad != model.ad:
    st.caption(f"Orijinal ad: {model.orijinal_ad}")
b = model.bilgi
if model.sentetik:
    st.caption(f"{b.get('n_goruntu', '?')} sentetik görüntüden hesaplandı. Görüntüler, {b.get('kaynak', 'GSO')} taramasının "
               "Blender'da render edilmesiyle üretildi; açı hatası render'ın gerçek kamera pozlarına göre ölçüldü.")
elif b:
    st.caption(f"{b.get('n_goruntu', '?')} fotoğraftan hesaplandı · kameralar COLMAP, yüzey ve doku OpenMVS")

glb = arayuz.glb_oku(str(model.glb), model.glb.stat().st_mtime)
rec = kayit.yukle(model.npz)[0] if model.npz else None
sure = sum(b.get("sureler", {}).values()) + model.olcum.get("toplam_s", 0) if b else model.olcum.get("toplam_s")
kamera = f"{len(b['adlar'])}/{b['n_goruntu']}" if b else model.olcum.get("kamera", "—")
if y := b.get("yuzey"):
    with st.expander("Yüzey doğruluğu (taranmış gerçek modele göre)", icon=":material/straighten:", expanded=True):
        with st.grid(3, min_column_width=180, gap="medium"):
            st.metric("Ortalama uzaklık", f"%{y['dogruluk_ort_yuzde']:.2f}", help="Bizim yüzeyden gerçek taramaya; ürün köşegenine oranla.")
            st.metric("%90'lık uzaklık", f"%{y['dogruluk_p90_yuzde']:.2f}", help="Noktaların %90'ı bu uzaklıktan yakın.")
            st.metric("Tamlık (ortalama)", f"%{y['tamlik_ort_yuzde']:.2f}", help="Gerçek taramadan bizim yüzeye; eksik parçaları gösterir.")
        st.caption(f"Ürün köşegeni {100 * y['kosegen_m']:.1f} cm; ortalama uzaklık {y['dogruluk_ort_mm']:.1f} mm. Hizalama: "
                   "kamera merkezleriyle Umeyama, ardından ölçekli ICP.")
arayuz.model_gorunumu(glb, model.fotolar, kamera, b.get("aci_hatasi") if b else None, sure,
                      model.olcum.get("yuz"), rec, model.kimlik, f"{model.kimlik}.glb",
                      kareler=model.foto_kareleri)
