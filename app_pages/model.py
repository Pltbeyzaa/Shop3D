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

st.badge(model.kategori_ad, color="violet")
st.markdown(f"## {model.ad}")
if model.orijinal_ad and model.orijinal_ad != model.ad:
    st.caption(f"Orijinal ad: {model.orijinal_ad}")
b = model.bilgi
if b:
    st.caption(f"{b.get('n_goruntu', '?')} fotoğraftan hesaplandı · kameralar COLMAP, yüzey ve doku OpenMVS")

glb = arayuz.glb_oku(str(model.glb), model.glb.stat().st_mtime)
rec = kayit.yukle(model.npz)[0] if model.npz else None
sure = sum(b.get("sureler", {}).values()) + model.olcum.get("toplam_s", 0) if b else model.olcum.get("toplam_s")
kamera = f"{len(b['adlar'])}/{b['n_goruntu']}" if b else model.olcum.get("kamera", "—")
arayuz.model_gorunumu(glb, model.fotolar, kamera, b.get("aci_hatasi") if b else None, sure,
                      model.olcum.get("yuz"), rec, model.kimlik, f"{model.kimlik}.glb",
                      kareler=(b or {}).get("foto_kareleri") or list(arayuz.FOTO_KARELERI))
