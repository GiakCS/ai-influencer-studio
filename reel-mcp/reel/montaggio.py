"""Montaggio del Reel con FFmpeg.

Il montaggio avviene in tre passaggi, ognuno un comando FFmpeg separato:

1. SEGMENTI: ogni foto o video diventa una clip 1080x1920, 30 fps, senza audio,
   lunga esattamente quanto serve. Le foto ricevono un lento zoom (effetto "Ken Burns")
   perché un'immagine ferma su un Reel sembra un errore.
2. CONCATENAZIONE: le clip, tutte con lo stesso formato, si uniscono senza ricodifica.
3. FINALE: alla sequenza si aggiungono la voce, l'eventuale musica di sottofondo a
   volume basso e i sottotitoli "bruciati" nell'immagine.

Rispetto allo schema iniziale (un solo video in loop + audio):
- la durata la decide l'audio (misurata con ffprobe), non "-shortest";
- si possono usare più clip e foto, distribuite sulla durata;
- i sottotitoli sono sincronizzati parola per parola;
- gli errori di FFmpeg tornano a Claude con le ultime righe del log, leggibili.
"""

from __future__ import annotations

import json
import subprocess
from dataclasses import dataclass
from pathlib import Path

from .config import ALTEZZA, FPS, LARGHEZZA, Config
from .errori import ReelError
from .media import tipo_da_estensione
from .sottotitoli import scrivi_firma_ass

DURATA_MINIMA_SEGMENTO = 1.5  # secondi: sotto questa soglia il cambio di scena è troppo frenetico
CODA = 0.4  # secondi di immagine dopo la fine della voce, prima che il video finisca

# Filtro "cover": riempie il 9:16 tagliando i bordi in eccesso, senza bande nere.
COVER = f"scale={LARGHEZZA}:{ALTEZZA}:force_original_aspect_ratio=increase,crop={LARGHEZZA}:{ALTEZZA}"


@dataclass(frozen=True)
class EsitoMontaggio:
    video: Path
    durata: float
    segmenti: int


def esegui(comando: list[str], cwd: Path | None = None) -> subprocess.CompletedProcess:
    """Lancia FFmpeg/ffprobe. Se fallisce, solleva ReelError con la coda del log."""
    try:
        risultato = subprocess.run(
            comando, cwd=cwd, capture_output=True, text=True, encoding="utf-8", errors="replace"
        )
    except FileNotFoundError as exc:
        raise ReelError(
            f"Programma non trovato: {comando[0]}. Installa FFmpeg (Windows: winget install ffmpeg) "
            "e riavvia Claude, oppure imposta FFMPEG_PATH e FFPROBE_PATH."
        ) from exc
    if risultato.returncode != 0:
        coda = "\n".join(risultato.stderr.strip().splitlines()[-12:])
        raise ReelError(f"{Path(comando[0]).name} è terminato con errore {risultato.returncode}:\n{coda}")
    return risultato


def durata(percorso: Path, cfg: Config) -> float:
    """Durata di un file audio/video in secondi, letta con ffprobe."""
    if not percorso.is_file():
        raise ReelError(f"File non trovato: {percorso}")
    r = esegui([cfg.ffprobe, "-v", "error", "-show_entries", "format=duration", "-of", "json", str(percorso)])
    try:
        return float(json.loads(r.stdout)["format"]["duration"])
    except (KeyError, ValueError, json.JSONDecodeError) as exc:
        raise ReelError(f"Impossibile leggere la durata di {percorso.name}.") from exc


def info(percorso: Path, cfg: Config) -> dict:
    """Larghezza, altezza, durata, fps e codec: utile per controllare il Reel finale."""
    r = esegui(
        [cfg.ffprobe, "-v", "error", "-show_entries",
         "stream=codec_type,codec_name,width,height,r_frame_rate:format=duration,size",
         "-of", "json", str(percorso)]
    )
    dati = json.loads(r.stdout)
    out: dict = {
        "file": str(percorso),
        "durata_s": round(float(dati.get("format", {}).get("duration", 0)), 2),
        "dimensione_mb": round(int(dati.get("format", {}).get("size", 0)) / 1_048_576, 2),
    }
    for s in dati.get("streams", []):
        if s.get("codec_type") == "video" and "video" not in out:
            out["video"] = {"codec": s.get("codec_name"), "larghezza": s.get("width"),
                            "altezza": s.get("height"), "fps": s.get("r_frame_rate")}
        elif s.get("codec_type") == "audio" and "audio" not in out:
            out["audio"] = {"codec": s.get("codec_name")}
    return out


