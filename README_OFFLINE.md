# AI Influencer Studio — esecuzione locale

## Requisiti

- Python 3.11+
- Node.js 20 e Yarn 1.x
- MongoDB

## Backend

1. Copia `backend/.env.example` in `backend/.env`.
2. Inserisci `MONGO_URL`, `DB_NAME` ed `EMERGENT_LLM_KEY`.
3. Installa le dipendenze con `pip install -r backend/requirements.txt`.
4. Avvia FastAPI sulla porta `8001`.

## Frontend

1. Copia `frontend/.env.example` in `frontend/.env`.
2. Esegui `yarn install` nella cartella `frontend`.
3. Avvia con `yarn start`.

Il browser richiede di scegliere la cartella locale al primo salvataggio. Seleziona
`C:\Users\giakc\OneDrive\Immagini`; i salvataggi successivi potranno riutilizzare
l'autorizzazione della cartella.