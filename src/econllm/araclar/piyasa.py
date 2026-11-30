"""Fiyat gecmisi araclari ve destek/direnc seviyeleri."""
from __future__ import annotations

from typing import Any

import numpy as np
import pandas as pd

from econllm.araclar.ortak import Arac, az_ornek_uyarisi, gun, ileri_getiri, sayi, yuzde
from econllm.hatalar import DogrulamaHatasi

PIVOT_KANAT = 5
TEPKI_UFKU = 5


def _gecmis_ozeti(fiyat: pd.DataFrame) -> dict[str, Any]:
    kapanis = fiyat["kapanis"]
    gunluk = kapanis.pct_change().dropna()
    return {
        "islem_gunu_sayisi": int(len(fiyat)),
        "ilk_gun": gun(fiyat.index[0]), "son_gun": gun(fiyat.index[-1]),
        "ilk_kapanis": sayi(kapanis.iloc[0]), "son_kapanis": sayi(kapanis.iloc[-1]),
        "donem_getirisi_yuzde": yuzde(kapanis.iloc[-1] / kapanis.iloc[0] - 1),
        "en_yuksek_kapanis": sayi(kapanis.max()), "en_yuksek_kapanis_tarihi": gun(kapanis.idxmax()),
        "en_dusuk_kapanis": sayi(kapanis.min()), "en_dusuk_kapanis_tarihi": gun(kapanis.idxmin()),
        "gunluk_ortalama_getiri_yuzde": yuzde(float(gunluk.mean())) if len(gunluk) else None,
        "gunluk_oynaklik_yuzde": yuzde(float(gunluk.std())) if len(gunluk) > 1 else None,
        "son_5_gun": [{"tarih": gun(t), "kapanis": sayi(k)} for t, k in kapanis.tail(5).items()],
    }


class GetStockHistory(Arac):
    ad = "get_stock_history"
    aciklama = "Bir hissenin tarih araligindaki gunluk fiyat/hacim (OHLCV) ozetini ve veri ust bilgisini getirir."
    sema = {
        "type": "object",
        "properties": {
            "ticker": {"type": "string", "description": "Hisse kodu, or. 'THYAO'."},
            "start": {"type": "string", "description": "Baslangic, YYYY-AA-GG."},
            "end": {"type": "string", "description": "Bitis, YYYY-AA-GG."},
        },
        "required": ["ticker"],
    }

    def calistir(self, ticker: str, start: str | None = None, end: str | None = None, **_: Any) -> dict[str, Any]:
        hisse = self.depo.evren.hisse(ticker)
        ilk, son = self.depo.aralik_coz(start, end)
        fiyat = self.depo.fiyat(hisse.kod, ilk, son)
        if fiyat.empty:
            raise DogrulamaHatasi(f"{hisse.kod} icin {gun(ilk)} - {gun(son)} araliginda islem gunu yok.")
        return {
            "arac": self.ad, "hisse": hisse.kod, "sektor": hisse.sektor,
            **_gecmis_ozeti(fiyat),
            "ortalama_gunluk_hacim_lot": sayi(float(fiyat["hacim"].mean()), 0),
            "ust_bilgi": {"kaynak": "Yahoo Finance", "sembol": hisse.yahoo,
                          "duzeltme": "Fiyatlar bolunme ve temettuye gore duzeltilmistir.",
                          "veri_kesim_tarihi": gun(self.depo.kesim)},
        }


class GetIndexHistory(Arac):
    ad = "get_index_history"
    aciklama = "Karsilastirma endeksinin (XU100 / BIST 100) tarih araligindaki ozetini getirir."
    sema = {
        "type": "object",
        "properties": {
            "index": {"type": "string", "description": "Endeks kodu. Yalniz 'XU100' desteklenir."},
            "start": {"type": "string", "description": "Baslangic, YYYY-AA-GG."},
            "end": {"type": "string", "description": "Bitis, YYYY-AA-GG."},
        },
        "required": [],
    }

    def calistir(self, index: str = "XU100", start: str | None = None, end: str | None = None, **_: Any) -> dict[str, Any]:
        kod = str(index).upper().replace(".IS", "").replace("BIST100", "XU100").replace("BIST 100", "XU100")
        if kod != self.depo.evren.endeks_kod:
            raise DogrulamaHatasi(f"'{index}' desteklenmiyor. Yalniz {self.depo.evren.endeks_kod} endeksi veri setinde var.")
        ilk, son = self.depo.aralik_coz(start, end)
        fiyat = self.depo.fiyat(kod, ilk, son)
        if fiyat.empty:
            raise DogrulamaHatasi(f"{kod} icin {gun(ilk)} - {gun(son)} araliginda islem gunu yok.")
        return {"arac": self.ad, "endeks": kod, **_gecmis_ozeti(fiyat),
                "ust_bilgi": {"kaynak": "Yahoo Finance", "sembol": self.depo.evren.endeks_yahoo,
                              "veri_kesim_tarihi": gun(self.depo.kesim)}}


