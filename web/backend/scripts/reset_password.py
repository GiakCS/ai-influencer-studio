"""Reimposta la password di un account, ad esempio l'admin del blog che l'ha dimenticata.

Uso sul server (Railway): clic destro sul servizio del sito → Copy SSH Command, incollalo nel
terminale e, dentro il container (cartella /app/backend):
    python scripts/reset_password.py tua@email.it

In locale, dalla cartella web/backend (usa il MONGO_URL del file .env):
    .\\.venv\\Scripts\\python scripts\\reset_password.py tua@email.it

La nuova password viene chiesta due volte a terminale e non finisce nella cronologia della shell.
Le sessioni già aperte restano valide fino alla scadenza del cookie.
"""
import argparse
import asyncio
import getpass
import sys
from pathlib import Path

# Lanciato come `python scripts/...` Python vede solo la cartella scripts: aggiungiamo backend/
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from motor.motor_asyncio import AsyncIOMotorClient  # noqa: E402

from app.config import settings  # noqa: E402
from app.security import hash_password  # noqa: E402

MIN_LENGTH = 8
MAX_BYTES = 72  # oltre questo limite bcrypt ignora i caratteri in più


def password_problem(password: str) -> str | None:
    """Stesse regole della registrazione (auth_routes.RegisterRequest)."""
    if len(password) < MIN_LENGTH:
        return f"La password deve avere almeno {MIN_LENGTH} caratteri"
    if len(password.encode()) > MAX_BYTES:
        return f"La password è troppo lunga (massimo {MAX_BYTES} byte)"
    return None


async def reset_password(database, email: str, password: str) -> bool:
    """Sostituisce l'hash bcrypt della password. True se l'account esiste."""
    result = await database.users.update_one(
        {"email": email.strip().lower()},
        {"$set": {"password_hash": hash_password(password)}},
    )
    return result.matched_count == 1


async def run(email: str, password: str) -> bool:
    # Il client va creato qui dentro, sull'event loop di asyncio.run(): quello globale di app.db
    # nasce all'import, legato a un altro loop, e le risposte di MongoDB non arriverebbero mai
    client = AsyncIOMotorClient(settings.mongo_url)
    try:
        return await reset_password(client[settings.db_name], email, password)
    finally:
        client.close()


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("email")
    args = parser.parse_args()

    password = getpass.getpass("Nuova password: ")
    problem = password_problem(password)
    if problem:
        print(problem)
        return 1
    if getpass.getpass("Ripeti la password: ") != password:
        print("Le due password non coincidono")
        return 1

    found = asyncio.run(run(args.email, password))
    if not found:
        print(f"Nessun account con email {args.email.strip().lower()}")
        return 1
    print("Password aggiornata: ora puoi accedere al sito con la nuova password.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
