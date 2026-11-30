"""Senaryo 1: sektor ici goreli guc siralamasi ve geride kalma (catch-up) olaylari."""
from __future__ import annotations

from typing import Any

import pandas as pd

from econllm.araclar.ortak import Arac, gun, yuzde
from econllm.hatalar import DogrulamaHatasi
from econllm.veri.depo import VeriDeposu

ASGARI_EMSAL = 3


class EmsalCozucu:
    """Kullanicinin verdigi sektor adini ya da hisse listesini emsal grubuna cevirir."""

    def __init__(self, depo: VeriDeposu) -> None:
        self.depo = depo

    def coz(self, sector: str | None, tickers: list[str] | None) -> tuple[str, list[str]]:
        evren = self.depo.evren
        if tickers:
            kodlar = list(dict.fromkeys(evren.hisse(k).kod for k in tickers))
            if len(kodlar) < 2:
                raise DogrulamaHatasi("Emsal karsilastirmasi icin en az 2 hisse gerekir.")
            etiket = evren.grup_adlari.get(evren.grup_coz(sector), sector) if sector and self._cozulur(sector) else "Ozel liste"
            return etiket, kodlar
        if not sector:
            raise DogrulamaHatasi("'sector' ya da 'tickers' parametrelerinden biri verilmelidir.")
        grup = evren.grup_coz(sector)
        return evren.grup_adlari[grup], evren.grup_uyeleri(grup)

    def _cozulur(self, sector: str) -> bool:
        try:
            self.depo.evren.grup_coz(sector)
            return True
        except DogrulamaHatasi:
            return False


class SektorAnalizcisi:
    """Goreli getiri ve medyana fark hesaplarini yapar."""

    def __init__(self, depo: VeriDeposu) -> None:
        self.depo = depo

    def fark_serisi(self, kodlar: list[str], pencere: int, bitis: pd.Timestamp) -> tuple[pd.DataFrame, pd.DataFrame]:
        """Her gun icin 'pencere' gunluk getiriler ve sektor medyanina farklar (oran)."""
        kapanis = self.depo.kapanislar(kodlar, bitis=bitis).dropna(how="any")
        getiri = kapanis / kapanis.shift(pencere) - 1
        fark = getiri.sub(getiri.median(axis=1), axis=0)
        return getiri.dropna(how="any"), fark.dropna(how="any")

    def geride_kalma_olaylari(self, kodlar: list[str], pencere: int, esik_puan: float,
                              baslangic: pd.Timestamp, bitis: pd.Timestamp,
                              hedef: str | None = None) -> list[dict[str, Any]]:
        """Bir hissenin medyana farkinin -esik'in altina YENI dustugu gunler (her donem bir kez sayilir)."""
        _, fark = self.fark_serisi(kodlar, pencere, bitis)
        fark = fark[fark.index >= baslangic]
        olaylar: list[dict[str, Any]] = []
        for kod in ([hedef] if hedef else kodlar):
            altinda = fark[kod] <= -esik_puan / 100
            yeni = altinda & ~altinda.shift(fill_value=False)
            for tarih in fark.index[yeni]:
                olaylar.append({"tarih": tarih, "hisse": kod, "fark": float(fark.at[tarih, kod])})
        return sorted(olaylar, key=lambda o: (o["tarih"], o["hisse"]))


class RankSectorRelativeStrength(Arac):
    ad = "rank_sector_relative_strength"
    aciklama = (
        "Bir sektordeki (emsal grubundaki) hisselerin son N islem gunundeki getirilerini, sektor medyanina "
        "farkini (lag score) ve siralamasini verir. Sektorun gerisinde kalan ve lider hisseyi bulmak icin kullanilir."
    )
    sema = {
        "type": "object",
        "properties": {
            "sector": {"type": "string", "description": "Sektor adi, or. 'perakende', 'bankacilik', 'otomotiv'."},
            "tickers": {"type": "array", "items": {"type": "string"},
                        "description": "Soruda hisseler acikca sayildiysa o hisseler, or. ['BIMAS','MGROS','MAVI']."},
            "horizon": {"type": "integer", "description": "Getiri penceresi, islem gunu. Varsayilan 20."},
            "end": {"type": "string", "description": "Analiz tarihi, YYYY-AA-GG. Varsayilan kesim tarihi 2026-09-10."},
        },
        "required": [],
    }

    def calistir(self, sector: str | None = None, tickers: list[str] | None = None,
                 horizon: int = 20, end: str | None = None, **_: Any) -> dict[str, Any]:
        pencere = int(horizon)
        if not 1 <= pencere <= 250:
            raise DogrulamaHatasi("'horizon' 1 ile 250 islem gunu arasinda olmalidir.")
        bitis = self.depo.tarih_coz(end, self.depo.kesim)
        etiket, kodlar = EmsalCozucu(self.depo).coz(sector, tickers)
        getiri, fark = SektorAnalizcisi(self.depo).fark_serisi(kodlar, pencere, bitis)
        if getiri.empty:
            raise DogrulamaHatasi(f"{gun(bitis)} tarihine kadar {pencere} gunluk getiri hesaplamak icin yeterli veri yok.")
        son_gun = getiri.index[-1]
        takvim = self.depo.kapanislar(kodlar, bitis=bitis).dropna(how="any").index
        ilk_gun = takvim[takvim.get_loc(son_gun) - pencere]
        satir_getiri, satir_fark = getiri.loc[son_gun], fark.loc[son_gun]
        sirali = satir_getiri.sort_values()
        siralama = [
            {"sira": sira, "hisse": kod, "getiri_yuzde": yuzde(satir_getiri[kod]),
             "medyana_fark_puan": yuzde(satir_fark[kod])}
            for sira, kod in enumerate(sirali.index, start=1)
        ]
        uyarilar = []
        if len(kodlar) < ASGARI_EMSAL:
            uyarilar.append(f"Emsal grubu kucuk ({len(kodlar)} hisse); medyan karsilastirmasi zayif.")
        return {
            "arac": self.ad,
            "sektor": etiket,
            "hisseler": kodlar,
            "pencere_gun": pencere,
            "pencere_baslangic": gun(ilk_gun),
            "pencere_bitis": gun(son_gun),
            "sektor_medyan_getiri_yuzde": yuzde(float(satir_getiri.median())),
            "siralama_en_zayiftan_en_gucluye": siralama,
            "en_geride_kalan": siralama[0],
            "lider": siralama[-1],
            "aciklama": "medyana_fark_puan = hisse getirisi - sektor medyan getirisi (yuzde puan). Negatif = geride.",
            "uyarilar": uyarilar,
            "emsal_sayisi": len(kodlar),
        }
