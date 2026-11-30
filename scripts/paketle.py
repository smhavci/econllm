"""Teslim manifestini (submission.json) uretir: dosyalar, ozetler (SHA-256), model ve calistirma bilgisi.

Kullanim: uv run python scripts/paketle.py
"""
from __future__ import annotations

import hashlib
import json
import sys
from datetime import datetime, timezone
from pathlib import Path

KOK = Path(__file__).resolve().parents[1]
GRUPLAR = {
    "python_kaynak_kodlari": ["src/**/*.py", "src/econllm/arayuz/sayfa/*", "scripts/*.py", "tests/*.py", "pyproject.toml", "uv.lock", "README.md", "config/*.json",
                              "notebooks/*.ipynb"],
    "ince_ayar_dosyalari": ["finetune/train.jsonl", "finetune/valid.jsonl", "finetune/araclar.json", "finetune/ayarlar.json",
                            "finetune/veri_ozeti.json", "finetune/sinama_sorulari.json", "finetune/egitim_kaydi.json", "finetune/Modelfile"],
    "model_agirliklari": ["finetune/adapter/adapter_model.safetensors", "finetune/adapter/adapter_config.json",
                          "finetune/adapter/econllm_lora.gguf"],
    "rag_dosyalari": ["rag/bilgi_tabani.json"],
    "iz_kayitlari": ["traces/senaryolar_en/senaryo_*.json", "traces/senaryolar_en/ham/*.json",
                     "traces/senaryolar/senaryo_*.json", "traces/senaryolar/ham/*.json",
                     "traces/internetsiz/*.json", "traces/sinama/*/*.json", "traces/ceviriler/*.json"],
    "belgeler": ["docs/*.md"],
    "veri": ["data/manifest.json", "data/**/*.parquet", "data/**/*.json"],
    "raporlar": ["reports/*.md", "reports/*.json", "reports/*.pdf"],
}


# Bu bilgisayara ozgu dosyalar teslime girmez (surum kontrolunde de yoktur); manifestte de listelenmez.
# config/yerel_model.json temel model dosyasinin bu makinedeki yolunu tutar ve 'scripts/model_kur.py' ile yeniden uretilir.
TESLIM_DISI = {"config/yerel_model.json"}


def _ozet(yol: Path) -> str:
    return hashlib.sha256(yol.read_bytes()).hexdigest()


def _dosyalar(desenler: list[str]) -> list[dict]:
    yollar = sorted({y for desen in desenler for y in KOK.glob(desen) if y.is_file() and str(y.relative_to(KOK)) not in TESLIM_DISI})
    return [{"yol": str(y.relative_to(KOK)), "boyut_bayt": y.stat().st_size, "sha256": _ozet(y)} for y in yollar]


def main() -> int:
    ayar = json.loads((KOK / "finetune/ayarlar.json").read_text(encoding="utf-8"))
    adaptor = KOK / "finetune/adapter/adapter_model.safetensors"
    kayit_yolu = KOK / "finetune/egitim_kaydi.json"
    eksikler = []
    if not adaptor.exists():
        eksikler.append("finetune/adapter/adapter_model.safetensors (egitim henuz yapilmadi ya da adaptor kurulmadi)")
    if not list((KOK / "traces/senaryolar").glob("senaryo_*.json")):
        eksikler.append("traces/senaryolar/senaryo_*.json (bes senaryo henuz calistirilmadi)")
    kayit = json.loads(kayit_yolu.read_text(encoding="utf-8")) if kayit_yolu.exists() else {}
    ozet = json.loads((KOK / "finetune/veri_ozeti.json").read_text(encoding="utf-8"))
    manifest = {
        "proje": "CSE-481 Engineering Economics - Integrated BIST 100 Agentic Financial Analytics Harness",
        "olusturma_zamani_utc": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "veri_donemi": {"baslangic": "2024-01-01", "kesim_tarihi": "2026-09-10"},
        "temel_model": {"ad": ayar["temel_model"], "surum": "Qwen3-4B-Instruct-2507", "indirme_kaynagi": ayar["temel_model_kaynagi"],
                        "lisans": ayar["temel_model_lisansi"], "yerel_dosya": "GGUF Q4_K_M ('ollama pull qwen3:4b-instruct' ile inen dosya)"},
        "lora_adaptoru": {
            "dosya": "finetune/adapter/adapter_model.safetensors",
            "sha256": _ozet(adaptor) if adaptor.exists() else None,
            "boyut_bayt": adaptor.stat().st_size if adaptor.exists() else None,
            "egitim_kaydindaki_sha256": kayit.get("adaptor_sha256"),
            "yontem": ayar["yontem"], "hiperparametreler": {"lora": ayar["lora"], "egitim": ayar["egitim"]},
            "egitim_ornegi_sayisi": kayit.get("egitim_ornegi"), "egitim_sorusu_sayisi": sum(ozet["soru_sayilari"].values()),
            "egitim_modu": kayit.get("mod"), "tur_sayisi": kayit.get("tur_sayisi"),
            "tamamlanan_adim": kayit.get("tamamlanan_adim"), "dogrulama_kaybi": kayit.get("dogrulama_kaybi"),
            "calisma_zamani_dosyasi": "finetune/adapter/econllm_lora.gguf (ayni adaptorun llama.cpp bicimi)",
        },
        "yerel_calistirma": {
            "calistirici": "llama.cpp llama-server (yerel, http://127.0.0.1:8091): temel GGUF + calisma zamaninda yuklenen "
                           "LoRA adaptoru (finetune/adapter/econllm_lora.gguf); bulut yapay zeka API'si kullanilmaz",
            "kurulum": ["uv sync", "brew install llama.cpp", "ollama pull qwen3:4b-instruct", "uv run python scripts/model_kur.py"],
            "soru_sorma": "uv run python scripts/soru_sor.py --model econllm \"<soru>\"",
            "bes_senaryo": "uv run python scripts/senaryolari_calistir.py --model econllm --tekrar 3 --dil en  "
                           "(hocanin Ingilizce asil sorulari; '--dil en' olmadan ayni sorularin Turkcesi)",
            "sicaklik": 0.0, "seed": 42,
        },
        "dosyalar": {grup: _dosyalar(desenler) for grup, desenler in GRUPLAR.items()},
        "eksikler": eksikler,
    }
    (KOK / "submission.json").write_text(json.dumps(manifest, ensure_ascii=False, indent=1), encoding="utf-8")
    sayilar = {grup: len(liste) for grup, liste in manifest["dosyalar"].items()}
    print(f"submission.json yazildi. Dosya sayilari: {sayilar}")
    for eksik in eksikler:
        print(f"  EKSIK: {eksik}")
    return 1 if eksikler else 0


if __name__ == "__main__":
    sys.exit(main())
