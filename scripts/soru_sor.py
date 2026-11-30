"""Tek bir soruyu yerel modelle uctan uca calistirir ve iz kaydini yazar.

Kullanim:
  uv run python scripts/soru_sor.py "THYAO'da ... oruntusu var mi?"
  uv run python scripts/soru_sor.py --model econllm "..."      # ince ayarli model
  uv run python scripts/soru_sor.py --incele "..."             # sonda insan incelemesi sorar
"""
from __future__ import annotations

import argparse
import sys

import _ortam  # noqa: F401
from econllm.araclar.kutu import AracKutusu
from econllm.harness.iz import EpizodikBellek
from econllm.mcp_sunucu.istemci import McpAracKutusu
from econllm.harness.orkestrator import Orkestrator, inceleme_bekliyor
from econllm.hatalar import EconHata
from econllm.model.istemci import ModelAyarlari
from econllm.model.llamacpp import model_olustur


def insan_incelemesi(iz: dict) -> dict:
    print("\n--- INSAN INCELEMESI ---")
    karar = input("Karar (KABUL / DEGISTIR / RED): ").strip().upper() or "BEKLIYOR"
    gerekce = input("Gerekce: ").strip() or None
    return {"karar": karar, "gerekce": gerekce, "inceleyen": "kullanici"}


def main() -> int:
    ayrac = argparse.ArgumentParser(description="Yerel modelle tek soru calistir.")
    ayrac.add_argument("soru")
    ayrac.add_argument("--model", default="econllm", help="'econllm' (ince ayarli), 'temel' ya da bir Ollama etiketi")
    ayrac.add_argument("--seed", type=int, default=ModelAyarlari().seed)
    ayrac.add_argument("--incele", action="store_true", help="Sonda insan incelemesi sor")
    ayrac.add_argument("--dogrudan", action="store_true", help="Araclari MCP yerine surec icinden cagir")
    secenek = ayrac.parse_args()
    kutu = None
    try:
        model = model_olustur(secenek.model, secenek.seed)
        kutu = AracKutusu() if secenek.dogrudan else McpAracKutusu()
        orkestrator = Orkestrator(model=model, kutu=kutu, inceleyen=insan_incelemesi if secenek.incele else inceleme_bekliyor,
                                  bellek=EpizodikBellek(), ceviri_acik=True)
        iz = orkestrator.calistir(secenek.soru)
    except EconHata as hata:
        print(f"HATA [{hata.kategori}]: {hata.mesaj}", file=sys.stderr)
        return 1
    finally:
        if isinstance(kutu, McpAracKutusu):
            kutu.kapat()
    print("\nARAC CAGRILARI:")
    for c in iz["arac_cagrilari"]:
        durum = "HATA" if c["cikti"].get("hata") else "tamam"
        print(f"  {c['no']}. [{c['durum']}] {c['arac']}({c['parametreler']}) -> {durum}")
    print("\n" + iz["nihai_yanit"]["metin"])
    sure = sum(c["sure_sn"] for c in iz["llm_cagrilari"])
    print(f"\n(model suresi {sure:.1f} sn, {len(iz['llm_cagrilari'])} model cagrisi, kural ihlali {len(iz['kural_ihlalleri'])}; iz: {iz['iz_dosyasi']})")
    return 0


if __name__ == "__main__":
    sys.exit(main())
