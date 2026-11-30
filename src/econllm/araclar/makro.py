"""Makro baglam: kur, TCMB politika faizi, TUFE, Fed ve kur-hisse tarihsel iliskisi."""
from __future__ import annotations

from typing import Any

import numpy as np
import pandas as pd

from econllm.araclar.ortak import Arac, az_ornek_uyarisi, gun, sayi, yuzde
from econllm.veri.depo import VeriDeposu


class MakroOzetleyici:
    """Makro serileri, belirli bir tarihte kamuya acik olan bilgiyle ozetler."""

    def __init__(self, depo: VeriDeposu) -> None:
        self.depo = depo

    def kur(self, ad: str, ilk: pd.Timestamp, son: pd.Timestamp) -> dict[str, Any]:
        seri = self.depo.makro(ad).set_index("tarih")["deger"]
        donem = seri[(seri.index >= ilk) & (seri.index <= son)]
        if len(donem) < 2:
            return {"durum": "veri_yok"}
        son_20 = donem.iloc[-21:] if len(donem) > 20 else donem
        return {
            "donem_basi": sayi(donem.iloc[0]), "donem_basi_tarihi": gun(donem.index[0]),
            "donem_sonu": sayi(donem.iloc[-1]), "donem_sonu_tarihi": gun(donem.index[-1]),
            "donem_degisimi_yuzde": yuzde(donem.iloc[-1] / donem.iloc[0] - 1),
            "son_20_gun_degisimi_yuzde": yuzde(son_20.iloc[-1] / son_20.iloc[0] - 1),
        }

    def politika_faizi(self, ilk: pd.Timestamp, son: pd.Timestamp) -> dict[str, Any]:
        tablo = self.depo.makro("politika_faizi")
        gecerli = tablo[tablo["yayin_tarihi"] <= son]
        if gecerli.empty:
            return {"durum": "veri_yok"}
        onceki = gecerli[gecerli["yayin_tarihi"] <= ilk]
        donem_ici = gecerli[gecerli["yayin_tarihi"] > ilk]
        return {
            "donem_basi_yuzde": sayi(onceki["deger"].iloc[-1]) if len(onceki) else None,
            "donem_sonu_yuzde": sayi(gecerli["deger"].iloc[-1]),
            "son_degisiklik_tarihi": gun(gecerli["yayin_tarihi"].iloc[-1]),
            "donem_ici_degisiklik_sayisi": int(len(donem_ici)),
            "degisiklikler": [{"tarih": gun(t), "oran_yuzde": sayi(d)} for t, d in zip(donem_ici["yayin_tarihi"], donem_ici["deger"])],
        }

    def tufe(self, ilk: pd.Timestamp, son: pd.Timestamp) -> dict[str, Any]:
        tablo = self.depo.makro("tufe")
        bilinen = tablo[tablo["yayin_tarihi"] <= son]
        if bilinen.empty:
            return {"durum": "veri_yok"}
        s = bilinen.iloc[-1]
        bas = tablo[tablo["yayin_tarihi"] <= ilk]
        return {
            "son_aciklanan_ay": pd.Timestamp(s["tarih"]).strftime("%Y-%m"),
            "yillik_enflasyon_yuzde": sayi(s["yillik"]), "aylik_enflasyon_yuzde": sayi(s["aylik"]),
            "yayin_tarihi": gun(s["yayin_tarihi"]),
            "donem_basinda_bilinen_yillik_yuzde": sayi(bas["yillik"].iloc[-1]) if len(bas) else None,
            "yayin_tarihi_notu": "Yayin tarihi 'izleyen ayin 3'u (hafta sonuysa sonraki is gunu)' kuraliyla turetilmistir (yaklasik).",
        }

    def fed(self, ilk: pd.Timestamp, son: pd.Timestamp) -> dict[str, Any]:
        tablo = self.depo.makro("fed")
        gecerli = tablo[tablo["yayin_tarihi"] <= son]
        if gecerli.empty:
            return {"durum": "veri_yok"}
        onceki = gecerli[gecerli["yayin_tarihi"] <= ilk]
        donem_ici = gecerli[gecerli["yayin_tarihi"] > ilk]
        s = gecerli.iloc[-1]
        return {
            "donem_basi_aralik_yuzde": [sayi(onceki["alt"].iloc[-1]), sayi(onceki["ust"].iloc[-1])] if len(onceki) else None,
            "donem_sonu_aralik_yuzde": [sayi(s["alt"]), sayi(s["ust"])],
            "son_degisiklik_tarihi": gun(s["yayin_tarihi"]),
            "donem_ici_degisiklik_sayisi": int(len(donem_ici)),
        }

    def kur_hisse_iliskisi(self, kod: str, kur_adi: str, ilk: pd.Timestamp, son: pd.Timestamp) -> dict[str, Any]:
        """Haftalik kur degisimi ile hisse getirisi arasindaki tarihsel iliski."""
        kur = self.depo.makro(kur_adi).set_index("tarih")["deger"]
        hisse = self.depo.fiyat(kod, ilk, son)["kapanis"]
        ortak = pd.DataFrame({"kur": kur, "hisse": hisse}).dropna()
        ortak = ortak[(ortak.index >= ilk) & (ortak.index <= son)]
        haftalik = ortak.resample("W-FRI").last().dropna().pct_change().dropna()
        gunluk = ortak.pct_change().dropna()
        if len(haftalik) < 3:
            return {"durum": "veri_yok"}
        artan = haftalik[haftalik["kur"] > 0]
        azalan = haftalik[haftalik["kur"] <= 0]
        # Kurun belirgin yukseldigi haftalar: haftalik kur degisimi, donemdeki ust ceyrekte.
        esik = float(haftalik["kur"].quantile(0.75))
        guclu = haftalik[haftalik["kur"] >= esik]
        sonuc = {
            "kur": kur_adi.upper(), "hisse": kod, "hafta_sayisi": int(len(haftalik)),
            "haftalik_korelasyon": sayi(float(haftalik["kur"].corr(haftalik["hisse"]))),
            "gunluk_korelasyon": sayi(float(gunluk["kur"].corr(gunluk["hisse"]))),
            "kurun_yukseldigi_haftalar": self._hafta_ozeti(artan["hisse"]),
            "kurun_yukselmedigi_haftalar": self._hafta_ozeti(azalan["hisse"]),
            "kurun_en_cok_yukseldigi_haftalar_ust_ceyrek": {
                "esik_haftalik_kur_degisimi_yuzde": yuzde(esik), **self._hafta_ozeti(guclu["hisse"])},
            "yorum_siniri": "Korelasyon nedensellik degildir; gecmis iliski gelecegi garanti etmez.",
        }
        uyari = az_ornek_uyarisi(len(artan), "kurun yukseldigi hafta")
        if uyari:
            sonuc["uyari"] = uyari
        return sonuc

    @staticmethod
    def _hafta_ozeti(getiriler: pd.Series) -> dict[str, Any]:
        if getiriler.empty:
            return {"hafta_sayisi": 0}
        dizi = getiriler.to_numpy(dtype=float)
        yukselen = int((dizi > 0).sum())
        return {
            "hafta_sayisi": int(len(dizi)),
            "hissenin_yukseldigi_hafta": yukselen,
            "hissenin_dustugu_hafta": int(len(dizi) - yukselen),
            "hissenin_yukselme_orani_yuzde": yuzde(yukselen / len(dizi)),
            "hisse_ortalama_getiri_yuzde": yuzde(float(dizi.mean())),
            "hisse_medyan_getiri_yuzde": yuzde(float(np.median(dizi))),
        }


