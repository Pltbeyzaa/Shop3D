# Yapılacaklar

1. ~~Temizlik neden noktaların %72'sini siliyor?~~ **Çözüldü.** Yarıçap artık 0,04 x köşegen, en az 3 komşu: terrazzo 8540 → 8488 → 8408, beton saksı 4935 → 4901 → 4770. Değerlendirme tablosundaki `temiz_nokta` sütunu eski ayarla hesaplandı.
2. ~~Tek iş parçacıklı mapping denemesi.~~ **Yapıldı, ayar benimsenmedi.** Terrazzo 18'de üç çalıştırma da farklı ve yanlış çıktı (43–47°). Ayrıntı: SUNUM_NOTLARI 13.6.
3. ~~ORB hattında OpenCV hatası.~~ **Çözüldü.** Neden: RANSAC'ın yalnızca hareketsiz eşleşmelerden örnek seçmesi. Program artık çökmüyor, ama taş saksı / ORB / 72 modeli hâlâ yanlış (34,8°). Ayrıntı: SUNUM_NOTLARI 13.7.

4. ~~Dokulu 3B model (OpenMVS).~~ **Yapıldı.** Ayrıntı: SUNUM_NOTLARI 15–18.
5. Gerçek ürün fotoğrafıyla (zeminli, maskesiz) deneme yapılmadı.

Değerlendirme tamamlandı (60/60); yeniden çalıştırmaya gerek yok.
