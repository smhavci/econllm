"""Egitim senaryosu 2: haftanin gunu ve cok gunlu oruntuler."""
from __future__ import annotations

import random
from typing import Any

from econllm.egitim.cekirdek import Cagri, Gorev, Kanitlar, Senaryo, cagri, sec
from econllm.egitim.tarih_ifade import DONEMLER, IC_DIS_DONEMLER, aralik, donem, soru_bitisi

GUN_TR = {"MON": "Pazartesi", "TUE": "Salı", "WED": "Çarşamba", "THU": "Perşembe", "FRI": "Cuma"}
YON_TR = {"down": "düşüş", "up": "yükseliş"}
ORUNTULER = [
    (["MON", "TUE", "WED"], "down", ["THU", "FRI"], "up"), (["MON"], "down", ["FRI"], "up"),
    (["MON", "TUE"], "down", ["WED", "THU", "FRI"], "up"), (["FRI"], "down", ["MON"], "up"),
    (["MON", "TUE", "WED"], "up", ["THU", "FRI"], "down"), (["WED"], "down", ["THU"], "up"),
    (["TUE", "WED", "THU"], "down", ["FRI"], "up"), (["THU", "FRI"], "up", ["MON"], "down"),
    (["MON", "TUE"], "up", ["WED"], "down"), (["THU"], "down", ["FRI"], "up"),
]


def oruntu_metni(o: tuple) -> str:
    kosul = "–".join(GUN_TR[g] for g in o[0])
    hedef = "–".join(GUN_TR[g] for g in o[2])
    return f"{kosul} {YON_TR[o[1]]}, ardından {hedef} {YON_TR[o[3]]}"


