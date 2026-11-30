"""Sunum arayuzunu baslatir: gecmis soru-cevap kayitlarini gosterir, yeni soruyu canli calistirir.

Arayuz yalniz bu bilgisayardan (127.0.0.1) acilir ve internet gerektirmez. Yeni sorular 'scripts/soru_sor.py' ile
ayni model ve ayni kontrol sisteminden gecer; kayitlari traces/canli/ altina yazilir.

Kullanim:
  uv run python scripts/arayuz.py
  uv run python scripts/arayuz.py --port 8765 --tarayici-acma
"""
from __future__ import annotations

import argparse
import sys
import webbrowser

import _ortam  # noqa: F401
from econllm.arayuz.sunucu import sunucu_olustur


def main() -> int:
    ayrac = argparse.ArgumentParser(description="Yerel sunum arayuzunu baslat.")
    ayrac.add_argument("--port", type=int, default=8765)
    ayrac.add_argument("--model", default="econllm", help="'econllm' (ince ayarli) ya da 'temel'")
    ayrac.add_argument("--tarayici-acma", action="store_true", help="Tarayiciyi kendiliginden acma")
    secenek = ayrac.parse_args()
    try:
        sunucu = sunucu_olustur(secenek.port, secenek.model)
    except OSError as hata:
        print(f"HATA: {secenek.port} numarali kapi acilamadi ({hata}). Baska bir kapi icin: --port 8766", file=sys.stderr)
        return 1
    adres = f"http://127.0.0.1:{secenek.port}"
    print(f"Interface ready: {adres}  (press Ctrl+C to stop)")
    if not secenek.tarayici_acma:
        webbrowser.open(adres)
    try:
        sunucu.serve_forever()
    except KeyboardInterrupt:
        print("\nArayuz kapatildi.")
    finally:
        sunucu.server_close()
    return 0


if __name__ == "__main__":
    sys.exit(main())
