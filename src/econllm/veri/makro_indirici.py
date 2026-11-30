"""Makro seriler: kur, TCMB politika faizi, TUFE, Fed hedef araligi."""
from __future__ import annotations

import io

import borsapy
import pandas as pd
import requests

from econllm.hatalar import DisServisHatasi
from econllm.veri.fiyat_indirici import FiyatIndirici

FRED_URL = "https://fred.stlouisfed.org/graph/fredgraph.csv"
KUR_SEMBOLLERI = {"USDTRY": "USDTRY=X", "EURTRY": "EURTRY=X"}


class MakroIndirici:
    """Her seri icin (tarih, deger, yayin_tarihi) tablolari uretir.

    'yayin_tarihi' verinin kamuya acik hale geldigi gundur; araclar bir tarihe
    kadar olan bilgiyi sorarken bu sutunu kullanir (ileriye bakmayi onlemek icin).
    """

    def __init__(self, baslangic: pd.Timestamp, kesim: pd.Timestamp) -> None:
        self.baslangic = baslangic
        self.kesim = kesim

    def kur(self, ad: str) -> pd.DataFrame:
        fiyat = FiyatIndirici(self.baslangic, self.kesim).indir(KUR_SEMBOLLERI[ad])
        tablo = pd.DataFrame({"tarih": fiyat.index, "deger": fiyat["ham_kapanis"].to_numpy()})
        tablo["yayin_tarihi"] = tablo["tarih"]
        return tablo

    def politika_faizi(self) -> pd.DataFrame:
        try:
            ham = borsapy.TCMB().history("policy")
        except Exception as hata:  # borsapy ag hatalarini farkli turlerde firlatiyor
            raise DisServisHatasi(f"TCMB politika faizi gecmisi alinamadi: {hata}") from hata
        if ham is None or ham.empty or "lending" not in ham.columns:
            raise DisServisHatasi("TCMB politika faizi tablosu bos ya da beklenen sutun yok.")
        tablo = pd.DataFrame(
            {"tarih": pd.to_datetime(ham.index).normalize(), "deger": pd.to_numeric(ham["lending"], errors="coerce")}
        ).dropna()
        tablo["yayin_tarihi"] = tablo["tarih"]
        tablo = tablo.sort_values("tarih")
        # Donem basinda gecerli olan orani da tutmak icin baslangictan onceki son karari koruyoruz.
        onceki = tablo[tablo["tarih"] < self.baslangic].tail(1)
        icinde = tablo[(tablo["tarih"] >= self.baslangic) & (tablo["tarih"] <= self.kesim)]
        return pd.concat([onceki, icinde]).reset_index(drop=True)

    def tufe(self) -> pd.DataFrame:
        try:
            ham = borsapy.Inflation().tufe()
        except Exception as hata:
            raise DisServisHatasi(f"TUFE verisi alinamadi: {hata}") from hata
        if ham is None or ham.empty:
            raise DisServisHatasi("TUFE tablosu bos dondu.")
        donem = pd.to_datetime(ham.index).normalize()
        tablo = pd.DataFrame(
            {
                "tarih": donem,
                "yillik": pd.to_numeric(ham["YearlyInflation"], errors="coerce").to_numpy(),
                "aylik": pd.to_numeric(ham["MonthlyInflation"], errors="coerce").to_numpy(),
            }
        ).dropna()
        # TUIK aylik TUFE'yi izleyen ayin 3'unde (hafta sonuna denk gelirse sonraki is gununde) aciklar.
        # Kesin gun takvimi elimizde olmadigi icin yayin tarihi bu KURALLA turetilir (yaklasik deger).
        tablo["yayin_tarihi"] = [self._tufe_yayin_gunu(t) for t in tablo["tarih"]]
        tablo = tablo.sort_values("tarih")
        alt = self.baslangic - pd.DateOffset(months=2)
        return tablo[(tablo["tarih"] >= alt) & (tablo["yayin_tarihi"] <= self.kesim)].reset_index(drop=True)

    @staticmethod
    def _tufe_yayin_gunu(donem: pd.Timestamp) -> pd.Timestamp:
        gun = (donem + pd.DateOffset(months=1)).replace(day=3)
        while gun.weekday() >= 5:
            gun += pd.Timedelta(days=1)
        return gun

    def fed(self) -> pd.DataFrame:
        ust = self._fred("DFEDTARU")
        alt = self._fred("DFEDTARL")
        tablo = ust.merge(alt, on="tarih", how="inner", suffixes=("_ust", "_alt"))
        tablo = tablo.rename(columns={"deger_ust": "ust", "deger_alt": "alt"})
        degisti = (tablo["ust"] != tablo["ust"].shift()) | (tablo["alt"] != tablo["alt"].shift())
        tablo = tablo[degisti].copy()
        tablo["yayin_tarihi"] = tablo["tarih"]
        return tablo.reset_index(drop=True)

    def _fred(self, seri: str) -> pd.DataFrame:
        try:
            yanit = requests.get(
                FRED_URL,
                params={
                    "id": seri,
                    "cosd": (self.baslangic - pd.DateOffset(months=1)).strftime("%Y-%m-%d"),
                    "coed": self.kesim.strftime("%Y-%m-%d"),
                },
                timeout=40,
            )
            yanit.raise_for_status()
            ham = pd.read_csv(io.StringIO(yanit.text))
        except (requests.RequestException, ValueError) as hata:
            raise DisServisHatasi(f"FRED {seri} serisi alinamadi: {hata}") from hata
        if seri not in ham.columns or "observation_date" not in ham.columns:
            raise DisServisHatasi(f"FRED {seri}: beklenen sutunlar yok.")
        return pd.DataFrame(
            {"tarih": pd.to_datetime(ham["observation_date"]), "deger": pd.to_numeric(ham[seri], errors="coerce")}
        ).dropna()
