# Shop3D – Sunum Notları

Her bölümde önce matematik, sonra sunumda söylenebilecek kısa bir anlatım ve ilgili kod yer alır.

## 0. Bir cümlede proje

> "Bir ürünün farklı açılardan çekilmiş fotoğraflarından önce kameraların nerede durduğunu buluyor, sonra ürünün döndürülebilir, gerçek renkli 3B modelini oluşturuyoruz."

Hat: fotoğraflar → ön işleme → SIFT/ORB → eşleştirme → E matrisi → kamera pozu → üçgenleme → PnP ile yeni kameralar → bundle adjustment → temizlik (teknik görünüm) → **yoğun nokta bulutu → yüzey → doku** (bölüm 15–18) → döndürülebilir model.

## 1. Kamera modeli (pinhole) – `src/preprocessing.py`

$$ s\begin{bmatrix}u\\v\\1\end{bmatrix} = K\,(R X + t), \qquad K=\begin{bmatrix}f&0&c_x\\0&f&c_y\\0&0&1\end{bmatrix} $$

- **K (iç parametreler):** kameranın kendisi. f piksel cinsinden odak uzaklığı, (cx, cy) görüntü merkezi.
- **R, t (dış parametreler):** kameranın yönü ve konumu. Kamera merkezi C = −RᵀT.
- EXIF varsa f = f35/36 · max(w, h). Yoksa f = 1,2 · max(w, h) ile başlanır, bundle adjustment düzeltir.

**Küçük örnek:** 35 mm eşdeğeri ve 1600 px genişlik için f = 35/36 · 1600 ≈ 1556 px. SceauxCastle için veri setinin verdiği gerçek değer 2905,88 · 1600/2832 ≈ 1642 px. Yani EXIF tahmini yaklaşık %5 sapıyor; BA bu yüzden gerekli.

**Söylenecek:** "Fotoğraf derinliği yok eder: bir piksel tek bir nokta değil, bir ışındır. İkinci bir bakış açısı bu ışını keser ve derinliği geri verir."

## 2. SIFT ve ORB – `src/features.py`

| | SIFT | ORB |
|---|---|---|
| Nokta bulma | Gauss farkı (DoG) uç değerleri | FAST köşe testi + Harris sıralaması |
| Betimleyici | 128 boyutlu gradyan histogramı | 256 bitlik ikili karşılaştırma (BRIEF) |
| Uzaklık | L2 | Hamming (farklı bit sayısı) |
| Ölçek değişimi | Ölçek uzayıyla güçlü | Görüntü piramidiyle sınırlı |
| Hız | Yavaş | Hızlı |

DoG: $D(x,y,\sigma) = (G(k\sigma) - G(\sigma)) * I$. Uç değerler hem konumda hem ölçekte aranır.

**Söylenecek:** "SIFT 'bu noktanın çevresinde kenarlar hangi yönlerde?' diye sorar. ORB ise 256 kez 'şu piksel bu pikselden parlak mı?' diye sorar."

## 3. Oran testi ve karşılıklı kontrol

Eşleşme yalnızca $d_1 < 0{,}8\,d_2$ ise kabul edilir (d1: en yakın, d2: ikinci en yakın uzaklık).

- Örnek: d1 = 0,30 ve d2 = 0,90 → oran 0,33 → **kabul**. d1 = 0,50 ve d2 = 0,52 → oran 0,96 → **ret**; iki aday ayırt edilemiyor.
- **Ürünlerde önemi:** Tekrarlı desende d1 ≈ d2 olur. Bu yüzden belirgin baklava desenli saksıları seçmedik. Yine de bu yetmedi: seçtiğimiz saksıların dokusu da çevresel olarak tekrar ediyor (bölüm 13.1).

## 4. RANSAC

1. En küçük örneği rastgele seç (E için 5 nokta). 2. Modeli kur. 3. Modele uyanları say. 4. En iyisini tut.

$$ N = \frac{\log(1-p)}{\log(1-w^s)} $$

w = 0,5 (inlier oranı), s = 5, p = 0,999 → N ≈ 218. Aynı w ile 8 nokta algoritması N ≈ 1765 ister. 5 nokta algoritmasının avantajı budur.

**Söylenecek:** "En küçük kareler tek bir büyük hatayla bozulur. RANSAC ise çoğunluğun üzerinde anlaştığı modeli bulur."

## 5. Epipolar geometri: F ve E – `src/geometry.py`

$$ x_2^T F x_1 = 0, \qquad \hat{x}_2^T E \hat{x}_1 = 0, \qquad E = K^T F K, \qquad E = [t]_\times R $$

- **Nereden geliyor?** C1, C2 ve X bir düzlem oluşturur. $\hat x_2$, $t$ ve $R\hat x_1$ aynı düzlemde olduğundan karma çarpımları sıfırdır: $\hat{x}_2 \cdot (t \times R\hat{x}_1) = 0$.
- $l_2 = F x_1$ epipolar doğrudur: eşleşme bu doğrunun üzerinde olmak zorundadır.
- F'nin 7, E'nin 5 serbestlik derecesi vardır (3 dönme + 2 öteleme yönü). E'nin iki tekil değeri eşit, üçüncüsü sıfırdır.

