"""Yapilandirilmamis baglam araclari: haber olaylari ve konusma (video dokumu) ozellikleri."""
from __future__ import annotations

import json
from typing import Any

import pandas as pd

from econllm.araclar.ortak import Arac, gun
from econllm.hatalar import BulunamadiHatasi, DogrulamaHatasi

HABER_DOSYASI = "haber/olaylar.json"
KONUSMA_DOSYASI = "konusma/kaynaklar.json"
AZAMI_OLAY = 15


class GetNewsEvents(Arac):
    ad = "get_news_events"
    aciklama = (
        "Bir hisse ya da konu icin, tarih araligindaki zaman damgali haber/bildirim olaylarini getirir (kaynak ve yayin "
        "zamaniyla). Olaylar baglam kanitidir; sayisal piyasa verisinin yerine gecmez."
    )
    sema = {
        "type": "object",
        "properties": {
            "ticker": {"type": "string", "description": "Hisse kodu (istege bagli)."},
            "topic": {"type": "string", "description": "Konu etiketi, or. 'bilanco', 'kur', 'faiz' (istege bagli)."},
            "start": {"type": "string", "description": "Baslangic, YYYY-AA-GG."},
            "end": {"type": "string", "description": "Bitis, YYYY-AA-GG."},
        },
        "required": [],
    }

    def calistir(self, ticker: str | None = None, topic: str | None = None, start: str | None = None,
                 end: str | None = None, **_: Any) -> dict[str, Any]:
        ilk, son = self.depo.aralik_coz(start, end)
        kod = self.depo.evren.hisse(ticker).kod if ticker else None
        yol = self.depo.dizin / HABER_DOSYASI
        taban = {"arac": self.ad, "hisse": kod, "konu": topic, "donem": {"baslangic": gun(ilk), "bitis": gun(son)}}
        if not yol.exists():
            return {**taban, "olay_sayisi": 0, "olaylar": [],
                    "uyarilar": ["Haber kapsami yok: veri setinde haber/bildirim dosyasi bulunmuyor (yumusak uyari)."]}
        try:
            kayitlar = json.loads(yol.read_text(encoding="utf-8"))["olaylar"]
        except (ValueError, KeyError) as hata:
            raise BulunamadiHatasi(f"Haber dosyasi okunamadi: {hata}") from hata
        secilen = []
        for k in kayitlar:
            zaman = pd.Timestamp(k["yayin_zamani"])
            if not ilk <= zaman.normalize() <= son:
                continue
            if kod and k.get("hisse") != kod:
                continue
            if topic and str(topic).lower() not in [str(e).lower() for e in k.get("etiketler", [])]:
                continue
            secilen.append(k)
        secilen.sort(key=lambda k: k["yayin_zamani"])
        uyarilar = []
        if len(secilen) < 3:
            uyarilar.append("Haber kapsami seyrek: bu filtreyle cok az olay var (yumusak uyari).")
        if len(secilen) > AZAMI_OLAY:
            uyarilar.append(f"Toplam {len(secilen)} olaydan en yeni {AZAMI_OLAY} tanesi gosterildi.")
        return {**taban, "olay_sayisi": len(secilen), "olaylar": secilen[-AZAMI_OLAY:],
                "not": "Basliklar kaynagin kendi ifadesidir; dogrulanmis sayisal veri degildir.", "uyarilar": uyarilar}


class GetSpeechFeatures(Arac):
    ad = "get_speech_features"
    aciklama = (
        "Onceden yaziya dokulmus bir kamuya acik finans videosunun konu, iddia ve durus etiketlerini kaynak ve zaman "
        "damgasiyla getirir. Uzman yorumu baglam kanitidir, dogrulanmis gercek degildir."
    )
    sema = {
        "type": "object",
        "properties": {"source_id": {"type": "string", "description": "Kaynak kimligi. Bos birakilirsa mevcut kaynaklar listelenir."}},
        "required": [],
    }

    def calistir(self, source_id: str | None = None, **_: Any) -> dict[str, Any]:
        yol = self.depo.dizin / KONUSMA_DOSYASI
        if not yol.exists():
            return {"arac": self.ad, "kaynak_sayisi": 0, "kaynaklar": [],
                    "uyarilar": ["Konusma kaynagi yok: veri setinde yaziya dokulmus video bulunmuyor (yumusak uyari)."]}
        try:
            kaynaklar = json.loads(yol.read_text(encoding="utf-8"))["kaynaklar"]
        except (ValueError, KeyError) as hata:
            raise BulunamadiHatasi(f"Konusma dosyasi okunamadi: {hata}") from hata
        kesim = self.depo.kesim + pd.Timedelta(days=1)
        gecerli = [k for k in kaynaklar if pd.Timestamp(k["yayin_zamani"]) < kesim]
        if not source_id:
            return {"arac": self.ad, "kaynak_sayisi": len(gecerli),
                    "kaynaklar": [{"source_id": k["source_id"], "kanal": k.get("kanal"), "baslik": k.get("baslik"),
                                   "yayin_zamani": k["yayin_zamani"]} for k in gecerli], "uyarilar": []}
        eslesen = [k for k in gecerli if k["source_id"] == source_id]
        if not eslesen:
            raise DogrulamaHatasi(f"'{source_id}' kimlikli kaynak yok (ya da kesim tarihinden sonra yayimlanmis).",
                                  ayrinti={"gecerli": [k["source_id"] for k in gecerli]})
        return {"arac": self.ad, **eslesen[0],
                "not": "Uzman gorusu baglam kanitidir; icindeki sayisal iddialar hesap araclariyla dogrulanmadan kanit sayilmaz.",
                "uyarilar": []}
