"""llama.cpp sunucusu uzerinden yerel model: temel GGUF + calisma zamaninda yuklenen LoRA adaptoru.

Guncel Ollama surumu LoRA adaptorunu ayri dosya olarak yuklemeyi desteklemedigi icin ince ayarli model
llama.cpp'nin 'llama-server' programiyla calistirilir. Temel model dosyasi Ollama'nin indirdigi GGUF ile aynidir;
adaptor ayri dosya olarak kalir ve olcegi (0 = temel model, 1 = ince ayarli) istek aninda secilir.
Sunucu yalnizca 127.0.0.1 uzerinde dinler; bulut API'si kullanilmaz.
"""
from __future__ import annotations

import hashlib
import json
import shutil
import subprocess
import time
from pathlib import Path
from typing import Any

import requests

from econllm.ayarlar import CONFIG_DIZINI, KOK
from econllm.hatalar import DisServisHatasi
from econllm.model.istemci import ModelAyarlari, ModelYaniti
from econllm.model.sohbet_sablonu import BITIR, istem_olustur, yaniti_coz

AYAR_DOSYASI = CONFIG_DIZINI / "yerel_model.json"
ACILIS_SURESI = 180
INCE_AYARLI, TEMEL = "econllm", "temel"


class LlamaSunucusu:
    """llama-server surecini baslatir (calismiyorsa) ve adaptor olcegini ayarlar."""

    def __init__(self) -> None:
        if not AYAR_DOSYASI.exists():
            raise DisServisHatasi("Yerel model ayari yok (config/yerel_model.json). Once 'scripts/model_kur.py' calistirilmali.")
        self.ayar = json.loads(AYAR_DOSYASI.read_text(encoding="utf-8"))
        self.adres = f"http://127.0.0.1:{self.ayar['port']}"
        self.temel = Path(self.ayar["temel_gguf"])
        self.lora = KOK / self.ayar["lora_gguf"]

    def calisiyor(self) -> bool:
        try:
            return requests.get(f"{self.adres}/health", timeout=3).status_code == 200
        except requests.RequestException:
            return False

    def baslat(self) -> None:
        if self.calisiyor():
            return
        program = shutil.which("llama-server")
        eksik = [str(y) for y in (self.temel, self.lora) if not y.exists()]
        if program is None or eksik:
            raise DisServisHatasi(f"llama-server baslatilamadi (program: {program}; eksik dosyalar: {eksik}).")
        gunluk = (KOK / "traces" / "llama_server.log")
        gunluk.parent.mkdir(exist_ok=True)
        komut = [program, "-m", str(self.temel), "--lora", str(self.lora), "--lora-init-without-apply",
                 "--host", "127.0.0.1", "--port", str(self.ayar["port"]), "-c", str(self.ayar["baglam_boyu"]),
                 "-np", "1", "--no-webui", "--offline"]
        with gunluk.open("ab") as cikis:
            subprocess.Popen(komut, stdout=cikis, stderr=cikis, start_new_session=True)
        bitis = time.time() + ACILIS_SURESI
        while time.time() < bitis:
            if self.calisiyor():
                return
            time.sleep(1)
        raise DisServisHatasi(f"llama-server {ACILIS_SURESI} saniyede hazir olmadi; ayrinti: {gunluk}")

    def olcek_ayarla(self, olcek: float) -> None:
        try:
            yanit = requests.post(f"{self.adres}/lora-adapters", json=[{"id": 0, "scale": olcek}], timeout=30)
            yanit.raise_for_status()
            etkin = requests.get(f"{self.adres}/lora-adapters", timeout=30).json()
        except (requests.RequestException, ValueError) as hata:
            raise DisServisHatasi(f"LoRA adaptor olcegi ayarlanamadi: {hata}") from hata
        if not etkin or abs(float(etkin[0].get("scale", -1)) - olcek) > 1e-6:
            raise DisServisHatasi(f"LoRA adaptor olcegi dogrulanamadi (beklenen {olcek}, sunucu: {etkin}).")


class LlamaCppModel:
    """YerelModel ile ayni arayuz: 'econllm' = adaptor acik, 'temel' = adaptor kapali (ayni temel dosya)."""

    def __init__(self, ayarlar: ModelAyarlari | None = None) -> None:
        self.ayarlar = ayarlar or ModelAyarlari(model=INCE_AYARLI)
        if self.ayarlar.model not in (INCE_AYARLI, TEMEL):
            raise DisServisHatasi(f"llama.cpp yolunda model adi '{INCE_AYARLI}' ya da '{TEMEL}' olmalidir.")
        self.sunucu = LlamaSunucusu()
        self.sunucu.baslat()
        self.olcek = 1.0 if self.ayarlar.model == INCE_AYARLI else 0.0

    def kimlik(self) -> dict[str, Any]:
        s = self.sunucu
        adaptor = KOK / "finetune" / "adapter" / "adapter_model.safetensors"
        return {
            "ad": self.ayarlar.model, "calistirici": f"llama.cpp llama-server (yerel, {s.adres})",
            "temel_model": s.ayar["temel_model"], "temel_gguf": s.temel.name, "nicemleme": s.ayar["nicemleme"],
            "lora_olcegi": self.olcek, "lora_gguf": s.ayar["lora_gguf"] if self.olcek else None,
            "adaptor_sha256": hashlib.sha256(adaptor.read_bytes()).hexdigest() if self.olcek and adaptor.exists() else None,
        }

    def sor(self, mesajlar: list[dict[str, Any]], araclar: list[dict[str, Any]] | None = None,
            sema: dict[str, Any] | None = None) -> ModelYaniti:
        self.sunucu.olcek_ayarla(self.olcek)
        govde: dict[str, Any] = {
            "prompt": istem_olustur(mesajlar, araclar), "temperature": self.ayarlar.sicaklik, "seed": self.ayarlar.seed,
            "n_predict": self.ayarlar.azami_cikti, "top_k": 1, "top_p": 1.0, "stop": [BITIR], "cache_prompt": True,
        }
        if sema is not None:
            govde["json_schema"] = sema
        baslangic = time.time()
        try:
            yanit = requests.post(f"{self.sunucu.adres}/completion", json=govde, timeout=900)
            yanit.raise_for_status()
            veri = yanit.json()
        except (requests.RequestException, ValueError) as hata:
            raise DisServisHatasi(f"Yerel model (llama.cpp) yanit vermedi: {hata}") from hata
        ham = str(veri.get("content", ""))
        icerik, cagrilar, bozuk = yaniti_coz(ham)
        return ModelYaniti(icerik=icerik, arac_cagrilari=cagrilar, bozuk_cagri=bozuk, ham_metin=ham,
                           sure_sn=round(time.time() - baslangic, 2),
                           istem_token=veri.get("tokens_evaluated"), cikti_token=veri.get("tokens_predicted"))


def model_olustur(ad: str, seed: int = 42) -> Any:
    """Model adina gore dogru calistiriciyi secer: 'econllm'/'temel' -> llama.cpp, digerleri -> Ollama etiketi."""
    ayarlar = ModelAyarlari(model=ad, seed=seed)
    if ad in (INCE_AYARLI, TEMEL):
        return LlamaCppModel(ayarlar)
    from econllm.model.istemci import YerelModel
    return YerelModel(ayarlar)
