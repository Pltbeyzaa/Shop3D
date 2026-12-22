"""
AŞAMA 6b - Shop3D web arayüzü (Streamlit)
==========================================

NE YAPAR?
    Satıcı fotoğrafları yükler (ya da hazır bir ürünü seçer), yöntemi belirler, rekonstrüksiyonu
    başlatır, aşamaları izler. Ardından "Dokulu model oluştur" adımı yüzeyli ve gerçek renkli modeli
    üretir; kullanıcı onu döndürüp inceler ve GLB olarak indirir. Nokta bulutu ve kameralar "Teknik
    görünüm" sekmesindedir.

NASIL ÇALIŞIR?
    Streamlit her etkileşimde betiği baştan çalıştırır. Ağır hesap tekrarlanmasın diye sonuç
    st.session_state içinde saklanır. Temizlik ayarları değişince yalnızca nokta bulutu adımı
    yeniden çalışır, SfM çalışmaz.

Çalıştırma: streamlit run app.py
"""
from __future__ import annotations

import io
import json
import tempfile
import time
from pathlib import Path

import streamlit as st

from src import kayit, mvs_openmvs, pointcloud, preprocessing as pre, sfm_colmap, sfm_opencv, visualize

KOK = Path(__file__).resolve().parent
COLMAP, OPENCV = "COLMAP (sağlam sonuç)", "Kendi OpenCV hattımız (akademik)"


def hazir_setler() -> dict[str, Path]:
    """data/ altındaki hazır görüntü setleri: görünen ad -> klasör."""
    setler = {}
    for bilgi in sorted((KOK / "data/abo").glob("*/info.json")):
        b = json.loads(bilgi.read_text(encoding="utf-8"))
        setler[f"{b['product_type']} - {b['item_name'][:60]}"] = bilgi.parent
    ornek = KOK / "data/sample/SceauxCastle/images"
    if ornek.exists():
        setler["Örnek: Sceaux Şatosu (11 fotoğraf)"] = ornek
    return setler


def kaynak_sec(tur: str) -> tuple[list, list[str], bool, str]:
    """Kenar çubuğundan görüntü kaynağını alır: (kaynaklar, adlar, ABO mu, kimlik)."""
    if tur == "Kendi fotoğraflarım":
        dosyalar = st.sidebar.file_uploader(
            "Aynı ürünün farklı açılardan fotoğrafları", accept_multiple_files=True,
            type=[u[1:] for u in sorted(pre.UZANTILAR)])
        dosyalar = sorted(dosyalar, key=lambda d: d.name)
        return ([io.BytesIO(d.getvalue()) for d in dosyalar], [d.name for d in dosyalar], False, "yukleme")
    setler = hazir_setler()
    if not setler:
        st.sidebar.warning("Hazır veri yok. Önce `python scripts/00_download_abo.py` çalıştırın.")
        return [], [], False, "yok"
    klasor = setler[st.sidebar.selectbox("Ürün", list(setler))]
    abo = (klasor / "info.json").exists()
    adim = 1
    if abo:
        n = st.sidebar.select_slider("Görüntü sayısı", [9, 18, 36, 72], value=36)
        adim = 72 // n
    yollar = pre.goruntu_yollari(klasor, adim)
    return yollar, [p.name for p in yollar], abo, klasor.name


