"""MCP sunucusu: 15 deterministik araci stdio uzerinden yayinlar.

Calistirma: uv run python scripts/mcp_sunucu.py
Sunucu yalnizca yerel sabit veriyle calisir; ag erisimi yoktur.
"""
from __future__ import annotations

import json

import anyio
from mcp import types
from mcp.server.lowlevel import Server
from mcp.server.stdio import stdio_server

from econllm.araclar.kutu import AracKutusu

SUNUCU_ADI = "econllm-bist-araclari"


def sunucu_olustur(kutu: AracKutusu | None = None) -> Server:
    kutu = kutu or AracKutusu()

    async def araclari_listele(_baglam, _parametreler) -> types.ListToolsResult:
        return types.ListToolsResult(tools=[
            types.Tool(name=t["function"]["name"], description=t["function"]["description"], input_schema=t["function"]["parameters"])
            for t in kutu.tanimlar()
        ])

    async def araci_cagir(_baglam, parametreler: types.CallToolRequestParams) -> types.CallToolResult:
        # AracKutusu hatayi yutmaz: sinifi ve mesaji iceren bir sozluk dondurur; MCP'ye is_error ile iletilir.
        cikti = kutu.cagir(parametreler.name, dict(parametreler.arguments or {}))
        return types.CallToolResult(content=[types.TextContent(type="text", text=json.dumps(cikti, ensure_ascii=False))],
                                    is_error=bool(cikti.get("hata")))

    return Server(SUNUCU_ADI, version="1.0.0", title="BIST 100 egitim amacli analiz araclari",
                  on_list_tools=araclari_listele, on_call_tool=araci_cagir)


async def _calistir() -> None:
    sunucu = sunucu_olustur()
    async with stdio_server() as (okuma, yazma):
        await sunucu.run(okuma, yazma, sunucu.create_initialization_options())


def main() -> None:
    anyio.run(_calistir)
