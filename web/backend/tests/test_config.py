"""Controllo delle variabili obbligatorie quando l'app gira su Railway."""
import pytest

from app import main
from app.config import missing_cloud_settings

COMPLETE = {
    "RAILWAY_PROJECT_ID": "p1",
    "MONGO_URL": "mongodb://mongo.railway.internal:27017",
    "APP_URL": "https://camilla.up.railway.app",
    "JWT_SECRET": "x" * 48,
}


def test_in_locale_non_serve_nulla():
    # Fuori da Railway valgono i valori predefiniti (localhost)
    assert missing_cloud_settings({}) == []


def test_su_railway_con_tutte_le_variabili():
    assert missing_cloud_settings(COMPLETE) == []


def test_su_railway_senza_variabili():
    assert missing_cloud_settings({"RAILWAY_PROJECT_ID": "p1"}) == ["MONGO_URL", "APP_URL", "JWT_SECRET"]


def test_valore_vuoto_conta_come_mancante():
    # Un riferimento ${{MongoDB.MONGO_URL}} che non trova il servizio diventa una stringa vuota
    env = {**COMPLETE, "MONGO_URL": "  "}
    assert missing_cloud_settings(env) == ["MONGO_URL"]


async def test_avvio_si_ferma_subito_con_messaggio_chiaro(monkeypatch):
    monkeypatch.setattr(main, "missing_cloud_settings", lambda: ["MONGO_URL"])
    with pytest.raises(RuntimeError, match="MONGO_URL"):
        async with main.lifespan(main.app):
            pass
