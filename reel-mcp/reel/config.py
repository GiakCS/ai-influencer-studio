"""Configurazione del server Reel, letta dalle variabili d'ambiente.

Le variabili si impostano nel blocco "env" della configurazione di Claude Desktop
(vedi README) oppure nel terminale prima di avviare il server. Nessuna è obbligatoria:
senza chiavi Pexels/Pixabay il server lavora solo con le foto e i video locali.
"""

from __future__ import annotations

import os
import shutil
from dataclasses import dataclass
from pathlib import Path

# Formato Reel: verticale 9:16, 1080x1920, 30 fotogrammi al secondo.
LARGHEZZA = 1080
ALTEZZA = 1920
FPS = 30

# Voce di default. La strategia di Camilla è internazionale (contenuti in inglese):
# Ava Multilingual è una voce femminile calda che pronuncia bene anche nomi italiani.
# Si cambia con la variabile REEL_VOCE (es. "it-IT-ElsaNeural" per i contenuti in italiano).
VOCE_DEFAULT = os.environ.get("REEL_VOCE") or "en-US-AvaMultilingualNeural"

# Firma fissa sul video, es. "@camilla · AI character": la strategia prevede di dichiarare
# sempre che Camilla è un personaggio virtuale. Vuota = nessuna firma.
FIRMA_DEFAULT = os.environ.get("REEL_FIRMA", "")


@dataclass(frozen=True)
class Config:
    cartella_output: Path
    cartella_media_locali: Path | None
    pexels_api_key: str | None
    pixabay_api_key: str | None
    ffmpeg: str
    ffprobe: str

    @property
    def cartella_lavoro(self) -> Path:
        """Cartella per i file intermedi (audio, clip scaricate, segmenti)."""
        return self.cartella_output / "_lavoro"


def _percorso_opzionale(valore: str | None) -> Path | None:
    if not valore:
        return None
    return Path(valore).expanduser()


def carica_config() -> Config:
    """Legge le variabili d'ambiente. Si richiama a ogni tool, così una modifica
    alla configurazione vale al prossimo riavvio del server senza altro codice."""
    output = Path(os.environ.get("REEL_OUTPUT_DIR", "~/ReelCamilla")).expanduser()
    return Config(
        cartella_output=output,
        cartella_media_locali=_percorso_opzionale(os.environ.get("REEL_MEDIA_DIR")),
        pexels_api_key=os.environ.get("PEXELS_API_KEY") or None,
        pixabay_api_key=os.environ.get("PIXABAY_API_KEY") or None,
        ffmpeg=os.environ.get("FFMPEG_PATH") or shutil.which("ffmpeg") or "ffmpeg",
        ffprobe=os.environ.get("FFPROBE_PATH") or shutil.which("ffprobe") or "ffprobe",
    )