# ------------------------------------------------------------------ 1. segmenti

ENCODER_SEGMENTI = ["-c:v", "libx264", "-preset", "veryfast", "-crf", "18", "-pix_fmt", "yuv420p", "-an"]


def segmento_foto(foto: Path, secondi: float, dest: Path, effetto: str, cfg: Config) -> Path:
    """Foto -> clip con zoom lento.

    zoompan genera `d` fotogrammi da una sola immagine. Lavoriamo a risoluzione doppia
    (2160x3840) e poi riduciamo: senza questo trucco lo zoom "trema" perché zoompan
    arrotonda la posizione al pixel intero.
    """
    fotogrammi = max(1, round(secondi * FPS))
    ingrandimento = 0.10  # +10% di zoom nell'arco del segmento
    if effetto == "zoom_out":
        z = f"{1 + ingrandimento}-{ingrandimento}*on/{fotogrammi}"
    elif effetto == "nessuno":
        z = "1"
    else:  # zoom_in
        z = f"1+{ingrandimento}*on/{fotogrammi}"
    filtro = (
        f"scale={LARGHEZZA * 2}:{ALTEZZA * 2}:force_original_aspect_ratio=increase,"
        f"crop={LARGHEZZA * 2}:{ALTEZZA * 2},"
        f"zoompan=z='{z}':x='iw/2-(iw/zoom/2)':y='ih/2-(ih/zoom/2)':d={fotogrammi}"
        f":s={LARGHEZZA}x{ALTEZZA}:fps={FPS},setsar=1,format=yuv420p"
    )
    esegui([cfg.ffmpeg, "-y", "-v", "error", "-i", str(foto), "-vf", filtro,
            "-frames:v", str(fotogrammi), *ENCODER_SEGMENTI, str(dest)])
    return dest


def segmento_video(video: Path, secondi: float, dest: Path, cfg: Config) -> Path:
    """Video -> clip 9:16 della durata richiesta. Se il video è più corto, va in loop."""
    esegui([cfg.ffmpeg, "-y", "-v", "error", "-stream_loop", "-1", "-i", str(video),
            "-t", f"{secondi:.3f}", "-vf", f"{COVER},fps={FPS},setsar=1,format=yuv420p",
            *ENCODER_SEGMENTI, str(dest)])
    return dest


