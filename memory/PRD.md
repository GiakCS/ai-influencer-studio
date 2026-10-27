# PRD — AI Influencer Studio

## Problema originale

Creare un clone web in italiano di AI Influencer Studio con percorso completo:
accesso tramite PIN `6824`, creazione di una modella, batch iniziale di 10 foto AI,
galleria storica e generazioni successive. Il roster supporta fino a 10 profili.

## Utente e obiettivi

- Creatore che gestisce influencer AI privati.
- Vuole generare rapidamente foto coerenti con l'identità della modella.
- Vuole trasformare una foto in uno short video e conservare foto/video insieme.
- Vuole salvare i contenuti nella cartella OneDrive locale di Windows.

## Requisiti funzionali

### Accesso e profili

- PIN frontend: `6824`.
- Massimo 10 personaggi.
- Creazione identità personalizzata.
- Cover sincrona e batch iniziale automatico da 10 foto.

### Generazione foto

- Comando `Genera nuove foto`.
- Tema libero scritto in italiano, da interpretare come direzione visiva.
- Quantità consentite: 1, 3 o 5.
- La selezione della quantità avvia subito la generazione, senza conferma.
- Stato e avanzamento visibili tramite polling.

### Generazione video

- Comando `Genera Video`.
- Selezione della durata: 3 o 5 secondi.
- Selezione di una foto appartenente alla galleria del personaggio.
- Il tocco sulla foto avvia subito la generazione, senza conferma.
- Provider: fal.ai, modello fissato `fal-ai/kling-video/v3/standard/image-to-video`.
- Il video completato viene archiviato e mostrato nella stessa galleria delle foto.

### Galleria e salvataggio

- Galleria mista di foto e video.
- Unica azione di esportazione media: `Salva in Locale`.
- Destinazione mostrata: `C:\Users\giakc\OneDrive\Immagini`.
- Uso della File System Access API quando disponibile; il browser richiede all'utente
  di autorizzare/selezionare la cartella per motivi di sicurezza.
- Fallback browser: download individuali dei file.
- Nessun export ZIP dei contenuti media.

### Consegna sorgente

- Endpoint `/api/source-code` per scaricare l'archivio del progetto.
- L'archivio esclude `.env`, credenziali, build e dipendenze installate.
- Sono inclusi `.env.example` e `README_OFFLINE.md`.

## Architettura

- Frontend: React, React Router, Tailwind, Sonner.
- Backend: FastAPI asincrono.
- Database: MongoDB tramite Motor.
- Immagini: MongoDB come base64, compatibile con l'architettura esistente.
- Video: MongoDB GridFS per evitare il limite BSON dei documenti.
- Foto AI: Gemini Nano Banana tramite `emergentintegrations`.
- Video AI: coda fal.ai tramite proxy Universal Key, eseguita in thread per non
  bloccare l'event loop FastAPI.

## API principali

- `POST /api/characters`
- `GET /api/characters`
- `GET /api/characters/{id}`
- `DELETE /api/characters/{id}`
- `POST /api/characters/{id}/generate-photos`
- `POST /api/characters/{id}/generate-video`
- `GET /api/photos/{id}`
- `GET /api/videos/{id}`
- `GET /api/source-code`

## Stato implementazione — 2026-09-30

- Completato flusso foto tematiche 1/3/5.
- Completato codice video 3/5 secondi, accodamento, polling, download provider,
  persistenza GridFS e visualizzazione in galleria.
- Completata galleria mista e salvataggio locale.
- Rimosso export ZIP dei media.
- Completato archivio sorgente scaricabile e sicuro.
- Aggiunti identificatori di test ai controlli nuovi e legacy.
- Build frontend riuscita.
- Test mirati: 9/9 passati; smoke UI desktop/mobile passato.
- Generazione reale di una foto tematica verificata.

## Backlog prioritizzato

### P0 — Blocco esterno

- Ricaricare il credito Universal Key e ritestare un solo video fal.ai reale. Il codice
  ha raggiunto correttamente il servizio, ma il provider ha risposto credito insufficiente.

### P1

- Verificare in locale l'autorizzazione persistente della cartella Windows/OneDrive
  nei browser supportati.

### P2

- Aggiungere copertine video generate lato client dopo il primo frame, se desiderato.

## Test mirati eseguiti

- Payload foto: quantità ammesse e tema obbligatorio.
- Payload video: durata ammessa e proprietà della foto.
- Generazione reale di una foto tematica e salvataggio in galleria.
- Rimozione endpoint ZIP media.
- Integrità archivio sorgente e assenza di `.env` privati.
- UI tema, quantità, selettore video, galleria, percorso locale e responsive.
- Nessun nuovo test end-to-end completo è stato eseguito, come richiesto.