class FindSupportResistance(Arac):
    ad = "find_support_resistance"
    aciklama = (
        "Bir hissenin pivot noktalarini kumeleyerek destek ve direnc bolgelerini bulur: seviye, dokunus sayisi, "
        "son dokunus tarihi ve dokunus sonrasi donus gucu."
    )
    sema = {
        "type": "object",
        "properties": {
            "ticker": {"type": "string", "description": "Hisse kodu."},
            "start": {"type": "string", "description": "Baslangic, YYYY-AA-GG."},
            "end": {"type": "string", "description": "Bitis, YYYY-AA-GG."},
            "tolerance": {"type": "number", "description": "Kumeleme toleransi (yuzde). Varsayilan 2.0."},
        },
        "required": ["ticker"],
    }

    def calistir(self, ticker: str, start: str | None = None, end: str | None = None,
                 tolerance: float = 2.0, **_: Any) -> dict[str, Any]:
        kod = self.depo.evren.hisse(ticker).kod
        ilk, son = self.depo.aralik_coz(start, end)
        tolerans = float(tolerance) / 100
        if not 0.002 <= tolerans <= 0.10:
            raise DogrulamaHatasi("'tolerance' 0.2 ile 10 (yuzde) arasinda olmalidir.")
        fiyat = self.depo.fiyat(kod, ilk, son)
        if len(fiyat) < 2 * PIVOT_KANAT + 5:
            raise DogrulamaHatasi("Destek/direnc icin donem cok kisa.")
        son_kapanis = float(fiyat["kapanis"].iloc[-1])
        destekler = self._bolgeler(fiyat, "dusuk", +1, tolerans)
        direncler = self._bolgeler(fiyat, "yuksek", -1, tolerans)
        return {
            "arac": self.ad, "hisse": kod, "donem": {"baslangic": gun(fiyat.index[0]), "bitis": gun(fiyat.index[-1])},
            "son_kapanis": sayi(son_kapanis),
            "yontem": f"Pivot = iki yaninda {PIVOT_KANAT}'er gun bulunan yerel dip/tepe (son {PIVOT_KANAT} gun pivot onayi "
                      f"alamaz); yuzde {sayi(tolerans * 100)} icindeki pivotlar tek bolgede kumelenir. Donus gucu = "
                      f"dokunustan {TEPKI_UFKU} gun sonraki getiri.",
            "destek_bolgeleri": [b for b in destekler if b["seviye"] <= son_kapanis][:4],
            "direnc_bolgeleri": [b for b in direncler if b["seviye"] >= son_kapanis][:4],
            "uyarilar": [u for u in [az_ornek_uyarisi(len(destekler) + len(direncler), "bolge")] if u],
        }

    @staticmethod
    def _bolgeler(fiyat: pd.DataFrame, sutun: str, yon: int, tolerans: float) -> list[dict[str, Any]]:
        seri, kapanis = fiyat[sutun], fiyat["kapanis"]
        pencere = 2 * PIVOT_KANAT + 1
        uc = seri.rolling(pencere, center=True).min() if yon == 1 else seri.rolling(pencere, center=True).max()
        pivotlar = [(t, float(v)) for t, v in seri[seri == uc].items()]
        kumeler: list[list[tuple[pd.Timestamp, float]]] = []
        for tarih, deger in sorted(pivotlar, key=lambda p: p[1]):
            if kumeler and abs(deger / np.mean([d for _, d in kumeler[-1]]) - 1) <= tolerans:
                kumeler[-1].append((tarih, deger))
            else:
                kumeler.append([(tarih, deger)])
        bolgeler = []
        for kume in kumeler:
            tepkiler = [g for t, _ in kume if (g := ileri_getiri(kapanis, kapanis.index.get_loc(t), TEPKI_UFKU)) is not None]
            bolgeler.append({
                "seviye": sayi(float(np.mean([d for _, d in kume]))),
                "dokunus_sayisi": len(kume),
                "son_dokunus": gun(max(t for t, _ in kume)),
                "ortalama_donus_gucu_yuzde": yuzde(float(np.mean(tepkiler)) * yon) if tepkiler else None,
            })
        return sorted(bolgeler, key=lambda b: (-b["dokunus_sayisi"], b["son_dokunus"]), reverse=False)
