"""Galeri: kayıtlı dokulu modellerin kart ızgarası ve kategori süzgeci."""
import streamlit as st

from src import arayuz

modeller = arayuz.modeller()
sayim = {}
for m in modeller:
    sayim[m.kategori_ad] = sayim.get(m.kategori_ad, 0) + 1

ust_sol, ust_sag = st.columns([3, 1], vertical_alignment="bottom")
with ust_sol:
    st.markdown("### Galeri")
    st.caption(f"{len(modeller)} dokulu model. Her biri ABO ürün fotoğraflarından hesaplandı ve "
               "kamera doğruluğu ölçüldü.")
with ust_sag, st.container(horizontal_alignment="right"):
    st.page_link("app_pages/yeni.py", label="Yeni model oluştur", icon=":material/add_a_photo:")

secenek = ["Tümü"] + sorted(sayim)
secim = st.pills("Kategori", secenek, default="Tümü", key="kategori", label_visibility="collapsed",
                 format_func=lambda k: f"{k} · {len(modeller) if k == 'Tümü' else sayim[k]}")
gorunen = [m for m in modeller if secim in (None, "Tümü") or m.kategori_ad == secim]


def kart(m: arayuz.Model) -> None:
    with st.container(border=True, key=f"kart_{m.kimlik}", height="stretch"):
        if m.kucuk:
            st.image(str(m.kucuk), width="stretch", alt=f"{m.ad} modelinin küçük resmi")
        elif m.fotolar:
            st.image(str(m.fotolar[0]), width="stretch", alt=f"{m.ad} fotoğrafı")
        st.badge(m.kategori_ad, color="violet")
        st.markdown(f"**{m.ad}**")
        st.space("stretch")
        if st.button("Görüntüle", key=f"ac_{m.kimlik}", icon=":material/visibility:", width="stretch",
                     type="primary"):
            st.switch_page("app_pages/model.py", query_params={"m": m.kimlik})


if not gorunen:
    st.info("Henüz kayıtlı model yok. Arka plandaki üretim bittikçe modeller burada görünür.",
            icon=":material/hourglass_top:")
else:
    with st.grid("auto", min_column_width=240, gap="medium"):
        for m in gorunen:
            kart(m)

if ornekler := arayuz.ornekler():
    st.markdown("### Örnek sahne")
    st.caption("Ürün değil, yöntemin büyük bir yapıda da çalıştığını gösteren açık veri seti (SceauxCastle, 11 fotoğraf).")
    with st.grid("auto", min_column_width=240, gap="medium"):
        for m in ornekler:
            kart(m)
