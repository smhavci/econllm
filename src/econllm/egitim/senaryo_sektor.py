"""Egitim senaryosu 1: sektorun gerisinde kalan hisse ve farkin kapanmasi (catch-up)."""
from __future__ import annotations

import random
from typing import Any

import pandas as pd

from econllm.egitim.cekirdek import Cagri, Gorev, Kanitlar, Senaryo, cagri, sec
from econllm.egitim.tarih_ifade import KESIM, VERI_BASI, aralik, nokta

SIRALAMA, BACKTEST, TEMEL, MAKRO = "rank_sector_relative_strength", "run_backtest", "get_fundamental_metrics", "get_macro_context"
ADAY = "POTENTIAL_CATCH_UP_CANDIDATE"
SINAMA_GRUPLARI = ["perakende", "otomotiv"]
SEKTOR_TR = {
    "perakende": "Perakende", "ulastirma": "Ulaştırma", "telekom": "Telekomünikasyon", "bankacilik": "Bankacılık",
    "finans_diger": "Sigorta ve aracı kurum", "holding": "Holding", "petrol_kimya": "Petrol ve kimya", "elektrik": "Elektrik",
    "otomotiv": "Otomotiv", "dayanikli": "Dayanıklı tüketim", "metal_maden": "Metal ve madencilik", "saglik": "Sağlık",
    "insaat_gayrimenkul": "İnşaat ve gayrimenkul", "savunma_teknoloji": "Savunma ve teknoloji", "gida_icecek": "Gıda ve içecek",
}
BITISLER = [KESIM, KESIM, KESIM, "2026-06-30", "2026-03-31", "2025-12-31", "2025-09-30", "2026-08-14", "2026-05-29"]
PENCERELER = [20, 20, 20, 20, 10, 30, 60]


