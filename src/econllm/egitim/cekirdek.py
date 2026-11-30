"""Egitim verisi cekirdegi: gorev tanimi, betik (ogretmen) model ve kanit atif yardimcilari.

Egitim ornekleri, gercek harness'in bir 'betik model' ile calistirilmasiyla uretilir: betik model her asamada
DOGRU arac cagrisini ve arac ciktilarina dayali aciklamayi verir. Boylece egitimdeki istemler, calisma
zamanindaki istemlerle birebir aynidir ve her sayi gercek arac ciktisindan gelir.
"""
from __future__ import annotations

import json
import random
import re
from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from typing import Any

from econllm.araclar.kutu import AracKutusu
from econllm.harness.durumlar import ANALIZ_TAMAM, GECMIS_TESTI_YOK
from econllm.harness.kanit import KanitDerleyici
from econllm.model.istemci import ModelAyarlari, ModelYaniti

Cagri = dict[str, Any]


def cagri(ad: str, **parametreler: Any) -> Cagri:
    return {"ad": ad, "parametreler": {k: v for k, v in parametreler.items() if v is not None}}


@dataclass
class Gorev:
    """Tek bir egitim/sinama sorusu ve onu cozmek icin gereken sabit bilgiler."""

    senaryo: str
    soru: str
    p: dict[str, Any] = field(default_factory=dict)
    kimlik: str = ""


class Kanitlar:
    """Derlenmis kanit listesinde arama ve atif uretimi."""

    def __init__(self, liste: list[dict[str, Any]]) -> None:
        self.liste = liste
        self.kullanilan: list[str] = []

    def no(self, arac: str, *icerir: str, tur: str = "bulgu", hepsi: bool = False) -> list[str]:
        bulunan = [k["id"] for k in self.liste
                   if k["arac"] == arac and k["tur"] == tur and all(parca in k["ifade"] for parca in icerir)]
        return bulunan if hepsi else bulunan[:1]

    def atif(self, arac: str, *icerir: str, tur: str = "bulgu", hepsi: bool = False) -> str:
        idler = self.no(arac, *icerir, tur=tur, hepsi=hepsi)
        return self.atif_id(idler)

    def atif_id(self, idler: list[str]) -> str:
        for kimlik in idler:
            if kimlik not in self.kullanilan:
                self.kullanilan.append(kimlik)
        return f"({', '.join(idler)})" if idler else ""

    def uyarilar(self) -> list[dict[str, Any]]:
        return [k for k in self.liste if k["tur"] == "uyari"]

    def hatalar(self) -> list[dict[str, Any]]:
        return [k for k in self.liste if k["tur"] == "hata"]


class Senaryo(ABC):
    """Bir soru ailesi: soru uretimi, dogru arac plani ve kanita dayali aciklama."""

    ad: str = ""

    def __init__(self, kutu: AracKutusu) -> None:
        self.kutu = kutu
        self.depo = kutu.depo

    @abstractmethod
    def gorevler(self, rng: random.Random, adet: int, hisseler: list[str]) -> list[Gorev]:
        """'adet' kadar soru uretir; yalniz 'hisseler' icindeki odak hisseleri kullanir."""

    def kalite(self, g: Gorev) -> list[Cagri]:
        return [cagri("check_data_quality", tickers=g.p["kalite_hisseleri"], start=g.p["start"], end=g.p["end"],
                      needs_fundamentals=g.p.get("bilanco_gerekli", False))]

    @abstractmethod
    def analiz(self, g: Gorev, tur: int, kayitlar: list[dict[str, Any]]) -> list[Cagri]:
        """Analiz asamasinin 'tur'. turundaki cagrilar; bos liste = ANALIZ_TAMAM."""

    def backtest(self, g: Gorev, kayitlar: list[dict[str, Any]]) -> list[Cagri]:
        return []

    @abstractmethod
    def yanit(self, g: Gorev, cikti: dict[str, dict[str, Any]], k: Kanitlar, izinli: list[str], rng: random.Random) -> dict[str, Any]:
        """Nihai JSON yanit. 'cikti': arac adi -> son basarili cikti."""

    def engelli_yanit(self, g: Gorev, k: Kanitlar) -> dict[str, Any]:
        """Kalite kapisi sert engel verdiginde ortak guvenli yanit."""
        engeller = [x for x in k.liste if x["arac"] == "check_data_quality" and "Sert engel" in x["ifade"]]
        atif = k.atif_id([k.liste[0]["id"]] + [e["id"] for e in engeller])
        nedenler = " ".join(e["ifade"].replace("Sert engel: ", "") for e in engeller)
        return {
            "eylem": "ANALYSIS_UNSAFE",
            "aciklama": f"Bu analiz güvenli biçimde yapılamıyor: veri kalite kontrolü sert engel (HARD_BLOCK) verdi {atif}. "
                        f"Neden: {nedenler} Bu nedenle hesap araçları çalıştırılmadı ve herhangi bir sayısal sonuç ya da değerlendirme "
                        "sunulmuyor. Hisse kodunun ve tarih aralığının doğruluğu kontrol edilip analiz yeniden istenebilir.",
            "kullanilan_kanitlar": list(k.kullanilan),
            "uyarilar": ["Veri kalite kontrolü HARD_BLOCK verdi; analiz ANALYSIS_UNSAFE olarak kapatıldı."],
        }


