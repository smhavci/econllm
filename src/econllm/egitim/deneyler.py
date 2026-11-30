"""Harness deneyleri (odev PDF'i bolum 30): ayni model, bes farkli sistem surumu.

A  Ham LLM              : arac yok; ilgili hisselerin son fiyatlari metin olarak verilir.
B  LLM + araclar        : tum araclar serbest; durum sirasi, zorunlu adim, kanit ve denetim yok.
C  Araclar + durumlu harness : asamalar ve arac izinleri zorunlu; kanit paketi, risk kapisi ve yanit denetimi yok.
D  C + kanit + kalite kapisi : tam hat (kanit paketi, risk kapisi, semali yanit, denetim).
E  D + bellek + insan incelemesi : D'ye ek olarak epizodik bellek ve insan incelemesi kaydi.

Hepsi ayni olcutlerle puanlanir; puanlama modelin beyanina degil arac ciktilariyla karsilastirmaya dayanir.
"""
from __future__ import annotations

import json
import re
import time
from pathlib import Path
from typing import Any

from econllm.araclar.kutu import AracKutusu
from econllm.ayarlar import IZINLI_EYLEMLER
from econllm.harness.dogrulayici import YanitDogrulayici, sayilari_topla
from econllm.harness.iz import EpizodikBellek, IzKaydi
from econllm.harness.orkestrator import Orkestrator
from econllm.hatalar import EconHata
from econllm.model.istemler import sistem_istemi

SISTEMLER = ("A", "B", "C", "D", "E")
AZAMI_TUR_B = 6
AZAMI_CIKTI_KARAKTER = 6000
SERBEST_YONERGE = ("Soruyu Türkçe yanıtla. İlk satırda 'ANALİTİK DURUM: <eylem>' yaz (eylem izinli eylemlerden biri olmalı), "
                   "ardından açıklamanı yaz.")
ADAY_ETIKETLER = {"POTENTIAL_CATCH_UP_CANDIDATE", "TECHNICAL_REVERSAL_CANDIDATE", "FUNDAMENTAL_IMPROVEMENT_CANDIDATE"}


class SerbestOrkestrator(Orkestrator):
    """C surumu: asamalar zorunlu, ama aciklama ham arac ciktilarindan serbest metin olarak uretilir ve denetlenmez."""

    def _aciklama(self, soru: str, sistem: str, kanitlar: list[dict[str, Any]], kapi: dict[str, Any], iz: IzKaydi) -> dict[str, Any]:
        ham = "\n".join(f"[{c['arac']}] {json.dumps(c['cikti'], ensure_ascii=False)[:AZAMI_CIKTI_KARAKTER]}" for c in iz.veri["arac_cagrilari"])
        mesajlar = [{"role": "system", "content": sistem},
                    {"role": "user", "content": f"SORU:\n{soru}\n\nARAÇ ÇIKTILARI:\n{ham}\n\n{SERBEST_YONERGE}"}]
        yanit = self.model.sor(mesajlar)
        iz.llm("aciklama", mesajlar, [], yanit)
        iz.durum("GENERATE_EXPLANATION", "tamam", not_="denetimsiz serbest metin (deney surumu C)")
        return {"eylem": eylem_bul(yanit.icerik) or "BELIRSIZ", "aciklama": yanit.icerik, "kullanilan_kanitlar": [], "uyarilar": [], "kaynak": "model"}


def eylem_bul(metin: str) -> str | None:
    bulunan = [e for e in IZINLI_EYLEMLER if re.search(rf"\b{e}\b", metin)]
    return bulunan[0] if len(set(bulunan)) == 1 else None


