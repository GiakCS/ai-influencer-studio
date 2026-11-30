"""Errori con messaggi in italiano, pensati per essere letti da Claude e dall'utente."""


class ReelError(Exception):
    """Errore previsto (file mancante, chiave API assente, FFmpeg fallito...).

    Il server MCP lo trasforma in un messaggio leggibile invece di uno stack trace.
    """
