"""Araclarin ortak yardimcilari: yuvarlama, ileri getiri, ozet istatistik, arac tabani."""
from __future__ import annotations

import math
from abc import ABC, abstractmethod
from typing import Any

import numpy as np
import pandas as pd

from econllm.veri.depo import VeriDeposu

AZ_ORNEK_ESIGI = 10


def yuzde(oran: float | None) -> float | None:
    """Orani (0.0523) yuzdeye (5.23) cevirir; tum araclar yuzdeyi 2 ondalikla verir."""
    if oran is None or (isinstance(oran, float) and (math.isnan(oran) or math.isinf(oran))):
        return None
    return round(float(oran) * 100, 2)


def sayi(deger: float | None, ondalik: int = 2) -> float | None:
    if deger is None or (isinstance(deger, float) and (math.isnan(deger) or math.isinf(deger))):
        return None
    return round(float(deger), ondalik)


def gun(tarih: pd.Timestamp) -> str:
    return pd.Timestamp(tarih).strftime("%Y-%m-%d")


def ileri_getiri(kapanis: pd.Series, konum: int, ufuk: int) -> float | None:
    """konum'daki kapanistan 'ufuk' islem gunu sonraki kapanisa getiri; veri yetmiyorsa None."""
    if konum < 0 or konum + ufuk >= len(kapanis):
        return None
    ilk, son = kapanis.iloc[konum], kapanis.iloc[konum + ufuk]
    if pd.isna(ilk) or pd.isna(son) or ilk == 0:
        return None
    return float(son / ilk - 1)


def getiri_ozeti(getiriler: list[float]) -> dict[str, Any]:
    """Bir getiri listesinin (oran olarak) ozet istatistikleri; cikti yuzde cinsindendir."""
    if not getiriler:
        return {"adet": 0, "ortalama_yuzde": None, "medyan_yuzde": None,
                "pozitif_adet": 0, "negatif_adet": 0, "pozitif_oran_yuzde": None}
    dizi = np.asarray(getiriler, dtype=float)
    pozitif = int((dizi > 0).sum())
    return {
        "adet": int(len(dizi)),
        "ortalama_yuzde": yuzde(float(dizi.mean())),
        "medyan_yuzde": yuzde(float(np.median(dizi))),
        "pozitif_adet": pozitif,
        "negatif_adet": int(len(dizi) - pozitif),
        "pozitif_oran_yuzde": yuzde(pozitif / len(dizi)),
    }


def az_ornek_uyarisi(adet: int, ne: str) -> str | None:
    if adet < AZ_ORNEK_ESIGI:
        return f"Kucuk orneklem: {ne} sayisi {adet} (esik {AZ_ORNEK_ESIGI}). Sonuc istatistiksel olarak guvenilir degil."
    return None


class Arac(ABC):
    """Tum araclarin tabani. 'sema' modelin gorecegi parametre tanimidir (JSON Schema)."""

    ad: str = ""
    aciklama: str = ""
    sema: dict[str, Any] = {"type": "object", "properties": {}, "required": []}

    def __init__(self, depo: VeriDeposu) -> None:
        self.depo = depo

    @abstractmethod
    def calistir(self, **parametreler: Any) -> dict[str, Any]:
        """Araci calistirir ve JSON'a cevrilebilir bir sozluk dondurur."""

    def tanim(self) -> dict[str, Any]:
        return {"type": "function", "function": {"name": self.ad, "description": self.aciklama, "parameters": self.sema}}
