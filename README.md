# Shop3D – Ürün Fotoğraflarından 3B Nokta Bulutu

Shop3D, bir ürünün farklı açılardan çekilmiş fotoğraflarından kamera konumlarını ve ürünün 3B nokta bulutunu hesaplayan bir bilgisayarlı görü projesidir. Sonuç web arayüzünde döndürülebilir ve PLY olarak indirilebilir.

Projede iki rekonstrüksiyon yöntemi var:

- **Kendi SfM hattımız (OpenCV + SciPy):** SIFT/ORB, essential matris, PnP, üçgenleme ve bundle adjustment adımlarını açıkça uygular. Amacı, kütüphanelerin arka planda ne yaptığını göstermektir.
- **pycolmap hattı:** COLMAP'in seyrek rekonstrüksiyonu. Karşılaştırma ve asıl sonuç için kullanılır.

## Kurulum

Python **3.10 veya 3.11** gerekir (Open3D daha yeni sürümlerde bulunmayabilir). GPU ve ayrı COLMAP kurulumu gerekmez.

**Windows (PowerShell)**
```powershell
py -3.11 -m venv .venv
.venv\Scripts\Activate.ps1
pip install -r requirements.txt
```

**macOS / Linux**
```bash
python3.11 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
```

## Veri

Görüntüler depoda yok; iki komutla indirilir. ABO betiği yalnızca metadata'yı (~95 MB) ve seçilen 5 ürünün karelerini alır, 40 GB'lık arşivi indirmez. Yarıda kalırsa yeniden çalıştırın, kaldığı yerden sürer.

```
git clone --depth 1 https://github.com/openMVG/ImageDataset_SceauxCastle.git data/sample/SceauxCastle
python scripts/00_download_abo.py          # 5 ürün x 72 görüntü -> data/abo/
python scripts/00_download_abo.py --list   # yalnızca ürün tipi tablosu
```

## Çalıştırma

```
python scripts/01_check_env.py             # kurulum kontrolü
python scripts/02_features_demo.py         # SIFT / ORB karşılaştırması
python scripts/03_two_view.py              # E, R, t, epipolar doğrular, üçgenleme
python scripts/04_reconstruct.py --input data/sample/SceauxCastle/images --method colmap
python scripts/04_reconstruct.py --input data/abo/planter_cc4b362e --method opencv --step 2
python scripts/05_evaluate.py              # uzun sürer, arka planda çalıştırın
streamlit run app.py                       # web arayüzü
```

Arayüzdeki **"Kayıtlı sonuç"** seçeneği, `outputs/kayitli/` içindeki doğrulanmış modeli veri indirmeden ve hesaplama yapmadan açar. Yenisini üretmek için: `python scripts/06_save_model.py --input data/abo/planter_cc4b362e --step 2`.

## Mimari

```
fotoğraflar
   │  src/preprocessing.py   EXIF yönü, küçültme, beyaz zemin maskesi, CLAHE, K tahmini
   ▼
   │  src/features.py        SIFT / ORB, oran testi, karşılıklı kontrol, RANSAC, odak başlangıcı
   ▼
   │  src/geometry.py        E / F, poz seçimi (cheirality), DLT üçgenleme, geri izdüşüm
   ├── src/sfm_opencv.py     (A) kendi artımlı SfM + bundle adjustment
   ├── src/sfm_colmap.py     (B) pycolmap
   ▼
   │  src/pointcloud.py      istatistiksel + yarıçap temizliği, DBSCAN, PLY
   ▼
   │  src/visualize.py       Plotly
 app.py                      Streamlit arayüzü
```

Her modülün başındaki açıklama o aşamanın ne yaptığını, nedenini ve matematiğini anlatır. Sunum anlatımı `docs/SUNUM_NOTLARI.md` dosyasındadır.

## Değerlendirilen veri setleri ve neden ABO seçildi

