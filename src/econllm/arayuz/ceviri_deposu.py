"""Onceden kaydedilmis analizlerin sonradan uretilen Ingilizce cevirileri (iz kayitlarina dokunmadan).

Iz kayitlari olcumlerin kanitidir ve degistirilmez. Ceviri adimi eklenmeden once kaydedilmis bir analizin cevirisi,
kaydin yanina ayri bir dosya olarak yazilir (traces/ceviriler/). Her ceviri, cevirdigi Turkce aciklamanin ozetini
tasir; kayit degismisse ceviri gecersiz sayilir ve gosterilmez.
"""
from __future__ import annotations

import hashlib
import json
from pathlib import Path
from typing import Any

from econllm.ayarlar import IZ_DIZINI

CEVIRI_KLASORU = "ceviriler"


class CeviriDeposu:
    """Kayit kimligine gore sonradan uretilmis ceviriyi okur ve yazar."""

    def __init__(self, kok: Path | None = None) -> None:
        self.dizin = (kok or IZ_DIZINI) / CEVIRI_KLASORU

    @staticmethod
    def ozet(aciklama: str) -> str:
        return hashlib.sha256(aciklama.encode("utf-8")).hexdigest()

    def yol(self, kimlik: str) -> Path:
        return self.dizin / (kimlik.removesuffix(".json").replace("/", "__") + ".json")

    def oku(self, kimlik: str, aciklama: str) -> dict[str, Any] | None:
        """Kayda ait gecerli ceviri; yoksa ya da aciklama degismisse None."""
        yol = self.yol(kimlik)
        if not yol.exists():
            return None
        kayit = json.loads(yol.read_text(encoding="utf-8"))
        if kayit.get("kaynak_sha256") != self.ozet(aciklama):
            return None
        sure = round(sum(float(c.get("sure_sn") or 0) for c in kayit.get("model_cagrilari", [])), 1)
        return {**kayit["ceviri"], "sonradan": True, "ceviri_zamani": kayit.get("zaman"), "sure_sn": sure}

    def yaz(self, kimlik: str, aciklama: str, ceviri: dict[str, Any], model_cagrilari: list[dict[str, Any]], zaman: str) -> Path:
        self.dizin.mkdir(parents=True, exist_ok=True)
        yol = self.yol(kimlik)
        yol.write_text(json.dumps({"kayit": kimlik, "kaynak_sha256": self.ozet(aciklama), "zaman": zaman, "ceviri": ceviri,
                                   "model_cagrilari": model_cagrilari}, ensure_ascii=False, indent=2), encoding="utf-8")
        return yol
