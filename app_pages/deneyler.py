"""Deneyler: değerlendirme sonuçlarının etkileşimli grafikleri ve galeri kalite kapısının kategori tablosu."""
import re

import numpy as np
import pandas as pd
import plotly.graph_objects as go
import streamlit as st

from src import arayuz

KOK = arayuz.KOK
CSV = KOK / "outputs/05_degerlendirme.csv"
SONUC = KOK / "outputs/galeri/sonuclar.md"

# Yöntem başına sabit renk (doğrulanmış kategorik paletin ilk üç yuvası; üç seri saçılımda da ayırt edilir)
YONTEM = {"colmap": ("COLMAP (SIFT)", "#4F46E5"), "opencv-sift": ("Kendi hattımız (SIFT)", "#F97316"),
          "opencv-orb": ("Kendi hattımız (ORB)", "#64748B")}
METIN, IKINCIL, IZGARA = "#0F172A", "#64748B", "#E2E8F0"
YAZI = dict(family="Inter, sans-serif", color=METIN, size=14)


def duzen(fig: go.Figure, yukseklik: int = 380, **eksen) -> go.Figure:
    fig.update_layout(font=YAZI, height=yukseklik, margin=dict(l=10, r=10, t=10, b=10), paper_bgcolor="#ffffff",
                      plot_bgcolor="#ffffff", hoverlabel=dict(bgcolor="#ffffff", font=YAZI, bordercolor=IZGARA),
                      legend=dict(orientation="h", yanchor="bottom", y=1.02, x=0, title=None), **eksen)
    fig.update_xaxes(gridcolor=IZGARA, zerolinecolor=IZGARA, linecolor=IZGARA, tickfont=dict(color=IKINCIL, size=14),
                     title_font=dict(size=14))
    fig.update_yaxes(gridcolor=IZGARA, zerolinecolor=IZGARA, linecolor=IZGARA, tickfont=dict(color=IKINCIL, size=14),
                     title_font=dict(size=14))
    fig.update_layout(legend_font_size=14)
    return fig


@st.cache_data(show_spinner=False)
def veri(_degisim: float) -> pd.DataFrame:
    d = pd.read_csv(CSV, encoding="utf-8-sig")
    # 05_evaluate.py ile aynı tanım: kameraların en az %90'ı yerleşmiş VE açı hatası < 5°
    d["dogru"] = (d["kamera"] >= 0.9 * d["goruntu"]) & (d["aci_hatasi"] < 5)
    d["yontem_ad"] = d["yontem"].map(lambda y: YONTEM[y][0])
    return d


def isi_haritasi(d: pd.DataFrame) -> go.Figure:
    sira = list(YONTEM)
    goruntu = sorted(d["goruntu"].unique())
    tablo = d.pivot_table(index="yontem", columns="goruntu", values="dogru", aggfunc="sum").reindex(sira)
    n = d.pivot_table(index="yontem", columns="goruntu", values="dogru", aggfunc="count").reindex(sira)
    z = tablo.to_numpy(float)
    metin = [[f"{int(z[i, j])}/{int(n.iloc[i, j])}" for j in range(len(goruntu))] for i in range(len(sira))]
    fig = go.Figure(go.Heatmap(
        z=z, x=[str(g) for g in goruntu], y=[YONTEM[y][0] for y in sira], text=metin, texttemplate="%{text}",
        textfont=dict(size=16, family="Inter, sans-serif"), zmin=0, zmax=int(n.max().max()), xgap=3, ygap=3,
        colorscale=[[0, "#EEF2FF"], [0.5, "#A5B4FC"], [1, "#4F46E5"]], showscale=False,
        hovertemplate="%{y}<br>%{x} görüntü: %{text} ürün doğru kuruldu<extra></extra>"))
    fig = duzen(fig, 300, xaxis_title="görüntü sayısı", xaxis_type="category")
    fig.update_yaxes(autorange="reversed")
    return fig


