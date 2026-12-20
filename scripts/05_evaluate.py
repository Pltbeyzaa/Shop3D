"""
AŞAMA 7 - Değerlendirme: yöntem x görüntü sayısı x ürün
=======================================================

NE YAPAR?
    Her ABO ürününü 72 / 36 / 18 / 9 görüntüyle (5 / 10 / 20 / 40 derece aralık) ve üç hatla
    (pycolmap-SIFT, kendi hattımız-SIFT, kendi hattımız-ORB) yeniden kurar. Her deneme ayrı bir
    süreçtir: biri çökerse diğerleri etkilenmez. Aynı anda 2 deneme, her biri 6 iş parçacığıyla
    çalışır. Koşullar bütün denemelerde aynı olduğundan süreler birbiriyle karşılaştırılabilir;
    tek başına çalışan bir deneme daha kısa sürer.

ÖLÇÜTLER
    kamera       : yerleştirilen kamera / verilen görüntü
    nokta        : temizlik öncesi 3B nokta sayısı
    hata_px      : ortalama geri izdüşüm hatası. İç tutarlılığı ölçer, doğruluğu kanıtlamaz.
    aci_hatasi   : GERÇEK DEĞERE göre hata. Döner tabla kare başına 5 derece döndüğü için iki
                   kamera arasındaki gerçek dönme bilinir; bütün kamera çiftlerinde
                   |tahmin edilen açı - gerçek açı| ortalaması alınır (derece).
    doğru model  : kameraların en az %90'ı yerleşmiş VE açı hatası 5 dereceden küçük. Yalnızca
                   "program hata vermedi" demek yetmez: düşük geri izdüşüm hatalı ama çarpık
                   modeller üretilebiliyor.
    sure_s       : özellik + eşleştirme + SfM süresi

KULLANIM (uzun sürer, arka planda çalıştırın; biten denemeler tekrar edilmez)
    python scripts/05_evaluate.py > outputs/05_degerlendirme.log 2>&1
    python scripts/05_evaluate.py --only-report     # yalnızca tablo ve grafikleri yenile
"""
import argparse
import json
import os
import pathlib
import subprocess
import sys
from concurrent.futures import ThreadPoolExecutor

KOK = pathlib.Path(__file__).resolve().parent.parent
CIKTI = KOK / "outputs" / "05_denemeler"
SAYILAR = [72, 36, 18, 9]
YONTEMLER = [("colmap", "sift"), ("opencv", "sift"), ("opencv", "orb")]
SINIR_S = 900
PARALEL, PARCACIK = 2, 6

import matplotlib  # noqa: E402

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
import pandas as pd  # noqa: E402

ETIKET = {"colmap": "COLMAP (SIFT)", "opencv-sift": "Kendi SfM (SIFT)", "opencv-orb": "Kendi SfM (ORB)"}
GECERSIZ_HATA = 1e6  # piksel; üstü gerçek hata değil, derinliği <= 0 olan noktaların izidir
TEMIZ_NOTU = ("`temiz_nokta` sütunu eski temizlik ayarıyla hesaplandı (yarıçap = 6 x ortanca en yakın komşu "
              "uzaklığı, en az 4 komşu). Güncel ayar (yarıçap = 0,04 x köşegen, en az 3 komşu) farklı sayılar "
              "verir; denemeler yeniden çalıştırılmadı.")
RENK = {"colmap": "#2a78d6", "opencv-sift": "#eb6834", "opencv-orb": "#1baf7a"}


