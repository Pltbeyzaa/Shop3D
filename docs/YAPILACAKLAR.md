# Yapılacaklar

1. ~~Temizlik neden noktaların %72'sini siliyor?~~ **Çözüldü.** Yarıçap artık 0,04 x köşegen, en az 3 komşu: terrazzo 8540 → 8488 → 8408, beton saksı 4935 → 4901 → 4770. Değerlendirme tablosundaki `temiz_nokta` sütunu eski ayarla hesaplandı.
2. **Tek iş parçacıklı mapping denemesi** (en çok 20 dakika): tohum sabit, mapper tek iş parçacığı, özellik çıkarımı çok iş parçacıklı; aynı girdi 3 kez. Sonuçlar aynıysa arayüzde kullan, değilse SUNUM_NOTLARI'na "SfM'in RANSAC ve çok iş parçacıklı çalışmaya bağlı deterministik olmama durumu" olarak yaz. Değerlendirmeyi yeniden çalıştırma.
3. **ORB hattında OpenCV hatası:** Taş saksı, 72 görüntüde `cv2.error` (mathfuncs.cpp, polinom çözücü) ile durdu. Hangi çağrıdan geldiği araştırılmadı. Arayüz artık hatayı yakalayıp anlaşılır bir mesaj gösteriyor; hatanın kendisi duruyor.

Değerlendirme tamamlandı (60/60); yeniden çalıştırmaya gerek yok.
