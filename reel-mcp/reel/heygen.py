"""Foto parlante con HeyGen (a pagamento, molto più realistico di SadTalker).

Flusso API v3 (https://developers.heygen.com, verificato il 30/11/2026):

1. POST /v3/assets            carica foto e audio (multipart, campo "file") -> data.asset_id
2. POST /v3/videos            {"type": "image", "image": {...}, "audio_asset_id": ...,
                               "aspect_ratio": "9:16", "resolution": "1080p"} -> data.video_id
3. GET  /v3/videos/{video_id} finché data.status è "completed" (o "failed") -> data.video_url
4. download immediato di data.video_url (URL firmato a scadenza)

Autenticazione: header "X-Api-Key" con la chiave di https://platform.heygen.com/api-keys,
letta dalla variabile HEYGEN_API_KEY. Ogni video consuma crediti del piano API HeyGen.
"""

from __future__ import annotations

import os
import time
import uuid
from pathlib import Path

import requests

from .errori import ReelError

BASE = "https://api.heygen.com"
TIMEOUT = 60
ATTESA_MASSIMA_S = 15 * 60
INTERVALLO_POLL_S = 10


def chiave() -> str | None:
    return os.environ.get("HEYGEN_API_KEY") or None


def _errore(r: requests.Response, azione: str) -> ReelError:
    try:
        dettaglio = r.json().get("error", {})
        msg = dettaglio.get("message") or r.text[:200]
    except ValueError:
        msg = r.text[:200]
    if r.status_code == 401:
        return ReelError("HeyGen ha rifiutato la chiave (HTTP 401): controlla HEYGEN_API_KEY.")
    if r.status_code == 429:
        return ReelError("HeyGen: troppe richieste (HTTP 429). Riprova tra qualche minuto.")
    if r.status_code == 400 and "face" in msg.lower():
        return ReelError(f"HeyGen non trova un volto ben visibile nella foto: {msg}")
    return ReelError(f"HeyGen, {azione}: HTTP {r.status_code} {msg}")


def _sessione(api_key: str) -> requests.Session:
    s = requests.Session()
    s.headers["X-Api-Key"] = api_key
    return s


def carica_asset(s: requests.Session, file: Path) -> str:
    """Carica foto (PNG/JPEG) o audio (MP3/WAV) e restituisce l'asset_id."""
    if not file.is_file():
        raise ReelError(f"File non trovato: {file}")
    with open(file, "rb") as f:
        try:
            r = s.post(f"{BASE}/v3/assets", files={"file": (file.name, f)}, timeout=TIMEOUT)
        except requests.RequestException as exc:
            raise ReelError(f"HeyGen non raggiungibile: {exc}") from exc
    if not r.ok:
        raise _errore(r, f"caricamento di {file.name}")
    return r.json()["data"]["asset_id"]


def anima_foto(
    foto: Path,
    audio: Path,
    output: Path,
    espressivita: str = "medium",
    motion_prompt: str = "",
    risoluzione: str = "1080p",
    api_key: str | None = None,
    attendi=time.sleep,  # i test passano una funzione finta per non aspettare davvero
) -> Path:
    """Crea con HeyGen una clip 9:16 in cui la persona della foto pronuncia l'audio."""
    api_key = api_key or chiave()
    if not api_key:
        raise ReelError(
            "HEYGEN_API_KEY non impostata. Creala su https://platform.heygen.com/api-keys "
            "(serve un piano API HeyGen) e aggiungila al blocco env del server."
        )
    s = _sessione(api_key)
    foto_id = carica_asset(s, foto)
    audio_id = carica_asset(s, audio)

    corpo = {
        "type": "image",
        "image": {"type": "asset_id", "asset_id": foto_id},
        "audio_asset_id": audio_id,
        "aspect_ratio": "9:16",
        "resolution": risoluzione,
        "fit": "cover",
        "expressiveness": espressivita,
        "title": f"Camilla {output.stem}",
    }
    if motion_prompt:
        corpo["motion_prompt"] = motion_prompt
    # Idempotency-Key: se la rete cade e si ritenta, HeyGen non crea (e non fa pagare) due video.
    r = s.post(f"{BASE}/v3/videos", json=corpo, headers={"Idempotency-Key": str(uuid.uuid4())},
               timeout=TIMEOUT)
    if not r.ok:
        raise _errore(r, "creazione del video")
    video_id = r.json()["data"]["video_id"]

    inizio = time.monotonic()
    while True:
        r = s.get(f"{BASE}/v3/videos/{video_id}", timeout=TIMEOUT)
        if r.status_code == 429:
            attendi(int(r.headers.get("Retry-After", INTERVALLO_POLL_S)))
            continue
        if not r.ok:
            raise _errore(r, "controllo dello stato")
        dati = r.json()["data"]
        stato = dati.get("status")
        if stato == "completed":
            url = dati["video_url"]
            break
        if stato == "failed":
            raise ReelError(f"HeyGen non ha generato il video: {dati.get('failure_message') or dati.get('failure_code')}")
        if time.monotonic() - inizio > ATTESA_MASSIMA_S:
            raise ReelError(f"HeyGen non ha finito entro {ATTESA_MASSIMA_S // 60} minuti (video {video_id}).")
        attendi(INTERVALLO_POLL_S)

    output.parent.mkdir(parents=True, exist_ok=True)
    with requests.get(url, stream=True, timeout=TIMEOUT) as d:  # URL firmato: niente header di auth
        if not d.ok:
            raise ReelError(f"Download del video HeyGen fallito: HTTP {d.status_code}")
        with open(output, "wb") as f:
            for blocco in d.iter_content(1 << 20):
                f.write(blocco)
    return output