def ortanca_aci(d: pd.DataFrame) -> go.Figure:
    fig = go.Figure()
    for y, (ad, renk) in YONTEM.items():
        g = d[d["yontem"] == y].groupby("goruntu")["aci_hatasi"].agg(["median", "count"]).reset_index()
        fig.add_trace(go.Scatter(x=g["goruntu"], y=g["median"], name=ad, mode="lines+markers",
                                 line=dict(color=renk, width=2), marker=dict(size=9, line=dict(color="#fff", width=2)),
                                 customdata=g["count"],
                                 hovertemplate=f"{ad}<br>%{{x}} görüntü<br>ortanca açı hatası %{{y:.2f}}°"
                                               "<br>%{customdata} başarılı deneme<extra></extra>"))
    fig.add_hline(y=5, line=dict(color=IKINCIL, width=1, dash="dot"),
                  annotation=dict(text="5° (doğru model sınırı)", font=dict(color=IKINCIL, size=14)),
                  annotation_position="top left")
    tepe = float(np.nanmax([t.y.max() for t in fig.data]))
    fig.update_yaxes(type="log", title="ortanca açı hatası (°, log)", tickvals=[0.01, 0.1, 1, 10, 100], ticktext=["0,01", "0,1", "1", "10", "100"], range=[-1.3, np.log10(tepe) + 0.25])
    fig.update_xaxes(type="log", tickvals=[9, 18, 36, 72], title="görüntü sayısı")
    return duzen(fig, 380, hovermode="x unified")


def sacilim(d: pd.DataFrame) -> go.Figure:
    fig = go.Figure()
    for y, (ad, renk) in YONTEM.items():
        g = d[(d["yontem"] == y) & d["hata_px"].notna() & d["aci_hatasi"].notna()]
        fig.add_trace(go.Scatter(
            x=g["hata_px"], y=g["aci_hatasi"], name=ad, mode="markers",
            marker=dict(size=11, color=renk, line=dict(color="#fff", width=2), opacity=0.9),
            customdata=np.stack([g["urun"], g["goruntu"], g["kamera"]], axis=1),
            hovertemplate=f"{ad}<br>%{{customdata[0]}}, %{{customdata[1]}} görüntü (%{{customdata[2]}} kamera)"
                          "<br>geri izdüşüm %{x:.2f} px<br>açı hatası %{y:.2f}°<extra></extra>"))
    fig.add_hline(y=5, line=dict(color=IKINCIL, width=1, dash="dot"),
                  annotation=dict(text="5°", font=dict(color=IKINCIL, size=14)), annotation_position="top left")
    alt, ust = d["aci_hatasi"].min(), d["aci_hatasi"].max()
    fig.update_yaxes(type="log", title="açı hatası (°, log)", tickvals=[0.01, 0.1, 1, 10, 100], ticktext=["0,01", "0,1", "1", "10", "100"], range=[np.log10(alt) - 0.2, np.log10(ust) + 0.2])
    fig.update_xaxes(title="ortalama geri izdüşüm hatası (px)")
    return duzen(fig, 420)


def galeri_tablosu() -> pd.DataFrame | None:
    """outputs/galeri/sonuclar.md'deki ürün tablosunu kategoriye göre özetler."""
    if not SONUC.exists():
        return None
    satirlar = [s for s in SONUC.read_text(encoding="utf-8").splitlines() if s.startswith("| ") and "---" not in s]
    if len(satirlar) < 2:
        return None
    bas = [h.strip() for h in satirlar[0].strip("|").split("|")]
    kayit = [dict(zip(bas, [h.strip() for h in s.strip("|").split("|")])) for s in satirlar[1:]]
    d = pd.DataFrame(kayit)
    sayi = lambda s: pd.to_numeric(s.replace("", np.nan), errors="coerce")  # noqa: E731
    d["aci"] = sayi(d["Açı hatası (°)"])
    d["sure"] = sayi(d["SfM (s)"]).fillna(0) + sayi(d["MVS (s)"]).fillna(0)
    d["Kategori"] = d["Kategori"].map(lambda k: arayuz.KATEGORI_AD.get(k, k.replace("_", " ").title()))
    ozet = d.groupby("Kategori").apply(lambda g: pd.Series({
        "Aday": len(g),
        "Geçti": int((g["Durum"] == "gecti").sum()),
        "Kaldı": int((g["Durum"] == "kaldi").sum()),
        "Hata": int((g["Durum"] == "hata").sum()),
        "Sırada": int((~g["Durum"].isin(["gecti", "kaldi", "hata"])).sum()),
        "Geçenlerde açı hatası (ortanca, °)": g.loc[g["Durum"] == "gecti", "aci"].median(),
        "Geçenlerde süre (ortanca, dk)": g.loc[g["Durum"] == "gecti", "sure"].median() / 60,
        "En sık kalma nedeni": _neden(g.loc[g["Durum"] == "kaldi", "Neden"]),
    }), include_groups=False).reset_index()
    # boş hücre "None" yerine boş görünsün: sayılar metin olarak biçimlenir
    for k, b in (("Geçenlerde açı hatası (ortanca, °)", "{:.2f}"), ("Geçenlerde süre (ortanca, dk)", "{:.1f}")):
        ozet[k] = pd.to_numeric(ozet[k], errors="coerce").map(lambda v: "" if pd.isna(v) else b.format(v).replace(".", ","))
    return ozet.sort_values(["Geçti", "Aday"], ascending=False)


