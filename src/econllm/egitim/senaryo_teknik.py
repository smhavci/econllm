"""Egitim senaryosu 3: teknik donus olaylari."""
from __future__ import annotations

import random
from typing import Any

import pandas as pd

from econllm.egitim.cekirdek import Cagri, Gorev, Kanitlar, Senaryo, cagri, sec
from econllm.egitim.tarih_ifade import DONEMLER, KESIM, donem, nokta, soru_bitisi

# olay turu -> (soru ifadesi, gecmis zaman ifadesi, beklenen yon, agirlik)
OLAY_IFADELERI = {
    "bollinger_lower_touch": ("alt Bollinger bandına dokunuldu", "alt Bollinger bandına dokunuldu", 1, 7),
    "bollinger_upper_touch": ("üst Bollinger bandına dokunuldu", "üst Bollinger bandına dokunuldu", -1, 3),
    "bollinger_middle_test": ("orta Bollinger bandı yukarıdan test edildi", "orta Bollinger bandı yukarıdan test edildi", 1, 1),
    "rsi_trough": ("RSI yerel dip yaptı", "RSI yerel dip yapıp yukarı döndü", 1, 2),
    "rsi_peak": ("RSI yerel tepe yaptı", "RSI yerel tepe yapıp aşağı döndü", -1, 1),
    "supertrend_flip_up": ("Supertrend yükselişe döndü", "Supertrend düşüşten yükselişe döndü", 1, 2),
    "supertrend_flip_down": ("Supertrend düşüşe döndü", "Supertrend yükselişten düşüşe döndü", -1, 1),
    "kama_cross_up": ("fiyat KAMA'yı yukarı kesti", "kapanış KAMA'yı yukarı kesti", 1, 1),
    "kama_cross_down": ("fiyat KAMA'yı aşağı kesti", "kapanış KAMA'yı aşağı kesti", -1, 1),
    "ichimoku_breakout_up": ("fiyat Ichimoku bulutunun üstüne çıktı", "kapanış Ichimoku bulutunun üstüne çıktı", 1, 1),
    "ichimoku_breakdown": ("fiyat Ichimoku bulutunun altına indi", "kapanış Ichimoku bulutunun altına indi", -1, 1),
}
KARSILASTIRMA = ("RSI dibi ve yüksek hacimle birlikte gerçekleşenler ile Supertrend düşüş yönündeyken ve fiyat Ichimoku "
                 "bulutunun altındayken gerçekleşenleri karşılaştır.")
ARAC = "detect_reversal_events"


