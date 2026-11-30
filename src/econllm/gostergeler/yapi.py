"""Trend durumu ve yapi gostergeleri: Supertrend ve Ichimoku bulutu."""
from __future__ import annotations

import numpy as np
import pandas as pd

from econllm.gostergeler.temel import atr


def supertrend(fiyat: pd.DataFrame, pencere: int = 10, carpan: float = 3.0) -> pd.DataFrame:
    """Supertrend cizgisi ve yonu (+1 yukselis, -1 dusus)."""
    orta = (fiyat["yuksek"] + fiyat["dusuk"]) / 2
    aralik = atr(fiyat, pencere)
    ust_ham = (orta + carpan * aralik).to_numpy()
    alt_ham = (orta - carpan * aralik).to_numpy()
    kapanis = fiyat["kapanis"].to_numpy(dtype=float)
    adet = len(fiyat)
    ust, alt = ust_ham.copy(), alt_ham.copy()
    yon = np.full(adet, np.nan)
    cizgi = np.full(adet, np.nan)
    basladi = False
    for i in range(adet):
        if np.isnan(ust_ham[i]):
            continue
        if not basladi:
            yon[i], cizgi[i], basladi = 1.0, alt[i], True
            continue
        if not (ust_ham[i] < ust[i - 1] or kapanis[i - 1] > ust[i - 1]):
            ust[i] = ust[i - 1]
        if not (alt_ham[i] > alt[i - 1] or kapanis[i - 1] < alt[i - 1]):
            alt[i] = alt[i - 1]
        if yon[i - 1] == 1.0:
            yon[i] = -1.0 if kapanis[i] < alt[i] else 1.0
        else:
            yon[i] = 1.0 if kapanis[i] > ust[i] else -1.0
        cizgi[i] = alt[i] if yon[i] == 1.0 else ust[i]
    return pd.DataFrame({"cizgi": cizgi, "yon": yon}, index=fiyat.index)


def ichimoku(fiyat: pd.DataFrame, kisa: int = 9, orta: int = 26, uzun: int = 52) -> pd.DataFrame:
    """Ichimoku bilesenleri.

    'bulut_a' ve 'bulut_b', t gununde GECERLI olan bulut sinirlaridir: 'orta' gun once
    hesaplanip ileri kaydirilmis degerler. Boylece t gununde yalnizca t-orta gunune
    kadarki bilgi kullanilir; ileriye bakma yoktur. (Chikou cizgisi bilerek hesaplanmaz,
    cunku gelecekteki kapanisi geriye tasir.)
    """
    def orta_nokta(pencere: int) -> pd.Series:
        return (fiyat["yuksek"].rolling(pencere, min_periods=pencere).max()
                + fiyat["dusuk"].rolling(pencere, min_periods=pencere).min()) / 2

    tenkan, kijun = orta_nokta(kisa), orta_nokta(orta)
    bulut_a = ((tenkan + kijun) / 2).shift(orta)
    bulut_b = orta_nokta(uzun).shift(orta)
    ust = pd.concat([bulut_a, bulut_b], axis=1).max(axis=1, skipna=False)
    alt = pd.concat([bulut_a, bulut_b], axis=1).min(axis=1, skipna=False)
    kapanis = fiyat["kapanis"]
    konum = pd.Series(np.where(kapanis > ust, 1.0, np.where(kapanis < alt, -1.0, 0.0)), index=fiyat.index)
    konum = konum.where(ust.notna())
    return pd.DataFrame(
        {"tenkan": tenkan, "kijun": kijun, "bulut_a": bulut_a, "bulut_b": bulut_b,
         "bulut_ust": ust, "bulut_alt": alt, "konum": konum}
    )
