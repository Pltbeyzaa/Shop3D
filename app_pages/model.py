"""Model sayfası (ürün detay sayfası): solda büyük 3B görüntüleyici, sağda bilgi paneli, altta benzer modeller."""
import streamlit as st

from src import arayuz, kayit

kimlik = st.query_params.get("m", "")
model = arayuz.bul(kimlik) if kimlik else None

with st.container(key="geri", width="content"):
    st.page_link("app_pages/galeri.py", label="Galeriye dön", icon=":material/arrow_back:")

if model is None:
    st.html(f'<div class="bos-durum"><div class="simge">{arayuz.simge("kup", 26)}</div><h3 class="h3">Model bulunamadı</h3>'
            '<p class="aciklama">Bağlantı eski olabilir. Galeriden bir model seçin.</p></div>')
    st.stop()

b = model.bilgi
glb = arayuz.glb_oku(str(model.glb), model.glb.stat().st_mtime)
rec = kayit.yukle(model.npz)[0] if model.npz else None
sure = sum(b.get("sureler", {}).values()) + model.olcum.get("toplam_s", 0) if b else model.olcum.get("toplam_s")
kamera = f"{len(b['adlar'])}/{b['n_goruntu']}" if b else model.olcum.get("kamera", "—")

if model.sentetik:
    aciklama = (f"{b.get('n_goruntu', '?')} sentetik görüntüden üretildi. Görüntüler, Google Scanned Objects'teki taranmış "
                "gerçek ayakkabının Blender'da render edilmesiyle elde edildi; bu yüzden yüzeyin gerçeğe uzaklığı da ölçülebildi.")
else:
    aciklama = (f"Döner tablada çekilmiş {b.get('n_goruntu', '?')} ürün fotoğrafından üretildi. Kamera konumları COLMAP ile, "
                "yüzey ve doku OpenMVS ile hesaplandı.")
orijinal = (f'<p class="aciklama" style="margin-top:.5rem">Orijinal ad: {model.orijinal_ad}</p>'
            if model.orijinal_ad and model.orijinal_ad != model.ad else "")
baslik = (arayuz.rozetler_html(model) + f'<h1 class="h1 orta" style="font-size:40px;margin:.2rem 0 .6rem">{model.ad}</h1>'
          f'<p class="govde" style="font-size:16px">{aciklama}</p>{orijinal}')
olcum = arayuz.olcumler_html(kamera, b.get("aci_hatasi") if b else None, sure, model.olcum.get("yuz"), b.get("yuzey"))


def benzerler() -> None:
    ayni = [m for m in arayuz.modeller() if m.kategori_ad == model.kategori_ad and m.kimlik != model.kimlik]
    diger = [m for m in arayuz.modeller() if m.kategori_ad != model.kategori_ad]
    liste = (ayni + diger)[:4]
    if not liste:
        return
    arayuz.bolum("Keşfet", "Benzer modeller" if ayni else "Diğer modeller")
    with st.grid(4, min_column_width=190, gap="medium"):
        for m in liste:
            arayuz.kart(m, on="benzer_")


arayuz.urun_gorunumu(glb, model.fotolar, model.foto_kareleri, rec, baslik, olcum, f"{model.kimlik}.glb",
                     model.kimlik, alt=benzerler)