class SektorSenaryosu(Senaryo):
    ad = "sektor"

    def gorevler(self, rng: random.Random, adet: int, hisseler: list[str]) -> list[Gorev]:
        evren = self.depo.evren
        sinama = any(k in hisseler for k in ("MAVI", "FROTO"))
        gruplar = [g for g in evren.grup_adlari
                   if len(evren.grup_uyeleri(g)) >= 2 and (g in SINAMA_GRUPLARI) == sinama]
        sonuc = []
        for _ in range(adet):
            grup = rng.choice(gruplar)
            uyeler = evren.grup_uyeleri(grup)
            if len(uyeler) > 3 and rng.random() < 0.3:
                uyeler = sorted(rng.sample(uyeler, 3), key=uyeler.index)
            bitis, pencere = rng.choice(BITISLER), rng.choice(PENCERELER)
            bicim = rng.choice(["ad", "ad_liste", "ad_liste", "liste"])
            ad, liste = SEKTOR_TR[grup], ", ".join(uyeler)
            if len(uyeler) < len(evren.grup_uyeleri(grup)) and bicim == "ad":
                bicim = "ad_liste"
            kim = {"ad": f"{ad} sektöründe", "ad_liste": f"{ad} sektöründe ({liste})", "liste": f"{liste} hisseleri arasında"}[bicim]
            soru = sec(
                rng,
                f"{kim} {nokta(bitis)}'e kadar olan son {pencere} işlem gününde sektör medyanının en çok gerisinde kalan hisse hangisi? "
                f"{aralik(rng, VERI_BASI, bitis)} döneminde benzer geride kalmalar 5, 10 ve 20 gün içinde kapanmış mı? Hisse "
                f"{ADAY} olarak etiketlenebilir mi?",
                f"{nokta(bitis)} itibarıyla {kim} son {pencere} işlem gününde emsallerinin gerisinde kalan hisseyi bul. Geçmişte "
                f"({aralik(rng, VERI_BASI, bitis)}) bu tür farklar 5/10/20 günde kapanmış mı, yanlış pozitif oranı nedir? Geride kalma kalıcı mı geçici mi?",
                f"{kim} sektörünün gerisinde kalan hisse hangisi ({nokta(bitis)}, son {pencere} gün)? Bu hisse yakalama adayı sayılabilir mi?",
            )
            sonuc.append(Gorev(self.ad, soru, {
                "sector": grup if bicim != "liste" else None, "tickers": uyeler if bicim != "ad" else None,
                "pencere": pencere, "start": VERI_BASI, "end": bitis, "kalite_hisseleri": uyeler, "bilanco_gerekli": True,
            }))
        return sonuc

    def analiz(self, g: Gorev, tur: int, kayitlar: list[dict[str, Any]]) -> list[Cagri]:
        if tur == 1:
            return [cagri(SIRALAMA, sector=g.p["sector"], tickers=g.p["tickers"], horizon=g.p["pencere"], end=g.p["end"])]
        if tur == 2:
            siralama = self._son(kayitlar, SIRALAMA)
            if siralama is None:
                return []
            geride = siralama["en_geride_kalan"]["hisse"]
            yil_once = (pd.Timestamp(g.p["end"]) - pd.DateOffset(years=1)).strftime("%Y-%m-%d")
            return [cagri(TEMEL, ticker=geride, start=yil_once, end=g.p["end"]),
                    cagri(MAKRO, start=siralama["pencere_baslangic"], end=g.p["end"], ticker=geride)]
        return []

    def backtest(self, g: Gorev, kayitlar: list[dict[str, Any]]) -> list[Cagri]:
        siralama = self._son(kayitlar, SIRALAMA)
        if siralama is None:
            return []
        return [cagri(BACKTEST, strategy="sector_laggard_catch_up", sector=g.p["sector"], tickers=g.p["tickers"],
                      ticker=siralama["en_geride_kalan"]["hisse"], start=g.p["start"], end=g.p["end"],
                      horizons=[5, 10, 20], lookback=g.p["pencere"])]

    @staticmethod
    def _son(kayitlar: list[dict[str, Any]], arac: str) -> dict[str, Any] | None:
        return next((k["cikti"] for k in reversed(kayitlar) if k["arac"] == arac and not k["cikti"].get("hata")), None)

    def yanit(self, g: Gorev, cikti: dict[str, dict[str, Any]], k: Kanitlar, izinli: list[str], rng: random.Random) -> dict[str, Any]:
        r, bt = cikti[SIRALAMA], cikti.get(BACKTEST)
        geride, lider = r["en_geride_kalan"], r["lider"]
        kod = geride["hisse"]
        uyarilar = ["Geçmiş test sonucu gelecek getiriyi garanti etmez.", "Bu çıktı yatırım tavsiyesi değildir."]
        cumleler = [
            f"{r['sektor']} emsal grubunda ({', '.join(r['hisseler'])}) {r['pencere_baslangic']} - {r['pencere_bitis']} arasındaki son "
            f"{r['pencere_gun']} işlem gününde sektör medyan getirisi %{r['sektor_medyan_getiri_yuzde']} {k.atif(SIRALAMA, 'sektor medyan getirisi')}.",
            f"Medyanın en çok gerisinde kalan hisse {kod}: getirisi %{geride['getiri_yuzde']}, medyana farkı {geride['medyana_fark_puan']} "
            f"puan. Lider {lider['hisse']} %{lider['getiri_yuzde']} getiri sağladı {k.atif(SIRALAMA, 'En geride kalan')}.",
        ]
        kucuk_grup = k.no(SIRALAMA, "Emsal grubu kucuk", tur="uyari")
        if kucuk_grup:
            cumleler.append(f"Emsal grubu küçük olduğu için medyan karşılaştırması zayıftır {k.atif_id(kucuk_grup)}.")
            uyarilar.append("Emsal grubu küçük.")
        isabet20, medyan20, olay = None, None, 0
        if bt:
            olay = bt["olay_sayisi"]
            cumleler.append(f"Geçmiş testinde ({bt['test_donemi']['baslangic']} - {bt['test_donemi']['bitis']}) {kod} için medyanın en az "
                            f"{bt['geride_kalma_esigi_puan']} puan gerisine düştüğü {olay} benzer olay bulundu {k.atif(BACKTEST, 'geride kalma olayi')}.")
            for ad, y in bt["yakalama_sonuclari"].items():
                if not y["tamamlanan_olay"]:
                    continue
                gun_sayisi = ad.replace("_gun", "")
                cumleler.append(
                    f"{gun_sayisi} gün içinde {y['tamamlanan_olay']} olayın {y['farki_kapatan_olay']} tanesinde fark kapandı (isabet "
                    f"%{y['isabet_orani_yuzde']}); {y['yanlis_pozitif_geride_kalmaya_devam']} olayda hisse geride kalmaya devam etti (yanlış "
                    f"pozitif %{y['yanlis_pozitif_orani_yuzde']}), medyan göreli getiri {y['medyan_goreli_getiri_puan']} puan "
                    f"{k.atif(BACKTEST, gun_sayisi + ' gun icinde')}.")
            y20 = bt["yakalama_sonuclari"].get("20_gun", {})
            isabet20, medyan20 = y20.get("isabet_orani_yuzde"), y20.get("medyan_goreli_getiri_puan")
            p20 = bt["strateji_performansi"].get("20_gun", {})
            if p20.get("islem_sayisi"):
                cumleler.append(f"İşlem maliyeti dahil 20 gün elde tutmada ortalama net getiri %{p20['ortalama_net_getiri_yuzde']}, kazanma oranı "
                                f"%{p20['kazanma_orani_yuzde']}, azami düşüş %{p20['azami_dusus_yuzde']}, XU100'e fark {p20['xu100_farki_puan']} puan "
                                f"{k.atif(BACKTEST, 'Strateji performansi', '20 gun elde tutma')}.")
        else:
            cumleler.append("Geçmiş testi sonuç vermediği için benzer geride kalmaların kapanıp kapanmadığı doğrulanamadı.")
        temel_durum = self._temel(cikti.get(TEMEL), kod, k, cumleler)
        self._makro(cikti.get(MAKRO), k, cumleler)
        if temel_durum == "bozuluyor":
            cumleler.append("Temel göstergeler bozulduğu için geride kalma yapısal (kalıcı) olabilir.")
        elif temel_durum == "bilinmiyor":
            cumleler.append("Temel veri alınamadığı için geride kalmanın kalıcı mı geçici mi olduğu ayırt edilemiyor.")
        else:
            cumleler.append("Temel göstergelerde belirgin bir bozulma görülmediği için geride kalma geçici olabilir; ancak bu kesin değildir.")
        if not bt or olay < 10 or isabet20 is None:
            eylem = "INVESTIGATE"
            cumleler.append("Benzer olay sayısı güvenilir bir sonuç için yetersiz; analitik durum INVESTIGATE.")
            uyarilar.append("Küçük örneklem ya da eksik geçmiş testi.")
        elif ADAY in izinli and isabet20 >= 55 and medyan20 is not None and medyan20 > 0 and temel_durum != "bozuluyor":
            eylem = ADAY
            cumleler.append(f"20 günlük isabet oranı ve göreli getiri olumlu, temel göstergeler bozulmuyor; bu nedenle hisse eğitim amaçlı "
                            f"olarak {ADAY} etiketini alabilir. Bu bir alım önerisi değildir ve yanlış pozitifler göz ardı edilmemelidir.")
        elif all((y.get("isabet_orani_yuzde") or 0) < 45 for y in bt["yakalama_sonuclari"].values()):
            eylem = "REJECT_SIGNAL"
            cumleler.append("Benzer geride kalmaların çoğu kapanmadığı için yakalama sinyali reddedildi.")
        else:
            eylem = "WATCH"
            cumleler.append(f"Tarihsel isabet oranı ve temel görünüm {ADAY} etiketi için yeterince güçlü değil; hisse izleme (WATCH) durumunda.")
        return {"eylem": eylem, "aciklama": " ".join(cumleler), "uyarilar": uyarilar}

    @staticmethod
    def _temel(f: dict[str, Any] | None, kod: str, k: Kanitlar, cumleler: list[str]) -> str:
        if not f or not f["ceyrekler"]:
            return "bilinmiyor"
        son = f["ceyrekler"][-1]
        onceki = f["ceyrekler"][-2] if len(f["ceyrekler"]) > 1 else None
        atif = k.atif(TEMEL, f"{son['donem']} (KAP")
        if "favok_marji_yuzde" in son:
            if onceki is None or None in (son["favok_marji_yuzde"], onceki["favok_marji_yuzde"], son["net_borc_favok"], onceki["net_borc_favok"]):
                cumleler.append(f"{kod} için son açıklanan çeyrekte ({son['donem']}, KAP {son['kap_aciklama_zamani']}) FAVÖK marjı "
                                f"%{son['favok_marji_yuzde']}, Net Borç/FAVÖK {son['net_borc_favok']} {atif}.")
                return "karisik"
            onceki_atif = k.atif(TEMEL, f"{onceki['donem']} (KAP")
            cumleler.append(f"{kod} için son açıklanan çeyrekte ({son['donem']}, KAP {son['kap_aciklama_zamani']}) FAVÖK marjı "
                            f"%{son['favok_marji_yuzde']} (önceki çeyrek %{onceki['favok_marji_yuzde']}), Net Borç/FAVÖK {son['net_borc_favok']} "
                            f"(önceki {onceki['net_borc_favok']}) {atif} {onceki_atif}.")
            marj = son["favok_marji_yuzde"] - onceki["favok_marji_yuzde"]
            borc = son["net_borc_favok"] - onceki["net_borc_favok"]
            return "bozuluyor" if marj < 0 and borc > 0 else "iyilesiyor" if marj > 0 and borc <= 0 else "karisik"
        if onceki is None or None in (son["roe_yuzde"], onceki["roe_yuzde"]):
            cumleler.append(f"{kod} finans kuruluşudur; son açıklanan çeyrekte ({son['donem']}) ROE %{son['roe_yuzde']} {atif}.")
            return "karisik"
        cumleler.append(f"{kod} finans kuruluşudur (FAVÖK oranları uygulanmaz); son açıklanan çeyrekte ({son['donem']}, KAP "
                        f"{son['kap_aciklama_zamani']}) ROE %{son['roe_yuzde']}, önceki çeyrekte %{onceki['roe_yuzde']} {atif} "
                        f"{k.atif(TEMEL, onceki['donem'] + ' (KAP')}.")
        return "bozuluyor" if son["roe_yuzde"] < onceki["roe_yuzde"] else "iyilesiyor"

    @staticmethod
    def _makro(m: dict[str, Any] | None, k: Kanitlar, cumleler: list[str]) -> None:
        if not m or m["usd_try"].get("durum") == "veri_yok":
            return
        kur, faiz = m["usd_try"], m["tcmb_politika_faizi"]
        cumle = f"Makro bağlam: aynı pencerede USD/TRY %{kur['donem_degisimi_yuzde']} değişti {k.atif(MAKRO, 'USD/TRY')}"
        if faiz.get("durum") != "veri_yok":
            cumle += f", TCMB politika faizi dönem sonunda %{faiz['donem_sonu_yuzde']} {k.atif(MAKRO, 'TCMB politika faizi')}"
        cumleler.append(cumle + "; makro veriler geride kalmayı tek başına açıklamıyor.")
