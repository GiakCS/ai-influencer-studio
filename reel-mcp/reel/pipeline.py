"""Le operazioni di alto livello che il server MCP espone come tool.

Il server (reel_server.py) è solo un sottile strato che traduce le chiamate di Claude
in chiamate a queste funzioni: così la logica si testa senza avviare un server MCP.
"""

from __future__ import annotations

import re
from datetime import datetime
from pathlib import Path

from . import media as media_mod
from . import montaggio, sottotitoli, voce
from .config import FIRMA_DEFAULT, VOCE_DEFAULT, Config
from .errori import ReelError


def nome_progetto(nome: str | None) -> str:
    """Nome file sicuro; se manca, usa data e ora (es. reel_20261130_2105)."""
    pulito = re.sub(r"[^a-zA-Z0-9_-]+", "_", nome or "").strip("_")[:50]
    return pulito or datetime.now().strftime("reel_%Y%m%d_%H%M%S")


def _stile(stile: dict | None) -> dict:
    stile = stile or {}
    return {
        "font": str(stile.get("font", "Georgia")),
        "dimensione": int(stile.get("dimensione", 74)),
        "colore": str(stile.get("colore", "#FFF6E5")),
        "posizione": str(stile.get("posizione", "basso")),
        "maiuscolo": bool(stile.get("maiuscolo", False)),
    }


async def crea_voce(
    cfg: Config,
    testo: str,
    nome: str | None = None,
    voce_nome: str = VOCE_DEFAULT,
    velocita: str = "+0%",
    tono: str = "+0Hz",
    stile_sottotitoli: dict | None = None,
) -> dict:
    """Voce MP3 + sottotitoli sincronizzati (.srt accanto al Reel, .ass per il montaggio)."""
    progetto = nome_progetto(nome)
    lavoro = cfg.cartella_lavoro / progetto
    lavoro.mkdir(parents=True, exist_ok=True)
    cfg.cartella_output.mkdir(parents=True, exist_ok=True)

    esito = await voce.sintetizza(testo, lavoro / "voce.mp3", voce_nome, velocita, tono)
    durata = montaggio.durata(esito.audio, cfg)
    parole = esito.parole or sottotitoli.stima_parole(testo, durata)
    blocchi = sottotitoli.raggruppa(parole)
    srt = sottotitoli.scrivi_srt(blocchi, cfg.cartella_output / f"{progetto}.srt")
    ass = sottotitoli.scrivi_ass(blocchi, lavoro / "sottotitoli.ass", **_stile(stile_sottotitoli))
    return {
        "progetto": progetto,
        "audio": str(esito.audio),
        "durata_s": round(durata, 2),
        "sottotitoli_srt": str(srt),
        "sottotitoli_ass": str(ass),
        "blocchi_sottotitoli": len(blocchi),
        "tempi_parole": "sincronizzati da edge-tts" if esito.parole else "stimati (la voce non ha fornito i tempi)",
    }


def cerca_media(cfg: Config, parole_chiave: str, sorgente: str = "pexels", tipo: str = "video",
                quantita: int = 3) -> dict:
    if tipo not in ("video", "foto"):
        raise ReelError("tipo deve essere 'video' o 'foto'.")
    quantita = max(1, min(int(quantita), 10))
    cartella = cfg.cartella_lavoro / "media"
    if sorgente == "pexels":
        trovati = media_mod.cerca_pexels(parole_chiave, tipo, quantita, cfg.pexels_api_key, cartella)
    elif sorgente == "pixabay":
        trovati = media_mod.cerca_pixabay(parole_chiave, tipo, quantita, cfg.pixabay_api_key, cartella)
    elif sorgente == "locale":
        trovati = media_mod.elenca_locali(cfg.cartella_media_locali, parole_chiave, tipo)[:quantita]
    else:
        raise ReelError("sorgente deve essere 'pexels', 'pixabay' o 'locale'.")
    if not trovati:
        raise ReelError(f"Nessun risultato per '{parole_chiave}' su {sorgente}. Prova parole chiave in inglese.")
    return {"media": [m.to_dict() for m in trovati]}