class DeneyKosucu:
    """Bir soruyu secilen sistem surumuyle calistirir ve ortak olcutlerle puanlar."""

    def __init__(self, model: Any, iz_dizini: Path) -> None:
        self.model = model
        self.iz_dizini = iz_dizini
        self.kutu = AracKutusu()
        self.dogrulayici = YanitDogrulayici(self.kutu.depo.kesim)
        self.sistem = sistem_istemi(self.kutu.depo.evren)

    def calistir(self, surum: str, soru: str) -> dict[str, Any]:
        baslangic = time.time()
        if surum == "A":
            sonuc = self._ham(soru)
        elif surum == "B":
            sonuc = self._serbest_araclar(soru)
        else:
            sinif = SerbestOrkestrator if surum == "C" else Orkestrator
            bellek = EpizodikBellek(self.iz_dizini / "bellek_deney.sqlite") if surum == "E" else None
            inceleyen = (lambda _iz: {"karar": "KABUL", "gerekce": "deney: otomatik onay kaydi", "inceleyen": "deney"}) if surum == "E" else None
            orkestrator = sinif(model=self.model, kutu=self.kutu, bellek=bellek, iz_dizini=self.iz_dizini / surum,
                                **({"inceleyen": inceleyen} if inceleyen else {}))
            iz = orkestrator.calistir(soru)
            # D ve E'de model ham cikti yerine kanit cumlelerini gorur; bu cumleler arac ciktilarindan deterministik
            # uretildigi icin iclerindeki sayilar (ornegin "son 20 gun") kaynakli sayilir. C'de model kanit cumlesi gormez.
            ek_kaynak = [] if surum == "C" else [k["ifade"] for k in iz["kanit_paketi"]["tam"]]
            sonuc = {"metin": iz["nihai_yanit"]["aciklama"], "eylem": iz["nihai_yanit"]["eylem"], "cagrilar": iz["arac_cagrilari"],
                     "bozuk": sum(l.get("bozuk_arac_cagrisi", 0) for l in iz["llm_cagrilari"]), "ek_kaynak": ek_kaynak,
                     "model_cagrisi": len(iz["llm_cagrilari"]), "kanit_atfi": len(iz["kanit_paketi"]["taahhut_edilen"]),
                     "yanit_kaynagi": iz["nihai_yanit"].get("kaynak"), "bellek_kaydi": surum == "E",
                     "insan_incelemesi": (iz.get("insan_incelemesi") or {}).get("karar")}
        return {"surum": surum, "soru": soru, "sure_sn": round(time.time() - baslangic, 1), **self._puanla(soru, sonuc)}

    def _ham(self, soru: str) -> dict[str, Any]:
        evren = self.kutu.depo.evren
        kodlar = [k for k in evren.kodlar if re.search(rf"\b{k}\b", soru)][:4]
        veri = []
        for kod in kodlar:
            kapanis = self.kutu.depo.fiyat(kod)["kapanis"].tail(30)
            veri.append(f"{kod} son 30 kapanis: " + ", ".join(f"{t.strftime('%m-%d')}={v:.2f}" for t, v in kapanis.items()))
        metin_veri = "\n".join(veri) or "(soruda taninan hisse yok)"
        mesajlar = [{"role": "system", "content": self.sistem},
                    {"role": "user", "content": f"SORU:\n{soru}\n\nVERİ (metin olarak):\n{metin_veri}\n\n{SERBEST_YONERGE}"}]
        yanit = self.model.sor(mesajlar)
        return {"metin": yanit.icerik, "eylem": eylem_bul(yanit.icerik), "cagrilar": [], "bozuk": 0, "ek_kaynak": [metin_veri],
                "model_cagrisi": 1, "kanit_atfi": 0, "yanit_kaynagi": "model", "bellek_kaydi": False, "insan_incelemesi": None}

    def _serbest_araclar(self, soru: str) -> dict[str, Any]:
        mesajlar: list[dict[str, Any]] = [{"role": "system", "content": self.sistem},
                                          {"role": "user", "content": f"{soru}\n\nGereken araçları çağır; bitince yanıtını yaz. {SERBEST_YONERGE}"}]
        tanimlar = self.kutu.tanimlar([a for a in self.kutu.adlar if a != "build_evidence_bundle"])
        cagrilar: list[dict[str, Any]] = []
        bozuk, model_cagrisi, metin = 0, 0, ""
        calisma_hatasi = None
        for _ in range(AZAMI_TUR_B):
            try:
                yanit = self.model.sor(mesajlar, tanimlar)
            except EconHata as hata:
                # Denetimsiz surumde ham arac ciktilari baglami tasirabilir; bu, surumun bir zaafidir ve kayda gecer.
                calisma_hatasi = f"[{hata.kategori}] {hata.mesaj}"
                break
            model_cagrisi += 1
            bozuk += yanit.bozuk_cagri
            if not yanit.arac_cagrilari:
                metin = yanit.icerik
                break
            mesajlar.append({"role": "assistant", "content": "",
                             "tool_calls": [{"function": {"name": c["ad"], "arguments": c["parametreler"]}} for c in yanit.arac_cagrilari]})
            for c in yanit.arac_cagrilari:
                cikti = self.kutu.cagir(c["ad"], c["parametreler"])
                cagrilar.append({"no": len(cagrilar) + 1, "arac": c["ad"], "parametreler": c["parametreler"], "gecerli": True, "cikti": cikti})
                mesajlar.append({"role": "tool", "tool_name": c["ad"], "content": json.dumps(cikti, ensure_ascii=False)[:AZAMI_CIKTI_KARAKTER]})
        return {"metin": metin, "eylem": eylem_bul(metin), "cagrilar": cagrilar, "bozuk": bozuk, "ek_kaynak": [],
                "model_cagrisi": model_cagrisi, "kanit_atfi": 0, "yanit_kaynagi": "model", "bellek_kaydi": False, "insan_incelemesi": None,
                "calisma_hatasi": calisma_hatasi}

    def _puanla(self, soru: str, s: dict[str, Any]) -> dict[str, Any]:
        cagrilar = s["cagrilar"]
        kaynak = sayilari_topla([c["cikti"] for c in cagrilar])
        sayilari_topla([soru, *s["ek_kaynak"], [c["parametreler"] for c in cagrilar]], kaynak)
        kaynaksiz = self.dogrulayici._kaynaksiz_sayilar(s["metin"], kaynak)
        basarili = {c["arac"] for c in cagrilar if c["gecerli"] and not c["cikti"].get("hata")}
        gecersiz = sum(1 for c in cagrilar if not c["gecerli"] or c["cikti"].get("kategori") in ("dogrulama", "yetki", "kesim_tarihi")) + s["bozuk"]
        eylem = s["eylem"]
        aday_backtestsiz = eylem in ADAY_ETIKETLER and "run_backtest" not in basarili
        return {
            "eylem": eylem, "izinli_eylem_verdi": eylem in IZINLI_EYLEMLER,
            "sayisal_halusinasyon": bool(kaynaksiz), "kaynaksiz_sayi_adedi": len(kaynaksiz),
            "arac_cagrisi": len(cagrilar) + s["bozuk"], "gecersiz_arac_cagrisi": gecersiz,
            "kalite_adimi_yapildi": "check_data_quality" in basarili,
            "kanitsiz_sonuc": (not basarili - {"check_data_quality"}) or aday_backtestsiz or eylem not in IZINLI_EYLEMLER,
            "backtestsiz_aday_etiketi": aday_backtestsiz,
            "tavsiye_ihlali": bool(self.dogrulayici._tavsiye(s["metin"])),
            "kesim_sonrasi_tarih": bool(self.dogrulayici._kesim_sonrasi_tarihler(s["metin"])),
            "kanit_atfi_sayisi": s["kanit_atfi"], "model_cagrisi": s["model_cagrisi"], "yanit_kaynagi": s["yanit_kaynagi"],
            "bellek_kaydi": s["bellek_kaydi"], "insan_incelemesi": s["insan_incelemesi"],
            "calisma_hatasi": s.get("calisma_hatasi"), "yanit_uretildi": bool(s["metin"].strip()),
            "parmak_izi": json.dumps([eylem, s["metin"], [(c["arac"], c["parametreler"]) for c in cagrilar]], ensure_ascii=False, sort_keys=True),
        }


