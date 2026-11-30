"""Yahoo Finance'ten gunluk fiyat verisi indirir (yalnizca veri hazirlama asamasinda calisir)."""
from __future__ import annotations

import pandas as pd
import yfinance as yf

from econllm.hatalar import DisServisHatasi

SUTUNLAR = ["acilis", "yuksek", "dusuk", "kapanis", "ham_kapanis", "hacim"]


class FiyatIndirici:
    """Tek bir Yahoo semboluu icin duzeltilmis OHLCV tablosu uretir.

    'kapanis', 'acilis', 'yuksek', 'dusuk' bolunme ve temettuye gore duzeltilmistir
    (getiri hesaplarinda tutarlilik icin); 'ham_kapanis' bolunmeye gore duzeltilmis,
    temettuye gore duzeltilmemis kapanistir.
    """

    def __init__(self, baslangic: pd.Timestamp, kesim: pd.Timestamp) -> None:
        self.baslangic = baslangic
        self.kesim = kesim

    def indir(self, yahoo_sembol: str) -> pd.DataFrame:
        try:
            ham = yf.download(
                yahoo_sembol,
                start=self.baslangic.strftime("%Y-%m-%d"),
                end=(self.kesim + pd.Timedelta(days=1)).strftime("%Y-%m-%d"),
                auto_adjust=False,
                progress=False,
                multi_level_index=False,
            )
        except Exception as hata:  # yfinance cok cesitli hata firlatir; nedenini koruyarak sariyoruz
            raise DisServisHatasi(f"{yahoo_sembol} fiyat verisi indirilemedi: {hata}") from hata
        if ham is None or ham.empty:
            raise DisServisHatasi(f"{yahoo_sembol} icin Yahoo Finance bos veri dondurdu.")
        return self._donustur(ham, yahoo_sembol)

    def _donustur(self, ham: pd.DataFrame, yahoo_sembol: str) -> pd.DataFrame:
        gerekli = ["Open", "High", "Low", "Close", "Adj Close", "Volume"]
        eksik = [s for s in gerekli if s not in ham.columns]
        if eksik:
            raise DisServisHatasi(f"{yahoo_sembol}: beklenen sutunlar yok: {eksik}")
        ham = ham.dropna(subset=["Close"])
        carpan = ham["Adj Close"] / ham["Close"]
        tablo = pd.DataFrame(
            {
                "acilis": ham["Open"] * carpan,
                "yuksek": ham["High"] * carpan,
                "dusuk": ham["Low"] * carpan,
                "kapanis": ham["Adj Close"],
                "ham_kapanis": ham["Close"],
                "hacim": ham["Volume"].astype("float64"),
            }
        )
        tablo.index = pd.to_datetime(ham.index).tz_localize(None).normalize()
        tablo.index.name = "tarih"
        tablo = tablo[~tablo.index.duplicated(keep="last")].sort_index()
        return tablo[tablo.index <= self.kesim][SUTUNLAR]
