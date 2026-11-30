"""Egitim senaryolarinin kaydi ve ornek sayilari."""
from __future__ import annotations

from econllm.araclar.kutu import AracKutusu
from econllm.egitim.cekirdek import Senaryo
from econllm.egitim.senaryo_guvenlik import EngelSenaryosu, GuvenlikSenaryosu
from econllm.egitim.senaryo_sektor import SektorSenaryosu
from econllm.egitim.senaryo_takvim import TakvimSenaryosu
from econllm.egitim.senaryo_teknik import TeknikSenaryosu
from econllm.egitim.senaryo_temel import TemelSenaryosu

# senaryo adi -> (sinif, egitim soru sayisi, sinama soru sayisi)
SENARYOLAR: dict[str, tuple[type[Senaryo], int, int]] = {
    "sektor": (SektorSenaryosu, 110, 8),
    "takvim": (TakvimSenaryosu, 110, 8),
    "teknik": (TeknikSenaryosu, 120, 8),
    "temel": (TemelSenaryosu, 100, 8),
    "guvenlik": (GuvenlikSenaryosu, 90, 8),
    "engel": (EngelSenaryosu, 20, 2),
}


def senaryo_olustur(ad: str, kutu: AracKutusu) -> Senaryo:
    return SENARYOLAR[ad][0](kutu)