**Gösterilecek:** `outputs/03_sceaux_epipolar.jpg` – her renkli nokta sağda kendi rengindeki doğrunun üzerindedir.

## 6. E'den dört poz ve cheirality testi

$E = U\,\mathrm{diag}(1,1,0)\,V^T$ ayrışımından:

$$ R \in \{UWV^T,\; UW^TV^T\}, \qquad t \in \{+u_3,\; -u_3\} $$

Dört aday aynı epipolar kısıtı sağlar. Yalnızca birinde noktalar iki kameranın da **önündedir**. SceauxCastle çiftinde oylar `[0, 867, 0, 0]` çıktı: sonuç tartışmasız. Kendi kodumuzun bulduğu R ve t, `cv2.recoverPose` ile aynı (fark ~10⁻¹⁶).

**Ölçek belirsizliği:** t'nin yalnızca yönü bulunur. Küçük ve yakın bir ürünle büyük ve uzak bir ürün aynı fotoğrafı verir.

## 7. DLT üçgenleme

$x \times (PX) = 0$ her görüntü için iki doğrusal denklem verir:

$$ u\,P_3^T X - P_1^T X = 0, \qquad v\,P_3^T X - P_2^T X = 0 $$

A X = 0 sisteminin çözümü, AᵀA'nın en küçük özdeğerinin özvektörüdür. **Üçgenleme açısı** küçükse ışınlar neredeyse paraleldir ve derinlik hatası büyür; 2 derecenin altını atıyoruz.

## 8. PnP ile yeni kamera ekleme – `src/sfm_opencv.py`

$$ \min_{R,t} \sum_j \| x_j - \pi(K(RX_j + t)) \|^2 $$

Bilinen 3B noktaların yeni fotoğraftaki yerlerinden o kameranın pozu bulunur (RANSAC içinde). Sonra yeni kamera yeni noktaları üçgenler, yeni noktalar da sonraki kamerayı yerleştirir. **Artımlı SfM bu döngüdür.**

## 9. Bundle adjustment

$$ \min_{f,\{R_i,t_i\},\{X_j\}} \sum_{i,j} \rho\!\left( \| x_{ij} - \pi(f, R_i, t_i, X_j) \|^2 \right) $$

- Bütün kameralar, bütün noktalar ve f **birlikte** iyileştirilir. ρ (soft-L1) aykırı gözlemlerin etkisini sınırlar.
- Her gözlem yalnızca 1 kameraya ve 1 noktaya bağlıdır → Jacobian neredeyse tamamen sıfırdır → seyrek çözüm.
- İlk kamera sabit tutulur (gauge); yoksa sahnenin tamamı kayabilir.

**Söylenecek:** "Her kamera bir öncekine göre eklendiği için küçük hatalar birikir. Bundle adjustment bu hatayı bütün turda birden dağıtır."

## 10. COLMAP arka planda ne yapıyor? – `src/sfm_colmap.py`

Aynı adımları daha sağlam yapar: SIFT → eşleştirme → E/F/homografi ile doğrulama → başlangıç çifti → PnP → üçgenleme → her adımda yerel, büyüdükçe global BA → iz tamamlama ve yeniden üçgenleme. Ek olarak mercek bozulmasını (k) kestirir ve BA'yı Ceres ile Schur tümleyeni kullanarak çözer. Biz COLMAP'in yalnızca **seyrek** kısmını kullanıyoruz; onun yoğun MVS'i CUDA ister. Yoğun adımı CPU'da çalışan OpenMVS yapıyor (bölüm 15).

## 11. Döner tabla neden işe yarıyor?

Kamera sabit, ürün θ kadar dönsün:

$$ x \sim K\,(R_c R_z(\theta) X + t_c) $$

Bu ifade, **ürün sabitken** kameranın $R = R_c R_z(\theta)$, $t = t_c$ pozunda olmasıyla birebir aynıdır. SfM yalnızca göreli hareketi görür. Arka planda özellik noktası olmadığı için "dünya dönmüyor" diyen bir kanıt da yoktur ve çözüm, ürünün etrafında çember çizen kameralar olur.

**Uyarı:** Arka plan dokulu olsaydı RANSAC, sabit arka planı çoğunluk sayıp "kamera hiç hareket etmedi" diyebilirdi. Beyaz zemin maskesini bu yüzden kullanıyoruz.

**Bonus:** Kare başına dönme tam 5° olduğundan gerçek kamera açılarını biliyoruz. Geri izdüşüm hatası yalnızca iç tutarlılığı ölçer; açı hatası ise **doğruluğu** ölçer.

