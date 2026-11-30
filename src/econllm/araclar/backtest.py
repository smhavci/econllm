"""run_backtest araci: kural tabanli stratejileri gecmis veride dogrular."""
from __future__ import annotations

from typing import Any

import numpy as np
import pandas as pd

from econllm.araclar.backtest_motoru import SINYAL_KAYDIRMA, BacktestMotoru
from econllm.araclar.olaylar import OLAYLAR
from econllm.araclar.ortak import Arac, az_ornek_uyarisi, gun, ileri_getiri, yuzde
from econllm.araclar.sektor import EmsalCozucu, SektorAnalizcisi
from econllm.araclar.takvim import OruntuTanimi, OruntuTestcisi
from econllm.araclar.teknik import DetectReversalEvents
from econllm.hatalar import DogrulamaHatasi
from econllm.veri.depo import VeriDeposu

STRATEJILER = ["sector_laggard_catch_up", "technical_event", "weekday_pattern"]
ASGARI_ESIK_PUAN = 1.0
VARSAYILAN_ESIK_PUAN = 5.0


class RunBacktest(Arac):
    ad = "run_backtest"
    aciklama = (
        "Bir kurali gecmis veride test eder ve performans + olay ozetini verir. Stratejiler: "
        "'sector_laggard_catch_up' (sektor medyaninin gerisinde kalan hisse sonraki 5/10/20 gunde farki kapatti mi; "
        "isabet orani ve yanlis pozitifler), 'technical_event' (bir teknik olaydan sonra islem), "
        "'weekday_pattern' (haftanin gunu oruntusu). Islem maliyeti ve kayma dahildir; XU100 ve al-tut ile karsilastirir. "
        "Guclu bir sonuc (aday etiketi) vermeden ONCE cagrilmalidir."
    )
    sema = {
        "type": "object",
        "properties": {
            "strategy": {"type": "string", "enum": STRATEJILER, "description": "Test edilecek strateji."},
            "ticker": {"type": "string", "description": "Odak hisse, or. 'MAVI'."},
            "sector": {"type": "string", "description": "sector_laggard_catch_up icin sektor adi."},
            "tickers": {"type": "array", "items": {"type": "string"}, "description": "sector_laggard_catch_up icin emsal hisseler."},
            "start": {"type": "string", "description": "Test donemi baslangici, YYYY-AA-GG."},
            "end": {"type": "string", "description": "Test donemi bitisi, YYYY-AA-GG."},
            "horizons": {"type": "array", "items": {"type": "integer"}, "description": "Elde tutma sureleri (gun). Varsayilan [5,10,20]."},
            "lookback": {"type": "integer", "description": "Geride kalma olcum penceresi (gun). Varsayilan 20."},
            "min_lag": {"type": "number", "description": "Geride kalma esigi (yuzde puan, pozitif sayi). Verilmezse odak hissenin bitis tarihindeki farki kullanilir."},
            "event_type": {"type": "string", "enum": list(OLAYLAR), "description": "technical_event icin olay turu."},
            "condition_days": {"type": "array", "items": {"type": "string"}, "description": "weekday_pattern icin kosul gunleri."},
            "condition_direction": {"type": "string", "enum": ["down", "up"]},
            "target_days": {"type": "array", "items": {"type": "string"}, "description": "weekday_pattern icin hedef gunler."},
            "target_direction": {"type": "string", "enum": ["down", "up"]},
        },
        "required": ["strategy"],
    }

    def __init__(self, depo: VeriDeposu, olay_araci: DetectReversalEvents) -> None:
        super().__init__(depo)
        self.motor = BacktestMotoru(depo)
        self.olay_araci = olay_araci

    def calistir(self, strategy: str, start: str | None = None, end: str | None = None,
                 horizons: list[int] | None = None, **p: Any) -> dict[str, Any]:
        if strategy not in STRATEJILER:
            raise DogrulamaHatasi(f"'{strategy}' bilinen bir strateji degil.", ayrinti={"gecerli": STRATEJILER})
        ilk, son = self.depo.aralik_coz(start, end)
        ufuklar = sorted({int(u) for u in (horizons or [5, 10, 20])})
        if not ufuklar or min(ufuklar) < 1 or max(ufuklar) > 60:
            raise DogrulamaHatasi("'horizons' 1 ile 60 gun arasinda olmalidir.")
        if strategy == "sector_laggard_catch_up":
            govde = self._geride_kalan(ilk, son, ufuklar, p)
        elif strategy == "technical_event":
            govde = self._teknik_olay(ilk, son, ufuklar, p)
        else:
            govde = self._haftanin_gunu(ilk, son, p)
        return {"arac": self.ad, "strateji": strategy, "test_donemi": {"baslangic": gun(ilk), "bitis": gun(son)},
                **govde, "varsayimlar": self.motor.varsayimlar(),
                "sinir": "Gecmis test sonucu gelecek getiriyi garanti etmez."}

    def _kiyas(self, kodlar: list[str], ilk: pd.Timestamp, son: pd.Timestamp) -> dict[str, Any]:
        endeks = self.motor.al_tut(self.depo.evren.endeks_kod, ilk, son)
        return {"xu100_al_tut_getiri_yuzde": yuzde(endeks),
                "al_tut_getiri_yuzde": {k: yuzde(self.motor.al_tut(k, ilk, son)) for k in kodlar}}

    def _ufuk_performanslari(self, sinyaller: list[dict[str, Any]], ufuklar: list[int], son: pd.Timestamp) -> tuple[dict[str, Any], dict[int, list[dict[str, Any]]]]:
        bloklar: dict[str, Any] = {}
        islemler: dict[int, list[dict[str, Any]]] = {}
        for ufuk in ufuklar:
            tamam, eksik = self.motor.islemler(sinyaller, ufuk, son)
            islemler[ufuk] = tamam
            bloklar[f"{ufuk}_gun"] = {**self.motor.performans(tamam, ufuk), "istatistik_disi_sinyal": eksik}
        return bloklar, islemler

    def _geride_kalan(self, ilk: pd.Timestamp, son: pd.Timestamp, ufuklar: list[int], p: dict[str, Any]) -> dict[str, Any]:
        etiket, kodlar = EmsalCozucu(self.depo).coz(p.get("sector"), p.get("tickers"))
        pencere = int(p.get("lookback") or 20)
        odak = self.depo.evren.hisse(p["ticker"]).kod if p.get("ticker") else None
        if odak and odak not in kodlar:
            raise DogrulamaHatasi(f"{odak}, verilen emsal grubunda ({', '.join(kodlar)}) yok.")
        analizci = SektorAnalizcisi(self.depo)
        if p.get("min_lag") is not None:
            esik, esik_kaynagi = abs(float(p["min_lag"])), "kullanici parametresi"
        elif odak:
            _, fark = analizci.fark_serisi(kodlar, pencere, son)
            guncel = abs(float(fark[odak].iloc[-1])) * 100
            esik = max(round(guncel, 2), ASGARI_ESIK_PUAN)
            esik_kaynagi = f"{odak} hissesinin {gun(fark.index[-1])} tarihindeki medyana farki (en az {ASGARI_ESIK_PUAN} puan)"
        else:
            esik, esik_kaynagi = VARSAYILAN_ESIK_PUAN, "varsayilan"
        sinyaller = analizci.geride_kalma_olaylari(kodlar, pencere, esik, ilk, son, odak)
        performans, _ = self._ufuk_performanslari(sinyaller, ufuklar, son)
        kapanis = self.depo.kapanislar(kodlar, bitis=son).dropna(how="any")
        yakalama: dict[str, Any] = {}
        for ufuk in ufuklar:
            goreli: list[float] = []
            for s in sinyaller:
                giris = kapanis.index.get_loc(s["tarih"]) + SINYAL_KAYDIRMA
                hisse_g = ileri_getiri(kapanis[s["hisse"]], giris, ufuk)
                emsal_g = [g for k in kodlar if k != s["hisse"] and (g := ileri_getiri(kapanis[k], giris, ufuk)) is not None]
                if hisse_g is not None and emsal_g:
                    goreli.append(hisse_g - float(np.median(emsal_g)))
            dizi = np.asarray(goreli, dtype=float)
            kapanan = int((dizi > 0).sum()) if len(dizi) else 0
            yakalama[f"{ufuk}_gun"] = {
                "tamamlanan_olay": int(len(dizi)),
                "farki_kapatan_olay": kapanan,
                "yanlis_pozitif_geride_kalmaya_devam": int(len(dizi) - kapanan),
                "isabet_orani_yuzde": yuzde(kapanan / len(dizi)) if len(dizi) else None,
                "yanlis_pozitif_orani_yuzde": yuzde((len(dizi) - kapanan) / len(dizi)) if len(dizi) else None,
                "medyan_goreli_getiri_puan": yuzde(float(np.median(dizi))) if len(dizi) else None,
                "ortalama_goreli_getiri_puan": yuzde(float(dizi.mean())) if len(dizi) else None,
            }
        uyarilar = [u for u in [az_ornek_uyarisi(len(sinyaller), "geride kalma olayi")] if u]
        if len(kodlar) < 3:
            uyarilar.append(f"Emsal grubu kucuk ({len(kodlar)} hisse).")
        return {
            "sektor": etiket, "emsaller": kodlar, "odak_hisse": odak,
            "kural": f"Hissenin {pencere} gunluk getirisi sektor medyaninin en az {esik} puan altina YENI dustugunde olay olusur; "
                     "sonraki N gunde hisse emsallerinin medyanindan iyi getiri sagladiysa 'farki kapatti' sayilir.",
            "geride_kalma_esigi_puan": esik, "esik_kaynagi": esik_kaynagi,
            "olay_sayisi": len(sinyaller),
            "olay_tarihleri": [f"{gun(s['tarih'])} {s['hisse']} ({yuzde(s['fark'])} puan)" for s in sinyaller][-12:],
            "yakalama_sonuclari": yakalama,
            "strateji_performansi": performans,
            "karsilastirma": self._kiyas([odak] if odak else kodlar, ilk, son),
            "uyarilar": uyarilar,
        }

    def _teknik_olay(self, ilk: pd.Timestamp, son: pd.Timestamp, ufuklar: list[int], p: dict[str, Any]) -> dict[str, Any]:
        if not p.get("ticker") or not p.get("event_type"):
            raise DogrulamaHatasi("'technical_event' icin 'ticker' ve 'event_type' zorunludur.")
        kod = self.depo.evren.hisse(p["ticker"]).kod
        if p["event_type"] not in OLAYLAR:
            raise DogrulamaHatasi(f"'{p['event_type']}' bilinen bir olay turu degil.", ayrinti={"gecerli": list(OLAYLAR)})
        tanim = OLAYLAR[p["event_type"]]
        tarihler, _, _ = self.olay_araci.olay_tarihleri(kod, tanim, ilk, son)
        sinyaller = [{"tarih": t, "hisse": kod} for t in tarihler]
        performans, _ = self._ufuk_performanslari(sinyaller, ufuklar, son)
        uyarilar = [u for u in [az_ornek_uyarisi(len(sinyaller), "sinyal")] if u]
        if tanim.beklenen_yon == -1:
            uyarilar.append("Bu olay dusus beklentisi tasir; performans yine de ALIM islemi olarak olculmustur (aciga satis yok).")
        return {"hisse": kod, "olay_turu": p["event_type"], "kural": f"{tanim.aciklama}; olaydan sonraki gun kapanista alim.",
                "sinyal_sayisi": len(sinyaller), "strateji_performansi": performans,
                "karsilastirma": self._kiyas([kod], ilk, son), "uyarilar": uyarilar}

    def _haftanin_gunu(self, ilk: pd.Timestamp, son: pd.Timestamp, p: dict[str, Any]) -> dict[str, Any]:
        gerekli = ["ticker", "condition_days", "condition_direction", "target_days", "target_direction"]
        eksik = [g for g in gerekli if not p.get(g)]
        if eksik:
            raise DogrulamaHatasi(f"'weekday_pattern' icin eksik parametre: {eksik}.")
        kod = self.depo.evren.hisse(p["ticker"]).kod
        oruntu = OruntuTanimi(p["condition_days"], p["condition_direction"], p["target_days"], p["target_direction"])
        testci = OruntuTestcisi(self.depo, kod, oruntu)
        ozet = testci.donem(ilk, son)
        return {"hisse": kod, "oruntu": oruntu.metin(),
                "kural": "Kosul gerceklesen haftalarda son kosul gunu kapanisinda giris, son hedef gunu kapanisinda cikis.",
                "sinyal_sayisi": ozet["kosul_gerceklesme_sayisi"],
                "strateji_performansi": {"kosul_sonrasi_hedef": ozet["kosul_sonrasi_hedef"], "kosulsuz_hedef": ozet["kosulsuz_hedef"],
                                         "t_istatistigi": ozet["t_istatistigi"], "degerlendirme": ozet["degerlendirme"]},
                "karsilastirma": self._kiyas([kod], ilk, son),
                "uyarilar": ["Coklu test riski: tek bir oruntunun gecmiste calismasi kalici oldugunu gostermez."]}
