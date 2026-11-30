"""Teslim icin tek zip dosyasi uretir: surum kontrolundeki dosyalar + calisma zamani adaptoru + submission.json.

Kullanim: uv run python scripts/teslim_zip.py   (once scripts/paketle.py calistirilmis olmali)
Cikti: teslim/econllm_teslim.zip
"""
from __future__ import annotations

import subprocess
import sys
import zipfile
from pathlib import Path

KOK = Path(__file__).resolve().parents[1]
CIKTI = KOK / "teslim" / "econllm_teslim.zip"
# Surum kontrolunde olmayan ama teslimde gereken dosyalar (GGUF .gitignore'da; manifest her paketlemede yeniden uretilir).
EK_DOSYALAR = ["finetune/adapter/econllm_lora.gguf", "submission.json"]
# Bize ait olmayan dosyalar pakete girmez.
HARIC_UZANTILAR = {".pdf"}
KOK_KLASOR = "econllm"


def izlenen_dosyalar() -> list[str]:
    sonuc = subprocess.run(["git", "-C", str(KOK), "ls-files"], capture_output=True, text=True)
    if sonuc.returncode != 0:
        raise RuntimeError(f"git ls-files calismadi: {sonuc.stderr.strip()}")
    return [satir for satir in sonuc.stdout.splitlines() if satir]


def main() -> int:
    try:
        adaylar = izlenen_dosyalar()
    except RuntimeError as hata:
        print(f"HATA: {hata}", file=sys.stderr)
        return 1
    dosyalar = sorted({d for d in [*adaylar, *EK_DOSYALAR] if Path(d).suffix.lower() not in HARIC_UZANTILAR})
    eksik = [d for d in dosyalar if not (KOK / d).is_file()]
    if eksik:
        print(f"HATA: pakete girmesi gereken dosyalar yok: {eksik}", file=sys.stderr)
        return 1
    CIKTI.parent.mkdir(exist_ok=True)
    with zipfile.ZipFile(CIKTI, "w", compression=zipfile.ZIP_DEFLATED, compresslevel=6) as z:
        for d in dosyalar:
            z.write(KOK / d, f"{KOK_KLASOR}/{d}")
    print(f"{CIKTI.relative_to(KOK)} yazildi: {len(dosyalar)} dosya, {CIKTI.stat().st_size / 1e6:.1f} MB")
    return 0


if __name__ == "__main__":
    sys.exit(main())
