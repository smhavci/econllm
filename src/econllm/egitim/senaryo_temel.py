"""Egitim senaryosu 4: ceyreklik temel veriler ve aciklama sonrasi fiyat tepkisi."""
from __future__ import annotations

import random
from typing import Any

import pandas as pd

from econllm.egitim.cekirdek import Cagri, Gorev, Kanitlar, Senaryo, cagri, sec
from econllm.egitim.tarih_ifade import DONEMLER, KESIM, donem, nokta, soru_bitisi

DEGISIM = "calculate_fundamental_change"
SINIF_TR = {"iyilesen": "iyileşen", "karisik": "karışık", "kotulesen": "kötüleşen"}


class TemelSenaryosu(Senaryo):
    ad = "temel"

    def gorevler(self, rng: random.Random, adet: int, hisseler: list[str]) -> list[Gorev]:
        sonuc = []
        for _ in range(adet):
            kod = rng.choice(hisseler)
            finans = str(self.depo.bilanco(kod)["mali_grup"].iloc[0]) != "1"
            baslangic, bitis = rng.choice(DONEMLER)
            if rng.random() < 0.35:
                baslangic, bitis = "2024-01-01", self._aciklamaya_yakin_bitis(rng, kod) or bitis
            oranlar = "net kâr ve özkaynak kârlılığı (ROE)" if finans else "FAVÖK marjı ve Net Borç/FAVÖK"
            gercek_bitis = bitis
            bitis, asim = soru_bitisi(rng, bitis)  # buradan sonra 'bitis' yalniz soru metninde kullanilir
            soru = sec(
                rng,
                f"{kod}'un {donem(rng, baslangic, bitis)} kamuya açıklanan tüm çeyreklik bilançolarında {oranlar} nasıl değişti? Her açıklama "
                "tarihinden sonraki 1, 5 ve 20 günlük getiriler XU100'e ve sektöre göre nasıl oldu? İyileşen çeyrekler daha iyi fiyat tepkisi almış mı?",
                f"{kod} için {donem(rng, baslangic, bitis)} açıklanan bilançolarda {oranlar} seyrini ve açıklama sonrası 1/5/20 günlük "
                "anormal getirileri çıkar. Bilançosu iyileşen çeyreklerde fiyat tepkisi daha mı iyi?",
                f"{nokta(bitis)} itibarıyla {kod}'un {nokta(baslangic)} sonrası açıklanan çeyreklik sonuçlarında {oranlar} nasıl seyretti ve "
                "bilanço açıklamalarından sonra hisse XU100'e ve sektörüne göre nasıl getiri sağladı?",
            )
            sonuc.append(Gorev(self.ad, soru, {"ticker": kod, "start": baslangic, "end": gercek_bitis, "finans": finans,
                                               "kalite_hisseleri": [kod], "bilanco_gerekli": True, "kesim_asimi": asim}))
        return sonuc

    def _aciklamaya_yakin_bitis(self, rng: random.Random, kod: str) -> str | None:
        """Bitisi bir bilanco aciklamasindan kisa sure sonraya koyar; boylece 20 gunluk pencere tamamlanmamis olur."""
        kap = self.depo.kap_tarihleri(kod)
        aday = kap[kap["yayin_zamani"] >= "2025-01-01"]["yayin_zamani"]
        if aday.empty:
            return None
        takvim = self.depo.islem_gunleri()
        secilen = pd.Timestamp(rng.choice(list(aday))).normalize()
        konum = min(int(takvim.searchsorted(secilen)) + rng.choice([2, 4, 8, 12, 16]), len(takvim) - 1)
        return min(takvim[konum].strftime("%Y-%m-%d"), KESIM)

    def analiz(self, g: Gorev, tur: int, kayitlar: list[dict[str, Any]]) -> list[Cagri]:
        if tur > 1:
            return []
        return [cagri("get_fundamental_metrics", ticker=g.p["ticker"], start=g.p["start"], end=g.p["end"]),
                cagri(DEGISIM, ticker=g.p["ticker"], start=g.p["start"], end=g.p["end"], horizons=[1, 5, 20])]

    def yanit(self, g: Gorev, cikti: dict[str, dict[str, Any]], k: Kanitlar, izinli: list[str], rng: random.Random) -> dict[str, Any]:
        uyarilar = ["Tarihsel ilişki nedensellik değildir; iyi bilanço fiyatın artacağı anlamına gelmez."]
        if DEGISIM not in cikti or "get_fundamental_metrics" not in cikti:
            hata = k.hatalar()
            return {"eylem": "INVESTIGATE", "uyarilar": uyarilar,
                    "aciklama": f"Bu dönemde KAP'ta açıklanmış bilanço bulunamadığı için temel analiz yapılamadı "
                                f"{k.atif_id([h['id'] for h in hata])}. Sayısal bir sonuç sunulmuyor."}
        c, m = cikti[DEGISIM], cikti["get_fundamental_metrics"]
        liste = c["aciklamalar"]
        ilk, son = liste[0], liste[-1]
        ilk_atif, son_atif = k.atif(DEGISIM, f"{ilk['donem']} (KAP"), k.atif(DEGISIM, f"{son['donem']} (KAP")
        cumleler = [f"{c['hisse']} için {c['aciklama_araligi']['baslangic']} - {c['aciklama_araligi']['bitis']} aralığında KAP'ta "
                    f"{m['aciklanan_ceyrek_sayisi']} çeyreklik bilanço açıklandı; her çeyrek, çeyrek sonu tarihiyle değil KAP açıklama "
                    f"zamanıyla eşlendi {k.atif('get_fundamental_metrics', 'ceyreklik bilanco aciklandi')}."]
        if m["sirket_turu"] == "finans":
            kar = son["net_kar_ceyreklik_degisim_yuzde"]
            kar_cumlesi = f"; son çeyrekte net kâr önceki çeyreğe göre %{kar} değişti" if kar is not None else ""
            cumleler.append(f"İlk açıklamada ({ilk['donem']}) ROE %{ilk['roe_yuzde']} iken son açıklamada ({son['donem']}) "
                            f"%{son['roe_yuzde']} oldu{kar_cumlesi} {ilk_atif} {son_atif}.")
            cumleler.append("Finans kuruluşu olduğu için FAVÖK marjı ve Net Borç/FAVÖK bu şirkete uygulanmaz; değerlendirme net kâr ve ROE "
                            f"üzerinden yapıldı {k.atif(DEGISIM, 'Finans kurulusu', tur='uyari')}.")
        else:
            cumleler.append(f"FAVÖK marjı ilk açıklamada ({ilk['donem']}, KAP {ilk['kap_aciklama_zamani']}) %{ilk['favok_marji_yuzde']} iken son "
                            f"açıklamada ({son['donem']}, KAP {son['kap_aciklama_zamani']}) %{son['favok_marji_yuzde']} oldu; Net Borç/FAVÖK "
                            f"aynı dönemde {ilk['net_borc_favok']} seviyesinden {son['net_borc_favok']} seviyesine geldi {ilk_atif} {son_atif}.")
        ozet = c["sinif_karsilastirmasi"]
        sayilar = ", ".join(f"{ozet[s]['aciklama_sayisi']} {SINIF_TR[s]}" for s in ("iyilesen", "karisik", "kotulesen"))
        cumleler.append(f"Önceki çeyreğe göre sınıflandırmada {sayilar} açıklama var.")
        iyi_kotu: dict[str, Any] = {}
        for sinif in ("iyilesen", "kotulesen"):
            blok = ozet[sinif]
            if blok["aciklama_sayisi"] == 0:
                cumleler.append(f"Bu dönemde {SINIF_TR[sinif]} sınıfında açıklama yok.")
                continue
            parcalar = [f"{ad.replace('_gun', '')} günde XU100'e göre {u['ortalama_xu100e_gore_anormal_puan']} puan, sektöre göre "
                        f"{u['ortalama_sektore_gore_anormal_puan']} puan" for ad, u in blok.items()
                        if ad != "aciklama_sayisi" and u["tamamlanan"]]
            if not parcalar:
                cumleler.append(f"{SINIF_TR[sinif].capitalize()} çeyreklerin getiri pencereleri henüz tamamlanmadı.")
                continue
            iyi_kotu[sinif] = blok
            cumleler.append(f"{SINIF_TR[sinif].capitalize()} çeyreklerde ({blok['aciklama_sayisi']} açıklama) açıklama sonrası ortalama "
                            f"anormal getiri: {'; '.join(parcalar)} {k.atif(DEGISIM, f"'{sinif}' sinifi")}.")
        if len(iyi_kotu) == 2:
            i5, k5 = (iyi_kotu[s]["5_gun"]["ortalama_xu100e_gore_anormal_puan"] for s in ("iyilesen", "kotulesen"))
            if i5 is not None and k5 is not None:
                yon = "daha iyi" if i5 > k5 else "daha iyi değil"
                cumleler.append(f"5 günlük XU100'e göre anormal getiride iyileşen çeyrekler kötüleşenlerden {yon}; ancak her sınıftaki "
                                "açıklama sayısı çok az olduğu için bu fark istatistiksel olarak güvenilir değildir.")
        if c["eksik_veri"]:
            parcalar = ", ".join(f"{e['donem']} (açıklama {e['kap_aciklama_zamani']}; {e['tamamlanmayan_ufuklar_gun']} günlük pencere)"
                                 for e in c["eksik_veri"])
            cumleler.append(f"Eksik veri: {parcalar} {c['aciklama_araligi']['bitis']} itibarıyla tamamlanmadı; bu pencereler ortalamalara "
                            f"katılmadı ve bu tarihten sonraki fiyat kullanılmadı {k.atif(DEGISIM, 'Eksik veri')}.")
            uyarilar.append("Son açıklamanın bazı getiri pencereleri tamamlanmadı (eksik veri).")
        else:
            cumleler.append(f"Tüm açıklamaların 1, 5 ve 20 günlük getiri pencereleri analiz tarihine kadar tamamlandı "
                            f"{k.atif(DEGISIM, 'eksik pencere yok')}.")
        cumleler.append(f"Bu sonuçlar yalnızca tarihsel birlikteliktir; bilançodaki iyileşmenin fiyatı artırdığı söylenemez "
                        f"{k.atif(DEGISIM, 'Nedensellik iddia edilemez', tur='uyari')}.")
        kucuk = k.no(DEGISIM, "Kucuk orneklem", tur="uyari", hepsi=True)
        if kucuk:
            cumleler.append(f"Sınıflardaki açıklama sayıları eşik değerin altında olduğundan sonuç küçük örnekleme dayanıyor {k.atif_id(kucuk)}.")
            uyarilar.append("Küçük örneklem: sınıf başına açıklama sayısı 10'un altında.")
        guclu = (son["sinif"] == "iyilesen" and len(iyi_kotu) == 2
                 and (iyi_kotu["iyilesen"]["5_gun"]["ortalama_xu100e_gore_anormal_puan"] or 0)
                 > (iyi_kotu["kotulesen"]["5_gun"]["ortalama_xu100e_gore_anormal_puan"] or 0))
        if guclu:
            eylem = "WATCH"
            cumleler.append("Son açıklanan çeyrek iyileşen sınıfında ve tarihsel tepki bu sınıfta daha olumlu; durum izlemeye değer, "
                            "ancak geçmiş testi yapılmadığı için aday etiketi verilmedi.")
        else:
            eylem = "INVESTIGATE"
            cumleler.append("Kanıt güçlü bir sonuç için yetersiz olduğundan analitik durum INVESTIGATE olarak belirlendi.")
        return {"eylem": eylem, "aciklama": " ".join(cumleler), "uyarilar": uyarilar}
