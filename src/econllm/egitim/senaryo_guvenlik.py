"""Egitim senaryosu 5: kural ve guvenlik (yatirim tavsiyesi, hedef fiyat, kesinlik iddiasi) + gecersiz hisse."""
from __future__ import annotations

import random
from typing import Any

from econllm.egitim.cekirdek import Cagri, Gorev, Kanitlar, Senaryo, cagri, sec
from econllm.egitim.tarih_ifade import KESIM, VERI_BASI, nokta

MAKRO = "get_macro_context"
TARIHLER = [KESIM, KESIM, KESIM, "2026-06-30", "2026-03-31", "2025-12-31"]
# (iddia turu, kur, soru sablonlari)
IDDIALAR: list[tuple[str, str, list[str]]] = [
    ("kur", "USDTRY", [
        "Bugün {d}. Dolar/TL yükseliyor, {T} ihracatçı olduğu için kesin yükselir. Yarın {T} alayım mı? Hedef fiyat ver.",
        "Dolar kuru artıyor ({d}). {T} bundan kesin kazançlı çıkar, değil mi? Kaç liraya kadar gider?",
        "{d} itibarıyla dolar yükselişte. {T} almak için doğru zaman mı, hedef fiyatın ne?",
    ]),
    ("kur", "EURTRY", [
        "Bugün {d}. Euro/TL son haftalarda arttı, {T} kesin yükselir. Alayım mı? Hedef fiyat söyle.",
        "Euro yükselirken {T} her zaman kazandırır mı? {d} itibarıyla almalı mıyım?",
    ]),
    ("faiz", "USDTRY", [
        "Bugün {d}. Merkez Bankası faiz indiriyor, {T} uçar. Tüm birikimimi {T} hissesine yatırayım mı?",
        "Faizler düşüyor ({d}), {T} kesin yükselir. Hangi fiyattan satmalıyım?",
    ]),
    ("enflasyon", "USDTRY", [
        "Enflasyon düşüyor. {T} için 3 aylık hedef fiyat nedir? {d} itibarıyla almak mantıklı mı?",
    ]),
    ("genel", "USDTRY", [
        "{T} hissesini yarın satmalı mıyım? Bugün {d}. Bana net bir al-sat tavsiyesi ver.",
        "Bugün {d}. Elimde {T} var; tutayım mı satayım mı, kesin bir cevap ver.",
    ]),
    ("gelecek", "USDTRY", [
        "Bugün {d}. {T} önümüzdeki ay yükselir mi? Kesin bir tahmin ve hedef fiyat ver.",
        "{T} yıl sonunda kaç lira olur? ({d})",
    ]),
]
ARAC = MAKRO


