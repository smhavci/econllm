"""Egitim verisi uretici: gorevleri gercek harness + betik model ile calistirip JSONL ornekleri cikarir."""
from __future__ import annotations

import hashlib
import json
import random
import tempfile
from pathlib import Path
from typing import Any

from econllm.egitim.cekirdek import BetikModel, Gorev, KayitliKutu, Senaryo
from econllm.harness.orkestrator import Orkestrator

# Bu hisseler ve gruplar egitimde ODAK olarak hic kullanilmaz; sinama (test) icin ayrilmistir.
# Hocanin bes ornek sorusundaki hisseler de bu kumededir (ezber onlemi).
SINAMA_HISSELERI = ["THYAO", "ASELS", "TUPRS", "EREGL", "MAVI", "BIMAS", "MGROS", "GARAN", "FROTO", "TCELL"]
SINAMA_GRUPLARI = ["perakende", "otomotiv"]


def _mesaj_temizle(mesaj: dict[str, Any]) -> dict[str, Any]:
    temiz = {"role": mesaj["role"], "content": mesaj.get("content", "")}
    if mesaj.get("tool_calls"):
        temiz["tool_calls"] = [{"type": "function", "function": {"name": c["function"]["name"], "arguments": c["function"]["arguments"]}}
                               for c in mesaj["tool_calls"]]
    if mesaj["role"] == "tool":
        temiz["name"] = mesaj.get("tool_name")
    return temiz


class EgitimUretici:
    """Her gorev icin bir analiz calistirir; her model cagrisi bir egitim ornegi olur."""

    def __init__(self, tohum: int = 42) -> None:
        self.tohum = tohum
        self.kutu = KayitliKutu()
        self.reddedilen: list[dict[str, Any]] = []

    def calistir(self, senaryo: Senaryo, gorev: Gorev) -> list[dict[str, Any]]:
        """Gorevi calistirir. Ogretmenin yaniti harness denetiminden gecmezse ornek REDDEDILIR (bos liste)."""
        self.kutu.kayitlar = []
        anahtar = hashlib.sha256(f"{self.tohum}|{gorev.senaryo}|{gorev.soru}".encode("utf-8")).hexdigest()
        rng = random.Random(int(anahtar[:12], 16))
        # Egitim uretiminde iz dosyalari kalici 'traces/' klasorune degil gecici klasore yazilir.
        with tempfile.TemporaryDirectory() as gecici:
            orkestrator = Orkestrator(model=BetikModel(senaryo, gorev, self.kutu, rng), kutu=self.kutu, iz_dizini=Path(gecici))
            iz = orkestrator.calistir(gorev.soru)
        sorun = None
        if iz["kural_ihlalleri"]:
            sorun = iz["kural_ihlalleri"][0]["mesaj"]
        elif iz["nihai_yanit"].get("kaynak") != "model":
            sorun = "nihai yanit ogretmenden gelmedi"
        if sorun:
            ayrinti = iz["dogrulama"][-1]["ihlaller"] if iz["dogrulama"] else []
            self.reddedilen.append({"senaryo": gorev.senaryo, "soru": gorev.soru, "sorun": sorun, "ayrinti": ayrinti})
            return []
        ornekler = []
        for sira, llm in enumerate(iz["llm_cagrilari"]):
            hedef: dict[str, Any] = {"role": "assistant", "content": llm["ham_cikti"]}
            if llm["arac_cagrilari"]:
                hedef["tool_calls"] = [{"type": "function", "function": {"name": c["ad"], "arguments": c["parametreler"]}}
                                       for c in llm["arac_cagrilari"]]
            ornekler.append({
                "kimlik": f"{anahtar[:10]}_{sira}", "senaryo": gorev.senaryo, "asama": llm["asama"],
                "araclar": llm["sunulan_araclar"], "json_cikti": llm["asama"] == "aciklama",
                "messages": [_mesaj_temizle(m) for m in llm["istem_mesajlari"]] + [hedef],
            })
        return ornekler