def ripartisci(durata_totale: float, n_media: int) -> list[float]:
    """Divide la durata in parti uguali, usando al massimo i media che ci stanno
    rispettando la durata minima per segmento."""
    if n_media <= 0:
        raise ReelError("Serve almeno una foto o un video per il montaggio.")
    n = max(1, min(n_media, int(durata_totale // DURATA_MINIMA_SEGMENTO)))
    return [durata_totale / n] * n


# ------------------------------------------------------- 2. concatenazione


def concatena(segmenti: list[Path], dest: Path, cfg: Config) -> Path:
    """Unisce le clip con il "concat demuxer": nessuna ricodifica, quindi è istantaneo.
    Funziona perché tutti i segmenti hanno identici codec, risoluzione e fps."""
    lista = dest.with_suffix(".txt")
    # Percorsi relativi e cwd sulla cartella dei segmenti: evita i problemi di escape
    # con i percorsi Windows (C:\...) dentro il file di lista.
    lista.write_text("".join(f"file '{s.name}'\n" for s in segmenti), encoding="utf-8")
    esegui([cfg.ffmpeg, "-y", "-v", "error", "-f", "concat", "-safe", "0", "-i", lista.name,
            "-c", "copy", dest.name], cwd=dest.parent)
    return dest


# ------------------------------------------------------------------ 3. finale


def assembla(
    media: list[Path],
    audio: Path,
    output: Path,
    cfg: Config,
    sottotitoli_ass: Path | None = None,
    musica: Path | None = None,
    volume_musica: float = 0.12,
    effetto_foto: str = "auto",
    firma: str = "",
) -> EsitoMontaggio:
    """Monta il Reel completo. La durata è quella della voce più una breve coda."""
    for m in [*media, audio, *( [musica] if musica else [] )]:
        if not m.is_file():
            raise ReelError(f"File non trovato: {m}")
    durata_audio = durata(audio, cfg)
    totale = durata_audio + CODA
    parti = ripartisci(totale, len(media))

    lavoro = cfg.cartella_lavoro / f"seg_{output.stem}"
    lavoro.mkdir(parents=True, exist_ok=True)
    segmenti = []
    for i, (m, secondi) in enumerate(zip(media, parti)):
        dest = lavoro / f"seg_{i:03d}.mp4"
        if tipo_da_estensione(m) == "foto":
            effetto = effetto_foto
            if effetto == "auto":  # alterna zoom avanti e indietro: più dinamico
                effetto = "zoom_in" if i % 2 == 0 else "zoom_out"
            segmento_foto(m, secondi, dest, effetto, cfg)
        else:
            segmento_video(m, secondi, dest, cfg)
        segmenti.append(dest)
    sequenza = concatena(segmenti, lavoro / "sequenza.mp4", cfg)

    # --- filtro video: sottotitoli + dissolvenza in nero finale
    filtro_v = f"[0:v]fade=t=out:st={max(totale - 0.4, 0):.3f}:d=0.4"
    # Il filtro "ass" vuole un percorso dentro una stringa di filtro, dove ':' e '\'
    # sono caratteri speciali: su Windows "C:\..." si rompe. Soluzione robusta:
    # copiamo i file .ass nella cartella di lavoro, lanciamo FFmpeg da lì e passiamo
    # solo nomi semplici, senza percorso.
    cwd = lavoro
    if sottotitoli_ass:
        if not sottotitoli_ass.is_file():
            raise ReelError(f"File sottotitoli non trovato: {sottotitoli_ass}")
        (lavoro / "sub.ass").write_bytes(sottotitoli_ass.read_bytes())
        filtro_v += ",ass=sub.ass"
    if firma.strip():
        scrivi_firma_ass(firma.strip(), totale, lavoro / "firma.ass")
        filtro_v += ",ass=firma.ass"
    filtro_v += "[v]"

    # --- filtro audio: voce (+ musica bassa) allungata fino alla fine del video
    ingressi = [cfg.ffmpeg, "-y", "-v", "error", "-i", str(sequenza.resolve()), "-i", str(audio.resolve())]
    if musica:
        ingressi += ["-stream_loop", "-1", "-i", str(musica.resolve())]
        filtro_a = (
            f"[2:a]volume={volume_musica:.3f}[m];"
            "[1:a][m]amix=inputs=2:duration=first:dropout_transition=0:normalize=0,"
        )
    else:
        filtro_a = "[1:a]"
    filtro_a += f"apad,atrim=0:{totale:.3f},afade=t=out:st={max(totale - 0.4, 0):.3f}:d=0.4[a]"

    output.parent.mkdir(parents=True, exist_ok=True)
    esegui(
        [*ingressi,
         "-filter_complex", f"{filtro_v};{filtro_a}",
         "-map", "[v]", "-map", "[a]",
         "-t", f"{totale:.3f}",
         # Specifiche consigliate per Reel Instagram/Threads: H.264 + AAC, 30 fps,
         # yuv420p (compatibile con tutti i telefoni), faststart (parte subito in streaming).
         "-c:v", "libx264", "-preset", "medium", "-crf", "20", "-pix_fmt", "yuv420p", "-r", str(FPS),
         "-c:a", "aac", "-b:a", "192k", "-ar", "48000",
         "-movflags", "+faststart",
         str(output.resolve())],
        cwd=cwd,
    )
    return EsitoMontaggio(output, round(totale, 2), len(segmenti))
