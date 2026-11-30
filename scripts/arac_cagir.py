"""Tek bir araci elle calistirir (model olmadan).

Kullanim:
  uv run python scripts/arac_cagir.py rank_sector_relative_strength '{"sector": "perakende"}'
"""
from __future__ import annotations

import json
import sys

import _ortam  # noqa: F401
from econllm.araclar.kutu import AracKutusu


def main() -> int:
    if len(sys.argv) < 2:
        print("Araclar:", ", ".join(AracKutusu().adlar))
        return 0
    parametreler = json.loads(sys.argv[2]) if len(sys.argv) > 2 else {}
    sonuc = AracKutusu().cagir(sys.argv[1], parametreler)
    print(json.dumps(sonuc, ensure_ascii=False))
    return 1 if sonuc.get("hata") else 0


if __name__ == "__main__":
    sys.exit(main())
