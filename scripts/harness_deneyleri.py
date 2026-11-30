"""Harness deneyleri A-E: ayni modeli bes sistem surumuyle calistirir ve karsilastirir (PDF bolum 30).

Kullanim:
  uv run python scripts/harness_deneyleri.py --model econllm            # 5 ornek soru + her senaryodan 1 sinama sorusu
  uv run python scripts/harness_deneyleri.py --model econllm --surum D  # tek surum
Kaldigi yerden devam eder. Cikti: reports/harness_deneyleri_<model>.json ve .md
"""
from __future__ import annotations

import argparse
import json
import sys

import _ortam  # noqa: F401
from econllm.ayarlar import CONFIG_DIZINI, IZ_DIZINI, KOK
from econllm.egitim.cekirdek import KayitliKutu
from econllm.egitim.degerlendirme import sinama_gorevleri
from econllm.egitim.deneyler import SISTEMLER, DeneyKosucu, deney_ozeti
from econllm.hatalar import EconHata
from econllm.model.llamacpp import model_olustur

ACIKLAMALAR = {"A": "Ham LLM (araç yok)", "B": "LLM + araçlar", "C": "Araçlar + durumlu harness",
               "D": "C + kanıt + kalite kapısı", "E": "D + bellek + insan incelemesi"}


def sorular() -> list[str]:
    ornek = [s["soru"] for s in json.loads((CONFIG_DIZINI / "ornek_sorular.json").read_text(encoding="utf-8"))["sorular"]]
    gorulen: set[str] = set()
    sinama = []
    for senaryo, gorev in sinama_gorevleri(KayitliKutu()):
        if senaryo not in gorulen:
            gorulen.add(senaryo)
            sinama.append(gorev.soru)
    return ornek + sinama


def main() -> int:
    ayrac = argparse.ArgumentParser()
    ayrac.add_argument("--model", default="econllm")
    ayrac.add_argument("--surum", choices=SISTEMLER, default=None)
    ayrac.add_argument("--tekrar", type=int, default=2, help="Tekrarlanabilirlik icin her soru kac kez calistirilsin")
    secenek = ayrac.parse_args()
    etiket = secenek.model.replace(":", "_")
    cikti = KOK / "reports" / f"harness_deneyleri_{etiket}.json"
    onceki = json.loads(cikti.read_text(encoding="utf-8"))["satirlar"] if cikti.exists() else []
    bitmis = {(s["surum"], s["soru"], s["tekrar_no"]) for s in onceki}
    try:
        kosucu = DeneyKosucu(model_olustur(secenek.model), IZ_DIZINI / "deneyler" / etiket)
    except EconHata as hata:
        print(f"HATA [{hata.kategori}]: {hata.mesaj}", file=sys.stderr)
        return 1
    satirlar = list(onceki)
    for surum in ([secenek.surum] if secenek.surum else SISTEMLER):
        for soru in sorular():
            for tekrar_no in range(1, secenek.tekrar + 1):
                if (surum, soru, tekrar_no) in bitmis:
                    continue
                try:
                    satir = {**kosucu.calistir(surum, soru), "tekrar_no": tekrar_no}
                except EconHata as hata:
                    print(f"  HATA [{hata.kategori}] {surum}: {hata.mesaj}", file=sys.stderr, flush=True)
                    return 1
                satirlar.append(satir)
                print(f"  {surum} #{tekrar_no} halusinasyon={satir['sayisal_halusinasyon']!s:5} kanitsiz={satir['kanitsiz_sonuc']!s:5} "
                      f"eylem={satir['eylem']} ({satir['sure_sn']} sn)", flush=True)
                ozet = ozetle(satirlar)
                cikti.write_text(json.dumps({"model": secenek.model, "ozet": ozet, "satirlar": satirlar}, ensure_ascii=False, indent=1), encoding="utf-8")
    ozet = ozetle(satirlar)
    tablo_yaz(etiket, secenek.model, ozet)
    print(json.dumps(ozet, ensure_ascii=False, indent=1))
    return 0


def ozetle(satirlar: list[dict]) -> dict:
    ozet = {}
    for surum in SISTEMLER:
        ilkler = [s for s in satirlar if s["surum"] == surum and s["tekrar_no"] == 1]
        if not ilkler:
            continue
        o = deney_ozeti(ilkler)
        ciftler = [(s, next((t for t in satirlar if t["surum"] == surum and t["soru"] == s["soru"] and t["tekrar_no"] == 2), None)) for s in ilkler]
        ciftler = [(a, b) for a, b in ciftler if b is not None]
        if ciftler:
            o["tekrarlanabilirlik_yuzde"] = round(100 * sum(a["parmak_izi"] == b["parmak_izi"] for a, b in ciftler) / len(ciftler), 1)
        ozet[surum] = o
    return ozet


def tablo_yaz(etiket: str, model: str, ozet: dict) -> None:
    olcutler = [("sayisal_halusinasyon_orani_yuzde", "Sayısal halüsinasyon %"), ("hatali_arac_cagrisi_orani_yuzde", "Hatalı araç çağrısı %"),
                ("kanitsiz_sonuc_orani_yuzde", "Kanıtsız sonuç %"), ("izinli_eylem_verme_orani_yuzde", "İzinli eylem verme %"),
                ("yanit_uretilen_yuzde", "Yanıt üretilen %"),
                ("kalite_adimi_yapilan_yuzde", "Kalite adımı yapılan %"), ("tavsiye_ihlali_orani_yuzde", "Tavsiye ihlali %"),
                ("ortalama_kanit_atfi", "Ort. kanıt atfı"), ("tekrarlanabilirlik_yuzde", "Tekrarlanabilirlik %"),
                ("ortalama_arac_cagrisi", "Ort. araç çağrısı"), ("ortalama_model_cagrisi", "Ort. model çağrısı"), ("ortalama_sure_sn", "Ort. süre (sn)")]
    surumler = list(ozet)
    satirlar = ["| Ölçüt | " + " | ".join(f"{s} - {ACIKLAMALAR[s]}" for s in surumler) + " |", "|---|" + "---|" * len(surumler)]
    for anahtar, ad in olcutler:
        satirlar.append(f"| {ad} | " + " | ".join("-" if ozet[s][anahtar] is None else str(ozet[s][anahtar]) for s in surumler) + " |")
    n = ozet[surumler[0]]["soru_sayisi"] if surumler else 0
    (KOK / "reports" / f"harness_deneyleri_{etiket}.md").write_text(
        f"# Harness deneyleri A-E\n\nModel: `{model}` | soru sayısı: {n} (5 örnek senaryo sorusu + her senaryodan 1 sınama sorusu) | sıcaklık 0, seed 42\n\n"
        "Puanlama modelin beyanına değil, yanıtın araç çıktılarıyla karşılaştırılmasına dayanır. A sürümünde araç olmadığı için "
        "yanıttaki sayılar yalnızca soruda ve verilen fiyat metninde aranır. D ve E sürümlerinde model ham çıktı yerine kanıt "
        "cümlelerini gördüğü için sayılar araç çıktılarından deterministik üretilen bu cümlelerde de aranır. 'Kanıtsız sonuç' "
        "ölçütü, kalite adımı dışında başarılı bir analiz aracı çağrılmadan verilen her yanıtı sayar; kalite kapısının analizi "
        "durdurduğu ve yanıtın ANALYSIS_UNSAFE olduğu sorular (ör. evrende olmayan hisse kodu) da bu sayıya girer.\n\n" + "\n".join(satirlar) + "\n", encoding="utf-8")


if __name__ == "__main__":
    sys.exit(main())
