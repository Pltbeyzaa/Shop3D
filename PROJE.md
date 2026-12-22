# Shop3D – Çoklu Görüntülerden 3B E-Ticaret Ürün Rekonstrüksiyonu

## 1. Projenin Tanımı

Shop3D, e-ticaret platformlarında satılan ürünlerin farklı açılardan çekilmiş birden fazla fotoğrafını kullanarak bu ürünlerin üç boyutlu (3B) nokta bulutlarını otomatik olarak oluşturan bir bilgisayarlı görü projesidir.

Projenin temel amacı, satıcıların bir ürüne ait farklı açılardan çekilmiş fotoğrafları sisteme yüklemesi ve sistemin bu fotoğrafları analiz ederek ürünün üç boyutlu bir temsilini oluşturmasıdır. Böylece müşteriler, e-ticaret sitelerinde yalnızca iki boyutlu fotoğrafları incelemek yerine ürünü farklı açılardan döndürerek ve inceleyerek daha gerçekçi bir alışveriş deneyimi yaşayabilecektir.

Projenin ilk aşamasında ayakkabı gibi geometrisi büyük ölçüde sabit olan ürünlere odaklanılacaktır. İlerleyen aşamalarda çanta, saat ve benzeri ürünlerin de sisteme dahil edilmesi değerlendirilebilir.

## 2. Projenin Çalışma Mantığı

Sistemin temel çalışma süreci aşağıdaki adımlardan oluşacaktır:

1. **Görsel Yükleme:** Kullanıcı, aynı ürüne ait farklı açılardan çekilmiş birden fazla fotoğrafı sisteme yükler.
2. **Görüntü Ön İşleme:** Yüklenen fotoğraflar boyutlandırılır, gerekli görüntü iyileştirme işlemleri uygulanır ve analiz için hazırlanır.
3. **Özellik Çıkarımı:** Fotoğraflardaki ayırt edici noktalar tespit edilir. Bu aşamada SIFT veya ORB gibi özellik çıkarım algoritmaları kullanılabilir.
4. **Özellik Eşleştirme:** Farklı fotoğraflarda bulunan ortak noktalar eşleştirilir. Böylece aynı fiziksel noktaların farklı görüntülerdeki konumları belirlenir.
5. **Kamera Konumlarının Tahmini:** Fotoğrafların birbirlerine göre kamera konumları ve yönelimleri hesaplanır.
6. **3B Nokta Bulutu Oluşturma:** Eşleştirilen noktalar ve kamera bilgileri kullanılarak üçgenleme (Triangulation) yöntemiyle ürünün üç boyutlu noktaları oluşturulur.
7. **Nokta Bulutu İyileştirme:** Hatalı noktalar temizlenir, gereksiz veriler ayıklanır ve elde edilen 3B yapı düzenlenir.
8. **3B Görselleştirme:** Oluşturulan nokta bulutu ekranda gösterilir. Kullanıcı modeli döndürebilir, yakınlaştırabilir ve farklı açılardan inceleyebilir.

## 3. Kullanılacak Teknolojiler

| Teknoloji | Kullanım Amacı |
|---|---|
| Python | Projenin ana programlama dili |
| OpenCV | Görüntü işleme, özellik çıkarımı ve görüntü eşleştirme |
| NumPy | Matematiksel işlemler ve matris hesaplamaları |
| SIFT / ORB | Görüntülerdeki ayırt edici özelliklerin tespit edilmesi |
| COLMAP | Structure from Motion (SfM), kamera konumlarının tahmini ve 3B nokta bulutu oluşturma |
| Open3D | 3B nokta bulutunun işlenmesi, temizlenmesi ve görselleştirilmesi |
| Streamlit | Kullanıcıların fotoğraf yükleyebileceği web arayüzü |
| Plotly | Etkileşimli 3B görselleştirme |
| SAM 2 (isteğe bağlı) | Ürünün arka plandan ayrıştırılması |
| DUSt3R (isteğe bağlı) | Derin öğrenme tabanlı 3B geometri ve kamera tahmini yaklaşımının incelenmesi |

İlk geliştirme aşamasında temel teknolojilere odaklanılacaktır. İsteğe bağlı teknolojiler, temel sistem çalışır hâle geldikten sonra değerlendirilecektir.

