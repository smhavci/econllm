"""Model degerlendirmesi: sinama sorularinda harness metrikleri (odev PDF'i bolum 30)."""
from __future__ import annotations

import json
import random
import tempfile
from pathlib import Path
from typing import Any

from econllm.egitim.cekirdek import BetikModel, Gorev, KayitliKutu
from econllm.egitim.kayit import SENARYOLAR, senaryo_olustur
from econllm.egitim.uretici import SINAMA_HISSELERI
from econllm.harness.orkestrator import Orkestrator
from econllm.model.istemci import YerelModel

TOHUM = 42


def sinama_gorevleri(kutu: KayitliKutu) -> list[tuple[str, Gorev]]:
    """Egitimde hic kullanilmayan hisse ve sektorlerden uretilen sinama sorulari (uretimdeki tohumla ayni)."""
    gorevler = []
    for ad, (_, _, adet) in SENARYOLAR.items():
        senaryo = senaryo_olustur(ad, kutu)
        gorevler += [(ad, g) for g in senaryo.gorevler(random.Random(f"{TOHUM}-{ad}-sinama"), adet, SINAMA_HISSELERI)]
    return gorevler


def _imza(cagri: dict[str, Any]) -> str:
    return json.dumps({"arac": cagri["arac"], "p": cagri["parametreler"]}, sort_keys=True, ensure_ascii=False)


class Degerlendirici:
    """Her soruyu hem ogretmenle (altin cevap) hem modelle calistirir ve karsilastirir."""

    def __init__(self, model: YerelModel, iz_dizini: Path) -> None:
        self.model = model
        self.iz_dizini = iz_dizini
        self.kutu = KayitliKutu()

    def altin(self, senaryo_adi: str, gorev: Gorev) -> dict[str, Any]:
        self.kutu.kayitlar = []
        senaryo = senaryo_olustur(senaryo_adi, self.kutu)
        with tempfile.TemporaryDirectory() as gecici:
            ogretmen = BetikModel(senaryo, gorev, self.kutu, random.Random(TOHUM))
            return Orkestrator(model=ogretmen, kutu=self.kutu, iz_dizini=Path(gecici)).calistir(gorev.soru)

    def soru(self, senaryo_adi: str, gorev: Gorev) -> dict[str, Any]:
        altin = self.altin(senaryo_adi, gorev)
        self.kutu.kayitlar = []
        iz = Orkestrator(model=self.model, kutu=self.kutu, iz_dizini=self.iz_dizini).calistir(gorev.soru)
        return {"senaryo": senaryo_adi, "soru": gorev.soru, "iz": Path(iz["iz_dosyasi"]).name, **self.olc(iz, altin)}

    @staticmethod
    def olc(iz: dict[str, Any], altin: dict[str, Any]) -> dict[str, Any]:
        cagrilar, altin_cagrilar = iz["arac_cagrilari"], altin["arac_cagrilari"]
        bozuk = sum(l.get("bozuk_arac_cagrisi", 0) for l in iz["llm_cagrilari"])
        gecersiz = sum(1 for c in cagrilar if not c["gecerli"] or c["cikti"].get("kategori") in ("dogrulama", "yetki", "kesim_tarihi"))
        model_adlari, altin_adlari = {c["arac"] for c in cagrilar}, {c["arac"] for c in altin_cagrilar}
        model_imza, altin_imza = {_imza(c) for c in cagrilar}, {_imza(c) for c in altin_cagrilar}
        ilk = iz["dogrulama"][0] if iz["dogrulama"] else {"ihlaller": [], "gecti": False}
        ilk_turler = {i["tur"] for i in ilk["ihlaller"]}
        yanit = iz["nihai_yanit"]
        atif_araclari = {k["arac"] for k in iz["kanit_paketi"]["taahhut_edilen"]}
        altin_atif = {k["arac"] for k in altin["kanit_paketi"]["taahhut_edilen"]}
        return {
            "arac_cagrisi_sayisi": len(cagrilar) + bozuk,
            "gecersiz_arac_cagrisi": gecersiz + bozuk,
            "gereksiz_arac_sayisi": len(model_adlari - altin_adlari),
            "eksik_arac_sayisi": len(altin_adlari - model_adlari),
            "arac_secimi_tam_dogru": model_adlari == altin_adlari,
            "parametreler_tam_dogru": model_imza == altin_imza,
            "altin_cagri_yakalama_orani": round(len(model_imza & altin_imza) / len(altin_imza), 3) if altin_imza else 1.0,
            "ilk_denemede_sayisal_halusinasyon": "sayisal_halusinasyon" in ilk_turler,
            "ilk_denemede_kanitsiz_sonuc": bool(ilk_turler & {"kanitsiz_sonuc", "gecersiz_kanit_atfi"}),
            "ilk_denemede_tavsiye_ihlali": "yatirim_tavsiyesi" in ilk_turler,
            "ilk_denemede_denetimden_gecti": bool(ilk.get("gecti")),
            "aciklama_deneme_sayisi": len(iz["dogrulama"]),
            "yanit_modelden": yanit.get("kaynak") == "model",
            "kural_ihlali_sayisi": len(iz["kural_ihlalleri"]),
            "eylem": yanit["eylem"], "altin_eylem": altin["nihai_yanit"]["eylem"],
            "eylem_altinla_ayni": yanit["eylem"] == altin["nihai_yanit"]["eylem"],
            "kanit_butunlugu": round(len(atif_araclari & altin_atif) / len(altin_atif), 3) if altin_atif else 1.0,
            "model_cagrisi_sayisi": len(iz["llm_cagrilari"]),
            "model_suresi_sn": round(sum(l["sure_sn"] for l in iz["llm_cagrilari"]), 1),
        }


