"""Olay tabanli gecmis testi motoru: sinyal listesinden performans olculeri uretir."""
from __future__ import annotations

from typing import Any

import numpy as np
import pandas as pd

from econllm.araclar.ortak import az_ornek_uyarisi, gun, ileri_getiri, sayi, yuzde
from econllm.ayarlar import TEK_YON_KAYMA, TEK_YON_MALIYET
from econllm.veri.depo import VeriDeposu

SINYAL_KAYDIRMA = 1  # sinyal t gunu kapanisinda olusur, isleme t+1 kapanisinda girilir


class BacktestMotoru:
    """Her sinyal icin: t+1 kapanisinda giris, 'ufuk' islem gunu sonra kapanista cikis.

    Varsayimlar (ciktiya da yazilir): gidis-donus maliyeti = 2 x (komisyon + kayma);
    islemler tarih sirasiyla art arda bilesiklenir (ayni anda acik islemler ardisik sayilir).
    """

    def __init__(self, depo: VeriDeposu) -> None:
        self.depo = depo
        self.gidis_donus_maliyet = 2 * (TEK_YON_MALIYET + TEK_YON_KAYMA)

    def islemler(self, sinyaller: list[dict[str, Any]], ufuk: int, bitis: pd.Timestamp) -> tuple[list[dict[str, Any]], int]:
        """Tamamlanan islemleri ve (ileri verisi yetmedigi icin) disarida kalan sinyal sayisini dondurur."""
        endeks = self.depo.fiyat(self.depo.evren.endeks_kod, bitis=bitis)["kapanis"]
        tamam: list[dict[str, Any]] = []
        eksik = 0
        fiyatlar: dict[str, pd.Series] = {}
        for sinyal in sinyaller:
            kod = sinyal["hisse"]
            if kod not in fiyatlar:
                fiyatlar[kod] = self.depo.fiyat(kod, bitis=bitis)["kapanis"]
            seri = fiyatlar[kod]
            if sinyal["tarih"] not in seri.index:
                eksik += 1
                continue
            giris = seri.index.get_loc(sinyal["tarih"]) + SINYAL_KAYDIRMA
            brut = ileri_getiri(seri, giris, ufuk)
            if brut is None:
                eksik += 1
                continue
            giris_gunu, cikis_gunu = seri.index[giris], seri.index[giris + ufuk]
            endeks_getiri = None
            if giris_gunu in endeks.index and cikis_gunu in endeks.index:
                endeks_getiri = float(endeks.at[cikis_gunu] / endeks.at[giris_gunu] - 1)
            tamam.append({
                "sinyal_tarihi": sinyal["tarih"], "hisse": kod, "giris": giris_gunu, "cikis": cikis_gunu,
                "brut": brut, "net": brut - self.gidis_donus_maliyet, "endeks": endeks_getiri,
            })
        return tamam, eksik

    def performans(self, islemler: list[dict[str, Any]], ufuk: int) -> dict[str, Any]:
        if not islemler:
            return {"islem_sayisi": 0, "uyari": "Tamamlanmis islem yok; performans hesaplanamadi."}
        sirali = sorted(islemler, key=lambda i: i["giris"])
        net = np.array([i["net"] for i in sirali], dtype=float)
        brut = np.array([i["brut"] for i in sirali], dtype=float)
        endeks = np.array([i["endeks"] for i in sirali if i["endeks"] is not None], dtype=float)
        egri = np.cumprod(1 + net)
        zirve = np.maximum.accumulate(np.concatenate([[1.0], egri]))[1:]
        azami_dusus = float(((egri - zirve) / zirve).min())
        sapma = float(net.std(ddof=1)) if len(net) > 1 else 0.0
        sharpe = float(net.mean() / sapma * np.sqrt(252 / ufuk)) if sapma > 0 else None
        sonuc = {
            "islem_sayisi": int(len(net)),
            "ortalama_brut_getiri_yuzde": yuzde(float(brut.mean())),
            "ortalama_net_getiri_yuzde": yuzde(float(net.mean())),
            "medyan_net_getiri_yuzde": yuzde(float(np.median(net))),
            "kazanma_orani_yuzde": yuzde(float((net > 0).mean())),
            "bilesik_net_getiri_yuzde": yuzde(float(egri[-1] - 1)),
            "azami_dusus_yuzde": yuzde(azami_dusus),
            "sharpe": sayi(sharpe),
            "xu100_ayni_pencere_ortalama_yuzde": yuzde(float(endeks.mean())) if len(endeks) else None,
            "xu100_farki_puan": yuzde(float(net.mean() - endeks.mean())) if len(endeks) else None,
        }
        uyari = az_ornek_uyarisi(len(net), "islem")
        if uyari:
            sonuc["uyari"] = uyari
        return sonuc

    def al_tut(self, kod: str, baslangic: pd.Timestamp, bitis: pd.Timestamp) -> float | None:
        seri = self.depo.fiyat(kod, baslangic, bitis)["kapanis"].dropna()
        if len(seri) < 2:
            return None
        return float(seri.iloc[-1] / seri.iloc[0] - 1)

    def varsayimlar(self) -> dict[str, Any]:
        return {
            "sinyal_kaydirma_gun": SINYAL_KAYDIRMA,
            "giris_cikis": "Sinyal t gunu kapanisinda olusur; giris t+1 kapanisi, cikis ufuk kadar islem gunu sonra kapanis.",
            "tek_yon_komisyon_yuzde": yuzde(TEK_YON_MALIYET),
            "tek_yon_kayma_yuzde": yuzde(TEK_YON_KAYMA),
            "gidis_donus_maliyet_yuzde": yuzde(self.gidis_donus_maliyet),
        }

    @staticmethod
    def islem_kaydi(islemler: list[dict[str, Any]], azami: int = 8) -> list[dict[str, Any]]:
        """Islem gunlugunun son 'azami' satiri (tam gunluk iz kaydinda saklanir)."""
        return [
            {"sinyal": gun(i["sinyal_tarihi"]), "hisse": i["hisse"], "giris": gun(i["giris"]),
             "cikis": gun(i["cikis"]), "net_getiri_yuzde": yuzde(i["net"])}
            for i in sorted(islemler, key=lambda i: i["giris"])[-azami:]
        ]