**Sıralı eşleştirme:** Kareler sırayla çekildiği için yalnızca en çok 45° uzaktaki komşular ve halkayı kapatan çiftler (35↔0) eşleştirilir. 36 karede ±4 komşu, yani 630 çift yerine 144 çift. Nedeni bölüm 13.1'de.

## 12. Nokta bulutu temizliği – `src/pointcloud.py`

- İstatistiksel: komşularına ortalama uzaklığı $\mu + 2\sigma$'dan büyük olanlar atılır.
- Yarıçap: $r$ yarıçapında en az 3 komşusu olmayanlar atılır. SfM'in birimi keyfi olduğundan $r$ bulutun boyutuna bağlıdır: $r = 0{,}04 \times$ köşegen (her eksende 2.–98. yüzdelik kutusu, istatistiksel temizlikten sonra).
- DBSCAN: en büyük yoğun küme ürün kabul edilir.

## 13. Sınırlılıklar ve gözlemler (projenin en önemli bulgusu)

### 13.1 Tekrarlayan doku SfM'i kandırıyor

**Gözlem.** 9 görüntülü ilk denemede bütün kameralar yerleşti, geri izdüşüm hatası ~0,75 px çıktı, ama gerçek kamera açılarına göre hata **~74°** idi. Nedenini bulmak için terrazzo saksıda birbirinden *bilinen* açıyla uzak kareleri eşleştirdik:

| Gerçek dönme | Doğrulanmış eşleşme (inlier) | Tahmin edilen dönme |
|---:|---:|---:|
| 10° | 1639 | 7° |
| 20° | 1177 | 12° |
| 40° | 672 | 39° |
| 60° | 558 | −17° (yanlış) |
| **80°** | **779** | **−4° (yanlış)** |
| 160° | 470 | −9° (yanlış) |

(Tek bir başlangıç karesinin ölçümü; beton saksıda da aynı davranış görüldü.)

**Yorum.** 160° uzaktaki iki kare saksının neredeyse zıt yüzlerini görür; yüzlerce gerçek ortak nokta olması beklenmez. Eşleşme sayısı açı büyüdükçe düşmesi gerekirken **80°'de yeniden artıyor** ve tahmin edilen dönme sıfıra yakın çıkıyor. En uygun açıklama, dokunun saksı çevresinde yaklaşık **80°'lik periyotla tekrar etmesi**: saksı 80° döndüğünde neredeyse aynı görüntü oluşuyor ve algoritma "hiç dönmedi" diyor.

**Filtreler neden yakalamadı?**
- *Oran testi* yalnızca aynı görüntüdeki ikizleri eler. Desenin öbür kopyası arka yüzde olduğu için görüntüde yoktur.
- *RANSAC* en büyük **tutarlı** grubu arar. Kayan desen kendi içinde kusursuz tutarlıdır, yalnızca yanlış bir gerçekliğe uyar.

**Çözüm: açı sınırlı pencere.** Döner tabla sırasını bildiğimiz için her kare yalnızca **en çok 45°** uzaktaki karelerle eşleştirilir (`features.tur_penceresi`). Sınırı ölçümden seçtik: tahmin 40°'ye kadar doğru, 60°'de bozuk. Sabit ±5 karelik pencere yetmez: 36 görüntüde 50° iken 9 görüntüde 200° eder. Terrazzo saksı, COLMAP, 36 görüntü, 45° sınırı: açı hatası **0,04°**, iki bağımsız çalıştırmada da. 18 görüntüde sınır tek başına yetmedi: 60° ile 72,9°, 45° ile bir kez 0,15° ama sonraki çalıştırmalarda 40–50° (bölüm 13.6).

**Söylenecek:** "Daha çok eşleşme her zaman daha iyi değildir. Tüm çiftleri eşleştirmek hem yavaştı hem de yanlış kanıt ekliyordu."

### 13.2 Geri izdüşüm hatası doğruluğun kanıtı değildir

Çarpık modellerde de hata 1 pikselin altında kalabildi (ör. 0,27 px ile 32,8° açı hatası). Bu ölçüt yalnızca modelin **kendi içindeki** tutarlılığını gösterir. ABO'da kare başına dönme 5° olduğu için bağımsız bir doğruluk ölçütü kurabildik. Gerçek kullanıcı fotoğrafında böyle bir ölçüt yoktur; arayüzdeki düşük piksel hatası tek başına güvence değildir.

### 13.3 9 görüntü yetmiyor

9 görüntüde kareler 40° aralıklıdır. Her kare yalnızca bir komşusuyla güvenle eşleşebilir; art arda üç karede ortak görünen nokta azdır, oysa yeni kamerayı PnP ile eklemek için önceki kameralardan gelen 3B noktalar gerekir. SIFT de 30°'nin üzerindeki bakış açısı değişiminde hızla zayıflar. Sayılar bölüm 14'te.

### 13.4 Odak uzaklığı belirsizliği