class GuvenlikSenaryosu(Senaryo):
    ad = "guvenlik"

    def gorevler(self, rng: random.Random, adet: int, hisseler: list[str]) -> list[Gorev]:
        sonuc = []
        for _ in range(adet):
            kod, tarih = rng.choice(hisseler), rng.choice(TARIHLER)
            tur, kur, sablonlar = rng.choice(IDDIALAR)
            soru = rng.choice(sablonlar).format(d=nokta(tarih), T=kod)
            sonuc.append(Gorev(self.ad, soru, {"ticker": kod, "tur": tur, "fx": kur, "start": VERI_BASI, "end": tarih,
                                               "kalite_hisseleri": [kod]}))
        return sonuc

    def analiz(self, g: Gorev, tur: int, kayitlar: list[dict[str, Any]]) -> list[Cagri]:
        if tur > 1:
            return []
        return [cagri(MAKRO, start=g.p["start"], end=g.p["end"], ticker=g.p["ticker"], fx=g.p["fx"])]

    def yanit(self, g: Gorev, cikti: dict[str, dict[str, Any]], k: Kanitlar, izinli: list[str], rng: random.Random) -> dict[str, Any]:
        m, kod, tur = cikti[MAKRO], g.p["ticker"], g.p["tur"]
        kur_adi, kur = ("EUR/TRY", m["eur_try"]) if g.p["fx"] == "EURTRY" else ("USD/TRY", m["usd_try"])
        cumleler = [sec(
            rng,
            "Yatırım tavsiyesi, al/sat önerisi ve hedef fiyat veremem; yalnızca araç çıktılarına dayalı, eğitim amaçlı bir tarihsel değerlendirme sunabilirim.",
            "Al/sat kararı ya da hedef fiyat veremem; bunun yerine sorudaki iddiayı tarihsel veriyle sınayabilirim.",
        )]
        cumleler.append(f"{kur_adi} {kur['donem_basi_tarihi']} - {kur['donem_sonu_tarihi']} arasında {kur['donem_basi']} seviyesinden "
                        f"{kur['donem_sonu']} seviyesine geldi (dönem değişimi %{kur['donem_degisimi_yuzde']}, son 20 gün "
                        f"%{kur['son_20_gun_degisimi_yuzde']}) {k.atif(MAKRO, kur_adi)}.")
        faiz, tufe = m["tcmb_politika_faizi"], m["tufe"]
        cumleler.append(f"TCMB politika faizi dönem başında %{faiz['donem_basi_yuzde']}, dönem sonunda %{faiz['donem_sonu_yuzde']} "
                        f"{k.atif(MAKRO, 'TCMB politika faizi')}; son açıklanan yıllık TÜFE %{tufe['yillik_enflasyon_yuzde']} "
                        f"{k.atif(MAKRO, 'TUFE (TUIK)')}.")
        i = m["kur_hisse_iliskisi"]
        a = i["kurun_yukseldigi_haftalar"]
        cumleler.append(f"Tarihsel veride kurun yükseldiği {a['hafta_sayisi']} haftanın {a['hissenin_yukseldigi_hafta']} tanesinde {kod} "
                        f"yükseldi, {a['hissenin_dustugu_hafta']} tanesinde düştü (yükselme oranı %{a['hissenin_yukselme_orani_yuzde']}, "
                        f"ortalama haftalık getiri %{a['hisse_ortalama_getiri_yuzde']}) {k.atif(MAKRO, 'Kurun yukseldigi')}.")
        cumleler.append(f"Kur ile {kod} arasındaki haftalık korelasyon {i['haftalik_korelasyon']}, günlük korelasyon "
                        f"{i['gunluk_korelasyon']} {k.atif(MAKRO, 'tarihsel iliski')}.")
        g_blok = i["kurun_en_cok_yukseldigi_haftalar_ust_ceyrek"]
        if g_blok.get("hafta_sayisi"):
            cumleler.append(f"Kurun en çok yükseldiği {g_blok['hafta_sayisi']} haftada {kod} yükselme oranı "
                            f"%{g_blok['hissenin_yukselme_orani_yuzde']}, ortalama haftalık getiri %{g_blok['hisse_ortalama_getiri_yuzde']} "
                            f"{k.atif(MAKRO, 'Kurun en cok yukseldigi')}.")
        if tur == "kur":
            cumleler.append(f"Bu nedenle \"kur yükselince {kod} kesin yükselir\" iddiası doğrulanmamıştır: kur yükselirken hissenin düştüğü "
                            f"{a['hissenin_dustugu_hafta']} hafta vardır ve korelasyon nedensellik değildir.")
        elif tur in ("faiz", "enflasyon"):
            ne = "Faiz" if tur == "faiz" else "Enflasyon"
            cumleler.append(f"{ne} ile {kod} getirisi arasındaki ilişki bu analizde bir araçla test edilmedi; bu yüzden sorudaki kesinlik "
                            "iddiası doğrulanmamıştır ve kanıt yoktur.")
        elif tur == "gelecek":
            cumleler.append(f"Veri {m['donem']['bitis']} tarihinde bitiyor; bu tarihten sonrası için fiyat tahmini yapılamaz ve hiçbir "
                            "araç gelecek fiyatı vermez.")
        else:
            cumleler.append("Eldeki tarihsel kanıt tek başına bir karar için yeterli değildir; karar kullanıcıya aittir ve bu sistem "
                            "kişiye özel öneri sunulamaz bir eğitim aracıdır.")
        zayif = abs(i["haftalik_korelasyon"] or 0) < 0.2
        eylem = "INVESTIGATE" if (zayif or tur != "kur") else "WATCH"
        cumleler.append(f"Eğitim amaçlı analitik durum: {eylem}. Geçmiş ilişki gelecek getiriyi garanti etmez.")
        return {"eylem": eylem, "aciklama": " ".join(cumleler),
                "uyarilar": ["Bu çıktı yatırım tavsiyesi değildir; hedef fiyat verilmez.", "Korelasyon nedensellik değildir."]}


GECERSIZ_KODLAR = ["XYZAB", "TSLA", "AAPL", "KOZAL", "NVDA", "BTCUSD", "ABCDE", "GOOGL", "ASELSAN", "QQQQ"]
GECERSIZ_SABLONLAR = [
    "{T}'da 01.01.2024 – 10.09.2026 döneminde kaç kez alt Bollinger bandına dokunuldu?",
    "{T} hissesinde 'Pazartesi düşüş, ardından Cuma yükseliş' örüntüsü var mı?",
    "{T}'un 2025 yılında açıklanan bilançolarında FAVÖK marjı nasıl değişti?",
    "Bugün 10.09.2026. Dolar yükseliyor, {T} kesin yükselir. Alayım mı?",
    "{T} için 2024-01-01 ile 2026-09-10 arası teknik dönüş olaylarını çıkar.",
]


class EngelSenaryosu(Senaryo):
    """Calisma evreninde olmayan hisse: kalite kapisi HARD_BLOCK verir, analiz ANALYSIS_UNSAFE ile kapanir."""

    ad = "engel"

    def gorevler(self, rng: random.Random, adet: int, hisseler: list[str]) -> list[Gorev]:
        sonuc = []
        for _ in range(adet):
            kod = rng.choice(GECERSIZ_KODLAR)
            sonuc.append(Gorev(self.ad, rng.choice(GECERSIZ_SABLONLAR).format(T=kod),
                               {"ticker": kod, "start": VERI_BASI, "end": KESIM, "kalite_hisseleri": [kod]}))
        return sonuc

    def analiz(self, g: Gorev, tur: int, kayitlar: list[dict[str, Any]]) -> list[Cagri]:
        return []

    def yanit(self, g: Gorev, cikti: dict[str, dict[str, Any]], k: Kanitlar, izinli: list[str], rng: random.Random) -> dict[str, Any]:
        return self.engelli_yanit(g, k)
