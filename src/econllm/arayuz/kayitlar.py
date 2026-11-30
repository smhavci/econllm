"""Iz kayitlarini (traces/) arayuz icin listeler ve tek tek okur. Kayitlari degistirmez."""
from __future__ import annotations

import json
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
from typing import Any

from econllm.arayuz.ceviri_deposu import CeviriDeposu
from econllm.ayarlar import IZ_DIZINI
from econllm.hatalar import BulunamadiHatasi

CANLI_KLASORU = "canli"


@dataclass(frozen=True)
class Kaynak:
    """Arayuzde bir gecmis grubu: hangi klasordeki hangi dosyalar."""

    anahtar: str
    ad: str
    desenler: tuple[str, ...]


KAYNAKLAR = (
    Kaynak("senaryo", "Prepared scenarios", ("senaryolar_en/senaryo_*.json",)),
    Kaynak("senaryo_tr", "Prepared scenarios asked in Turkish", ("senaryolar/senaryo_*.json",)),
    Kaynak("ingilizce", "Other questions asked in English", ("sinama/ingilizce/*.json",)),
    Kaynak("canli", "Live questions", (f"{CANLI_KLASORU}/*.json", "internetsiz/*.json", "*.json")),
    Kaynak("sinama", "Trial questions", ("sinama/*/*.json",)),
    Kaynak("test", "42-question test", ("degerlendirme/tam/*.json",)),
)


SENARYO_GRUPLARI = ("senaryo", "senaryo_tr")  # numara sirasiyla listelenen gruplar


class KayitDeposu:
    """Iz dosyalarini tarar; ozetleri dosya degismedikce bellekte tutar."""

    def __init__(self, kok: Path | None = None) -> None:
        self.kok = kok or IZ_DIZINI
        self.ceviriler = CeviriDeposu(self.kok)
        self._onbellek: dict[str, tuple[float, dict[str, Any]]] = {}

    def _dosyalar(self) -> dict[str, tuple[Kaynak, Path]]:
        bulunan: dict[str, tuple[Kaynak, Path]] = {}
        for kaynak in KAYNAKLAR:
            for desen in kaynak.desenler:
                for yol in sorted(self.kok.glob(desen)):
                    bulunan.setdefault(yol.relative_to(self.kok).as_posix(), (kaynak, yol))
        return bulunan

    @staticmethod
    def _sure(zaman: dict[str, Any]) -> float | None:
        if not zaman.get("baslangic") or not zaman.get("bitis"):
            return None
        fark = datetime.fromisoformat(zaman["bitis"]) - datetime.fromisoformat(zaman["baslangic"])
        return round(fark.total_seconds(), 1)

    def _ozet(self, kimlik: str, kaynak: Kaynak, iz: dict[str, Any]) -> dict[str, Any]:
        yanit = iz.get("nihai_yanit") or {}
        hisseler: set[str] = set()
        for cagri in iz.get("arac_cagrilari", []):
            parametreler = cagri.get("parametreler") or {}
            hisseler.update(str(h) for h in parametreler.get("tickers") or [])
            if parametreler.get("ticker"):
                hisseler.add(str(parametreler["ticker"]))
        return {
            "kimlik": kimlik, "grup": kaynak.anahtar, "grup_adi": kaynak.ad,
            "soru": iz.get("kullanici_istemi", ""), "eylem": yanit.get("eylem"), "yanit_kaynagi": yanit.get("kaynak"),
            "risk_kapisi": (iz.get("risk_kapisi") or {}).get("kapi_durumu"),
            "baslangic": (iz.get("zaman") or {}).get("baslangic"), "sure_sn": self._sure(iz.get("zaman") or {}),
            "arac_sayisi": len(iz.get("arac_cagrilari", [])), "ihlal_sayisi": len(iz.get("kural_ihlalleri", [])),
            "model": (iz.get("model") or {}).get("ad"), "hisseler": sorted(hisseler),
            "senaryo_no": iz.get("senaryo_no"), "senaryo_adi": iz.get("senaryo_adi"),
        }

    def liste(self) -> dict[str, Any]:
        """Tum kayitlarin ozetleri (yeniden eskiye) ve okunamayan dosyalar."""
        ozetler: list[dict[str, Any]] = []
        okunamayan: list[dict[str, str]] = []
        for kimlik, (kaynak, yol) in self._dosyalar().items():
            degisim = yol.stat().st_mtime
            onceki = self._onbellek.get(kimlik)
            if onceki and onceki[0] == degisim:
                ozetler.append(onceki[1])
                continue
            try:
                iz = json.loads(yol.read_text(encoding="utf-8"))
                if not isinstance(iz, dict) or "kullanici_istemi" not in iz:
                    raise ValueError("iz kaydi bicimi taninmadi")
                ozet = self._ozet(kimlik, kaynak, iz)
            except (OSError, ValueError, KeyError, TypeError) as hata:
                # Bozuk dosya listeyi durdurmaz ama gizlenmez: arayuzde ayrica gosterilir.
                okunamayan.append({"kimlik": kimlik, "neden": str(hata)})
                continue
            self._onbellek[kimlik] = (degisim, ozet)
            ozetler.append(ozet)
        # Bes senaryo numara sirasiyla en ustte; digerleri yeniden eskiye.
        senaryolar = sorted((o for o in ozetler if o["grup"] in SENARYO_GRUPLARI), key=lambda o: o["senaryo_no"] or 0)
        digerleri = sorted((o for o in ozetler if o["grup"] not in SENARYO_GRUPLARI), key=lambda o: o["baslangic"] or "", reverse=True)
        return {"kayitlar": senaryolar + digerleri, "okunamayan": okunamayan,
                "gruplar": [{"anahtar": k.anahtar, "ad": k.ad} for k in KAYNAKLAR]}

    def getir(self, kimlik: str) -> dict[str, Any]:
        """Tek bir iz kaydinin tamami. Yalniz taranan dosyalar okunur; baska yol kabul edilmez."""
        dosyalar = self._dosyalar()
        if kimlik not in dosyalar:
            raise BulunamadiHatasi(f"No record was found with the ID '{kimlik}'.")
        kaynak, yol = dosyalar[kimlik]
        iz = json.loads(yol.read_text(encoding="utf-8"))
        yanit = iz.get("nihai_yanit") or {}
        if yanit and not yanit.get("ceviri"):
            # Ceviri adimindan once kaydedilmis analiz: varsa sonradan uretilen ceviri gosterim icin eklenir (dosya degismez).
            sonradan = self.ceviriler.oku(kimlik, str(yanit.get("aciklama", "")))
            if sonradan:
                iz["nihai_yanit"] = {**yanit, "ceviri": sonradan}
        return {"kimlik": kimlik, "grup": kaynak.anahtar, "grup_adi": kaynak.ad, "iz": iz}