def calistir(kaynaklar, adlar, abo, yontem, ozellik, ba, sirali) -> None:
    """Bütün hattı st.status içinde çalıştırır ve sonucu oturuma yazar."""
    t0 = time.perf_counter()
    with st.status("3B model oluşturuluyor...", expanded=True) as durum:
        def bildir(m: str) -> None:
            durum.update(label=m, expanded=True)
            durum.write(f"`{time.perf_counter() - t0:5.1f} s` {m}")

        try:
            bildir(f"{len(kaynaklar)} fotoğraf ön işleniyor")
            goruntuler = [pre.yukle(k, ad=a, maks_kenar=1200 if abo else 1600)
                          for k, a in zip(kaynaklar, adlar)]
        except (RuntimeError, ValueError, OSError) as hata:
            durum.update(label="Fotoğraflar okunamadı", state="error")
            st.error(str(hata))
            sonucu_sil()
            return
        ayrinti = None
        try:
            calisma = None
            if yontem == COLMAP:
                # Klasör oturumda tutulur: dokulu model adımı görüntüleri ve kameraları buradan okur.
                calisma = tempfile.TemporaryDirectory(prefix="shop3d_", ignore_cleanup_errors=True)
                rec = sfm_colmap.rekonstrukte_et(goruntuler, calisma=calisma.name, ilerleme=bildir, sirali=sirali)
            else:
                rec = sfm_opencv.rekonstrukte_et(goruntuler, ozellik, ba=ba, ilerleme=bildir, sirali=sirali)
        except Exception as hata:  # cv2.error gibi kütüphane hataları da kullanıcıya ham gösterilmez
            ayrinti = f"{type(hata).__name__}: {hata}"
            durum.update(label="Model kurulamadı", state="error", expanded=False)
        else:
            durum.update(label=f"Tamamlandı ({time.perf_counter() - t0:.0f} s)", state="complete", expanded=False)
    if ayrinti is not None:  # katlanır bölüm, st.status'un içine değil altına konur
        st.error("Bu ürün/ayar kombinasyonunda model kurulamadı, başka bir ayar deneyin.\n\n"
                 "İpucu: 25-40 fotoğraf çekin, kareler arasında %70 örtüşme bırakın, "
                 "düz renkli ürünün altına desenli bir zemin koyun.")
        with st.expander("Teknik ayrıntı"):
            st.code(ayrinti, language=None, wrap_lines=True)
        sonucu_sil()
        return
    sonucu_sil()
    st.session_state.rec = rec
    if calisma is not None:
        st.session_state.calisma = calisma
    st.rerun()  # aşama kutusu kalkar; sonraki adımda sekmeler yer değiştirmez


def sonucu_sil() -> None:
    for anahtar in ("rec", "kayitli", "calisma", "glb", "mvs"):
        st.session_state.pop(anahtar, None)


def dokulu_olustur() -> None:
    """OpenMVS hattını st.status içinde çalıştırır; GLB'yi ve ölçümleri oturuma yazar."""
    t0, ayrinti = time.perf_counter(), None
    klasor = Path(st.session_state.calisma.name)
    with st.status("Dokulu model oluşturuluyor...", expanded=True) as durum:
        def bildir(m: str) -> None:
            if not m.startswith(" "):  # girintili iletiler biten aşamanın ölçümüdür
                durum.update(label=m, expanded=True)
            durum.write(f"`{time.perf_counter() - t0:5.1f} s` {m.strip()}")

        try:
            sonuc = mvs_openmvs.olustur(klasor, klasor / "model.glb", bildir)
        except Exception as hata:
            ayrinti = f"{type(hata).__name__}: {hata}"
            durum.update(label="Dokulu model oluşturulamadı", state="error", expanded=False)
        else:
            durum.update(label=f"Dokulu model hazır ({time.perf_counter() - t0:.0f} s)", state="complete",
                         expanded=False)
    if ayrinti is not None:
        st.error("Dokulu model oluşturulamadı. Nokta bulutu \"Teknik görünüm\" sekmesinde duruyor.\n\n"
                 "İpucu: daha çok fotoğraf çekin, parlak ve düz renkli yüzeylerden kaçının.")
        with st.expander("Teknik ayrıntı"):
            st.code(ayrinti, language=None, wrap_lines=True)
        return
    st.session_state.glb, st.session_state.mvs = sonuc.glb.read_bytes(), sonuc.ozet()


