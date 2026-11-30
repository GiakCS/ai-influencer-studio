---
name: fanvue-api
description: Use when a task touches Fanvue in any way - publishing, scheduling or reading posts, uploading media to the vault, Fanvue OAuth 2.0 with PKCE and refresh tokens, the Fanvue CLI or MCP server, webhooks and signatures, scopes, rate limits, AI-content disclosure rules, or any call to api.fanvue.com, auth.fanvue.com or mcp.fanvue.com. Also when the user says "Fanvue", "pubblica su Fanvue", "collega Fanvue", or edits the fanvue_url setting of the blog.
---

# Fanvue

Fanvue è la piattaforma di abbonamenti per creator dove Camilla ha (o avrà) il suo profilo. Questa skill
raccoglie ciò che la documentazione ufficiale dice davvero, le scelte di design che ne derivano e le regole
da rispettare. **Verificata il 2026-11-30** contro l'OpenAPI di Fanvue (header di versione `2025-06-26`).

## Come usare questa skill

1. Leggila **prima** di scrivere codice o di proporre un design che tocchi Fanvue.
2. I dettagli esatti (OAuth, scope, rate limit, webhook, errori, schemi) stanno in `reference.md`, nella stessa cartella.
3. **La fonte autorevole è l'OpenAPI di Fanvue, non questa skill.** Se tocchi un endpoint, riverificalo
   (sezione *Come ri-verificare*). Se trovi una differenza, correggi la skill nello stesso commit.
4. Le informazioni su Fanvue trovate con i motori di ricerca o nei blog sono spesso vecchie o sbagliate (vedi
   *Errori frequenti*). Fidati solo di `api.fanvue.com/docs` e `legal.fanvue.com`.

## Stato oggi nel progetto

Fanvue è **solo un link**: il campo `fanvue_url` (impostazioni del blog in `web/backend/app/blog.py`, mostrato
da `SocialLinks.jsx`, modificato da `AdminSettings.jsx`). Nessuna chiamata API, nessuna credenziale.

## Le quattro strade (scegli prima di scrivere codice)

Non esistono chiavi API: ogni accesso passa da OAuth 2.0, cioè da un utente che autorizza nel browser.
Per questo le strade sono quattro, dalla più semplice alla più complessa. È la stessa scelta fatta per Instagram
(*"un clic per post" contro "pubblicazione automatica"*): chiedi all'utente quale serve davvero.

| Strada | Cosa serve | Pubblica da sola? | Sul server (Railway)? |
|---|---|---|---|
| **A. Manuale** | Niente. Carichi foto e didascalia dal sito o dall'app di Fanvue. | No | n/a |
| **B. CLI** `@fanvue/cli` | `npm i -g @fanvue/cli`, poi `fanvue login --write` nel browser dello stesso PC. Pubblica con `fanvue vault media upload <file>` e `fanvue posts create ... --yes`. | Con uno script o un'attività pianificata **sul tuo PC** | **No** (non provato): la sessione sta nel credential store del sistema operativo e il login richiede un browser sulle porte locali 8787-8789 |
| **C. Server MCP** `https://mcp.fanvue.com/mcp` | `claude mcp add --transport http Fanvue https://mcp.fanvue.com/mcp`, poi `/mcp` → Fanvue → *Authenticate*. Poi: "pubblica questa foto con questa didascalia". | Quando lo chiedi tu a Claude | No |
| **D. App OAuth nostra** nel backend | App creata su `https://www.fanvue.com/dev`, Client ID e Secret, URI di reindirizzamento, PKCE, token cifrati, rinnovo a rotazione | **Sì**, anche dallo scheduler del blog | Sì |

Cosa implica ciascuna:

