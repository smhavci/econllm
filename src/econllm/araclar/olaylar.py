"""Teknik olay tanimlari: her olay turu icin 'hangi gunlerde olustu' ve 'beklenen yon'."""
from __future__ import annotations

from dataclasses import dataclass
from typing import Callable

import pandas as pd

from econllm.gostergeler.tablo import RSI_DIP_ESIGI, RSI_TEPE_ESIGI, YEREL_PENCERE


@dataclass(frozen=True)
class OlayTanimi:
    ad: str
    aciklama: str
    beklenen_yon: int  # +1: ardindan yukselis beklenir, -1: dusus beklenir
    bayrak: Callable[[pd.DataFrame], pd.Series]
    donem_bazli: bool = False  # True ise art arda gunler tek olay sayilir (ilk gun)


def _gecis(seri: pd.Series, onceki_kosul: pd.Series, simdiki_kosul: pd.Series) -> pd.Series:
    return (onceki_kosul.shift(fill_value=False) & simdiki_kosul).reindex(seri.index, fill_value=False)


def _alt_bant(t: pd.DataFrame) -> pd.Series:
    return (t["dusuk"] <= t["boll_alt"]) & t["boll_alt"].notna()


def _ust_bant(t: pd.DataFrame) -> pd.Series:
    return (t["yuksek"] >= t["boll_ust"]) & t["boll_ust"].notna()


def _orta_bant_testi(t: pd.DataFrame) -> pd.Series:
    yukaridan = t["kapanis"].shift() > t["boll_orta"].shift()
    return yukaridan & (t["dusuk"] <= t["boll_orta"]) & t["boll_orta"].notna()


def _rsi_dip_onayi(t: pd.DataFrame) -> pd.Series:
    """Dun RSI son gunlerin en dusugu ve dip esiginin altindaydi; bugun yukari dondu (onay bugun)."""
    r = t["rsi"]
    dun_dip = (r.shift() <= RSI_DIP_ESIGI) & (r.shift() <= r.shift().rolling(YEREL_PENCERE).min())
    return dun_dip & (r > r.shift())


def _rsi_tepe_onayi(t: pd.DataFrame) -> pd.Series:
    r = t["rsi"]
    dun_tepe = (r.shift() >= RSI_TEPE_ESIGI) & (r.shift() >= r.shift().rolling(YEREL_PENCERE).max())
    return dun_tepe & (r < r.shift())


def _st_yukari(t: pd.DataFrame) -> pd.Series:
    return (t["st_yon"].shift() == -1) & (t["st_yon"] == 1)


def _st_asagi(t: pd.DataFrame) -> pd.Series:
    return (t["st_yon"].shift() == 1) & (t["st_yon"] == -1)


def _kama_yukari_kesis(t: pd.DataFrame) -> pd.Series:
    return (t["kapanis"].shift() <= t["kama"].shift()) & (t["kapanis"] > t["kama"])


def _kama_asagi_kesis(t: pd.DataFrame) -> pd.Series:
    return (t["kapanis"].shift() >= t["kama"].shift()) & (t["kapanis"] < t["kama"])


def _kama_egim_yukari(t: pd.DataFrame) -> pd.Series:
    return (t["kama_egim"].shift() <= 0) & (t["kama_egim"] > 0)


def _kama_egim_asagi(t: pd.DataFrame) -> pd.Series:
    return (t["kama_egim"].shift() >= 0) & (t["kama_egim"] < 0)


def _bulut_yukari_kirilim(t: pd.DataFrame) -> pd.Series:
    return (t["bulut_konum"].shift() <= 0) & (t["bulut_konum"] == 1)


def _bulut_asagi_kirilim(t: pd.DataFrame) -> pd.Series:
    return (t["bulut_konum"].shift() >= 0) & (t["bulut_konum"] == -1)


def _bulut_reddi(t: pd.DataFrame) -> pd.Series:
    """Fiyat bulutun altindayken gun ici buluta degdi ama kapanis yine bulutun altinda kaldi."""
    return (t["bulut_konum"].shift() == -1) & (t["yuksek"] >= t["bulut_alt"]) & (t["bulut_konum"] == -1)


def _buluta_donus(t: pd.DataFrame) -> pd.Series:
    return (t["bulut_konum"].shift() == 1) & (t["bulut_konum"] == 0)


OLAYLAR: dict[str, OlayTanimi] = {
    o.ad: o
    for o in [
        OlayTanimi("bollinger_lower_touch", "Gun ici dusuk, alt Bollinger bandina degdi ya da altina indi", +1, _alt_bant, True),
        OlayTanimi("bollinger_upper_touch", "Gun ici yuksek, ust Bollinger bandina degdi ya da ustune cikti", -1, _ust_bant, True),
        OlayTanimi("bollinger_middle_test", "Fiyat orta bandi yukaridan test etti (devam mi, ret mi)", +1, _orta_bant_testi),
        OlayTanimi("rsi_trough", "RSI yerel dibi (dip esiginin altinda) ve ertesi gun yukari donus onayi", +1, _rsi_dip_onayi),
        OlayTanimi("rsi_peak", "RSI yerel tepesi (tepe esiginin ustunde) ve ertesi gun asagi donus onayi", -1, _rsi_tepe_onayi),
        OlayTanimi("supertrend_flip_up", "Supertrend dususten yukselise dondu", +1, _st_yukari),
        OlayTanimi("supertrend_flip_down", "Supertrend yukselisten dususe dondu", -1, _st_asagi),
        OlayTanimi("kama_cross_up", "Kapanis KAMA'yi yukari kesti", +1, _kama_yukari_kesis),
        OlayTanimi("kama_cross_down", "Kapanis KAMA'yi asagi kesti", -1, _kama_asagi_kesis),
        OlayTanimi("kama_slope_up", "KAMA egimi pozitife dondu", +1, _kama_egim_yukari),
        OlayTanimi("kama_slope_down", "KAMA egimi negatife dondu", -1, _kama_egim_asagi),
        OlayTanimi("ichimoku_breakout_up", "Kapanis Ichimoku bulutunun ustune cikti", +1, _bulut_yukari_kirilim),
        OlayTanimi("ichimoku_breakdown", "Kapanis Ichimoku bulutunun altina indi", -1, _bulut_asagi_kirilim),
        OlayTanimi("ichimoku_cloud_rejection", "Bulutun altindan buluta degip reddedildi", -1, _bulut_reddi),
        OlayTanimi("ichimoku_return_into_cloud", "Fiyat bulutun ustunden bulutun icine geri dondu", -1, _buluta_donus),
    ]
}


def olay_gunleri(tanim: OlayTanimi, tablo: pd.DataFrame) -> tuple[pd.Series, pd.Series]:
    """(olay baslangic gunleri, kosulun saglandigi tum gunler) bayrak serileri."""
    tum = tanim.bayrak(tablo).fillna(False).astype(bool)
    if tanim.donem_bazli:
        return tum & ~tum.shift(fill_value=False), tum
    return tum, tum
