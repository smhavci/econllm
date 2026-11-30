"""Aciklamadaki nitel yargi cumlelerini arac ciktilariyla ve secilen etiketle karsilastirir; celisen cumleyi cikarir.

Sayi denetimi (dogrulayici.py) yalniz sayilara bakar. "Olaylarin yarisindan azinda" gibi sayi icermeyen bir yargi,
arac ciktisindaki oranla celisse bile o denetimden gecer. Buradaki kurallar belirli bir soruya degil arac ciktisinin
yapisina bakar: yargi, ciktidaki hicbir degerle savunulamiyorsa cumle cikarilir ve iz kaydina yazilir. Modelin
metnine ekleme yapilmaz, etiketi degistirilmez.
"""
from __future__ import annotations

import re
from typing import Any

CUMLE_AYIRICI = re.compile(r"(?<=[.!?])\s+")
OLAY_SOZU = re.compile(r"\bolay", re.IGNORECASE)
YARIDAN_AZ = re.compile(r"yar[ıi]s[ıi]ndan az", re.IGNORECASE)
YARIDAN_FAZLA = re.compile(r"yar[ıi]s[ıi]ndan (?:fazla|[çc]o[ğg]u)", re.IGNORECASE)
BIRLESIK_KOSUL = re.compile(r"birle[şs]ik ko[şs]ul", re.IGNORECASE)
TAMAMLANMIS_OLAY_YOK = re.compile(r"tamamlanm[ıi][şs] olay (?:olmad|yok|bulunmad)", re.IGNORECASE)
BOZULMA_YOK = re.compile(r"bozulma g[öo]r[üu]lme", re.IGNORECASE)
SINYAL_REDDI = re.compile(r"sinyal\w*\s+reddedil", re.IGNORECASE)
ILK_ACIKLAMA = re.compile(r"ilk a[çc][ıi]klama", re.IGNORECASE)
SON_ACIKLAMA = re.compile(r"son a[çc][ıi]klama", re.IGNORECASE)
YUZDE = re.compile(r"%\s*(-?\d+(?:[.,]\d+)?)")
# 'Ilk aciklamada X, son aciklamada Y' kalibiyla anilabilen oranlar: (metindeki ad deseni, arac ciktisindaki alan).
ILK_SON_ORANLARI = {
    "ROE": (re.compile(r"\bROE\b|[öo]zkaynak k[âa]rl[ıi]l[ıi][ğg][ıi]", re.IGNORECASE), "roe_yuzde"),
    "net kar yillik degisimi": (re.compile(r"net k[âa]r\w*\s+y[ıi]ll[ıi]k", re.IGNORECASE), "net_kar_yillik_degisim_yuzde"),
    "FAVOK marji": (re.compile(r"FAV[ÖO]K marj", re.IGNORECASE), "favok_marji_yuzde"),
    "net kar marji": (re.compile(r"net k[âa]r marj", re.IGNORECASE), "net_kar_marji_yuzde"),
}
ESITLIK_PAYI = 1e-6
# Oran adindan sonra: "%X, onceki ceyrekte %Y" ya da "%X (onceki ceyrek %Y)"; arada baska bir yuzde gecmemeli.
SAYI = r"(-?\d+(?:[.,]\d+)?)"
ONCEKI_CEYREK_EKI = rf"[^%;.]{{0,20}}%\s*{SAYI}[^%;]{{0,6}}[öo]nceki [çc]eyre\w*\s*%\s*{SAYI}"
# "islem maliyeti sonrasi ortalama (getiri) ... %X": X'e kadar baska bir yuzde gecmemeli.
MALIYET_SONRASI = re.compile(r"maliyet\w*\s+sonras[ıi]\s+ortalama[^%]{0,40}%\s*(-?\d+(?:[.,]\d+)?)", re.IGNORECASE)
NET_ALAN_IZLERI = ("maliyet_sonrasi", "net_getiri")
OLAY_ARACI = "detect_reversal_events"
TEMEL_ARACI = "get_fundamental_metrics"
RET_ETIKETI = "REJECT_SIGNAL"
BIRLESIK_EKI = "_ve_"
YARI = 50.0
HEPSI_CIKTI_METNI = ("Modelin yargı cümleleri araç çıktılarıyla çeliştiği için açıklamadan çıkarıldı; araçların ürettiği "
                     "kanıtlar aşağıda aynen listelenmiştir.")


