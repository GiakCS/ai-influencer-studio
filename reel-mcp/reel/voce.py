"""Voce fuori campo gratuita con edge-tts (voci neurali di Microsoft Edge, senza API key).

Rispetto allo schema iniziale, oltre all'MP3 raccogliamo anche i tempi di ogni parola
(evento "WordBoundary") per generare sottotitoli sincronizzati al millisecondo.
"""

from __future__ import annotations

import os
import ssl
from dataclasses import dataclass
from pathlib import Path

from .errori import ReelError
from .sottotitoli import Parola, parole_da_eventi


@dataclass(frozen=True)
class RisultatoVoce:
    audio: Path
    parole: list[Parola]


def _opzioni_rete() -> dict:
    """Su un PC normale non serve nulla. Dietro un proxy aziendale aiohttp (usato da
    edge-tts) non legge da solo HTTPS_PROXY né un certificato personalizzato: qui
    li passiamo esplicitamente se sono impostati."""
    opzioni: dict = {}
    proxy = os.environ.get("HTTPS_PROXY") or os.environ.get("https_proxy")
    if proxy:
        opzioni["proxy"] = proxy
    ca = os.environ.get("SSL_CERT_FILE") or os.environ.get("REQUESTS_CA_BUNDLE")
    if ca and Path(ca).is_file():
        import aiohttp

        opzioni["connector"] = aiohttp.TCPConnector(ssl=ssl.create_default_context(cafile=ca))
    return opzioni


async def sintetizza(
    testo: str,
    percorso_audio: Path,
    voce: str,
    velocita: str = "+0%",
    tono: str = "+0Hz",
) -> RisultatoVoce:
    """Genera l'MP3 e restituisce i tempi delle parole.

    velocita: es. "+10%" (più veloce, tipico dei Reel) o "-5%".
    tono: es. "+2Hz" per una voce leggermente più alta.
    """
    if not testo.strip():
        raise ReelError("Il testo della voce è vuoto.")
    import edge_tts  # import qui: i test possono sostituirlo con un finto modulo

    communicate = edge_tts.Communicate(
        testo, voce, rate=velocita, pitch=tono, boundary="WordBoundary", **_opzioni_rete()
    )
    eventi: list[dict] = []
    percorso_audio.parent.mkdir(parents=True, exist_ok=True)
    try:
        with open(percorso_audio, "wb") as f:
            async for chunk in communicate.stream():
                if chunk["type"] == "audio":
                    f.write(chunk["data"])
                else:
                    eventi.append(chunk)
    except Exception as exc:  # rete assente, voce inesistente, servizio non raggiungibile
        percorso_audio.unlink(missing_ok=True)
        raise ReelError(f"edge-tts non è riuscito a generare la voce '{voce}': {exc}") from exc

    if percorso_audio.stat().st_size == 0:
        percorso_audio.unlink(missing_ok=True)
        raise ReelError(f"edge-tts non ha restituito audio. Controlla il nome della voce '{voce}'.")
    return RisultatoVoce(percorso_audio, parole_da_eventi(eventi))


async def elenca_voci(lingua: str = "it") -> list[dict]:
    """Elenca le voci disponibili per una lingua (es. "it", "en", "es")."""
    import edge_tts

    try:
        voci = await edge_tts.list_voices(**_opzioni_rete())
    except Exception as exc:
        raise ReelError(f"Impossibile scaricare l'elenco delle voci: {exc}") from exc
    prefisso = lingua.lower()
    return [
        {"nome": v["ShortName"], "genere": v.get("Gender", ""), "lingua": v.get("Locale", "")}
        for v in voci
        if v.get("Locale", "").lower().startswith(prefisso)
    ]
