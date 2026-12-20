"""
AŞAMA 1 - Ortam kontrolü
========================
Projenin kullandığı tüm kütüphaneleri içe aktarır ve sürümlerini yazdırır. Amaç,
kurulum sorunlarını (ör. Open3D'nin Python sürümüyle uyumsuzluğu) rekonstrüksiyon
sırasında değil, en başta görmektir. Bir kütüphane eksikse çıkış kodu 1 olur.

Kullanım: python scripts/01_check_env.py
"""
import importlib
import importlib.metadata as md
import platform
import sys

# (içe aktarma adı, pip paket adı)
PAKETLER = [("numpy", "numpy"), ("cv2", "opencv-python"), ("scipy", "scipy"), ("PIL", "pillow"),
            ("matplotlib", "matplotlib"), ("pandas", "pandas"), ("tabulate", "tabulate"),
            ("plotly", "plotly"), ("streamlit", "streamlit"), ("open3d", "open3d"),
            ("pycolmap", "pycolmap")]


def main() -> int:
    sys.stdout.reconfigure(encoding="utf-8")
    print(f"Python {platform.python_version()} | {platform.system()} {platform.machine()}")
    if sys.version_info[:2] not in ((3, 10), (3, 11)):
        print("UYARI: Bu proje Python 3.10 / 3.11 ile test edilmiştir.")
    hatali = 0
    for modul, paket in PAKETLER:
        try:
            importlib.import_module(modul)
            print(f"  [TAMAM] {paket:<16}{md.version(paket)}")
        except Exception as hata:  # ImportError dışında DLL hataları da görülebilir
            hatali += 1
            print(f"  [HATA ] {paket:<16}{type(hata).__name__}: {hata}")
    print("Ortam hazır." if not hatali else f"{hatali} paket yüklenemedi.")
    return 1 if hatali else 0


if __name__ == "__main__":
    sys.exit(main())
