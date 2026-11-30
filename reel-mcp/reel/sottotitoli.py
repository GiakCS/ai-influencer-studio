"""Sottotitoli sincronizzati: dai tempi delle parole ai file .srt e .ass.

edge-tts, mentre sintetizza la voce, restituisce un evento "WordBoundary" per ogni
parola, con inizio e durata. Raggruppiamo le parole in blocchi brevi (stile Reel:
2-4 parole a schermo) e scriviamo due file:

- .srt: formato universale, utile da caricare a parte (es. su Instagram o CapCut);
- .ass: formato con stile (font, bordo, posizione) che FFmpeg "brucia" nel video.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from pathlib import Path

from .config import ALTEZZA, LARGHEZZA


@dataclass(frozen=True)
class Parola:
    testo: str
    inizio: float  # secondi
    fine: float  # secondi


@dataclass(frozen=True)
class Blocco:
    testo: str
    inizio: float
    fine: float


def parole_da_eventi(eventi: list[dict]) -> list[Parola]:
    """Converte gli eventi WordBoundary di edge-tts in Parole.

    edge-tts misura il tempo in "tick" da 100 nanosecondi: 10.000.000 tick = 1 secondo.
    """
    parole = []
    for e in eventi:
        if e.get("type") != "WordBoundary":
            continue
        inizio = e["offset"] / 10_000_000
        fine = (e["offset"] + e["duration"]) / 10_000_000
        parole.append(Parola(e["text"], inizio, fine))
    return parole


def stima_parole(testo: str, durata: float) -> list[Parola]:
    """Piano B se la voce non fornisce i tempi: distribuisce le parole sulla durata
    dell'audio in proporzione alla loro lunghezza (le parole lunghe durano di più)."""
    tokens = testo.split()
    if not tokens or durata <= 0:
        return []
    pesi = [len(t) + 1 for t in tokens]
    totale = sum(pesi)
    parole, t = [], 0.0
    for tok, peso in zip(tokens, pesi):
        d = durata * peso / totale
        parole.append(Parola(tok, t, t + d))
        t += d
    return parole


def raggruppa(
    parole: list[Parola],
    max_parole: int = 3,
    max_caratteri: int = 22,
    pausa_minima: float = 0.35,
) -> list[Blocco]:
    """Raggruppa le parole in blocchi da mostrare a schermo.

    Si chiude un blocco quando: ha raggiunto max_parole, supererebbe max_caratteri,
    c'è una pausa nel parlato (fine frase) oppure la parola finisce con punteggiatura.
    """
    blocchi: list[Blocco] = []
    corrente: list[Parola] = []

    def chiudi():
        if corrente:
            testo = " ".join(p.testo for p in corrente)
            blocchi.append(Blocco(testo, corrente[0].inizio, corrente[-1].fine))
            corrente.clear()

    for p in parole:
        if corrente:
            lunghezza = len(" ".join(x.testo for x in corrente)) + 1 + len(p.testo)
            pausa = p.inizio - corrente[-1].fine
            if len(corrente) >= max_parole or lunghezza > max_caratteri or pausa >= pausa_minima:
                chiudi()
        corrente.append(p)
        if re.search(r"[.!?;:,]$", p.testo):
            chiudi()
    chiudi()

    # Ogni blocco resta a schermo fino all'inizio del successivo (niente "buchi"
    # che fanno lampeggiare i sottotitoli), ma non oltre 0.6 s di silenzio.
    risultato = []
    for i, b in enumerate(blocchi):
        fine = b.fine
        if i + 1 < len(blocchi):
            fine = min(blocchi[i + 1].inizio, b.fine + 0.6)
        risultato.append(Blocco(b.testo, b.inizio, max(fine, b.inizio + 0.2)))
    return risultato


def _tempo_srt(s: float) -> str:
    ms = round(s * 1000)
    h, ms = divmod(ms, 3_600_000)
    m, ms = divmod(ms, 60_000)
    sec, ms = divmod(ms, 1000)
    return f"{h:02d}:{m:02d}:{sec:02d},{ms:03d}"


def _tempo_ass(s: float) -> str:
    cs = round(s * 100)
    h, cs = divmod(cs, 360_000)
    m, cs = divmod(cs, 6000)
    sec, cs = divmod(cs, 100)
    return f"{h:d}:{m:02d}:{sec:02d}.{cs:02d}"


def scrivi_srt(blocchi: list[Blocco], percorso: Path) -> Path:
    righe = []
    for i, b in enumerate(blocchi, start=1):
        righe += [str(i), f"{_tempo_srt(b.inizio)} --> {_tempo_srt(b.fine)}", b.testo, ""]
    percorso.write_text("\n".join(righe), encoding="utf-8")
    return percorso


