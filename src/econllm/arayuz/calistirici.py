"""Arayuzden gelen soruyu arka planda, teslim edilen model ve harness ile calistirir.

Soru, komut satirindaki 'scripts/soru_sor.py' ile ayni yoldan gecer: ayni model, ayni MCP araclari, ayni Orkestrator.
Burada soruya ozel hicbir kural ya da hazir yanit yoktur.
"""
from __future__ import annotations

import sys
import threading
import time
import traceback
import uuid
from pathlib import Path
from typing import Any

from econllm.arayuz.kayitlar import CANLI_KLASORU
from econllm.ayarlar import IZ_DIZINI
from econllm.harness.iz import EpizodikBellek
from econllm.harness.orkestrator import Orkestrator
from econllm.hatalar import BulunamadiHatasi, DogrulamaHatasi, EconHata, MesgulHatasi
from econllm.mcp_sunucu.istemci import McpAracKutusu
from econllm.model.llamacpp import model_olustur

EN_KISA_SORU, EN_UZUN_SORU = 5, 1500
SAKLANAN_IS_SAYISI = 20


class SoruIsi:
    """Calisan ya da bitmis tek bir sorunun durumu."""

    def __init__(self, soru: str) -> None:
        self.kimlik = uuid.uuid4().hex
        self.soru = soru
        self.durum = "calisiyor"          # calisiyor | bitti | hata
        self.baslangic = time.time()
        self.bitis: float | None = None
        self.iz: dict[str, Any] | None = None   # Orkestrator'un canli iz sozlugu (yalniz okunur)
        self.kayit_kimligi: str | None = None
        self.hata: dict[str, str] | None = None

    def anlik(self) -> dict[str, Any]:
        """Arayuzun ilerlemeyi cizmesi icin o anki durum."""
        iz = self.iz or {}
        return {
            "kimlik": self.kimlik, "soru": self.soru, "durum": self.durum,
            "gecen_sn": round((self.bitis or time.time()) - self.baslangic, 1),
            "durumlar": [{"durum": d["durum"], "sonuc": d["sonuc"]} for d in list(iz.get("durumlar", []))],
            "arac_cagrilari": [{"no": c["no"], "durum": c["durum"], "arac": c["arac"], "parametreler": c["parametreler"],
                                "hata": c["cikti"].get("mesaj") if c["cikti"].get("hata") else None}
                               for c in list(iz.get("arac_cagrilari", []))],
            "model_cagrisi_sayisi": len(iz.get("llm_cagrilari", [])),
            "aciklama_denemesi": len(iz.get("dogrulama", [])),
            "kayit_kimligi": self.kayit_kimligi, "hata": self.hata,
        }


class SoruCalistirici:
    """Ayni anda tek soru calistirir (yerel model sunucusunun tek islem yuvasi var)."""

    def __init__(self, model_adi: str = "econllm", iz_dizini: Path | None = None) -> None:
        self.model_adi = model_adi
        self.iz_dizini = iz_dizini or (IZ_DIZINI / CANLI_KLASORU)
        self._kilit = threading.Lock()
        self._isler: dict[str, SoruIsi] = {}

    @staticmethod
    def soru_dogrula(ham: Any) -> str:
        if not isinstance(ham, str):
            raise DogrulamaHatasi("The question must be text.")
        soru = " ".join(ham.split())
        if not EN_KISA_SORU <= len(soru) <= EN_UZUN_SORU:
            raise DogrulamaHatasi(f"The question must be between {EN_KISA_SORU} and {EN_UZUN_SORU} characters long.")
        return soru

    def baslat(self, ham_soru: Any) -> SoruIsi:
        soru = self.soru_dogrula(ham_soru)
        with self._kilit:
            if any(i.durum == "calisiyor" for i in self._isler.values()):
                raise MesgulHatasi("The model is answering another question right now. Try again once it finishes.")
            yeni = SoruIsi(soru)
            self._isler[yeni.kimlik] = yeni
            for eski in list(self._isler)[:-SAKLANAN_IS_SAYISI]:
                del self._isler[eski]
        threading.Thread(target=self._calistir, args=(yeni,), daemon=True, name="soru-isi").start()
        return yeni

    def is_getir(self, kimlik: str) -> SoruIsi:
        with self._kilit:
            if kimlik not in self._isler:
                raise BulunamadiHatasi("This question run was not found (the interface may have been restarted).")
            return self._isler[kimlik]

    def calisan(self) -> SoruIsi | None:
        with self._kilit:
            return next((i for i in self._isler.values() if i.durum == "calisiyor"), None)

    def _gozle(self, hedef: SoruIsi, iz: dict[str, Any]) -> None:
        hedef.iz = iz

    def _calistir(self, hedef: SoruIsi) -> None:
        kutu = None
        try:
            model = model_olustur(self.model_adi)
            kutu = McpAracKutusu()
            orkestrator = Orkestrator(model=model, kutu=kutu, bellek=EpizodikBellek(), iz_dizini=self.iz_dizini,
                                      gozlemci=lambda iz: self._gozle(hedef, iz), ceviri_acik=True)
            iz = orkestrator.calistir(hedef.soru)
            hedef.kayit_kimligi = f"{self.iz_dizini.relative_to(IZ_DIZINI).as_posix()}/{iz['analiz_kimligi']}.json"
            hedef.durum = "bitti"
        except EconHata as hata:
            hedef.hata = {"kategori": hata.kategori, "mesaj": hata.mesaj}
            hedef.durum = "hata"
        except Exception:  # beklenmeyen hata: ayrinti kayda, kullaniciya anlasilir mesaj
            traceback.print_exc(file=sys.stderr)
            hedef.hata = {"kategori": "beklenmeyen",
                          "mesaj": "An unexpected error occurred while running the question. Details are in the terminal that started the interface."}
            hedef.durum = "hata"
        finally:
            hedef.bitis = time.time()
            if kutu is not None:
                kutu.kapat()
