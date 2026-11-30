"""Senaryo 3: gosterge durumu ve teknik donus olaylari."""
from __future__ import annotations

from typing import Any

import numpy as np
import pandas as pd

from econllm.araclar.olaylar import OLAYLAR, OlayTanimi, olay_gunleri
from econllm.araclar.ortak import Arac, az_ornek_uyarisi, gun, ileri_getiri, sayi, yuzde
from econllm.gostergeler.tablo import PARAMETRELER, GostergeTablosu
from econllm.gostergeler.temel import sma
from econllm.hatalar import DogrulamaHatasi
from econllm.veri.depo import VeriDeposu

VARSAYILAN_UFUKLAR = [1, 3, 5, 10]
KOSULLAR = {
    "rsi_dibi_ve_yuksek_hacim": ("RSI dip bolgesinde VE hacim yuksek", ["rsi_dip_bolgesi", "yuksek_hacim"]),
    "supertrend_dusus_ve_bulut_alti": ("Supertrend dusus yonunde VE fiyat Ichimoku bulutunun altinda", ["st_dusus", "bulut_alti"]),
    "yalniz_rsi_dibi": ("RSI dip bolgesinde", ["rsi_dip_bolgesi"]),
    "yalniz_yuksek_hacim": ("Hacim yuksek", ["yuksek_hacim"]),
}


class OlayIstatistikcisi:
    """Bir olay listesinin ileri getirilerini ozetler; tamamlanmamis olaylari ayirir."""

    def __init__(self, kapanis: pd.Series, beklenen_yon: int) -> None:
        self.kapanis = kapanis
        self.yon = beklenen_yon

    def ozet(self, tarihler: list[pd.Timestamp], ufuklar: list[int]) -> dict[str, Any]:
        sonuc: dict[str, Any] = {"olay_sayisi": len(tarihler)}
        if not tarihler:
            return sonuc
        sonuc["ufuklar"] = {}
        for ufuk in ufuklar:
            getiriler = [
                deger for tarih in tarihler
                if (deger := ileri_getiri(self.kapanis, self.kapanis.index.get_loc(tarih), ufuk)) is not None
            ]
            dizi = np.asarray(getiriler, dtype=float)
            basarili = int((dizi * self.yon > 0).sum()) if len(dizi) else 0
            sonuc["ufuklar"][f"{ufuk}_gun"] = {
                "tamamlanan_olay": int(len(dizi)),
                "basarili": basarili,
                "basarisiz": int(len(dizi) - basarili),
                "basari_orani_yuzde": yuzde(basarili / len(dizi)) if len(dizi) else None,
                "ortalama_getiri_yuzde": yuzde(float(dizi.mean())) if len(dizi) else None,
                "medyan_getiri_yuzde": yuzde(float(np.median(dizi))) if len(dizi) else None,
            }
        return sonuc

    def eksik_olaylar(self, tarihler: list[pd.Timestamp], ufuklar: list[int]) -> list[dict[str, Any]]:
        """Ileri getirisi en az bir ufukta tamamlanmamis olaylar ve hangi ufuklarin eksik oldugu."""
        liste = []
        for tarih in tarihler:
            konum = self.kapanis.index.get_loc(tarih)
            eksik = [u for u in ufuklar if ileri_getiri(self.kapanis, konum, u) is None]
            if eksik:
                liste.append({"olay_tarihi": gun(tarih), "tamamlanmayan_ufuklar_gun": eksik})
        return liste


class PiyasaRejimi:
    """XU100'e gore yon ve oynaklik rejimi (her gun yalniz o gune kadarki veriyle)."""

    def __init__(self, depo: VeriDeposu) -> None:
        kapanis = depo.fiyat(depo.evren.endeks_kod)["kapanis"]
        self.yukselen = kapanis > sma(kapanis, 50)
        oynaklik = kapanis.pct_change().rolling(20, min_periods=20).std()
        self.yuksek_oynaklik = oynaklik > oynaklik.rolling(252, min_periods=60).median()
        self.gecerli = sma(kapanis, 50).notna() & oynaklik.rolling(252, min_periods=60).median().notna()

    def ayir(self, tarihler: list[pd.Timestamp]) -> dict[str, list[pd.Timestamp]]:
        gruplar: dict[str, list[pd.Timestamp]] = {"xu100_yukselen": [], "xu100_dusen": [], "yuksek_oynaklik": [], "dusuk_oynaklik": []}
        for tarih in tarihler:
            if tarih not in self.gecerli.index or not bool(self.gecerli.at[tarih]):
                continue
            gruplar["xu100_yukselen" if bool(self.yukselen.at[tarih]) else "xu100_dusen"].append(tarih)
            gruplar["yuksek_oynaklik" if bool(self.yuksek_oynaklik.at[tarih]) else "dusuk_oynaklik"].append(tarih)
        return gruplar


