"""Arac cagrisi ile soru arasindaki tutarlilik denetimi.

Model bir araci, soruda hic gecmeyen bir hisse ya da soruda gecmeyen gunlerle cagirirsa, ya da soruda acikca
istenen ileri getiri suresini ("sonraki 10 gunde") cagriya koymazsa cagri calistirilmaz; modele nedeni bildirilir
ve bir duzeltme hakki verilir. Kurallar geneldir: belirli bir soruya ya da hisseye
ozel hicbir eslestirme icermez. Amac, "sayilar dogru ama baska bir sorunun cevabi" durumunu engellemektir.
"""
from __future__ import annotations

import re
from typing import Any

from econllm.araclar.takvim import GUN_ADLARI, GUN_ESLEME
from econllm.araclar.teknik import VARSAYILAN_UFUKLAR as TEKNIK_UFUKLAR
from econllm.araclar.temel import UFUKLAR as TEMEL_UFUKLAR
from econllm.ayarlar import Evren

# Sorudaki gun adlari (sadelestirilmis metinde aranir). 'cuma', 'cumartesi' ile karismasin diye ayrica sinirlanir.
GUN_DESENLERI = {0: r"pazartesi|monday", 1: r"sali|tuesday", 2: r"carsamba|wednesday", 3: r"persembe|thursday",
                 4: r"cuma(?!rtesi)|friday"}
GUN_DESENI = re.compile("|".join(f"(?P<g{no}>(?<![a-z])(?:{desen}))" for no, desen in GUN_DESENLERI.items()))
# Iki gun adi arasinda yalniz ek ve tire varsa ("Pazartesi–Carsamba", "Pazartesi'den Carsamba'ya") aradaki gunler de kastedilir.
ARALIK_ISARETI = re.compile(r"^['’]?(?:dan|den|tan|ten)\s+$|^['’]?[a-z]{0,3}\s*[-–—]\s*$")
TUM_GUNLER = re.compile(r"hafta ici|her gun|tum gunler|haftanin (?:her|tum) gun")
GUN_PARAMETRELERI = ("condition_days", "target_days")
GUN_KODLARI = ["MON", "TUE", "WED", "THU", "FRI"]
# Sorudaki yon sozleri (sadelestirilmis metinde) ve arac parametresindeki karsiliklari.
YON_DESENLERI = {"down": re.compile(r"(?<![a-z])(?:dus(?:er|us|uyor|mus|tu)|geriler|falls?|drops?|down)"),
                 "up": re.compile(r"(?<![a-z])(?:yuksel|artar|artis|rises?|up(?![a-z]))")}
# Soruda acikca istenen ileri getiri sureleri: "sonraki 5 ve 20 gunde", "sonraki 10 islem gununde", "10 gun sonra".
SAYI_LISTESI = r"\d+(?:\s*(?:,|ve|and)\s*\d+)*"
UFUK_DESENLERI = (re.compile(rf"sonraki\s+({SAYI_LISTESI})\s*(?:islem\s+)?gun"),
                  re.compile(rf"(?<![\d.])({SAYI_LISTESI})\s*(?:islem\s+)?gun\s+sonra"),
                  # Ingilizce karsiliklari: "in the next 5 and 10 days", "after 15 days", "10 trading days later".
                  re.compile(rf"(?:next|following|after)\s+({SAYI_LISTESI})\s*(?:trading\s+)?days?(?![a-z])"),
                  re.compile(rf"(?<![\d.])({SAYI_LISTESI})\s*(?:trading\s+)?days?\s+(?:later|afterwards)"))
# Ufuk parametresi alan araclar ve parametre verilmediginde kullandiklari varsayilan sureler.
UFUK_VARSAYILANLARI = {"detect_reversal_events": TEKNIK_UFUKLAR, "calculate_fundamental_change": TEMEL_UFUKLAR}
AZAMI_UFUK = 60  # araclarin kabul ettigi ust sinir; daha uzun bir sure istenmisse bu denetim uygulanamaz
# Hisse ve sektor icermeyen ama makro gostergeleri soran soru: kalite kontrolu yalniz donem icin calisir.
MAKRO_SOZU = re.compile(r"faiz|enflasyon|tufe|dolar|euro|(?<![a-z])kur(?![a-z])|doviz|(?<![a-z])usd|(?<![a-z])eur|tcmb|merkez bankasi|(?<![a-z])fed(?![a-z])"
                        r"|interest rate|policy rate|inflation|dollar|exchange rate|central bank|(?<![a-z])cpi(?![a-z])")
