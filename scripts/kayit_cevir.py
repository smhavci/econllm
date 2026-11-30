"""Ceviri adimindan once kaydedilmis analizlerin Ingilizce cevirisini uretir; iz kayitlarina dokunmaz.

Kullanim:
  uv run python scripts/kayit_cevir.py                      # arayuzde listelenen butun kayitlar
  uv run python scripts/kayit_cevir.py --grup test sinama   # yalniz bu gruplar (arayuzdeki grup anahtarlari)

Her kayit icin ayni yerel model, kayitli (denetimden gecmis) Turkce aciklamayi cevirir; sonuc traces/ceviriler/
altina ayri bir dosya olarak yazilir. Cevirisi olan kayit atlanir, bu yuzden betik yarida kesilip yeniden baslatilabilir.
"""
from __future__ import annotations

import argparse
import sys
from typing import Any

import _ortam  # noqa: F401
from econllm.arayuz.kayitlar import KayitDeposu
from econllm.harness.ceviri import AciklamaCevirmeni
from econllm.harness.iz import simdi
from econllm.hatalar import EconHata
from econllm.model.llamacpp import model_olustur


class CagriToplayici:
    """Cevirmenin model cagrilarini iz kaydi yerine bir listede toplar (ceviri dosyasina yazilmak uzere)."""

    def __init__(self) -> None:
        self.cagrilar: list[dict[str, Any]] = []

    def llm(self, asama: str, mesajlar: list[dict[str, Any]], araclar: list[str], yanit: Any) -> None:
        self.cagrilar.append({"asama": asama, "zaman": simdi(), "sure_sn": yanit.sure_sn, "ham_cikti": yanit.icerik,
                              "istem_token": yanit.istem_token, "cikti_token": yanit.cikti_token})


def main() -> int:
    ayrac = argparse.ArgumentParser()
    ayrac.add_argument("--model", default="econllm")
    ayrac.add_argument("--grup", nargs="*", default=None, help="Yalniz bu grup anahtarlari (or. senaryo_tr test sinama canli)")
    secenek = ayrac.parse_args()
    depo = KayitDeposu()
    ozetler = [o for o in depo.liste()["kayitlar"] if secenek.grup is None or o["grup"] in secenek.grup]
    try:
        cevirmen = AciklamaCevirmeni(model_olustur(secenek.model))
        yapilan = uyusan = 0
        for sira, ozet in enumerate(ozetler, 1):
            yanit = depo.getir(ozet["kimlik"])["iz"].get("nihai_yanit") or {}
            if not yanit.get("aciklama") or yanit.get("ceviri"):
                continue  # aciklamasi yok ya da cevirisi zaten var (kayitta ya da ceviri dosyasinda)
            toplayici = CagriToplayici()
            ceviri = cevirmen.cevir(yanit, toplayici)
            depo.ceviriler.yaz(ozet["kimlik"], str(yanit["aciklama"]), ceviri, toplayici.cagrilar, simdi())
            yapilan += 1
            uyusan += bool(ceviri.get("gecti"))
            print(f"[{sira}/{len(ozetler)}] {ozet['kimlik']}: {'uyusuyor' if ceviri.get('gecti') else 'FARK/BASARISIZ'}", flush=True)
    except EconHata as hata:
        print(f"HATA [{hata.kategori}]: {hata.mesaj}", file=sys.stderr)
        return 1
    print(f"Bitti: {yapilan} kayit cevrildi; {uyusan} tanesinde sayilar ve kanit atiflari birebir uyusuyor.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
