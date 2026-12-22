"""
AŞAMA 6c - Rekonstrüksiyonu diske kaydetme ve geri yükleme
===========================================================

NE YAPAR?
    Nokta bulutunu, renkleri, kamera pozlarını ve ölçümleri tek bir .npz dosyasında saklar.

NEDEN?
    PLY yalnızca noktaları tutar; kameraları göstermek için pozlar da gerekir. Ayrıca SfM sonucu
    çalıştırmadan çalıştırmaya değişebildiğinden, sunumda doğruluğu ölçülmüş bir model canlı
    hesaplama yapılmadan açılabilir (bkz. docs/SUNUM_NOTLARI.md, bölüm 13.6).
"""
from __future__ import annotations

import json
from pathlib import Path

import numpy as np

from .geometry import Rekonstruksiyon


def kaydet(yol: str | Path, rec: Rekonstruksiyon, baslik: str, aci_hatasi: float, ek: dict | None = None) -> Path:
    """ek: bilgiye eklenecek alanlar (ör. kategori, spin_id)."""
    yol = Path(yol)
    yol.parent.mkdir(parents=True, exist_ok=True)
    bilgi = {"baslik": baslik, "aci_hatasi": aci_hatasi, "adlar": list(rec.pozlar), "n_goruntu": rec.n_goruntu,
             "hata_px": rec.hata_px, "f_px": rec.f_px, "yontem": rec.yontem, "sureler": rec.sureler,
             **(ek or {})}
    np.savez_compressed(yol, noktalar=rec.noktalar, renkler=rec.renkler,
                        R=np.array([R for R, _ in rec.pozlar.values()]),
                        t=np.array([t for _, t in rec.pozlar.values()]),
                        bilgi=json.dumps(bilgi, ensure_ascii=False))
    return yol


def yukle(yol: str | Path) -> tuple[Rekonstruksiyon, dict]:
    """(rekonstrüksiyon, bilgi) döndürür. allow_pickle kapalıdır: dosya kod çalıştıramaz."""
    with np.load(yol, allow_pickle=False) as d:
        b = json.loads(str(d["bilgi"]))
        pozlar = {ad: (R, t) for ad, R, t in zip(b["adlar"], d["R"], d["t"])}
        rec = Rekonstruksiyon(d["noktalar"], d["renkler"], pozlar, b["n_goruntu"], b["hata_px"],
                              b["f_px"], b["yontem"], b["sureler"])
    return rec, b
