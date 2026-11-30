"""Senaryo 4: ceyreklik temel gostergeler ve aciklama sonrasi fiyat tepkisi."""
from __future__ import annotations

from typing import Any

import numpy as np
import pandas as pd

from econllm.araclar.ortak import Arac, az_ornek_uyarisi, gun, ileri_getiri, sayi, yuzde
from econllm.araclar.temel_hesap import TemelHesaplayici
from econllm.hatalar import BulunamadiHatasi, DogrulamaHatasi
from econllm.veri.depo import VeriDeposu

MILYON = 1_000_000
UFUKLAR = [1, 5, 20]
UMS29_NOTU = (
    "Tutarlar Is Yatirim'in yayimladigi (TMS 29 enflasyon duzeltmeli olabilen) tablolardandir; ceyreklik tutar, "
    "birikimli tutarlarin farkidir. Son 12 ay toplamlari farkli donem satin alma gucleri icerebilir (yaklasik deger)."
)


def _donem(yil: int, ceyrek: int) -> str:
    return f"{yil}/Q{ceyrek}"


class GetFundamentalMetrics(Arac):
    ad = "get_fundamental_metrics"
    aciklama = (
        "Bir hissenin, verilen tarih araliginda KAP'ta ACIKLANMIS ceyreklik bilancolarindan temel gostergeleri getirir: "
        "FAVOK marji, Net Borc/FAVOK, net kar marji, ROE, cari oran, buyume. Her ceyrek icin ceyrek sonu degil KAP "
        "aciklama zamani verilir (point-in-time)."
    )
    sema = {
        "type": "object",
        "properties": {
            "ticker": {"type": "string", "description": "Hisse kodu, or. 'TUPRS'."},
            "start": {"type": "string", "description": "Aciklama tarihi araliginin baslangici, YYYY-AA-GG."},
            "end": {"type": "string", "description": "Aciklama tarihi araliginin bitisi, YYYY-AA-GG."},
        },
        "required": ["ticker"],
    }

    def __init__(self, depo: VeriDeposu, hesaplayici: TemelHesaplayici) -> None:
        super().__init__(depo)
        self.hesaplayici = hesaplayici

    def calistir(self, ticker: str, start: str | None = None, end: str | None = None, **_: Any) -> dict[str, Any]:
        kod = self.depo.evren.hisse(ticker).kod
        ilk, son = self.depo.aralik_coz(start, end)
        secilen = self.hesaplayici.aciklananlar(kod, ilk, son)
        if secilen.empty:
            raise BulunamadiHatasi(f"{kod} icin {gun(ilk)} - {gun(son)} araliginda KAP'ta aciklanmis bilanco yok.")
        sanayi = self.hesaplayici.sanayi_mi(kod)
        ceyrekler = [self._satir(yil, ceyrek, s, sanayi) for (yil, ceyrek), s in secilen.iterrows()]
        uyarilar = []
        if not sanayi:
            uyarilar.append("Finans kurulusu: FAVOK marji ve Net Borc/FAVOK bu sirket turu icin uygulanmaz; "
                            "yerine net kar, ROE, ROA ve ozkaynak/varlik orani verilir.")
        return {
            "arac": self.ad, "hisse": kod, "sirket_turu": "sanayi_ticaret" if sanayi else "finans",
            "aciklama_araligi": {"baslangic": gun(ilk), "bitis": gun(son)},
            "aciklanan_ceyrek_sayisi": len(ceyrekler),
            "tarih_kurali": "Her ceyrek KAP'taki ilk 'Finansal Rapor' bildiriminin yayin zamaniyla eslenir; "
                            f"{gun(self.depo.kesim)} sonrasinda aciklanan bilancolar veri setinde yoktur.",
            "ceyrekler": ceyrekler, "not": UMS29_NOTU, "uyarilar": uyarilar,
        }

    @staticmethod
    def _satir(yil: int, ceyrek: int, s: pd.Series, sanayi: bool) -> dict[str, Any]:
        satir: dict[str, Any] = {
            "donem": _donem(yil, ceyrek), "donem_sonu": gun(s["donem_sonu"]),
            "kap_aciklama_zamani": pd.Timestamp(s["yayin_zamani"]).strftime("%Y-%m-%d %H:%M"),
            "net_kar_mn_tl": sayi(s["net_kar"] / MILYON, 0), "roe_yuzde": yuzde(s["roe"]), "roa_yuzde": yuzde(s["roa"]),
            "net_kar_yillik_degisim_yuzde": yuzde(s["net_kar_yillik_degisim"]),
        }
        if sanayi:
            satir.update({
                "hasilat_mn_tl": sayi(s["hasilat"] / MILYON, 0), "favok_mn_tl": sayi(s["favok"] / MILYON, 0),
                "favok_marji_yuzde": yuzde(s["favok_marji"]), "net_kar_marji_yuzde": yuzde(s["net_kar_marji"]),
                "net_borc_favok": sayi(s["net_borc_favok"]), "cari_oran": sayi(s["cari_oran"]),
                "borc_ozkaynak": sayi(s["borc_ozkaynak"]),
                "hasilat_yillik_degisim_yuzde": yuzde(s["hasilat_yillik_degisim"]),
                "isletme_nakit_akisi_mn_tl": sayi(s["isletme_nakit_akisi"] / MILYON, 0),
            })
        else:
            satir.update({
                "net_faiz_geliri_mn_tl": sayi(s["net_faiz_geliri"] / MILYON, 0),
                "ozkaynak_varlik_yuzde": yuzde(s["ozkaynak_varlik"]), "kredi_mevduat": sayi(s["kredi_mevduat"]),
            })
        return satir