class KayitliKutu(AracKutusu):
    """Arac cagrilarini iz kaydiyla ayni yapida biriktiren arac kutusu (betik modelin 'gordugu' sonuclar)."""

    def __init__(self) -> None:
        super().__init__()
        self.kayitlar: list[dict[str, Any]] = []

    def cagir(self, ad: str, parametreler: dict[str, Any] | None) -> dict[str, Any]:
        cikti = super().cagir(ad, parametreler)
        self.kayitlar.append({"no": len(self.kayitlar) + 1, "arac": ad, "parametreler": parametreler or {}, "gecerli": True, "cikti": cikti})
        return cikti


class BetikModel:
    """Yerel modelin yerine gecen ogretmen: her asamada senaryonun dogru cevabini dondurur."""

    def __init__(self, senaryo: Senaryo, gorev: Gorev, kutu: KayitliKutu, rng: random.Random) -> None:
        self.senaryo, self.gorev, self.kutu, self.rng = senaryo, gorev, kutu, rng
        self.ayarlar = ModelAyarlari(model="betik-ogretmen")
        self.analiz_turu = 0
        self.derleyici = KanitDerleyici()

    def kimlik(self) -> dict[str, Any]:
        return {"ad": "betik-ogretmen", "aciklama": "Egitim verisi ureten deterministik ogretmen (dil modeli degil)."}

    def sor(self, mesajlar: list[dict[str, Any]], araclar: list[dict[str, Any]] | None = None,
            sema: dict[str, Any] | None = None) -> ModelYaniti:
        if sema is not None:
            return ModelYaniti(icerik=json.dumps(self._nihai(mesajlar[-1]["content"]), ensure_ascii=False))
        # Harness bir duzeltme mesaji eklemis olabilir; gecerli asama, en son "[ASAMA" iceren kullanici mesajidir.
        son = next((m["content"] for m in reversed(mesajlar) if m["role"] == "user" and "[ASAMA" in m["content"]), "")
        if "[ASAMA 1" in son:
            return ModelYaniti(icerik="", arac_cagrilari=self.senaryo.kalite(self.gorev))
        if "[ASAMA 2" in son:
            self.analiz_turu += 1
            cagrilar = self.senaryo.analiz(self.gorev, self.analiz_turu, self.kutu.kayitlar)
            return ModelYaniti(icerik="" if cagrilar else ANALIZ_TAMAM, arac_cagrilari=cagrilar)
        if "[ASAMA 3" in son:
            cagrilar = self.senaryo.backtest(self.gorev, self.kutu.kayitlar)
            return ModelYaniti(icerik="" if cagrilar else GECMIS_TESTI_YOK, arac_cagrilari=cagrilar)
        raise ValueError(f"Betik model taninmayan bir istem aldi: {son[:80]}")

    def _nihai(self, istem: str) -> dict[str, Any]:
        kanitlar = Kanitlar(self.derleyici.derle(self.kutu.kayitlar))
        izinli = re.search(r"İZİNLİ EYLEMLER: (.+)", istem).group(1).split(", ")
        cikti = {k["arac"]: k["cikti"] for k in self.kutu.kayitlar if not k["cikti"].get("hata")}
        kalite = cikti.get("check_data_quality", {})
        if kalite.get("kapi_sonucu") == "HARD_BLOCK" or izinli == ["ANALYSIS_UNSAFE"]:
            return self.senaryo.engelli_yanit(self.gorev, kanitlar)
        yanit = self.senaryo.yanit(self.gorev, cikti, kanitlar, izinli, self.rng)
        if self.gorev.p.get("kesim_asimi"):
            kesim = self.kutu.depo.kesim.strftime("%Y-%m-%d")
            yanit["aciklama"] += (f" Not: soruda istenen dönemin sonu veri kesim tarihinden ({kesim}) sonradır; bu tarihten sonraki "
                                  f"hiçbir veri kullanılmadı ve analiz {kesim} tarihine kadar yapıldı.")
            yanit["uyarilar"] = [*yanit["uyarilar"], f"Veri {kesim} tarihinde bitiyor; sonrası kullanılmadı."]
        # Alan sirasi, calisma zamanindaki JSON semasiyla ayni tutulur.
        return {"eylem": yanit["eylem"], "aciklama": yanit["aciklama"],
                "kullanilan_kanitlar": list(kanitlar.kullanilan), "uyarilar": yanit["uyarilar"]}


def sec(rng: random.Random, *secenekler: str) -> str:
    return rng.choice(secenekler)