class TakvimSenaryosu(Senaryo):
    ad = "takvim"

    def gorevler(self, rng: random.Random, adet: int, hisseler: list[str]) -> list[Gorev]:
        sonuc = []
        for _ in range(adet):
            kod, o = rng.choice(hisseler), rng.choice(ORUNTULER)
            metin = oruntu_metni(o)
            if rng.random() < 0.6:
                (b1, s1), (b2, s2) = rng.choice(IC_DIS_DONEMLER)
                soru = sec(
                    rng,
                    f"{kod}'da {donem(rng, b1, s1)} '{metin}' örüntüsü var mı? Bu örüntü {donem(rng, b2, s2)} de devam ediyor mu?",
                    f"{kod} hissesinde '{metin}' örüntüsünü {aralik(rng, b1, s1)} için test et. Aynı örüntü {aralik(rng, b2, s2)} için de geçerli mi?",
                    f"{aralik(rng, b1, s1)} verisinde {kod} için '{metin}' örüntüsü görülüyor mu, {aralik(rng, b2, s2)} döneminde de sürüyor mu?",
                )
                p = {"start": b1, "end": s1, "oos_start": b2, "oos_end": s2, "kalite_bitis": s2}
            else:
                b1, s1 = rng.choice(DONEMLER)
                yazilan, asim = soru_bitisi(rng, s1)
                soru = sec(
                    rng,
                    f"{kod}'da {donem(rng, b1, yazilan)} '{metin}' örüntüsü var mı?",
                    f"{kod} hissesinde {metin} şeklinde bir haftalık örüntü var mı? ({aralik(rng, b1, yazilan)})",
                    f"{kod} için '{metin}' örüntüsü {donem(rng, b1, yazilan)} işlem maliyetinden sonra anlamlı mı?",
                )
                p = {"start": b1, "end": s1, "oos_start": None, "oos_end": None, "kalite_bitis": s1, "kesim_asimi": asim}
            p.update({"ticker": kod, "oruntu": o, "kalite_hisseleri": [kod]})
            sonuc.append(Gorev(self.ad, soru, p))
        return sonuc

    def kalite(self, g: Gorev) -> list[Cagri]:
        return [cagri("check_data_quality", tickers=[g.p["ticker"]], start=g.p["start"], end=g.p["kalite_bitis"], needs_fundamentals=False)]

    def analiz(self, g: Gorev, tur: int, kayitlar: list[dict[str, Any]]) -> list[Cagri]:
        if tur > 1:
            return []
        o = g.p["oruntu"]
        return [cagri("test_weekday_pattern", ticker=g.p["ticker"], condition_days=o[0], condition_direction=o[1],
                      target_days=o[2], target_direction=o[3], start=g.p["start"], end=g.p["end"],
                      oos_start=g.p["oos_start"], oos_end=g.p["oos_end"])]

    def yanit(self, g: Gorev, cikti: dict[str, dict[str, Any]], k: Kanitlar, izinli: list[str], rng: random.Random) -> dict[str, Any]:
        c = cikti["test_weekday_pattern"]
        arac = "test_weekday_pattern"
        cumleler = [f"{c['hisse']} için '{oruntu_metni(g.p['oruntu'])}' örüntüsü test edildi {k.atif(arac, 'oruntu testi')}."]
        for ad, etiket in (("orneklem_ici", "Orneklem ici"), ("orneklem_disi", "Orneklem disi")):
            if ad not in c:
                continue
            d, ks, ku = c[ad], c[ad]["kosul_sonrasi_hedef"], c[ad]["kosulsuz_hedef"]
            baslik = "Örneklem içi" if ad == "orneklem_ici" else "Örneklem dışı"
            cumleler.append(
                f"{baslik} dönemde ({d['donem']['baslangic']} - {d['donem']['bitis']}) {d['tam_hafta_sayisi']} tam haftanın "
                f"{d['kosul_gerceklesme_sayisi']} tanesinde koşul gerçekleşti; bunların {ks['isabet_sayisi']} tanesinde hedef tuttu, "
                f"{ks['isabetsiz_sayisi']} tanesinde tutmadı (isabet %{ks['isabet_orani_yuzde']}) {k.atif(arac, etiket, 'tam haftada')}."
            )
            cumleler.append(
                f"Koşul sonrası hedef getirisi ortalama %{ks['ortalama_getiri_yuzde']}, medyan %{ks['medyan_getiri_yuzde']}; koşulsuz "
                f"(tüm haftalar) ortalama %{ku['ortalama_getiri_yuzde']}, medyan %{ku['medyan_getiri_yuzde']}. İşlem maliyeti sonrası "
                f"ortalama %{ks['maliyet_sonrasi_ortalama_yuzde']} {k.atif(arac, etiket, 'kosul sonrasi')}."
            )
            anlam = "desteklendiğini" if d["degerlendirme"] == "oruntu_destekleniyor" else (
                "sınanamadığını (örneklem yetersiz)" if d["degerlendirme"] == "yetersiz_orneklem" else "desteklenmediğini")
            cumleler.append(f"t istatistiği {d['t_istatistigi']}, p değeri {d['p_degeri']}; test bu dönemde örüntünün {anlam} "
                            f"gösteriyor {k.atif(arac, etiket, 'anlamlilik')}.")
        karar = c["kararlilik"]
        kararlilik_atfi = k.atif(arac, "Oruntu kararliligi")
        if karar == "kararli":
            eylem = "WATCH"
            cumleler.append(f"Örüntü hem örneklem içinde hem örneklem dışında destekleniyor; yine de bu geçmiş veriye dayalı bir "
                            f"gözlemdir, gelecekte süreceği garanti değildir {kararlilik_atfi}.")
        elif karar == "yetersiz_orneklem":
            eylem = "INVESTIGATE"
            cumleler.append(f"Koşulun gerçekleşme sayısı güvenilir bir sonuç için yetersiz; örüntü hakkında hüküm verilemez {kararlilik_atfi}.")
        elif karar == "orneklem_disi_test_yapilmadi":
            destek = c["orneklem_ici"]["degerlendirme"]
            eylem = "INVESTIGATE" if destek != "oruntu_desteklenmiyor" else "REJECT_SIGNAL"
            ek = "Örüntü bu dönemde desteklenmiyor. " if destek == "oruntu_desteklenmiyor" else ""
            cumleler.append(f"{ek}Örneklem dışı dönem test edilmediği için örüntünün kalıcılığı sınanmadı {kararlilik_atfi}.")
        else:
            eylem = "REJECT_SIGNAL"
            neden = {"kararsiz_orneklem_disinda_kayboluyor": "örneklem içinde görülen örüntü örneklem dışında kayboluyor",
                     "kararsiz_yalniz_orneklem_disinda_gorunuyor": "örüntü yalnızca örneklem dışı dönemde görünüyor",
                     "oruntu_iki_donemde_de_desteklenmiyor": "örüntü iki dönemde de istatistiksel olarak desteklenmiyor"}[karar]
            cumleler.append(f"Örüntü kararsız: {neden} {kararlilik_atfi}.")
        coklu = k.atif(arac, "Coklu test riski", tur="uyari")
        cumleler.append(f"Ayrıca çoklu test riski vardır: çok sayıda gün kombinasyonu denendiğinde bazıları yalnızca şansla anlamlı görünür {coklu}.")
        uyarilar = ["Çoklu test riski: tek bir örüntünün bulunması kanıt sayılmaz.", "Geçmiş örüntü gelecekte devam etmeyebilir."]
        if "orneklem_disi" not in c:
            uyarilar.append("Örneklem dışı dönem verilmediği için kalıcılık sınanmadı.")
        return {"eylem": eylem, "aciklama": " ".join(cumleler), "uyarilar": uyarilar}