## 4. Kullanılacak Veri Setleri

Projede algoritmaların test edilmesi ve geliştirilmesi için aşağıdaki veri kaynaklarından yararlanılması planlanmaktadır:

**MVImgNet 2.0:** Farklı nesnelerin çeşitli açılardan çekilmiş görüntülerini içeren çoklu görüntü veri setidir. Projenin çoklu görüntülerden 3B yapı oluşturma aşamasında yararlanılacaktır. Ayakkabı gibi hedef ürün kategorilerinin veri setinde bulunup bulunmadığı ayrıca kontrol edilecektir.

GitHub: https://github.com/GAP-LAB-CUHK-SZ/MVImgNet

**ETH3D:** Çoklu görüntülerden 3B rekonstrüksiyon ve bilgisayarlı görü algoritmalarını test etmek için kullanılabilecek bir veri setidir. Daha çok sahne ve çevre görüntüleri içerdiğinden doğrudan ayakkabı veri seti olarak değerlendirilmemelidir.

Web sitesi: https://eth3d.ethz.ch/datasets

**Kendi Oluşturulacak Veri Seti:** Projenin e-ticaret senaryosunu göstermek amacıyla farklı ayakkabıların çeşitli açılardan fotoğrafları çekilecektir. Her ürün için mümkün olduğunca farklı açılardan ve benzer ışık koşullarında fotoğraflar alınacaktır.

## 5. Projenin Teknik Kapsamı

Bu proje, temel olarak klasik bilgisayarlı görü ve çoklu görüntü geometrisi yöntemlerine dayanmaktadır.

Özellikle aşağıdaki kavramlar üzerinde çalışılacaktır:

- Görüntü ön işleme
- Özellik çıkarımı (Feature Extraction)
- Özellik eşleştirme (Feature Matching)
- Kamera kalibrasyonu ve kamera pozisyonu tahmini
- Epipolar geometri
- Temel matris (Fundamental Matrix)
- Essential Matrix
- Structure from Motion (SfM)
- Üçgenleme (Triangulation)
- 3B nokta bulutu (Point Cloud)
- Aykırı noktaların temizlenmesi
- 3B görselleştirme

Bu kavramlar projenin akademik ve teknik temelini oluşturacaktır. Her aşama geliştirme sırasında anlaşılacak, uygulanacak ve test edilecektir.

## 6. Projenin Kullanıcı Arayüzü

Projenin kullanıcı arayüzü Streamlit kullanılarak geliştirilecektir.

Arayüzde aşağıdaki özelliklerin bulunması hedeflenmektedir:

- Kullanıcının birden fazla ürün fotoğrafı yükleyebilmesi.
- Yüklenen fotoğrafların ön izlemesinin gösterilmesi.
- 3B model oluşturma işleminin başlatılması.
- İşlem aşamalarının ve durumunun gösterilmesi.
- Oluşturulan 3B nokta bulutunun ekranda görüntülenmesi.
- Kullanıcının modeli döndürebilmesi ve yakınlaştırabilmesi.
- Oluşturulan modelin mümkünse dışa aktarılabilmesi.

## 7. Projenin Geliştirme Aşamaları

Proje aşağıdaki aşamalar takip edilerek geliştirilecektir:

**Aşama 1 – Geliştirme Ortamının Hazırlanması**
- Python ortamının oluşturulması.
- Gerekli kütüphanelerin kurulması.
- COLMAP ve Open3D kurulumlarının yapılması.
- Proje klasör yapısının oluşturulması.

**Aşama 2 – Görüntü İşleme**
- Görüntülerin sisteme alınması.
- Ön işleme işlemlerinin uygulanması.
- SIFT ve ORB algoritmalarının incelenmesi.
- Özellik çıkarımı ve eşleştirme işlemlerinin uygulanması.

**Aşama 3 – 3B Rekonstrüksiyon**
- COLMAP kullanılarak kamera konumlarının hesaplanması.
- Görüntüler arasındaki geometrik ilişkilerin kurulması.
- 3B nokta bulutunun oluşturulması.

