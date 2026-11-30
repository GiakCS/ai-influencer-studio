"""Montaggio "a sceneggiatura": una lista di scene con durata e testo, più schermata finale.

È il formato dei Reel narrativi brevi (8-12 s), per esempio:

    1. primo piano di Camilla che parla      (clip animata, 3 s)
    2. Camilla con un caffè                  (2 s, testo "Some people collect things.")
    3. dettaglio di un bouquet               (2 s)
    4. Camilla sorridente alla finestra      (2 s, testo "I collect beautiful little moments.")
    5. schermata finale con il nome          (2 s)

A differenza di assembla_reel (dove la voce decide la durata e le scene si dividono il
tempo in parti uguali), qui ogni scena ha la sua durata e il suo testo. La voce, se c'è,
parte dall'inizio della scena indicata (di solito il primo piano parlato).
"""

from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path

from .config import ALTEZZA, FPS, LARGHEZZA, Config
from .errori import ReelError
from .media import tipo_da_estensione
from .montaggio import ENCODER_SEGMENTI, concatena, durata, esegui, segmento_foto
from .sottotitoli import _colore_ass, _tempo_ass

@dataclass
class Scena:
    media: Path | None  # None = schermata finale
    secondi: float | None = None  # None per un video = usa la sua durata
    testo: str = ""
    effetto: str = "zoom_in"  # solo per le foto
    inizio_clip: float = 0.0  # da che secondo del video partire


@dataclass
class SchermataFinale:
    titolo: str = "Camilla"
    sottotitolo: str = ""
    secondi: float = 2.0
    colore_sfondo: str = "#F4ECE1"  # crema caldo
    colore_testo: str = "#5B4636"  # marrone morbido


@dataclass
class EsitoStoryboard:
    video: Path
    durata: float
    scene: list[dict] = field(default_factory=list)


def _segmento_video_con_audio_muto(video: Path, inizio: float, secondi: float | None, dest: Path,
                                   cfg: Config) -> float:
    """Taglia un video in 9:16 senza audio (l'audio del Reel si gestisce a parte).
    Restituisce la durata effettiva del segmento."""
    if secondi is None:
        secondi = max(durata(video, cfg) - inizio, 0.1)
    filtro = (f"scale={LARGHEZZA}:{ALTEZZA}:force_original_aspect_ratio=increase,"
              f"crop={LARGHEZZA}:{ALTEZZA},fps={FPS},setsar=1,format=yuv420p")
    esegui([cfg.ffmpeg, "-y", "-v", "error", "-ss", f"{inizio:.3f}", "-stream_loop", "-1", "-i", str(video),
            "-t", f"{secondi:.3f}", "-vf", filtro, *ENCODER_SEGMENTI, str(dest)])
    return secondi


def _segmento_finale(fine: SchermataFinale, dest: Path, cfg: Config) -> float:
    """Sfondo a tinta unita con il nome al centro, che compare in dissolvenza."""
    ass = dest.with_suffix(".ass")
    col = _colore_ass(fine.colore_testo)
    # \\fad = dissolvenza in entrata (ms); \\pos = posizione esatta in pixel.
    righe = [
        f"Dialogue: 0,{_tempo_ass(0)},{_tempo_ass(fine.secondi)},Titolo,,0,0,0,,"
        f"{{\\fad(400,0)\\pos(540,{900 if fine.sottotitolo else 960})}}{fine.titolo}",
    ]
    if fine.sottotitolo:
        righe.append(f"Dialogue: 0,{_tempo_ass(0.3)},{_tempo_ass(fine.secondi)},Sotto,,0,0,0,,"
                     f"{{\\fad(400,0)\\pos(540,1080)}}{fine.sottotitolo}")
    ass.write_text(f"""[Script Info]
ScriptType: v4.00+
PlayResX: {LARGHEZZA}
PlayResY: {ALTEZZA}
ScaledBorderAndShadow: yes

[V4+ Styles]
Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, Bold, Italic, Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, Alignment, MarginL, MarginR, MarginV, Encoding
Style: Titolo,Georgia,170,{col},&H000000FF,&H00000000,&H00000000,0,1,0,0,100,100,6,0,1,0,0,5,60,60,0,1
Style: Sotto,Georgia,54,{col},&H000000FF,&H00000000,&H00000000,0,0,0,0,100,100,4,0,1,0,0,5,60,60,0,1

[Events]
Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text
""" + "\n".join(righe) + "\n", encoding="utf-8")
    colore = fine.colore_sfondo.lstrip("#")
    esegui([cfg.ffmpeg, "-y", "-v", "error", "-f", "lavfi",
            "-i", f"color=c=0x{colore}:s={LARGHEZZA}x{ALTEZZA}:r={FPS}:d={fine.secondi:.3f}",
            "-vf", f"ass={ass.name},format=yuv420p", *ENCODER_SEGMENTI, dest.name], cwd=dest.parent)
    return fine.secondi


