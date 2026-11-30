"""Bir hissenin tum gostergelerini ve turetilmis durum bayraklarini tek tabloda toplar."""
from __future__ import annotations

import pandas as pd

from econllm.gostergeler.temel import atr, bollinger, ema, hacim_z, kama, macd, rsi, sma
from econllm.gostergeler.yapi import ichimoku, supertrend
from econllm.veri.depo import VeriDeposu

RSI_DIP_ESIGI = 35.0
RSI_TEPE_ESIGI = 65.0
YUKSEK_HACIM_Z = 1.0
YEREL_PENCERE = 5
KAMA_EGIM_GUN = 5
RSI_YEREL_DIP = 40.0
RSI_YEREL_TEPE = 60.0
RSI_YEREL_PENCERE = 10

PARAMETRELER = {
    "rsi_yerel_dip": {"esik": RSI_YEREL_DIP, "pencere_gun": RSI_YEREL_PENCERE},
    "sma": [20, 50], "ema": [20], "kama": {"pencere": 10, "hizli": 2, "yavas": 30},
    "rsi": 14, "macd": [12, 26, 9], "bollinger": {"pencere": 20, "carpan": 2.0}, "atr": 14,
    "supertrend": {"pencere": 10, "carpan": 3.0}, "ichimoku": [9, 26, 52],
    "rsi_dip_esigi": RSI_DIP_ESIGI, "rsi_tepe_esigi": RSI_TEPE_ESIGI, "yuksek_hacim_z": YUKSEK_HACIM_Z,
}


class GostergeTablosu:
    """Gosterge tablolarini uretir ve hisse bazinda onbellekte tutar."""

    def __init__(self, depo: VeriDeposu) -> None:
        self.depo = depo
        self._onbellek: dict[str, pd.DataFrame] = {}

    def hesapla(self, kod: str) -> pd.DataFrame:
        """Kesim tarihine kadarki tum gecmis icin gosterge tablosu (her satir yalniz gecmisi kullanir)."""
        if kod not in self._onbellek:
            self._onbellek[kod] = self._uret(self.depo.fiyat(kod))
        return self._onbellek[kod]

    @staticmethod
    def _uret(fiyat: pd.DataFrame) -> pd.DataFrame:
        kapanis = fiyat["kapanis"]
        bant = bollinger(kapanis)
        m = macd(kapanis)
        st = supertrend(fiyat)
        ich = ichimoku(fiyat)
        tablo = fiyat[["acilis", "yuksek", "dusuk", "kapanis", "hacim"]].copy()
        tablo["sma20"], tablo["sma50"], tablo["ema20"] = sma(kapanis, 20), sma(kapanis, 50), ema(kapanis, 20)
        tablo["kama"] = kama(kapanis)
        tablo["kama_egim"] = tablo["kama"] / tablo["kama"].shift(KAMA_EGIM_GUN) - 1
        tablo["rsi"] = rsi(kapanis)
        tablo["macd"], tablo["macd_sinyal"], tablo["macd_histogram"] = m["macd"], m["sinyal"], m["histogram"]
        tablo["boll_alt"], tablo["boll_orta"], tablo["boll_ust"] = bant["alt"], bant["orta"], bant["ust"]
        tablo["boll_genislik"] = bant["genislik"]
        tablo["atr"] = atr(fiyat)
        tablo["st_cizgi"], tablo["st_yon"] = st["cizgi"], st["yon"]
        tablo["bulut_ust"], tablo["bulut_alt"], tablo["bulut_konum"] = ich["bulut_ust"], ich["bulut_alt"], ich["konum"]
        tablo["tenkan"], tablo["kijun"] = ich["tenkan"], ich["kijun"]
        tablo["hacim_z"] = hacim_z(fiyat["hacim"])
        # Durum bayraklari (hepsi t gununde bilinen bilgiyle)
        rsi_seri = tablo["rsi"]
        # "RSI yerel dibi": RSI son 10 gunun en dusugunde ve 40'in altinda (tepe icin simetrik).
        tablo["rsi_dip_bolgesi"] = (rsi_seri <= RSI_YEREL_DIP) & (rsi_seri <= rsi_seri.rolling(RSI_YEREL_PENCERE).min())
        tablo["rsi_tepe_bolgesi"] = (rsi_seri >= RSI_YEREL_TEPE) & (rsi_seri >= rsi_seri.rolling(RSI_YEREL_PENCERE).max())
        tablo["yuksek_hacim"] = tablo["hacim_z"] >= YUKSEK_HACIM_Z
        tablo["st_dusus"] = tablo["st_yon"] == -1
        tablo["bulut_alti"] = tablo["bulut_konum"] == -1
        return tablo
