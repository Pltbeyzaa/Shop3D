"""Galeri: giriş bölümü (dönen 3B model), istatistikler, 3 adımlı kullanım şeridi, arama, süzgeç ve kart ızgarası."""
import streamlit as st

from src import arayuz

modeller = arayuz.modeller()
sayim: dict[str, int] = {}
for m in modeller:
    sayim[m.kategori_ad] = sayim.get(m.kategori_ad, 0) + 1
acilar = [m.bilgi["aci_hatasi"] for m in modeller if m.bilgi.get("aci_hatasi") is not None]
vitrin = arayuz.bul("shoe_hikerfish_36") or arayuz.bul("planter_cc4b362e_36") or (modeller[0] if modeller else None)

# ---- giriş bölümü
with st.container(key="giris"):
    sol, sag = st.columns([1.05, 1], gap="large", vertical_alignment="center")
    with sol:
        st.html(f"""<span class="etiket">Fotogrametri ile 3B ürün görseli</span>
<h1 class="h1">Fotoğraflardan <span class="vurgulu">3B ürün</span> modeli</h1>
<p class="govde">Ürünün etrafında çekilmiş fotoğrafları yükleyin; Shop3D kameraların yerini bulur, yüzeyi çıkarır ve
fotoğraflardaki gerçek renklerle kaplanmış, döndürülebilir bir 3B model üretir.</p>""")
        with st.container(horizontal=True, gap="small"):
            with st.container(key="eylem_giris", width="content"):
                st.page_link("app_pages/yeni.py", label="Yeni model oluştur", icon=":material/add_a_photo:")
            st.html('<a class="dugme-ikincil" href="#galeri" target="_self">Galeriyi keşfet ↓</a>', width="content")
        st.html(f"""<div class="ipucu-satir"><span>{arayuz.simge('foto', 18)} <b>25–40</b> fotoğraf</span>
<span>{arayuz.simge('islem', 18)} <b>3–8</b> dakika</span><span>{arayuz.simge('kup', 18)} <b>GLB</b> olarak indir</span></div>""")
    with sag:
        if vitrin:
            glb = arayuz.glb_oku(str(vitrin.glb), vitrin.glb.stat().st_mtime)
            st.iframe(arayuz.goruntuleyici_html(glb, 440, arka="#F8FAFC"), height=440,
                      alt=f"Otomatik dönen 3B model: {vitrin.ad}")
            st.caption(f"Canlı model: {vitrin.ad}. Sürükleyip döndürün.")

# ---- istatistikler
ort_aci = f"{sum(acilar) / len(acilar):.2f}".replace(".", ",") if acilar else "—"
st.html(f"""<div class="istatistikler">
<div class="istatistik"><div class="deger">{len(modeller)}</div><div class="ad">doğrulanmış 3B model</div></div>
<div class="istatistik"><div class="deger">{len(sayim)}</div><div class="ad">ürün kategorisi</div></div>
<div class="istatistik"><div class="deger">{ort_aci}<small>°</small></div><div class="ad">ortalama kamera açısı hatası {arayuz.soru(arayuz.ACIKLAMA['aci'])}</div></div>
</div>""")

# ---- nasıl kullanılır: 3 adım
arayuz.bolum("Nasıl kullanılır", "Üç adımda 3B model", "Kurulum ya da 3B bilgisi gerekmez. Fotoğrafları yükleyin, gerisini sistem yapar.")
ADIMLAR = [("yukle", "Fotoğrafları yükleyin", "Ürünün etrafında dolaşarak 25–40 fotoğraf çekin ve sürükleyip bırakın."),
           ("islem", "Sistem 3B modeli oluşturur", "Kameralar, yoğun bulut, yüzey ve doku adımları yaklaşık 3–8 dakika sürer."),
           ("dondur", "Döndürün, inceleyin, indirin", "Modeli tarayıcıda döndürün, fotoğraflarla karşılaştırın, GLB olarak indirin.")]
kolonlar = st.columns(3, gap="medium")
for i, (kol, (sim, baslik, metin)) in enumerate(zip(kolonlar, ADIMLAR)):
    with kol, st.container(key=f"adimkol_{i}", height="stretch"):
        st.html(f'<div class="adim-kart"><span class="no">{i + 1}</span><div class="simge">{arayuz.simge(sim)}</div>'
                f'<h3 class="h3">{baslik}</h3><p class="aciklama">{metin}</p></div>')
        if i == 2:
            with st.container(key="eylem_dene", width="content"):
                st.page_link("app_pages/yeni.py", label="Hemen dene", icon=":material/arrow_forward:")

# ---- galeri
sentetik = sum(m.sentetik for m in modeller)
ust_sol, ust_sag = st.columns([2, 1], vertical_alignment="bottom", gap="large")
with ust_sol:
    arayuz.bolum("Galeri", "Hazır 3B modeller",
                 f"Bir modele tıklayıp döndürün ve fotoğraflarıyla karşılaştırın. {len(modeller) - sentetik} ürün gerçek "
                 f"fotoğraflardan, {sentetik} ayakkabı taranmış modellerden üretilen sentetik görüntülerden hesaplandı.",
                 kimlik="galeri")
with ust_sag:
    ara = st.text_input("Ara", placeholder="Ürün ara: vazo, bot, lamba…", key="ara", label_visibility="collapsed",
                        icon=":material/search:")
secenek = ["Tümü"] + sorted(sayim, key=lambda k: (-sayim[k], k))
secim = st.pills("Kategori", secenek, default="Tümü", key="kategori", label_visibility="collapsed",
                 format_func=lambda k: f"{k} · {len(modeller) if k == 'Tümü' else sayim[k]}")
aranan = ara.strip().casefold()
gorunen = [m for m in modeller if (secim in (None, "Tümü") or m.kategori_ad == secim)
           and (not aranan or aranan in f"{m.ad} {m.kategori_ad} {m.orijinal_ad}".casefold())]

if not modeller:
    st.html(f'<div class="bos-durum"><div class="simge">{arayuz.simge("kup", 26)}</div><h3 class="h3">Henüz model yok</h3>'
            '<p class="aciklama">İlk modeli oluşturmak için sağ üstteki "Yeni model oluştur" düğmesini kullanın.</p></div>')
elif not gorunen:
    st.html(f'<div class="bos-durum"><div class="simge">{arayuz.simge("kup", 26)}</div><h3 class="h3">Bu aramayla eşleşen model yok</h3>'
            '<p class="aciklama">Başka bir sözcük deneyin ya da kategori süzgecini "Tümü" yapın.</p></div>')
else:
    with st.grid(4, min_column_width=230, gap="medium"):
        for m in gorunen:
            arayuz.kart(m)
