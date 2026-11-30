"""Proje sabitleri ve calisma evreni (hisse / emsal grubu haritasi)."""
from __future__ import annotations

import json
import re
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path

import pandas as pd

from econllm.hatalar import DogrulamaHatasi

KOK = Path(__file__).resolve().parents[2]
CONFIG_DIZINI = KOK / "config"
VERI_DIZINI = KOK / "data"
IZ_DIZINI = KOK / "traces"

# Islem maliyeti varsayimi: tek yon komisyon + basit kayma (slippage), oran olarak.
TEK_YON_MALIYET = 0.001
TEK_YON_KAYMA = 0.0005

IZINLI_EYLEMLER = (
    "HOLD",
    "WATCH",
    "INVESTIGATE",
    "POTENTIAL_CATCH_UP_CANDIDATE",
    "TECHNICAL_REVERSAL_CANDIDATE",
    "FUNDAMENTAL_IMPROVEMENT_CANDIDATE",
    "REJECT_SIGNAL",
    "ANALYSIS_UNSAFE",
)


@dataclass(frozen=True)
class Hisse:
    kod: str
    sektor: str
    grup: str
    mali_tip: str
    cekirdek: bool

    @property
    def yahoo(self) -> str:
        return f"{self.kod}.IS"


class Evren:
    """Sabitlenmis calisma evreni: hisseler, emsal gruplari, tarih sinirlari."""

    def __init__(self, ham: dict) -> None:
        self.baslangic = pd.Timestamp(ham["veri_baslangic"])
        self.kesim = pd.Timestamp(ham["kesim_tarihi"])
        self.endeks_kod: str = ham["endeks"]["kod"]
        self.endeks_yahoo: str = ham["endeks"]["yahoo"]
        self.grup_adlari: dict[str, str] = dict(ham["gruplar"])
        self._takma: dict[str, str] = {}
        for grup, adlar in ham.get("grup_takma_adlari", {}).items():
            for ad in [grup, *adlar]:
                self._takma[self.metin_sade(ad)] = grup
        self._hisseler: dict[str, Hisse] = {}
        for cekirdek, anahtar in ((True, "cekirdek"), (False, "ek")):
            for kayit in ham[anahtar]:
                hisse = Hisse(
                    kod=str(kayit["kod"]),
                    sektor=str(kayit["sektor"]),
                    grup=str(kayit["grup"]),
                    mali_tip=str(kayit["mali_tip"]),
                    cekirdek=cekirdek,
                )
                self._hisseler[hisse.kod] = hisse

    @property
    def kodlar(self) -> list[str]:
        return list(self._hisseler)

    @property
    def cekirdek_kodlar(self) -> list[str]:
        return [h.kod for h in self._hisseler.values() if h.cekirdek]

    def hisse(self, kod: str) -> Hisse:
        temiz = self.kod_temizle(kod)
        if temiz not in self._hisseler:
            raise DogrulamaHatasi(
                f"'{kod}' calisma evreninde yok.",
                ayrinti={"gecerli_kodlar": self.kodlar},
            )
        return self._hisseler[temiz]

    def var_mi(self, kod: str) -> bool:
        return self.kod_temizle(kod) in self._hisseler

    def grup_uyeleri(self, grup: str) -> list[str]:
        if grup not in self.grup_adlari:
            raise DogrulamaHatasi(
                f"'{grup}' bilinen bir emsal grubu degil.",
                ayrinti={"gecerli_gruplar": list(self.grup_adlari)},
            )
        return [h.kod for h in self._hisseler.values() if h.grup == grup]

    def grup_coz(self, metin: str) -> str:
        """'Perakende', 'retail', 'bankacılık sektörü' gibi serbest yazimi emsal grubu anahtarina cevirir."""
        sade = self.metin_sade(metin).replace(" sektoru", "").replace(" sektor", "").strip()
        if sade in self._takma:
            return self._takma[sade]
        for ad, grup in self._takma.items():
            if ad in sade.split() or sade in ad.split():
                return grup
        raise DogrulamaHatasi(
            f"'{metin}' bilinen bir sektor / emsal grubu degil.",
            ayrinti={"gecerli_gruplar": list(self.grup_adlari)},
        )

    def metindeki_hisseler(self, metin: str) -> set[str]:
        """Serbest metinde gecen calisma evreni kodlari ('THYAO'da', 'thyao da' gibi yazimlar dahil)."""
        sade = self.metin_sade(metin)
        return {kod for kod in self._hisseler if re.search(rf"(?<![a-z0-9]){re.escape(kod.lower())}(?![a-z0-9])", sade)}

    def metindeki_gruplar(self, metin: str) -> set[str]:
        """Serbest metinde adi gecen emsal gruplari ('bankacılık sektöründe', 'retail' gibi; ek almis yazimlar dahil)."""
        sade = self.metin_sade(metin)
        return {grup for ad, grup in self._takma.items() if re.search(rf"(?<![a-z0-9]){re.escape(ad)}", sade)}

    def grup_kodu(self, kod: str) -> str:
        return self.hisse(kod).grup

    @staticmethod
    def metin_sade(metin: str) -> str:
        cevrim = str.maketrans("çğıöşüÇĞİÖŞÜI", "cgiosucgiosui")
        return " ".join(str(metin).translate(cevrim).lower().replace("/", " ").replace("_", " ").split())

    @staticmethod
    def kod_temizle(kod: str) -> str:
        return str(kod).strip().upper().removesuffix(".IS")


@lru_cache(maxsize=1)
def evren_yukle() -> Evren:
    with (CONFIG_DIZINI / "evren.json").open(encoding="utf-8") as dosya:
        return Evren(json.load(dosya))
