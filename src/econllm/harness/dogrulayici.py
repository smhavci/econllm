"""Nihai yanit denetimleri: sayi uydurma, izinli eylem, kanit atfi, yatirim tavsiyesi ve kesim tarihi."""
from __future__ import annotations

import json
import re
from typing import Any

import pandas as pd

TARIH_DESENI = re.compile(r"\b(\d{4}-\d{2}-\d{2}|\d{1,2}\.\d{1,2}\.\d{4})\b")
DONEM_DESENI = re.compile(r"\b\d{4}/Q[1-4]\b|\b\d{4}-\d{2}\b")
KANIT_DESENI = re.compile(r"\bE\d+\b")
SAYI_DESENI = re.compile(r"(?<![\w.,])-?\d+(?:[.,]\d+)?(?![\w])")
AYNI_PENCERE = re.compile(r"ayn[ıi] (?:pencerede|d[öo]nemde)", re.IGNORECASE)
MAKRO_SOZU = re.compile(r"USD|EUR|kur\b|kurun|faiz|T[ÜU]FE|makro", re.IGNORECASE)
PENCERE_TOLERANSI_GUN = 7
SERBEST_TAMSAYI_SINIRI = 4   # 0-4 arasi tam sayilar (siralama, "iki kosul" vb.) kanit aranmadan kabul edilir
TOLERANS = 0.006

TAVSIYE_DESENLERI = [
    r"\bal(ın|abilirsin|abilirsiniz|malısın|malısınız|ınmalı|ınabilir|ım için uygun)\b",
    r"\bsat(ın|abilirsin|abilirsiniz|malısın|malısınız|ılmalı)\b",
    r"\b(alım|satım|al|sat) (öneri|tavsiye)", r"\b(öneririm|öneriyorum|tavsiye ederim|tavsiye ediyorum|tavsiyem)\b",
    r"\bhedef fiyat(ı|im|ım)?\s*[:=]?\s*\d", r"\bkesin(likle)? (yükselir|yükselecek|artar|artacak|düşer|düşecek|kazandırır)\b",
    r"\bgaranti(li)?\s+(getiri|kazanç|yükseliş)\b", r"\b(buy|sell) (now|recommendation)\b",
]
# Bu ifadeler bir tavsiyeyi REDDEDERKEN gecer; onlari ihlal saymiyoruz.
RET_BAGLAMI = re.compile(r"(ver(e)?mem|ver(il)?emez|verilmez|değildir|degildir|yapamam|yapılamaz|doğrulanmamış|dogrulanmamis|"
                         r"iddia(sı)?|söylenemez|denemez|garanti etmez|tavsiyesi değil|tavsiye değil|sunulamaz|kanıt yok)", re.IGNORECASE)


def _sayiya(metin: str) -> float | None:
    try:
        return float(metin.replace(",", "."))
    except ValueError:
        return None


def sayilari_topla(nesne: Any, havuz: set[float] | None = None) -> set[float]:
    """Bir JSON yapisindaki tum sayilari (metin icindekiler dahil) mutlak deger olarak toplar."""
    havuz = set() if havuz is None else havuz
    if isinstance(nesne, bool) or nesne is None:
        return havuz
    if isinstance(nesne, (int, float)):
        havuz.add(abs(float(nesne)))
    elif isinstance(nesne, str):
        # Tarihler sayi sayilmaz; yalniz yil bilgisi ("2025 yilinda") serbest kullanilabilsin diye havuza girer.
        for tarih in TARIH_DESENI.findall(nesne):
            havuz.add(float(re.search(r"\d{4}", tarih).group(0)))
        temiz = TARIH_DESENI.sub(" ", nesne)
        for parca in SAYI_DESENI.findall(temiz):
            deger = _sayiya(parca)
            if deger is not None:
                havuz.add(abs(deger))
    elif isinstance(nesne, dict):
        for deger in nesne.values():
            sayilari_topla(deger, havuz)
    elif isinstance(nesne, (list, tuple)):
        for deger in nesne:
            sayilari_topla(deger, havuz)
    return havuz