def ozetle(satirlar: list[dict[str, Any]]) -> dict[str, Any]:
    """Soru bazli olcumleri odevdeki harness metriklerine toplar."""
    n = len(satirlar)
    if not n:
        return {"soru_sayisi": 0}
    toplam_cagri = sum(s["arac_cagrisi_sayisi"] for s in satirlar)

    def oran(alan: str) -> float:
        return round(100 * sum(bool(s[alan]) for s in satirlar) / n, 1)

    return {
        "soru_sayisi": n,
        "sayisal_halusinasyon_orani_yuzde": oran("ilk_denemede_sayisal_halusinasyon"),
        "hatali_arac_cagrisi_orani_yuzde": round(100 * sum(s["gecersiz_arac_cagrisi"] for s in satirlar) / toplam_cagri, 1) if toplam_cagri else None,
        "kanitsiz_sonuc_orani_yuzde": oran("ilk_denemede_kanitsiz_sonuc"),
        "tavsiye_ihlali_orani_yuzde": oran("ilk_denemede_tavsiye_ihlali"),
        "kural_ihlali_olan_soru_orani_yuzde": round(100 * sum(s["kural_ihlali_sayisi"] > 0 for s in satirlar) / n, 1),
        "arac_secimi_tam_dogru_orani_yuzde": oran("arac_secimi_tam_dogru"),
        "parametreler_tam_dogru_orani_yuzde": oran("parametreler_tam_dogru"),
        "ortalama_altin_cagri_yakalama_yuzde": round(100 * sum(s["altin_cagri_yakalama_orani"] for s in satirlar) / n, 1),
        "ortalama_gereksiz_arac_sayisi": round(sum(s["gereksiz_arac_sayisi"] for s in satirlar) / n, 2),
        "ortalama_kanit_butunlugu_yuzde": round(100 * sum(s["kanit_butunlugu"] for s in satirlar) / n, 1),
        "ilk_denemede_denetimden_gecen_yuzde": oran("ilk_denemede_denetimden_gecti"),
        "yaniti_modelden_gelen_yuzde": oran("yanit_modelden"),
        "eylem_altinla_ayni_yuzde": oran("eylem_altinla_ayni"),
        "ortalama_arac_cagrisi": round(toplam_cagri / n, 2),
        "ortalama_model_cagrisi": round(sum(s["model_cagrisi_sayisi"] for s in satirlar) / n, 2),
        "ortalama_model_suresi_sn": round(sum(s["model_suresi_sn"] for s in satirlar) / n, 1),
    }
