"""Yerel Ollama sunucusundaki modele erisim. Bulut API'si KULLANILMAZ; yalniz localhost."""
from __future__ import annotations

import time
from dataclasses import dataclass, field
from typing import Any

import ollama

from econllm.hatalar import DisServisHatasi
from econllm.model.sohbet_sablonu import BITIR, istem_olustur, yaniti_coz

YEREL_SUNUCU = "http://127.0.0.1:11434"


@dataclass(frozen=True)
class ModelAyarlari:
    model: str = "qwen3:4b-instruct"
    sicaklik: float = 0.0
    seed: int = 42
    baglam_boyu: int = 16384
    azami_cikti: int = 1400

    def secenekler(self) -> dict[str, Any]:
        return {"temperature": self.sicaklik, "seed": self.seed, "num_ctx": self.baglam_boyu,
                "num_predict": self.azami_cikti, "top_k": 1, "top_p": 1.0}


@dataclass
class ModelYaniti:
    icerik: str
    arac_cagrilari: list[dict[str, Any]] = field(default_factory=list)
    bozuk_cagri: int = 0        # cozulemeyen (gecersiz JSON) arac cagrisi sayisi
    ham_metin: str = ""
    sure_sn: float = 0.0
    istem_token: int | None = None
    cikti_token: int | None = None


class YerelModel:
    """Ollama uzerinden yerel model cagrilari (arac cagirma ve semali JSON ciktisi)."""

    def __init__(self, ayarlar: ModelAyarlari | None = None) -> None:
        self.ayarlar = ayarlar or ModelAyarlari()
        self._istemci = ollama.Client(host=YEREL_SUNUCU)

    def kimlik(self) -> dict[str, Any]:
        """Iz kaydina yazilacak model ve surum bilgisi."""
        try:
            bilgi = self._istemci.show(self.ayarlar.model)
            liste = self._istemci.list()
        except Exception as hata:  # ollama istemcisi baglanti hatalarini farkli turlerde firlatir
            raise DisServisHatasi(
                f"Yerel model sunucusuna ulasilamadi ya da '{self.ayarlar.model}' modeli yuklu degil. "
                "Once 'ollama serve' calismali ve model kurulmus olmali."
            ) from hata
        ozet = next((m.digest for m in liste.models if m.model == self.ayarlar.model), None)
        ayrinti = bilgi.details
        return {
            "ad": self.ayarlar.model, "ozet_digest": ozet, "calistirici": "ollama (yerel, " + YEREL_SUNUCU + ")",
            "aile": getattr(ayrinti, "family", None), "parametre_boyutu": getattr(ayrinti, "parameter_size", None),
            "nicemleme": getattr(ayrinti, "quantization_level", None),
        }

    def sor(self, mesajlar: list[dict[str, Any]], araclar: list[dict[str, Any]] | None = None,
            sema: dict[str, Any] | None = None) -> ModelYaniti:
        # Istem, egitimde kullanilan sablonla (sohbet_sablonu) burada uretilir ve modele HAM olarak verilir;
        # boylece Ollama'nin kendi sablonu devreye girmez ve egitim/kullanim metni birebir ayni olur.
        istem = istem_olustur(mesajlar, araclar)
        baslangic = time.time()
        try:
            yanit = self._istemci.generate(
                model=self.ayarlar.model, prompt=istem, raw=True, format=sema, stream=False,
                options={**self.ayarlar.secenekler(), "stop": [BITIR]},
            )
        except Exception as hata:
            raise DisServisHatasi(f"Yerel model yanit vermedi: {hata}") from hata
        icerik, cagrilar, bozuk = yaniti_coz(yanit.response or "")
        return ModelYaniti(
            icerik=icerik, arac_cagrilari=cagrilar, bozuk_cagri=bozuk, ham_metin=yanit.response or "",
            sure_sn=round(time.time() - baslangic, 2), istem_token=yanit.prompt_eval_count, cikti_token=yanit.eval_count,
        )