class CalculateIndicators(Arac):
    ad = "calculate_indicators"
    aciklama = (
        "Bir hissenin belirli bir tarihteki teknik gosterge degerlerini ve durumlarini hesaplar: SMA, EMA, KAMA, RSI, "
        "MACD, Bollinger, ATR, Supertrend, Ichimoku. Teknik analiz sorularinda olay taramasindan ONCE cagrilir."
    )
    sema = {
        "type": "object",
        "properties": {
            "ticker": {"type": "string", "description": "Hisse kodu, or. 'ASELS'."},
            "start": {"type": "string", "description": "Donem baslangici, YYYY-AA-GG. Varsayilan 2024-01-01."},
            "end": {"type": "string", "description": "Gostergelerin okunacagi tarih, YYYY-AA-GG. Varsayilan 2026-09-10."},
        },
        "required": ["ticker"],
    }

    def __init__(self, depo: VeriDeposu, tablolar: GostergeTablosu) -> None:
        super().__init__(depo)
        self.tablolar = tablolar

    def calistir(self, ticker: str, start: str | None = None, end: str | None = None, **_: Any) -> dict[str, Any]:
        kod = self.depo.evren.hisse(ticker).kod
        ilk, son = self.depo.aralik_coz(start, end)
        tablo = self.tablolar.hesapla(kod)
        donem = tablo[(tablo.index >= ilk) & (tablo.index <= son)]
        if donem.empty:
            raise DogrulamaHatasi(f"{kod} icin {gun(ilk)} - {gun(son)} araliginda islem gunu yok.")
        s = donem.iloc[-1]
        bulut = {1.0: "bulutun_ustunde", 0.0: "bulutun_icinde", -1.0: "bulutun_altinda"}.get(s["bulut_konum"], "hesaplanamadi")
        return {
            "arac": self.ad,
            "hisse": kod,
            "donem": {"baslangic": gun(donem.index[0]), "bitis": gun(donem.index[-1]), "islem_gunu": int(len(donem))},
            "gosterge_tarihi": gun(donem.index[-1]),
            "kapanis": sayi(s["kapanis"]),
            "trend": {"sma20": sayi(s["sma20"]), "sma50": sayi(s["sma50"]), "ema20": sayi(s["ema20"]),
                      "kama": sayi(s["kama"]), "kama_egim_5gun_yuzde": yuzde(s["kama_egim"]),
                      "kapanis_kama_ustunde": bool(s["kapanis"] > s["kama"]) if pd.notna(s["kama"]) else None},
            "momentum": {"rsi14": sayi(s["rsi"]), "macd": sayi(s["macd"]), "macd_sinyal": sayi(s["macd_sinyal"]),
                         "rsi_dip_bolgesinde": bool(s["rsi_dip_bolgesi"]), "rsi_tepe_bolgesinde": bool(s["rsi_tepe_bolgesi"])},
            "oynaklik": {"bollinger_alt": sayi(s["boll_alt"]), "bollinger_orta": sayi(s["boll_orta"]),
                         "bollinger_ust": sayi(s["boll_ust"]), "bant_genisligi_yuzde": yuzde(s["boll_genislik"]),
                         "atr14": sayi(s["atr"])},
            "trend_durumu": {"supertrend": "yukselis" if s["st_yon"] == 1 else "dusus" if s["st_yon"] == -1 else "hesaplanamadi",
                             "ichimoku": bulut},
            "hacim": {"hacim_z_skoru": sayi(s["hacim_z"]), "yuksek_hacim": bool(s["yuksek_hacim"])},
            "donem_icinde_gun_sayilari": {
                "alt_banda_dokunulan_gun": int((donem["dusuk"] <= donem["boll_alt"]).sum()),
                "ust_banda_dokunulan_gun": int((donem["yuksek"] >= donem["boll_ust"]).sum()),
                "supertrend_dusus_gunu": int(donem["st_dusus"].sum()),
                "bulut_alti_gun": int(donem["bulut_alti"].sum()),
            },
            "parametreler": PARAMETRELER,
        }


