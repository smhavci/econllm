"""Colab'den inen LoRA adaptorunu yerel calistirmaya hazirlar.

Kullanim: uv run python scripts/model_kur.py [econllm_adapter.zip yolu]
Zip yolu verilmezse once proje klasorune, sonra Indirilenler klasorune bakar.

Yaptiklari: zip'i acar, adaptorun SHA-256 ozetini egitim kaydiyla karsilastirir, temel modelin GGUF dosyasini
(Ollama'nin indirdigi) bulur ve config/yerel_model.json'u yazar. Model, llama.cpp sunucusunda
'temel GGUF + ayri LoRA adaptoru' olarak calisir (bkz. src/econllm/model/llamacpp.py).
"""
from __future__ import annotations

import argparse
import hashlib
import json
import subprocess
import sys
import zipfile
from pathlib import Path

KOK = Path(__file__).resolve().parents[1]
FT = KOK / "finetune"
TEMEL_ETIKET = "qwen3:4b-instruct"
ZIP_ADI = "econllm_adapter.zip"
PORT = 8091


def temel_gguf_yolu() -> Path | None:
    sonuc = subprocess.run(["ollama", "show", TEMEL_ETIKET, "--modelfile"], capture_output=True, text=True)
    if sonuc.returncode != 0:
        return None
    for satir in sonuc.stdout.splitlines():
        if satir.startswith("FROM /"):
            return Path(satir[5:].strip())
    return None


def main() -> int:
    ayrac = argparse.ArgumentParser()
    ayrac.add_argument("zip", nargs="?", default=None)
    secenek = ayrac.parse_args()
    if secenek.zip:
        adaylar = [Path(secenek.zip)]
    else:
        # Tarayici ayni adli dosyaya "(1)" ekler; proje klasoru ve Indirilenler'deki eslesenlerin EN YENISI alinir.
        adaylar = [y for d in (KOK, Path.home() / "Downloads") for y in d.glob("econllm_adapter*.zip") if "deneme" not in y.name]
        adaylar.sort(key=lambda y: y.stat().st_mtime, reverse=True)
    paket = next((a for a in adaylar if a.exists()), None)
    adaptor, gguf, kayit_yolu = FT / "adapter" / "adapter_model.safetensors", FT / "adapter" / "econllm_lora.gguf", FT / "egitim_kaydi.json"
    if paket is not None:
        print(f"Kullanilan paket: {paket}")
        with zipfile.ZipFile(paket) as z:
            z.extractall(FT)
    elif adaptor.exists() and kayit_yolu.exists():
        # Teslim paketinde adaptor zaten yerindedir; zip aranmaz, yalnizca dogrulama ve ayar yazimi yapilir.
        print("Zip bulunamadi; finetune/adapter altindaki mevcut adaptor kullaniliyor.")
    else:
        print(f"HATA: {ZIP_ADI} bulunamadi (proje klasorunde ve Indirilenler'de arandi) ve finetune/adapter bos.", file=sys.stderr)
        return 1
    if not adaptor.exists() or not kayit_yolu.exists():
        print("HATA: zip icinde adapter_model.safetensors ya da egitim_kaydi.json yok.", file=sys.stderr)
        return 1
    kayit = json.loads(kayit_yolu.read_text(encoding="utf-8"))
    ozet = hashlib.sha256(adaptor.read_bytes()).hexdigest()
    if ozet != kayit["adaptor_sha256"]:
        print("HATA: adaptorun SHA-256 ozeti egitim kaydindakiyle uyusmuyor; dosya bozulmus olabilir.", file=sys.stderr)
        return 1
    print(f"Adaptor dogrulandi (SHA-256 {ozet[:16]}..., {kayit['adaptor_boyutu_mb']} MB; deneme calismasi: {kayit['deneme_calismasi']}).")
    if not gguf.exists():
        print("HATA: econllm_lora.gguf yok (Colab'deki donusturme adimi basarisiz olmus).", file=sys.stderr)
        return 1
    temel = temel_gguf_yolu()
    if temel is None or not temel.exists():
        print(f"HATA: temel model dosyasi bulunamadi. Once 'ollama pull {TEMEL_ETIKET}' calistirilmali.", file=sys.stderr)
        return 1
    (KOK / "config" / "yerel_model.json").write_text(json.dumps({
        "temel_model": kayit["temel_model"], "temel_ollama_etiketi": TEMEL_ETIKET, "temel_gguf": str(temel), "nicemleme": "Q4_K_M",
        "lora_gguf": "finetune/adapter/econllm_lora.gguf", "port": PORT, "baglam_boyu": 16384,
    }, ensure_ascii=False, indent=1), encoding="utf-8")
    # Calisan eski sunucu varsa kapat; yeni adaptor ilk soruda yuklenir.
    subprocess.run(["pkill", "-f", f"llama-server.*--port {PORT}"], capture_output=True)
    print("Yerel model hazir: 'econllm' (adaptor acik) ve 'temel' (adaptor kapali) adlariyla kullanilabilir.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
