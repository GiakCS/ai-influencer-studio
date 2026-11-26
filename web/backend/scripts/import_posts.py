"""Carica nel blog le foto elencate in un manifest JSON, usando le API admin.

Uso (dalla cartella web/backend, con il server avviato):
    python scripts/import_posts.py <cartella-con-manifest> --url http://localhost:8000 --email tu@esempio.it

La password viene chiesta a terminale (non finisce nella cronologia della shell).
Il manifest è `manifest.json` nella cartella: {"posts": [{"file", "caption", "publish"}]}.
I post vengono caricati nell'ordine del file: l'ultimo diventa il più recente.
"""
import argparse
import getpass
import json
import sys
import time
from pathlib import Path

import requests


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("folder", type=Path)
    parser.add_argument("--url", default="http://localhost:8000")
    parser.add_argument("--email", required=True)
    parser.add_argument("--dry-run", action="store_true", help="controlla il manifest senza caricare nulla")
    args = parser.parse_args()

    manifest = json.loads((args.folder / "manifest.json").read_text(encoding="utf-8"))
    posts = manifest["posts"]
    missing = [p["file"] for p in posts if not (args.folder / p["file"]).is_file()]
    if missing:
        print("File mancanti:", ", ".join(missing))
        return 1
    print(f"{len(posts)} post nel manifest ({sum(p['publish'] for p in posts)} da pubblicare).")
    if args.dry_run:
        return 0

    base = args.url.rstrip("/")
    session = requests.Session()
    # Il server accetta modifiche solo dalla propria origine (protezione CSRF)
    session.headers["Origin"] = base
    login = session.post(f"{base}/api/auth/login", json={"email": args.email, "password": getpass.getpass("Password: ")})
    if login.status_code != 200:
        print("Accesso non riuscito:", login.text)
        return 1
    if session.get(f"{base}/api/blog/admin/me").status_code != 200:
        print("Questo account non è in BLOG_ADMIN_EMAILS")
        return 1

    for i, post in enumerate(posts, 1):
        path = args.folder / post["file"]
        with path.open("rb") as fh:
            r = session.post(
                f"{base}/api/blog/admin/upload",
                files={"file": (path.name, fh, "image/jpeg")},
                data={"caption": post["caption"], "publish": "true" if post["publish"] else "false"},
            )
        stato = "pubblicato" if post["publish"] else "bozza"
        print(f"[{i}/{len(posts)}] {post['file']}: {'ok, ' + stato if r.status_code == 201 else 'ERRORE ' + r.text}")
        time.sleep(0.2)  # così published_at rispetta l'ordine del manifest
    return 0


if __name__ == "__main__":
    sys.exit(main())
