"""Raccolta media: video e foto verticali da Pexels, Pixabay o da una cartella locale.

Pexels e Pixabay sono gratuiti ma richiedono una chiave API personale (registrazione
gratuita). Le licenze permettono l'uso commerciale senza attribuzione obbligatoria;
restituiamo comunque autore e link, utili per un "credit" nella didascalia.
"""

from __future__ import annotations

import re
from dataclasses import asdict, dataclass
from pathlib import Path

import requests

from .errori import ReelError

ESTENSIONI_FOTO = {".jpg", ".jpeg", ".png", ".webp"}
ESTENSIONI_VIDEO = {".mp4", ".mov", ".m4v", ".webm", ".mkv"}
TIMEOUT = 30


@dataclass
class Media:
    percorso: str
    tipo: str  # "video" | "foto"
    sorgente: str  # "pexels" | "pixabay" | "locale"
    autore: str = ""
    link: str = ""

    def to_dict(self) -> dict:
        return asdict(self)


# ---------------------------------------------------------------- utilità comuni


def _nome_sicuro(testo: str) -> str:
    return re.sub(r"[^a-zA-Z0-9_-]+", "-", testo).strip("-")[:60] or "media"


def _scarica(url: str, destinazione: Path) -> Path:
    """Scarica un file a blocchi (i video possono pesare decine di MB).
    Se il file c'è già non lo riscarica: fa da piccola cache."""
    if destinazione.exists() and destinazione.stat().st_size > 0:
        return destinazione
    destinazione.parent.mkdir(parents=True, exist_ok=True)
    temporaneo = destinazione.with_suffix(destinazione.suffix + ".part")
    try:
        with requests.get(url, stream=True, timeout=TIMEOUT) as r:
            r.raise_for_status()
            with open(temporaneo, "wb") as f:
                for blocco in r.iter_content(chunk_size=1 << 20):
                    f.write(blocco)
        temporaneo.replace(destinazione)
    except requests.RequestException as exc:
        temporaneo.unlink(missing_ok=True)
        raise ReelError(f"Download fallito da {url}: {exc}") from exc
    return destinazione


def _get_json(url: str, params: dict, headers: dict | None = None) -> dict:
    try:
        r = requests.get(url, params=params, headers=headers or {}, timeout=TIMEOUT)
    except requests.RequestException as exc:
        raise ReelError(f"Rete non raggiungibile ({url}): {exc}") from exc
    if r.status_code in (401, 403):
        raise ReelError(f"Chiave API rifiutata da {url} (HTTP {r.status_code}). Controlla la chiave.")
    if r.status_code == 429:
        raise ReelError("Limite di richieste API raggiunto. Riprova tra qualche minuto.")
    if not r.ok:
        raise ReelError(f"Errore HTTP {r.status_code} da {url}: {r.text[:200]}")
    return r.json()


def _scegli_file_video(files: list[dict]) -> dict | None:
    """Tra le varianti di un video sceglie quella verticale con altezza più vicina a 1920.
    Così evitiamo di scaricare un 4K da 200 MB quando ne basta uno Full HD."""
    verticali = [f for f in files if f.get("width") and f.get("height") and f["height"] > f["width"]]
    candidati = verticali or [f for f in files if f.get("height")]
    if not candidati:
        return None
    return min(candidati, key=lambda f: abs(f["height"] - 1920))


# ---------------------------------------------------------------------- Pexels


def cerca_pexels(query: str, tipo: str, quantita: int, chiave: str | None, cartella: Path) -> list[Media]:
    if not chiave:
        raise ReelError(
            "PEXELS_API_KEY non impostata. Creala gratis su https://www.pexels.com/api/ "
            "e aggiungila al blocco env del server (vedi README)."
        )
    headers = {"Authorization": chiave}
    risultati: list[Media] = []
    if tipo == "video":
        dati = _get_json(
            "https://api.pexels.com/videos/search",
            {"query": query, "orientation": "portrait", "per_page": max(quantita * 2, 5)},
            headers,
        )
        for v in dati.get("videos", []):
            scelto = _scegli_file_video(v.get("video_files", []))
            if not scelto:
                continue
            dest = cartella / f"pexels_{v['id']}_{_nome_sicuro(query)}.mp4"
            _scarica(scelto["link"], dest)
            risultati.append(Media(str(dest), "video", "pexels", v.get("user", {}).get("name", ""), v.get("url", "")))
            if len(risultati) >= quantita:
                break
    else:
        dati = _get_json(
            "https://api.pexels.com/v1/search",
            {"query": query, "orientation": "portrait", "per_page": max(quantita, 5)},
            headers,
        )
        for p in dati.get("photos", [])[:quantita]:
            src = p.get("src", {})
            url = src.get("large2x") or src.get("portrait") or src.get("original")
            if not url:
                continue
            dest = cartella / f"pexels_{p['id']}_{_nome_sicuro(query)}.jpg"
            _scarica(url, dest)
            risultati.append(Media(str(dest), "foto", "pexels", p.get("photographer", ""), p.get("url", "")))
    return risultati