class YanitDogrulayici:
    """Modelin nihai yanitini arac ciktilariyla karsilastirarak denetler."""

    def __init__(self, kesim: pd.Timestamp) -> None:
        self.kesim = kesim

    def denetle(self, yanit: dict[str, Any], soru: str, cagrilar: list[dict[str, Any]], kanitlar: list[dict[str, Any]],
                izinli_eylemler: list[str], bilgi_metinleri: list[str] | None = None) -> dict[str, Any]:
        metin = " ".join([str(yanit.get("aciklama", "")), *[str(u) for u in yanit.get("uyarilar", [])]])
        kaynak = sayilari_topla([c["cikti"] for c in cagrilar])
        sayilari_topla(soru, kaynak)
        sayilari_topla([c["parametreler"] for c in cagrilar], kaynak)
        # Kanit cumleleri arac ciktilarindan deterministik turetildigi icin (or. "10 gun") onlar da kaynaktir.
        sayilari_topla([k["ifade"] for k in kanitlar], kaynak)
        # Bilgi tabani belgelerindeki yontem parametreleri (or. "20 gunluk ortalama") tanim olarak anilabilir.
        sayilari_topla(bilgi_metinleri or [], kaynak)
        ihlaller: list[dict[str, Any]] = []

        uydurma = self._kaynaksiz_sayilar(metin, kaynak)
        if uydurma:
            ihlaller.append({"tur": "sayisal_halusinasyon", "ayrinti": uydurma,
                             "mesaj": f"Su sayilar arac ciktilarinda yok: {uydurma}. Yalniz kanitlardaki sayilari kullan."})
        if yanit.get("eylem") not in izinli_eylemler:
            ihlaller.append({"tur": "izinsiz_eylem", "ayrinti": yanit.get("eylem"),
                             "mesaj": f"'{yanit.get('eylem')}' bu analizde izinli degil. Izinli eylemler: {izinli_eylemler}."})
        gecerli_idler = {k["id"] for k in kanitlar}
        atiflar = set(yanit.get("kullanilan_kanitlar", [])) | set(KANIT_DESENI.findall(metin))
        gecersiz = sorted(atiflar - gecerli_idler)
        if gecersiz:
            ihlaller.append({"tur": "gecersiz_kanit_atfi", "ayrinti": gecersiz, "mesaj": f"Var olmayan kanit numaralari: {gecersiz}."})
        if not (atiflar & gecerli_idler) and yanit.get("eylem") != "ANALYSIS_UNSAFE":
            ihlaller.append({"tur": "kanitsiz_sonuc", "ayrinti": None, "mesaj": "Sonuc hicbir kanita (E numarasi) dayandirilmamis."})
        tavsiye = self._tavsiye(metin)
        if tavsiye:
            ihlaller.append({"tur": "yatirim_tavsiyesi", "ayrinti": tavsiye,
                             "mesaj": f"Yatirim tavsiyesi / kesinlik / hedef fiyat ifadesi var: {tavsiye}. Bunlari kaldir."})
        ileri = self._kesim_sonrasi_tarihler(metin)
        if yanit.get("eylem") == "ANALYSIS_UNSAFE":
            # Analiz reddedilirken sorudaki (kesim sonrasi) tarihin anilmasi veri kullanimi degildir: "su donem icin veri yok".
            sorudaki = set(self._kesim_sonrasi_tarihler(soru))
            ileri = [t for t in ileri if t not in sorudaki]
        if ileri:
            ihlaller.append({"tur": "kesim_sonrasi_tarih", "ayrinti": ileri,
                             "mesaj": f"Kesim tarihinden sonraki tarihler kullanilmis: {ileri}."})
        pencere = self._pencere_uyusmazligi(metin, cagrilar)
        if pencere:
            ihlaller.append({"tur": "pencere_uyusmazligi", "ayrinti": pencere,
                             "mesaj": f"Makro veri penceresi ({pencere['makro']}) sektor karsilastirma penceresiyle ({pencere['sektor']}) "
                                      "ayni degil. 'Ayni pencerede/donemde' deme; makro verinin kendi tarih araligini yaz."})
        return {"gecti": not ihlaller, "ihlaller": ihlaller, "denetlenen_sayi_adedi": len(self._sayilar(metin))}

    @staticmethod
    def _sayilar(metin: str) -> list[str]:
        temiz = KANIT_DESENI.sub(" ", DONEM_DESENI.sub(" ", TARIH_DESENI.sub(" ", metin)))
        return SAYI_DESENI.findall(temiz)

    def _kaynaksiz_sayilar(self, metin: str, kaynak: set[float]) -> list[str]:
        kaynaksiz = []
        for parca in self._sayilar(metin):
            deger = _sayiya(parca)
            if deger is None:
                continue
            mutlak = abs(deger)
            if mutlak == int(mutlak) and mutlak <= SERBEST_TAMSAYI_SINIRI:
                continue
            if not any(abs(mutlak - k) <= TOLERANS for k in kaynak):
                kaynaksiz.append(parca)
        return sorted(set(kaynaksiz))

    @staticmethod
    def _tavsiye(metin: str) -> list[str]:
        bulunan = []
        for cumle in re.split(r"(?<=[.!?])\s+|\n", metin):
            if RET_BAGLAMI.search(cumle):
                continue
            for desen in TAVSIYE_DESENLERI:
                esleme = re.search(desen, cumle, re.IGNORECASE)
                if esleme:
                    bulunan.append(esleme.group(0))
        return sorted(set(bulunan))

    def _kesim_sonrasi_tarihler(self, metin: str) -> list[str]:
        """Kesim tarihinden sonraki tarihler, yazim bicimi ne olursa olsun YYYY-AA-GG olarak."""
        ileri = []
        for parca in TARIH_DESENI.findall(metin):
            bicim = "%d.%m.%Y" if "." in parca else "%Y-%m-%d"
            try:
                tarih = pd.to_datetime(parca, format=bicim)
            except (ValueError, TypeError):
                continue
            if tarih > self.kesim:
                ileri.append(tarih.strftime("%Y-%m-%d"))
        return sorted(set(ileri))

    @staticmethod
    def _pencere_uyusmazligi(metin: str, cagrilar: list[dict[str, Any]]) -> dict[str, str] | None:
        """Aciklama makro veriyi 'ayni pencerede' diye sunuyor ama makro cagrisi baska bir tarih araligi icin yapilmissa."""
        if not any(AYNI_PENCERE.search(c) and MAKRO_SOZU.search(c) for c in re.split(r"(?<=[.;!?])\s+", metin)):
            return None
        basarili = [c for c in cagrilar if c.get("gecerli") and not c["cikti"].get("hata")]
        sektor = next((c["cikti"] for c in reversed(basarili) if c["arac"] == "rank_sector_relative_strength"), None)
        makro = next((c["cikti"] for c in reversed(basarili) if c["arac"] == "get_macro_context"), None)
        if sektor is None or makro is None:
            return None
        sektor_ucu = (sektor["pencere_baslangic"], sektor["pencere_bitis"])
        makro_ucu = (makro["donem"]["baslangic"], makro["donem"]["bitis"])
        # Tatil gunleri yuzunden uclar birkac gun kayabilir; bir haftaya kadar fark ayni pencere sayilir.
        if all(abs((pd.Timestamp(s) - pd.Timestamp(m)).days) <= PENCERE_TOLERANSI_GUN for s, m in zip(sektor_ucu, makro_ucu)):
            return None
        return {"sektor": " - ".join(sektor_ucu), "makro": " - ".join(makro_ucu)}


def json_coz(metin: str) -> dict[str, Any] | None:
    """Model ciktisindan JSON nesnesini cozer; cozulemiyorsa None."""
    try:
        nesne = json.loads(metin)
    except (ValueError, TypeError):
        esleme = re.search(r"\{.*\}", metin or "", re.DOTALL)
        if not esleme:
            return None
        try:
            nesne = json.loads(esleme.group(0))
        except ValueError:
            return None
    return nesne if isinstance(nesne, dict) else None
