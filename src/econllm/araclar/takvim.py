"""Senaryo 2: haftanin gunu ve cok gunlu oruntu testi."""
from __future__ import annotations

import math
from typing import Any

import numpy as np
import pandas as pd

from econllm.araclar.backtest_motoru import BacktestMotoru
from econllm.araclar.gun_etkisi import GUN_ADLARI, GunEtkisiTestcisi
from econllm.araclar.ortak import AZ_ORNEK_ESIGI, Arac, gun, sayi, yuzde
from econllm.ayarlar import Evren
from econllm.hatalar import DogrulamaHatasi
from econllm.veri.depo import VeriDeposu

GUN_ESLEME = {
    0: ["pzt", "pazartesi", "mon", "monday"], 1: ["sal", "sali", "tue", "tuesday"],
    2: ["car", "carsamba", "wed", "wednesday"], 3: ["per", "persembe", "thu", "thursday"],
    4: ["cum", "cuma", "fri", "friday"],
}
YON_ESLEME = {"down": -1, "dusus": -1, "asagi": -1, "negatif": -1, "up": 1, "yukselis": 1, "yukari": 1, "pozitif": 1}
ISABET_ESIGI = 0.55
T_ESIGI = 2.0


class OruntuTanimi:
    """'Pzt-Sal-Car dusus, ardindan Per-Cum yukselis' gibi bir oruntunun cozulmus hali."""

    def __init__(self, kosul_gunleri: list[str], kosul_yonu: str, hedef_gunleri: list[str], hedef_yonu: str) -> None:
        self.kosul = self._gunler(kosul_gunleri, "condition_days")
        self.hedef = self._gunler(hedef_gunleri, "target_days")
        self.kosul_yon = self._yon(kosul_yonu, "condition_direction")
        self.hedef_yon = self._yon(hedef_yonu, "target_direction")
        if set(self.kosul) & set(self.hedef):
            raise DogrulamaHatasi("Kosul gunleri ile hedef gunleri ortusemez.")
        # Hedef gunler kosul gunlerinden once geliyorsa hedef bir SONRAKI haftadadir (or. Cuma -> Pazartesi).
        self.hedef_sonraki_hafta = min(self.hedef) < max(self.kosul)

    @staticmethod
    def _gunler(degerler: list[str], alan: str) -> list[int]:
        if not degerler:
            raise DogrulamaHatasi(f"'{alan}' bos olamaz.")
        sonuc = []
        for deger in degerler:
            sade = Evren.metin_sade(str(deger))
            eslesen = [no for no, adlar in GUN_ESLEME.items() if sade in adlar]
            if not eslesen:
                raise DogrulamaHatasi(f"'{deger}' gecerli bir gun degil. Ornek: MON, TUE, WED, THU, FRI.")
            sonuc.append(eslesen[0])
        return sorted(set(sonuc))

    @staticmethod
    def _yon(deger: str, alan: str) -> int:
        sade = Evren.metin_sade(str(deger))
        if sade not in YON_ESLEME:
            raise DogrulamaHatasi(f"'{alan}' 'down' ya da 'up' olmalidir.")
        return YON_ESLEME[sade]

    def metin(self) -> str:
        yon = {-1: "dusus", 1: "yukselis"}
        return (f"{'-'.join(GUN_ADLARI[g] for g in self.kosul)} {yon[self.kosul_yon]}, ardindan "
                f"{'-'.join(GUN_ADLARI[g] for g in self.hedef)} {yon[self.hedef_yon]}"
                + (" (hedef sonraki hafta)" if self.hedef_sonraki_hafta else ""))