def dene(klasor: pathlib.Path, yontem: str, ozellik: str, n: int) -> dict:
    ad = yontem if yontem == "colmap" else f"{yontem}-{ozellik}"
    kayit = CIKTI / f"{klasor.name}_{ad}_{n}.sonuc.json"
    if kayit.exists():
        return json.loads(kayit.read_text(encoding="utf-8"))
    satir = {"urun": klasor.name, "yontem": ad, "goruntu": n, "kamera": 0, "nokta": 0}
    komut = [sys.executable, str(KOK / "scripts/04_reconstruct.py"), "--input", str(klasor),
             "--method", yontem, "--features", ozellik, "--step", str(72 // n), "--outdir", str(CIKTI), "--threads", str(PARCACIK)]
    ortam = os.environ | {"OPENBLAS_NUM_THREADS": str(PARCACIK), "OMP_NUM_THREADS": str(PARCACIK),
                          "PYTHONUTF8": "1"}
    try:
        s = subprocess.run(komut, capture_output=True, text=True, encoding="utf-8",
                           errors="replace", timeout=SINIR_S, env=ortam)
        if s.returncode == 0:
            ozet = json.loads((CIKTI / f"04_{klasor.name}_{ad}_{n}.json").read_text(encoding="utf-8"))
            satir |= {k: ozet[k] for k in ("kamera", "nokta", "hata_px", "aci_hatasi", "f_px", "sure_s")}
            satir["temiz_nokta"] = list(ozet["temizlik"].values())[-1]
            satir["durum"] = "tamam"
        else:
            satir["durum"] = (s.stderr.strip().splitlines() or ["bilinmeyen hata"])[-1][:200]
    except subprocess.TimeoutExpired:
        satir["durum"] = f"{SINIR_S} s sınırı aşıldı"
    kayit.write_text(json.dumps(satir, ensure_ascii=False), encoding="utf-8")
    return satir


def rapor(df: pd.DataFrame) -> None:
    cikti = KOK / "outputs"
    df = df.copy()
    gecersiz = df["hata_px"] > GECERSIZ_HATA
    notlar = [TEMIZ_NOTU] + [
        f"{s.urun} / {s.yontem} / {s.goruntu}: `hata_px` geçersiz olduğu için boş bırakıldı ve ortancaya katılmadı. "
        "Bazı noktaların derinliği <= 0 çıkmış ve ortalamayı bozmuş; deneme kaydında nokta başına hata "
        "bulunmadığından doğru değer geri hesaplanamıyor."
        for s in df[gecersiz].itertuples()]
    df.loc[gecersiz, "hata_px"] = float("nan")
    df.to_csv(cikti / "05_degerlendirme.csv", index=False, encoding="utf-8-sig")
    df["doğru"] = (df["kamera"] >= 0.9 * df["goruntu"]) & (df["aci_hatasi"] < 5)
    grup = df.groupby(["yontem", "goruntu"])
    ozet = pd.DataFrame({
        "doğru model": grup["doğru"].apply(lambda d: f"{d.sum()}/{len(d)}"),
        "kamera oranı (%)": grup.apply(lambda g: round(100 * g["kamera"].sum() / g["goruntu_"].sum())),
        "ort. nokta": grup["nokta"].mean().round().astype(int),
        "ortanca hata (px)": grup["hata_px"].median().round(2),
        "ortanca açı hatası (°)": grup["aci_hatasi"].median().round(2),
        "ort. süre (s)": grup["sure_s"].mean().round(1)}).reset_index()
    ozet = ozet.sort_values(["yontem", "goruntu"], ascending=[True, False])
    md = ("# Değerlendirme sonuçları\n\n## Özet (ürünlerin ortalaması)\n\n" + ozet.to_markdown(index=False)
          + "\n\n## Bütün denemeler\n\n" + "\n".join(f"- {n}" for n in notlar) + "\n\n" + df.drop(columns="goruntu_").to_markdown(index=False) + "\n")
    (cikti / "05_degerlendirme.md").write_text(md, encoding="utf-8")
    print(ozet.to_markdown(index=False))

    ozet["doğru"] = ozet["doğru model"].str.split("/").str[0].astype(int)
    tablo = [("doğru", "Doğru kurulan model (5 ürün)"), ("kamera oranı (%)", "Yerleştirilen kamera (%)"), ("ort. nokta", "3B nokta sayısı"),
             ("ort. süre (s)", "Süre (s)")]
    fig, eks = plt.subplots(1, 4, figsize=(17, 4.2))
    for ax, (sutun, baslik) in zip(eks, tablo):
        for y, g in ozet.groupby("yontem"):
            g = g.sort_values("goruntu")
            ax.plot(range(len(g)), g[sutun], color=RENK[y], marker="o", lw=2, ms=6, label=ETIKET[y])
        ax.set_xticks(range(len(SAYILAR)), sorted(SAYILAR))
        ax.set_xlabel("görüntü sayısı"), ax.set_title(baslik, fontsize=11, loc="left")
        ax.set_ylim(bottom=0)
        ax.grid(axis="y", color="#e5e5e5", lw=0.8), ax.set_axisbelow(True)
        ax.spines[["top", "right"]].set_visible(False)
    fig.legend(*eks[0].get_legend_handles_labels(), loc="upper center", ncol=3, frameon=False)
    fig.tight_layout(rect=(0, 0, 1, 0.92))
    fig.savefig(cikti / "05_degerlendirme.png", dpi=130)


def main() -> None:
    sys.stdout.reconfigure(encoding="utf-8")
    ap = argparse.ArgumentParser(description="Yöntem karşılaştırması")
    ap.add_argument("--only-report", action="store_true")
    a = ap.parse_args()
    CIKTI.mkdir(parents=True, exist_ok=True)
    if not a.only_report:
        urunler = sorted(p.parent for p in (KOK / "data/abo").glob("*/info.json"))
        isler = [(u, y, o, n) for n in reversed(SAYILAR) for u in urunler for y, o in YONTEMLER]
        with ThreadPoolExecutor(PARALEL) as havuz:
            for k, satir in enumerate(havuz.map(lambda i: dene(*i), isler), 1):
                print(f"[{k}/{len(isler)}]", json.dumps(satir, ensure_ascii=False), flush=True)
    satirlar = [json.loads(p.read_text(encoding="utf-8")) for p in CIKTI.glob("*.sonuc.json")]
    if not satirlar:
        sys.exit("Henüz sonuç yok.")
    sutunlar = ["urun", "yontem", "goruntu", "kamera", "nokta", "temiz_nokta", "hata_px", "aci_hatasi",
                "f_px", "sure_s", "durum"]
    df = pd.DataFrame(satirlar).reindex(columns=sutunlar)
    df = df.sort_values(["urun", "yontem", "goruntu"], ascending=[True, True, False])
    rapor(df.assign(goruntu_=df["goruntu"]))


if __name__ == "__main__":
    main()