def _prepara_ass(cfg: Config, sottotitoli_file: str | None, progetto: str, stile: dict | None) -> Path | None:
    """Accetta un .ass pronto o un .srt (anche corretto a mano) da convertire in .ass con stile."""
    if not sottotitoli_file:
        return None
    p = Path(sottotitoli_file).expanduser()
    if not p.is_file():
        raise ReelError(f"File sottotitoli non trovato: {p}")
    if p.suffix.lower() == ".ass" and not stile:
        return p
    if p.suffix.lower() == ".srt":
        blocchi = sottotitoli.leggi_srt(p)
    else:
        raise ReelError("Per cambiare stile passa il file .srt (il .ass ha già uno stile fissato).")
    lavoro = cfg.cartella_lavoro / progetto
    lavoro.mkdir(parents=True, exist_ok=True)
    return sottotitoli.scrivi_ass(blocchi, lavoro / "sottotitoli_stile.ass", **_stile(stile))


def assembla_reel(
    cfg: Config,
    media: list[str],
    audio: str,
    sottotitoli_file: str | None = None,
    nome: str | None = None,
    musica: str | None = None,
    volume_musica: float = 0.12,
    effetto_foto: str = "auto",
    stile_sottotitoli: dict | None = None,
    firma: str | None = None,
) -> dict:
    progetto = nome_progetto(nome)
    percorsi = [Path(m).expanduser() for m in media]
    ass = _prepara_ass(cfg, sottotitoli_file, progetto, stile_sottotitoli)
    esito = montaggio.assembla(
        percorsi,
        Path(audio).expanduser(),
        cfg.cartella_output / f"{progetto}.mp4",
        cfg,
        sottotitoli_ass=ass,
        musica=Path(musica).expanduser() if musica else None,
        volume_musica=volume_musica,
        effetto_foto=effetto_foto,
        firma=FIRMA_DEFAULT if firma is None else firma,
    )
    risultato = {"reel": str(esito.video), "durata_s": esito.durata, "media_usati": esito.segmenti}
    if esito.segmenti < len(percorsi):
        risultato["nota"] = (
            f"Usati {esito.segmenti} media su {len(percorsi)}: con questa durata ogni scena "
            f"durerebbe meno di {montaggio.DURATA_MINIMA_SEGMENTO} s."
        )
    return risultato


async def crea_reel(
    cfg: Config,
    testo: str,
    media: list[str] | None = None,
    parole_chiave: str = "",
    sorgente: str = "pexels",
    tipo_media: str = "video",
    quantita_media: int = 3,
    nome: str | None = None,
    voce_nome: str = VOCE_DEFAULT,
    velocita: str = "+0%",
    sottotitoli_attivi: bool = True,
    stile_sottotitoli: dict | None = None,
    musica: str | None = None,
    volume_musica: float = 0.12,
    firma: str | None = None,
) -> dict:
    """Tutto in un colpo: voce -> sottotitoli -> media -> montaggio."""
    media = list(media or [])
    crediti: list[dict] = []
    if not media:
        if not parole_chiave:
            raise ReelError("Passa una lista di file in 'media' oppure delle 'parole_chiave' da cercare.")
        trovati = cerca_media(cfg, parole_chiave, sorgente, tipo_media, quantita_media)["media"]
        media = [m["percorso"] for m in trovati]
        crediti = [{"autore": m["autore"], "link": m["link"]} for m in trovati if m["autore"]]

    v = await crea_voce(cfg, testo, nome, voce_nome, velocita, stile_sottotitoli=stile_sottotitoli)
    r = assembla_reel(
        cfg, media, v["audio"],
        sottotitoli_file=v["sottotitoli_ass"] if sottotitoli_attivi else None,
        nome=v["progetto"], musica=musica, volume_musica=volume_musica,
        stile_sottotitoli=None, firma=firma,
    )
    r["sottotitoli_srt"] = v["sottotitoli_srt"]
    if crediti:
        r["crediti_media"] = crediti
    return r


def stato(cfg: Config) -> dict:
    """Diagnostica: FFmpeg trovato? Chiavi impostate? Cartelle esistenti?"""
    def versione(prog: str) -> str:
        try:
            return montaggio.esegui([prog, "-version"]).stdout.splitlines()[0]
        except ReelError as exc:
            return f"NON TROVATO ({str(exc).splitlines()[0]})"

    return {
        "ffmpeg": versione(cfg.ffmpeg),
        "ffprobe": versione(cfg.ffprobe),
        "cartella_output": str(cfg.cartella_output),
        "cartella_media_locali": str(cfg.cartella_media_locali) if cfg.cartella_media_locali else "non impostata",
        "media_locali_trovati": (
            len(media_mod.elenca_locali(cfg.cartella_media_locali))
            if cfg.cartella_media_locali and cfg.cartella_media_locali.is_dir() else 0
        ),
        "pexels": "chiave impostata" if cfg.pexels_api_key else "manca PEXELS_API_KEY",
        "pixabay": "chiave impostata" if cfg.pixabay_api_key else "manca PIXABAY_API_KEY",
        "voce_default": VOCE_DEFAULT,
        "heygen": "chiave impostata" if __import__("reel.heygen", fromlist=["x"]).chiave() else "manca HEYGEN_API_KEY",
        "sadtalker": __import__("reel.parlato", fromlist=["x"]).sadtalker_disponibile(),
        "firma_default": FIRMA_DEFAULT or "nessuna (imposta REEL_FIRMA)",
    }


