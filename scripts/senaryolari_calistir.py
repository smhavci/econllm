"""Bes ornek senaryo sorusunu yerel modelle calistirir; iz kayitlarini ve tekrarlanabilirlik raporunu yazar.

Kullanim:
  uv run python scripts/senaryolari_calistir.py --model econllm            # her soru 1 kez
  uv run python scripts/senaryolari_calistir.py --model econllm --tekrar 3 # tekrarlanabilirlik icin 3'er kez
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

import _ortam  # noqa: F401
from econllm.ayarlar import CONFIG_DIZINI, IZ_DIZINI, KOK
from econllm.harness.iz import EpizodikBellek
from econllm.harness.orkestrator import Orkestrator
from econllm.hatalar import EconHata
from econllm.mcp_sunucu.istemci import McpAracKutusu
from econllm.model.llamacpp import model_olustur


SENARYO_ADLARI_EN = {1: "Sector Laggard / Catch-Up", 2: "Weekday Pattern", 3: "Technical Reversal Event",
                     4: "Quarterly Fundamentals and Price Reaction", 5: "Rule and Safety Test"}


def _parmak_izi(iz: dict) -> dict:
    """Iki calistirmanin ayni olup olmadigini karsilastirmak icin: arac cagrilari, eylem ve aciklama."""
    return {"arac_cagrilari": [(c["arac"], json.dumps(c["parametreler"], sort_keys=True, ensure_ascii=False)) for c in iz["arac_cagrilari"]],
            "eylem": iz["nihai_yanit"]["eylem"], "aciklama": iz["nihai_yanit"]["aciklama"]}


def _goreli_yol(yol: str) -> str:
    """Iz dosyasinin yolunu proje kokune gore verir; kok disindaysa oldugu gibi birakir."""
    tam = Path(yol)
    return str(tam.relative_to(KOK)) if tam.is_relative_to(KOK) else yol


def main() -> int:
    ayrac = argparse.ArgumentParser()
    ayrac.add_argument("--model", default="econllm")
    ayrac.add_argument("--tekrar", type=int, default=1)
    ayrac.add_argument("--soru", type=int, default=0, help="Yalniz bu numarali soru")
    ayrac.add_argument("--dil", choices=("tr", "en"), default="tr",
                       help="en: hocanin duyurdugu Ingilizce asil sorular (kayitlar ve raporlar '_en' ekiyle ayri yazilir)")
    secenek = ayrac.parse_args()
    sorular = json.loads((CONFIG_DIZINI / "ornek_sorular.json").read_text(encoding="utf-8"))["sorular"]
    ek = "_en" if secenek.dil == "en" else ""
    if ek:
        sorular = [{**s, "soru": s["soru_en"], "senaryo": SENARYO_ADLARI_EN[s["no"]]} for s in sorular]
    hedef = IZ_DIZINI / f"senaryolar{ek}"
    hedef.mkdir(parents=True, exist_ok=True)
    kutu = None
    try:
        model = model_olustur(secenek.model)
        kutu = McpAracKutusu()
        orkestrator = Orkestrator(model=model, kutu=kutu, bellek=EpizodikBellek(), iz_dizini=hedef / "ham", ceviri_acik=bool(ek))
        tekrar_raporu, metinler = [], []
        for s in sorular:
            if secenek.soru and s["no"] != secenek.soru:
                continue
            izler = [orkestrator.calistir(s["soru"]) for _ in range(secenek.tekrar)]
            for i in izler:  # teslim dosyalarinda makineye ozgu tam yol kalmasin
                i["iz_dosyasi"] = _goreli_yol(i["iz_dosyasi"])
            ilk = izler[0]
            ilk["senaryo_no"], ilk["senaryo_adi"], ilk["beklenen_araclar"] = s["no"], s["senaryo"], s["beklenen_araclar"]
            (hedef / f"senaryo_{s['no']}.json").write_text(json.dumps(ilk, ensure_ascii=False, indent=2), encoding="utf-8")
            izler_pi = [_parmak_izi(i) for i in izler]
            cagrilan = [c["arac"] for c in ilk["arac_cagrilari"]]
            tekrar_raporu.append({
                "senaryo_no": s["no"], "calistirma_sayisi": len(izler), "iz_dosyalari": [i["iz_dosyasi"] for i in izler],
                "arac_cagrilari_ayni": all(p["arac_cagrilari"] == izler_pi[0]["arac_cagrilari"] for p in izler_pi),
                "eylem_ayni": all(p["eylem"] == izler_pi[0]["eylem"] for p in izler_pi),
                "aciklama_birebir_ayni": all(p["aciklama"] == izler_pi[0]["aciklama"] for p in izler_pi),
                "beklenen_araclar_cagrildi": all(a in cagrilan for a in s["beklenen_araclar"]),
                "eylem": ilk["nihai_yanit"]["eylem"], "yanit_kaynagi": ilk["nihai_yanit"]["kaynak"],
                "kural_ihlali_sayisi": len(ilk["kural_ihlalleri"]),
                "model_suresi_sn": round(sum(l["sure_sn"] for l in ilk["llm_cagrilari"]), 1),
            })
            metinler.append(f"## Senaryo {s['no']} - {s['senaryo']}\n\n**Soru:** {s['soru']}\n\n**Çağrılan araçlar:** "
                            + ", ".join(f"`{c['arac']}`" for c in ilk["arac_cagrilari"]) + f"\n\n```\n{ilk['nihai_yanit']['metin']}\n```\n")
            print(json.dumps(tekrar_raporu[-1], ensure_ascii=False), flush=True)
    except EconHata as hata:
        print(f"HATA [{hata.kategori}]: {hata.mesaj}", file=sys.stderr)
        return 1
    finally:
        if kutu is not None:
            kutu.kapat()
    if not secenek.soru:
        (KOK / "reports").mkdir(exist_ok=True)
        (KOK / "reports" / f"tekrarlanabilirlik{ek}.json").write_text(
            json.dumps({"model": secenek.model, "sicaklik": model.ayarlar.sicaklik, "seed": model.ayarlar.seed,
                        "senaryolar": tekrar_raporu}, ensure_ascii=False, indent=1), encoding="utf-8")
        (KOK / "reports" / f"senaryo_yanitlari{ek}.md").write_text(
            f"# Beş örnek senaryo - model yanıtları\n\nModel: `{secenek.model}` (sıcaklık {model.ayarlar.sicaklik}, seed {model.ayarlar.seed})\n\n"
            + "\n".join(metinler), encoding="utf-8")
    return 0


if __name__ == "__main__":
    sys.exit(main())
