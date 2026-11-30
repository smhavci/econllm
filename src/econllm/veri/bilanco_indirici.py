"""Is Yatirim'dan ceyreklik mali tablo kalemlerini indirir (uzun bicim)."""
from __future__ import annotations

import re

import isyatirimhisse
import pandas as pd

from econllm.hatalar import DisServisHatasi

# Is Yatirim mali tablo gruplari: 1 = sanayi/ticaret (XI_29), 2 ve 3 = finans kuruluslari (UFRS).
GRUP_SIRASI = {"sanayi": ["1"], "banka": ["2", "3"], "sigorta": ["1", "2", "3"], "araci_kurum": ["1", "2", "3"]}
DONEM_DESENI = re.compile(r"^(\d{4})/(\d{1,2})$")


class BilancoIndirici:
    """Bir hissenin tum mali tablo kalemlerini donem bazinda getirir."""

    def __init__(self, baslangic_yili: int, bitis_yili: int) -> None:
        self.baslangic_yili = baslangic_yili
        self.bitis_yili = bitis_yili

    def indir(self, kod: str, mali_tip: str) -> pd.DataFrame:
        son_hata: Exception | None = None
        for grup in GRUP_SIRASI.get(mali_tip, ["1", "2", "3"]):
            try:
                ham = isyatirimhisse.fetch_financials(
                    kod, start_year=self.baslangic_yili, end_year=self.bitis_yili, financial_group=grup
                )
            except Exception as hata:  # kutuphane farkli hata turleri firlatabiliyor
                son_hata = hata
                continue
            uzun = self._uzun_bicim(ham, kod, grup)
            if not uzun.empty:
                return uzun
        raise DisServisHatasi(f"{kod} icin mali tablo indirilemedi (son hata: {son_hata}).")

    @staticmethod
    def _uzun_bicim(ham: pd.DataFrame | None, kod: str, grup: str) -> pd.DataFrame:
        bos = pd.DataFrame(columns=["kod", "kalem_kodu", "kalem_adi", "yil", "ay", "deger", "mali_grup"])
        if ham is None or ham.empty or "FINANCIAL_ITEM_CODE" not in ham.columns:
            return bos
        donem_sutunlari = [s for s in ham.columns if DONEM_DESENI.match(str(s))]
        if not donem_sutunlari:
            return bos
        erimis = ham.melt(
            id_vars=["FINANCIAL_ITEM_CODE", "FINANCIAL_ITEM_NAME_TR"],
            value_vars=donem_sutunlari,
            var_name="donem",
            value_name="deger",
        )
        erimis["deger"] = pd.to_numeric(erimis["deger"], errors="coerce")
        erimis = erimis.dropna(subset=["deger"])
        if erimis.empty:
            return bos
        parcalar = erimis["donem"].str.extract(DONEM_DESENI)
        return pd.DataFrame(
            {
                "kod": kod,
                "kalem_kodu": erimis["FINANCIAL_ITEM_CODE"].astype(str).str.strip(),
                "kalem_adi": erimis["FINANCIAL_ITEM_NAME_TR"].astype(str).str.strip(),
                "yil": parcalar[0].astype(int),
                "ay": parcalar[1].astype(int),
                "deger": erimis["deger"].astype(float),
                "mali_grup": grup,
            }
        ).reset_index(drop=True)