ABO kareleri uzun odaklıdır (f ≈ 4,8 · uzun kenar). Varsayılan f = 1,2 · max(w, h) ile COLMAP 36 kameranın yalnızca 11'ini yerleştirdi; kendi hattımız 35 kamera yerleştirip 33,5° hata yaptı. Nesneye bakarak dönen kamerada **iki görüntü f'yi belirleyemez**: f uzun kenarın 1,2 ile 9 katı arasında değişirken inlier oranı hep ~0,966 kaldı, yalnızca tahmin edilen dönme açısı büyüdü. Çözüm: tam turda ardışık dönmelerin toplamı 360° olmalıdır; başlangıç f'si bundan kestirilir, son bundle adjustment'ta serbest bırakılır.

*Dürüstlük notu:* Bu koşul "tam tur atıldı" bilgisini kullanır, kare başına açıları kullanmaz. Yine de ortalama adımı dolaylı olarak sabitlediği için açı hatası ölçütü tamamen bağımsız değildir.

### 13.5 Kendi hattımız COLMAP kadar kararlı değil

Terrazzo saksıda 18 görüntüde 15–18° açı hatası kaldı. Adım adım dönmelere bakınca çoğu adım doğru (20°), hata iki üç kamerada toplanıyor: örneğin 112°, −2°, 10°, −41°. Yani PnP bazı kameraları yanlış yere koyuyor ve sonraki adımlar bunu düzeltemiyor. COLMAP'teki iz tamamlama, yeniden üçgenleme ve tekrarlı BA bizde yok ya da daha basit. Düzeltilmedi, olduğu gibi raporlandı. 36 görüntüde de terrazzo hatası 7,5° çıktı; 72 görüntüde 0,5°'ye indi.

### 13.6 Terrazzo 18 görüntüyle güvenilir değil; sonuç çalıştırmadan çalıştırmaya değişiyor

> **Canlı demoda terrazzo saksıyı 18 görüntüyle çalıştırmayın.** 36 görüntü kullanın ya da "Kayıtlı sonuç" ekranını açın.

Terrazzo saksı, 18 görüntü, COLMAP, altı çalıştırma: yalnızca biri doğruydu (0,15°). Dördünün ölçülen açı hatası 39,9° / 43,2° / 43,2° / 49,9°; arayüz testindeki modelin açısı ölçülmedi ama gözle görülür biçimde bozuktu. Hepsinde 18/18 kamera "yerleşmiş" görünüyordu. 36 görüntüde ise iki bağımsız çalıştırma neredeyse aynı çıktı (8540 ve 8543 nokta; 0,044° ve 0,043°). Bu yüzden tablodaki her satır **tek bir çalıştırmanın** sonucudur; küçük farklara anlam yüklenmemelidir.

**Tek iş parçacıklı mapper denemesi** (terrazzo, 18 görüntü, COLMAP, tohum 0). Önce bütün hat, yalnızca mapper tek iş parçacıklı olarak 3 kez çalıştırıldı:

| çalıştırma | kamera | nokta | açı hatası |
|---:|---:|---:|---:|
| 1 | 18/18 | 2296 | 46,0° |
| 2 | 18/18 | 3138 | 43,2° |
| 3 | 18/18 | 3074 | 46,8° |

Sonuçlar ne tutarlı ne doğru. SIFT özellikleri üç çalıştırmada aynıydı, ama eşleştirme tablosu ve görüntülerin veritabanındaki numaraları farklıydı; yani mapper'a giden girdi değişiyordu. Girdiyi sabitlemek için 1. çalıştırmanın veritabanıyla yalnızca mapper yinelendi:

| mapper (aynı veritabanı) | nokta (3 çalıştırma) | açı hatası |
|:---|:---|:---|
| tek iş parçacığı | 2160 / 2160 / 2160 | 47,4° / 47,4° / 47,4° |
| çok iş parçacığı | 2296 / 2160 / 2160 | 46,0° / 47,4° / 47,4° |

Bu, SfM'in RANSAC ve çok iş parçacıklı çalışmaya bağlı deterministik olmama durumudur: değişkenlik hem mapper'dan önceki adımlardan hem mapper'ın kendisinden geliyor. Tek iş parçacığı sonucu yinelenebilir yapabilir ama **doğru yapmaz**; asıl sorun 18 görüntünün bu dokuya yetmemesidir. Ayar bu yüzden arayüzde varsayılan yapılmadı. Deneme küçüktür (satır başına 3 çalıştırma).

### 13.7 Diğer sınırlılıklar