def _ass_testi(scene_tempi: list[tuple[float, float, str]], percorso: Path, posizione: str = "alto") -> Path:
    """Testo sul video, scena per scena: elegante, corsivo, con ombra morbida."""
    allineamento, margine = (8, 330) if posizione == "alto" else (2, 460)
    righe = [
        f"Dialogue: 0,{_tempo_ass(a)},{_tempo_ass(b)},Testo,,0,0,0,,{{\\fad(250,200)}}{t}"
        for a, b, t in scene_tempi if t
    ]
    percorso.write_text(f"""[Script Info]
ScriptType: v4.00+
PlayResX: {LARGHEZZA}
PlayResY: {ALTEZZA}
WrapStyle: 0
ScaledBorderAndShadow: yes

[V4+ Styles]
Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, Bold, Italic, Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, Alignment, MarginL, MarginR, MarginV, Encoding
Style: Testo,Georgia,68,&H00F2F8FF,&H000000FF,&H50000000,&H78000000,0,1,0,0,100,100,1,0,1,2,4,{allineamento},90,90,{margine},1

[Events]
Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text
""" + "\n".join(righe) + "\n", encoding="utf-8")
    return percorso


def monta_storyboard(
    scene: list[Scena],
    output: Path,
    cfg: Config,
    finale: SchermataFinale | None = None,
    voce: Path | None = None,
    voce_dalla_scena: int = 0,
    musica: Path | None = None,
    volume_musica: float = 0.15,
    posizione_testo: str = "alto",
    firma: str = "",
) -> EsitoStoryboard:
    if not scene:
        raise ReelError("Serve almeno una scena.")
    for s in scene:
        if s.media is not None and not s.media.is_file():
            raise ReelError(f"File non trovato: {s.media}")
    lavoro = cfg.cartella_lavoro / f"sb_{output.stem}"
    lavoro.mkdir(parents=True, exist_ok=True)

    segmenti: list[Path] = []
    tempi: list[tuple[float, float, str]] = []
    resoconto = []
    t = 0.0
    for i, s in enumerate(scene):
        dest = lavoro / f"scena_{i:02d}.mp4"
        if tipo_da_estensione(s.media) == "foto":
            secondi = s.secondi or 2.0
            segmento_foto(s.media, secondi, dest, s.effetto, cfg)
        else:
            secondi = _segmento_video_con_audio_muto(s.media, s.inizio_clip, s.secondi, dest, cfg)
        # Misuriamo la durata reale (arrotondata ai fotogrammi) per allineare i testi.
        secondi = durata(dest, cfg)
        segmenti.append(dest)
        tempi.append((t, t + secondi, s.testo))
        resoconto.append({"scena": i + 1, "media": s.media.name, "da_s": round(t, 2), "a_s": round(t + secondi, 2),
                          "testo": s.testo})
        t += secondi
    if finale:
        dest = lavoro / f"scena_{len(scene):02d}_finale.mp4"
        secondi = _segmento_finale(finale, dest, cfg)
        segmenti.append(dest)
        resoconto.append({"scena": len(scene) + 1, "media": "schermata finale", "da_s": round(t, 2),
                          "a_s": round(t + secondi, 2), "testo": finale.titolo})
        t += secondi
    totale = t
    sequenza = concatena(segmenti, lavoro / "sequenza.mp4", cfg)

    filtro_v = "[0:v]"
    passi = []
    if any(x[2] for x in tempi):
        _ass_testi(tempi, lavoro / "testi.ass", posizione_testo)
        passi.append("ass=testi.ass")
    if firma.strip():
        from .sottotitoli import scrivi_firma_ass
        fine_firma = tempi[-1][1] if finale else totale  # la firma non copre la schermata finale
        scrivi_firma_ass(firma.strip(), fine_firma, lavoro / "firma.ass")
        passi.append("ass=firma.ass")
    passi.append(f"fade=t=in:st=0:d=0.25,fade=t=out:st={max(totale - 0.35, 0):.3f}:d=0.35")
    filtro_v += ",".join(passi) + "[v]"

    ingressi = [cfg.ffmpeg, "-y", "-v", "error", "-i", sequenza.name]
    parti_audio = []
    if voce:
        ritardo_ms = int(tempi[voce_dalla_scena][0] * 1000) if voce_dalla_scena < len(tempi) else 0
        ingressi += ["-i", str(voce.resolve())]
        parti_audio.append(f"[1:a]adelay={ritardo_ms}:all=1,apad[voce]")
    if musica:
        idx = 2 if voce else 1
        ingressi += ["-stream_loop", "-1", "-i", str(musica.resolve())]
        parti_audio.append(f"[{idx}:a]volume={volume_musica:.3f},afade=t=in:d=0.5[mus]")
    if voce and musica:
        parti_audio.append("[voce][mus]amix=inputs=2:duration=longest:normalize=0[mix]")
        sorgente = "[mix]"
    elif voce:
        sorgente = "[voce]"
    elif musica:
        sorgente = "[mus]"
    else:
        ingressi += ["-f", "lavfi", "-i", "anullsrc=r=48000:cl=stereo"]
        sorgente = "[1:a]"
    parti_audio.append(f"{sorgente}atrim=0:{totale:.3f},afade=t=out:st={max(totale - 0.4, 0):.3f}:d=0.4[a]")

    output.parent.mkdir(parents=True, exist_ok=True)
    esegui([*ingressi, "-filter_complex", filtro_v + ";" + ";".join(parti_audio),
            "-map", "[v]", "-map", "[a]", "-t", f"{totale:.3f}",
            "-c:v", "libx264", "-preset", "medium", "-crf", "19", "-pix_fmt", "yuv420p", "-r", str(FPS),
            "-c:a", "aac", "-b:a", "192k", "-ar", "48000", "-movflags", "+faststart", str(output.resolve())],
           cwd=lavoro)
    return EsitoStoryboard(output, round(totale, 2), resoconto)
