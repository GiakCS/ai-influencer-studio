"""Test del server MCP: i tool sono registrati e rispondono via protocollo."""

import asyncio

import reel_server

ATTESI = {"stato_configurazione", "elenca_voci", "crea_voce", "cerca_media", "elenca_media_locali",
          "assembla_reel", "crea_reel", "info_video", "anima_foto_parlante", "crea_reel_storyboard"}


def test_tool_registrati_con_descrizione():
    tools = asyncio.run(reel_server.mcp.list_tools())
    assert {t.name for t in tools} == ATTESI
    assert all(t.description for t in tools)


def test_errore_leggibile_arriva_a_claude(monkeypatch, tmp_path):
    monkeypatch.setenv("REEL_MEDIA_DIR", str(tmp_path / "manca"))
    monkeypatch.setenv("REEL_OUTPUT_DIR", str(tmp_path / "out"))
    try:
        risultato = asyncio.run(reel_server.mcp.call_tool("elenca_media_locali", {}))
        testo = str(risultato)
    except Exception as exc:  # alcune versioni di mcp sollevano invece di restituire isError
        testo = str(exc)
    assert "non esiste" in testo
