"""Ceyreklik mali tablo kalemlerinden oranlari ve KAP yayin zamanlarini ureten hesaplayici."""
from __future__ import annotations

import numpy as np
import pandas as pd

from econllm.hatalar import BulunamadiHatasi
from econllm.veri.depo import VeriDeposu

# Is Yatirim kalem kodlari (sanayi/ticaret sirketleri, mali grup 1)
SANAYI_STOK = {"nakit": "1AA", "finansal_yatirim": "1AB", "donen_varlik": "1A", "stok": "1AF", "toplam_varlik": "1BL",
               "kv_yukumluluk": "2A", "kv_finansal_borc": "2AA", "uv_finansal_borc": "2BA", "ozkaynak": "2N",
               "ana_ortaklik_ozkaynak": "2O", "odenmis_sermaye": "2OA"}
SANAYI_AKIM = {"hasilat": "3C", "brut_kar": "3D", "pazarlama_gideri": "3DA", "genel_yonetim_gideri": "3DB",
               "arge_gideri": "3DC", "faaliyet_kari": "3DF", "amortisman": "4B", "net_kar": "3L",
               "ana_ortaklik_net_kar": "3Z", "isletme_nakit_akisi": "4C"}
# Finans kuruluslari (mali grup 2/3)
FINANS_STOK = {"toplam_varlik": "1Z", "ozkaynak": "2O", "ana_ortaklik_ozkaynak": "2O", "krediler": "1AF", "mevduat": "2A"}
FINANS_AKIM = {"net_faiz_geliri": "3C", "faaliyet_geliri": "3CE", "net_kar": "3Z", "ana_ortaklik_net_kar": "3Z"}


