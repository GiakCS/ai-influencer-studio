"""Test di integrazione: avvia davvero `python reel_server.py` come farebbe Claude Desktop
e dialoga con lui via stdio usando il client ufficiale dell'SDK MCP."""

import asyncio
import sys
from pathlib import Path

from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client

SERVER = Path(__file__).resolve().parents[1] / "reel_server.py"


async def _sessione(tmp_path):
    params = StdioServerParameters(
        command=sys.executable, args=[str(SERVER)],
        env={"REEL_OUTPUT_DIR": str(tmp_path), "PATH": __import__("os").environ.get("PATH", "")},
    )
    async with stdio_client(params) as (lettura, scrittura):
        async with ClientSession(lettura, scrittura) as sessione:
            await sessione.initialize()
            tools = await sessione.list_tools()
            stato = await sessione.call_tool("stato_configurazione", {})
            return [t.name for t in tools.tools], stato


def test_server_risponde_via_stdio(tmp_path):
    nomi, stato = asyncio.run(_sessione(tmp_path))
    assert "crea_reel" in nomi
    assert not getattr(stato, "is_error", getattr(stato, "isError", False))
    assert str(tmp_path) in str(stato.content[0].text)
