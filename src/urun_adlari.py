"""
Galeri kartları için kısa Türkçe ürün adları
============================================

ABO'daki özgün adlar uzun ve İngilizce (ör. "Amazon Brand – Rivet Terrazzo Planter with Wood
Stand, 16.5"H, Pink"). Kartlarda 2–3 kelimelik Türkçe ad gösterilir; özgün ad model sayfasında
küçük yazıyla durur. Anahtar, model dosya kökünün ikinci parçasıdır: planter_cc4b362e_36 ->
cc4b362e, shoe_cascadia8_36 -> cascadia8. Listede olmayan model özgün adıyla görünür.
"""

KISA_AD = {
    # saksı
    "cc4b362e": "Terrazzo saksı",
    "fb7790b9": "Beton saksı",
    "3797386a": "Geometrik seramik saksı",
    "24b2848a": "Lacivert kabartmalı saksı",
    "45f8623c": "Desenli taş saksı",
    # vazo
    "c07a3bcf": "Beyaz vazo",
    "50ac927c": "Hasır desenli vazo",
    "9ea6fe23": "Gri çizgili vazo",
    "7da853a8": "Desenli vazo seti",
    "984f2b39": "Seramik vazo",
    # yastık ve minder
    "13a8a19a": "Kırmızı çizgili yastık",
    "38da7b04": "Kırmızı-gri yastık",
    "0bc58ce2": "Çiçekli bahçe minderi",
    "08a4bdeb": "Çiçekli oturma minderi",
    "258e9cca": "Gri desenli yastık",
    "0625b123": "Çizgili keten yastık",
    # puf
    "11da3341": "Yuvarlak gri puf",
    "082d09e8": "Bej kumaş puf",
    "32dec77f": "Tüvit saklamalı puf",
    "1a52d3ff": "Yazı desenli puf",
    "0650cd1b": "Lacivert desenli puf",
    # lamba
    "32407f1d": "Turkuaz seramik lamba",
    "2ce48956": "Geometrik desenli lamba",
    "43b343f1": "Lacivert seramik lamba",
    "03bad7dd": "Yeşil seramik lamba",
    "43117345": "Ahşap gövdeli lamba",
    # şifonyer
    "6016cb0c": "Geniş ahşap şifonyer",
    "188ab123": "Ahşap şifonyer",
    "1418df52": "Eskitme meşe şifonyer",
    # oturma
    "03593e2d": "Gri kumaş sandalye",
    "2d7e021b": "Ahşap bar taburesi",
    "1e32e54f": "Gri bar taburesi",
    # yedek adaylar (bir kategori tamamen elenirse; scripts/12_yedek_kuyruk.py)
    "b4ab2408": "Hasır sepet seti",
    "efb12a18": "Örgü desenli sepet seti",
    "37465395": "Hasır oturaklı tabure",
    "952a6aff": "Örgü oturaklı sandalye",
    "638dc61b": "Ahşap sandalye",
    "c0caa9e6": "Rattan lamba",
    # ayakkabı (GSO, sentetik görüntü)
    "cascadia8": "Mavi koşu ayakkabısı",
    "ghost6": "Pembe koşu ayakkabısı",
    "billfish": "Deri kayık ayakkabısı",
    "navajo": "Altın sandalet",
    "newmarket": "Kırmızı bot",
    "hikerfish": "Leopar desenli bot",
}


def kisa_ad(kimlik: str, yedek: str) -> str:
    """kimlik: model dosya kökü (ör. planter_cc4b362e_36, storage_box_1418df52_36). Haritada yoksa yedek döner.
    Ürün kodu sondan ikinci parçadır; tür adı birden çok kelime olabilir (storage_box, stool_seating)."""
    parca = kimlik.split("_")
    return KISA_AD.get(parca[-2], yedek) if len(parca) >= 3 else yedek
