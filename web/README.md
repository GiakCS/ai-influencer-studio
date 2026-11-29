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

Tutto si configura dal pannello di Railway: il vecchio file `railway.json` (Config as Code) è
deprecato e i servizi nuovi non lo leggono più.

1. **Servizio del sito**: *New Project → Deploy from GitHub repo* → questo repository, branch `main`.
   Se il repository non compare, autorizza la GitHub App di Railway su di esso
   (github.com/settings/installations → Railway → *Only select repositories*).
2. **Database**: nello stesso progetto *+ Create → Database → MongoDB*. Il modello crea il servizio
   e il suo volume montato su `/data/db`. Porta il volume a **5 GB** (clic sul volume → *Live Resize*):
   MongoDB rifiuta di creare indici con meno di 500 MB liberi (`OutOfDiskSpace`).
3. **Impostazioni del servizio del sito** (*Settings*):
   - *Source → Root Directory* = `web` (senza, Railpack non sa cosa costruire);
   - *Railway Config File*: vuoto. Railway usa da solo il `Dockerfile` in `web/`
     (fase Node per il sito, fase Python per l'API);
   - *Deploy → Healthcheck Path* = `/api/health`;
   - *Networking → Generate Domain*, porta **8080** (Railway passa `PORT=8080` al container).
4. **Variabili** del servizio del sito (*Variables → Raw Editor*):
   ```
   MONGO_URL=${{MongoDB.MONGO_URL}}
   APP_URL=https://<dominio>.up.railway.app
   JWT_SECRET=<python -c "import secrets; print(secrets.token_urlsafe(48))">
   GEMINI_API_KEY=<chiave>
   BLOG_ADMIN_EMAILS=<tua email>
   BILLING_DISABLED=true
   BLOG_SCHEDULER_ENABLED=false
   ```
   `${{MongoDB.MONGO_URL}}` è un riferimento al servizio del database: se il servizio ha un altro
   nome, scrivi `${{` e scegli dall'elenco. Non creare una variabile `PORT`.
   Poi premi **Apply changes / Deploy**: finché le modifiche restano "staged" il deploy non le vede.
5. **Verifica**: nei Deploy Logs `Application startup complete` e `Uvicorn running on http://0.0.0.0:8080`;
   `GET /api/health` risponde `{"ok":true}`. Su Railway l'app si ferma subito con
   `Variabili mancanti su questo servizio: ...` se manca `MONGO_URL`, `APP_URL` o `JWT_SECRET`.
6. **Primo accesso**: registrati con l'email di `BLOG_ADMIN_EMAILS`, poi aggiungi
   `REGISTRATION_DISABLED=true`. Accendi `BLOG_SCHEDULER_ENABLED=true` dopo aver collegato il personaggio.

Ogni push sul branch collegato rifà build e deploy. Se cambi dominio aggiorna `APP_URL`: il server
accetta login e modifiche solo da quell'origine (protezione CSRF).

Tieni **una sola istanza** (è già il valore predefinito): lo scheduler e il rate limit vivono nel processo.

### Password dimenticata

Il sito non ha ancora il recupero via email. Per reimpostare una password (anche quella admin):

1. Installa una volta la CLI: `npm install -g @railway/cli`, poi `railway login`.
2. In Railway clic destro sul servizio del sito → **Copy SSH Command** e incollalo nel terminale.
3. Dentro il container: `python scripts/reset_password.py tua@email.it` (chiede due volte la nuova password).

L'avviso `JWT_SECRET non impostato` che può comparire durante lo script è innocuo: lo script non usa le sessioni.

## Instagram

Dal pannello admin (`/admin/collegamenti`) colleghi l'account Instagram di Camilla e poi, nella scheda
**Pubblicati**, ogni post ha il pulsante *Pubblica su Instagram*. Si usa l'**API di Instagram con login
Instagram** (non serve una Pagina Facebook).

**Una volta sola, su Instagram e Meta:**

1. Nell'app Instagram: *Impostazioni → Tipo di account → Passa a un account professionale* (Creator).
2. Su [developers.facebook.com/apps](https://developers.facebook.com/apps) → *Crea app* → caso d'uso
   *Gestisci messaggi e contenuti su Instagram* → *API con login Instagram*.
3. *Ruoli dell'app → Ruoli → Aggiungi persone → Tester di Instagram* con l'account di Camilla, poi accetta
   l'invito dall'app Instagram (*Impostazioni → App e siti web → Inviti per tester*). Finché l'app usa solo
   account con un ruolo non serve la verifica dell'app (App Review).
4. In *Configura l'accesso aziendale (business login)* aggiungi come URI di reindirizzamento OAuth:
   `https://camillawiththeflowers.up.railway.app/api/integrations/instagram/callback`
   (è `APP_URL` + `/api/integrations/instagram/callback`; la pagina Collegamenti lo mostra e lo copia).
5. Copia *ID app di Instagram* e *Chiave segreta app di Instagram* (non quelli dell'app Facebook).

**Su Railway** (*Variables*, poi *Apply changes*):
```
INSTAGRAM_APP_ID=<ID app di Instagram>
INSTAGRAM_APP_SECRET=<chiave segreta app di Instagram>
```

**Come funziona:**

- Collega: il server firma uno `state` (JWT, 10 minuti) e apre `instagram.com/oauth/authorize` con i soli
  permessi `instagram_business_basic` e `instagram_business_content_publish`. Al ritorno scambia il `code`
  con un token breve e poi con uno da 60 giorni, salvato **cifrato** (Fernet, chiave derivata da
  `JWT_SECRET`) nella collezione `integrations`. Se cambi `JWT_SECRET` basta ricollegare.
- Il token si rinnova da solo quando pubblichi (al massimo una volta al giorno): se non pubblichi nulla
  per 60 giorni scade e va ricollegato.
- Pubblica: Instagram scarica la foto da `/api/integrations/instagram/media/<id>.jpg`, una copia
  ritagliata al centro in 4:5 (le foto generate sono 3:4, che il feed rifiuta). Il post riceve
  l'etichetta *Info AI* (`is_ai_generated=true`). Funziona solo per post già pubblicati sul blog, una
  volta per post; le foto in stile *Sexy* sono rifiutate dal server. Limite Meta: 100 post ogni 24 ore.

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
