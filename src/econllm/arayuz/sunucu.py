"""Arayuzun yerel HTTP sunucusu. Yalniz 127.0.0.1 uzerinde dinler; dis kaynak (CDN, yazi tipi) kullanmaz."""
from __future__ import annotations

import json
import re
import sys
import traceback
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any
from urllib.parse import parse_qs, urlparse

from econllm.arayuz.calistirici import SoruCalistirici
from econllm.arayuz.kayitlar import KayitDeposu
from econllm.ayarlar import evren_yukle
from econllm.harness.durumlar import DURUM_SIRASI
from econllm.hatalar import DogrulamaHatasi, EconHata
from econllm.model.istemci import ModelAyarlari
from econllm.model.llamacpp import LlamaSunucusu

SAYFA_DIZINI = Path(__file__).resolve().parent / "sayfa"
DOSYA_ADI = re.compile(r"^/([a-z_]+)\.(html|css|js)$")
ICERIK_TURLERI = {"html": "text/html; charset=utf-8", "css": "text/css; charset=utf-8", "js": "text/javascript; charset=utf-8"}
HATA_KODLARI = {"dogrulama": HTTPStatus.BAD_REQUEST, "bulunamadi": HTTPStatus.NOT_FOUND, "mesgul": HTTPStatus.CONFLICT,
                "yetki": HTTPStatus.FORBIDDEN, "dis_servis": HTTPStatus.BAD_GATEWAY}
AZAMI_GOVDE = 16 * 1024


