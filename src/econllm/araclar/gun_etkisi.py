"""Kosulsuz gun etkisi: "hisse Cuma gunleri genelde yukselir mi?" turu sorular icin.

test_weekday_pattern araci kosul gunleri ile hedef gunleri AYNI verildiginde bu hesabi yapar: secilen gunlerin
gunluk getirileri, diger gunlerin getirileriyle karsilastirilir. Kosullu oruntu testinden (takvim.py) ayridir.
"""
from __future__ import annotations

import math
from typing import Any

import numpy as np
import pandas as pd

from econllm.araclar.backtest_motoru import BacktestMotoru
from econllm.araclar.ortak import AZ_ORNEK_ESIGI, gun, sayi, yuzde
from econllm.veri.depo import VeriDeposu

ISABET_ESIGI = 0.55
T_ESIGI = 2.0
GUN_ADLARI = ["Pazartesi", "Sali", "Carsamba", "Persembe", "Cuma"]


class GunEtkisiTestcisi:
    """Bir hissede secilen hafta gunlerinin getirisini diger gunlerle karsilastirir."""

    def __init__(self, depo: VeriDeposu, kod: str, gunler: list[int], yon: int) -> None:
        self.gunler = sorted(set(gunler))
        self.yon = yon
        self.maliyet = BacktestMotoru(depo).gidis_donus_maliyet
        getiri = depo.fiyat(kod)["kapanis"].pct_change().dropna()
        self.gunluk = pd.DataFrame({"getiri": getiri, "gun": getiri.index.day_of_week})

    def metin(self) -> str:
        yon = {-1: "dusus", 1: "yukselis"}[self.yon]
        return f"{'-'.join(GUN_ADLARI[g] for g in self.gunler)} gunleri {yon} (kosulsuz gun etkisi)"

    def donem(self, ilk: pd.Timestamp, son: pd.Timestamp) -> dict[str, Any]:
        d = self.gunluk[(self.gunluk.index >= ilk) & (self.gunluk.index <= son)]
        secilen = d[d["gun"].isin(self.gunler)]["getiri"].to_numpy(dtype=float)
        diger = d[~d["gun"].isin(self.gunler)]["getiri"].to_numpy(dtype=float)
        tutan = int((secilen * self.yon > 0).sum())
        net = secilen * self.yon - self.maliyet
        # Welch t-testi: secilen gunlerin getirisi diger gunlerden farkli mi?
        t_degeri = None
        if len(secilen) > 1 and len(diger) > 1:
            hata_payi = math.sqrt(secilen.var(ddof=1) / len(secilen) + diger.var(ddof=1) / len(diger))
            if hata_payi > 0:
                t_degeri = float((secilen.mean() - diger.mean()) / hata_payi)
        p_degeri = math.erfc(abs(t_degeri) / math.sqrt(2)) if t_degeri is not None else None
        if len(secilen) < AZ_ORNEK_ESIGI:
            karar = "yetersiz_orneklem"
        else:
            destek = (tutan / len(secilen) > ISABET_ESIGI and float(net.mean()) > 0
                      and t_degeri is not None and t_degeri * self.yon >= T_ESIGI)
            karar = "oruntu_destekleniyor" if destek else "oruntu_desteklenmiyor"
        gun_ortalama = d.groupby("gun")["getiri"].mean()
        return {
            "donem": {"baslangic": gun(ilk), "bitis": gun(son)},
            "gun_sayisi": int(len(secilen)),
            "yon_tutan_gun_sayisi": tutan,
            "yon_tutmayan_gun_sayisi": int(len(secilen) - tutan),
            "isabet_orani_yuzde": yuzde(tutan / len(secilen)) if len(secilen) else None,
            "ortalama_getiri_yuzde": yuzde(float(secilen.mean())) if len(secilen) else None,
            "medyan_getiri_yuzde": yuzde(float(np.median(secilen))) if len(secilen) else None,
            "maliyet_sonrasi_ortalama_yuzde": yuzde(float(net.mean())) if len(secilen) else None,
            "diger_gun_sayisi": int(len(diger)),
            "diger_gunler_ortalama_yuzde": yuzde(float(diger.mean())) if len(diger) else None,
            "t_istatistigi": sayi(t_degeri),
            "p_degeri": sayi(p_degeri, 3),
            "anlamlilik_testi": "Welch t-testi: secilen gunlerin gunluk getirisi diger gunlerle karsilastirilir (|t| >= 2 anlamli sayilir).",
            "gun_bazinda_ortalama_getiri_yuzde": {GUN_ADLARI[int(g)]: yuzde(float(v)) for g, v in gun_ortalama.items()},
            "degerlendirme": karar,
        }

    def tanim(self) -> str:
        return ("Kosul yok: secilen hafta gunlerinin gunluk getirisi (onceki kapanistan o gunun kapanisina) olculur ve "
                "ayni donemdeki diger gunlerle karsilastirilir. 'Yon tutan gun' = getirinin beklenen yonde oldugu gun.")