def _colore_ass(hex_rgb: str) -> str:
    """'#FFD400' -> '&H0000D4FF' (ASS usa l'ordine Alfa-Blu-Verde-Rosso)."""
    h = hex_rgb.lstrip("#")
    if not re.fullmatch(r"[0-9a-fA-F]{6}", h):
        h = "FFFFFF"
    r, g, b = h[0:2], h[2:4], h[4:6]
    return f"&H00{b}{g}{r}".upper()


def scrivi_ass(
    blocchi: list[Blocco],
    percorso: Path,
    font: str = "Georgia",
    dimensione: int = 74,
    colore: str = "#FFF6E5",
    posizione: str = "basso",
    maiuscolo: bool = False,
) -> Path:
    """Scrive i sottotitoli in formato ASS con uno stile da Reel: testo grande,
    grassetto, bordo scuro e ombra, così si legge su qualsiasi sfondo.

    Lo stile predefinito segue l'identità visiva di Camilla (toni caldi, eleganza
    naturale): font con grazie Georgia, presente su Windows e Mac, color crema.

    posizione: "basso" (sopra la zona dei comandi di Instagram), "centro" o "alto".
    """
    # Allineamento ASS (tastierino numerico): 2 = basso centro, 5 = centro, 8 = alto centro.
    allineamento = {"basso": 2, "centro": 5, "alto": 8}.get(posizione, 2)
    # 420 px dal basso evitano la didascalia e i pulsanti dell'interfaccia di Instagram.
    margine_v = {"basso": 420, "centro": 0, "alto": 260}.get(posizione, 420)

    intestazione = f"""[Script Info]
ScriptType: v4.00+
PlayResX: {LARGHEZZA}
PlayResY: {ALTEZZA}
WrapStyle: 0
ScaledBorderAndShadow: yes

[V4+ Styles]
Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, Bold, Italic, Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, Alignment, MarginL, MarginR, MarginV, Encoding
Style: Reel,{font},{dimensione},{_colore_ass(colore)},&H000000FF,&H00000000,&H64000000,-1,0,0,0,100,100,0,0,1,6,3,{allineamento},80,80,{margine_v},1

[Events]
Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text
"""
    righe = []
    for b in blocchi:
        testo = b.testo.upper() if maiuscolo else b.testo
        # Graffe e backslash hanno significato speciale in ASS: li neutralizziamo.
        testo = testo.replace("\\", "/").replace("{", "(").replace("}", ")")
        righe.append(f"Dialogue: 0,{_tempo_ass(b.inizio)},{_tempo_ass(b.fine)},Reel,,0,0,0,,{testo}")
    percorso.write_text(intestazione + "\n".join(righe) + "\n", encoding="utf-8")
    return percorso


def leggi_srt(percorso: Path) -> list[Blocco]:
    """Rilegge un .srt (anche scritto o corretto a mano) per bruciarlo nel video."""
    testo = percorso.read_text(encoding="utf-8-sig")
    blocchi = []
    patt = re.compile(
        r"(\d+):(\d+):(\d+)[,.](\d+)\s*-->\s*(\d+):(\d+):(\d+)[,.](\d+)\s*\n(.+?)(?:\n\s*\n|\Z)",
        re.S,
    )
    for m in patt.finditer(testo):
        h1, m1, s1, ms1, h2, m2, s2, ms2 = (int(x) for x in m.groups()[:8])
        inizio = h1 * 3600 + m1 * 60 + s1 + ms1 / 1000
        fine = h2 * 3600 + m2 * 60 + s2 + ms2 / 1000
        blocchi.append(Blocco(" ".join(m.group(9).split()), inizio, fine))
    return blocchi


def scrivi_firma_ass(testo: str, durata: float, percorso: Path, posizione: str = "alto") -> Path:
    """Firma fissa per tutta la durata del Reel, piccola e discreta,
    es. "@camilla · AI character" per dichiarare che il personaggio è virtuale."""
    allineamento, margine_v = (8, 150) if posizione == "alto" else (2, 120)
    testo = testo.replace("\\", "/").replace("{", "(").replace("}", ")")
    contenuto = f"""[Script Info]
ScriptType: v4.00+
PlayResX: {LARGHEZZA}
PlayResY: {ALTEZZA}
ScaledBorderAndShadow: yes

[V4+ Styles]
Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, Bold, Italic, Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, Alignment, MarginL, MarginR, MarginV, Encoding
Style: Firma,Georgia,38,&H30FFFFFF,&H000000FF,&H80000000,&H00000000,0,-1,0,0,100,100,1,0,1,2,0,{allineamento},60,60,{margine_v},1

[Events]
Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text
Dialogue: 1,{_tempo_ass(0)},{_tempo_ass(durata)},Firma,,0,0,0,,{testo}
"""
    percorso.write_text(contenuto, encoding="utf-8")
    return percorso