class TemelHesaplayici:
    """Bir hissenin ceyrek bazli temel gostergelerini, kamuya aciklandigi zamanla birlikte verir."""

    def __init__(self, depo: VeriDeposu) -> None:
        self.depo = depo
        self._onbellek: dict[str, pd.DataFrame] = {}

    def tablo(self, kod: str) -> pd.DataFrame:
        """Indeks: (yil, ceyrek). 'yayin_zamani' KAP'taki ilk Finansal Rapor bildiriminin zamanidir."""
        if kod not in self._onbellek:
            self._onbellek[kod] = self._uret(kod)
        return self._onbellek[kod]

    def sanayi_mi(self, kod: str) -> bool:
        return str(self.depo.bilanco(kod)["mali_grup"].iloc[0]) == "1"

    def _uret(self, kod: str) -> pd.DataFrame:
        ham = self.depo.bilanco(kod)
        if ham.empty:
            raise BulunamadiHatasi(f"{kod} icin mali tablo verisi yok.")
        sanayi = self.sanayi_mi(kod)
        stok_harita, akim_harita = (SANAYI_STOK, SANAYI_AKIM) if sanayi else (FINANS_STOK, FINANS_AKIM)
        genis = ham.assign(ceyrek=ham["ay"] // 3).pivot_table(index=["yil", "ceyrek"], columns="kalem_kodu", values="deger", aggfunc="first").sort_index()
        t = pd.DataFrame(index=genis.index)
        for ad, kalem in stok_harita.items():
            t[ad] = genis[kalem] if kalem in genis.columns else np.nan
        for ad, kalem in akim_harita.items():
            kumulatif = genis[kalem] if kalem in genis.columns else pd.Series(np.nan, index=genis.index)
            t[ad] = self._ceyreklik(kumulatif)
        t = self._sanayi_oranlari(t) if sanayi else self._finans_oranlari(t)
        t["net_kar_ttm"] = t["ana_ortaklik_net_kar"].rolling(4, min_periods=4).sum()
        t["roe"] = t["net_kar_ttm"] / t["ana_ortaklik_ozkaynak"]
        t["roa"] = t["net_kar_ttm"] / t["toplam_varlik"]
        t["net_kar_yillik_degisim"] = self._degisim(t["net_kar"], 4)
        t["net_kar_ceyreklik_degisim"] = self._degisim(t["net_kar"], 1)
        t["yayin_zamani"] = self._yayin_zamanlari(kod, t.index)
        t["donem_sonu"] = [pd.Timestamp(year=y, month=c * 3, day=1) + pd.offsets.MonthEnd(0) for y, c in t.index]
        return t

    @staticmethod
    def _ceyreklik(kumulatif: pd.Series) -> pd.Series:
        """Yil basindan beri birikimli (YTD) tutari tek ceyrek tutarina cevirir."""
        onceki = kumulatif.groupby(level="yil").shift(1)
        ceyrek_no = kumulatif.index.get_level_values("ceyrek")
        return pd.Series(np.where(ceyrek_no == 1, kumulatif, kumulatif - onceki), index=kumulatif.index)

    @staticmethod
    def _degisim(seri: pd.Series, geri: int) -> pd.Series:
        onceki = seri.shift(geri)
        return (seri - onceki) / onceki.abs().replace(0, np.nan)

    def _sanayi_oranlari(self, t: pd.DataFrame) -> pd.DataFrame:
        t["favok"] = t["brut_kar"] + t["pazarlama_gideri"] + t["genel_yonetim_gideri"] + t["arge_gideri"].fillna(0) + t["amortisman"]
        t["favok_marji"] = t["favok"] / t["hasilat"].replace(0, np.nan)
        t["net_kar_marji"] = t["net_kar"] / t["hasilat"].replace(0, np.nan)
        t["favok_ttm"] = t["favok"].rolling(4, min_periods=4).sum()
        t["net_borc"] = t["kv_finansal_borc"] + t["uv_finansal_borc"] - t["nakit"] - t["finansal_yatirim"].fillna(0)
        t["net_borc_favok"] = (t["net_borc"] / t["favok_ttm"]).where(t["favok_ttm"] > 0)
        t["cari_oran"] = t["donen_varlik"] / t["kv_yukumluluk"].replace(0, np.nan)
        t["likidite_orani"] = (t["donen_varlik"] - t["stok"].fillna(0)) / t["kv_yukumluluk"].replace(0, np.nan)
        t["borc_ozkaynak"] = (t["kv_finansal_borc"] + t["uv_finansal_borc"]) / t["ozkaynak"].replace(0, np.nan)
        t["nakit_donusumu"] = t["isletme_nakit_akisi"] / t["net_kar"].replace(0, np.nan)
        t["hasilat_yillik_degisim"] = self._degisim(t["hasilat"], 4)
        t["hasilat_ceyreklik_degisim"] = self._degisim(t["hasilat"], 1)
        t["favok_yillik_degisim"] = self._degisim(t["favok"], 4)
        t["favok_ceyreklik_degisim"] = self._degisim(t["favok"], 1)
        return t

    def _finans_oranlari(self, t: pd.DataFrame) -> pd.DataFrame:
        t["net_faiz_geliri_yillik_degisim"] = self._degisim(t["net_faiz_geliri"], 4)
        t["kredi_mevduat"] = t["krediler"] / t["mevduat"].replace(0, np.nan)
        t["ozkaynak_varlik"] = t["ozkaynak"] / t["toplam_varlik"].replace(0, np.nan)
        return t

    def _yayin_zamanlari(self, kod: str, indeks: pd.MultiIndex) -> list[pd.Timestamp | pd.NaT]:
        kap = self.depo.kap_tarihleri(kod)
        ilk = kap.groupby(["yil", "ceyrek"])["yayin_zamani"].min() if not kap.empty else pd.Series(dtype="datetime64[ns]")
        return [ilk.get((y, c), pd.NaT) for y, c in indeks]

    def aciklananlar(self, kod: str, ilk: pd.Timestamp, son: pd.Timestamp) -> pd.DataFrame:
        """KAP yayin zamani [ilk, son] araligina dusen ceyrekler (yalniz o tarihte kamuya acik olanlar)."""
        t = self.tablo(kod)
        son_an = son + pd.Timedelta(days=1)
        return t[(t["yayin_zamani"] >= ilk) & (t["yayin_zamani"] < son_an)].sort_values("yayin_zamani")

    def tepki_tabani(self, yayin: pd.Timestamp, takvim: pd.DatetimeIndex) -> int | None:
        """Bilginin fiyata yansiyabilecegi ilk seanstan ONCEKI son kapanisin takvimdeki konumu.

        Bildirim seans kapanisindan (18:00) once ve islem gununde yayimlandiysa ilk tepki gunu ayni gun,
        aksi halde izleyen ilk islem gunudur.
        """
        gun_basi = yayin.normalize()
        ayni_gun = gun_basi in takvim and yayin.hour < 18
        aday = gun_basi if ayni_gun else gun_basi + pd.Timedelta(days=1)
        konum = int(takvim.searchsorted(aday, side="left"))
        if konum >= len(takvim) or konum == 0:
            return None
        return konum - 1
