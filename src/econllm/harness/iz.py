"""Iz kaydi (trace), karar gunlugu ve epizodik bellek."""
from __future__ import annotations

import hashlib
import json
import sqlite3
from datetime import datetime
from pathlib import Path
from typing import Any

from econllm.ayarlar import IZ_DIZINI, VERI_DIZINI
from econllm.hatalar import BulunamadiHatasi

IZ_SURUMU = 1


def simdi() -> str:
    return datetime.now().astimezone().isoformat(timespec="milliseconds")


def analiz_kimligi(soru: str) -> str:
    damga = datetime.now().strftime("%Y%m%dT%H%M%S")
    return f"{damga}_{hashlib.sha256(soru.encode('utf-8')).hexdigest()[:8]}"


class IzKaydi:
    """Bir analizin tum adimlarini biriktirir ve JSON olarak yazar."""

    def __init__(self, kimlik: str, soru: str, sistem_istemi: str, model: dict[str, Any], ayarlar: dict[str, Any]) -> None:
        self.veri: dict[str, Any] = {
            "iz_surumu": IZ_SURUMU, "analiz_kimligi": kimlik,
            "model": model, "sicaklik": ayarlar["temperature"], "seed": ayarlar["seed"], "model_secenekleri": ayarlar,
            "sistem_istemi": sistem_istemi, "kullanici_istemi": soru,
            "zaman": {"baslangic": simdi(), "bitis": None},
            "veri_surumu": self._veri_surumu(),
            "durumlar": [], "llm_cagrilari": [], "arac_cagrilari": [], "kural_ihlalleri": [],
            "kanit_paketi": {"tam": [], "taahhut_edilen": []},
            "risk_kapisi": None, "dogrulama": [], "nihai_yanit": None, "insan_incelemesi": None,
        }

    @staticmethod
    def _veri_surumu() -> dict[str, Any]:
        yol = VERI_DIZINI / "manifest.json"
        if not yol.exists():
            return {"manifest": None}
        ham = yol.read_bytes()
        manifest = json.loads(ham)
        return {"manifest_sha256": hashlib.sha256(ham).hexdigest(), "kesim_tarihi": manifest.get("kesim_tarihi"),
                "olusturma_zamani_utc": manifest.get("olusturma_zamani_utc")}

    def durum(self, ad: str, sonuc: str, izinli_araclar: list[str] | None = None, not_: str | None = None) -> None:
        self.veri["durumlar"].append({"durum": ad, "zaman": simdi(), "sonuc": sonuc,
                                      "izinli_araclar": izinli_araclar or [], "not": not_})

    def llm(self, asama: str, mesajlar: list[dict[str, Any]], araclar: list[str], yanit: Any) -> None:
        self.veri["llm_cagrilari"].append({
            "asama": asama, "zaman": simdi(), "sure_sn": yanit.sure_sn, "sunulan_araclar": araclar,
            "istem_mesajlari": mesajlar, "ham_cikti": yanit.icerik, "arac_cagrilari": yanit.arac_cagrilari,
            "bozuk_arac_cagrisi": yanit.bozuk_cagri,
            "istem_token": yanit.istem_token, "cikti_token": yanit.cikti_token,
        })

    def arac(self, kayit: dict[str, Any]) -> None:
        self.veri["arac_cagrilari"].append(kayit)

    def ihlal(self, mesaj: str) -> None:
        self.veri["kural_ihlalleri"].append({"zaman": simdi(), "mesaj": mesaj})

    def yaz(self, dizin: Path | None = None) -> Path:
        self.veri["zaman"]["bitis"] = simdi()
        hedef = (dizin or IZ_DIZINI)
        hedef.mkdir(parents=True, exist_ok=True)
        yol = hedef / f"{self.veri['analiz_kimligi']}.json"
        yol.write_text(json.dumps(self.veri, ensure_ascii=False, indent=2), encoding="utf-8")
        return yol


def iz_oku(kimlik: str, dizin: Path | None = None) -> dict[str, Any]:
    yol = (dizin or IZ_DIZINI) / f"{kimlik}.json"
    if not yol.exists():
        raise BulunamadiHatasi(f"'{kimlik}' kimlikli analiz kaydi bulunamadi.")
    return json.loads(yol.read_text(encoding="utf-8"))


class EpizodikBellek:
    """Gecmis analiz vakalari: soru -> kanit -> eylem -> backtest -> insan karari (SQLite)."""

    def __init__(self, yol: Path | None = None) -> None:
        self.yol = yol or (IZ_DIZINI / "bellek.sqlite")
        self.yol.parent.mkdir(parents=True, exist_ok=True)
        with sqlite3.connect(self.yol) as baglanti:
            baglanti.execute(
                "CREATE TABLE IF NOT EXISTS analizler ("
                "analiz_kimligi TEXT PRIMARY KEY, zaman TEXT NOT NULL, soru TEXT NOT NULL, hisseler TEXT, "
                "eylem TEXT, kapi_durumu TEXT, taahhut_kanit_sayisi INTEGER, backtest_var INTEGER, "
                "insan_karari TEXT, insan_gerekcesi TEXT)"
            )

    def kaydet(self, iz: dict[str, Any]) -> None:
        hisseler = sorted({str(c["parametreler"].get("ticker")) for c in iz["arac_cagrilari"] if c["parametreler"].get("ticker")})
        inceleme = iz.get("insan_incelemesi") or {}
        # PRIMARY KEY ayni analizin iki kez yazilmasini veritabani duzeyinde engeller; tekrar gelirse guncellenir.
        with sqlite3.connect(self.yol) as baglanti:
            baglanti.execute(
                "INSERT INTO analizler VALUES (?,?,?,?,?,?,?,?,?,?) ON CONFLICT(analiz_kimligi) DO UPDATE SET "
                "insan_karari=excluded.insan_karari, insan_gerekcesi=excluded.insan_gerekcesi",
                (iz["analiz_kimligi"], iz["zaman"]["baslangic"], iz["kullanici_istemi"], ",".join(hisseler),
                 (iz.get("nihai_yanit") or {}).get("eylem"), (iz.get("risk_kapisi") or {}).get("kapi_durumu"),
                 len(iz["kanit_paketi"]["taahhut_edilen"]),
                 int(any(c["arac"] == "run_backtest" for c in iz["arac_cagrilari"])),
                 inceleme.get("karar"), inceleme.get("gerekce")),
            )