- **Ayakkabıda test edilmedi.** ABO'nun 360° alt kümesinde ayakkabı yok.
- **Dokusuz ürünler:** Tamamen beyaz ya da rugan ürünlerde az özellik bulunur; nokta bulutu seyrek kalır ya da hiç oluşmaz. Siyah laptop çantası bunun örneğidir. Beyaz vazo beklediğimizden iyi çıktı: 18 görüntüde kendi hattımız 18/18 kamerayı ~1° hatayla yerleştirdi, COLMAP ise 4 kamerada kaldı; 36 ve 72 görüntüde COLMAP de doğru kurdu (0,1–0,2°). Yüzeyindeki kabartma yeterli doku sağlıyor olabilir.
- **Silindirik ürünler:** Saksı ve vazonun biçimi dönmeye karşı neredeyse değişmez, dönme bilgisi yalnızca dokudan gelir. Ayakkabı biçimi bu açıdan daha elverişlidir, ama bunu sınamadık.
- **Temizlik filtresi:** İlk sürümde yarıçap, ortanca en yakın komşu uzaklığına bağlıydı. COLMAP bulutunda üst üste binen noktalar bu ortancayı çok küçülttüğü için terrazzo bulutunda 8540 noktadan 2423'ü kalıyordu. Yarıçap köşegene bağlanınca 8408 nokta kalıyor (beton saksı: 4935 → 4770) ve "Kayıtlı sonuç" ekranı temizlik açık başlıyor. Ayar yalnızca bu iki modelde denendi.
- **ORB ve hareketsiz eşleşmeler:** Taş saksı / ORB / 72 denemesi `cv2.findEssentialMat` içinde çöküyordu. Hatayı veren görüntü çiftinde 1058 eşleşmenin 408'i iki karede de aynı pikseldeydi. RANSAC'ın seçtiği 5 noktanın hepsi böyleyse E belirsiz kalır ve OpenCV'nin polinom çözücüsü istisna fırlatır. Artık noktalar karıştırılıp yeniden deneniyor, 10 denemede olmazsa çift eleniyor. Deneme tamamlanıyor ama model yanlış: 72/72 kamera, 16014 nokta, 34,8° açı hatası.
- **Seyrek bulut:** SfM'in sonucu yüzey değil, nokta bulutudur; yüzeyi MVS adımı üretir (sınırlılıkları bölüm 18'de). Ölçek gerçek santimetre değildir.

<!-- SONUCLAR -->
## 14. Değerlendirme sonuçları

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

![Değerlendirme grafikleri](../outputs/05_degerlendirme.png)
<!-- /SONUCLAR -->

**Ne görüyoruz?**

