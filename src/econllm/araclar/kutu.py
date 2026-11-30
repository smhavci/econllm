"""Arac kutusu: tum araclarin kaydi ve guvenli cagrilmasi."""
from __future__ import annotations

from typing import Any

from econllm.araclar.backtest import RunBacktest
from econllm.araclar.baglam import GetNewsEvents, GetSpeechFeatures
from econllm.araclar.kalite import CheckDataQuality
from econllm.araclar.kanit_araci import BuildEvidenceBundle
from econllm.araclar.makro import GetMacroContext
from econllm.araclar.ortak import Arac
from econllm.araclar.piyasa import FindSupportResistance, GetIndexHistory, GetStockHistory
from econllm.araclar.sektor import RankSectorRelativeStrength
from econllm.araclar.takvim import TestWeekdayPattern
from econllm.araclar.teknik import CalculateIndicators, DetectReversalEvents
from econllm.araclar.temel import CalculateFundamentalChange, GetFundamentalMetrics
from econllm.araclar.temel_hesap import TemelHesaplayici
from econllm.gostergeler.tablo import GostergeTablosu
from econllm.hatalar import DogrulamaHatasi, EconHata
from econllm.veri.depo import VeriDeposu


class AracKutusu:
    """Araclari adlariyla saklar; cagriyi dogrular ve hatayi sinifini koruyarak sozluge cevirir."""

    def __init__(self, depo: VeriDeposu | None = None) -> None:
        self.depo = depo or VeriDeposu()
        tablolar = GostergeTablosu(self.depo)
        temel = TemelHesaplayici(self.depo)
        self._araclar: dict[str, Arac] = {}
        olay_araci = DetectReversalEvents(self.depo, tablolar)
        for arac in [
            GetStockHistory(self.depo),
            GetIndexHistory(self.depo),
            CheckDataQuality(self.depo),
            CalculateIndicators(self.depo, tablolar),
            olay_araci,
            FindSupportResistance(self.depo),
            RankSectorRelativeStrength(self.depo),
            TestWeekdayPattern(self.depo),
            GetFundamentalMetrics(self.depo, temel),
            CalculateFundamentalChange(self.depo, temel),
            GetMacroContext(self.depo),
            GetNewsEvents(self.depo),
            GetSpeechFeatures(self.depo),
            BuildEvidenceBundle(self.depo),
            RunBacktest(self.depo, olay_araci),
        ]:
            self._araclar[arac.ad] = arac

    @property
    def adlar(self) -> list[str]:
        return list(self._araclar)

    def arac(self, ad: str) -> Arac:
        if ad not in self._araclar:
            raise DogrulamaHatasi(f"'{ad}' adinda bir arac yok.", ayrinti={"gecerli_araclar": self.adlar})
        return self._araclar[ad]

    def tanimlar(self, adlar: list[str] | None = None) -> list[dict[str, Any]]:
        return [self.arac(ad).tanim() for ad in (adlar or self.adlar)]

    def cagir(self, ad: str, parametreler: dict[str, Any] | None) -> dict[str, Any]:
        """Araci calistirir. Hata olursa {'hata': True, 'kategori': ..., 'mesaj': ...} dondurur (yutulmaz)."""
        try:
            arac = self.arac(ad)
            if parametreler is not None and not isinstance(parametreler, dict):
                raise DogrulamaHatasi("Arac parametreleri bir JSON nesnesi olmalidir.")
            gerekli = arac.sema.get("required", [])
            eksik = [p for p in gerekli if p not in (parametreler or {})]
            if eksik:
                raise DogrulamaHatasi(f"'{ad}' icin zorunlu parametre eksik: {eksik}.")
            return arac.calistir(**(parametreler or {}))
        except EconHata as hata:
            return {"arac": ad, **hata.sozluk()}
        except TypeError as hata:
            return {"arac": ad, "hata": True, "kategori": "dogrulama", "mesaj": f"Parametre hatasi: {hata}", "ayrinti": {}}