| Veri seti | Karar | Neden |
|---|---|---|
| **Amazon Berkeley Objects (ABO)** | Asıl veri | Gerçek Amazon ürünleri, yani doğrudan e-ticaret senaryosu. Ürün başına 72 kare, 5° aralık. Tek tek indirilebiliyor, lisansı açık. |
| SceauxCastle (openMVG) | Hızlı test | 11 görüntü, dokulu yapı, bilinen kamera matrisi |
| MVImgNet | Kullanılmadı | Çok büyük ve erişim için form gerekiyor |
| ETH3D | Kullanılmadı | Ürün değil, sahne odaklı |

**Ayakkabı hakkında:** Hedef kategori ayakkabıydı, ancak ABO'nun 360° görüntüsü olan 8209 ürünü arasında ayakkabı yok; çanta yalnızca 2 adet. Bu yüzden aynı özellikleri taşıyan (küçük, sabit geometrili) ürünler seçildi: üç dokulu saksı, bir laptop çantası ve beyaz bir vazo. Sistem ayakkabı üzerinde **test edilmedi**.

<!-- SONUCLAR -->
## Değerlendirme sonuçları

> **Kısmi sonuçlar:** Planlanan 60 denemenin 37 tanesi tamamlandı (9 görüntü: 15/15, 18 görüntü: 15/15, 36 görüntü: 7/15, 72 görüntü: 0/15). Deneme sayısı eksik olan satırlar ürünler arasında adil bir karşılaştırma değildir. Kalanlar `python scripts/05_evaluate.py` ile kaldığı yerden sürer.

ABO'nun 5 ürünü, üç hat ve dört görüntü sayısı. **"Doğru model"**: kameraların en az %90'ı yerleşmiş *ve* gerçek dönüş açılarına göre hata 5°'den küçük. Her satır tek çalıştırmadır; iki deneme aynı anda, 6'şar iş parçacığıyla çalıştı.

| yontem      |   goruntu | doğru model   |   kamera oranı (%) |   ort. nokta |   ortanca hata (px) |   ortanca açı hatası (°) |   ort. süre (s) |
|:------------|----------:|:--------------|-------------------:|-------------:|--------------------:|-------------------------:|----------------:|
| colmap      |        36 | 1/2           |                 53 |         4286 |                0.17 |                     3.28 |           100   |
| colmap      |        18 | 1/5           |                 48 |         2072 |                0.54 |                     6.96 |            73.6 |
| colmap      |         9 | 0/5           |                 40 |          361 |                0.74 |                    66.82 |            39.9 |
| opencv-orb  |        36 | 0/2           |                 61 |         3700 |                0.74 |                    36.58 |            87.2 |
| opencv-orb  |        18 | 2/5           |                 64 |         4021 |                0.6  |                     8.69 |            33.7 |
| opencv-orb  |         9 | 0/5           |                 31 |          317 |                0.34 |                    26.35 |             6.9 |
| opencv-sift |        36 | 0/3           |                 59 |         7056 |                0.5  |                     6.43 |           105.7 |
| opencv-sift |        18 | 2/5           |                 79 |         5239 |                0.29 |                    12.19 |            45.9 |
| opencv-sift |         9 | 0/5           |                 62 |         1782 |                0.34 |                    25.89 |            18   |

Doğru kurulan modeller:

| urun             | yontem      |   goruntu |   kamera |   nokta |   hata_px |   aci_hatasi |   sure_s |
|:-----------------|:------------|----------:|---------:|--------:|----------:|-------------:|---------:|
| planter_cc4b362e | colmap      |        36 |       36 |    8543 |      0.25 |         0.04 |    124.2 |
| planter_fb7790b9 | colmap      |        18 |       18 |    4951 |      0.4  |         0.04 |     47.1 |
| planter_fb7790b9 | opencv-orb  |        18 |       18 |   10255 |      0.47 |         0.09 |     59.1 |
| planter_fb7790b9 | opencv-sift |        18 |       18 |   11680 |      0.25 |         0.07 |     71.5 |
| vase_c07a3bcf    | opencv-orb  |        18 |       18 |    5248 |      0.32 |         0.71 |     34   |
| vase_c07a3bcf    | opencv-sift |        18 |       18 |    3892 |      0.29 |         1.01 |     46.7 |

![Değerlendirme grafikleri](outputs/05_degerlendirme.png)
<!-- /SONUCLAR -->