class CalculateFundamentalChange(Arac):
    ad = "calculate_fundamental_change"
    aciklama = (
        "Bir hissenin her bilanco aciklamasinda temel gostergelerin onceki ceyrege ve gecen yila gore degisimini, "
        "aciklama sonrasi 1/5/20 gunluk getirileri ve XU100'e ve sektor sepetine gore anormal getirileri hesaplar. "
        "Iyilesen ve kotulesen ceyreklerin fiyat tepkisini karsilastirir. Tamamlanmamis getiri pencerelerini eksik veri olarak isaretler."
    )
    sema = {
        "type": "object",
        "properties": {
            "ticker": {"type": "string", "description": "Hisse kodu, or. 'TUPRS'."},
            "start": {"type": "string", "description": "Aciklama tarihi araliginin baslangici, YYYY-AA-GG."},
            "end": {"type": "string", "description": "Aciklama tarihi araliginin bitisi, YYYY-AA-GG."},
            "horizons": {"type": "array", "items": {"type": "integer"}, "description": "Getiri ufuklari (gun). Varsayilan [1,5,20]."},
        },
        "required": ["ticker"],
    }

    def __init__(self, depo: VeriDeposu, hesaplayici: TemelHesaplayici) -> None:
        super().__init__(depo)
        self.hesaplayici = hesaplayici

    def calistir(self, ticker: str, start: str | None = None, end: str | None = None,
                 horizons: list[int] | None = None, **_: Any) -> dict[str, Any]:
        hisse = self.depo.evren.hisse(ticker)
        kod = hisse.kod
        ufuklar = sorted({int(u) for u in (horizons or UFUKLAR)})
        if not ufuklar or min(ufuklar) < 1 or max(ufuklar) > 60:
            raise DogrulamaHatasi("'horizons' 1 ile 60 gun arasinda olmalidir.")
        ilk, son = self.depo.aralik_coz(start, end)
        secilen = self.hesaplayici.aciklananlar(kod, ilk, son)
        if secilen.empty:
            raise BulunamadiHatasi(f"{kod} icin {gun(ilk)} - {gun(son)} araliginda KAP'ta aciklanmis bilanco yok.")
        tam = self.hesaplayici.tablo(kod)
        sanayi = self.hesaplayici.sanayi_mi(kod)
        emsaller = [k for k in self.depo.evren.grup_uyeleri(hisse.grup) if k != kod]
        # Getiri pencereleri yalniz analiz tarihine ('end') kadarki fiyatlarla olculur; sonrasi kullanilmaz.
        fiyat = self.depo.kapanislar([kod, self.depo.evren.endeks_kod, *emsaller], bitis=son).dropna(subset=[kod])
        aciklamalar, eksikler = [], []
        for (yil, ceyrek), s in secilen.iterrows():
            kayit = self._degisim(tam, yil, ceyrek, s, sanayi)
            tepki, eksik = self._tepki(fiyat, kod, emsaller, pd.Timestamp(s["yayin_zamani"]), ufuklar)
            kayit["fiyat_tepkisi"] = tepki
            if eksik:
                eksikler.append({"donem": kayit["donem"], "kap_aciklama_zamani": kayit["kap_aciklama_zamani"],
                                 "tamamlanmayan_ufuklar_gun": eksik})
            aciklamalar.append(kayit)
        uyarilar = [
            "Nedensellik iddia edilemez: sonuclar yalnizca tarihsel birliktelik gosterir; 'iyi bilanco = fiyat artar' denemez.",
        ]
        if eksikler:
            uyarilar.append(
                f"{len(eksikler)} aciklamada bazi getiri pencereleri analiz tarihi ({gun(son)}) itibariyla "
                "tamamlanmadi; bu pencereler EKSIK VERI olarak isaretlendi ve ortalamalara katilmadi."
            )
        if not emsaller:
            uyarilar.append("Sektor sepeti kurulamadi (emsal grubunda baska hisse yok); sektore gore anormal getiri verilemedi.")
        if not sanayi:
            uyarilar.append("Finans kurulusu: FAVOK marji ve Net Borc/FAVOK uygulanmaz; siniflandirma net kar ve ROE degisimine gore yapildi.")
        ozet = self._karsilastirma(aciklamalar, ufuklar)
        for sinif, blok in ozet.items():
            uyari = az_ornek_uyarisi(blok["aciklama_sayisi"], f"'{sinif}' sinifindaki aciklama")
            if uyari:
                uyarilar.append(uyari)
        return {
            "arac": self.ad, "hisse": kod, "aciklama_araligi": {"baslangic": gun(ilk), "bitis": gun(son)},
            "aciklama_sayisi": len(aciklamalar),
            "siniflandirma_kurali": ("iyilesen = FAVOK marji onceki ceyrege gore artti VE Net Borc/FAVOK artmadi; "
                                     "kotulesen = ikisi de kotulesti; digerleri karisik." if sanayi else
                                     "iyilesen = net kar ve ROE onceki ceyrege gore artti; kotulesen = ikisi de azaldi; digerleri karisik."),
            "getiri_tanimi": "Baz = bilginin fiyata yansiyabilecegi ilk seanstan onceki son kapanis (bildirim 18:00'den sonra ya da "
                             "tatilde yayimlandiysa tepki izleyen islem gununde baslar). Anormal getiri = hisse getirisi - karsilastirma getirisi.",
            "sektor_sepeti": emsaller,
            "aciklamalar": aciklamalar,
            "sinif_karsilastirmasi": ozet,
            "eksik_veri": eksikler,
            "uyarilar": uyarilar,
        }

    @staticmethod
    def _degisim(tam: pd.DataFrame, yil: int, ceyrek: int, s: pd.Series, sanayi: bool) -> dict[str, Any]:
        konum = tam.index.get_loc((yil, ceyrek))
        onceki = tam.iloc[konum - 1] if konum >= 1 else None
        gecen_yil = tam.iloc[konum - 4] if konum >= 4 else None

        def fark(alan: str, kaynak: pd.Series | None) -> float | None:
            if kaynak is None or pd.isna(s[alan]) or pd.isna(kaynak[alan]):
                return None
            return float(s[alan] - kaynak[alan])

        kayit: dict[str, Any] = {"donem": _donem(yil, ceyrek),
                                 "kap_aciklama_zamani": pd.Timestamp(s["yayin_zamani"]).strftime("%Y-%m-%d %H:%M")}
        if sanayi:
            marj_c, marj_y = fark("favok_marji", onceki), fark("favok_marji", gecen_yil)
            borc_c, borc_y = fark("net_borc_favok", onceki), fark("net_borc_favok", gecen_yil)
            kayit.update({
                "favok_marji_yuzde": yuzde(s["favok_marji"]),
                "favok_marji_ceyreklik_degisim_puan": yuzde(marj_c), "favok_marji_yillik_degisim_puan": yuzde(marj_y),
                "net_borc_favok": sayi(s["net_borc_favok"]),
                "net_borc_favok_ceyreklik_degisim": sayi(borc_c), "net_borc_favok_yillik_degisim": sayi(borc_y),
                "hasilat_yillik_degisim_yuzde": yuzde(s["hasilat_yillik_degisim"]),
            })
            if marj_c is None or borc_c is None:
                kayit["sinif"] = "siniflandirilamadi"
            elif marj_c > 0 and borc_c <= 0:
                kayit["sinif"] = "iyilesen"
            elif marj_c < 0 and borc_c > 0:
                kayit["sinif"] = "kotulesen"
            else:
                kayit["sinif"] = "karisik"
        else:
            kar_c, roe_c = fark("net_kar", onceki), fark("roe", onceki)
            kayit.update({"roe_yuzde": yuzde(s["roe"]), "roe_ceyreklik_degisim_puan": yuzde(roe_c),
                          "net_kar_ceyreklik_degisim_yuzde": yuzde(s["net_kar_ceyreklik_degisim"]),
                          "net_kar_yillik_degisim_yuzde": yuzde(s["net_kar_yillik_degisim"])})
            if kar_c is None or roe_c is None:
                kayit["sinif"] = "siniflandirilamadi"
            elif kar_c > 0 and roe_c > 0:
                kayit["sinif"] = "iyilesen"
            elif kar_c < 0 and roe_c < 0:
                kayit["sinif"] = "kotulesen"
            else:
                kayit["sinif"] = "karisik"
        return kayit

    def _tepki(self, fiyat: pd.DataFrame, kod: str, emsaller: list[str], yayin: pd.Timestamp,
               ufuklar: list[int]) -> tuple[dict[str, Any], list[int]]:
        endeks = self.depo.evren.endeks_kod
        baz = self.hesaplayici.tepki_tabani(yayin, fiyat.index)
        tepki: dict[str, Any] = {"baz_kapanis_tarihi": gun(fiyat.index[baz]) if baz is not None else None}
        eksik: list[int] = []
        for ufuk in ufuklar:
            hisse_getiri = ileri_getiri(fiyat[kod], baz, ufuk) if baz is not None else None
            if hisse_getiri is None:
                eksik.append(ufuk)
                tepki[f"{ufuk}_gun"] = {"durum": "eksik_veri", "neden": "Getiri penceresi analiz tarihinde tamamlanmadi."}
                continue
            endeks_getiri = ileri_getiri(fiyat[endeks], baz, ufuk)
            emsal_getirileri = [g for e in emsaller if (g := ileri_getiri(fiyat[e], baz, ufuk)) is not None]
            sektor_getiri = float(np.mean(emsal_getirileri)) if emsal_getirileri else None
            tepki[f"{ufuk}_gun"] = {
                "getiri_yuzde": yuzde(hisse_getiri),
                "xu100_getiri_yuzde": yuzde(endeks_getiri),
                "xu100e_gore_anormal_puan": yuzde(hisse_getiri - endeks_getiri) if endeks_getiri is not None else None,
                "sektor_getiri_yuzde": yuzde(sektor_getiri),
                "sektore_gore_anormal_puan": yuzde(hisse_getiri - sektor_getiri) if sektor_getiri is not None else None,
            }
        return tepki, eksik

    @staticmethod
    def _karsilastirma(aciklamalar: list[dict[str, Any]], ufuklar: list[int]) -> dict[str, Any]:
        ozet: dict[str, Any] = {}
        for sinif in ("iyilesen", "karisik", "kotulesen"):
            grup = [a for a in aciklamalar if a["sinif"] == sinif]
            blok: dict[str, Any] = {"aciklama_sayisi": len(grup)}
            for ufuk in ufuklar:
                tamam = [a["fiyat_tepkisi"][f"{ufuk}_gun"] for a in grup if "getiri_yuzde" in a["fiyat_tepkisi"][f"{ufuk}_gun"]]
                endekse = [t["xu100e_gore_anormal_puan"] for t in tamam if t["xu100e_gore_anormal_puan"] is not None]
                sektore = [t["sektore_gore_anormal_puan"] for t in tamam if t["sektore_gore_anormal_puan"] is not None]
                blok[f"{ufuk}_gun"] = {
                    "tamamlanan": len(tamam),
                    "ortalama_xu100e_gore_anormal_puan": sayi(float(np.mean(endekse))) if endekse else None,
                    "ortalama_sektore_gore_anormal_puan": sayi(float(np.mean(sektore))) if sektore else None,
                    "pozitif_anormal_sayisi": int(sum(1 for d in endekse if d > 0)),
                }
            ozet[sinif] = blok
        return ozet
