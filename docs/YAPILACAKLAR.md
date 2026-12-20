# Yapılacaklar

1. **Temizlik neden noktaların %72'sini siliyor?** (terrazzo, 36 görüntü)
   - Kayıtlı ölçüm: 8540 → 8488 (istatistiksel) → 2423 (**yarıçap filtresi**).
   - DBSCAN bu ölçümde kapalıydı, yani kaybın nedeni o değil. DBSCAN ayakları ayrı küme sayıp ayrıca silebilir; bu da ayrı olarak denenmeli.
   - İlk bakılacak yer: `pointcloud.temizle` yarıçapı ortanca en yakın komşu uzaklığından hesaplıyor. COLMAP bulutunda birbirine çok yakın ikiz noktalar varsa bu uzaklık, dolayısıyla yarıçap çok küçük kalır (hipotez, sınanmadı).
2. **Tek iş parçacıklı mapping denemesi** (en çok 20 dakika): tohum sabit, mapper tek iş parçacığı, özellik çıkarımı çok iş parçacıklı; aynı girdi 3 kez. Sonuçlar aynıysa arayüzde kullan, değilse SUNUM_NOTLARI'na "SfM'in RANSAC ve çok iş parçacıklı çalışmaya bağlı deterministik olmama durumu" olarak yaz. Değerlendirmeyi yeniden çalıştırma.
3. **ORB hattında OpenCV hatası:** Taş saksı, 72 görüntüde `cv2.error` (mathfuncs.cpp, polinom çözücü) ile durdu. Hangi çağrıdan geldiği araştırılmadı. Arayüz `cv2.error`'ı yakalamıyor; olursa kullanıcı ham hata metni görür.

Değerlendirme tamamlandı (60/60); yeniden çalıştırmaya gerek yok.
