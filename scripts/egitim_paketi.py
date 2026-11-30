"""Colab'e yuklenecek egitim paketini (egitim_paketi.zip) olusturur.

Kullanim: uv run python scripts/egitim_paketi.py
"""
from __future__ import annotations

import sys
import zipfile
from pathlib import Path

KOK = Path(__file__).resolve().parents[1]
DOSYALAR = [
    "scripts/egit_colab.py",
    "src/econllm/__init__.py",
    "src/econllm/model/__init__.py",
    "src/econllm/model/sohbet_sablonu.py",
    "finetune/ayarlar.json",
    "finetune/araclar.json",
    "finetune/train.jsonl",
    "finetune/valid.jsonl",
]


def main() -> int:
    eksik = [d for d in DOSYALAR if not (KOK / d).exists()]
    if eksik:
        print(f"HATA: su dosyalar yok: {eksik}. Once 'scripts/egitim_verisi_uret.py' calistirilmali.", file=sys.stderr)
        return 1
    hedef = KOK / "egitim_paketi.zip"
    with zipfile.ZipFile(hedef, "w", zipfile.ZIP_DEFLATED) as paket:
        for dosya in DOSYALAR:
            paket.write(KOK / dosya, dosya)
    print(f"{hedef} hazir ({hedef.stat().st_size / 1024**2:.1f} MB).")
    return 0


if __name__ == "__main__":
    sys.exit(main())