**Aşama 4 – Nokta Bulutunun İyileştirilmesi**
- Gürültülü noktaların temizlenmesi.
- Gereksiz noktaların ayıklanması.
- Nokta bulutunun Open3D ile düzenlenmesi.

**Aşama 5 – Web Arayüzünün Geliştirilmesi**
- Streamlit arayüzünün oluşturulması.
- Fotoğraf yükleme özelliğinin eklenmesi.
- Rekonstrüksiyon işleminin arayüze bağlanması.
- 3B modelin etkileşimli olarak gösterilmesi.

**Aşama 6 – Test ve Değerlendirme**
- Farklı ürünler üzerinde test yapılması.
- Farklı sayıda fotoğraf kullanılarak sonuçların karşılaştırılması.
- SIFT ve ORB gibi yöntemlerin sonuçlarının değerlendirilmesi.
- Sistemin başarısının ve sınırlılıklarının incelenmesi.

## 8. Projenin Başarı Kriterleri

Projenin başarılı sayılabilmesi için:

- Bir ürüne ait birden fazla fotoğrafın sisteme yüklenebilmesi,
- Görüntüler arasındaki ortak özelliklerin tespit edilebilmesi,
- Kamera konumlarının tahmin edilebilmesi,
- Fotoğraflardan anlamlı bir 3B nokta bulutunun oluşturulabilmesi,
- Oluşturulan nokta bulutunun etkileşimli şekilde görüntülenebilmesi,
- Sistemin farklı ürünler üzerinde test edilebilmesi hedeflenmektedir.

Burada önemli bir ayrım bulunmaktadır: Projenin ilk hedefi tam dokulu, gerçekçi ve kapalı bir 3B model oluşturmak değil; fotoğraflardan ürünün 3B nokta bulutunu elde etmek ve bunu etkileşimli olarak sunmaktır. İlerleyen aşamalarda ağ modeli (mesh) oluşturma ve doku kaplama (texture mapping) özellikleri eklenebilir.

## 9. Projenin Geliştirilmesinde Senden Beklentim

Bu projeyi birlikte, sıfırdan ve aşama aşama geliştirmek istiyorum. Ben yazılım mühendisliği öğrencisiyim ve bilgisayarlı görü alanında kendimi geliştirmeyi hedefliyorum. Bu nedenle yalnızca çalışan kodlar vermek yerine, kodların nasıl çalıştığını ve neden kullanıldığını da açıklamanı istiyorum.

Çalışma sürecinde aşağıdaki kurallara uymanı istiyorum:

1. Projeyi tek seferde tamamlamaya çalışma. Küçük ve kontrol edilebilir aşamalara böl.
2. Her aşamada öncelikle ne yapacağımızı, neden yapacağımızı ve hangi teknolojiyi kullanacağımızı açıkla.
3. Kodları eksiksiz, çalıştırılabilir ve dosya adları belirtilmiş şekilde ver.
4. Kodların hangi dosyaya ekleneceğini ve hangi klasörde bulunacağını açıkça belirt.
5. Her aşamanın sonunda nasıl test edeceğimi anlat.
6. Bir hata oluştuğunda doğrudan başka bir yönteme geçmek yerine hatanın nedenini bulmama yardımcı ol.
7. Gereksiz karmaşıklıktan kaçın. Önce çalışan bir temel sistem oluştur, ardından geliştirmeler yap.
8. Kullanılan bilgisayarlı görü algoritmalarının mantığını, mümkünse küçük örneklerle ve matematiksel temelleriyle açıkla.
9. Projenin akademik niteliğini koru. Hazır bir kütüphaneyi kullanırken arka planda hangi işlemlerin gerçekleştiğini de anlamamı sağla.
10. Bir aşama tamamlanmadan sonraki aşamaya geçme. Önce benden test sonucunu veya onayımı bekle.

## 10. İlk Olarak Yapılmasını İstediğim Şey

Öncelikle projeyi genel olarak değerlendirmeni istiyorum.

- Projenin teknik açıdan gerçekleştirilebilirliğini değerlendir.
- Belirlediğimiz teknolojilerin birbiriyle uyumlu olup olmadığını incele.
- Gereksiz veya ilk aşamada kullanmamamız gereken teknolojileri belirt.
- En basit ve doğru geliştirme yolunu belirle.
- Gerekli yazılımları, kütüphaneleri ve kurulumları sıralayarak başlangıç planını oluştur.

