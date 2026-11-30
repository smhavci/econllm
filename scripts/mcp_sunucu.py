"""MCP arac sunucusunu stdio uzerinden baslatir. Kullanim: uv run python scripts/mcp_sunucu.py"""
import _ortam  # noqa: F401
from econllm.mcp_sunucu.sunucu import main

if __name__ == "__main__":
    main()
