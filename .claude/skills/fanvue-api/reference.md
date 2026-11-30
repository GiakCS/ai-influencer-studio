# Fanvue: riferimento dettagliato

Verificato il 2026-11-30. Fonti: OpenAPI `/v1` (`https://api.fanvue.com/docs/openapi-v1.json`), pagine di
`https://api.fanvue.com/docs`, `https://legal.fanvue.com/api-policy` e `/community-guidelines`.
Dove la specifica e una pagina discordano, vince la specifica. Per ricontrollare: `scripts/fanvue_spec.py`.

Indice: [1 OAuth](#1-oauth-20) · [2 Scope](#2-scope) · [3 Convenzioni](#3-convenzioni-intestazioni-versioni-errori) ·
[4 Rate limit](#4-rate-limit) · [5 Media](#5-media-e-upload) · [6 Post](#6-post) · [7 Profilo e badge IA](#7-profilo-e-badge-ia) ·
[8 Webhook](#8-webhook) · [9 CLI e MCP](#9-cli-e-server-mcp) · [10 Policy](#10-regole-della-policy) ·
[11 Mappa della documentazione](#11-mappa-della-documentazione) · [12 Contraddizioni risolte](#12-contraddizioni-risolte)

## 1. OAuth 2.0

Solo *authorization code* con PKCE. Nessun *client credentials*, nessuna chiave API, nessun token personale.
L'app è un *confidential client* (registrato con `client_secret_basic`).

| Cosa | Valore |
|---|---|
| Autorizzazione | `https://auth.fanvue.com/oauth2/auth` |
| Token e rinnovo | `https://auth.fanvue.com/oauth2/token` |
| Area sviluppatori | `https://www.fanvue.com/dev` (account creator o agenzia con email verificata; gli account fan non possono) |
| Tipo di app | per un nostro script: **API only** (non serve dominio né manifest) |
| Credenziali | Client ID e Client Secret, mostrati **una volta** alla creazione; `Reset secret` (scheda *Authentication*) invalida subito il vecchio |

**Richiesta di autorizzazione** (redirect del browser): `client_id`, `redirect_uri`, `response_type=code`, `scope`
(separati da spazio), `state` (almeno **32** caratteri casuali, da verificare al ritorno), `code_challenge`,
`code_challenge_method=S256`. Il *verifier* è una stringa casuale di **43-128** caratteri; la *challenge* è
`Base64URL(SHA-256(verifier))`. Vanno sempre inclusi `openid`, `offline_access` e `offline`.

**Scambio del codice** (`POST` al token endpoint, `Content-Type: application/x-www-form-urlencoded`):
header `Authorization: Basic base64(client_id:client_secret)`; corpo `grant_type=authorization_code`, `code`
(monouso), `redirect_uri` (identico a quello dell'autorizzazione), `code_verifier`.
**Credenziali nel corpo** (`client_secret_post`) → `invalid_client`.

**Risposta**: `access_token`, `refresh_token`, `id_token` (con `openid`), `token_type`, `expires_in` (secondi), `scope`
(può essere più stretto di quanto richiesto: controllalo).

**Rinnovo**: stesso endpoint e stessa autenticazione Basic, corpo `grant_type=refresh_token` e `refresh_token`.
- Il refresh token è **monouso e ruota a ogni rinnovo**: la risposta ne contiene uno nuovo, da salvare **prima** di
  qualsiasi altra cosa, insieme al nuovo access token.
- Una breve **finestra di tolleranza** assorbe un ritentativo o una corsa. Presentare un token già ruotato **dopo** la finestra
  attiva il *reuse detection*: tutti i refresh token di quell'autorizzazione vengono invalidati e il rinnovo fallisce con
  `invalid_grant`. Gli access token già emessi funzionano fino alla scadenza; poi l'utente è fuori e l'unico rimedio è
  l'intero flusso di consenso.
- Regole: sovrascrivi il token salvato a ogni rinnovo; **serializza** i rinnovi con un lucchetto; se la risposta si perde o
  va in timeout **ripresenta subito lo stesso token**; non far girare più processi sullo stesso token senza coordinarli;
  su `invalid_grant` non ritentare, rifai l'autorizzazione.
- Rinnova con **5-10 minuti di anticipo**. Su `401` di una chiamata API: rinnova e riprova **una** volta; un secondo `401` è definitivo.
- **Non documentati**: durata di access e refresh token, lunghezza della finestra di tolleranza.

**URI di reindirizzamento**: devono coincidere esattamente con uno registrato nella scheda *Authentication* (o in `oauth.redirectUris`
del manifest). `https` su qualsiasi host, oppure `http` solo su `localhost`, `127.0.0.1`, `[::1]`. Devono stare su domini che controlli (policy 5.1.8).
Aggiungere uno scope in seguito obbliga ogni utente a riautorizzare.

**Errori del token endpoint**: `invalid_client` (credenziali nel corpo o Secret sbagliato/resettato), `invalid_request` (URI non registrato),
`invalid_grant` (codice scaduto/già usato, verifier errato, catena di refresh rotta).

Per un nostro backend Python la libreria di Fanvue (`@fanvue/builder-sdk`, TypeScript) non si usa: il flusso si scrive a mano
seguendo la *Implementation guide* (`/docs/authentication/implementation-guide`), che include anche un client che serializza i rinnovi.

## 2. Scope

Fanvue concede solo il sottoinsieme che il tipo di account può usare; gli altri sono scartati in silenzio (se non resta nulla: `access_denied`).

| Scope | Permette | Account |
|---|---|---|
| `read:self` | profilo e impostazioni proprie (`GET /v1/users/me`) | fan, creator, agenzia |
| `read:creator` / `write:creator` | leggere / modificare profilo e dati del creator | creator, agenzia |
| `read:post` / `write:post` | leggere / creare, modificare, eliminare post | creator, agenzia |
| `read:media` / `write:media` | leggere / caricare, modificare, gestire media (e cartelle del vault) | fan, creator, agenzia |
| `read:chat` / `write:chat` | leggere / inviare messaggi | fan, creator, agenzia |
| `read:fan` | dati dei fan | creator, agenzia |
| `read:insights` | analisi e guadagni | creator, agenzia |
| `read:tracking_links` / `write:tracking_links` | link di tracciamento | creator, agenzia |
| `read:experience` / `write:experience` | esperienze per fan (App Store) | fan, creator, agenzia |
| `read:agency` / `write:agency` | agenzia e team | amministratore di agenzia |
| `openid`, `offline_access`, `offline` | di sistema; `offline_access` dà il refresh token | sempre |

Per **pubblicare una foto**: `write:media`, `read:media`, `write:post` (più `read:self` per controllare l'account). Per creare un webhook:
`read:self` più lo scope di ogni evento. Uno scope mancante dà `403` con `{"error": "Insufficient scopes"}` (non conta nel rate limit).

## 3. Convenzioni: intestazioni, versioni, errori

- `Authorization: Bearer <access_token>` (un solo spazio) e `X-Fanvue-API-Version: 2025-06-26` su ogni richiesta.
  Senza header si ottiene la versione predefinita (valore non dichiarato, e si sposta); un valore sconosciuto dà `400`; una versione
  dismessa dà `410` con `nextVersion`. Le specifiche segnano l'header come obbligatorio: invialo sempre.
- Due assi indipendenti: il prefisso `/v1` (forma dell'endpoint) e l'header a data (contratto della risposta).
  Per la maggior parte degli endpoint `/v1/<percorso>` ha lo stesso corpo, gli stessi campi e gli stessi scope di `<percorso>`;
  cambiano le **liste** (da `page`+`size` a `cursor`, busta `{data, nextCursor, total}`). `/apps/*` esiste solo senza `/v1`.
- Tipi: soldi in **centesimi di dollaro** interi; date ISO 8601 UTC; `uuid` per gli identificatori.
- **Non esiste una busta d'errore unica**: `400` `{errors:[...]}` o `{error, message}` o `{message}`; `401` `{error:"Unauthorized"}`;
  `403` `{error:"Insufficient scopes"}` (o altri codici); `404` `{message}`; `410` `{error, message, nextVersion}`;
  `413` `{message}`; `429` `{error:"Too many requests", rateLimit:{...}}` con `Retry-After`; `502` `{message}`;
  `503` `{error:"Service Unavailable"}` con `Retry-After`. Non codificare la forma del corpo: ragiona sul codice di stato.

| Stato | Cosa fare |
|---|---|
| `429`, `503` | attendere `Retry-After` (su `503` senza header: backoff esponenziale) e ritentare |
| `502` | backoff con tetto |
| `401` | rinnovare il token e ritentare **una** volta |
| `400`, `402`, `403`, `404`, `409`, `410`, `413` | **non** ritentare uguale: correggere la richiesta o l'autorizzazione |

Un `403`/`404` sui percorsi `/creators/{id}/...` consuma un budget separato di richieste rifiutate ed è definitivo per quel creator.

## 4. Rate limit

- **200 richieste per finestra di 60 secondi**, per utente e per app (OAuth client). Ogni richiesta costa 1 punto; la finestra parte
  dalla prima richiesta che consuma budget. Le agenzie possono chiedere di più su Discord (`#support`), non c'è un modo self-service.
- **Concorrenza**: al massimo **6** richieste in volo; la settima riceve `429` con `Retry-After: 1`, `X-RateLimit-Scope: concurrency`
  e corpo `{"error": "Too many concurrent requests"}`.
- Limiti propri per alcuni endpoint (esempi: URL di parti per l'upload 1000 al minuto; `POST /v1/webhooks/test` 30 al minuto).
- Intestazioni: `RateLimit-Limit/Remaining/Reset` (secondi) e `X-RateLimit-Limit/Remaining/Reset` (`Reset` è un timestamp Unix),
  `X-RateLimit-Scope`, `Retry-After` sulle risposte `429`. Rallenta prima che `Remaining` arrivi a zero.
- Sondare le chat è la causa principale dei `429`: usa i webhook.
- È vietato aggirare i limiti (per esempio distribuendo il traffico su più app o account) e ignorare `Retry-After` (policy 5.1.4).

## 5. Media e upload

Un file passa per quattro stati: `created`, `processing`, `ready`, `error`. Dopo il `PATCH` di chiusura risulta `processing`
(trascodifica e moderazione); si allega a un post **solo** quando è `ready`.

**`POST /v1/media/uploads`** (scope `write:media`): corpo `name` (1-255, obbligatorio), `filename` (1-255, obbligatorio),
`mediaType` (obbligatorio: `image` | `video` | `audio` | `document`), `sizeBytes` (intero, massimo **1.610.612.736** = 1,5 GiB;
se presente la risposta ha `totalParts` esatto). Risposta `200`: `mediaUuid`, `uploadId`, `partSize` (byte di ogni pezzo tranne
l'ultimo; esempio 6.291.456), `maxParts` (esempio 256), `totalParts` (o `null` senza `sizeBytes`: calcolare `ceil(dimensione / partSize)`).
Un `mediaUuid` si può usare subito, prima della fine dell'upload.

**`GET /v1/media/uploads/{uploadId}/parts/urls?from=1&to=N`** (`write:media`): `to` è obbligatorio, `from` predefinito 1, `to` ≤ 256
(altrimenti `413`). Risposta `{partSize, parts:[{partNumber, url}]}` in ordine crescente. Gli URL scadono dopo un "tempo limitato"
(durata non dichiarata): firma solo l'intervallo che stai per inviare. Per ritentare un solo pezzo c'è
`GET /v1/media/uploads/{uploadId}/parts/{partNumber}/url` (risposta `text/plain` con l'URL).

**`PUT` sull'URL firmato**: byte grezzi (non form-data, non base64), **senza** `Authorization`; si legge l'header `ETag` della risposta.
Se i byte non sono un file leggibile del tipo dichiarato Fanvue risponde con `errorReason: unsupported_format`.

**`PATCH /v1/media/uploads/{uploadId}`** (`write:media`): corpo `{"parts":[{"PartNumber": 1, "ETag": "\"...\""}]}` (chiavi PascalCase,
`PartNumber` obbligatorio, l'ETag con le virgolette come arrivato). Risposta `200` `{status}`. Documentati solo `401/403/410/429`.

**`GET /v1/media/{uuid}`** (`read:media`; query `variants=blurred,main,thumbnail,thumbnail_gallery`, `purchasedBy`): finché non è finito
restituisce solo `uuid`, `status` (e `errorReason` se `error`); a elaborazione conclusa anche `createdAt`, `url`, `caption`, `description`,
`name`, `mediaType`, `recommendedPrice`, `variants[]` (`uuid`, `variantType`, `displayPosition`, `url`, `width`, `height`, `lengthMs`),
`tags`. Senza `variants` l'array è vuoto e non ci sono URL. Gli URL delle varianti sono a scadenza breve: salva gli id, non gli URL.
La descrizione dell'endpoint parla di stato "FINALISED", che non esiste nell'enum: si ragiona su `ready`.
`errorReason`: `unsupported_format`, `video_too_long`, `document_too_large`, `pdf_invalid`, `pdf_password_protected`,
`pdf_page_limit_exceeded`, `processing_failed`. `404` ha `code` `NOT_IN_VAULT` o `NOT_FOUND`. In alcune regioni le letture dei media
danno `403 {"error":"age_verification_required", "ageVerificationUrl"}`.

**`PATCH /v1/media/{uuid}`** (`write:media`): solo `name` (1-255), `caption` (≤ 5000), `recommendedPrice` (0-50000 centesimi);
`null` cancella, campo omesso non cambia, serve almeno un campo.

Limiti: file 1,5 GiB; **documenti** 100 MiB (controllato alla chiusura). **Formati e dimensioni delle immagini non sono documentati.**

## 6. Post

**`POST /v1/posts`** (`write:post`), `Content-Type: application/json`. Unico campo obbligatorio: `audience`.

| Campo | Tipo | Note |
|---|---|---|
| `audience` | `subscribers` \| `followers-and-subscribers` | obbligatorio |
| `text` | stringa ≤ 5000 | il testo del post (non esiste `caption`); controllato per linguaggio vietato, `400` se non passa |
| `mediaUuids` | `uuid[]` | media già `ready` |
| `mediaPreviewUuid` | `uuid` | anteprima gratuita prima dello sblocco |
| `price` | numero ≥ **300** (centesimi) | solo con media; un post con sondaggio non può avere prezzo |
| `publishAt` | data-ora ISO | futura, al massimo un anno avanti; programma il post |
| `expiresAt` | data-ora ISO | scadenza |
| `collectionUuids` | `uuid[]` | raccolte |
| `poll` | oggetto | `question` (1-300), `type` `text`\|`image`, `duration` `1h`\|`24h`\|`3d`\|`7d`, `answers` (2-4), `heroMediaUuid` |

Risposta `201`: `uuid`, `createdAt`, `text`, `price`, `mediaPreviewUuid`, `audience`, `publishAt`, `publishedAt`, `expiresAt`, `poll`
(**senza** `mediaUuids`). Un post programmato ha `publishedAt: null` finché non esce.
**`PATCH /v1/posts/{uuid}`**: tutti i campi facoltativi; `mediaUuids` e `collectionUuids` **sostituiscono** l'elenco; `null` su `text`,
`price`, `publishAt`, ecc. li rimuove (`publishAt: null` su un post programmato lo pubblica subito). Non c'è `poll`: si usano
`PATCH /v1/posts/{uuid}/poll` e `POST .../poll/close`. Risposta completa con `mediaUuids`, `isPinned`, `likesCount`, `commentsCount`, `tips`, `collections`.
**`GET /v1/posts`** (`read:post`): `cursor`, `size` (1-50), `includeUnpublished` (predefinito `true`: include bozze e programmati),
`startDate` (incluso), `endDate` (escluso); con `cursor` gli altri filtri sono ignorati. Ordine: fissati in cima, poi i più recenti.
**`GET /v1/posts/{uuid}`**, **`DELETE /v1/posts/{uuid}`** (`204`, eliminazione logica, solo il proprietario). Altri: `POST /v1/posts/{uuid}/pin`,
`.../repost`, commenti, like, mance. Non documentato: se un post senza media è valido, il limite di `mediaUuids`, se prezzo/media si possono cambiare dopo la pubblicazione.

## 7. Profilo e badge IA

`GET /v1/users/me` (`read:self`): `uuid`, `email`, `handle`, `bio`, `displayName`, `isCreator`, **`isAiCreator`**, `roles`, `isDiscoverable`,
`avatarUrl`, `bannerUrl`, `fanCounts`, `contentCounts`, ecc. `isAiCreator` = "persona generata con l'IA invece di un creator umano";
Fanvue mostra il badge *AI Generated* e chiede alle app di mostrare la stessa dichiarazione fuori dalla piattaforma. **È di sola lettura:
nessun endpoint lo imposta.** `GET /v1/users/account` aggiunge stato, prezzo dell'abbonamento, guadagni.

## 8. Webhook

Eventi inviati con `POST` JSON, **almeno una volta** e non in ordine. Busta: `{id, type, timestamp, data}` (`data` in snake_case;
l'`id` resta uguale a ogni tentativo). I vecchi eventi *legacy* (piatti, camelCase) sono deprecati: non iscriversi a un evento e al suo sostituto insieme.

- **Firma**: header `X-Fanvue-Signature: t=<unix>,v0=<hex>`; HMAC-SHA256 di `<t>.<corpo grezzo>`, esadecimale, con il segreto come chiave.
  Rifiutare se `|adesso - t| > 300` secondi; confronto in tempo costante; risposta `401` se non valida. Durante la rotazione del segreto
  l'header può avere due firme (`v0=<vecchia>,<nuova>`): basta che una corrisponda. `X-Fanvue-Topic` **non** è firmato.
- **Registrazione**: scheda *Events* dell'area sviluppatori (max 20 destinazioni per app), manifest (`webhooks.destinations[]`), oppure
  `POST /v1/webhooks/subscriptions` con `{url, events: [1-50 nomi]}` (scope `read:self` più quelli degli eventi; max 20 sottoscrizioni per
  creator e app; risposta `{id, signingSecret: "whsec_..."}` mostrata **una volta**; si elimina con `DELETE` e si ricrea, non c'è modifica).
- **Verifica iniziale**: prima di accettare una sottoscrizione via API, Fanvue invia un `POST` **non firmato**
  `{"type": "fanvue.webhook.verification", ...}`; basta una risposta `2xx` entro 8 secondi (i redirect non si seguono).
- **Consegna**: `2xx` = successo; altro stato o timeout = ritentativo con backoff (numero e tempi non documentati); poi l'evento non
  viene riconsegnato e va riconciliato dall'API. Una destinazione che fallisce a lungo viene disattivata (le sottoscrizioni via API non ricevono avviso).
  Salva, rispondi `2xx`, poi elabora in modo asincrono. Per tipi sconosciuti rispondi `2xx`.
- **Deduplica**: chiave `event.id` (o `eventId` nei legacy), con eccezioni (`message.read` legacy, `app.subscription.*`: aggiungere `timestamp`).
- **Test**: `POST /v1/webhooks/test` con `{"event": "creator.follow.created"}` (30 al minuto, `404` senza sottoscrizione attiva); gli id di prova iniziano con `TEST-`.
- Eventi utili per un creator: `creator.follow.created`, `creator.subscription.activated|renewed|deactivated`, `creator.payment.succeeded`,
  `creator.message.received`, `creator.post.liked|commented` (scope `read:creator`, `read:chat`, `read:post`). Catalogo completo:
  `/docs/webhooks/event-catalog`.

## 9. CLI e server MCP

**CLI** `@fanvue/cli` (Node 18+): `npm install -g @fanvue/cli`, `fanvue login --write` (sola lettura senza `--write`). Il login apre il
browser e riceve il ritorno su `http://127.0.0.1:8787|8788|8789`; la sessione sta nel credential store del sistema (Keychain, Secret Service,
Credential Manager) e non in un file. Non c'è app da registrare. Ogni comando agisce sul profilo **vero**. Le scritture vogliono `--yes`;
le modifiche che i fan vedono o pagano (prezzo abbonamento, promozioni, messaggi di massa) anche `--confirm <handle>`; senza, esce con codice `7`
senza inviare nulla. `--dry-run` stampa la richiesta. Codici di uscita: `0` ok, `1` errore, `2` uso sbagliato, `4` sessione assente o scope
mancante, `7` serve conferma. Comandi utili: `fanvue vault media upload <file>` (carica e attende `ready`), `fanvue posts create --text ... --audience subscribers --mediaUuids <uuid> --yes`,
`fanvue posts list`, `fanvue account me`, `fanvue api GET "/v1/..."`. Non muove denaro (checkout, rimborsi: `403 operation_excluded`).

**Server MCP** `https://mcp.fanvue.com/mcp` (OAuth nel browser, scope `fanvue_mcp:read` oppure `fanvue_mcp:write`, che includono gli scope API
corrispondenti). Per Claude Code: `claude mcp add --transport http Fanvue https://mcp.fanvue.com/mcp`, poi `/mcp` → *Fanvue* → *Authenticate*.
Espone l'API **senza** `/v1` (niente liste a cursore, niente `/experiences`). Strumenti dedicati: `custom__start-image-upload` (URL di upload
per una foto) e `custom__create-image-post` (crea il post con `image: {mediaUuid, uploadId, etag}`, `audience`, `text`, `price`, `publishAt`,
`previewImage`, ...; attende fino a ~10 secondi che la foto sia pronta e **non crea mai un post con media rotto**; è sicuro ritentare).
Revoca: `claude mcp remove Fanvue` e, in Fanvue, *Settings → Account → Third Party Apps Consent*. Con `write` il client può fare tutto
ciò che può fare l'account (messaggi, pubblicazioni, prezzi): chiedere sempre una bozza prima.

## 10. Regole della policy

*API Access & Usage Policy* (`legal.fanvue.com/api-policy`, **senza data né versione** nel testo letto) e *Community Guidelines*
sezione D. Numeri di sezione della policy tra parentesi.

- **Autenticazione**: solo OAuth 2.0 con PKCE, Fanvue non emette chiavi API né token personali (1.1); accesso solo con token emesso alla
  propria app (5.1.1); nessuno scope oltre quelli concessi e nessuno scope inutile (5.1.2-5.1.3); l'app va registrata da chi la gestisce (5.1.7).
- **Segreti**: Client Secret solo lato server, mai nel codice del client (2.2); token e secret solo lato server, in variabili d'ambiente o gestore di segreti,
  **token cifrati a riposo**, mai nei log né nel repository (10.2); reset immediato del Secret in caso di sospetto (10.3). Solo HTTPS (3.2).
- **Webhook**: verificare sempre la firma prima di agire (3.3); gli indirizzi devono stare su domini controllati (5.1.8).
- **Contenuti IA** (4.3.1 e Community Guidelines D.1): dichiarazione "chiara e ben visibile" (filigrana, didascalia, messaggio o testo del
  profilo); le app che pubblicano devono applicarla o mantenerla; nessun contenuto fuorviante o che impersoni persone reali diverse dal titolare
  dell'account; **nessuna persona generata che somigli a un minorenne** (un disclaimer non basta); nessun volto o voce di persone reali senza
  consenso e verifica d'identità documentati; i contenuti IA sono valutati dai moderatori con il *Reasonable Person's Test*. Sanzioni: rimozione,
  sospensione, ban.
- **Chat con l'IA** (4.3.2): solo con l'autorizzazione del creator, che può rivedere, sospendere e spegnere i messaggi IA in ogni momento;
  non negare di essere un'IA a chi lo chiede sul serio; non farsi passare per una persona reale in diretta.
- **Vietato** (5.1.10, 5.2): chiedere password/2FA/cookie, automatizzare il sito o le app di Fanvue fuori dall'API, bot che si fingono fan,
  spam e messaggi di massa non richiesti, aggirare paywall o verifiche d'età, pagamenti e migrazioni fuori piattaforma, strumenti *nudify*,
  contenuti con minori, **addestrare modelli di IA con dati di Fanvue** (5.2.13), rivendere l'accesso o i dati (9.1).
- **Dati** (7): conservare i dati personali solo il tempo necessario e per gli scopi dichiarati; informativa sulla privacy; avvisare Fanvue
  (`support@fanvue.com`) di violazioni.
- **Revoca** (11): Fanvue può sospendere o revocare l'accesso con effetto immediato; l'utente può revocare in *Settings → Account → Third Party Apps Consent*.

## 11. Mappa della documentazione

- Indice completo: `https://api.fanvue.com/docs/llms.txt` (ogni pagina ha anche la versione `.md`, per esempio `.../docs/authentication/scopes.md`).
- Specifiche: `.../docs/openapi-v1.json` (API `/v1`, quella da usare), `.../docs/openapi.json` (precedente). Skill ufficiale di Fanvue: `.../docs/skill.md`.
- Autenticazione: `authentication/overview`, `authentication/implementation-guide`, `authentication/scopes`, `authentication/rate-limits`, `tutorials/security`.
- Pubblicare: `tutorials/uploading-media`, `tutorials/working-with-media`, `api-reference/errors`, `v1/api-reference/overview`, `versions/moving-to-v1`.
- Webhook: `webhooks/index`, `webhooks/subscribing`, `webhooks/signature-verification`, `webhooks/delivery-and-idempotency`, `webhooks/event-catalog`.
- Strumenti: `mcp-server`, `mcp-server/custom-tools`, `cli/overview`, `cli/commands`, `integrations/n8n`, `get-started/test-your-app`, `changelog`.
- Legale: `https://legal.fanvue.com/api-policy`, `https://legal.fanvue.com/community-guidelines`.
- Non letti per intero: elenco completo degli endpoint `/v1` oltre `posts`, `media`, `users` (si interroga la specifica con `fanvue_spec.py paths`),
  schemi dei payload degli eventi webhook, regole di inserimento nell'App Store.

## 12. Contraddizioni risolte

| Tema | Cosa dicevano fonti secondarie o pagine vecchie | Cosa dice la fonte primaria |
|---|---|---|
| Chiavi API | un riassunto citava `X-Fanvue-API-Key` e una lista d'attesa | policy 1.1 e pagine di autenticazione: nessuna chiave, solo OAuth con PKCE |
| Verifica d'identità | un riassunto parlava di KYC per creare app | nelle pagine lette: serve un account creator o agenzia con email verificata |
| Rate limit | 100 al minuto in alcune fonti di terzi | 200 ogni 60 s per utente e app |
| Rotte di upload per l'utente su `/v1` | un agente le aveva date per assenti | presenti nella specifica (`/v1/media/uploads/{uploadId}/parts/...`, scope `write:media`) |
| `token_type` | `bearer` in una pagina, `Bearer` in un'altra | irrilevante: si manda `Bearer` |
| `/users/me` | con e senza `/v1` | entrambi funzionano e condividono il budget |
| Codifica degli scope nell'URL | `%20` o `+` | entrambe valide |