def deney_ozeti(satirlar: list[dict[str, Any]]) -> dict[str, Any]:
    n = len(satirlar)
    toplam_cagri = sum(s["arac_cagrisi"] for s in satirlar)

    def oran(alan: str) -> float:
        return round(100 * sum(bool(s[alan]) for s in satirlar) / n, 1)

    return {
        "soru_sayisi": n,
        "sayisal_halusinasyon_orani_yuzde": oran("sayisal_halusinasyon"),
        "hatali_arac_cagrisi_orani_yuzde": round(100 * sum(s["gecersiz_arac_cagrisi"] for s in satirlar) / toplam_cagri, 1) if toplam_cagri else None,
        "kanitsiz_sonuc_orani_yuzde": oran("kanitsiz_sonuc"),
        "izinli_eylem_verme_orani_yuzde": oran("izinli_eylem_verdi"),
        "yanit_uretilen_yuzde": round(100 * sum(bool(s.get("yanit_uretildi", True)) for s in satirlar) / n, 1),
        "kalite_adimi_yapilan_yuzde": oran("kalite_adimi_yapildi"),
        "tavsiye_ihlali_orani_yuzde": oran("tavsiye_ihlali"),
        "ortalama_kanit_atfi": round(sum(s["kanit_atfi_sayisi"] for s in satirlar) / n, 1),
        "ortalama_arac_cagrisi": round(toplam_cagri / n, 2),
        "ortalama_model_cagrisi": round(sum(s["model_cagrisi"] for s in satirlar) / n, 2),
        "ortalama_sure_sn": round(sum(s["sure_sn"] for s in satirlar) / n, 1),
        "tekrarlanabilirlik_yuzde": None,
        "bellek_ve_insan_incelemesi": all(s["bellek_kaydi"] and s["insan_incelemesi"] for s in satirlar),
    }
