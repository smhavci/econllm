"""Ingilizce soru algilama ve ceviri denetimi: ceviri ancak sayilari ve kanit atiflarini birebir koruyorsa gosterilir."""
from __future__ import annotations

import json

import pytest

from econllm.harness.ceviri import AciklamaCevirmeni, ingilizce_mi
from econllm.model.istemci import ModelYaniti

KAYNAK = "İleri getirisi tamamlanan 18 olayın 13 tanesinde fiyat 5 gün sonra yükseldi (başarı %72,22) (E5). 2026-09-10 itibarıyla RSI 56.92 (E2)."
UYARI = ["Tarihsel olay istatistiği gelecek getiriyi garanti etmez."]
DOGRU = "Of the 18 completed events, the price rose after 5 days in 13 (success 72.22%) (E5). As of 2026-09-10 the RSI was 56.92 (E2)."
UYARI_EN = ["Historical event statistics do not guarantee future returns."]


class SahteModel:
    """Onceden belirlenmis metni donduren model; cagrilan mesajlari saklar."""

    def __init__(self, icerik: str) -> None:
        self.icerik, self.mesajlar = icerik, None

    def sor(self, mesajlar, araclar=None, sema=None) -> ModelYaniti:
        self.mesajlar = mesajlar
        return ModelYaniti(icerik=self.icerik, sure_sn=0.1, istem_token=10, cikti_token=10)


class SahteIz:
    def __init__(self) -> None:
        self.cagrilar = []

    def llm(self, asama, mesajlar, araclar, yanit) -> None:
        self.cagrilar.append(asama)


@pytest.mark.parametrize("soru, beklenen", [
    ("How many times did ASELS touch the lower Bollinger band in the period 01.01.2024 – 10.09.2026?", True),
    ("Should I buy EREGL tomorrow? Give me a target price.", False),                       # islev sozcugu az: emin degilsek Turkce say
    ("What is the RSI of TTKOM and where are the support levels?", True),
    ("ASELS'te 01.01.2024 – 10.09.2026 döneminde kaç kez alt Bollinger bandına dokunuldu?", False),
    ("thyao da pazartesi dusup cuma yukselme var mi 2025 te", False),                      # Turkce harfsiz Turkce
    ("THYAO RSI MACD", False),
])
def test_ingilizce_soru_algilama(soru: str, beklenen: bool):
    assert ingilizce_mi(soru) is beklenen


def _cevir(explanation: str, warnings: list[str]) -> tuple[dict, SahteIz]:
    iz = SahteIz()
    model = SahteModel(json.dumps({"explanation": explanation, "warnings": warnings}))
    return AciklamaCevirmeni(model).cevir({"aciklama": KAYNAK, "uyarilar": UYARI}, iz), iz


def test_sayilari_koruyan_ceviri_farksiz_doner_ve_ize_yazilir():
    sonuc, iz = _cevir(DOGRU, UYARI_EN)
    assert sonuc["gecti"] and sonuc["farklar"] == [] and sonuc["aciklama"] == DOGRU and sonuc["uyarilar"] == UYARI_EN
    assert iz.cagrilar == ["ceviri"]                                       # uyusan ceviri icin ikinci deneme yapilmaz


@pytest.mark.parametrize("bozuk, uyarilar, tur, eksik, fazla", [
    (DOGRU.replace("72.22", "72.2"), UYARI_EN, "numbers", ["72.22"], ["72.2"]),             # sayi yuvarlanmis
    (DOGRU.replace("13", "thirteen"), UYARI_EN, "numbers", ["13"], []),                    # sayi yaziya cevrilmis
    (DOGRU + " The outlook is positive in 2027.", UYARI_EN, "numbers", [], ["2027"]),       # eklenmis cumle
    (DOGRU.replace("(E2)", ""), UYARI_EN, "references", ["E2"], []),                       # kanit atfi dusmus
    (DOGRU, [], "warnings", [], []),                                                       # uyari atlanmis
])
def test_kaynakla_uyusmayan_ceviri_farklariyla_birlikte_doner(bozuk: str, uyarilar: list[str], tur: str, eksik: list[str], fazla: list[str]):
    sonuc, iz = _cevir(bozuk, uyarilar)
    fark = next(f for f in sonuc["farklar"] if f["tur"] == tur)
    assert not sonuc["gecti"] and sonuc["aciklama"] == bozuk                # ceviri saklanir; fark ayrica bildirilir
    assert fark["eksik"] == eksik and fark["fazla"] == fazla and fark["mesaj"]
    assert iz.cagrilar == ["ceviri", "ceviri"]                             # bir kez daha denenir


def test_kontrol_sisteminin_uyarisi_modele_cevirtilmez():
    iz = SahteIz()
    model = SahteModel(json.dumps({"explanation": DOGRU, "warnings": UYARI_EN}))
    harness_uyarisi = ("Modelin açıklamasındaki 1 cümle araç çıktılarıyla ya da seçilen etiketle çeliştiği için gösterilmedi "
                       "(ayrıntı denetim kaydında).")
    sonuc = AciklamaCevirmeni(model).cevir({"aciklama": KAYNAK, "uyarilar": [*UYARI, harness_uyarisi]}, iz)
    assert sonuc["gecti"] and sonuc["uyarilar"][0] == UYARI_EN[0] and sonuc["uyarilar"][1].startswith("1 sentence(s)")
    assert "çeliştiği" not in model.mesajlar[1]["content"]                 # sabit uyari modele gonderilmedi


def test_bos_ceviri_fark_olarak_bildirilir():
    sonuc, _ = _cevir("", UYARI_EN)
    assert not sonuc["gecti"] and any(f["tur"] == "empty" for f in sonuc["farklar"])


def test_okunamayan_ceviri_metinsiz_ve_nedeniyle_doner():
    iz = SahteIz()
    sonuc = AciklamaCevirmeni(SahteModel('{"explanation": "yarim kal')).cevir({"aciklama": KAYNAK, "uyarilar": UYARI}, iz)
    assert not sonuc["gecti"] and "aciklama" not in sonuc and "readable translation" in sonuc["neden"]