class YargiDenetcisi:
    """Bir aciklamayi cumle cumle dolasir; arac ciktisiyla ya da etiketle celisen yargi cumlelerini ayiklar."""

    def ayikla(self, aciklama: str, cagrilar: list[dict[str, Any]], eylem: str | None = None) -> tuple[str, list[dict[str, str]]]:
        """(temizlenmis aciklama, cikarilan cumleler) dondurur; celiski yoksa aciklama aynen doner."""
        olaylar = self._ciktilar(cagrilar, OLAY_ARACI)
        temel = self._ciktilar(cagrilar, TEMEL_ARACI)
        kalan: list[str] = []
        cikarilan: list[dict[str, str]] = []
        for cumle in CUMLE_AYIRICI.split(aciklama.strip()):
            sorun = (self._olay_celiskisi(cumle, olaylar) or self._temel_celiskisi(cumle, temel) or self._etiket_celiskisi(cumle, eylem)
                     or self._maliyet_celiskisi(cumle, cagrilar) or self._onceki_ceyrek_celiskisi(cumle, temel))
            if sorun is not None:
                cikarilan.append({"cumle": cumle, **sorun})
                continue
            temiz, parca_sorunlari = self._ilk_son_ayikla(cumle, temel)
            cikarilan += parca_sorunlari
            if temiz:
                kalan.append(temiz)
        if not cikarilan:
            return aciklama, []
        return (" ".join(kalan) if kalan else HEPSI_CIKTI_METNI), cikarilan

    def _ilk_son_ayikla(self, cumle: str, temel: list[dict[str, Any]]) -> tuple[str, list[dict[str, str]]]:
        """Noktali virgulle ayrilan parcalardan, ilk/son aciklama degerini yanlis ceyrege baglayanlari cikarir.

        Sayi denetimi bu hatayi goremez: yazilan sayilar arac ciktisinda vardir ama baska ceyreklere aittir.
        Cumlenin geri kalan parcalari korunur; metne yeni bir sey eklenmez.
        """
        if len(temel) != 1 or not (ILK_ACIKLAMA.search(cumle) and SON_ACIKLAMA.search(cumle)):
            return cumle, []
        parcalar = cumle.split(";")
        sorunlar = [self._ilk_son_celiskisi(p, temel[0].get("ceyrekler") or []) for p in parcalar]
        if not any(sorunlar):
            return cumle, []
        cikarilan = [{"cumle": p.strip(), **s} for p, s in zip(parcalar, sorunlar) if s]
        kalan = ";".join(p for p, s in zip(parcalar, sorunlar) if not s).strip()
        if not kalan:
            return "", cikarilan
        if sorunlar[0]:
            kalan = ("İ" if kalan[0] == "i" else kalan[0].upper()) + kalan[1:]
        return (kalan if kalan[-1] in ".!?" else kalan + "."), cikarilan

    @staticmethod
    def _ilk_son_celiskisi(parca: str, ceyrekler: list[dict[str, Any]]) -> dict[str, str] | None:
        """Parca 'ilk aciklamada X, son aciklamada Y' diyorsa ve tek bir oran aniyorsa X ve Y ilk ve son ceyrege ait mi?"""
        if len(ceyrekler) < 2 or not (ILK_ACIKLAMA.search(parca) and SON_ACIKLAMA.search(parca)):
            return None
        anilan = [(ad, alan) for ad, (desen, alan) in ILK_SON_ORANLARI.items() if desen.search(parca)]
        yuzdeler = [float(y.replace(",", ".")) for y in YUZDE.findall(parca)]
        if len(anilan) != 1 or len(yuzdeler) != 2:
            return None
        ad, alan = anilan[0]
        ilk, son = ceyrekler[0].get(alan), ceyrekler[-1].get(alan)
        if ilk is None or son is None or (abs(yuzdeler[0] - float(ilk)) < ESITLIK_PAYI and abs(yuzdeler[1] - float(son)) < ESITLIK_PAYI):
            return None
        return {"kural": "ilk_son_celiskisi",
                "gerekce": f"Parca {ad} icin ilk aciklamada %{yuzdeler[0]:g}, son aciklamada %{yuzdeler[1]:g} diyor; arac ciktisinda ilk "
                           f"aciklanan ceyrekte ({ceyrekler[0].get('donem')}) %{float(ilk):g}, son aciklanan ceyrekte "
                           f"({ceyrekler[-1].get('donem')}) %{float(son):g}."}

    @staticmethod
    def _ciktilar(cagrilar: list[dict[str, Any]], arac: str) -> list[dict[str, Any]]:
        return [c["cikti"] for c in cagrilar if c.get("arac") == arac and c.get("gecerli") and not c["cikti"].get("hata")]

    def _olay_celiskisi(self, cumle: str, olaylar: list[dict[str, Any]]) -> dict[str, str] | None:
        if not olaylar:
            return None
        if OLAY_SOZU.search(cumle):
            oranlar = self._genel_basari_oranlari(olaylar)
            if oranlar and YARIDAN_AZ.search(cumle) and min(oranlar) >= YARI:
                return {"kural": "yaridan_az_celiskisi",
                        "gerekce": f"Cumle olaylarin yarisindan azinda basari oldugunu soyluyor; arac ciktisindaki tum basari "
                                   f"oranlari %{YARI:g} ve uzerinde ({self._liste(oranlar)})."}
            if oranlar and YARIDAN_FAZLA.search(cumle) and max(oranlar) <= YARI:
                return {"kural": "yaridan_fazla_celiskisi",
                        "gerekce": f"Cumle olaylarin yarisindan fazlasinda basari oldugunu soyluyor; arac ciktisindaki tum basari "
                                   f"oranlari %{YARI:g} ve altinda ({self._liste(oranlar)})."}
        if BIRLESIK_KOSUL.search(cumle) and TAMAMLANMIS_OLAY_YOK.search(cumle):
            sayilar = self._birlesik_kosul_olaylari(olaylar)
            if sayilar and min(sayilar) > 0:
                return {"kural": "kosul_olayi_var_celiskisi",
                        "gerekce": "Cumle birlesik kosullardan birinde tamamlanmis olay olmadigini soyluyor; arac ciktisinda "
                                   f"her birlesik kosulda tamamlanmis olay var (en az {min(sayilar)})."}
        return None

    def _temel_celiskisi(self, cumle: str, temel: list[dict[str, Any]]) -> dict[str, str] | None:
        """'Bozulma gorulmedi' yargisi: bilancosu alinan her hissede marj dusmus VE borc orani artmissa celisir."""
        if not temel or not BOZULMA_YOK.search(cumle):
            return None
        degisimler = [self._son_ceyrek_degisimi(cikti) for cikti in temel]
        if any(d is None or not (d["marj_son"] < d["marj_onceki"] and d["borc_son"] > d["borc_onceki"]) for d in degisimler):
            return None
        ozet = "; ".join(f"FAVOK marji %{d['marj_onceki']:g} -> %{d['marj_son']:g}, Net Borc/FAVOK {d['borc_onceki']:g} -> {d['borc_son']:g}"
                         for d in degisimler)
        return {"kural": "bozulma_var_celiskisi",
                "gerekce": f"Cumle temel gostergelerde bozulma gorulmedigini soyluyor; arac ciktisinda son ceyrekte marj dusmus ve "
                           f"borc orani artmis ({ozet})."}

    @staticmethod
    def _onceki_ceyrek_celiskisi(cumle: str, temel: list[dict[str, Any]]) -> dict[str, str] | None:
        """'<oran> %X ... onceki ceyrek(te) %Y': X son aciklanan ceyregin degeriyse Y ondan onceki ceyregin degeri olmali."""
        for ad, (desen, alan) in ILK_SON_ORANLARI.items():
            eslesme = re.search(f"(?:{desen.pattern}){ONCEKI_CEYREK_EKI}", cumle, re.IGNORECASE)
            if eslesme is None:
                continue
            son_yazilan, onceki_yazilan = (float(g.replace(",", ".")) for g in eslesme.groups())
            # Yalniz son ceyregi dogru anan cumleler denetlenir; birden fazla hisse varsa herhangi biriyle uyusmasi yeter.
            adaylar = [(c[-2].get(alan), c[-1]) for c in (cikti.get("ceyrekler") or [] for cikti in temel)
                       if len(c) >= 2 and c[-1].get(alan) is not None and c[-2].get(alan) is not None
                       and abs(float(c[-1][alan]) - son_yazilan) < ESITLIK_PAYI]
            if not adaylar or any(abs(float(onceki) - onceki_yazilan) < ESITLIK_PAYI for onceki, _ in adaylar):
                continue
            onceki, son = adaylar[0]
            return {"kural": "onceki_ceyrek_celiskisi",
                    "gerekce": f"Cumle {ad} icin son ceyrekte ({son.get('donem')}) %{son_yazilan:g}, onceki ceyrekte %{onceki_yazilan:g} "
                               f"diyor; arac ciktisinda bir onceki ceyregin degeri %{float(onceki):g}."}
        return None

    def _maliyet_celiskisi(self, cumle: str, cagrilar: list[dict[str, Any]]) -> dict[str, str] | None:
        """'Islem maliyeti sonrasi ortalama %X': X, araclarin maliyet sonrasi (net) degerlerinden biri degilse celisir.

        Sayi denetimi bunu goremez: X ciktida vardir ama maliyet oncesi ortalamadir.
        """
        eslesme = MALIYET_SONRASI.search(cumle)
        if eslesme is None:
            return None
        net: set[float] = set()
        for cagri in cagrilar:
            if cagri.get("gecerli") and not cagri["cikti"].get("hata"):
                self._net_degerler(cagri["cikti"], net)
        yazilan = float(eslesme.group(1).replace(",", "."))
        if not net or any(abs(yazilan - n) < ESITLIK_PAYI for n in net):
            return None
        return {"kural": "maliyet_sonrasi_celiskisi",
                "gerekce": f"Cumle islem maliyeti sonrasi ortalamayi %{yazilan:g} olarak veriyor; arac ciktilarinda maliyet sonrasi "
                           f"degerler arasinda bu sayi yok ({self._liste(sorted(net))})."}

    @classmethod
    def _net_degerler(cls, dugum: Any, toplanan: set[float]) -> None:
        """Arac ciktisinda adi maliyet sonrasi ya da net getiri olan butun sayisal alanlari toplar."""
        if isinstance(dugum, dict):
            for ad, deger in dugum.items():
                if isinstance(deger, (int, float)) and not isinstance(deger, bool) and any(iz in ad for iz in NET_ALAN_IZLERI):
                    toplanan.add(float(deger))
                else:
                    cls._net_degerler(deger, toplanan)
        elif isinstance(dugum, list):
            for oge in dugum:
                cls._net_degerler(oge, toplanan)

    @staticmethod
    def _etiket_celiskisi(cumle: str, eylem: str | None) -> dict[str, str] | None:
        if eylem is None or eylem == RET_ETIKETI or not SINYAL_REDDI.search(cumle):
            return None
        return {"kural": "etiket_celiskisi",
                "gerekce": f"Cumle sinyalin reddedildigini soyluyor; modelin sectigi etiket {RET_ETIKETI} degil {eylem}."}

    @staticmethod
    def _son_ceyrek_degisimi(cikti: dict[str, Any]) -> dict[str, float] | None:
        ceyrekler = cikti.get("ceyrekler") or []
        if len(ceyrekler) < 2:
            return None
        onceki, son = ceyrekler[-2], ceyrekler[-1]
        degerler = {"marj_son": son.get("favok_marji_yuzde"), "marj_onceki": onceki.get("favok_marji_yuzde"),
                    "borc_son": son.get("net_borc_favok"), "borc_onceki": onceki.get("net_borc_favok")}
        if any(d is None for d in degerler.values()):
            return None
        return {ad: float(d) for ad, d in degerler.items()}

    @staticmethod
    def _genel_basari_oranlari(olaylar: list[dict[str, Any]]) -> list[float]:
        """Her olay cagrisinin 'tum olaylar' blogunda, tamamlanmis olayi olan ufuklarin basari oranlari."""
        return [float(u["basari_orani_yuzde"])
                for cikti in olaylar
                for u in ((cikti.get("tum_olaylar") or {}).get("ufuklar") or {}).values()
                if u.get("tamamlanan_olay") and u.get("basari_orani_yuzde") is not None]

    @staticmethod
    def _birlesik_kosul_olaylari(olaylar: list[dict[str, Any]]) -> list[int]:
        """Birlesik kosullarin (adi '_ve_' iceren) her ufuktaki tamamlanmis olay sayilari."""
        sayilar: list[int] = []
        for cikti in olaylar:
            for ad, blok in (cikti.get("kosul_karsilastirmasi") or {}).items():
                if BIRLESIK_EKI not in ad:
                    continue
                ufuklar = (blok.get("ufuklar") or {}).values()
                sayilar += [int(u.get("tamamlanan_olay") or 0) for u in ufuklar] or [0]
        return sayilar

    @staticmethod
    def _liste(oranlar: list[float]) -> str:
        return ", ".join(f"%{o:g}" for o in oranlar)
