"""Test del flusso completo con edge-tts simulato (niente rete) e FFmpeg reale."""

import asyncio

import pytest

from conftest import richiede_ffmpeg
from reel import pipeline
from reel.errori import ReelError


def test_nome_progetto_sicuro():
    assert pipeline.nome_progetto("Camilla: serra/rose!") == "Camilla_serra_rose"
    assert pipeline.nome_progetto("").startswith("reel_")


@richiede_ffmpeg
def test_crea_voce_produce_audio_e_sottotitoli(cfg, edge_tts_finto):
    r = asyncio.run(pipeline.crea_voce(cfg, "She will always stop for flowers.", "prova",
                                       "en-US-AvaMultilingualNeural", "+10%"))
    assert edge_tts_finto[0]["rate"] == "+10%" and edge_tts_finto[0]["boundary"] == "WordBoundary"
    assert r["blocchi_sottotitoli"] == 2  # "She will always" / "stop for flowers"
    assert r["tempi_parole"].startswith("sincronizzati")
    assert (cfg.cartella_output / "prova.srt").is_file()


@richiede_ffmpeg
def test_crea_reel_con_foto_locali(cfg, edge_tts_finto, media_finti):
    for chiave in ("foto_orizzontale", "foto_verticale"):
        (cfg.cartella_media_locali / media_finti[chiave].name).write_bytes(media_finti[chiave].read_bytes())
    r = asyncio.run(pipeline.crea_reel(cfg, "Ordinary days deserve beautiful moments.",
                                       parole_chiave="serra casa", sorgente="locale", tipo_media="foto",
                                       nome="demo", firma=""))
    assert r["reel"].endswith("demo.mp4") and r["media_usati"] == 2
    assert abs(r["durata_s"] - 4.4) < 0.15


def test_crea_reel_senza_media_ne_parole_chiave(cfg):
    with pytest.raises(ReelError, match="parole_chiave"):
        asyncio.run(pipeline.crea_reel(cfg, "testo"))


def test_sorgente_sconosciuta(cfg):
    with pytest.raises(ReelError, match="sorgente"):
        pipeline.cerca_media(cfg, "x", "youtube")


@richiede_ffmpeg
def test_stato_configurazione(cfg):
    s = pipeline.stato(cfg)
    assert s["ffmpeg"].startswith("ffmpeg version")
    assert s["pexels"] == "manca PEXELS_API_KEY"