KALITE_ARACI = "check_data_quality"
HABER_ARACI = "get_news_events"
# Soru genel olarak bildirim/haber istiyorsa ve bir konu adi anmiyorsa haber cagrisi konuya gore daraltilamaz.
HABER_SOZU = re.compile(r"bildirim|haber|duyuru|(?<![a-z])kap(?![a-z])|news|disclosure|announcement")


class SoruDenetcisi:
    """Tek bir soru icin: hangi hisseler ve hangi gunler soruya dayaniyor?"""

    def __init__(self, evren: Evren, soru: str) -> None:
        self.evren = evren
        self.sorudaki_hisseler = evren.metindeki_hisseler(soru)
        gruplar = evren.metindeki_gruplar(soru) | {evren.grup_kodu(k) for k in self.sorudaki_hisseler}
        self.izinli_hisseler = set(self.sorudaki_hisseler)
        for grup in gruplar:
            self.izinli_hisseler.update(evren.grup_uyeleri(grup))
        self.sorudaki_gunler, self.gun_denetimi = self._gunler(Evren.metin_sade(soru))
        self.sorudaki_ufuklar = self._ufuklar(Evren.metin_sade(soru))
        self.sorudaki_yon = self._yon(Evren.metin_sade(soru))
        self.sade_soru = Evren.metin_sade(soru)
        self.hissesiz_makro = not self.izinli_hisseler and bool(MAKRO_SOZU.search(self.sade_soru))
        self.reddedilen_hisseler: set[str] = set()

    @staticmethod
    def _ufuklar(sade: str) -> set[int]:
        """Soruda 'sonraki N gun' ya da 'N gun sonra' bicimde acikca istenen sureler (aracin kabul ettigi aralikta)."""
        bulunan = {int(s) for desen in UFUK_DESENLERI for eslesme in desen.finditer(sade) for s in re.findall(r"\d+", eslesme.group(1))}
        return {u for u in bulunan if 1 <= u <= AZAMI_UFUK}

    @staticmethod
    def _gunler(sade: str) -> tuple[set[int], bool]:
        """Soruda gecen gunler ve gun denetiminin uygulanip uygulanmayacagi."""
        bulunan = [(int(e.lastgroup[1:]), e.start(), e.end()) for e in GUN_DESENI.finditer(sade)]
        if not bulunan or TUM_GUNLER.search(sade):
            return set(range(5)), False
        gunler = {no for no, _, _ in bulunan}
        for (ilk, _, ilk_son), (sonraki, sonraki_bas, _) in zip(bulunan, bulunan[1:]):
            if ARALIK_ISARETI.match(sade[ilk_son:sonraki_bas]) and abs(sonraki - ilk) > 1:
                gunler.update(range(min(ilk, sonraki), max(ilk, sonraki) + 1))
        return gunler, True

    def _hisse_sorunu(self, parametreler: dict[str, Any]) -> str | None:
        adaylar = [parametreler.get("ticker"), *(parametreler.get("tickers") or [])]
        kodlar = [Evren.kod_temizle(a) for a in adaylar if isinstance(a, str) and a.strip()]
        # Evrende olmayan kodlar (yanlis yazim, yabanci hisse) burada degil, veri kalite kontrolunde ele alinir.
        disarida = sorted({k for k in kodlar if self.evren.var_mi(k) and k not in self.izinli_hisseler})
        if not disarida:
            return None
        self.reddedilen_hisseler.update(disarida)
        taninan = ", ".join(sorted(self.sorudaki_hisseler)) or "yok"
        return (f"Soruda gecmeyen hisse icin arac cagrildi: {', '.join(disarida)}. Yalniz soruda adi gecen hisse kodlarini "
                f"(ve sorudaki sektorun uyelerini) kullan; hisse tahmin etme. Soruda taninan hisse kodlari: {taninan}.")

    def _gun_sorunu(self, parametreler: dict[str, Any]) -> str | None:
        if not self.gun_denetimi:
            return None
        cagrilan: set[int] = set()
        for alan in GUN_PARAMETRELERI:
            for deger in parametreler.get(alan) or []:
                sade = Evren.metin_sade(str(deger))
                cagrilan.update(no for no, adlar in GUN_ESLEME.items() if sade in adlar)
        fazla = sorted(cagrilan - self.sorudaki_gunler)
        if not fazla:
            return None
        gecen = sorted(self.sorudaki_gunler)
        mesaj = (f"Cagridaki gunler soruyla uyusmuyor: soruda gecmeyen gun(ler): {', '.join(self._gun_yazimi(g) for g in fazla)}. "
                 f"Soruda gecen gunler: {', '.join(self._gun_yazimi(g) for g in gecen)}. "
                 f"condition_days ve target_days yalniz su kodlardan olusmali: {', '.join(GUN_KODLARI[g] for g in gecen)}.")
        if len(gecen) == 1:
            # Tek gun adi gecen soruda iki parcali oruntu kurulamaz; arac bu durumda o gunun kendi getirisini olcer.
            yon = (f"ikisi de \"{self.sorudaki_yon}\"" if self.sorudaki_yon else "ayni yon")
            mesaj += (f" Soruda tek gun var: o gunun kendi etkisi icin condition_days ve target_days ikisi de "
                      f"[\"{GUN_KODLARI[gecen[0]]}\"], condition_direction ve target_direction {yon} olmali.")
        return mesaj

    @staticmethod
    def _yon(sade: str) -> str | None:
        """Soruda yalniz tek bir yon (dusus ya da yukselis) geciyorsa arac parametresindeki karsiligi; yoksa None."""
        yonler = {kod for kod, desen in YON_DESENLERI.items() if desen.search(sade)}
        return yonler.pop() if len(yonler) == 1 else None

    @staticmethod
    def _gun_yazimi(gun: int) -> str:
        return f"{GUN_ADLARI[gun]} ({GUN_KODLARI[gun]})"

    def _ufuk_sorunu(self, parametreler: dict[str, Any], arac: str | None) -> str | None:
        """Soruda acikca istenen sure, ufuk alan aracin cagrisinda yoksa bildirir."""
        if not self.sorudaki_ufuklar or arac not in UFUK_VARSAYILANLARI:
            return None
        verilen = parametreler.get("horizons")
        try:
            cagrilan = {int(u) for u in verilen} if verilen else set(UFUK_VARSAYILANLARI[arac])
        except (TypeError, ValueError):
            return None  # bicimi bozuk parametreyi arac kendi dogrulamasinda reddeder
        eksik = sorted(self.sorudaki_ufuklar - cagrilan)
        if not eksik:
            return None
        return (f"Cagridaki sureler soruyla uyusmuyor: soruda istenen {', '.join(map(str, eksik))} gunluk sure 'horizons' icinde yok "
                f"(cagrilan: {sorted(cagrilan)}). 'horizons' soruda istenen sureleri icermeli: {sorted(self.sorudaki_ufuklar)}.")

    def _konu_sorunu(self, parametreler: dict[str, Any], arac: str | None) -> str | None:
        """Soru genel olarak bildirim/haber istiyor ve cagridaki konuyu anmiyorsa konu filtresi soruya dayanmaz."""
        konu = parametreler.get("topic")
        if arac != HABER_ARACI or not konu or not HABER_SOZU.search(self.sade_soru):
            return None
        if Evren.metin_sade(str(konu)) in self.sade_soru:
            return None
        return (f"Cagridaki konu filtresi soruyla uyusmuyor: soruda '{konu}' konusu gecmiyor. Soru genel olarak bildirim/haber "
                "istiyor; 'topic' parametresini verme, boylece donemdeki butun olaylar listelenir.")

    def cagri_sorunu(self, parametreler: dict[str, Any] | None, arac: str | None = None) -> str | None:
        """Cagri soruyla tutarsizsa nedenini, tutarliysa None dondurur."""
        parametreler = parametreler or {}
        return (self._hisse_sorunu(parametreler) or self._gun_sorunu(parametreler) or self._ufuk_sorunu(parametreler, arac)
                or self._konu_sorunu(parametreler, arac))

    def calistirilacak_parametreler(self, arac: str, parametreler: dict[str, Any]) -> dict[str, Any]:
        """Aracin gercekten calistirilacagi parametreler; yalniz bir durumda modelin cagrisina ek yapilir.

        Soruda hisse ya da sektor yoksa ve soru makro gostergeleri soruyorsa, hissesiz kalite kontrolu sert engel
        vermek yerine yalniz donemi denetler. Ek, iz kaydinda parametrelerle birlikte gorunur.
        """
        if arac == KALITE_ARACI and self.hissesiz_makro and not parametreler.get("tickers"):
            return {**parametreler, "yalniz_donem": True}
        return parametreler

    def kapsam_mesaji(self) -> str:
        """Model soruda olmayan hisselerde israr ettiginde kullaniciya gosterilen kapanis aciklamasi."""
        return (f"Analiz yapılmadı: model, soruda geçmeyen hisse(ler) için araç çağırdı ({', '.join(sorted(self.reddedilen_hisseler))}). "
                "Kontrol sistemi, modelin hisseyi kendisinin seçmesine izin vermez. Soruda çalışma evrenindeki bir hisse kodu "
                "(ör. THYAO) ya da tanınan bir sektör adı bulunmalıdır; soru hisse koduyla yeniden sorulabilir.")
