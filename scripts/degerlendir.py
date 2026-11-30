"""Bir modeli sinama sorularinda degerlendirir (temel model / ince ayarli model karsilastirmasi icin).

Kullanim:
  uv run python scripts/degerlendir.py --model qwen3:4b-instruct --etiket temel
  uv run python scripts/degerlendir.py --model econllm --etiket ince_ayarli
  ... --sinir 6   # hizli deneme
Kaldigi yerden devam eder: ayni etiketle yeniden calistirilirsa bitmis sorulari atlar.
"""
from __future__ import annotations

import argparse
import json
import sys
from collections import defaultdict

import _ortam  # noqa: F401
from econllm.ayarlar import IZ_DIZINI, KOK
from econllm.egitim.degerlendirme import Degerlendirici, ozetle, sinama_gorevleri
from econllm.hatalar import EconHata
from econllm.model.llamacpp import model_olustur


def main() -> int:
    ayrac = argparse.ArgumentParser()
    ayrac.add_argument("--model", required=True)
    ayrac.add_argument("--etiket", required=True)
    ayrac.add_argument("--sinir", type=int, default=0, help="Senaryo basina en cok bu kadar soru")
    secenek = ayrac.parse_args()
    cikti = KOK / "reports" / f"degerlendirme_{secenek.etiket}.json"
    cikti.parent.mkdir(exist_ok=True)
    onceki = json.loads(cikti.read_text(encoding="utf-8"))["sorular"] if cikti.exists() else []
    bitmis = {s["soru"] for s in onceki}
    try:
        model = model_olustur(secenek.model)
        kimlik = model.kimlik()
    except EconHata as hata:
        print(f"HATA [{hata.kategori}]: {hata.mesaj}", file=sys.stderr)
        return 1
    degerlendirici = Degerlendirici(model, IZ_DIZINI / "degerlendirme" / secenek.etiket)
    satirlar = list(onceki)
    sayac: dict[str, int] = defaultdict(int)
    for senaryo, gorev in sinama_gorevleri(degerlendirici.kutu):
        sayac[senaryo] += 1
        if (secenek.sinir and sayac[senaryo] > secenek.sinir) or gorev.soru in bitmis:
            continue
        try:
            satir = degerlendirici.soru(senaryo, gorev)
        except EconHata as hata:
            print(f"  HATA [{hata.kategori}] {senaryo}: {hata.mesaj}", file=sys.stderr, flush=True)
            return 1
        satirlar.append(satir)
        print(f"  {senaryo:9s} arac_dogru={satir['arac_secimi_tam_dogru']!s:5} param_dogru={satir['parametreler_tam_dogru']!s:5} "
              f"denetim={satir['ilk_denemede_denetimden_gecti']!s:5} eylem={satir['eylem']} ({satir['model_suresi_sn']} sn)", flush=True)
        senaryo_bazli = {ad: ozetle([s for s in satirlar if s["senaryo"] == ad]) for ad in sorted({s["senaryo"] for s in satirlar})}
        cikti.write_text(json.dumps({"model": kimlik, "etiket": secenek.etiket, "secenekler": model.ayarlar.secenekler(),
                                     "ozet": ozetle(satirlar), "senaryo_bazli": senaryo_bazli, "sorular": satirlar},
                                    ensure_ascii=False, indent=1), encoding="utf-8")
    print(json.dumps(ozetle(satirlar), ensure_ascii=False, indent=1))
    return 0


if __name__ == "__main__":
    sys.exit(main())