- **A** non ha costi né rischi. Fanvue non documenta un menu di condivisione come quello di Instagram.
- **B** e **C** non richiedono di registrare un'app né di gestire credenziali nel progetto. Agiscono sul profilo
  **vero** (nessun sandbox). La CLI vuole `--yes` per ogni scrittura, e anche `--confirm <handle>` per alcune
  modifiche visibili ai fan (prezzo dell'abbonamento, promozioni, messaggi di massa); con `--dry-run` stampa la
  richiesta senza inviarla. Il server MCP agisce sul profilo vero: si chiede prima una bozza e si approva.
- **D** è l'unica che permette la pubblicazione automatica dal server, ma porta con sé tutta la complessità che
  per Instagram è stata scartata: confidential client con Client Secret, PKCE S256, refresh token **monouso a
  rotazione**, salvataggio cifrato dei token, un solo rinnovo alla volta. Per un solo account resta comunque
  più lavoro del valore che dà, a meno che l'automazione sia davvero richiesta.

## Regole che non si negoziano

- **Niente chiavi API né token personali.** Solo OAuth 2.0 con PKCE (S256). Il client è *confidential*:
  il Client Secret vale sempre e si manda con `client_secret_basic` (header `Authorization: Basic`).
- **Ogni chiamata**: `Authorization: Bearer <access_token>` e `X-Fanvue-API-Version: 2025-06-26`.
- **Base URL** `https://api.fanvue.com`. **Lavoro nuovo = prefisso `/v1/`** (`https://api.fanvue.com/v1/...`).
  Gli stessi percorsi senza prefisso sono l'API precedente (stesso budget di rate limit).
- **I soldi sono in centesimi di dollaro** (interi): 4,99 $ = `499`. Il prezzo minimo di un post a pagamento è `300`.
- **Date** in ISO 8601, UTC.
- **Paginazione `/v1`**: `cursor` opaco più `size` (1-50, predefinito 15) o `limit`; si legge `{data, nextCursor, total}`
  finché `nextCursor` non è `null`. Mai `page` su `/v1`. Con i cursori un elemento può comparire due volte: deduplica per `uuid`.
- **Rate limit**: 200 richieste ogni 60 secondi per utente e per app, e al massimo **6 richieste contemporanee**.
  Su `429` aspetta i secondi di `Retry-After`. Non ritentare mai senza modifiche `400, 402, 403, 404, 409, 410, 413`.
  Su `401` rinnova il token e riprova **una volta**; un secondo `401` è definitivo.
- **Nessun sandbox**: ogni chiamata agisce sul profilo vero. Mai provare scritture sul profilo di Camilla (vedi *Come testare*).
- I post hanno il campo **`text`** (max 5000), non `caption`. `caption` esiste solo sui file multimediali.

## Ricetta: pubblicare una foto (strada D, API v1)

Scope: `write:media`, `read:media`, `write:post`. Ordine obbligato, perché un post con un file ancora in
elaborazione arriva ai fan prima che si possa aprire:

1. `POST /v1/media/uploads` con `{name, filename, mediaType: "image", sizeBytes}` → `mediaUuid`, `uploadId`, `partSize`, `maxParts`, `totalParts`.
2. `GET /v1/media/uploads/{uploadId}/parts/urls?from=1&to=N` → URL firmati e a scadenza breve (N = `ceil(sizeBytes / partSize)`).
3. `PUT` dei **byte grezzi** di ogni pezzo sull'URL firmato, **senza** header `Authorization`, conservando l'header `ETag` della risposta (con le virgolette).
4. `PATCH /v1/media/uploads/{uploadId}` con `{"parts": [{"PartNumber": 1, "ETag": "..."}]}` (chiavi **PascalCase**). Risponde `{"status": "processing"}`.
5. `GET /v1/media/{mediaUuid}` finché `status` è `ready` (oppure `error`, e allora si legge `errorReason`).
6. `POST /v1/posts` con `{text, mediaUuids: [mediaUuid], audience}`. Risponde `201` ma **senza** `mediaUuids`: per
   confermare l'allegato si rilegge il post con `GET /v1/posts/{uuid}`.

```python
import asyncio
import math

import httpx

API = "https://api.fanvue.com/v1"
VERSION = {"X-Fanvue-API-Version": "2025-06-26"}


async def publish_photo(token: str, jpeg: bytes, text: str) -> str:
    """Carica un JPEG e lo pubblica come post per gli abbonati. Restituisce l'uuid del post."""
    auth = {**VERSION, "Authorization": f"Bearer {token}"}
    async with httpx.AsyncClient(timeout=30) as http:
        # 1. Fanvue ci dice quanto grandi devono essere i pezzi: non assumere un valore fisso
        r = await http.post(f"{API}/media/uploads", headers=auth, json={
            "name": "foto-blog", "filename": "foto.jpg", "mediaType": "image", "sizeBytes": len(jpeg)})
        r.raise_for_status()
        session = r.json()
        size, upload_id = session["partSize"], session["uploadId"]

        # 2. URL firmati per tutti i pezzi, in una sola chiamata
        r = await http.get(f"{API}/media/uploads/{upload_id}/parts/urls", headers=auth,
                           params={"from": 1, "to": math.ceil(len(jpeg) / size)})
        r.raise_for_status()

        # 3. PUT dei byte grezzi SENZA Authorization (l'URL è già firmato); l'ETag serve al passo 4
        parts = []
        for item in r.json()["parts"]:
            n = item["partNumber"]
            put = await http.put(item["url"], content=jpeg[(n - 1) * size: n * size])
            put.raise_for_status()
            parts.append({"PartNumber": n, "ETag": put.headers["ETag"]})

        # 4. Chiusura dell'upload: da qui Fanvue elabora il file
        r = await http.patch(f"{API}/media/uploads/{upload_id}", headers=auth, json={"parts": parts})
        r.raise_for_status()

        # 5. Si attende "ready": allegare prima significa mostrare ai fan un file non ancora apribile
        for _ in range(60):
            r = await http.get(f"{API}/media/{session['mediaUuid']}", headers=auth)
            r.raise_for_status()
            media = r.json()
            if media["status"] == "ready":
                break
            if media["status"] == "error":
                raise RuntimeError(f"Fanvue ha rifiutato la foto: {media.get('errorReason')}")
            await asyncio.sleep(1.5)
        else:
            raise TimeoutError("La foto è ancora in elaborazione: riprova più tardi")

        # 6. Il post. `audience` è l'unico campo obbligatorio
        r = await http.post(f"{API}/posts", headers=auth, json={
            "text": text, "mediaUuids": [session["mediaUuid"]], "audience": "subscribers"})
        r.raise_for_status()
        return r.json()["uuid"]
```

Il frammento non gestisce `429`, `401` e i tentativi ripetuti: aggiungili come da `reference.md`, sezione *Errori*.
`httpx` oggi è nei requisiti **solo di test** (`web/backend/requirements.txt`): se il codice va in produzione, spostalo tra
quelli di runtime.

## Conformità: si controlla prima di pubblicare

Dalla *API Access & Usage Policy* e dalle *Community Guidelines* (sezione D) di Fanvue. L'account di Camilla è un
personaggio generato con l'IA, quindi queste regole si applicano a ogni post.

- **Dichiarare che è IA.** Ogni foto o video generato o modificato con l'IA deve avere una dichiarazione "chiara e
  ben visibile" (filigrana, didascalia, messaggio o testo nel profilo). Chi pubblica via API deve applicarla o
  mantenerla e non può toglierla. → il `text` di ogni post deve dirlo.
- **Badge "AI Generated".** Fanvue lo mostra per gli account con `isAiCreator: true` (campo di sola lettura in
  `GET /v1/users/me`). L'API non documenta come si imposta: si verifica con Fanvue. Fuori da Fanvue, mostrare la stessa dichiarazione.
- **Nessun soggetto che somigli a un minorenne.** Le persone generate non devono assomigliare a under 18; né un
  disclaimer né il testo del prompt cambiano il giudizio sull'aspetto. Controllare prompt e foto prima di pubblicare.
- **Nessuna persona reale** riprodotta (volto o voce) senza consenso documentato.
- **Chat con l'IA** (se mai): solo con l'autorizzazione del creator, con possibilità di sospenderla in qualsiasi
  momento, e senza negare di essere un'IA a chi lo chiede sul serio.
- **Vietato**: automatizzare il sito o le app di Fanvue fuori dall'API (niente browser automation), bot che si
  fingono fan, messaggi di massa non richiesti, usare i dati di Fanvue per addestrare modelli di IA.
- **Contenuti**: il testo dei post è controllato per linguaggio vietato e rifiutato con `400` se non passa.

## Segreti e sicurezza

- Client Secret, access token e refresh token **solo lato server**: il Secret in variabili d'ambiente, i token
  cifrati a riposo (per esempio con Fernet della libreria `cryptography`, che oggi non è nei requisiti). Mai nel
  frontend, mai nei log, mai su Git. La policy di Fanvue lo richiede esplicitamente (sezione 10.2).
- Il Client Secret si vede **una volta sola** alla creazione dell'app; `Reset secret` invalida subito il vecchio.
- Il refresh token è **monouso**: a ogni rinnovo ne arriva uno nuovo e va salvato subito. Riusare quello vecchio
  oltre la breve finestra di tolleranza **revoca tutte** le autorizzazioni e costringe a ripetere il consenso.
  Quindi i rinnovi vanno serializzati (un lucchetto): due rinnovi paralleli possono rompere il collegamento.
  Se la risposta di un rinnovo si perde o va in timeout, si ripresenta **subito** lo stesso token (aspettare oltre la
  finestra e riprovare spezza la catena). Davanti a `invalid_grant` non si ritenta: si rifà l'autorizzazione.
  Più istanze del server sullo stesso token senza coordinamento sono vietate: l'app Railway resta a **una sola istanza**.
- Richiedere solo gli scope necessari. `openid` e `offline_access` sono sempre aggiunti.
- Le firme dei webhook (`X-Fanvue-Signature`) si verificano sui byte grezzi prima di leggere il corpo.

## Come testare

- **Mai** scritture di prova sul profilo di Camilla. Fanvue consiglia un secondo account creator con un'altra email.
- Nei test automatici si simula Fanvue con `httpx.MockTransport`: un finto server nel processo, senza rete e
  senza credenziali. `httpx` è già nei requisiti di test.
- Con la CLI, `--dry-run` stampa la richiesta senza inviarla.
- Per i webhook c'è `POST /v1/webhooks/test` (30 richieste al minuto); gli id nei dati di prova iniziano con `TEST-`.
- Con un'integrazione nuova: prima un test che fallisce, poi il codice (skill `test-driven-development`).

## Come ri-verificare (e quando aggiornare questa skill)

```bash
mkdir -p /tmp/fanvue && curl -sS -o /tmp/fanvue/openapi-v1.json https://api.fanvue.com/docs/openapi-v1.json
python3 -I .claude/skills/fanvue-api/scripts/fanvue_spec.py verify /tmp/fanvue/openapi-v1.json   # la skill è ancora vera?
python3 -I .claude/skills/fanvue-api/scripts/fanvue_spec.py show   /tmp/fanvue/openapi-v1.json "POST /v1/posts"
python3 -I .claude/skills/fanvue-api/scripts/fanvue_spec.py paths  /tmp/fanvue/openapi-v1.json posts media
```

`verify` esce con codice 1 se endpoint, scope o campi citati qui non corrispondono più. Altre fonti ufficiali:
`https://api.fanvue.com/docs/skill.md` (scritta da Fanvue), `https://api.fanvue.com/docs/llms.txt` (indice di tutte le pagine
in testo semplice) e il *changelog* (`/docs/changelog`) per il valore attuale dell'header di versione.

## Errori frequenti

| Si pensa | In realtà |
|---|---|
| "Basta una chiave API" (lo dicono alcuni blog e vecchi articoli) | Non esistono: né chiavi né token personali. Solo OAuth con PKCE (la policy, sezione 1.1, lo scrive). |
| "Serve la verifica d'identità (KYC) per creare un'app" | La documentazione non lo dice: serve un account creator o agenzia con email verificata. |
| "Il limite è 100 richieste al minuto" | 200 ogni 60 secondi, per utente e per app (pagine *Rate limits* e *API conventions*). Alcune fonti di terzi citano ancora 100. |
| "L'upload va a `/media/uploads/...` e basta" | Su `/v1` i percorsi hanno il prefisso `/v1`. Le rotte per l'utente stesso esistono (scope solo `write:media`); quelle sotto `/creators/{id}` sono per le agenzie. |
| "Il post ha `caption`" | Ha `text`. |
| "Il `201` della creazione conferma il file allegato" | Non contiene `mediaUuids`: rileggi il post. |
| "Si allega subito dopo il `PATCH` di chiusura" | Prima si attende `status: "ready"`. |
| "L'`ETag` va ripulito dalle virgolette" | Si rimanda così com'è arrivato. |
| "I prezzi sono in euro/dollari" | Sono centesimi di dollaro, interi. |
| "Fanvue ha un ambiente di prova" | No. Ogni chiamata è reale. |

## Dubbi aperti (non documentati, non indovinare)

Formati e dimensioni accettati per le **immagini** (c'è solo il limite generale di 1,5 GiB e `errorReason: unsupported_format`);
durata di access e refresh token e finestra di tolleranza della rotazione; valore attuale della versione predefinita
dell'API; come si imposta `isAiCreator`; se un post pubblicato può cambiare prezzo o media; scadenza degli URL firmati
("un tempo limitato"); numero di tentativi e tempi dei webhook. Se uno di questi diventa decisivo, chiedi a Fanvue
o provalo su un account di prova, e poi scrivi qui la risposta.
