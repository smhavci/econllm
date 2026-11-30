"""Gosterge hesaplarinin elle dogrulanabilir kucuk orneklerle sinanmasi ve ileriye bakma kontrolu."""
from __future__ import annotations

import numpy as np
import pandas as pd
import pytest

from econllm.gostergeler.tablo import GostergeTablosu
from econllm.gostergeler.temel import bollinger, ema, rsi, sma
from econllm.gostergeler.yapi import ichimoku, supertrend


def _fiyat(adet: int = 200, tohum: int = 1) -> pd.DataFrame:
    rng = np.random.default_rng(tohum)
    kapanis = 100 * np.cumprod(1 + rng.normal(0, 0.02, adet))
    indeks = pd.bdate_range("2024-01-01", periods=adet)
    return pd.DataFrame({"acilis": kapanis * 0.99, "yuksek": kapanis * 1.02, "dusuk": kapanis * 0.98,
                         "kapanis": kapanis, "hacim": rng.integers(1000, 5000, adet).astype(float)}, index=indeks)


def test_sma_elle_hesap():
    seri = pd.Series([1.0, 2.0, 3.0, 4.0, 5.0])
    sonuc = sma(seri, 3)
    assert np.isnan(sonuc.iloc[1])
    assert sonuc.iloc[2] == pytest.approx(2.0)
    assert sonuc.iloc[4] == pytest.approx(4.0)


def test_ema_sabit_seride_sabit_kalir():
    assert ema(pd.Series([5.0] * 30), 10).iloc[-1] == pytest.approx(5.0)


def test_rsi_surekli_yukseliste_100():
    assert rsi(pd.Series(np.arange(1.0, 40.0)), 14).iloc[-1] == pytest.approx(100.0)


def test_rsi_sinirlar_icinde():
    deger = rsi(_fiyat()["kapanis"]).dropna()
    assert ((deger >= 0) & (deger <= 100)).all()


def test_bollinger_elle_hesap():
    seri = pd.Series([10.0, 12.0, 14.0, 16.0])
    bant = bollinger(seri, pencere=4, carpan=2.0)
    sapma = np.std([10, 12, 14, 16])
    assert bant["orta"].iloc[-1] == pytest.approx(13.0)
    assert bant["ust"].iloc[-1] == pytest.approx(13.0 + 2 * sapma)
    assert bant["alt"].iloc[-1] == pytest.approx(13.0 - 2 * sapma)


def test_supertrend_yonu_arti_eksi_bir():
    yon = supertrend(_fiyat())["yon"].dropna()
    assert set(yon.unique()) <= {1.0, -1.0}


@pytest.mark.parametrize("kesim_noktasi", [120, 150, 199])
def test_gostergeler_ileriye_bakmaz(kesim_noktasi: int):
    """t gunundeki gosterge degeri, t'den SONRAKI veriler silinse de ayni kalmalidir."""
    tam = _fiyat()
    kisa = tam.iloc[: kesim_noktasi + 1]
    tam_tablo = GostergeTablosu._uret(tam)
    kisa_tablo = GostergeTablosu._uret(kisa)
    sayisal = tam_tablo.select_dtypes(include=[np.number]).columns
    pd.testing.assert_series_equal(tam_tablo.loc[kisa.index[-1], sayisal].astype(float),
                                   kisa_tablo.loc[kisa.index[-1], sayisal].astype(float), check_names=False)


def test_ichimoku_bulutu_gecmisten_kaydirilir():
    """Bulut sinirlari 26 gun onceki hesaplardan gelir; son 26 gunun verisi bugunku bulutu degistirmez."""
    tam = _fiyat()
    degisik = tam.copy()
    degisik.iloc[-20:, degisik.columns.get_indexer(["yuksek", "dusuk", "kapanis"])] *= 1.5
    assert ichimoku(tam)["bulut_a"].iloc[-1] == pytest.approx(ichimoku(degisik)["bulut_a"].iloc[-1])
