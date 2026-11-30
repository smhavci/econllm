"""Harness'in araclara MCP uzerinden erismesini saglayan istemci (AracKutusu ile ayni arayuz)."""
from __future__ import annotations

import asyncio
import concurrent.futures
import json
import sys
import threading
from typing import Any, Awaitable, Callable

from mcp import Client, StdioServerParameters

from econllm.ayarlar import KOK
from econllm.hatalar import DisServisHatasi
from econllm.veri.depo import VeriDeposu

BAGLANTI_SURESI = 60
CAGRI_SURESI = 120
Istek = tuple[Callable[[Client], Awaitable[Any]], concurrent.futures.Future]


class McpAracKutusu:
    """MCP sunucusunu alt surec olarak baslatir; arac listesini ve cagrilari protokol uzerinden yapar.

    'depo' yalnizca calisma evreni ve kesim tarihi gibi sabitleri okumak icindir; hesaplarin hepsi sunucuda yapilir.
    Baglanti, arka plandaki tek bir gorevde acilir ve kapanir (MCP oturumu ayni gorevde yasamak zorundadir).
    """

    ERISIM = "MCP (stdio, yerel alt surec: scripts/mcp_sunucu.py)"

    def __init__(self) -> None:
        self.depo = VeriDeposu()
        self._dongu = asyncio.new_event_loop()
        self._kuyruk: asyncio.Queue[Istek | None] | None = None
        self._hazir: concurrent.futures.Future = concurrent.futures.Future()
        self._is_parcacigi = threading.Thread(target=self._dongu_calistir, daemon=True, name="mcp-istemci")
        self._is_parcacigi.start()
        try:
            self._hazir.result(timeout=BAGLANTI_SURESI)
            araclar = self._gonder(lambda istemci: istemci.list_tools(), BAGLANTI_SURESI).tools
        except Exception as hata:  # baglanti hatalari farkli turlerde gelebilir; nedenini koruyarak sariyoruz
            raise DisServisHatasi(f"MCP arac sunucusuna baglanilamadi: {hata}") from hata
        self._tanimlar = {a.name: {"type": "function", "function": {"name": a.name, "description": a.description or "",
                                                                    "parameters": dict(a.input_schema)}} for a in araclar}

    def _dongu_calistir(self) -> None:
        asyncio.set_event_loop(self._dongu)
        self._dongu.run_until_complete(self._servis())

    async def _servis(self) -> None:
        self._kuyruk = asyncio.Queue()
        parametreler = StdioServerParameters(command=sys.executable, args=[str(KOK / "scripts" / "mcp_sunucu.py")], cwd=str(KOK))
        try:
            async with Client(parametreler) as istemci:
                self._hazir.set_result(True)
                while (istek := await self._kuyruk.get()) is not None:
                    islem, gelecek = istek
                    try:
                        gelecek.set_result(await islem(istemci))
                    except Exception as hata:  # hata cagirana aynen tasinir
                        gelecek.set_exception(hata)
        except Exception as hata:
            if not self._hazir.done():
                self._hazir.set_exception(hata)

    def _gonder(self, islem: Callable[[Client], Awaitable[Any]], sure: float) -> Any:
        gelecek: concurrent.futures.Future = concurrent.futures.Future()
        self._dongu.call_soon_threadsafe(self._kuyruk.put_nowait, (islem, gelecek))
        return gelecek.result(timeout=sure)

    @property
    def adlar(self) -> list[str]:
        return list(self._tanimlar)

    def tanimlar(self, adlar: list[str] | None = None) -> list[dict[str, Any]]:
        return [self._tanimlar[ad] for ad in (adlar or self.adlar)]

    def cagir(self, ad: str, parametreler: dict[str, Any] | None) -> dict[str, Any]:
        try:
            sonuc = self._gonder(lambda istemci: istemci.call_tool(ad, parametreler or {}), CAGRI_SURESI)
            metin = next((p.text for p in sonuc.content if getattr(p, "type", None) == "text"), None)
            if metin is None:
                raise ValueError("sunucu metin icerigi dondurmedi")
            return json.loads(metin)
        except Exception as hata:
            return {"arac": ad, "hata": True, "kategori": "dis_servis", "ayrinti": {},
                    "mesaj": f"MCP arac cagrisi basarisiz oldu: {hata}"}

    def kapat(self) -> None:
        if self._is_parcacigi.is_alive() and self._kuyruk is not None:
            self._dongu.call_soon_threadsafe(self._kuyruk.put_nowait, None)
            self._is_parcacigi.join(timeout=15)