class OruntuTestcisi:
    """Haftalik gozlem tablosunu kurar ve bir donem icin oruntu istatistiklerini cikarir."""

    def __init__(self, depo: VeriDeposu, kod: str, oruntu: OruntuTanimi) -> None:
        self.oruntu = oruntu
        self.maliyet = BacktestMotoru(depo).gidis_donus_maliyet
        kapanis = depo.fiyat(kod)["kapanis"]
        gunluk = kapanis.pct_change().dropna()
        takvim = gunluk.index.isocalendar()
        self.gunluk = pd.DataFrame({"getiri": gunluk, "hafta": takvim["year"].astype(int) * 100 + takvim["week"].astype(int),
                                    "gun": gunluk.index.day_of_week})
        self.haftalar = self._haftalik()

    def _haftalik(self) -> pd.DataFrame:
        genis = self.gunluk.pivot_table(index="hafta", columns="gun", values="getiri", aggfunc="first")
        ilk_gun = self.gunluk.reset_index().groupby("hafta")["tarih"].min()
        son_gun = self.gunluk.reset_index().groupby("hafta")["tarih"].max()
        o = self.oruntu
        kosul = genis.reindex(columns=o.kosul)
        hedef = genis.reindex(columns=o.hedef)
        if o.hedef_sonraki_hafta:
            hedef = hedef.shift(-1)
            son_gun = son_gun.shift(-1)
        tablo = pd.DataFrame({
            "kosul_getiri": (1 + kosul).prod(axis=1, skipna=False) - 1,
            "kosul_her_gun": (kosul * o.kosul_yon > 0).all(axis=1) & kosul.notna().all(axis=1),
            "hedef_getiri": (1 + hedef).prod(axis=1, skipna=False) - 1,
            "ilk_gun": ilk_gun, "son_gun": son_gun,
        })
        return tablo.dropna(subset=["kosul_getiri", "hedef_getiri", "son_gun"])

    def donem(self, ilk: pd.Timestamp, son: pd.Timestamp) -> dict[str, Any]:
        o = self.oruntu
        h = self.haftalar[(self.haftalar["ilk_gun"] >= ilk) & (self.haftalar["son_gun"] <= son)]
        kosullu = h[h["kosul_getiri"] * o.kosul_yon > 0]
        hedef_k = kosullu["hedef_getiri"].to_numpy(dtype=float)
        hedef_tum = h["hedef_getiri"].to_numpy(dtype=float)
        isabet = int((hedef_k * o.hedef_yon > 0).sum())
        net = hedef_k * o.hedef_yon - self.maliyet
        # Welch t-testi: kosulun gerceklestigi haftalarin hedef getirisi, gerceklesmedigi haftalardan farkli mi?
        diger = h[~(h["kosul_getiri"] * o.kosul_yon > 0)]["hedef_getiri"].to_numpy(dtype=float)
        t_degeri = None
        if len(hedef_k) > 1 and len(diger) > 1:
            hata_payi = math.sqrt(hedef_k.var(ddof=1) / len(hedef_k) + diger.var(ddof=1) / len(diger))
            if hata_payi > 0:
                t_degeri = float((hedef_k.mean() - diger.mean()) / hata_payi)
        p_degeri = math.erfc(abs(t_degeri) / math.sqrt(2)) if t_degeri is not None else None
        destek = (len(hedef_k) >= AZ_ORNEK_ESIGI and isabet / len(hedef_k) > ISABET_ESIGI
                  and float(net.mean()) > 0 and t_degeri is not None and t_degeri * o.hedef_yon >= T_ESIGI)
        if len(hedef_k) < AZ_ORNEK_ESIGI:
            karar = "yetersiz_orneklem"
        else:
            karar = "oruntu_destekleniyor" if destek else "oruntu_desteklenmiyor"
        gun_ortalama = self.gunluk[(self.gunluk.index >= ilk) & (self.gunluk.index <= son)].groupby("gun")["getiri"].mean()
        return {
            "donem": {"baslangic": gun(ilk), "bitis": gun(son)},
            "tam_hafta_sayisi": int(len(h)),
            "kosul_gerceklesme_sayisi": int(len(kosullu)),
            "kosul_her_gun_ayni_yonde_sayisi": int(h["kosul_her_gun"].sum()),
            "tam_oruntu_sayisi": isabet,
            "kosul_sonrasi_hedef": {
                "isabet_sayisi": isabet,
                "isabetsiz_sayisi": int(len(hedef_k) - isabet),
                "isabet_orani_yuzde": yuzde(isabet / len(hedef_k)) if len(hedef_k) else None,
                "ortalama_getiri_yuzde": yuzde(float(hedef_k.mean())) if len(hedef_k) else None,
                "medyan_getiri_yuzde": yuzde(float(np.median(hedef_k))) if len(hedef_k) else None,
                "maliyet_sonrasi_ortalama_yuzde": yuzde(float(net.mean())) if len(hedef_k) else None,
            },
            "kosulsuz_hedef": {
                "hafta_sayisi": int(len(hedef_tum)),
                "hedef_yonunde_oran_yuzde": yuzde(float((hedef_tum * o.hedef_yon > 0).mean())) if len(hedef_tum) else None,
                "ortalama_getiri_yuzde": yuzde(float(hedef_tum.mean())) if len(hedef_tum) else None,
                "medyan_getiri_yuzde": yuzde(float(np.median(hedef_tum))) if len(hedef_tum) else None,
            },
            "kosullu_eksi_kosulsuz_ortalama_puan": yuzde(float(hedef_k.mean() - hedef_tum.mean())) if len(hedef_k) and len(hedef_tum) else None,
            "kosul_gerceklesmeyen_hafta_ortalama_yuzde": yuzde(float(diger.mean())) if len(diger) else None,
            "t_istatistigi": sayi(t_degeri),
            "p_degeri": sayi(p_degeri, 3),
            "anlamlilik_testi": "Welch t-testi: kosulun gerceklestigi ve gerceklesmedigi haftalarin hedef getirileri karsilastirilir (|t| >= 2 anlamli sayilir).",
            "gun_bazinda_ortalama_getiri_yuzde": {GUN_ADLARI[int(g)]: yuzde(float(v)) for g, v in gun_ortalama.items()},
            "degerlendirme": karar,
        }

    def sinyaller(self, kod: str, ilk: pd.Timestamp, son: pd.Timestamp) -> list[dict[str, Any]]:
        """Backtest icin: kosulun gerceklestigi haftalarda son kosul gunu sinyal tarihidir."""
        o = self.oruntu
        gunluk = self.gunluk[(self.gunluk.index >= ilk) & (self.gunluk.index <= son)]
        son_kosul = gunluk[gunluk["gun"] == max(o.kosul)].reset_index().set_index("hafta")["tarih"]
        h = self.haftalar[(self.haftalar["ilk_gun"] >= ilk) & (self.haftalar["son_gun"] <= son)]
        secilen = h[h["kosul_getiri"] * o.kosul_yon > 0].index
        return [{"tarih": son_kosul[w], "hisse": kod} for w in secilen if w in son_kosul.index]


