"""Tum veriyi indirip data/ altina sabitler.

Kullanim:
  uv run python scripts/veri_indir.py            # hepsi
  uv run python scripts/veri_indir.py bilanco    # yalniz KAP + bilanco (kaldigi yerden devam eder)
"""
from __future__ import annotations

import sys

import _ortam  # noqa: F401  (src/ yolunu ekler)
from econllm.ayarlar import VERI_DIZINI, evren_yukle
from econllm.veri.dondurucu import VeriDondurucu

ADIMLAR = ("fiyat", "bilanco", "makro")


def main() -> int:
    secilen = [a for a in sys.argv[1:] if a in ADIMLAR] or list(ADIMLAR)
    dondurucu = VeriDondurucu(evren_yukle(), VERI_DIZINI)
    if "fiyat" in secilen:
        print("Fiyatlar indiriliyor...")
        dondurucu.fiyatlar()
    if "bilanco" in secilen:
        print("KAP tarihleri ve bilancolar indiriliyor...")
        dondurucu.kap_ve_bilanco()
    if "makro" in secilen:
        print("Makro seriler indiriliyor...")
        dondurucu.makro()
    dondurucu.manifest_yaz()
    print(f"\n{len(dondurucu.kayitlar)} dosya kayitli, {len(dondurucu.hatalar)} hata.")
    for hata in dondurucu.hatalar:
        print(f"  - {hata['adim']}: {hata['mesaj']}")
    return 1 if dondurucu.hatalar else 0


if __name__ == "__main__":
    sys.exit(main())
