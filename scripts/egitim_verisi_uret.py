"""Ince ayar verisini uretir: finetune/train.jsonl, valid.jsonl, araclar.json, sinama_sorulari.json.

Kullanim:
  uv run python scripts/egitim_verisi_uret.py              # tam uretim
  uv run python scripts/egitim_verisi_uret.py --deneme 3   # her senaryodan 3 soru, dosya yazmadan ozet
"""
from __future__ import annotations

import argparse
import json
import random
import sys
from collections import Counter

import _ortam  # noqa: F401
from econllm.ayarlar import KOK
from econllm.egitim.kayit import SENARYOLAR, senaryo_olustur
from econllm.egitim.uretici import SINAMA_HISSELERI, EgitimUretici

TOHUM = 42
DOGRULAMA_ORANI = 0.06
BEYAN_TUTMA_YUZDESI = 35
HEDEF = KOK / "finetune"


def main() -> int:
    ayrac = argparse.ArgumentParser()
    ayrac.add_argument("--deneme", type=int, default=0, help="Her senaryodan bu kadar soruyla kuru calistirma")
    ayrac.add_argument("--senaryo", default=None, help="Yalniz bu senaryo")
    ayrac.add_argument("--goster", action="store_true", help="Denemede ilk gorevin sorusunu ve nihai yanitini yazdir")
    secenek = ayrac.parse_args()
    uretici = EgitimUretici(TOHUM)
    evren = uretici.kutu.depo.evren
    egitim_hisseleri = [k for k in evren.cekirdek_kodlar if k not in SINAMA_HISSELERI]
    ornekler, sinama, sayim = [], [], Counter()
    for ad, (_, egitim_adedi, sinama_adedi) in SENARYOLAR.items():
        if secenek.senaryo and ad != secenek.senaryo:
            continue
        senaryo = senaryo_olustur(ad, uretici.kutu)
        rng = random.Random(f"{TOHUM}-{ad}")
        adet = secenek.deneme or egitim_adedi
        gorulen: set[str] = set()
        for gorev in senaryo.gorevler(rng, adet, egitim_hisseleri):
            if gorev.soru in gorulen:
                continue
            gorulen.add(gorev.soru)
            uretilen = uretici.calistir(senaryo, gorev)
            ornekler.extend(uretilen)
            sayim[ad] += bool(uretilen)
            if secenek.goster and uretilen and sayim[ad] == 1:
                print(f"\n=== {ad} ===\nSORU: {gorev.soru}")
                for o in uretilen:
                    hedef = o["messages"][-1]
                    print(f"[{o['asama']}] ->", json.dumps(hedef.get("tool_calls") or hedef["content"], ensure_ascii=False)[:1800])
        sinama_rng = random.Random(f"{TOHUM}-{ad}-sinama")
        sinama += [{"senaryo": ad, "soru": g.soru} for g in senaryo.gorevler(sinama_rng, sinama_adedi, SINAMA_HISSELERI)]
    print(f"\nSoru sayilari: {dict(sayim)} | ornek (model cagrisi) sayisi: {len(ornekler)} | reddedilen: {len(uretici.reddedilen)}")
    for r in uretici.reddedilen[:8]:
        print(f"  RED [{r['senaryo']}] {r['sorun']} | {[i['mesaj'] for i in r['ayrinti']][:2]} | {r['soru'][:90]}")
    if secenek.deneme:
        return 1 if uretici.reddedilen else 0
    # "Baska arac gerekmiyor" beyanlari uzun baglamli ama tek kelimelik hedeflerdir; egitim suresini
    # kisaltmak icin bunlarin yalniz bir kismi tutulur (secim kimlige gore deterministiktir).
    toplam = len(ornekler)
    ornekler = [o for o in ornekler
                if o["messages"][-1].get("tool_calls") or o["asama"] == "aciklama"
                or int(o["kimlik"].split("_")[0], 16) % 100 < BEYAN_TUTMA_YUZDESI]
    print(f"Beyan orneklerinden seyreltme: {toplam} -> {len(ornekler)}")
    random.Random(TOHUM).shuffle(ornekler)
    sorular = sorted({o["kimlik"].split("_")[0] for o in ornekler})
    dogrulama_sorulari = set(random.Random(TOHUM).sample(sorular, max(1, int(len(sorular) * DOGRULAMA_ORANI))))
    HEDEF.mkdir(exist_ok=True)
    for dosya, secim in (("train.jsonl", False), ("valid.jsonl", True)):
        with (HEDEF / dosya).open("w", encoding="utf-8") as cikis:
            for o in ornekler:
                if (o["kimlik"].split("_")[0] in dogrulama_sorulari) == secim:
                    cikis.write(json.dumps(o, ensure_ascii=False) + "\n")
    (HEDEF / "araclar.json").write_text(json.dumps(uretici.kutu.tanimlar(), ensure_ascii=False, indent=1), encoding="utf-8")
    (HEDEF / "sinama_sorulari.json").write_text(json.dumps(sinama, ensure_ascii=False, indent=1), encoding="utf-8")
    ozet = {"tohum": TOHUM, "soru_sayilari": dict(sayim), "ornek_sayisi": len(ornekler),
            "asama_dagilimi": dict(Counter(o["asama"] for o in ornekler)),
            "dogrulama_soru_sayisi": len(dogrulama_sorulari), "reddedilen": len(uretici.reddedilen),
            "sinama_icin_ayrilan_hisseler": SINAMA_HISSELERI, "sinama_soru_sayisi": len(sinama)}
    (HEDEF / "veri_ozeti.json").write_text(json.dumps(ozet, ensure_ascii=False, indent=1), encoding="utf-8")
    print(json.dumps(ozet, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    sys.exit(main())