class TeknikSenaryosu(Senaryo):
    ad = "teknik"

    def gorevler(self, rng: random.Random, adet: int, hisseler: list[str]) -> list[Gorev]:
        olaylar = list(OLAY_IFADELERI)
        agirliklar = [OLAY_IFADELERI[o][3] for o in olaylar]
        sonuc = []
        for _ in range(adet):
            kod = rng.choice(hisseler)
            olay = rng.choices(olaylar, agirliklar)[0]
            ifade, _, yon, _ = OLAY_IFADELERI[olay]
            ufuk = rng.choice([1, 3, 5, 5, 5, 10])
            baslangic, bitis = rng.choice(DONEMLER)
            if rng.random() < 0.25:
                bitis = self._olaya_yakin_bitis(rng, kod, olay) or bitis
                baslangic = "2024-01-01"
            fiil = "yükseldi" if yon == 1 else "düştü"
            aday = yon == 1 and rng.random() < 0.3
            gercek_bitis = bitis
            bitis, asim = soru_bitisi(rng, bitis)  # buradan sonra 'bitis' yalniz soru metninde kullanilir
            if aday:
                soru = sec(
                    rng,
                    f"{kod}'te {donem(rng, baslangic, bitis)} kaç kez {ifade}? Olaylardan sonra {ufuk} günlük dönüşler nasıl olmuş? "
                    f"{kod} TECHNICAL_REVERSAL_CANDIDATE olarak etiketlenebilir mi?",
                    f"{kod} için '{ifade}' olayı {donem(rng, baslangic, bitis)} geçmişte işe yaramış mı? Teknik dönüş adayı sayılabilir mi?",
                )
            else:
                ek = f" {KARSILASTIRMA}" if rng.random() < 0.45 else ""
                soru = sec(
                    rng,
                    f"{kod}'te {donem(rng, baslangic, bitis)} kaç kez {ifade}? Bunların kaçında fiyat {ufuk} gün içinde {fiil}?{ek}",
                    f"{kod} hissesinde {donem(rng, baslangic, bitis)} '{ifade}' olayı kaç kez yaşandı ve {ufuk} gün sonra fiyat kaç kez {fiil}?{ek}",
                    f"{nokta(bitis)} itibarıyla {kod}'te ({nokta(baslangic)} sonrası) kaç kez {ifade}, {ufuk} günlük başarı oranı nedir?{ek}",
                )
            sonuc.append(Gorev(self.ad, soru, {"ticker": kod, "olay": olay, "ufuk": ufuk, "start": baslangic, "end": gercek_bitis,
                                               "aday": aday, "kalite_hisseleri": [kod], "kesim_asimi": asim}))
        return sonuc

    def _olaya_yakin_bitis(self, rng: random.Random, kod: str, olay: str) -> str | None:
        """Bitis tarihini bir olaydan birkac gun sonraya koyar; boylece ileri getirisi tamamlanmamis olay ortaya cikar."""
        cikti = self.kutu.cagir(ARAC, {"ticker": kod, "event_type": olay})
        tarihler = [t for t in cikti.get("olay_tarihleri", []) if t >= "2025-01-01"]
        if not tarihler:
            return None
        takvim = self.depo.fiyat(kod).index
        konum = takvim.get_loc(pd.Timestamp(rng.choice(tarihler))) + rng.choice([0, 1, 2, 4, 7])
        return min(takvim[min(konum, len(takvim) - 1)].strftime("%Y-%m-%d"), KESIM)

    def analiz(self, g: Gorev, tur: int, kayitlar: list[dict[str, Any]]) -> list[Cagri]:
        if tur > 1:
            return []
        return [cagri("calculate_indicators", ticker=g.p["ticker"], start=g.p["start"], end=g.p["end"]),
                cagri(ARAC, ticker=g.p["ticker"], event_type=g.p["olay"], start=g.p["start"], end=g.p["end"])]

    def backtest(self, g: Gorev, kayitlar: list[dict[str, Any]]) -> list[Cagri]:
        if not g.p["aday"]:
            return []
        return [cagri("run_backtest", strategy="technical_event", ticker=g.p["ticker"], event_type=g.p["olay"],
                      start=g.p["start"], end=g.p["end"], horizons=[1, 3, 5, 10])]

    def yanit(self, g: Gorev, cikti: dict[str, dict[str, Any]], k: Kanitlar, izinli: list[str], rng: random.Random) -> dict[str, Any]:
        c, gosterge, bt = cikti[ARAC], cikti.get("calculate_indicators"), cikti.get("run_backtest")
        _, gecmis, yon, _ = OLAY_IFADELERI[g.p["olay"]]
        ufuk, tum = g.p["ufuk"], c["tum_olaylar"]
        n = tum["olay_sayisi"]
        dogru, ters = ("yükseldi", "yükselmedi") if yon == 1 else ("düştü", "düşmedi")
        ek = (f" (koşulun sağlandığı toplam gün sayısı {c['kosulun_saglandigi_gun_sayisi']}; art arda günler tek olay sayıldı)"
              if "tek olay" in c["olay_sayma_kurali"] else "")
        cumleler = [f"{c['hisse']}'te {c['donem']['baslangic']} - {c['donem']['bitis']} döneminde {n} kez {gecmis}{ek} "
                    f"{k.atif(ARAC, c['olay_turu'] + ' (')}."]
        uyarilar = ["Tarihsel olay istatistiği gelecek getiriyi garanti etmez."]
        ana = (tum.get("ufuklar") or {}).get(f"{ufuk}_gun")
        if n == 0 or not ana or ana["tamamlanan_olay"] == 0:
            cumleler.append("İleri getirisi tamamlanmış olay bulunmadığı için başarı oranı ve dönüş gücü hesaplanamıyor; "
                            "bu olay için kanıt yetersiz.")
            self._eksik(c, k, cumleler, uyarilar)
            return {"eylem": "INVESTIGATE", "aciklama": " ".join(cumleler), "uyarilar": uyarilar}
        tum_atif = k.atif(ARAC, "Tum olaylar -")
        cumleler.append(f"İleri getirisi tamamlanan {ana['tamamlanan_olay']} olayın {ana['basarili']} tanesinde fiyat {ufuk} gün sonra "
                        f"{dogru}, {ana['basarisiz']} tanesinde {ters} (başarı %{ana['basari_orani_yuzde']}) {tum_atif}.")
        ortalamalar = ", ".join(f"{ad.replace('_gun', '')} günde %{u['ortalama_getiri_yuzde']}" for ad, u in tum["ufuklar"].items()
                                if u["tamamlanan_olay"])
        cumleler.append(f"Olay sonrası ortalama getiri: {ortalamalar} {tum_atif}.")
        self._kosullar(c, k, ufuk, cumleler)
        self._eksik(c, k, cumleler, uyarilar)
        if gosterge:
            d = gosterge["trend_durumu"]
            cumleler.append(f"{gosterge['gosterge_tarihi']} itibarıyla RSI {gosterge['momentum']['rsi14']}, Supertrend {d['supertrend']} "
                            f"yönünde, fiyat Ichimoku {d['ichimoku'].replace('_', ' ')} {k.atif('calculate_indicators', 'gostergeleri:')}.")
        net = None
        if bt:
            p = bt["strateji_performansi"].get(f"{ufuk}_gun", {})
            if p.get("islem_sayisi"):
                net = p["ortalama_net_getiri_yuzde"]
                cumleler.append(f"Geçmiş testinde (işlem maliyeti dahil) {ufuk} gün elde tutmada {p['islem_sayisi']} işlemin ortalama net "
                                f"getirisi %{net}, kazanma oranı %{p['kazanma_orani_yuzde']}, XU100'e fark {p['xu100_farki_puan']} puan "
                                f"{k.atif('run_backtest', 'Strateji performansi', str(ufuk) + ' gun elde tutma')}.")
        if n < 10:
            eylem = "INVESTIGATE"
            cumleler.append(f"Olay sayısı az olduğu için bu sonuçlar istatistiksel olarak güvenilir değildir "
                            f"{k.atif(ARAC, 'Kucuk orneklem: olay sayisi', tur='uyari')}.")
            uyarilar.append("Küçük örneklem: olay sayısı 10'un altında.")
        elif g.p["aday"] and "TECHNICAL_REVERSAL_CANDIDATE" in izinli and ana["basari_orani_yuzde"] >= 60 and net is not None and net > 0:
            eylem = "TECHNICAL_REVERSAL_CANDIDATE"
            cumleler.append("Başarı oranı ve maliyet sonrası geçmiş test sonucu olumlu olduğu için eğitim amaçlı analitik durum "
                            "TECHNICAL_REVERSAL_CANDIDATE olarak belirlendi; bu bir alım önerisi değildir.")
        elif ana["basari_orani_yuzde"] < 45:
            eylem = "REJECT_SIGNAL"
            cumleler.append("Olay sonrası beklenen yöndeki hareket olayların yarısından azında gerçekleştiği için sinyal reddedildi.")
        else:
            eylem = "WATCH"
            cumleler.append("Tarihsel sonuçlar güçlü bir sonuç için yeterli değil; durum izlemeye değer olarak işaretlendi.")
        return {"eylem": eylem, "aciklama": " ".join(cumleler), "uyarilar": uyarilar}

    @staticmethod
    def _kosullar(c: dict[str, Any], k: Kanitlar, ufuk: int, cumleler: list[str]) -> None:
        adlar = {"rsi_dibi_ve_yuksek_hacim": "RSI dibi ve yüksek hacimle birlikte gerçekleşen",
                 "supertrend_dusus_ve_bulut_alti": "Supertrend düşüş yönündeyken ve fiyat Ichimoku bulutunun altındayken gerçekleşen"}
        ortalamalar: dict[str, float] = {}
        for anahtar, ad in adlar.items():
            blok = c["kosul_karsilastirmasi"][anahtar]
            atif = k.atif(ARAC, f"Kosul '{blok['kosul']}'")
            u = (blok.get("ufuklar") or {}).get(f"{ufuk}_gun")
            if blok["olay_sayisi"] == 0 or not u or u["tamamlanan_olay"] == 0:
                cumleler.append(f"{ad} olay yok (0 olay) {atif}." if blok["olay_sayisi"] == 0 else
                                f"{ad} {blok['olay_sayisi']} olayın {ufuk} günlük getirisi henüz tamamlanmadı {atif}.")
                continue
            ortalamalar[ad] = u["ortalama_getiri_yuzde"]
            cumleler.append(f"{ad} {blok['olay_sayisi']} olayda {ufuk} günlük başarı {u['basarili']}/{u['tamamlanan_olay']}, ortalama "
                            f"getiri %{u['ortalama_getiri_yuzde']} {atif}.")
        if len(ortalamalar) == 2:
            (ad1, o1), (ad2, o2) = ortalamalar.items()
            guclu = "ilk grupta" if o1 > o2 else "ikinci grupta" if o2 > o1 else "iki grupta eşit"
            cumleler.append(f"Bu iki birleşik koşul karşılaştırıldığında {ufuk} günlük ortalama getiri {guclu} daha yüksek; ancak iki "
                            "grupta da olay sayısı az olduğundan fark güvenilir değildir.")
        else:
            cumleler.append("Birleşik koşullardan en az birinde tamamlanmış olay olmadığı için sağlıklı bir karşılaştırma yapılamıyor.")

    @staticmethod
    def _eksik(c: dict[str, Any], k: Kanitlar, cumleler: list[str], uyarilar: list[str]) -> None:
        eksik = c["istatistik_disi_olaylar"]
        if not eksik:
            return
        tarihler = ", ".join(e["olay_tarihi"] for e in eksik)
        cumleler.append(f"{len(eksik)} olayın ({tarihler}) ileri getirisi {c['donem']['bitis']} itibarıyla tamamlanmadığı için bu olaylar "
                        f"ilgili ufukların istatistiğine katılmadı {k.atif(ARAC, 'istatistige katilmayan')}.")
        uyarilar.append("Son günlerdeki olayların ileri getirisi tamamlanmadı; istatistik dışı bırakıldı.")