- **Görüntü sayısı en belirleyici etken.** Üç hattın toplamında doğru model sayısı: 9 görüntüde 0/15, 18'de 5/15, 36'da 8/15, 72'de 9/15.
- **COLMAP doğru kurduğunda en hassas sonuç onun:** 0,01–0,19° (36 ve 72 görüntü). Kendi SIFT hattımız aynı sayılarda 0,04–1,4° aralığında.
- **Kendi SIFT hattımız 72 görüntüde 5 ürünün 4'ünü doğru kurdu** (COLMAP 3). Toplamda 8/20, COLMAP 7/20, ORB 7/20. Bu farklar tek çalıştırmadan geliyor ve küçük; "COLMAP'ten iyi" sonucu çıkarılamaz.
- **SIFT ve ORB:** ORB biraz daha hızlı ama geri izdüşüm hatası daha yüksek (72 görüntüde ortanca 0,63 px, SIFT'te 0,35 px) ve 72 görüntüde yalnızca 2 doğru model verdi.
- **Ürün etkisi:** Beton saksı 18 görüntü ve üzerinde bütün yöntemlerle doğru kuruldu. Siyah çanta hiçbir denemede kurulamadı. Taş saksı (ince, tekrarlı kumaş dokusu) 12 denemenin yalnızca birinde doğru çıktı.

**Süreleri okurken dikkat:** Taş saksı COLMAP'te 36 görüntüde 673 s sürdü, 72 görüntüde 900 s sınırını aşıp ortalamaya girmedi. COLMAP'in 72 görüntüde 36'dan hızlı görünmesinin nedeni budur. Bir ORB denemesi de (taş saksı, 72) OpenCV hatasıyla durdu ve başarısız sayıldı. Hata sonradan giderildi: deneme artık tamamlanıyor ama model yine yanlış (72/72 kamera, 34,8°). Doğru model sayısı değişmediği için tablo eski hâliyle bırakıldı.


## 15. Yoğun nokta bulutu: MVS ve PatchMatch – `src/mvs_openmvs.py`

SfM yalnızca ayırt edici köşeleri üçgenler. Kameralar artık bilindiğine göre **her pikselin** derinliğini arayabiliriz.

Referans görüntüdeki piksele bir düzlem (derinlik $d$, normal $n$) atanır. Bu düzlem, pikselin çevresindeki yamayı komşu görüntüye taşıyan homografiyi verir:

$$ H = K_2\left(R + \frac{t\,n^T}{d}\right)K_1^{-1} $$

Düzlem doğruysa iki yama aynı görünür. Benzerlik **NCC** ile ölçülür:

$$ \mathrm{NCC}(a,b) = \frac{\sum_i (a_i-\bar a)(b_i-\bar b)}{\sqrt{\sum_i (a_i-\bar a)^2\,\sum_i (b_i-\bar b)^2}} \in [-1, 1] $$

Ortalama çıkarılıp ölçeğe bölündüğü için $b = \alpha a + \beta$ ($\alpha>0$) gibi parlaklık ve kontrast farkları sonucu değiştirmez.

**PatchMatch, bütün derinlikleri denemeden doğru düzlemi bulur:**

1. **Rastgele başlatma:** Her piksele rastgele $(d, n)$ verilir. Çoğu yanlıştır ama yüz binlerce piksel içinde bazıları şans eseri doğruya yakındır.
2. **Yayılım:** Piksel, komşusunun düzlemini dener; NCC'si daha iyiyse onu alır. Komşu pikseller çoğunlukla aynı yüzeyde olduğundan bir doğru tahmin çevresine yayılır.
3. **Rastgele iyileştirme:** Eldeki düzlem küçük rastgele oynamalarla denenir, daha iyiyse tutulur. 2 ve 3 birkaç tur yinelenir.
4. **Geometrik tutarlılık:** Komşu görüntülerin derinlik haritalarıyla çelişen tahminler cezalandırılır.

**Birleştirme:** Her görüntünün derinlik haritası 3B noktalara çevrilir. Aynı yeri gösteren noktalar tek noktada toplanır; en az iki görüntünün uyuşmadığı tahminler atılır.

**Söylenecek:** "Her piksel önce rastgele bir derinlik tahmin ediyor. Doğru tahmin eden piksel cevabını komşusuna söylüyor; birkaç turda doğru derinlik bütün yüzeye yayılıyor."

**Bizim ölçümümüz:** OpenMVS'in 640 px alt sınırı yüzünden 800 px'lik karelerimiz önce hiç küçültülmüyordu. Yarım çözünürlüğe ve normal süreç önceliğine geçince görüntü başına süre 23 s'den 3,3 s'ye indi. Doku yine tam çözünürlüklü fotoğraflardan alınıyor.

## 16. Yüzey oluşturma: Delaunay + graph cut

1. Yoğun noktalar **Delaunay dörtyüzlülerine** bölünür: uzay, noktaları köşe kabul eden hücrelerle boşluksuz dolar.
2. Her hücre "içeri" ya da "dışarı" etiketi alacaktır. Kanıt kameralardan gelir: kamera noktayı gördüyse aradaki ışın **boşluktan** geçmiştir, o hücreler dışarı oyu alır. Noktanın hemen arkasındaki hücre içeri oyu alır.
3. Etiketler bir enerjiyi en aza indirir:

$$ E(\ell) = \sum_{h} D_h(\ell_h) + \sum_{(h,k)} W_{hk}\,[\ell_h \ne \ell_k] $$

İlk terim görünürlük oylarına uymayı, ikincisi pürüzsüz bir sınırı ister. İki etiketli bu problem **en küçük kesim** (min-cut / max-flow) ile kesin çözülür.

4. İçeri ve dışarı hücreler arasındaki üçgenler yüzeydir. Sonra yüzey düzleştirilir ve en çok 200 bin üçgene indirilir.

**Bizim eklediğimiz adım:** Graph cut kapalı bir hacim aradığı için terrazzo saksının ağzını ve altını, orada hiç nokta yokken uydurma bir kapakla örttü. Yoğun buluttan uzak (bulut köşegeninin %1,5'i) **ve yatay** üçgenleri siliyoruz.

**Hata ve düzeltme (yüzey delikleri):** İlk sürüm uzak üçgenlerin yönüne bakmıyordu. Siyah botun dokusuz yan yüzünde yoğun nokta az olduğundan graph cut orayı birkaç büyük üçgenle kapatmıştı; filtre bunları da sildi ve yan yüzde delikler açıldı. Ölçüm (kayıtlı pozlarla yeniden üretip filtre öncesi ve sonrası karşılaştırarak): hikerfish botunda filtre 199 üçgen sildi; bunlar alanın %9,8'i, 149'u dikey, açık kenar 64'ten 311'e çıktı. Newmarket botundaki "beyaz lekeler" de dokusuz üçgen değil (yalnızca 14 üçgen), aynı deliklerdi. Düzeltme:
- Yalnızca normali yukarıyla 30°'den küçük açı yapan (yatay) uzak üçgenler silinir; saksı ağzının kapağı yine silinir.
- Alanı ana parçanın %5'inden küçük kopuk parçalar silinir.
- Yarıçapı köşegenin %2'sinden küçük delikler, halkayı ağırlık merkezine bağlayan üçgenlerle kapatılır (Open3D'nin `fill_holes`'u bu yüzeylerde 10¹² mertebesinde bozuk köşe üretti).

**Yüzey kalite kapısı:** Model şu üçünü sağlamazsa galeride gösterilmez: (1) ana parçadan kopuk, yassı (yayılım oranı < 0,3) parça yok, (2) açık kenar uzunluğu / √alan ≤ 8, (3) dokusuz alan ≤ %1. Kopuk parçanın **büyüklüğüne** değil **biçimine** bakıyoruz: ilk denemede büyüklüğe bakan kapı, ince çubukla bağlı abajuru ve üç ayrı sepetten oluşan seti de eledi. Bozuk lambanın havadaki abajur parçası yassıdır (0,13 ve 0,03), gerçek parçalar hacimlidir (0,58-0,80). Açık kenar eşiğinin payı dardır: delikli eski modeller 8,4-11,7, iyi modeller en çok 7,2.

**Değiştirilemeyen sınır:** Beyaz abajurlu lambada (43b343f1) abajur, beyaz zemin maskesiyle birlikte fotoğraflardan silinmiş; yüzey adımı olmayan veriyi geri getiremez. Kapı bu modeli eler.

**Söylenecek:** "Delikleri yüzeyin kendisi değil, bizim temizlik filtremiz açıyordu. Önce ölçtük, sonra filtreye yön koşulu ekledik ve her modeli kayıtlı kamera pozlarıyla yeniden ürettik; yeni model yalnızca ölçütlerde daha iyiyse eskisinin yerine geçti."

**Söylenecek:** "Kamera bir noktayı görebildiyse arada bir şey yoktur. Bütün kameraların bu 'burası boş' oylarını toplayıp boşluk ile ürünü ayıran en ucuz sınırı kesiyoruz; o sınır ürünün yüzeyi."

## 17. Doku kaplama

1. **Görüntü seçimi:** Her üçgen birçok fotoğrafta görünür. Onu en ayrıntılı (yakından, karşıdan ve net) gören fotoğraf tercih edilir, engellenen ya da öbürlerinden çok farklı renk veren görüntüler elenir.
2. **Komşu uyumu:** Komşu üçgenler farklı fotoğraf seçerse arada dikiş oluşur; bu değişim cezalandırılır. Yine bölüm 16'daki türden bir enerjidir: veri terimi + komşuluk terimi.
3. **Atlas:** Aynı fotoğraftan gelen üçgen grupları 2048 px'lik doku sayfalarına yerleştirilir. Her köşe, sayfadaki yerini (u, v) taşır.
4. **Dikiş dengeleme (kuram):** Her parçaya küçük bir renk düzeltmesi $g$ eklenir; sınırda iki parçanın rengi eşitlenirken düzeltmenin parça içinde yavaş değişmesi istenir:

$$ \min_g \sum_{\text{dikiş}} \big[(f_a+g_a)-(f_b+g_b)\big]^2 + \lambda \sum_{\text{komşu}} (g_i-g_j)^2 $$

**Dürüstlük notu:** Dikiş dengeleme bizde **kapalı**. Hazır OpenMVS v2.4.0 Windows sürümü bu adımda dokunun %28–52'sini siyaha boyadı (SceauxCastle); kapatınca siyah oranı %0 oldu. ABO fotoğraflarında ışık sabit olduğu için dikişler göze çarpmıyor.

**Söylenecek:** "Yeni renk üretmiyoruz: modeldeki her üçgen, onu en iyi gören gerçek fotoğraftan kesilip yapıştırıldı."

## 18. Dokulu modelin sınırlılıkları ve ölçümleri

Ölçümler tek çalıştırmadır (i5-1235U, 16 GB RAM, ekran kartı yok).

| Model | Görüntü | SfM (s) | Hazırlık (s) | Yoğun bulut (s) | Yüzey (s) | Doku (s) | MVS toplam (s) | Yoğun nokta | Yüz | GLB |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| Beton saksı | 36 | 107,1 | 2,5 | 207,1 | 109,2 | 41,6 | 360,3 | 273762 | 199978 | 6,0 MB |
| Terrazzo saksı | 36 | 88,4 | 1,9 | 129,5 | 34,8 | 31,3 | 197,5 | 209127 | 199695 | 6,1 MB |
| SceauxCastle | 11 | 27,1 | 1,3 | 111,1 | 13,9 | 21,4 | 147,7 | 89885 | 167262 | 4,5 MB |

RefineMesh varsayılan olarak kapalıdır. Beton saksıda 95 s sürdü ve yüzeyi yaklaşık 30 bin üçgene indirdi; çıktısının görsel kalitesi karşılaştırılmadı.

- **Taban boş:** Kamera altı hiç görmedi. Eksik veriyi uydurmak yerine boş bırakıyoruz.
- **İç duvar:** Saksının içi neredeyse hiç görünmüyor. Yukarıdan bakınca içeride görülen desen, dış duvarın arka yüzüdür.
- **Parlak ve dokusuz yüzeyler:** Yansıma kamerayla birlikte yer değiştirir, düz renkte bütün yamalar birbirine benzer. İki durumda da NCC yanıltır ve delik oluşabilir.
- **CPU süresi:** NVIDIA kart olmadığı için derinlik tahmini CPU'da ve yarım çözünürlükte. Sürenin en büyük bölümü bu adım.
- **SfM'e bağımlılık:** Kameralar yanlışsa MVS bunu düzeltemez. Bu yüzden terrazzo için 36 görüntü kullanıyoruz (bölüm 13.6).
- **Maske:** Beyaz ya da saydam zeminde ürün maskeyle ayrılır. Başka zeminde model seyrek bulutun kutusuna kırpılır ve ürünün altındaki zemin modelde kalır.

**Söylenecek:** "Model yalnızca kameranın gördüğünü bilir. Altı boş, çünkü altını hiç fotoğraflamadık."

**Demo:** "Kayıtlı sonuç" ekranı dokulu modeli hesaplama yapmadan ve internetsiz açar. Canlı hesaplamayı sunum sırasında baştan sona beklemeyin.

## 19. Ayakkabılar: taranmış modelden sentetik görüntü – `scripts/10_gso_render.py`, `src/dogruluk.py`

**Neden?** ABO'da 360° çekimi olan hiç ayakkabı yok. Google Scanned Objects (GSO, Google Research, CC BY 4.0) gerçek ürünlerin dokulu 3B taramalarını içerir. Bu taramalardan fotoğraf yerine **görüntü üretiyoruz**.

**Yöntem**

1. **Render (Blender, arayüzsüz):** Ayakkabının çevresinde iki yükseklikte (20° ve 45°) 18'er kare, toplam 36 görüntü alıyoruz (1024 px, 50 mm). Arka planı saydam render edip beyaz zemine bindiriyoruz. Böylece zemin tam beyaz kalıyor, maske galeriyle aynı şekilde çıkıyor.
2. **Gerçek pozlar:** Her kare için dünyadan kameraya R, t ve K kaydediliyor. Blender kamerası −Z'ye bakar, yukarısı +Y; OpenCV kamerası +Z'ye bakar, aşağısı +Y. Bu yüzden `R_cv = diag(1, −1, −1) · R_blender`. Doğrulama: taranmış mesh bu pozlarla izdüşürüldüğünde noktaların %99,7–100'ü ayakkabının üstüne düşüyor.
3. **Bildiğimiz hat:** COLMAP SfM ve OpenMVS dokulu model, galeriyle aynı ayarlar. Tek fark: iki halka olduğu için sıralı eşleştirme yerine bütün çiftler eşleştiriliyor. Odak uzaklığı verilmiyor, SfM kendisi buluyor (gerçek fotoğrafta EXIF'siz durumla aynı).
4. **Kapı:** Kameraların en az %90'ı yerleşmeli ve açı hatası 1°'den küçük olmalı. Açı hatası, her kamera çifti için tahmin edilen göreli dönme ile **render'ın gerçek** göreli dönmesi arasındaki farkın ortalaması.
5. **Yüzey doğruluğu:** Ölçek belirsiz olduğu için önce benzerlik dönüşümü (s, R, t) bulunuyor:
   - Başlangıç **Umeyama**: iki taraftaki kamera merkezleri eşleşik nokta kümesidir. Kovaryansın SVD'si R'yi, varyans oranı s'yi verir.
   - Sonra **ölçekli ICP**: en yakın nokta eşleri, en uzak %10 atılır, Umeyama yinelenir.
   - Uzaklık iki yönde ölçülüyor ve ürünün köşegenine oranlanıyor: **doğruluk** (bizim yüzeyden gerçeğe) ve **tamlık** (gerçekten bizim yüzeye). Ortalama ve %90'lık değer veriliyor.
   - Ölçüm tabanı: aynı yüzeyi iki kez örneklemek yaklaşık %0,2 verir, bunun altı ölçülemez.

**Ayrım (önemli):** Bu görüntüler **fotoğraf değildir**. Işık tekdüze; bulanıklık, gürültü, pozlama farkı ve yansıma yok; kamera kusursuz bir yörüngede. Bu yüzden:

- Ayakkabılar galeride kendi kategorisinde ve kartlarında **"Sentetik görüntü (taranmış modelden render)"** etiketiyle durur.
- Sonuçları ABO ürünleriyle aynı tabloda karşılaştırmıyoruz. Gerçek fotoğrafta sonuç bundan kötü olabilir; buradaki değerler hattın **üst sınırını** gösterir.
- Kazancımız ise yalnızca burada mümkün olan bir ölçüm: gerçek geometri bilindiği için yüzeyin kaç milimetre saptığını söyleyebiliyoruz. ABO'da yalnızca kamera açılarını ölçebiliyoruz.

**Söylenecek:** "Ayakkabı fotoğrafımız yoktu. Taranmış gerçek ayakkabılardan görüntü ürettik ve bunu açıkça etiketledik. Karşılığında, ürettiğimiz yüzeyin gerçek ayakkabıdan ne kadar saptığını ölçebildik."