class DetectReversalEvents(Arac):
    ad = "detect_reversal_events"
    aciklama = (
        "Bir hissede teknik olaylari (or. alt Bollinger bandina dokunus) tarihleriyle bulur; her olaydan sonraki "
        "1/3/5/10 gunluk getirileri, basarili/basarisiz sayilarini, birlesik kosul karsilastirmasini ve piyasa "
        "rejimine gore kirilimi verir. Ileri getirisi tamamlanmamis olaylari istatistige KATMAZ ve ayrica bildirir."
    )
    sema = {
        "type": "object",
        "properties": {
            "ticker": {"type": "string", "description": "Hisse kodu, or. 'ASELS'."},
            "event_type": {"type": "string", "enum": list(OLAYLAR), "description": "Olay turu."},
            "start": {"type": "string", "description": "Donem baslangici, YYYY-AA-GG."},
            "end": {"type": "string", "description": "Donem bitisi, YYYY-AA-GG."},
            "horizons": {"type": "array", "items": {"type": "integer"}, "description": "Ileri getiri ufuklari (gun). Varsayilan [1,3,5,10]."},
        },
        "required": ["ticker", "event_type"],
    }

    def __init__(self, depo: VeriDeposu, tablolar: GostergeTablosu) -> None:
        super().__init__(depo)
        self.tablolar = tablolar

    def olay_tarihleri(self, kod: str, tanim: OlayTanimi, ilk: pd.Timestamp, son: pd.Timestamp) -> tuple[list[pd.Timestamp], int, pd.DataFrame]:
        tablo = self.tablolar.hesapla(kod)
        baslangiclar, tum_gunler = olay_gunleri(tanim, tablo)
        aralik = (tablo.index >= ilk) & (tablo.index <= son)
        return list(tablo.index[baslangiclar & aralik]), int((tum_gunler & aralik).sum()), tablo

    def calistir(self, ticker: str, event_type: str, start: str | None = None, end: str | None = None,
                 horizons: list[int] | None = None, **_: Any) -> dict[str, Any]:
        kod = self.depo.evren.hisse(ticker).kod
        if event_type not in OLAYLAR:
            raise DogrulamaHatasi(f"'{event_type}' bilinen bir olay turu degil.", ayrinti={"gecerli": list(OLAYLAR)})
        ufuklar = sorted({int(u) for u in (horizons or VARSAYILAN_UFUKLAR)})
        if not ufuklar or min(ufuklar) < 1 or max(ufuklar) > 60:
            raise DogrulamaHatasi("'horizons' 1 ile 60 gun arasinda olmalidir.")
        ilk, son = self.depo.aralik_coz(start, end)
        tanim = OLAYLAR[event_type]
        tarihler, kosul_gunu, tablo = self.olay_tarihleri(kod, tanim, ilk, son)
        # Ileri getiriler yalniz analiz tarihine ('end') kadarki kapanislarla olculur; sonrasi kullanilmaz.
        tablo = tablo[tablo.index <= son]
        istatistik = OlayIstatistikcisi(tablo["kapanis"], tanim.beklenen_yon)
        genel = istatistik.ozet(tarihler, ufuklar)
        kosullu: dict[str, Any] = {}
        for ad, (aciklama, sutunlar) in KOSULLAR.items():
            secilen = [t for t in tarihler if all(bool(tablo.at[t, s]) for s in sutunlar)]
            kosullu[ad] = {"kosul": aciklama, **istatistik.ozet(secilen, ufuklar)}
        # Rejim kirilimi ciktiyi sisirmemek icin tek (ana) ufukta verilir.
        ana_ufuk = 5 if 5 in ufuklar else ufuklar[len(ufuklar) // 2]
        rejim = {ad: istatistik.ozet(liste, [ana_ufuk]) for ad, liste in PiyasaRejimi(self.depo).ayir(tarihler).items()}
        bulutsuz = [t for t in tarihler if pd.isna(tablo.at[t, "bulut_konum"])]
        uyarilar = [u for u in [az_ornek_uyarisi(len(tarihler), "olay")] if u]
        for ad, blok in kosullu.items():
            uyari = az_ornek_uyarisi(blok["olay_sayisi"], f"'{ad}' kosulunu saglayan olay")
            if uyari:
                uyarilar.append(uyari)
        if bulutsuz:
            uyarilar.append(
                f"{len(bulutsuz)} olayda Ichimoku bulutu henuz hesaplanamiyordu (veri 2024-01-01'de basladigi icin ilk "
                "78 islem gunu isinma donemidir); bu olaylar 'bulut alti' kosuluna giremez."
            )
        eksik = istatistik.eksik_olaylar(tarihler, ufuklar)
        if eksik:
            uyarilar.append(
                f"{len(eksik)} olayin ileri getirisi analiz tarihi ({gun(son)}) itibariyla tamamlanmadi; "
                "bu olaylar ilgili ufuklarin istatistigine katilmadi."
            )
        return {
            "arac": self.ad,
            "hisse": kod,
            "olay_turu": event_type,
            "olay_tanimi": tanim.aciklama,
            "beklenen_yon": "yukari" if tanim.beklenen_yon == 1 else "asagi",
            "basari_tanimi": "Olay gunu kapanisindan N gun sonraki kapanis beklenen yondeyse basarili.",
            "donem": {"baslangic": gun(ilk), "bitis": gun(son)},
            "kosulun_saglandigi_gun_sayisi": kosul_gunu,
            "olay_sayma_kurali": "Art arda gunler tek olay sayilir (ilk gun)." if tanim.donem_bazli else "Her gun ayri olay.",
            "tum_olaylar": genel,
            "kosul_karsilastirmasi": kosullu,
            "piyasa_rejimi": rejim,
            "istatistik_disi_olaylar": eksik,
            "olay_tarihleri": [gun(t) for t in tarihler],
            "uyarilar": uyarilar,
        }
