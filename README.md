# Shop3D – Ürün Fotoğraflarından Dokulu 3B Model

Shop3D, bir ürünün farklı açılardan çekilmiş fotoğraflarından kamera konumlarını hesaplayan ve ürünün gerçek renkli, yüzeyli 3B modelini üreten bir bilgisayarlı görü projesidir. Model web arayüzünde döndürülebilir ve GLB olarak indirilebilir. Nokta bulutu ve kameralar "Teknik görünüm" sekmesindedir(PLY).

![Beton saksının dokulu modeli](outputs/07_beton_saksi_model.png)

Projede iki rekonstrüksiyon yöntemi var:

- **Kendi SfM hattımız (OpenCV + SciPy):** SIFT/ORB, essential matris, PnP, üçgenleme ve bundle adjustment adımlarını açıkça uygular. Amacı, kütüphanelerin arka planda ne yaptığını göstermektir.
- **pycolmap hattı:** COLMAP'in seyrek rekonstrüksiyonu. Karşılaştırma ve asıl sonuç için kullanılır.

## İçindekiler

- [Kurulum](#kurulum)
- [Veri setleri](#veri-setleri)
- [Çalıştırma](#çalıştırma)
- [Mimari](#mimari)
- [Değerlendirme sonuçları](#değerlendirme-sonuçları)
- [Sınırlılıklar](#sınırlılıklar)
- [Gerçek kullanım: satıcılar için fotoğraflama kılavuzu](#gerçek-kullanım-satıcılar-için-fotoğraflama-kılavuzu)
- [Gelecek çalışmalar](#gelecek-çalışmalar)
- [Kaynaklar ve lisans](#kaynaklar-ve-lisans)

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

### OpenMVS (dokulu model için)

Depoda yoktur, bir kez indirilir (22 MB, yalnızca CPU). Kurulmazsa arayüz çalışır ama "Dokulu model oluştur" adımı kapalı kalır; kayıtlı dokulu modeller yine açılır.

```powershell
$url = "https://github.com/cdcseacave/openMVS/releases/download/v2.4.0/OpenMVS_Windows_x64.zip"
Invoke-WebRequest $url -OutFile openmvs.zip
(Get-FileHash openmvs.zip).Hash   # 0C31660C15C9EBC4C106873CF67564D9570D404AEF7A6403451DA1B6178B2167
Expand-Archive openmvs.zip tools/openmvs
Remove-Item openmvs.zip
```

macOS / Linux için aynı sayfadaki `OpenMVS_macOS_arm64.zip` ya da `OpenMVS_Ubuntu_x64.zip` kullanılabilir; bu projede yalnızca Windows sürümü denendi.

### Blender (yalnızca ayakkabılar için)

Taşınabilir `blender-5.3.1-windows-x64.zip` dosyasını <https://download.blender.org/release/Blender5.3/> adresinden indirip `tools/` altına açın (SHA256 `7545c1e6e505297e8ba63d2cd6939daeba6c90c91946a8f6b7ef741e334b8005`). Ayakkabı taramaları `data/gso/<ad>/` altına Gazebo Fuel'den indirilir: `https://fuel.gazebosim.org/1.0/GoogleResearch/models/<ad>/tip/<ad>.zip`.

## Veri setleri

> **Veri setleri bu depoda ve teslim zip'inde yoktur.** Lisans ve boyut nedeniyle yalnızca kod, sonuç görselleri, tablolar ve üretilen 3B modeller (`outputs/`) paylaşılır. Görüntüler aşağıdaki bağlantılardan ve betiklerle indirilir. ABO ürün fotoğrafları (`outputs/galeri/*_fotolar/`) da teslim zip'ine konmamıştır.

### Özet

| Veri seti | Bağlantı | Lisans | Tür | Görüntü sayısı | Kullanılan ürün | Projedeki rolü |
|---|---|---|---|---|---|---|
| **Amazon Berkeley Objects (ABO)** | <https://amazon-berkeley-objects.s3.amazonaws.com/index.html> | CC BY 4.0 | Gerçek fotoğraf (döner tabla) | Ürün başına 72 (5° aralık); değerlendirmede 5 × 72, galeride ürün başına 36 | Değerlendirme 5, galeri 38 aday | Asıl veri: yöntem karşılaştırması (60 deneme) ve galerideki 19 ürün |
| **Google Scanned Objects (GSO)** | <https://app.gazebosim.org/GoogleResearch/fuel/collections/Scanned%20Objects%20by%20Google%20Research> | CC BY 4.0 | Sentetik render (taranmış 3B modelden, Blender) | Ayakkabı başına 36 (2 halka × 18) | 6 ayakkabı | ABO'da olmayan ayakkabı kategorisi; gerçek geometriye göre yüzey doğruluğu ölçümü |
| **SceauxCastle (openMVG)** | <https://github.com/openMVG/ImageDataset_SceauxCastle> | © 2012 Pierre Moulon (openMVG örnek verisi) | Gerçek fotoğraf (sahne) | 11 | — (bina cephesi) | Hızlı test, iki görüntü geometrisi ve öznitelik görselleri (`outputs/02_*`, `03_*`) |
| MVImgNet | <https://gaplab.cuhk.edu.cn/projects/MVImgNet/> | Başvuru formuyla, yalnızca araştırma amaçlı | Gerçek video kareleri | ~6,5 milyon kare, ~219 bin video | — | **Kullanılmadı:** erişim başvuru formuna bağlı ve veri çok büyük; tek tek ürün indirilemiyor |
| ETH3D | <https://www.eth3d.net/> | CC BY-NC-SA 4.0 | Gerçek fotoğraf (yüksek çözünürlüklü sahneler) | Sahne başına onlarca | — | **Kullanılmadı:** ürün değil, iç ve dış mekân sahneleri; e-ticaret senaryosuna uymuyor |

### Amazon Berkeley Objects (ABO)

**Yapısı.** ABO, Amazon'un gerçek ürün kataloğundan oluşur. Bizim kullandığımız kısım "spin" görüntüleridir: **8.209 ürün** döner tablada beyaz zemin önünde **360°** çekilmiş, her ürün için **72 kare**, kareler arasında **5°** dönme var. Ürünün adı ve tipi `abo-listings.tar`, karelerin açısı ve adresi `spins.csv.gz` dosyasındadır. Her kare S3 üzerinde ayrı bir adrestedir; bu yüzden 40 GB'lık arşivin tamamı yerine yalnızca gereken ürünlerin kareleri indirilir.

**Ayakkabı neden yok?** Hedef kategori ayakkabıydı, ancak spin çekimi olan 8.209 ürün arasında **hiç ayakkabı yok**; çanta da yalnızca 3 tane (`outputs/galeri/kategori_tablosu.md`). En kalabalık spin kategorileri mobilya ve ev eşyasıdır (sandalye 1.159, kanepe 810, halı 803). Bu yüzden ABO'dan, ayakkabıya benzeyen özellikler taşıyan (küçük, sabit geometrili, dokulu) ev ürünleri seçildi; ayakkabılar ise GSO'dan sentetik olarak üretildi (aşağıda).

**Galeri için ürün seçim ölçütleri** (`scripts/08_galeri_adaylar.py`):

1. **Ad süzgeci:** Adında beyaz, siyah, cam, metal, ayna ya da parlak geçen ürünler elenir; MVS bu yüzeylerde eşleşecek doku bulamaz.
2. **İlk kare ölçümü:** Her adayın yalnızca ilk karesi indirilir, beyaz zemin maskesiyle ürün ayrılır ve şu değerler ölçülür: doku (maske içindeki SIFT noktası / 1000 piksel), beyaz ve koyu piksel oranı, doluluk (ince bacaklı ürünlerde düşük). Puan = doku × (1 − beyaz − koyu). Doluluğu 0,45'in altında olanlar ve ürünün karenin %8'inden azını kapladığı kareler elenir.
3. **Tekrar yok:** Aynı ürünün renk seçenekleri tek sayılır.
4. **Kalite kapıları:** Seçilen ürünler 36 kareyle (10° aralık) işlenir. Önce kamera kapısı uygulanır: kameraların en az %90'ı yerleşmeli ve açı hatası 1°'den küçük olmalı. Sonra yüzey kalite kapısı: havada kopuk yassı parça olmamalı, açık kenar uzunluğu / √alan en çok 8, dokusuz alan en çok %1 olmalı.

**Galeri kategorileri** (38 aday: ilk seçimden 32, bir kategori tamamen elenirse diye eklenen 6 yedek):

| Kategori (galeride) | ABO `product_type` | Aday | Kamera kapısını geçen | Galeride |
|---|---|---:|---:|---:|
| Yastık | PILLOW | 6 | 2 | 2 |
| Lamba | LAMP | 6 | 3 | 2 |
| Saksı | PLANTER | 5 | 3 | 3 |
| Vazo | VASE | 5 | 4 | 4 |
| Puf | OTTOMAN | 5 | 2 | 2 |
| Oturma | STOOL_SEATING, CHAIR | 4 + 2 | 1 + 1 | 2 |
| Şifonyer | STORAGE_BOX | 3 | 2 | 2 |
| Sepet | BASKET | 2 | 2 | 2 |
| **Toplam** | | **38** | **20** | **19** |

Kamera kapısını geçip galeriye girmeyen tek ürün beyaz abajurlu lambadır (`43b343f1`): beyaz abajur, beyaz zemin maskesiyle birlikte fotoğraflardan silindiği için yüzey kalite kapısını geçemedi. Kalan ürünlerin neden elendiği `outputs/galeri/sonuclar.md` dosyasındadır; en sık nedenler tekrarlayan desen (kamera açıları kayıyor) ve beyaz ya da dokusuz yüzeylerdir (kameralar yerleşmiyor).

**Galerideki 19 ABO ürünü:**

| Türkçe ad | ABO kodu (spin_id) | Kategori |
|---|---|---|
| Ahşap gövdeli lamba | `43117345` | Lamba |
| Yeşil seramik lamba | `03bad7dd` | Lamba |
| Ahşap bar taburesi | `2d7e021b` | Oturma |
| Ahşap sandalye | `638dc61b` | Oturma |
| Bej kumaş puf | `082d09e8` | Puf |
| Yazı desenli puf | `1a52d3ff` | Puf |
| Beton saksı | `fb7790b9` | Saksı |
| Desenli taş saksı | `45f8623c` | Saksı |
| Terrazzo saksı | `cc4b362e` | Saksı |
| Hasır sepet seti | `b4ab2408` | Sepet |
| Örgü desenli sepet seti | `efb12a18` | Sepet |
| Eskitme meşe şifonyer | `1418df52` | Şifonyer |
| Geniş ahşap şifonyer | `6016cb0c` | Şifonyer |
| Beyaz vazo | `c07a3bcf` | Vazo |
| Gri çizgili vazo | `9ea6fe23` | Vazo |
| Hasır desenli vazo | `50ac927c` | Vazo |
| Seramik vazo | `984f2b39` | Vazo |
| Çiçekli bahçe minderi | `0bc58ce2` | Yastık |
| Çiçekli oturma minderi | `08a4bdeb` | Yastık |

### Değerlendirme seti (5 ABO ürünü)

Yöntem karşılaştırması (`scripts/05_evaluate.py`, sonuçlar aşağıda) için 5 ürün, farklı zorlukları temsil etsin diye elle seçildi:

| Ürün | ABO kodu | Neden seçildi |
|---|---|---|
| Terrazzo saksı (ahşap ayaklı) | `cc4b362e` | Benekli, görünürde tekrarsız doku (sonradan ~80°'de bir tekrar ettiği ölçüldü) |
| Taş saksı | `3ac49adb` | Renk geçişli, ince çapraz doku |
| Beton saksı | `fb7790b9` | El boyaması desen |
| Siyah laptop çantası | `61200078` | Öncelikli kategori (çanta), koyu ve az dokulu kumaş |
| Beyaz vazo | `c07a3bcf` | Sınırlılık örneği: tek renkli yüzey |

Her ürünün 72 karesinden düzenli aralıklı **alt kümeler** alındı: **72** (her kare, 5°), **36** (her 2. kare, 10°), **18** (her 4. kare, 20°) ve **9** (her 8. kare, 40°). 5 ürün × 3 yöntem (COLMAP, kendi hattımız SIFT, kendi hattımız ORB) × 4 alt küme = **60 deneme**. Döner tabla kare başına tam 5° döndüğü için gerçek kamera açıları bilinir ve açı hatası doğrudan ölçülebilir.

### Google Scanned Objects (GSO): 6 ayakkabı

ABO'da ayakkabı olmadığı için ayakkabılar GSO'daki **taranmış gerçek ayakkabılardan** üretildi. Gerçek ayakkabı fotoğraflarıyla test edilmedi; taranmış GSO modellerinden render edilen sentetik görüntülerle test edildi.

| Galerideki ad | GSO modeli | Tür |
|---|---|---|
| Mavi koşu ayakkabısı | `Cascadia_8_Color_AquariusHibscsBearingSeaBlk_Size_50` (Brooks Cascadia 8) | Spor ayakkabı |
| Pembe koşu ayakkabısı | `Ghost_6_Color_MdngtDenmPomBrtePnkSlvBlk_Size_50` (Brooks Ghost 6) | Spor ayakkabı |
| Deri kayık ayakkabısı | `Mens_Billfish_Ultra_Lite_Boat_Shoe_in_Dark_Brown_Blue_c6zDZTtRJr6` (Sperry Billfish) | Kayık ayakkabısı |
| Altın sandalet | `NAPA_VALLEY_NAVAJO_SANDAL` (Jack Rogers Navajo) | Sandalet |
| Kırmızı bot | `Timberland_Mens_Earthkeepers_Newmarket_6Inch_Cupsole_Boot` (Timberland Newmarket) | Bot |
| Leopar desenli bot | `Womens_Hikerfish_Boot_in_Black_Leopard_ridcCWsv8rW` (Sperry Hikerfish) | Bot |

**Render ayarları** (`scripts/10_gso_render.py`, Blender 5.3.1, arayüzsüz): ayakkabının çevresinde iki yükseklikte (20° ve 45°) 18'er kare, toplam **36 görüntü**; 1024 × 1024 piksel; 50 mm odak (36 mm sensör); nesne kadrajın yaklaşık %95'ini kaplar; EEVEE motoru; beyaz ortam ışığı ve üstten bir alan ışığı; arka plan saydam render edilip beyaz zemine oturtulur (ABO çekimlerine benzesin diye). Her karenin **gerçek kamera pozu** (`pozlar.json`) kaydedilir.

**Neden sentetik?** Elimizde 360° ayakkabı fotoğrafı yoktu. GSO'da ürünün gerçek 3B geometrisi bulunduğu için yalnızca kamera açılarını değil, **ürettiğimiz yüzeyin gerçeğe ne kadar yakın olduğunu** da ölçebiliyoruz. Bunun bedeli: görüntüler fotoğraf değildir (ışık tekdüze; bulanıklık, gürültü ve yansıma yok; kamera kusursuz bir yörüngede). Bu yüzden ayakkabılar galeride **"Sentetik"** etiketiyle durur, sonuçları ABO ürünleriyle aynı tabloda karşılaştırılmaz ve hattın **üst sınırı** olarak okunmalıdır.

**Yüzey doğruluğu nasıl ölçüldü** (`src/dogruluk.py`):

1. Ölçek belirsiz olduğu için önce benzerlik dönüşümü bulunur: kamera merkezleri iki tarafta eşleşik nokta kümesidir, **Umeyama** yöntemi dönmeyi, ölçeği ve ötelemeyi verir.
2. Ardından **ölçekli ICP** ile yüzeyler hizalanır (en uzak %10 eşleşme atılır).
3. Uzaklık iki yönde ölçülür ve ürün köşegenine oranlanır: **doğruluk** (bizim yüzeyden taramaya) ve **tamlık** (taramadan bizim yüzeye); ortalama ve %90'lık değer raporlanır. Aynı yüzeyi iki kez örneklemenin verdiği taban yaklaşık %0,2'dir.

Altı ayakkabıda ortalama sapma 0,5–1,0 mm (köşegenin yaklaşık %0,2'si) çıktı; ayrıntı `outputs/galeri/ayakkabi_sonuclar.md` ve model sayfalarındaki "Yüzey sapması" ölçümündedir.

### İndirme ve klasör yapısı

| Komut | Ne indirir / üretir | Nereye | Yaklaşık boyut |
|---|---|---|---|
| `python scripts/00_download_abo.py` | ABO metadata (`spins.csv.gz`, `abo-listings.tar`) ve değerlendirme setinin 5 × 72 karesi | `data/abo/_metadata/`, `data/abo/<tip>_<kod>/` | ~95 MB metadata + ürün başına ~4 MB |
| `python scripts/00_download_abo.py --list` | Yalnızca ürün tipi tablosu (görüntü indirmez) | — | — |
| `python scripts/08_galeri_adaylar.py` | Galeri adaylarının yalnızca ilk karesi | `data/abo/_ilk_kareler/` | ~19 MB |
| `python scripts/09_galeri_uret.py`, `12_yedek_kuyruk.py` | Galeri ürünlerinin 36'şar karesi (kaldığı yerden sürer) | `data/abo/<tip>_<kod>/` | 38 ürün, ~150 MB |
| Elle, Gazebo Fuel'den (aşağıdaki komut) | GSO ayakkabı taramaları (mesh + doku) | `data/gso/<model>/` | ~120 MB |
| `python scripts/11_gso_uret.py` | Blender ile 36'şar sentetik görüntü ve pozlar (`10_gso_render.py`'yi çağırır) | `data/gso_render/<model>/` | ~19 MB |
| `git clone --depth 1 https://github.com/openMVG/ImageDataset_SceauxCastle.git data/sample/SceauxCastle` | 11 Sceaux fotoğrafı | `data/sample/SceauxCastle/` | ~25 MB |
| `python scripts/13_yuzey_onar.py` | Ara dosyalar (indirme değil; silinebilir) | `data/onarim/` | ~1,4 GB |

GSO taramalarını indirmek için (PowerShell, her model için):

```powershell
$ad = "NAPA_VALLEY_NAVAJO_SANDAL"
Invoke-WebRequest "https://fuel.gazebosim.org/1.0/GoogleResearch/models/$ad/tip/$ad.zip" -OutFile "data/gso/_zip/$ad.zip"
Expand-Archive "data/gso/_zip/$ad.zip" "data/gso/$ad"
```

```
data/
├── abo/
│   ├── _metadata/          spins.csv.gz, abo-listings.tar, spin_urunleri.json
│   ├── _ilk_kareler/       adayların ilk kareleri (<kod>.jpg)
│   └── <tip>_<kod>/        00.jpg ... 70.jpg (36 ya da 72 kare), info.json
├── gso/
│   ├── _zip/               indirilen arşivler
│   └── <GSO modeli>/       meshes/, materials/ (tarama)
├── gso_render/<GSO modeli>/  00.jpg ... 35.jpg, pozlar.json
├── sample/SceauxCastle/    images/ (11 fotoğraf + K.txt)
└── onarim/                 13_yuzey_onar.py çalışma klasörleri (geçici)
```

Betikler yarıda kalırsa yeniden çalıştırılabilir; indirilmiş dosyalar atlanır.

### Lisans ve atıf

- **Amazon Berkeley Objects:** "Data: Amazon Berkeley Objects, Amazon.com", CC BY 4.0. Collins vd., *ABO: Dataset and Benchmarks for Real-World 3D Object Understanding*, CVPR 2022. `outputs/` altındaki ABO ürünlerinin modelleri, küçük resimleri ve nokta bulutları bu veriden üretilmiştir.
- **Google Scanned Objects:** Google Research, CC BY 4.0. Downs vd., *Google Scanned Objects: A High-Quality Dataset of 3D Scanned Household Items*, ICRA 2022. Taramalar depoda dağıtılmaz; ayakkabı modelleri bu taramalardan render edilen sentetik görüntülerden üretilmiştir.
- **SceauxCastle:** Fotoğraflar © 2012 Pierre Moulon, openMVG örnek veri seti (<https://github.com/openMVG/ImageDataset_SceauxCastle>).
- **MVImgNet:** Yu vd., *MVImgNet: A Large-scale Dataset of Multi-view Images*, CVPR 2023. Kullanılmadı.
- **ETH3D:** Schöps vd., *A Multi-View Stereo Benchmark with High-Resolution Images and Multi-Camera Videos*, CVPR 2017. Kullanılmadı.

## Çalıştırma

```
python scripts/01_check_env.py             # kurulum kontrolü
python scripts/02_features_demo.py         # SIFT / ORB karşılaştırması
python scripts/03_two_view.py              # E, R, t, epipolar doğrular, üçgenleme
python scripts/04_reconstruct.py --input data/sample/SceauxCastle/images --method colmap
python scripts/04_reconstruct.py --input data/abo/planter_cc4b362e --method opencv --step 2
python scripts/05_evaluate.py              # uzun sürer, arka planda çalıştırın
python scripts/07_textured_model.py --input data/sample/SceauxCastle/images   # dokulu GLB
python scripts/08_galeri_adaylar.py        # kategori tablosu, aday seçimi ve kolaj
python scripts/09_galeri_uret.py           # galeri kuyruğu (kaldığı yerden sürer; uzun)
python scripts/11_gso_uret.py              # ayakkabılar: GSO render -> SfM -> dokulu model -> yüzey doğruluğu
python scripts/12_yedek_kuyruk.py          # yedek adaylar (galeri ve ayakkabı kuyruğundan sonra)
python scripts/13_yuzey_onar.py --hepsi --uygula   # kayıtlı pozlarla MVS'i yeniden çalıştırıp yüzeyi onarır
streamlit run app.py                       # web arayüzü
```

Arayüz üç sayfadır:

- **Galeri:** `outputs/kayitli/` içindeki doğrulanmış dokulu modellerin kart ızgarası ve kategori süzgeci. Veri indirmeden ve hesaplama yapmadan açılır.
- **Model:** döndürülebilir büyük görünüm, orijinal fotoğraflar, ölçüm kartları, GLB indirme ve nokta bulutunun "Teknik görünüm"ü.
- **Yeni model:** fotoğraf yükleme ve Kameralar → Yoğun bulut → Yüzey → Doku adım göstergesi.

Yazı tipi (`static/fonts/`, Inter, OFL) ve `<model-viewer>` (`assets/`) yereldedir; arayüz internetsiz çalışır. Tek bir model eklemek için: `python scripts/06_save_model.py --input data/abo/planter_cc4b362e --step 2 --texture`.

Galeri üretimi (`09_galeri_uret.py`) her ürün için 36 kare indirir, kameraları hesaplar ve şu kapıyı uygular: kameraların en az %90'ı yerleşmiş, açı hatası 1°'den küçük. Geçen ürünlerin dokulu modeli (en çok 120 bin üçgen, 2048 px doku, 5 MB) üretilir. Durum `outputs/galeri/durum.json` dosyasında, sonuç tablosu `outputs/galeri/sonuclar.md` dosyasındadır.

Dokulu modeller ayrıca bir **yüzey kalite kapısından** geçer (`mvs_openmvs.yuzey_kalitesi`): havada kopuk yassı parça olmamalı, açık kenar uzunluğu / √alan en çok 8 olmalı, dokusuz alan en çok %1 olmalı. Geçemeyen model galeride gösterilmez. `13_yuzey_onar.py` kayıtlı modelleri SfM'i tekrarlamadan (kayıtlı pozlarla) yeniden üretir; yeni model yalnızca ölçütlerde daha iyiyse eskisinin yerine geçer, sonuçlar `outputs/galeri/yuzey_onarim.md` dosyasındadır.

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
   ├── src/pointcloud.py     teknik görünüm: istatistiksel + yarıçap temizliği, DBSCAN, PLY
   ▼
   │  src/mvs_openmvs.py     (B)'nin kameralarıyla OpenMVS:
   │                         bozulma düzeltme → yoğun nokta bulutu (PatchMatch)
   │                         → yüzey (Delaunay + graph cut) → doku → GLB
   ▼
   │  src/visualize.py       <model-viewer> (assets/, internetsiz) ve Plotly
 app.py, app_pages/, src/arayuz.py   Streamlit arayüzü (galeri, model, yeni model)
```

Her modülün başındaki açıklama o aşamanın ne yaptığını, nedenini ve matematiğini anlatır. Sunum anlatımı `docs/SUNUM_NOTLARI.md` dosyasındadır.

<!-- SONUCLAR -->
## Değerlendirme sonuçları

Bütün denemeler (60/60) tamamlandı.

ABO'nun 5 ürünü, üç hat ve dört görüntü sayısı. **"Doğru model"**: kameraların en az %90'ı yerleşmiş *ve* gerçek dönüş açılarına göre hata 5°'den küçük. Her satır tek çalıştırmadır; iki deneme aynı anda, 6'şar iş parçacığıyla çalıştı.

`planter_cc4b362e` / COLMAP / 18 denemesinin geri izdüşüm hatası geçersizdi (derinliği ≤ 0 olan noktalar) ve ortancaya katılmadı. `outputs/05_degerlendirme.md` içindeki `temiz_nokta` sütunu eski temizlik ayarıyla hesaplandı; denemeler yeni ayarla yeniden çalıştırılmadı.

| yontem      |   goruntu | doğru model   |   kamera oranı (%) |   ort. nokta |   ortanca hata (px) |   ortanca açı hatası (°) |   ort. süre (s) |
|:------------|----------:|:--------------|-------------------:|-------------:|--------------------:|-------------------------:|----------------:|
| colmap      |        72 | 3/5           |                 61 |         7726 |                0.45 |                     0.09 |           195.2 |
| colmap      |        36 | 3/5           |                 81 |         7440 |                0.43 |                     0.19 |           213.7 |
| colmap      |        18 | 1/5           |                 48 |         2072 |                0.4  |                     6.96 |            73.6 |
| colmap      |         9 | 0/5           |                 40 |          361 |                0.74 |                    66.82 |            39.9 |
| opencv-orb  |        72 | 2/5           |                 75 |        18616 |                0.63 |                     5.77 |           170   |
| opencv-orb  |        36 | 3/5           |                 84 |        11997 |                0.59 |                     2.27 |           106.6 |
| opencv-orb  |        18 | 2/5           |                 64 |         4021 |                0.6  |                     8.69 |            33.7 |
| opencv-orb  |         9 | 0/5           |                 31 |          317 |                0.34 |                    26.35 |             6.9 |
| opencv-sift |        72 | 4/5           |                 97 |        21062 |                0.35 |                     0.6  |           184.5 |
| opencv-sift |        36 | 2/5           |                 76 |        11044 |                0.47 |                     1.38 |           111.9 |
| opencv-sift |        18 | 2/5           |                 79 |         5239 |                0.29 |                    12.19 |            45.9 |
| opencv-sift |         9 | 0/5           |                 62 |         1782 |                0.34 |                    25.89 |            18   |

Doğru kurulan modeller:

| urun             | yontem      |   goruntu |   kamera |   nokta |   hata_px |   aci_hatasi |   sure_s |
|:-----------------|:------------|----------:|---------:|--------:|----------:|-------------:|---------:|
| planter_3ac49adb | opencv-sift |        72 |       72 |   13907 |      0.25 |         0.6  |    154.5 |
| planter_cc4b362e | colmap      |        72 |       72 |   12562 |      0.3  |         0.03 |    210.9 |
| planter_cc4b362e | colmap      |        36 |       36 |    8543 |      0.25 |         0.04 |    124.2 |
| planter_cc4b362e | opencv-orb  |        72 |       72 |   24198 |      0.66 |         4.56 |    219.5 |
| planter_cc4b362e | opencv-orb  |        36 |       36 |   17460 |      0.53 |         0.82 |    143.5 |
| planter_cc4b362e | opencv-sift |        72 |       72 |   25595 |      0.24 |         0.48 |    196.7 |
| planter_fb7790b9 | colmap      |        72 |       72 |   15844 |      0.46 |         0.02 |    269.9 |
| planter_fb7790b9 | colmap      |        36 |       36 |   10131 |      0.43 |         0.01 |    114.3 |
| planter_fb7790b9 | colmap      |        18 |       18 |    4951 |      0.4  |         0.04 |     47.1 |
| planter_fb7790b9 | opencv-orb  |        72 |       72 |   23350 |      0.6  |         0.56 |    165.8 |
| planter_fb7790b9 | opencv-orb  |        36 |       36 |   18102 |      0.59 |         0.4  |    139.5 |
| planter_fb7790b9 | opencv-orb  |        18 |       18 |   10255 |      0.47 |         0.09 |     59.1 |
| planter_fb7790b9 | opencv-sift |        72 |       72 |   31193 |      0.35 |         0.19 |    269.8 |
| planter_fb7790b9 | opencv-sift |        36 |       36 |   20795 |      0.3  |         0.04 |    155.9 |
| planter_fb7790b9 | opencv-sift |        18 |       18 |   11680 |      0.25 |         0.07 |     71.5 |
| vase_c07a3bcf    | colmap      |        72 |       72 |   10115 |      0.47 |         0.14 |    160.7 |
| vase_c07a3bcf    | colmap      |        36 |       36 |    3311 |      0.45 |         0.19 |     81.3 |
| vase_c07a3bcf    | opencv-orb  |        36 |       36 |   17020 |      0.47 |         2.27 |     75.7 |
| vase_c07a3bcf    | opencv-orb  |        18 |       18 |    5248 |      0.32 |         0.71 |     34   |
| vase_c07a3bcf    | opencv-sift |        72 |       72 |   31803 |      0.4  |         0.78 |    136.6 |
| vase_c07a3bcf    | opencv-sift |        36 |       36 |   13258 |      0.37 |         1.38 |     86.4 |
| vase_c07a3bcf    | opencv-sift |        18 |       18 |    3892 |      0.29 |         1.01 |     46.7 |

![Değerlendirme grafikleri](outputs/05_degerlendirme.png)
<!-- /SONUCLAR -->

**Ne görüyoruz?**

- **Görüntü sayısı en belirleyici etken.** Üç hattın toplamında doğru model sayısı: 9 görüntüde 0/15, 18'de 5/15, 36'da 8/15, 72'de 9/15.
- **COLMAP doğru kurduğunda en hassas sonuç onun:** 0,01–0,19° (36 ve 72 görüntü). Kendi SIFT hattımız aynı sayılarda 0,04–1,4° aralığında.
- **Kendi SIFT hattımız 72 görüntüde 5 ürünün 4'ünü doğru kurdu** (COLMAP 3). Toplamda 8/20, COLMAP 7/20, ORB 7/20. Bu farklar tek çalıştırmadan geliyor ve küçük; "COLMAP'ten iyi" sonucu çıkarılamaz.
- **SIFT ve ORB:** ORB biraz daha hızlı ama geri izdüşüm hatası daha yüksek (72 görüntüde ortanca 0,63 px, SIFT'te 0,35 px) ve 72 görüntüde yalnızca 2 doğru model verdi.
- **Ürün etkisi:** Beton saksı 18 görüntü ve üzerinde bütün yöntemlerle doğru kuruldu. Siyah çanta hiçbir denemede kurulamadı. Taş saksı (ince, tekrarlı kumaş dokusu) 12 denemenin yalnızca birinde doğru çıktı.

**Süreleri okurken dikkat:** Taş saksı COLMAP'te 36 görüntüde 673 s sürdü, 72 görüntüde 900 s sınırını aşıp ortalamaya girmedi. COLMAP'in 72 görüntüde 36'dan hızlı görünmesinin nedeni budur. Bir ORB denemesi de (taş saksı, 72) OpenCV hatasıyla durdu ve başarısız sayıldı. Hata sonradan giderildi: deneme artık tamamlanıyor ama model yine yanlış (72/72 kamera, 34,8°). Doğru model sayısı değişmediği için tablo eski hâliyle bırakıldı.


## Sınırlılıklar

- **Tekrarlayan doku:** Terrazzo saksının dokusu yaklaşık 80°'de bir tekrar ediyor; uzak kareler arasında RANSAC'ı bile geçen sahte eşleşmeler oluşuyor. Eşleştirme bu yüzden 45° ile sınırlı. Ayrıntılı analiz `docs/SUNUM_NOTLARI.md` bölüm 13'te.
- **Az görüntü:** 9 görüntü (40° aralık) hiçbir üründe doğru model vermedi.
- **Geri izdüşüm hatası yanıltabilir:** 1 pikselin altında hatası olan ama kamera açıları onlarca derece yanlış modeller gördük.
- **Kararsızlık:** Terrazzo saksı 18 görüntüde güvenilir değil: altı COLMAP çalıştırmasının yalnızca biri doğru çıktı; mapper'ı tek iş parçacığına indirmek de düzeltmedi (3 denemede 43–47°). 36 görüntüde iki bağımsız çalıştırma aynı doğrulukta çıktı.
- **Dokusuz ve parlak ürünler:** Tamamen beyaz ya da rugan ayakkabılarda nokta bulutunun seyrek çıkması beklenir. Siyah çantada 12 denemenin hiçbiri doğru model vermedi.
- **Temizlik ayarı iki modelde sınandı:** Güncel ayarla kayıtlı terrazzo modelinde 8542 noktanın 8411'i, 18 görüntülü beton saksıda 4935 noktanın 4770'i kalıyor. Öteki ürünlerde denenmedi; ham bulut arayüzde anahtarla açılabilir.
- **Taban ve iç yüzey:** Kameranın görmediği alt yüzey boş çıkar. Saksının içi de görülmediğinden, yukarıdan bakınca dış duvarın arka yüzü görünür. Hiçbir fotoğrafın görmediği küçük parçalar gridir.
- **Parlak ve dokusuz yüzeylerde delik** oluşabilir: PatchMatch benzer yama bulamaz.
- **Süre:** NVIDIA kart olmadığından MVS CPU'da çalışır; süreler aşağıdaki tabloda.
- **Dikiş dengeleme kapalı:** Hazır OpenMVS v2.4.0 Windows sürümünde bu adım dokuyu karartıyor (`src/mvs_openmvs.py`). Fotoğraflar arasında ışık değişirse doku parçalarının sınırları görülebilir.
- **Kendi fotoğraflarınızda zemin:** Arka plan beyaz ya da saydam değilse maske çıkmaz; ürünün altındaki zemin de modele girer. Bu durum yalnızca SceauxCastle ile denendi, gerçek ürün fotoğrafıyla denenmedi.
- Gerçek ölçek (cm) yoktur.

### Dokulu model ölçümleri

i5-1235U, 16 GB RAM, ekran kartı yok; tek çalıştırma.

| Model | Görüntü | SfM (s) | Hazırlık (s) | Yoğun bulut (s) | Yüzey (s) | Doku (s) | MVS toplam (s) | Yoğun nokta | Yüz | GLB |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| Beton saksı | 36 | 107,1 | 2,5 | 207,1 | 109,2 | 41,6 | 360,3 | 273762 | 199978 | 6,0 MB |
| Terrazzo saksı | 36 | 88,4 | 1,9 | 129,5 | 34,8 | 31,3 | 197,5 | 209127 | 199695 | 6,1 MB |
| SceauxCastle | 11 | 27,1 | 1,3 | 111,1 | 13,9 | 21,4 | 147,7 | 89885 | 167262 | 4,5 MB |

RefineMesh varsayılan olarak kapalıdır. Beton saksıda 95 s sürdü ve yüzeyi yaklaşık 30 bin üçgene indirdi; çıktısının görsel kalitesi karşılaştırılmadı.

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
- CUDA'lı GPU ile tam çözünürlükte MVS; dikiş dengelemesi çalışan bir OpenMVS derlemesi.
- Gerçek ayakkabı fotoğraflarıyla test.

## Kaynaklar ve lisans

- **Data: Amazon Berkeley Objects, Amazon.com, CC BY 4.0** (<https://amazon-berkeley-objects.s3.amazonaws.com/index.html>). `outputs/` altındaki ürün görselleri ve nokta bulutları bu veriden üretilmiştir. Collins vd., *ABO: Dataset and Benchmarks for Real-World 3D Object Understanding*, CVPR 2022.
- SceauxCastle görüntüleri: Copyright 2012 Pierre Moulon.
- OpenMVS (Cernea, AGPL-3.0; ayrı program olarak çağrılır, depoda dağıtılmaz): <https://github.com/cdcseacave/openMVS>
- `<model-viewer>` 4.4.0 (Google, Apache-2.0; `assets/model-viewer.LICENSE`).
- **Google Scanned Objects, Google Research, CC BY 4.0** (<https://app.gazebosim.org/GoogleResearch/fuel/collections/Scanned%20Objects%20by%20Google%20Research>). Ayakkabı modelleri bu taramalardan Blender ile render edilen **sentetik** görüntülerden üretilmiştir; taramalar depoda dağıtılmaz. Downs vd., *Google Scanned Objects: A High-Quality Dataset of 3D Scanned Household Items*, ICRA 2022.
- Blender 5.3.1 (GPL; ayrı program olarak çağrılır, depoda dağıtılmaz): <https://www.blender.org>
- Inter yazı tipi (Rasmus Andersson, SIL OFL 1.1; `static/fonts/Inter-OFL.txt`).
- Barnes vd., *PatchMatch*, SIGGRAPH 2009. Bleyer vd., *PatchMatch Stereo*, BMVC 2011.
- Waechter vd., *Let There Be Color! Large-Scale Texturing of 3D Reconstructions*, ECCV 2014.
- Schönberger ve Frahm, *Structure-from-Motion Revisited*, CVPR 2016 (COLMAP).
- Lowe, *Distinctive Image Features from Scale-Invariant Keypoints*, IJCV 2004.
- Rublee vd., *ORB: An Efficient Alternative to SIFT or SURF*, ICCV 2011.
- Nistér, *An Efficient Solution to the Five-Point Relative Pose Problem*, PAMI 2004.
- Hartley ve Zisserman, *Multiple View Geometry in Computer Vision*.