class TestWeekdayPattern(Arac):
    ad = "test_weekday_pattern"
    aciklama = (
        "Bir hissede haftanin gunu / cok gunlu oruntuyu test eder (or. Pzt-Sal-Car dusus, ardindan Per-Cum yukselis). "
        "Gerceklesme sayisi, ortalama ve medyan getiri, kosulsuz getiriyle karsilastirma, islem maliyeti sonrasi sonuc "
        "verir. Orneklem ici ve orneklem disi donemleri AYRI raporlar."
    )
    sema = {
        "type": "object",
        "properties": {
            "ticker": {"type": "string", "description": "Hisse kodu, or. 'THYAO'."},
            "condition_days": {"type": "array", "items": {"type": "string", "enum": ["MON", "TUE", "WED", "THU", "FRI"]},
                               "description": "Kosul gunleri, or. ['MON','TUE','WED']."},
            "condition_direction": {"type": "string", "enum": ["down", "up"], "description": "Kosul gunlerinin toplam yonu."},
            "target_days": {"type": "array", "items": {"type": "string", "enum": ["MON", "TUE", "WED", "THU", "FRI"]},
                            "description": "Hedef gunler, or. ['THU','FRI']."},
            "target_direction": {"type": "string", "enum": ["down", "up"], "description": "Hedef gunlerde beklenen yon."},
            "start": {"type": "string", "description": "Orneklem ici baslangic, YYYY-AA-GG."},
            "end": {"type": "string", "description": "Orneklem ici bitis, YYYY-AA-GG."},
            "oos_start": {"type": "string", "description": "Orneklem disi baslangic (varsa), YYYY-AA-GG."},
            "oos_end": {"type": "string", "description": "Orneklem disi bitis (varsa), YYYY-AA-GG."},
        },
        "required": ["ticker", "condition_days", "condition_direction", "target_days", "target_direction"],
    }

    def calistir(self, ticker: str, condition_days: list[str], condition_direction: str, target_days: list[str],
                 target_direction: str, start: str | None = None, end: str | None = None,
                 oos_start: str | None = None, oos_end: str | None = None, **_: Any) -> dict[str, Any]:
        kod = self.depo.evren.hisse(ticker).kod
        ilk, son = self.depo.aralik_coz(start, end)
        kosul_gunleri = OruntuTanimi._gunler(condition_days, "condition_days")
        hedef_gunleri = OruntuTanimi._gunler(target_days, "target_days")
        gun_etkisi = kosul_gunleri == hedef_gunleri
        if gun_etkisi:
            # Kosul ve hedef ayni gunlerse soru kosulsuz bir gun etkisidir ("Cuma gunleri yukselir mi?").
            if OruntuTanimi._yon(condition_direction, "condition_direction") != OruntuTanimi._yon(target_direction, "target_direction"):
                raise DogrulamaHatasi("Ayni gunler icin kosul ve hedef yonu farkli olamaz.")
            testci: Any = GunEtkisiTestcisi(self.depo, kod, hedef_gunleri, OruntuTanimi._yon(target_direction, "target_direction"))
            oruntu_metni, tanim = testci.metin(), testci.tanim()
        else:
            oruntu = OruntuTanimi(condition_days, condition_direction, target_days, target_direction)
            testci = OruntuTestcisi(self.depo, kod, oruntu)
            oruntu_metni = oruntu.metin()
            tanim = ("Kosul = kosul gunlerinin bilesik getirisi belirtilen yonde. Hedef getiri = son kosul gunu "
                     "kapanisindan son hedef gunu kapanisina. Yalniz ilgili gunlerin tamaminda islem olan haftalar sayilir "
                     "(tatil haftalari disarida).")
        ici = testci.donem(ilk, son)
        sonuc: dict[str, Any] = {
            "arac": self.ad, "hisse": kod, "oruntu": oruntu_metni,
            "tanim": tanim,
            "gidis_donus_maliyet_yuzde": yuzde(testci.maliyet),
            "orneklem_ici": ici,
        }
        if gun_etkisi:
            sonuc["mod"] = "gun_etkisi"
        sayim_alani = "gun_sayisi" if gun_etkisi else "kosul_gerceklesme_sayisi"
        uyarilar = [
            "Coklu test riski: 5 gun, 2 yon ve farkli gun kombinasyonlariyla yuzlerce oruntu denenebilir; "
            "bunlardan bazilari yalnizca sansla anlamli gorunur. Tek bir oruntunun bulunmasi kanit sayilmaz."
        ]
        if oos_start or oos_end:
            d_ilk, d_son = self.depo.aralik_coz(oos_start, oos_end)
            if d_ilk <= son:
                raise DogrulamaHatasi("Orneklem disi donem, orneklem ici donemden sonra baslamalidir.")
            disi = testci.donem(d_ilk, d_son)
            sonuc["orneklem_disi"] = disi
            sonuc["kararlilik"] = self._kararlilik(ici["degerlendirme"], disi["degerlendirme"])
        else:
            sonuc["kararlilik"] = "orneklem_disi_test_yapilmadi"
            uyarilar.append("Orneklem disi donem verilmedi; oruntunun kaliciligi sinanmadi.")
        for ad in ("orneklem_ici", "orneklem_disi"):
            if ad in sonuc and sonuc[ad]["degerlendirme"] == "yetersiz_orneklem":
                uyarilar.append(f"{ad}: gozlem sayisi {sonuc[ad][sayim_alani]} (esik {AZ_ORNEK_ESIGI}); orneklem yetersiz.")
        sonuc["uyarilar"] = uyarilar
        return sonuc

    @staticmethod
    def _kararlilik(ici: str, disi: str) -> str:
        if "yetersiz_orneklem" in (ici, disi):
            return "yetersiz_orneklem"
        if ici == disi == "oruntu_destekleniyor":
            return "kararli"
        if ici == "oruntu_destekleniyor":
            return "kararsiz_orneklem_disinda_kayboluyor"
        if disi == "oruntu_destekleniyor":
            return "kararsiz_yalniz_orneklem_disinda_gorunuyor"
        return "oruntu_iki_donemde_de_desteklenmiyor"
