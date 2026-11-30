# AI Influencer Studio — esecuzione locale

## Requisiti

- Python 3.11+
- Node.js 20 e Yarn 1.x
- MongoDB

## Backend

1. Copia `backend/.env.example` in `backend/.env`.
2. Inserisci `MONGO_URL`, `DB_NAME` ed `EMERGENT_LLM_KEY`.
3. Installa le dipendenze con `pip install -r backend/requirements.txt`.
   Il pacchetto `emergentintegrations` non è su PyPI: installalo dall'indice Emergent
   (`pip install emergentintegrations --extra-index-url https://d33sy5i8bnduwe.cloudfront.net/simple/`).
4. Avvia FastAPI sulla porta `8001`.

## Test backend

Da `backend/`: `python -m pytest`. I test su prompt, video e API usano un database in
memoria e servizi simulati, quindi non consumano credito. I test in
`test_scoped_new_features.py` girano solo se `REACT_APP_BACKEND_URL` punta a un server avviato.

## Frontend

1. Copia `frontend/.env.example` in `frontend/.env`.
2. Esegui `yarn install` nella cartella `frontend`.
3. Avvia con `yarn start`.

Il browser richiede di scegliere la cartella locale al primo salvataggio. Seleziona
`C:\Users\giakc\OneDrive\Immagini`; i salvataggi successivi potranno riutilizzare
l'autorizzazione della cartella.
## Generatore di Reel (server MCP locale)

La cartella `reel-mcp/` contiene un server MCP che genera Reel 9:16 gratis sul PC
(edge-tts + Pexels/Pixabay/foto locali + FFmpeg). Installazione e configurazione in
Claude Desktop e Claude Code: [`reel-mcp/README.md`](reel-mcp/README.md).