def dokulu_goster() -> None:
    """Dokulu model sekmesi: üretme düğmesi ya da görüntüleyici ve indirme."""
    if "glb" not in st.session_state:
        if "calisma" not in st.session_state:
            st.info("Bu sonuç için dokulu model yok. Dokulu model yalnızca COLMAP yöntemiyle üretilir; "
                    "nokta bulutu \"Teknik görünüm\" sekmesinde.")
            return
        if not mvs_openmvs.kurulu():
            st.warning("OpenMVS kurulu değil. README'deki kurulum adımını uygulayın.")
            return
        yer = st.empty()
        with yer.container():
            st.write("Kamera konumları hazır. Sıradaki adım yüzeyi ve dokuyu oluşturur; birkaç dakika sürer.")
            basildi = st.button("Dokulu model oluştur", type="primary", key="dokulu_dugme")
        if not basildi:
            return
        yer.empty()  # hesap sürerken ikinci kez basılamasın
        dokulu_olustur()
        if "glb" in st.session_state:
            st.rerun()
        return
    glb, mvs = st.session_state.glb, st.session_state.mvs
    st.iframe(visualize.model_html(glb), height=620, alt="Döndürülebilir dokulu 3B model")
    st.caption("Döndürmek için sürükleyin, yakınlaştırmak için tekerleği kullanın.")
    m = st.columns(4)
    m[0].metric("Yoğun nokta", mvs["yogun_nokta"])
    m[1].metric("Yüz (üçgen)", mvs["yuz"])
    m[2].metric("Doku", f"{mvs['doku_px']} px")
    m[3].metric("MVS süresi", f"{mvs['toplam_s']:.0f} s")
    st.download_button("GLB dosyasını indir", glb, file_name="shop3d_model.glb",
                       mime="model/gltf-binary", type="primary")


def kayitli_goster() -> None:
    """Önceden hesaplanıp doğruluğu ölçülmüş modeli açar; SfM çalıştırmaz."""
    # Çok görüntülü (daha dolgun) model önce gelsin.
    dosyalar = sorted((KOK / "outputs/kayitli").glob("*.npz"),
                      key=lambda d: -int(d.stem.rsplit("_", 1)[1]))
    if not dosyalar:
        st.warning("Kayıtlı sonuç yok. Önce `python scripts/06_save_model.py --input data/abo/planter_cc4b362e` çalıştırın.")
        return
    # Dokulu modeli olan kayıtlar önce gelsin.
    dosyalar.sort(key=lambda d: not d.with_suffix(".glb").exists())
    kayitlar = {b["baslik"]: (rec, b, d) for d in dosyalar for rec, b in [kayit.yukle(d)]}
    secim = st.sidebar.selectbox("Model", list(kayitlar))
    sonucu_sil()
    st.session_state.secim = ("kayitli", secim)
    st.session_state.rec, st.session_state.kayitli, yol = kayitlar[secim]
    if (glb := yol.with_suffix(".glb")).exists():
        st.session_state.glb = glb.read_bytes()
        st.session_state.mvs = json.loads(yol.with_name(f"{yol.stem}_mvs.json").read_text(encoding="utf-8"))
    sonuc_goster()


def sonuc_goster() -> None:
    if kayitli := st.session_state.get("kayitli"):
        st.info(f"Önceden hesaplanmış kayıtlı sonuç: {kayitli['baslik']}. Gerçek dönüş açılarına göre "
                f"kamera hatası {kayitli['aci_hatasi']:.2f}°.")
    dokulu, teknik = st.tabs(["Dokulu model", "Teknik görünüm"])
    with dokulu:
        dokulu_goster()
    with teknik:
        nokta_bulutu_goster()


