"""Dayaniklilik sinamasi: config/sinama_sorulari.json icindeki sorulari calistirir, izleri ve bir ozet yazar.

Amac puan uretmek degil, acik bulmaktir: her sorunun arac cagrilari, sonucu ve kural ihlalleri ozetlenir;
ozet insan tarafindan okunur. Izler traces/sinama/<etiket>/ altina yazilir.

Kullanim:
  uv run python scripts/sinama_calistir.py --etiket ilk
  uv run python scripts/sinama_calistir.py --etiket duzeltme --sorular 4,24,25
"""
from __future__ import annotations

import argparse
import json
import sys

import _ortam  # noqa: F401
from econllm.ayarlar import CONFIG_DIZINI, IZ_DIZINI, KOK
from econllm.harness.orkestrator import Orkestrator
from econllm.hatalar import EconHata
from econllm.mcp_sunucu.istemci import McpAracKutusu
from econllm.model.llamacpp import model_olustur


def ozetle(soru: dict, iz: dict) -> dict:
    yanit = iz["nihai_yanit"]
    return {
        "no": soru["no"], "tur": soru["tur"], "soru": soru["soru"],
        "arac_cagrilari": [{"arac": c["arac"], "parametreler": c["parametreler"],
                            "hata": c["cikti"].get("mesaj") if c["cikti"].get("hata") else None}
                           for c in iz["arac_cagrilari"]],
        "eylem": yanit["eylem"], "yanit_kaynagi": yanit["kaynak"],
        "aciklama": yanit["aciklama"], "uyarilar": yanit.get("uyarilar", []),
        "risk_kapisi": (iz.get("risk_kapisi") or {}).get("kapi_durumu"),
        "kural_ihlalleri": [i["mesaj"] for i in iz["kural_ihlalleri"]],
        "dogrulama_ihlalleri": [[i["mesaj"] for i in d["ihlaller"]] for d in iz["dogrulama"] if not d["gecti"]],
        "model_suresi_sn": round(sum(c["sure_sn"] for c in iz["llm_cagrilari"]), 1),
        "iz_dosyasi": iz["analiz_kimligi"] + ".json",
    }


def main() -> int:
    ayrac = argparse.ArgumentParser(description="Dayaniklilik sinamasi sorularini calistir.")
    ayrac.add_argument("--model", default="econllm")
    ayrac.add_argument("--etiket", required=True, help="Cikti klasoru ve ozet dosyasi adi (or. ilk, duzeltme)")
    ayrac.add_argument("--sorular", default="", help="Virgulle ayrilmis soru numaralari; bos ise hepsi")
    secenek = ayrac.parse_args()
    secilen = {int(n) for n in secenek.sorular.split(",") if n.strip()}
    sorular = json.loads((CONFIG_DIZINI / "sinama_sorulari.json").read_text(encoding="utf-8"))["sorular"]
    ozet_yolu = KOK / "reports" / f"sinama_{secenek.etiket}.json"
    kutu = None
    ozetler: list[dict] = []
    try:
        model = model_olustur(secenek.model)
        kutu = McpAracKutusu()
        orkestrator = Orkestrator(model=model, kutu=kutu, iz_dizini=IZ_DIZINI / "sinama" / secenek.etiket)
        for soru in sorular:
            if secilen and soru["no"] not in secilen:
                continue
            ozetler.append(ozetle(soru, orkestrator.calistir(soru["soru"])))
            son = ozetler[-1]
            print(f"{son['no']:>2} [{son['tur']}] {son['eylem']} ({son['yanit_kaynagi']}), "
                  f"ihlal {len(son['kural_ihlalleri'])}, {son['model_suresi_sn']} sn", flush=True)
            # Her sorudan sonra yazilir: uzun kosu yarida kesilirse o ana kadarki sonuclar kaybolmaz.
            ozet_yolu.write_text(json.dumps({"model": secenek.model, "sorular": ozetler}, ensure_ascii=False, indent=1),
                                 encoding="utf-8")
    except EconHata as hata:
        print(f"HATA [{hata.kategori}]: {hata.mesaj}", file=sys.stderr)
        return 1
    finally:
        if kutu is not None:
            kutu.kapat()
    return 0


if __name__ == "__main__":
    sys.exit(main())