def _neden(nedenler: pd.Series) -> str:
    if nedenler.empty:
        return ""
    tur = nedenler.map(lambda n: "kameralar yerleşmedi" if "yerleşti" in n else
                       ("açı hatası" if "açı" in n else n[:40]))
    return tur.value_counts().index[0]


arayuz.sayfa_basligi("Deneyler", 'Hangi yöntem, kaç fotoğrafla <span class="vurgulu">doğru</span> çalışıyor?',
                     "5 ABO ürünü × 3 yöntem × 4 görüntü sayısı = 60 deneme. Açı hatası, döner tablanın bilinen "
           "açılarına göre ölçüldü. Grafiklerin üzerine gelince ayrıntı görünür.")

if not CSV.exists():
    st.info("Değerlendirme dosyası bulunamadı (outputs/05_degerlendirme.csv).", icon=":material/info:")
else:
    d = veri(CSV.stat().st_mtime)
    sol, sag = st.columns(2, gap="large")
    with sol, st.container(border=True, key="panel_isi"):
        st.html('<h3 class="h3">Doğru kurulan model sayısı</h3>')
        st.caption("Doğru: kameraların en az %90'ı yerleşmiş ve açı hatası 5°'den küçük. Hücre: doğru / ürün.")
        st.plotly_chart(isi_haritasi(d), width="stretch", key="isi", config={"displaylogo": False})
    with sag, st.container(border=True, key="panel_aci"):
        st.html('<h3 class="h3">Görüntü sayısına göre ortanca açı hatası</h3>')
        st.caption("Model kurulabilen denemelerin ortancası. Görüntü azaldıkça hata hızla büyüyor.")
        st.plotly_chart(ortanca_aci(d), width="stretch", key="aci", config={"displaylogo": False})
    with st.container(border=True, key="panel_sacilim"):
        st.html('<h3 class="h3">Düşük piksel hatası doğru model demek değil</h3>')
        st.caption("Her nokta bir deneme. Geri izdüşüm hatası hemen hep 1 pikselin altında; yine de açı hatası "
                   "80°'ye çıkabiliyor. Piksel hatası modelin kendi içinde tutarlı olduğunu gösterir, "
                   "gerçeğe uyduğunu değil.")
        st.plotly_chart(sacilim(d), width="stretch", key="sacilim", config={"displaylogo": False})
    with st.expander("Bütün denemeler (tablo)", icon=":material/table:"):
        st.dataframe(d[["urun", "yontem_ad", "goruntu", "kamera", "hata_px", "aci_hatasi", "sure_s", "dogru"]],
                     hide_index=True, width="stretch", column_config={
                         "urun": "Ürün", "yontem_ad": "Yöntem", "goruntu": "Görüntü", "kamera": "Kamera",
                         "hata_px": st.column_config.NumberColumn("Geri izdüşüm (px)", format="%.2f"),
                         "aci_hatasi": st.column_config.NumberColumn("Açı hatası (°)", format="%.2f"),
                         "sure_s": st.column_config.NumberColumn("Süre (s)", format="%.0f"),
                         "dogru": "Doğru"})


@st.fragment(run_every="30s")
def galeri_bolumu() -> None:
    """Kuyruk ilerledikçe kendiliğinden yenilenir (30 saniyede bir dosyayı yeniden okur)."""
    st.html('<h3 class="h3">Galeri kalite kapısı, kategoriye göre</h3>')
    ozet = galeri_tablosu()
    if ozet is None:
        st.info("Galeri üretimi henüz başlamadı.", icon=":material/hourglass_top:")
        return
    toplam, gecti = int(ozet["Aday"].sum()), int(ozet["Geçti"].sum())
    islenen = toplam - int(ozet["Sırada"].sum())
    st.caption(f"Kapı: kameraların en az %90'ı yerleşmiş ve açı hatası 1°'den küçük. İşlenen {islenen}/{toplam}, "
               f"geçen {gecti}. Tablo 30 saniyede bir kendiliğinden güncellenir.")
    st.dataframe(ozet, hide_index=True, width="stretch", column_config={
        "Geçti": st.column_config.ProgressColumn("Geçti", format="%d", min_value=0, max_value=int(ozet["Aday"].max())),
    })


with st.container(border=True, key="panel_galeri"):
    galeri_bolumu()