## Sınırlılıklar

- **Tekrarlayan doku:** Terrazzo saksının dokusu yaklaşık 80°'de bir tekrar ediyor; uzak kareler arasında RANSAC'ı bile geçen sahte eşleşmeler oluşuyor. Eşleştirme bu yüzden 45° ile sınırlı. Ayrıntılı analiz `docs/SUNUM_NOTLARI.md` bölüm 13'te.
- **Az görüntü:** 9 görüntü (40° aralık) hiçbir üründe doğru model vermedi.
- **Geri izdüşüm hatası yanıltabilir:** 1 pikselin altında hatası olan ama kamera açıları onlarca derece yanlış modeller gördük.
- **Kararsızlık:** Sonuç çalıştırmadan çalıştırmaya değişebiliyor (terrazzo, 18 görüntü). 36 görüntüde iki bağımsız çalıştırma aynı doğrulukta çıktı.
- **Dokusuz ve parlak ürünler:** Tamamen beyaz ya da rugan ayakkabılarda nokta bulutunun seyrek çıkması beklenir. Siyah çantada modeller kurulamadı.
- **Temizlik fazla sert olabilir:** Yarıçap filtresi kayıtlı terrazzo modelinde 8540 noktanın 6117'sini siliyor. Ham bulut arayüzde anahtarla açılabilir.
- Sonuç seyrek nokta bulutudur; mesh ve gerçek ölçek yoktur.

## Gerçek kullanım: satıcılar için fotoğraflama kılavuzu

Projede hazır veri kullanıldı. Bir satıcı kendi ürününü çekecekse:

1. **Sayı ve açı:** Ürün başına 25–40 fotoğraf çekin. Ürünün etrafında 2–3 farklı yükseklikte tam tur atın; ardışık kareler yaklaşık %70 örtüşsün.
2. **Zemin:** Ayakkabının altına desenli bir zemin (gazete, desenli kumaş) koyun. Düz renkli ürünlerde eşleşecek noktaların çoğu oradan gelir.
3. **Döner tabla:** Zemin de ürünle birlikte dönmeli. Ürün dönerken arka plan sabit kalırsa SfM bozulur. En güvenlisi ürünü sabit tutup etrafında yürümektir.
4. **Işık:** Dağınık ışık kullanın; flaş ve sert yansımadan kaçının.
5. **Kamera:** Zoom'u değiştirmeyin, odağı ürüne kilitleyin. Fotoğrafları mesajlaşma uygulamasıyla göndermeyin; EXIF bilgisi silinir ve odak uzaklığı tahmini zorlaşır.

## Gelecek çalışmalar

- **SAM 2** ile karmaşık arka planlarda ürün ayrıştırma (şu an yalnızca beyaz ya da saydam zemin ayrılıyor).
- **DUSt3R** gibi öğrenme tabanlı yöntemlerle dokusuz ürünlerde geometri tahmini.
- Yoğun MVS (CUDA'lı GPU ile), ardından mesh ve doku kaplama.
- Gerçek ayakkabı fotoğraflarıyla test.

## Kaynaklar ve lisans

- **Data: Amazon Berkeley Objects, Amazon.com, CC BY 4.0** (<https://amazon-berkeley-objects.s3.amazonaws.com/index.html>). `outputs/` altındaki ürün görselleri ve nokta bulutları bu veriden üretilmiştir. Collins vd., *ABO: Dataset and Benchmarks for Real-World 3D Object Understanding*, CVPR 2022.
- SceauxCastle görüntüleri: Copyright 2012 Pierre Moulon.
- Schönberger ve Frahm, *Structure-from-Motion Revisited*, CVPR 2016 (COLMAP).
- Lowe, *Distinctive Image Features from Scale-Invariant Keypoints*, IJCV 2004.
- Rublee vd., *ORB: An Efficient Alternative to SIFT or SURF*, ICCV 2011.
- Nistér, *An Efficient Solution to the Five-Point Relative Pose Problem*, PAMI 2004.
- Hartley ve Zisserman, *Multiple View Geometry in Computer Vision*.
