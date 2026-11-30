"""Server MCP locale "ReelCreator": genera Reel 9:16 gratis sul tuo computer.

Avvio (lo fa Claude Desktop / Claude Code da solo, vedi README):
    python reel_server.py

Il server parla con Claude via "stdio": Claude lo lancia come processo figlio e si
scambiano messaggi JSON-RPC su standard input/output. Per questo NON bisogna mai
stampare nulla con print() su stdout: corromperebbe il protocollo. I log vanno su stderr.
"""

from __future__ import annotations

import logging
import sys
from pathlib import Path

try:  # mcp 2.x: FastMCP è stato rinominato MCPServer
    from mcp.server.mcpserver import MCPServer as _Server
    from mcp.server.mcpserver.exceptions import ToolError
except ImportError:  # mcp 1.x
    from mcp.server.fastmcp import FastMCP as _Server
    from mcp.server.fastmcp.exceptions import ToolError

from reel import media as media_mod
from reel import montaggio, pipeline
from reel import voce as voce_mod
from reel.config import VOCE_DEFAULT, carica_config
from reel.errori import ReelError

logging.basicConfig(stream=sys.stderr, level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
log = logging.getLogger("reel")

mcp = _Server(
    "ReelCreator",
    instructions=(
        "Genera Reel verticali 1080x1920 per Instagram e Threads, gratis e in locale. "
        "Flusso tipico: scrivi uno script parlato breve (15-45 secondi, circa 2,5 parole al secondo), "
        "poi usa crea_reel. Per più controllo: crea_voce -> cerca_media / elenca_media_locali -> "
        "assembla_reel. Le parole chiave per Pexels/Pixabay funzionano meglio in inglese. "
        "Per un Reel in cui Camilla si muove e parla: anima_foto_parlante (HeyGen o SadTalker) su ogni scena con Camilla, poi "
        "crea_reel_storyboard con la clip come prima scena, le altre scene, il testo e la schermata finale. "
        "Lo script parlato va nella lingua della voce scelta (la voce di default è inglese). "
        "Se qualcosa non va, chiama stato_configurazione."
    ),
)


def _errore_leggibile(exc: ReelError) -> ToolError:
    """L'SDK MCP, per sicurezza, nasconde a Claude il messaggio delle eccezioni generiche
    (mostra solo "Error executing tool ..."). Il messaggio di una ToolError invece arriva:
    convertiamo i nostri errori previsti, così Claude sa cosa correggere."""
    log.warning("%s", exc)
    return ToolError(str(exc))


@mcp.tool()
def stato_configurazione() -> dict:
    """Controlla che FFmpeg sia installato, quali chiavi API sono impostate e dove
    vengono salvati i Reel. Usalo per primo se qualcosa non funziona."""
    return pipeline.stato(carica_config())


@mcp.tool()
async def elenca_voci(lingua: str = "it") -> list[dict]:
    """Elenca le voci neurali gratuite di edge-tts per una lingua (es. "it", "en-US", "es").
    Voci italiane femminili tipiche: it-IT-ElsaNeural, it-IT-IsabellaNeural."""
    try:
        return await voce_mod.elenca_voci(lingua)
    except ReelError as exc:
        raise _errore_leggibile(exc) from exc


@mcp.tool()
async def crea_voce(
    testo: str,
    nome: str = "",
    voce: str = VOCE_DEFAULT,
    velocita: str = "+0%",
    tono: str = "+0Hz",
    stile_sottotitoli: dict | None = None,
) -> dict:
    """Trasforma lo script in voce fuori campo MP3 (gratis, edge-tts) e crea i sottotitoli
    sincronizzati parola per parola (.srt per l'utente, .ass per il montaggio).

    - nome: nome del progetto/file (senza estensione). Vuoto = data e ora.
    - velocita: "+10%" più veloce (ritmo da Reel), "-10%" più lenta.
    - tono: es. "+2Hz".
    - stile_sottotitoli: opzionale, es. {"font": "Arial", "dimensione": 78,
      "colore": "#FFFFFF", "posizione": "basso"|"centro"|"alto", "maiuscolo": false}.
    Restituisce i percorsi da passare ad assembla_reel."""
    try:
        return await pipeline.crea_voce(carica_config(), testo, nome or None, voce, velocita, tono,
                                        stile_sottotitoli)
    except ReelError as exc:
        raise _errore_leggibile(exc) from exc


@mcp.tool()
def cerca_media(parole_chiave: str, sorgente: str = "pexels", tipo: str = "video", quantita: int = 3) -> dict:
    """Scarica video o foto verticali gratuiti da usare come sfondo.

    - parole_chiave: es. "rome street sunset" (in inglese si trovano più risultati).
    - sorgente: "pexels", "pixabay" oppure "locale" (cerca nel nome dei file della
      cartella REEL_MEDIA_DIR, es. le foto di Camilla: "serra", "piscina", "aperitivo").
    - tipo: "video" o "foto". quantita: da 1 a 10.
    Restituisce i percorsi locali dei file con autore e link (per eventuali crediti)."""
    try:
        return pipeline.cerca_media(carica_config(), parole_chiave, sorgente, tipo, quantita)
    except ReelError as exc:
        raise _errore_leggibile(exc) from exc


@mcp.tool()
def elenca_media_locali(filtro: str = "", tipo: str = "tutti", cartella: str = "") -> dict:
    """Elenca foto e video di una cartella locale (default: REEL_MEDIA_DIR).
    filtro: parole cercate nel nome del file, es. "casa serra". tipo: "foto", "video" o "tutti"."""
    cfg = carica_config()
    try:
        base = Path(cartella).expanduser() if cartella else cfg.cartella_media_locali
        trovati = media_mod.elenca_locali(base, filtro, tipo)
        return {"cartella": str(base), "totale": len(trovati), "media": [m.percorso for m in trovati]}
    except ReelError as exc:
        raise _errore_leggibile(exc) from exc


@mcp.tool()
def assembla_reel(
    media: list[str],
    audio: str,
    sottotitoli: str = "",
    nome: str = "",
    musica: str = "",
    volume_musica: float = 0.12,
    effetto_foto: str = "auto",
    stile_sottotitoli: dict | None = None,
    firma: str | None = None,
) -> dict:
    """Monta il Reel 1080x1920 (H.264/AAC, 30 fps) con FFmpeg.

    - media: lista ordinata di foto e/o video; vengono distribuiti sulla durata della voce
      (ogni scena dura almeno 1,5 s). Le foto ricevono uno zoom lento.
    - audio: l'MP3 della voce (da crea_voce). La durata del Reel segue l'audio.
    - sottotitoli: file .ass (da crea_voce) o .srt (anche corretto a mano). Vuoto = nessuno.
    - musica: MP3 opzionale di sottofondo, va in loop a volume_musica (0.12 = 12%).
    - effetto_foto: "auto" (alterna), "zoom_in", "zoom_out", "nessuno".
    - stile_sottotitoli: come in crea_voce; vale solo se sottotitoli è un .srt.
    - firma: testo piccolo fisso in alto, es. "@camilla · AI character". Se omesso usa
      REEL_FIRMA; stringa vuota "" = nessuna firma."""
    try:
        return pipeline.assembla_reel(carica_config(), media, audio, sottotitoli or None, nome or None,
                                      musica or None, volume_musica, effetto_foto, stile_sottotitoli, firma)
    except ReelError as exc:
        raise _errore_leggibile(exc) from exc


@mcp.tool()
async def crea_reel(
    testo: str,
    media: list[str] | None = None,
    parole_chiave: str = "",
    sorgente: str = "pexels",
    tipo_media: str = "video",
    quantita_media: int = 3,
    nome: str = "",
    voce: str = VOCE_DEFAULT,
    velocita: str = "+0%",
    sottotitoli: bool = True,
    stile_sottotitoli: dict | None = None,
    musica: str = "",
    volume_musica: float = 0.12,
    firma: str | None = None,
) -> dict:
    """Crea un Reel completo in un solo passaggio: voce + media + sottotitoli + montaggio.

    Passa 'media' (percorsi di file già pronti, es. foto di Camilla) OPPURE 'parole_chiave'
    da cercare su 'sorgente' ("pexels", "pixabay", "locale"). Gli altri parametri sono
    quelli di crea_voce e assembla_reel. Restituisce il percorso dell'MP4 finale."""
    try:
        return await pipeline.crea_reel(
            carica_config(), testo, media, parole_chiave, sorgente, tipo_media, quantita_media,
            nome or None, voce, velocita, sottotitoli, stile_sottotitoli, musica or None, volume_musica,
            firma,
        )
    except ReelError as exc:
        raise _errore_leggibile(exc) from exc


@mcp.tool()
async def anima_foto_parlante(
    foto: str,
    testo: str = "",
    audio: str = "",
    nome: str = "",
    voce: str = VOCE_DEFAULT,
    velocita: str = "+0%",
    motore: str = "auto",
    espressivita: str = "medium",
    motion_prompt: str = "",
    movimento_testa: bool = False,
) -> dict:
    """Fa parlare Camilla: da una foto (meglio un primo piano frontale, volto ben visibile) e una
    frase crea una clip 9:16 in cui Camilla pronuncia la frase.

    - testo: la frase da dire (la voce viene generata con edge-tts), OPPURE
    - audio: un file audio già pronto.
    - motore: "heygen" (a pagamento, volto, espressioni e gesti realistici, ~1-3 minuti),
      "sadtalker" (gratis, locale, solo volto, lento senza GPU) oppure "auto"
      (HeyGen se HEYGEN_API_KEY è impostata, altrimenti SadTalker).
    - espressivita (HeyGen): "low", "medium", "high".
    - motion_prompt (HeyGen): gesti in inglese, es. "gentle smile, slight head tilt, warm look".
    - movimento_testa (SadTalker): False = testa quasi ferma.
    Usa la clip come prima scena di crea_reel_storyboard."""
    try:
        return await pipeline.anima_foto_parlante(carica_config(), foto, testo, audio, nome or None,
                                                  voce, velocita, movimento_testa, motore, espressivita,
                                                  motion_prompt)
    except ReelError as exc:
        raise _errore_leggibile(exc) from exc


@mcp.tool()
def crea_reel_storyboard(
    scene: list[dict],
    nome: str = "",
    voce_file: str = "",
    voce_dalla_scena: int = 1,
    schermata_finale: dict | None = None,
    musica: str = "",
    volume_musica: float = 0.15,
    posizione_testo: str = "alto",
    firma: str | None = None,
) -> dict:
    """Monta un Reel narrativo breve (es. 8-12 s) scena per scena, con testo sul video e
    schermata finale con il nome.

    - scene: lista ordinata di {"media": "percorso foto o video", "secondi": 2.0,
      "testo": "testo sul video (facoltativo)", "effetto": "zoom_in"|"zoom_out"|"nessuno"}.
      Per un video senza "secondi" si usa tutta la sua durata (es. la clip parlata).
    - voce_file: audio da usare (es. quello restituito da anima_foto_parlante);
      voce_dalla_scena: in quale scena parte (1 = dall'inizio).
    - schermata_finale: {"titolo": "Camilla", "sottotitolo": "...", "secondi": 2,
      "colore_sfondo": "#F4ECE1", "colore_testo": "#5B4636"}. Omessa = nessuna.
    - posizione_testo: "alto" o "basso". firma: come in assembla_reel."""
    try:
        return pipeline.crea_reel_storyboard(carica_config(), scene, nome or None, voce_file,
                                             voce_dalla_scena, schermata_finale, musica,
                                             volume_musica, posizione_testo, firma)
    except ReelError as exc:
        raise _errore_leggibile(exc) from exc


@mcp.tool()
def info_video(percorso: str) -> dict:
    """Mostra risoluzione, durata, fps, codec e peso di un video (utile per verificare il Reel)."""
    try:
        return montaggio.info(Path(percorso).expanduser(), carica_config())
    except ReelError as exc:
        raise _errore_leggibile(exc) from exc


if __name__ == "__main__":
    mcp.run()  # trasporto stdio: è quello che usano Claude Desktop e Claude Code
