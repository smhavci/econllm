"""Bilgi tabaninda BM25 ile yerel arama. Ag ya da bulut hizmeti kullanilmaz; yalniz standart kutuphane."""
from __future__ import annotations

import json
import math
import re
from collections import Counter
from pathlib import Path
from typing import Any

from econllm.ayarlar import KOK, Evren
from econllm.hatalar import BulunamadiHatasi

BILGI_TABANI = KOK / "rag" / "bilgi_tabani.json"
K1, B = 1.5, 0.75
ETIKET_AGIRLIGI = 3
ASGARI_SKOR = 1.0


def _sozcukler(metin: str) -> list[str]:
    return [s for s in re.findall(r"[a-z0-9_]+", Evren.metin_sade(metin).replace("-", " ")) if len(s) > 1]


class BilgiTabani:
    """Belgeleri yukler ve sorguya en ilgili olanlari dondurur (deterministik: ayni sorgu -> ayni sonuc)."""

    def __init__(self, yol: Path | None = None) -> None:
        yol = yol or BILGI_TABANI
        if not yol.exists():
            raise BulunamadiHatasi(f"Bilgi tabani dosyasi yok: {yol}")
        self.belgeler: list[dict[str, Any]] = json.loads(yol.read_text(encoding="utf-8"))["belgeler"]
        self._terimler = [
            Counter(_sozcukler(b["baslik"] + " " + b["icerik"]) + _sozcukler(" ".join(b.get("etiketler", []))) * ETIKET_AGIRLIGI)
            for b in self.belgeler
        ]
        self._uzunluk = [sum(t.values()) for t in self._terimler]
        self._ortalama = sum(self._uzunluk) / len(self._uzunluk)
        belge_sayisi = Counter(terim for t in self._terimler for terim in t)
        adet = len(self.belgeler)
        self._idf = {terim: math.log(1 + (adet - n + 0.5) / (n + 0.5)) for terim, n in belge_sayisi.items()}

    def ara(self, sorgu: str, adet: int = 3) -> list[dict[str, Any]]:
        terimler = set(_sozcukler(sorgu))
        skorlar = []
        for sira, sayim in enumerate(self._terimler):
            skor = 0.0
            for terim in terimler & sayim.keys():
                tf = sayim[terim]
                skor += self._idf[terim] * tf * (K1 + 1) / (tf + K1 * (1 - B + B * self._uzunluk[sira] / self._ortalama))
            skorlar.append((round(skor, 3), sira))
        secilen = sorted((s for s in skorlar if s[0] >= ASGARI_SKOR), key=lambda s: (-s[0], s[1]))[:adet]
        return [{**self.belgeler[sira], "skor": skor} for skor, sira in secilen]

    @staticmethod
    def metin(belgeler: list[dict[str, Any]]) -> str:
        return "\n".join(f"[{b['id']}] {b['baslik']}: {b['icerik']}" for b in belgeler)