# ------------------------------------------------------------- foto parlante e storyboard


async def anima_foto_parlante(
    cfg: Config,
    foto: str,
    testo: str = "",
    audio: str = "",
    nome: str | None = None,
    voce_nome: str = VOCE_DEFAULT,
    velocita: str = "+0%",
    movimento_testa: bool = False,
    motore: str = "auto",
    espressivita: str = "medium",
    motion_prompt: str = "",
) -> dict:
    """Camilla che pronuncia una frase: voce (edge-tts, se passi il testo) + animazione.

    motore: "heygen" (a pagamento, volto ed espressioni realistici), "sadtalker" (gratis,
    locale, solo volto) o "auto" = HeyGen se HEYGEN_API_KEY è impostata, altrimenti SadTalker.
    """
    from . import heygen, parlato

    if motore == "auto":
        motore = "heygen" if heygen.chiave() else "sadtalker"
    if motore not in ("heygen", "sadtalker"):
        raise ReelError("motore deve essere 'heygen', 'sadtalker' o 'auto'.")

    progetto = nome_progetto(nome)
    if testo:
        v = await voce.sintetizza(testo, cfg.cartella_lavoro / progetto / "voce.mp3", voce_nome, velocita)
        percorso_audio = v.audio
    elif audio:
        percorso_audio = Path(audio).expanduser()
    else:
        raise ReelError("Passa il 'testo' da far dire a Camilla oppure un file 'audio'.")
    destinazione = cfg.cartella_lavoro / progetto / f"parlato_{motore}.mp4"
    if motore == "heygen":
        # Le chiamate HTTP sono bloccanti: le spostiamo in un thread per non fermare il server MCP.
        import asyncio

        clip = await asyncio.to_thread(heygen.anima_foto, Path(foto).expanduser(), percorso_audio,
                                       destinazione, espressivita, motion_prompt)
    else:
        clip = parlato.anima_foto(Path(foto).expanduser(), percorso_audio, destinazione, cfg, movimento_testa)
    return {"clip": str(clip), "audio": str(percorso_audio), "motore": motore,
            "durata_s": round(montaggio.durata(clip, cfg), 2)}


def crea_reel_storyboard(
    cfg: Config,
    scene: list[dict],
    nome: str | None = None,
    voce_file: str = "",
    voce_dalla_scena: int = 1,
    schermata_finale: dict | None = None,
    musica: str = "",
    volume_musica: float = 0.15,
    posizione_testo: str = "alto",
    firma: str | None = None,
) -> dict:
    """Reel a scene: ogni scena è {"media": percorso, "secondi": 2, "testo": "...", "effetto": "zoom_in"}.
    voce_dalla_scena è 1-based (1 = la voce parte con la prima scena)."""
    from .storyboard import Scena, SchermataFinale, monta_storyboard

    if not scene:
        raise ReelError("Passa almeno una scena.")
    lista = []
    for i, s in enumerate(scene, start=1):
        if "media" not in s:
            raise ReelError(f"Alla scena {i} manca 'media' (il percorso di una foto o di un video).")
        lista.append(Scena(
            media=Path(s["media"]).expanduser(),
            secondi=float(s["secondi"]) if s.get("secondi") else None,
            testo=str(s.get("testo", "")),
            effetto=str(s.get("effetto", "zoom_in" if i % 2 else "zoom_out")),
            inizio_clip=float(s.get("inizio_clip", 0)),
        ))
    finale = SchermataFinale(**schermata_finale) if schermata_finale else None
    progetto = nome_progetto(nome)
    esito = monta_storyboard(
        lista, cfg.cartella_output / f"{progetto}.mp4", cfg, finale=finale,
        voce=Path(voce_file).expanduser() if voce_file else None,
        voce_dalla_scena=max(voce_dalla_scena - 1, 0),
        musica=Path(musica).expanduser() if musica else None, volume_musica=volume_musica,
        posizione_testo=posizione_testo, firma=FIRMA_DEFAULT if firma is None else firma,
    )
    return {"reel": str(esito.video), "durata_s": esito.durata, "scene": esito.scene}
