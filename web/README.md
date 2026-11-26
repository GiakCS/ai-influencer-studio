# AI Influencer Studio — versione web

Versione solo sito web, separata dall'app per smartphone (cartelle `backend/` e `frontend/`
nella radice, che restano invariate). Nessuna dipendenza da Emergent: foto con Google Gemini,
video con fal.ai, pagamenti con Stripe, accesso con email e password.

```
web/
  backend/    API FastAPI (serve anche il sito compilato)
  frontend/   sito React (Vite + Tailwind)
  start.ps1   avvio su Windows con un comando
```

## Blog di Camilla

Il sito pubblico è il blog (ricostruito fuori da Emergent), lo Studio è in `/studio`.

| Indirizzo | Cosa |
|---|---|
| `/` | diario con le foto pubblicate |
| `/post/:id` | singolo post |
| `/about` | ritratto (cover del personaggio), bio e link |
| `/admin` | bozze da approvare, pubblicati, "Genera 10 ora", carica foto |
| `/admin/impostazioni` | nome, frase, bio, città, link, ID personaggio |
| `/studio` | lo Studio (richiede abbonamento) |

L'admin non usa più un PIN nel browser: si accede con email e password e il server controlla che
l'email sia in `BLOG_ADMIN_EMAILS`. Primo avvio: registrati con la tua email, aggiungila a
`BLOG_ADMIN_EMAILS`, poi metti `REGISTRATION_DISABLED=true`.

Generazione: ogni giorno alle `BLOG_DAILY_HOUR` (fuso `BLOG_TIMEZONE`) vengono create
`BLOG_DAILY_COUNT` bozze se `BLOG_SCHEDULER_ENABLED=true`. Ogni bozza = scena di vita a Roma
(`app/blog_gen.py`) + foto Gemini con la cover del personaggio come riferimento + didascalia Gemini.

## Deploy su Railway

1. **Database**: in Railway *New → Database → MongoDB* (oppure MongoDB Atlas M0) e copia la connection string.
2. **Servizio**: *New → GitHub Repo* → questo repository, *Root Directory* = `web`. Railway trova
   `railway.json` e costruisce il `Dockerfile` (fase Node per il sito, fase Python per l'API).
3. **Variabili** (Settings → Variables): `MONGO_URL`, `APP_URL=https://<dominio>.up.railway.app`,
   `JWT_SECRET` (stringa casuale lunga), `GEMINI_API_KEY`, `BLOG_ADMIN_EMAILS`,
   `BLOG_SCHEDULER_ENABLED=true`, `BILLING_DISABLED=true` se lo Studio non deve vendere abbonamenti.
4. **Dominio**: Settings → Networking → *Generate Domain* (o il tuo dominio con CNAME).
5. Ogni push sul branch collegato rifà build e deploy; il controllo di salute è `GET /api/health`.

Tieni **una sola istanza** (`numReplicas: 1`): lo scheduler e il rate limit vivono nel processo.

## Cosa serve (una volta sola)

| Cosa | Dove | Note |
|---|---|---|
| Python 3.11+ | `winget install Python.Python.3.12` | |
| Node.js 20+ | `winget install OpenJS.NodeJS.LTS` | |
| MongoDB | [MongoDB Atlas](https://www.mongodb.com/atlas) piano M0 gratuito, oppure `winget install MongoDB.Server` | Con Atlas copi la *connection string* in `MONGO_URL` e consenti il tuo IP |
| Chiave Gemini | [aistudio.google.com/apikey](https://aistudio.google.com/apikey) | foto |
| Chiave fal.ai | [fal.ai/dashboard/keys](https://fal.ai/dashboard/keys) + un po' di credito | video |
| Stripe | [dashboard.stripe.com](https://dashboard.stripe.com) in **modalità test** | chiave `sk_test_...` |

Le chiavi vanno **solo** nel file `web/backend/.env`, che non viene mai salvato su Git.

## Avvio su Windows

Dalla cartella `web`, nel terminale di VS Code:

```powershell
.\start.ps1
```

- La prima volta crea `backend\.env` e lo apre nel Blocco note: inserisci le chiavi, salva e rilancia `.\start.ps1`.
- Le volte successive installa ciò che manca, compila il sito e lo avvia su **http://localhost:8000**.

Se PowerShell blocca lo script: `Set-ExecutionPolicy -Scope CurrentUser RemoteSigned` (una volta sola).

## Provare il pagamento (modalità test)

1. Registrati sul sito: vieni portata alla pagina **Abbonamento**.
2. *Abbonati con Stripe* → nella pagina Stripe usa la carta `4242 4242 4242 4242`, una data futura qualsiasi, CVC `123`.
3. Al ritorno il sito verifica il pagamento direttamente con Stripe e sblocca lo studio.

Per *Gestisci o disdici* (pagina Account) attiva una volta il portale clienti in Stripe:
**Impostazioni → Billing → Customer portal → Save** (in modalità test).

In locale non serve il webhook: rinnovi e disdette vengono letti da Stripe quando servono.
Per riceverli in tempo reale installa la [Stripe CLI](https://docs.stripe.com/stripe-cli) e lancia
`stripe listen --forward-to localhost:8000/api/billing/webhook`, poi copia il `whsec_...` in `STRIPE_WEBHOOK_SECRET`.

Per provare solo foto e video senza pagare: `BILLING_DISABLED=true` nel `.env`.

## Limiti e costi

Ogni abbonato ha un tetto mensile (`MONTHLY_PHOTO_LIMIT`, `MONTHLY_VIDEO_LIMIT`, predefiniti 40 foto
e 4 video). Una nuova modella consuma 1 foto per la copertina + fino a 10 foto iniziali. Le
generazioni non riuscite vengono restituite. Prima di andare online controlla i prezzi correnti
di Gemini e fal.ai e regola i limiti in modo che restino sotto i 5 € al mese per utente.

## Sviluppo

```powershell
# terminale 1 – API con ricarica automatica
cd web\backend; .\.venv\Scripts\python -m uvicorn app.main:app --reload --port 8000
# terminale 2 – sito con ricarica automatica su http://localhost:5173
cd web\frontend; npm run dev
```

Test del backend (database in memoria, nessuna chiamata reale):

```powershell
cd web\backend; .\.venv\Scripts\python -m pytest
```

## Prima di mettere online

- Stripe in modalità reale, webhook configurato su `https://<dominio>/api/billing/webhook`.
- `APP_URL` con `https://` (attiva i cookie sicuri) e un `JWT_SECRET` nuovo.
- Pagine Termini, Privacy e Rimborsi; verifica email e recupero password.