class ArayuzIsleyici(BaseHTTPRequestHandler):
    """Tek bir istegi yanitlar. 'depo' ve 'calistirici' sunucu olusturulurken sinifa baglanir."""

    depo: KayitDeposu
    calistirici: SoruCalistirici
    izinli_adresler: frozenset[str]
    server_version = "econllm-arayuz"

    def log_message(self, bicim: str, *degerler: Any) -> None:  # her istegi terminale dokmeyelim
        return

    # ---- yanit yardimcilari ----

    def _gonder(self, kod: HTTPStatus, govde: bytes, tur: str) -> None:
        self.send_response(kod)
        self.send_header("Content-Type", tur)
        self.send_header("Content-Length", str(len(govde)))
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("Content-Security-Policy", "default-src 'self'; frame-ancestors 'none'")
        self.end_headers()
        self.wfile.write(govde)

    def _json(self, veri: Any, kod: HTTPStatus = HTTPStatus.OK) -> None:
        self._gonder(kod, json.dumps(veri, ensure_ascii=False).encode("utf-8"), "application/json; charset=utf-8")

    def _hata(self, kategori: str, mesaj: str, kod: HTTPStatus) -> None:
        self._json({"hata": True, "kategori": kategori, "mesaj": mesaj}, kod)

    def _yerel_mi(self) -> bool:
        """Baska bir sitenin tarayici uzerinden bu sunucuya istek atmasini engeller (Host / Origin denetimi)."""
        if self.headers.get("Host", "") not in self.izinli_adresler:
            return False
        kaynak = self.headers.get("Origin")
        return kaynak is None or kaynak in {f"http://{a}" for a in self.izinli_adresler}

    def _isle(self, islem: Any) -> None:
        if not self._yerel_mi():
            self._hata("yetki", "This interface can only be opened from this computer.", HTTPStatus.FORBIDDEN)
            return
        try:
            islem()
        except EconHata as hata:
            self._hata(hata.kategori, hata.mesaj, HATA_KODLARI.get(hata.kategori, HTTPStatus.INTERNAL_SERVER_ERROR))
        except (BrokenPipeError, ConnectionResetError):
            return  # tarayici baglantiyi kapatti; yanitlanacak kimse yok
        except Exception:  # beklenmeyen hata: ayrinti terminale, kullaniciya anlasilir mesaj
            traceback.print_exc(file=sys.stderr)
            self._hata("beklenmeyen", "An unexpected error occurred. Details are in the terminal that started the interface.",
                       HTTPStatus.INTERNAL_SERVER_ERROR)

    # ---- GET ----

    def do_GET(self) -> None:  # noqa: N802 (http.server'in zorunlu kildigi ad)
        self._isle(self._get)

    def _get(self) -> None:
        adres = urlparse(self.path)
        sorgu = parse_qs(adres.query)
        statik = self._statik("/index.html" if adres.path == "/" else adres.path)
        if statik is not None:
            self._gonder(HTTPStatus.OK, statik[0].read_bytes(), statik[1])
        elif adres.path == "/api/ortam":
            self._json(self._ortam())
        elif adres.path == "/api/kayitlar":
            self._json(self.depo.liste())
        elif adres.path == "/api/kayit":
            self._json(self.depo.getir(self._tek(sorgu, "kimlik")))
        elif adres.path == "/api/is":
            self._json(self.calistirici.is_getir(self._tek(sorgu, "kimlik")).anlik())
        else:
            self._hata("bulunamadi", "Page not found.", HTTPStatus.NOT_FOUND)

    @staticmethod
    def _statik(yol: str) -> tuple[Path, str] | None:
        """Yalniz 'ad.uzanti' bicimindeki sayfa dosyalari sunulur; alt klasor ya da '..' kabul edilmez."""
        esleme = DOSYA_ADI.match(yol)
        if not esleme:
            return None
        dosya = SAYFA_DIZINI / f"{esleme.group(1)}.{esleme.group(2)}"
        return (dosya, ICERIK_TURLERI[esleme.group(2)]) if dosya.is_file() else None

    @staticmethod
    def _tek(sorgu: dict[str, list[str]], ad: str) -> str:
        degerler = sorgu.get(ad, [])
        if len(degerler) != 1 or not degerler[0]:
            raise DogrulamaHatasi(f"The '{ad}' value is missing.")
        return degerler[0]

    def _ortam(self) -> dict[str, Any]:
        ayarlar = ModelAyarlari(model=self.calistirici.model_adi)
        evren = evren_yukle()
        try:
            model_hazir = LlamaSunucusu().calisiyor()
        except EconHata:
            model_hazir = False
        calisan = self.calistirici.calisan()
        return {
            "model": self.calistirici.model_adi, "sicaklik": ayarlar.sicaklik, "seed": ayarlar.seed,
            "model_sunucusu_acik": model_hazir, "durum_sirasi": DURUM_SIRASI,
            "veri_baslangic": evren.baslangic.strftime("%d.%m.%Y"), "kesim_tarihi": evren.kesim.strftime("%d.%m.%Y"),
            "hisse_sayisi": len(evren.kodlar), "calisan_is": calisan.kimlik if calisan else None,
        }

    # ---- POST ----

    def do_POST(self) -> None:  # noqa: N802
        self._isle(self._post)

    def _post(self) -> None:
        if urlparse(self.path).path != "/api/soru":
            self._hata("bulunamadi", "Page not found.", HTTPStatus.NOT_FOUND)
            return
        if not self.headers.get("Content-Type", "").startswith("application/json"):
            raise DogrulamaHatasi("The request must be in JSON format.")
        try:
            uzunluk = int(self.headers.get("Content-Length", "0"))
        except ValueError as hata:
            raise DogrulamaHatasi("The request length could not be read.") from hata
        if not 0 < uzunluk <= AZAMI_GOVDE:
            raise DogrulamaHatasi("The request is empty or too long.")
        try:
            govde = json.loads(self.rfile.read(uzunluk).decode("utf-8"))
        except ValueError as hata:
            raise DogrulamaHatasi("The request is not valid JSON.") from hata
        if not isinstance(govde, dict):
            raise DogrulamaHatasi("The request must be a JSON object.")
        yeni = self.calistirici.baslat(govde.get("soru"))
        self._json({"is_kimligi": yeni.kimlik}, HTTPStatus.ACCEPTED)


def sunucu_olustur(port: int, model_adi: str = "econllm") -> ThreadingHTTPServer:
    """127.0.0.1:<port> uzerinde dinleyen sunucuyu hazirlar (baslatmaz)."""
    isleyici = type("BagliIsleyici", (ArayuzIsleyici,), {
        "depo": KayitDeposu(), "calistirici": SoruCalistirici(model_adi),
        "izinli_adresler": frozenset({f"127.0.0.1:{port}", f"localhost:{port}"}),
    })
    sunucu = ThreadingHTTPServer(("127.0.0.1", port), isleyici)
    sunucu.daemon_threads = True
    return sunucu