class GetMacroContext(Arac):
    ad = "get_macro_context"
    aciklama = (
        "Verilen tarih araligi icin makro baglami getirir: USD/TRY, EUR/TRY, TCMB politika faizi, TUFE (TUIK) ve Fed faiz "
        "araligi; yayin tarihleriyle. 'ticker' verilirse kur degisimi ile o hissenin getirisi arasindaki TARIHSEL iliskiyi "
        "de hesaplar (kurun yukseldigi haftalarda hisse kac kez yukseldi/dustu)."
    )
    sema = {
        "type": "object",
        "properties": {
            "start": {"type": "string", "description": "Donem baslangici, YYYY-AA-GG. Varsayilan 2024-01-01."},
            "end": {"type": "string", "description": "Donem bitisi, YYYY-AA-GG. Varsayilan 2026-09-10."},
            "ticker": {"type": "string", "description": "Kur-hisse iliskisi istenen hisse kodu (istege bagli), or. 'EREGL'."},
            "fx": {"type": "string", "enum": ["USDTRY", "EURTRY"], "description": "Iliski icin kur. Varsayilan USDTRY."},
        },
        "required": [],
    }

    def calistir(self, start: str | None = None, end: str | None = None, ticker: str | None = None,
                 fx: str = "USDTRY", **_: Any) -> dict[str, Any]:
        ilk, son = self.depo.aralik_coz(start, end)
        ozet = MakroOzetleyici(self.depo)
        sonuc: dict[str, Any] = {
            "arac": self.ad,
            "donem": {"baslangic": gun(ilk), "bitis": gun(son)},
            "usd_try": ozet.kur("usdtry", ilk, son),
            "eur_try": ozet.kur("eurtry", ilk, son),
            "tcmb_politika_faizi": ozet.politika_faizi(ilk, son),
            "tufe": ozet.tufe(ilk, son),
            "fed_faiz_araligi": ozet.fed(ilk, son),
            "kaynaklar": {"kur": "Yahoo Finance gunluk kapanis", "politika_faizi": "TCMB", "tufe": "TUIK",
                          "fed": "Federal Reserve (FRED)"},
            "zaman_kurali": f"Yalnizca {gun(son)} tarihine kadar yayimlanmis veriler kullanildi.",
        }
        uyarilar = [f"'{ad}' serisi bu aralikta yok." for ad in ("usd_try", "eur_try", "tcmb_politika_faizi", "tufe", "fed_faiz_araligi")
                    if sonuc[ad].get("durum") == "veri_yok"]
        if ticker:
            kod = self.depo.evren.hisse(ticker).kod
            kur_adi = "eurtry" if str(fx).upper().replace("/", "") == "EURTRY" else "usdtry"
            sonuc["kur_hisse_iliskisi"] = ozet.kur_hisse_iliskisi(kod, kur_adi, ilk, son)
        sonuc["uyarilar"] = uyarilar
        return sonuc
