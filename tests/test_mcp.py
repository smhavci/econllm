"""MCP sunucusu: araclar protokol uzerinden listelenir ve dogrudan cagriyla ayni sonucu verir."""
from __future__ import annotations

import pytest

from econllm.araclar.kutu import AracKutusu
from econllm.mcp_sunucu.istemci import McpAracKutusu


@pytest.fixture(scope="module")
def mcp_kutu():
    kutu = McpAracKutusu()
    yield kutu
    kutu.kapat()


def test_mcp_onbes_araci_listeler(mcp_kutu):
    assert set(mcp_kutu.adlar) == set(AracKutusu().adlar) and len(mcp_kutu.adlar) == 15
    assert mcp_kutu.tanimlar(["run_backtest"])[0]["function"]["parameters"]["required"] == ["strategy"]


def test_mcp_cagrisi_dogrudan_cagriyla_ayni(mcp_kutu):
    parametreler = {"tickers": ["BIMAS", "MGROS", "MAVI"], "horizon": 20, "end": "2026-09-10"}
    assert mcp_kutu.cagir("rank_sector_relative_strength", parametreler) == AracKutusu().cagir("rank_sector_relative_strength", parametreler)


def test_mcp_hatayi_sinifiyla_iletir(mcp_kutu):
    sonuc = mcp_kutu.cagir("get_stock_history", {"ticker": "THYAO", "end": "2027-01-01"})
    assert sonuc["hata"] and sonuc["kategori"] == "kesim_tarihi"
