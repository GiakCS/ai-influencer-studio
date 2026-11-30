"""Foto parlante: anima il volto di Camilla da una foto + audio con SadTalker (gratis, locale).

SadTalker (https://github.com/OpenTalker/SadTalker, licenza Apache 2.0) stima dalla voce
i movimenti di labbra, testa e palpebre e li applica alla foto. Ha dipendenze pesanti
(PyTorch, ~3,5 GB di modelli), quindi NON è installato dentro il server MCP: vive in una
sua cartella con un suo ambiente Python, e il server lo lancia come processo esterno.

Variabili d'ambiente:
    SADTALKER_DIR      cartella di SadTalker (quella che contiene src/ e checkpoints/)
    SADTALKER_PYTHON   il python.exe dell'ambiente virtuale di SadTalker

Limiti onesti: si muovono volto, sguardo e labbra; corpo e mani restano fermi. Su un PC
senza scheda video NVIDIA servono alcuni minuti per pochi secondi di video.
"""

from __future__ import annotations

import os
import shutil
from pathlib import Path

from .config import Config
from .errori import ReelError
from .montaggio import esegui

# Script lanciato con il Python di SadTalker: usa la classe SadTalker del progetto.
_RUNNER = r'''
import os, sys, shutil, tempfile, glob
root, foto, audio, out, still, pre, enh = sys.argv[1:8]
sys.path.insert(0, root); os.chdir(root)
from src.gradio_demo import SadTalker
tmp = tempfile.mkdtemp()
f2 = os.path.join(tmp, os.path.basename(foto)); shutil.copy(foto, f2)
a2 = os.path.join(tmp, os.path.basename(audio)); shutil.copy(audio, a2)
p = SadTalker("checkpoints", "src/config").test(
    f2, a2, preprocess=pre, still_mode=(still == "1"), use_enhancer=(enh == "1"),
    batch_size=2, size=256, pose_style=0, exp_scale=1.0, result_dir=tmp)
shutil.copy(p, out)
print("OK", out)
'''


def configurazione_sadtalker() -> tuple[Path, str] | None:
    cartella = os.environ.get("SADTALKER_DIR")
    python = os.environ.get("SADTALKER_PYTHON")
    if not cartella or not python:
        return None
    return Path(cartella).expanduser(), python


def anima_foto(
    foto: Path,
    audio: Path,
    output: Path,
    cfg: Config,
    movimento_testa: bool = False,
    migliora_volto: bool = False,
) -> Path:
    """Genera un MP4 in cui la persona della foto pronuncia l'audio.

    movimento_testa=False (modalità "still") tiene la testa quasi ferma: con la foto
    intera (preprocess "full") evita che si vedano i bordi del volto incollato.
    migliora_volto usa GFPGAN (se installato) per un volto più nitido, ma è più lento.
    """
    conf = configurazione_sadtalker()
    if conf is None:
        raise ReelError(
            "SadTalker non è configurato. Installalo seguendo la sezione 'Camilla che parla' del "
            "README e imposta SADTALKER_DIR e SADTALKER_PYTHON nel blocco env del server."
        )
    cartella, python = conf
    if not (cartella / "src" / "gradio_demo.py").is_file():
        raise ReelError(f"In {cartella} non trovo src/gradio_demo.py: controlla SADTALKER_DIR.")
    for f in (foto, audio):
        if not f.is_file():
            raise ReelError(f"File non trovato: {f}")
    output.parent.mkdir(parents=True, exist_ok=True)
    runner = cfg.cartella_lavoro / "sadtalker_runner.py"
    runner.parent.mkdir(parents=True, exist_ok=True)
    runner.write_text(_RUNNER, encoding="utf-8")
    esegui([python, str(runner), str(cartella), str(foto.resolve()), str(audio.resolve()),
            str(output.resolve()), "0" if movimento_testa else "1", "full", "1" if migliora_volto else "0"])
    if not output.is_file():
        raise ReelError("SadTalker non ha prodotto il video (nessun volto riconosciuto nella foto?).")
    return output


def sadtalker_disponibile() -> str:
    conf = configurazione_sadtalker()
    if conf is None:
        return "non configurato (SADTALKER_DIR / SADTALKER_PYTHON)"
    cartella, python = conf
    ok_dir = (cartella / "src" / "gradio_demo.py").is_file()
    ok_py = Path(python).is_file() or shutil.which(python) is not None
    return "pronto" if ok_dir and ok_py else f"configurato ma incompleto (cartella ok: {ok_dir}, python ok: {ok_py})"
