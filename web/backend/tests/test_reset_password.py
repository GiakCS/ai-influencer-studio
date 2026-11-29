"""Script di reset password per chi ha dimenticato la propria (es. l'admin del blog)."""
import importlib.util
from pathlib import Path

from tests.conftest import signup

SCRIPT = Path(__file__).resolve().parents[1] / "scripts" / "reset_password.py"
spec = importlib.util.spec_from_file_location("reset_password", SCRIPT)
reset_script = importlib.util.module_from_spec(spec)
spec.loader.exec_module(reset_script)


async def login(client, email, password):
    return await client.post("/api/auth/login", json={"email": email, "password": password})


async def test_reset_poi_login_con_la_nuova_password(client, db):
    await signup(client, email="admin@example.com", password="vecchia-password")

    # Email scritta con maiuscole e spazi: viene normalizzata come in registrazione
    assert await reset_script.reset_password(db, "  Admin@Example.com ", "nuova-password-2026") is True

    assert (await login(client, "admin@example.com", "nuova-password-2026")).status_code == 200
    assert (await login(client, "admin@example.com", "vecchia-password")).status_code == 401


async def test_email_inesistente(db):
    assert await reset_script.reset_password(db, "nessuno@example.com", "nuova-password-2026") is False


def test_main_da_riga_di_comando(monkeypatch):
    """Percorso completo di main(): argomenti, doppia richiesta password, client creato nel loop."""
    import asyncio

    from mongomock_motor import AsyncMongoMockClient

    mock_client = AsyncMongoMockClient()
    users = mock_client[reset_script.settings.db_name].users
    asyncio.run(users.insert_one({"email": "admin@example.com"}))
    monkeypatch.setattr(reset_script, "AsyncIOMotorClient", lambda url: mock_client)
    monkeypatch.setattr(reset_script.sys, "argv", ["reset_password.py", "admin@example.com"])
    monkeypatch.setattr(reset_script.getpass, "getpass", lambda prompt="": "nuova-password-2026")

    assert reset_script.main() == 0


def test_regole_password_uguali_alla_registrazione():
    assert reset_script.password_problem("corta") == "La password deve avere almeno 8 caratteri"
    assert reset_script.password_problem("é" * 37) == "La password è troppo lunga (massimo 72 byte)"
    assert reset_script.password_problem("abbastanza-lunga") is None
