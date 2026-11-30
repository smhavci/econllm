"""Trend, momentum ve oynaklik gostergeleri: SMA, EMA, KAMA, RSI, MACD, Bollinger, ATR."""
from __future__ import annotations

import numpy as np
import pandas as pd


def sma(seri: pd.Series, pencere: int) -> pd.Series:
    return seri.rolling(pencere, min_periods=pencere).mean()


def ema(seri: pd.Series, pencere: int) -> pd.Series:
    return seri.ewm(span=pencere, adjust=False, min_periods=pencere).mean()


def kama(seri: pd.Series, pencere: int = 10, hizli: int = 2, yavas: int = 30) -> pd.Series:
    """Kaufman uyarlanabilir hareketli ortalamasi."""
    degerler = seri.to_numpy(dtype=float)
    sonuc = np.full(len(degerler), np.nan)
    if len(degerler) <= pencere:
        return pd.Series(sonuc, index=seri.index)
    hizli_sabit, yavas_sabit = 2 / (hizli + 1), 2 / (yavas + 1)
    sonuc[pencere] = degerler[pencere]
    for i in range(pencere + 1, len(degerler)):
        yon = abs(degerler[i] - degerler[i - pencere])
        oynaklik = np.abs(np.diff(degerler[i - pencere : i + 1])).sum()
        verim = yon / oynaklik if oynaklik > 0 else 0.0
        duzeltme = (verim * (hizli_sabit - yavas_sabit) + yavas_sabit) ** 2
        sonuc[i] = sonuc[i - 1] + duzeltme * (degerler[i] - sonuc[i - 1])
    return pd.Series(sonuc, index=seri.index)


def rsi(seri: pd.Series, pencere: int = 14) -> pd.Series:
    """Wilder RSI."""
    fark = seri.diff()
    kazanc = fark.clip(lower=0).ewm(alpha=1 / pencere, adjust=False, min_periods=pencere).mean()
    kayip = (-fark.clip(upper=0)).ewm(alpha=1 / pencere, adjust=False, min_periods=pencere).mean()
    oran = kazanc / kayip.replace(0, np.nan)
    sonuc = 100 - 100 / (1 + oran)
    return sonuc.where(kayip != 0, 100.0).where(kazanc.notna())


def macd(seri: pd.Series, hizli: int = 12, yavas: int = 26, sinyal: int = 9) -> pd.DataFrame:
    cizgi = ema(seri, hizli) - ema(seri, yavas)
    sinyal_cizgisi = cizgi.ewm(span=sinyal, adjust=False, min_periods=sinyal).mean()
    return pd.DataFrame({"macd": cizgi, "sinyal": sinyal_cizgisi, "histogram": cizgi - sinyal_cizgisi})


def bollinger(seri: pd.Series, pencere: int = 20, carpan: float = 2.0) -> pd.DataFrame:
    orta = sma(seri, pencere)
    sapma = seri.rolling(pencere, min_periods=pencere).std(ddof=0)
    ust, alt = orta + carpan * sapma, orta - carpan * sapma
    return pd.DataFrame({"alt": alt, "orta": orta, "ust": ust, "genislik": (ust - alt) / orta})


def atr(fiyat: pd.DataFrame, pencere: int = 14) -> pd.Series:
    onceki = fiyat["kapanis"].shift()
    gercek_aralik = pd.concat(
        [fiyat["yuksek"] - fiyat["dusuk"], (fiyat["yuksek"] - onceki).abs(), (fiyat["dusuk"] - onceki).abs()], axis=1
    ).max(axis=1)
    return gercek_aralik.ewm(alpha=1 / pencere, adjust=False, min_periods=pencere).mean()


def hacim_z(hacim: pd.Series, pencere: int = 20) -> pd.Series:
    """Hacmin, ONCEKI 'pencere' gunun ortalamasina gore z-skoru (o gunun kendisi ortalamaya girmez)."""
    onceki = hacim.shift()
    ortalama = onceki.rolling(pencere, min_periods=pencere).mean()
    sapma = onceki.rolling(pencere, min_periods=pencere).std(ddof=0)
    return (hacim - ortalama) / sapma.replace(0, np.nan)