# --------------------------------------------------------------------- Pixabay


def cerca_pixabay(query: str, tipo: str, quantita: int, chiave: str | None, cartella: Path) -> list[Media]:
    if not chiave:
        raise ReelError(
            "PIXABAY_API_KEY non impostata. Creala gratis su https://pixabay.com/api/docs/ "
            "e aggiungila al blocco env del server (vedi README)."
        )
    risultati: list[Media] = []
    if tipo == "video":
        dati = _get_json(
            "https://pixabay.com/api/videos/",
            {"key": chiave, "q": query, "per_page": max(quantita * 3, 10), "safesearch": "true"},
        )
        for h in dati.get("hits", []):
            varianti = [dict(v, link=v.get("url")) for v in h.get("videos", {}).values() if v.get("url")]
            scelto = _scegli_file_video(varianti)
            # Pixabay non filtra i video per orientamento: teniamo solo quelli verticali.
            if not scelto or scelto["height"] <= scelto["width"]:
                continue
            dest = cartella / f"pixabay_{h['id']}_{_nome_sicuro(query)}.mp4"
            _scarica(scelto["link"], dest)
            risultati.append(Media(str(dest), "video", "pixabay", h.get("user", ""), h.get("pageURL", "")))
            if len(risultati) >= quantita:
                break
    else:
        dati = _get_json(
            "https://pixabay.com/api/",
            {
                "key": chiave,
                "q": query,
                "image_type": "photo",
                "orientation": "vertical",
                "per_page": max(quantita, 3),
                "safesearch": "true",
            },
        )
        for h in dati.get("hits", [])[:quantita]:
            url = h.get("largeImageURL") or h.get("webformatURL")
            if not url:
                continue
            dest = cartella / f"pixabay_{h['id']}_{_nome_sicuro(query)}.jpg"
            _scarica(url, dest)
            risultati.append(Media(str(dest), "foto", "pixabay", h.get("user", ""), h.get("pageURL", "")))
    return risultati


# ---------------------------------------------------------------------- Locali


def elenca_locali(cartella: Path | None, filtro: str = "", tipo: str = "tutti") -> list[Media]:
    """Elenca foto e video di una cartella (e sottocartelle), es. le foto di Camilla.

    filtro: parole separate da spazi cercate nel nome del file, es. "serra piscina".
    Basta che una delle parole compaia (ricerca senza maiuscole/minuscole).
    """
    if cartella is None:
        raise ReelError("Nessuna cartella locale: imposta REEL_MEDIA_DIR o passa il percorso.")
    if not cartella.is_dir():
        raise ReelError(f"La cartella {cartella} non esiste.")
    parole = [p.lower() for p in filtro.split() if p]
    risultati = []
    for f in sorted(cartella.rglob("*")):
        if not f.is_file() or f.name.startswith("."):
            continue
        est = f.suffix.lower()
        tipo_file = "foto" if est in ESTENSIONI_FOTO else "video" if est in ESTENSIONI_VIDEO else None
        if tipo_file is None or (tipo != "tutti" and tipo != tipo_file):
            continue
        if parole and not any(p in f.name.lower() for p in parole):
            continue
        risultati.append(Media(str(f), tipo_file, "locale"))
    return risultati


def tipo_da_estensione(percorso: Path) -> str:
    est = percorso.suffix.lower()
    if est in ESTENSIONI_FOTO:
        return "foto"
    if est in ESTENSIONI_VIDEO:
        return "video"
    raise ReelError(f"Formato non supportato: {percorso.name} (usa jpg/png/webp o mp4/mov/webm).")
