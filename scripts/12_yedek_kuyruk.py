"""
AŞAMA 8c - Yedek adaylar (galeri ve ayakkabılardan sonra)
=========================================================

NE YAPAR?
    Galeri kuyruğu (09) ve ayakkabı kuyruğu (11) bittikten sonra, her durumda, outputs/galeri/
    yedek_adaylar.json'daki farklı ve dokulu kategorilerden altı adayı (hasır sepet, örgü sandalye,
    ahşap sandalye, rattan lamba, hasır tabure) kuyruğun sonuna ekler ve 09'u yeniden çalıştırır.
    09 kaldığı yerden sürdüğü için yalnızca yeni adaylar işlenir; kalite kapısı aynıdır.
    Tamamen elenen kategoriler bilgi olarak günlüğe yazılır. Saat SON_SAAT'ten sonra yeni iş başlatmaz.

Kullanım:
    python scripts/12_yedek_kuyruk.py --bekle
"""
import argparse
import datetime
import json
import pathlib
import subprocess
import sys
import time

KOK = pathlib.Path(__file__).resolve().parent.parent
GALERI = KOK / "outputs/galeri"
SON_SAAT = 20  # 20:00'den sonra yeni iş başlamaz (o saatte çalışanlar ayrıca durdurulur)
BITTI = ("gecti", "kaldi", "hata")


def oku(ad: str) -> dict:
    yol = GALERI / ad
    return json.loads(yol.read_text(encoding="utf-8")) if yol.exists() else {"urunler": {}}


def kuyruklar_bitti() -> bool:
    g, a = oku("durum.json")["urunler"], oku("ayakkabi_durum.json")["urunler"]
    gunluk = (GALERI / "uretim.log").read_text(encoding="utf-8") if (GALERI / "uretim.log").exists() else ""
    return (bool(g) and all(u["durum"] in BITTI for u in g.values())
            and "ayakkabı kuyruk bitti" in gunluk and all(u["durum"] in BITTI for u in a.values()))


def elenen_kategoriler() -> list[str]:
    kat: dict[str, list[str]] = {}
    for u in oku("durum.json")["urunler"].values():
        kat.setdefault(u.get("kategori", "?"), []).append(u["durum"])
    return sorted(k for k, d in kat.items() if d and "gecti" not in d)


def main() -> None:
    sys.stdout.reconfigure(encoding="utf-8")
    ap = argparse.ArgumentParser()
    ap.add_argument("--bekle", action="store_true", help="iki kuyruk da bitene kadar bekle")
    a = ap.parse_args()
    gunluk = open(GALERI / "uretim.log", "a", encoding="utf-8")

    def log(m: str) -> None:
        satir = f"[{datetime.datetime.now().isoformat(timespec='seconds')}] yedek {m}"
        print(satir, flush=True)
        gunluk.write(satir + "\n")
        gunluk.flush()

    if a.bekle and not kuyruklar_bitti():
        log("galeri ve ayakkabı kuyruklarının bitmesi bekleniyor")
        while not kuyruklar_bitti():
            time.sleep(60)
    elenen = ", ".join(elenen_kategoriler()) or "yok"
    if datetime.datetime.now().hour >= SON_SAAT:
        log(f"saat {SON_SAAT}:00'ı geçti, yedek adaylar başlatılmadı (tamamen elenen kategori: {elenen})")
        return
    adaylar = json.loads((GALERI / "adaylar.json").read_text(encoding="utf-8"))
    var = {x["spin_id"] for x in adaylar}
    yeni = [x for x in json.loads((GALERI / "yedek_adaylar.json").read_text(encoding="utf-8")) if x["spin_id"] not in var]
    if yeni:
        gecici = GALERI / "adaylar.tmp"
        gecici.write_text(json.dumps(adaylar + yeni, ensure_ascii=False, indent=1), encoding="utf-8")
        gecici.replace(GALERI / "adaylar.json")
    log(f"{len(yeni)} yedek aday kuyruğa eklendi (tamamen elenen kategori: {elenen}); galeri kuyruğu yeniden başlıyor")
    sonuc = subprocess.run([sys.executable, str(KOK / "scripts/09_galeri_uret.py")], cwd=KOK)
    log(f"yedek adaylar bitti (kod {sonuc.returncode})")


if __name__ == "__main__":
    main()
