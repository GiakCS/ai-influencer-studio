"""Fixture condivise dai test.

- `cfg`: una Config che scrive in una cartella temporanea (tmp_path), così i test
  non toccano mai ~/ReelCamilla.
- `media_finti`: foto e video generati al volo con FFmpeg (niente file nel repo).
- `edge_tts_finto`: sostituisce edge-tts con un modulo finto che restituisce un MP3
  generato localmente e i tempi delle parole: i test non usano la rete.
"""

from __future__ import annotations

import shutil
import subprocess
import sys
import types
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from reel.config import Config  # noqa: E402

FFMPEG = shutil.which("ffmpeg")
FFPROBE = shutil.which("ffprobe")
richiede_ffmpeg = pytest.mark.skipif(not (FFMPEG and FFPROBE), reason="FFmpeg non installato")


def ff(*args: str) -> None:
    subprocess.run([FFMPEG, "-y", "-v", "error", *args], check=True)


@pytest.fixture
def cfg(tmp_path: Path) -> Config:
    media = tmp_path / "media_locali"
    media.mkdir()
    return Config(
        cartella_output=tmp_path / "output",
        cartella_media_locali=media,
        pexels_api_key=None,
        pixabay_api_key=None,
        ffmpeg=FFMPEG or "ffmpeg",
        ffprobe=FFPROBE or "ffprobe",
    )


@pytest.fixture
def media_finti(tmp_path: Path) -> dict[str, Path]:
    """Una foto orizzontale, una verticale, un video orizzontale corto (2 s) e un audio di 4 s."""
    d = tmp_path / "fixture"
    d.mkdir()
    out = {
        "foto_orizzontale": d / "serra_orizzontale.jpg",
        "foto_verticale": d / "casa_verticale.png",
        "video": d / "clip.mp4",
        "audio": d / "voce.mp3",
        "musica": d / "musica.mp3",
    }
    ff("-f", "lavfi", "-i", "testsrc2=size=1600x900", "-frames:v", "1", str(out["foto_orizzontale"]))
    ff("-f", "lavfi", "-i", "color=c=green:size=720x1280", "-frames:v", "1", str(out["foto_verticale"]))
    ff("-f", "lavfi", "-i", "testsrc2=size=1280x720:rate=25", "-t", "2", "-pix_fmt", "yuv420p", str(out["video"]))
    ff("-f", "lavfi", "-i", "sine=frequency=440:duration=4", str(out["audio"]))
    ff("-f", "lavfi", "-i", "sine=frequency=220:duration=1.5", str(out["musica"]))
    return out


@pytest.fixture
def edge_tts_finto(monkeypatch, media_finti):
    """Finto edge-tts: 'pronuncia' ogni parola in 0,4 s e restituisce l'MP3 di prova."""
    chiamate: list[dict] = []

    class Communicate:
        def __init__(self, testo, voce, **kwargs):
            chiamate.append({"testo": testo, "voce": voce, **kwargs})
            self.testo = testo

        async def stream(self):
            yield {"type": "audio", "data": media_finti["audio"].read_bytes()}
            for i, parola in enumerate(self.testo.replace(".", "").split()):
                yield {"type": "WordBoundary", "offset": int(i * 0.4 * 1e7),
                       "duration": int(0.35 * 1e7), "text": parola}

    modulo = types.SimpleNamespace(Communicate=Communicate)
    monkeypatch.setitem(sys.modules, "edge_tts", modulo)
    return chiamate