def nokta_bulutu_goster() -> None:
    rec, kayitli = st.session_state.rec, st.session_state.get("kayitli")
    a, b, c = st.columns(3)
    temiz = a.toggle("Aykırı noktaları temizle", True, key=f"temiz_{bool(kayitli)}")
    dbscan = b.toggle("Yalnızca en büyük kümeyi tut (DBSCAN)", False, disabled=not temiz)
    kamera = c.toggle("Kameraları göster", True)
    P, renk, sayilar = rec.noktalar, rec.renkler, {}
    if temiz:
        P, renk, sayilar = pointcloud.temizle(P, renk, dbscan=dbscan)

    m = st.columns(4)
    m[0].metric("Yerleştirilen kamera", f"{len(rec.pozlar)} / {rec.n_goruntu}")
    m[1].metric("3B nokta", len(P), delta=len(P) - len(rec.noktalar) or None, delta_color="off")
    m[2].metric("Geri izdüşüm hatası", f"{rec.hata_px:.2f} px")
    m[3].metric("SfM süresi", f"{sum(rec.sureler.values()):.0f} s")
    if len(rec.pozlar) < 0.5 * rec.n_goruntu:
        st.warning("Fotoğrafların yarısından azı yerleştirilebildi. Model ürünün yalnızca bir bölümünü gösterir.")

    st.plotly_chart(visualize.figur(P, renk, rec, kameralar=kamera), width="stretch")
    st.caption("Döndürmek için sürükleyin, yakınlaştırmak için tekerleği kullanın.")
    if sayilar:
        st.caption("Temizlik: " + " → ".join(f"{k}: {v}" for k, v in sayilar.items()))
    with tempfile.TemporaryDirectory() as d:
        veri = pointcloud.ply_kaydet(Path(d) / "model.ply", P, renk).read_bytes()
    st.download_button("PLY dosyasını indir", veri, file_name="shop3d_model.ply",
                       mime="application/octet-stream", type="primary")


def main() -> None:
    st.set_page_config(page_title="Shop3D", page_icon="📦", layout="wide")
    st.title("Shop3D")
    st.write("Ürün fotoğraflarından döndürülebilir, gerçek renkli 3B model oluşturun.")

    tur = st.sidebar.radio("Fotoğraf kaynağı", ["Kendi fotoğraflarım", "Hazır ürünler", "Kayıtlı sonuç"])
    if tur == "Kayıtlı sonuç":
        kayitli_goster()
        return
    if tur == "Kendi fotoğraflarım":
        st.info("En iyi sonuç için ürünü sade, tek renkli bir zeminde, etrafında tam tur atarak "
                "25–40 fotoğrafla çekin.", icon=":material/photo_camera:")
    kaynaklar, adlar, abo, kimlik = kaynak_sec(tur)
    yontem = st.sidebar.radio("Yöntem", [COLMAP, OPENCV])
    ozellik, ba = "sift", True
    if yontem == OPENCV:
        ozellik = st.sidebar.radio("Özellik", ["sift", "orb"], format_func=str.upper, horizontal=True)
        ba = st.sidebar.checkbox("Bundle adjustment", True)
    sirali = st.sidebar.checkbox(
        "Fotoğraflar tam tur boyunca sırayla çekildi", value=abo, key=f"sirali_{abo}",
        help="Yalnızca komşu kareler eşleştirilir; daha hızlıdır. Dosya adları çekim sırasında olmalıdır.")

    secim = (kimlik, tuple(adlar))
    if st.session_state.get("secim") != secim:  # başka ürün seçildi: eski sonucu gösterme
        st.session_state.secim = secim
        sonucu_sil()

    if not adlar:
        st.info("Başlamak için soldan en az 3 fotoğraf yükleyin ya da hazır bir ürün seçin.")
        return
    with st.expander(f"Önizleme ({len(adlar)} fotoğraf)", expanded="rec" not in st.session_state):
        sutunlar = st.columns(6)
        for i, (k, ad) in enumerate(list(zip(kaynaklar, adlar))[:24]):
            sutunlar[i % 6].image(str(k) if isinstance(k, Path) else k, caption=ad, width="stretch")
        if len(adlar) > 24:
            st.caption(f"... ve {len(adlar) - 24} fotoğraf daha")
    if len(adlar) < 3:
        st.warning("En az 3 fotoğraf gerekli.")
        return
    if st.button("3B model oluştur", type="primary"):
        for k in kaynaklar:
            if hasattr(k, "seek"):
                k.seek(0)
        calistir(kaynaklar, adlar, abo, yontem, ozellik, ba, sirali)
    if "rec" in st.session_state:
        sonuc_goster()


if __name__ == "__main__":
    main()
