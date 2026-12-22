"""
AŞAMA 6b / 9 - Shop3D web arayüzü (Streamlit)
=============================================

NE YAPAR?
    Üç sayfa: Galeri (kayıtlı dokulu modellerin kart ızgarası), Model (seçilen modelin büyük
    3B görünümü, fotoğrafları, ölçümleri ve teknik görünümü) ve Yeni model (fotoğraf yükleyip
    kameralar -> yoğun bulut -> yüzey -> doku adımlarıyla model üretme).

NASIL ÇALIŞIR?
    Bu dosya yalnızca sayfa düzenini, temayı, üst bandı ve alt bilgiyi kurar (Streamlit'in kendi
    menüsü gizlidir; gezinme src/arayuz.py'deki üst banttadır); sayfalar app_pages/
    altındadır, ortak parçalar src/arayuz.py'dedir. Sayfada beklenmeyen bir hata olursa
    kullanıcıya sade bir ileti gösterilir, ayrıntı yalnızca sunucu günlüğüne yazılır.

Çalıştırma: streamlit run app.py
"""
from __future__ import annotations

import logging

import streamlit as st

from src import arayuz

st.set_page_config(page_title="Shop3D", page_icon="static/simge.png", layout="wide")

sayfa = st.navigation([
    st.Page("app_pages/galeri.py", title="Galeri", icon=":material/grid_view:", default=True,
            help="Kayıtlı dokulu 3B modeller. Kategoriye göre süzün, bir modeli açıp döndürün."),
    st.Page("app_pages/yeni.py", title="Yeni model", icon=":material/add_a_photo:",
            help="Fotoğraf yükleyip kameralar, yoğun bulut, yüzey ve doku adımlarıyla yeni model üretin."),
    st.Page("app_pages/nasil.py", title="Nasıl çalışır?", icon=":material/school:",
            help="Fotoğraftan 3B modele sekiz adım, her biri bir cümle ve bir görselle."),
    st.Page("app_pages/deneyler.py", title="Deneyler", icon=":material/monitoring:",
            help="60 denemenin etkileşimli grafikleri ve galeri kalite kapısının kategori tablosu."),
    st.Page("app_pages/model.py", title="Model", icon=":material/view_in_ar:", visibility="hidden",
            help="Seçilen modelin büyük 3B görünümü, fotoğrafları ve ölçümleri."),
], position="hidden")

arayuz.stil()
arayuz.ust_bant("Galeri" if sayfa.title == "Model" else sayfa.title)
try:
    sayfa.run()
except Exception:  # st.rerun / switch_page BaseException'dır, buraya düşmez
    logging.getLogger("shop3d").exception("Sayfa hatası")
    st.error("Beklenmeyen bir sorun oluştu. Sayfayı yenileyip tekrar deneyin; sorun sürerse "
             "başka fotoğraflarla deneyin.", icon=":material/error:")
arayuz.alt_bilgi()