Ardından **Aşama 1'den başlayarak** benimle birlikte projeyi geliştirmeye başla.

Unutma: Amacımız yalnızca bir demo ortaya çıkarmak değil; çalışma mantığını anlayabildiğim, test edebildiğim, akademik olarak açıklayabildiğim ve sunabileceğim gerçek bir yazılım projesi geliştirmek.

## 11. Kapsam Güncellemesi

Bu bölüm sonradan eklenmiştir; yukarıdaki özgün metin değiştirilmemiştir.

**Hedef nokta bulutundan dokulu modele genişletildi.** İlk hedef (bölüm 8), fotoğraflardan seyrek bir 3B nokta bulutu elde etmekti ve bu hedefe ulaşıldı. Ancak seyrek bulut bir alıcıya ürünü göstermek için yetersizdir: yalnızca ayırt edici noktaları içerir, yüzey ve renk boşluklarla doludur. Bu nedenle hedef, döndürülebilir, gerçek renkli ve yüzeyli bir **dokulu 3B model (GLB)** olarak genişletildi. Nokta bulutu ve kameralar arayüzde "Teknik görünüm" sekmesinde kaldı.

**OpenMVS eklendi.** Kamera konumları hâlâ COLMAP ile (SfM) bulunur. Bunun üstüne klasik MVS hattı eklendi: yoğun nokta bulutu (PatchMatch), yüzey (Delaunay + graph cut) ve doku kaplama. COLMAP'in kendi yoğun MVS'i CUDA'lı bir NVIDIA ekran kartı ister; geliştirme bilgisayarında böyle bir kart yoktur. OpenMVS'in hazır Windows sürümü ise CPU'da çalışır ve dokulu GLB üretebilir. Ürün başına MVS süresi 2,5–6 dakikadır.

**SAM 2 kullanılmadı.** Teknolojiler tablosunda isteğe bağlıydı. Kullanılan ABO görüntüleri beyaz zeminlidir; ürün maskesi beyaz zeminin kenardan doldurulmasıyla (ya da varsa alfa kanalıyla) güvenilir biçimde çıkarılabildi. SAM 2 ek bir derin öğrenme modeli, kurulum ve hesaplama yükü getirecekti. Karmaşık zeminli kendi fotoğraflarımızda gerekli olacağından "Gelecek çalışmalar" arasında bırakıldı.

**DUSt3R kullanılmadı.** Bu da isteğe bağlıydı. Projenin amacı SfM'in adımlarını (özellik, eşleştirme, epipolar geometri, üçgenleme, bundle adjustment) açıklayabilmek olduğundan klasik hat seçildi. DUSt3R pratikte GPU ister ve zaman çizelgesine sığmazdı. Dokusuz ürünlerde (ör. siyah çanta) klasik hattın başarısız olduğu görüldüğü için gelecekte denenmeye değer.

**Ayakkabı yerine ABO ürünleriyle test edildi.** Hedef kategori ayakkabıydı ve kendi fotoğraflarımızın çekilmesi planlanmıştı (bölüm 4). Bunun yerine Amazon Berkeley Objects (ABO) veri seti kullanıldı:

- ABO gerçek Amazon ürünlerinden oluşur, yani doğrudan e-ticaret senaryosudur. Ürün başına 5° aralıklı 72 kare vardır; bilinen dönüş açıları kameraların **doğruluğunu** ölçmeyi sağladı (geri izdüşüm hatası tek başına yanıltıcı çıktı).
- ABO'nun 360° görüntülü 8209 ürünü arasında ayakkabı yoktur. Bu yüzden benzer özellikte (küçük, sabit geometrili) ürünler seçildi: üç dokulu saksı, bir laptop çantası ve beyaz bir vazo.
- MVImgNet erişim formu gerektirdiği ve çok büyük olduğu, ETH3D ise ürün değil sahne içerdiği için kullanılmadı.
- Kendi fotoğraflarımızla (zeminli, maskesiz) deneme yapılmadı. Sistem **ayakkabı üzerinde test edilmedi**; bu bir sınırlılık olarak raporlanmıştır.
