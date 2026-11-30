# ReelCreator: server MCP locale per generare Reel gratis

Un server MCP in Python che gira **sul tuo PC** e permette a Claude (Desktop o Code) di creare
Reel verticali 1080x1920 per Instagram e Threads partendo da un prompt. Nessun abbonamento,
nessun hosting: usa solo strumenti gratuiti.

| Pezzo | Strumento | Costo |
|---|---|---|
| Voce fuori campo | [edge-tts](https://github.com/rany2/edge-tts) (voci neurali di Microsoft Edge) | gratis, senza API key |
| Sottotitoli sincronizzati | tempi parola per parola forniti da edge-tts | gratis |
| Video e foto di sfondo | [Pexels API](https://www.pexels.com/api/), [Pixabay API](https://pixabay.com/api/docs/) o una cartella locale (le foto di Camilla) | gratis (serve registrarsi per la chiave) |
| Montaggio | [FFmpeg](https://ffmpeg.org/) | gratis |

---

## 1. Come funziona

```
  Tu: "Crea un Reel di 20 secondi su Camilla nella serra"
   │
   ▼
 Claude Desktop / Claude Code ── scrive lo script e sceglie i parametri
   │   (JSON-RPC su stdin/stdout: Claude avvia il server come processo figlio)
   ▼
 reel_server.py  (server MCP "ReelCreator")
   ├─ crea_voce      → edge-tts → voce.mp3 + tempi di ogni parola → .srt e .ass
   ├─ cerca_media    → Pexels / Pixabay / cartella locale → file scaricati
   └─ assembla_reel  → FFmpeg:
         1. ogni foto/video → clip 1080x1920 30fps (le foto con zoom lento "Ken Burns")
         2. clip unite senza ricodifica (concat demuxer)
         3. + voce + musica bassa opzionale + sottotitoli + firma "AI character"
   ▼
 ~/ReelCamilla/<nome>.mp4   e   <nome>.srt
```

**Perché "stdio" e nessun server web?** Claude Desktop lancia `python reel_server.py` quando parte
e ci parla attraverso standard input/output. Niente porte aperte, niente cloud. Conseguenza
pratica: nel server **non si usa mai `print()`**, perché scriverebbe dentro il canale del
protocollo; i log vanno su stderr (e li trovi nei log di Claude Desktop).

### I tool esposti a Claude

| Tool | Cosa fa |
|---|---|
| `crea_reel` | Tutto in un colpo: voce, media (file passati o cercati per parole chiave), sottotitoli, montaggio. |
| `crea_voce` | Solo voce MP3 + sottotitoli `.srt`/`.ass` sincronizzati. |
| `cerca_media` | Scarica video/foto verticali da Pexels o Pixabay, o li cerca nella cartella locale. |
| `elenca_media_locali` | Elenca foto/video di una cartella, filtrando per nome (es. "serra", "piscina"). |
| `assembla_reel` | Monta il Reel da una lista di media + audio (+ sottotitoli, musica, firma). |
| `elenca_voci` | Voci disponibili per lingua (`it`, `en`, `en-GB`...). |
| `anima_foto_parlante` | Camilla che parla: da una foto e una frase, clip 9:16 sincronizzata con la voce. Motore HeyGen (realistico, a pagamento, sezione 4.3) o SadTalker (gratis, solo volto, sezione 4.4). |
| `crea_reel_storyboard` | Reel narrativo breve scena per scena: durata e testo per ogni scena, voce, schermata finale con il nome. |
| `info_video` | Risoluzione, durata, fps, codec e peso di un video. |
| `stato_configurazione` | Diagnostica: FFmpeg trovato? chiavi impostate? cartelle? |

### Mappa dei file

```
reel-mcp/
├── reel_server.py        # il server MCP: solo "colla" tra Claude e il pacchetto reel/
├── reel/
│   ├── config.py         # variabili d'ambiente, formato 1080x1920@30, voce e firma di default
│   ├── voce.py           # edge-tts: MP3 + tempi delle parole
│   ├── sottotitoli.py    # raggruppa le parole in blocchi, scrive .srt / .ass, firma
│   ├── media.py          # Pexels, Pixabay, cartella locale
│   ├── montaggio.py      # i comandi FFmpeg (segmenti, concatenazione, finale)
│   ├── storyboard.py     # Reel a scene: testi per scena, schermata finale, voce da una scena
│   ├── heygen.py         # client API HeyGen v3: carica foto e voce, crea il video, attende, scarica
│   ├── parlato.py        # lancia SadTalker (installato a parte) per la foto parlante
│   ├── pipeline.py       # le operazioni di alto livello chiamate dai tool
│   └── errori.py         # ReelError: errori previsti con messaggio in italiano
├── tests/                # 41 test (vedi sezione 6)
├── requirements.txt
└── pytest.ini
```

La logica sta in `reel/`, il server è un guscio sottile: così ogni pezzo si testa senza avviare
un server MCP (stesso principio di separare un trigger Apex dalla sua classe handler).

---

## 2. Cosa ho cambiato rispetto allo schema di partenza

1. **`from mcp.server.fastmcp import FastMCP` non funziona più con `mcp` 2.x**: la classe è stata
   rinominata `MCPServer` (`from mcp.server.mcpserver import MCPServer`). Il server prova prima
   l'import nuovo e, se fallisce, quello vecchio: funziona con entrambe le versioni.
2. **La durata la decide la voce.** Lo schema usava `-shortest` con il video in loop; ora la durata
   è misurata con `ffprobe` e il video dura voce + 0,4 s di coda con dissolvenza.
3. **Sottotitoli veri.** edge-tts, oltre all'audio, invia un evento `WordBoundary` per ogni parola
   (inizio e durata in unità da 100 ns). Le parole vengono raggruppate in blocchi da massimo
   3 parole / 22 caratteri, spezzati su pause e punteggiatura, e bruciate nel video in formato ASS
   (font, colore, bordo, posizione sopra i comandi di Instagram).
4. **Più media per Reel**: foto e video si alternano, ognuno almeno 1,5 s. Le foto hanno uno zoom
   lento alternato avanti/indietro, così non sembrano un fermo immagine.
5. **Musica di sottofondo** opzionale, in loop al 12% del volume.
6. **Errori leggibili.** L'SDK MCP per sicurezza nasconde a Claude il testo delle eccezioni
   generiche (mostra solo "Error executing tool"). I nostri errori previsti vengono convertiti in
   `ToolError`, il cui messaggio arriva a Claude: "PEXELS_API_KEY non impostata, creala qui...",
   "FFmpeg non trovato, installalo con winget...", le ultime righe del log di FFmpeg, ecc.
7. **Percorsi Windows.** Il filtro `ass` di FFmpeg rompe con percorsi tipo `C:\...` (i `:` e i `\`
   sono caratteri speciali nei filtri). I file dei sottotitoli vengono copiati nella cartella di
   lavoro e FFmpeg viene lanciato da lì con nomi semplici. C'è un test con spazi e apostrofi.
8. **Coerenza con la strategia di Camilla** (creator internazionale, *Romantic Everyday Living*,
   trasparenza sull'AI): voce di default inglese `en-US-AvaMultilingualNeural`, sottotitoli in
   Georgia color crema (toni caldi), e una **firma** opzionale fissa tipo `@camilla · AI character`.
   Tutto si cambia con le variabili d'ambiente o i parametri dei tool.

---

## 3. Installazione su Windows (passo per passo)

Apri **PowerShell** (non serve come amministratore).

### 3.1 FFmpeg

```powershell
winget install --id Gyan.FFmpeg -e
```

Chiudi e **riapri** PowerShell (il PATH si aggiorna solo nelle nuove finestre), poi verifica:

```powershell
ffmpeg -version
ffprobe -version
```

### 3.2 Python 3.11 o superiore

```powershell
python --version
# se manca:
winget install --id Python.Python.3.12 -e
```

### 3.3 Scarica il codice e crea l'ambiente virtuale

Un *ambiente virtuale* (`.venv`) è una cartella con un Python e delle librerie solo per questo
progetto: non sporca il Python di sistema ed è riproducibile.

```powershell
cd C:\Users\giakc\Progetti            # o dove tieni i repository
git clone https://github.com/GiakCS/ai-influencer-studio.git
cd ai-influencer-studio\reel-mcp

python -m venv .venv
.\.venv\Scripts\Activate.ps1           # il prompt ora inizia con (.venv)
python -m pip install -r requirements.txt
```

> Se PowerShell blocca `Activate.ps1` ("esecuzione di script disabilitata"):
> `Set-ExecutionPolicy -Scope CurrentUser RemoteSigned` e riprova.

### 3.4 Verifica che tutto funzioni (prima di collegarlo a Claude)

```powershell
python -m pytest -q
```

Devi vedere `41 passed`. I test non usano Internet né chiavi (edge-tts e le API sono simulate) ma
usano il tuo FFmpeg vero. Poi una prova reale con la voce:

```powershell
python -c "import asyncio; from reel.config import carica_config; from reel import pipeline; print(asyncio.run(pipeline.crea_voce(carica_config(), 'She will always stop for flowers.', 'prova')))"
```

Troverai `prova.srt` in `C:\Users\giakc\ReelCamilla` e l'MP3 in `ReelCamilla\_lavoro\prova\`.

### 3.5 Chiavi gratuite Pexels e Pixabay (facoltative)

- Pexels: registrati su https://www.pexels.com/api/ → "Your API Key".
- Pixabay: registrati su https://pixabay.com/api/docs/ → la chiave è scritta nella pagina.

Senza chiavi il server funziona lo stesso con le foto locali di Camilla.

---

## 4. Collegarlo a Claude

### Variabili d'ambiente

| Variabile | Default | Esempio |
|---|---|---|
| `REEL_OUTPUT_DIR` | `~/ReelCamilla` | `C:\Users\giakc\Videos\Reel` |
| `REEL_MEDIA_DIR` | nessuna | `C:\Users\giakc\OneDrive\Documenti\Camilla` |
| `REEL_VOCE` | `en-US-AvaMultilingualNeural` | `it-IT-ElsaNeural` per Reel in italiano |
| `REEL_FIRMA` | nessuna | `@camilla · AI character` |
| `PEXELS_API_KEY` | nessuna | la tua chiave |
| `PIXABAY_API_KEY` | nessuna | la tua chiave |
| `FFMPEG_PATH` / `FFPROBE_PATH` | cercati nel PATH | `C:\ffmpeg\bin\ffmpeg.exe` |
| `HEYGEN_API_KEY` | nessuna | chiave API HeyGen (sezione 4.3) |
| `SADTALKER_DIR` | nessuna | `C:\Users\giakc\Progetti\SadTalker` (sezione 4.3) |
| `SADTALKER_PYTHON` | nessuna | `C:\Users\giakc\Progetti\SadTalker\.venv\Scripts\python.exe` |

### 4.1 Claude Desktop

Apri il file di configurazione: in Claude Desktop **Impostazioni → Sviluppatore → Modifica configurazione**,
oppure direttamente `%APPDATA%\Claude\claude_desktop_config.json`. Aggiungi (o unisci al blocco
`mcpServers` esistente):

```json
{
  "mcpServers": {
    "reel-creator": {
      "command": "C:\\Users\\giakc\\Progetti\\ai-influencer-studio\\reel-mcp\\.venv\\Scripts\\python.exe",
      "args": ["C:\\Users\\giakc\\Progetti\\ai-influencer-studio\\reel-mcp\\reel_server.py"],
      "env": {
        "REEL_OUTPUT_DIR": "C:\\Users\\giakc\\Videos\\ReelCamilla",
        "REEL_MEDIA_DIR": "C:\\Users\\giakc\\OneDrive\\Documenti\\Camilla",
        "REEL_FIRMA": "@camilla · AI character",
        "PEXELS_API_KEY": "incolla-qui-la-chiave",
        "PIXABAY_API_KEY": "incolla-qui-la-chiave"
      }
    }
  }
}
```

Punti chiave:
- In JSON il backslash va **raddoppiato** (`\\`).
- `command` punta al Python **dentro `.venv`**: così Claude usa le librerie installate al punto 3.3
  senza dover attivare nulla.
- Le chiavi stanno solo in questo file sul tuo PC, non nel repository.
- **Chiudi completamente** Claude Desktop (anche dall'icona nella barra delle applicazioni) e riaprilo.
  Nel menu degli strumenti comparirà `reel-creator`.
- Se non compare: i log sono in `%APPDATA%\Claude\logs\mcp-server-reel-creator.log`.

### 4.2 Claude Code

Da PowerShell, una volta sola (`--scope user` lo rende disponibile in tutti i progetti):

```powershell
claude mcp add reel-creator --scope user `
  -e REEL_MEDIA_DIR="C:\Users\giakc\OneDrive\Documenti\Camilla" `
  -e REEL_FIRMA="@camilla · AI character" `
  -e PEXELS_API_KEY="incolla-qui-la-chiave" `
  -- "C:\Users\giakc\Progetti\ai-influencer-studio\reel-mcp\.venv\Scripts\python.exe" `
     "C:\Users\giakc\Progetti\ai-influencer-studio\reel-mcp\reel_server.py"

claude mcp list        # deve mostrare reel-creator: ✓ Connected
```

Dentro Claude Code, `/mcp` mostra lo stato e i tool.

### 4.3 Camilla che parla: HeyGen (motore principale)

HeyGen anima la foto con labbra, espressioni, sguardo e piccoli gesti del busto in modo molto
più credibile di SadTalker. Il server usa l'API v3 (`reel/heygen.py`):

1. `POST https://api.heygen.com/v3/assets` carica la foto e l'MP3 della voce (edge-tts) e restituisce un `asset_id` per ciascuno;
2. `POST /v3/videos` con `{"type": "image", "image": {"type": "asset_id", ...}, "audio_asset_id": ...,
   "aspect_ratio": "9:16", "resolution": "1080p", "expressiveness": "medium", "motion_prompt": "..."}`;
3. `GET /v3/videos/{video_id}` ogni 10 s finché `status` è `completed`, poi scarica `video_url`.

Ogni richiesta di creazione porta un `Idempotency-Key`: se la rete cade e il server ritenta, HeyGen
non crea (e non addebita) due volte lo stesso video.

**Chiave API.** Il connettore HeyGen di claude.ai usa i crediti del tuo abbonamento web tramite
login (OAuth); il server MCP locale invece ha bisogno di una **chiave API**
(https://platform.heygen.com/api-keys, piano API HeyGen). Aggiungila al blocco `env`:

```json
"HEYGEN_API_KEY": "incolla-qui-la-chiave"
```

Con la chiave impostata `anima_foto_parlante` usa HeyGen in automatico (`motore="auto"`); senza,
ripiega su SadTalker. Puoi sempre forzare `motore="heygen"` o `motore="sadtalker"`.

**In alternativa, con il connettore HeyGen di Claude:** chiedi a Claude di generare la clip con il
connettore (crediti dell'abbonamento), salva l'MP4 e passalo come scena a `crea_reel_storyboard`.
Il montaggio, il testo, la firma e la schermata finale restano quelli del server locale.

### 4.4 Camilla che parla: SadTalker (alternativa gratuita)

[SadTalker](https://github.com/OpenTalker/SadTalker) (open source, Apache 2.0) prende una foto e
un audio e anima volto, labbra, palpebre e testa. Usa PyTorch e circa 3,5 GB di modelli, quindi
vive in una sua cartella con un suo ambiente Python, separato dal server: il server lo lancia come
processo esterno (`reel/parlato.py`).

**Cosa aspettarsi.** Si muovono volto e testa, il corpo resta fermo. Su un PC senza scheda NVIDIA
servono alcuni minuti per 3 secondi di parlato; con una NVIDIA bastano pochi secondi. Il risultato
migliore si ottiene con un primo piano frontale e luce morbida.

```powershell
# SadTalker è testato con Python 3.10: installalo accanto alla tua versione principale
winget install --id Python.Python.3.10 -e

cd C:\Users\giakc\Progetti
git clone https://github.com/OpenTalker/SadTalker.git
cd SadTalker
py -3.10 -m venv .venv
.\.venv\Scripts\Activate.ps1

# PyTorch: versione CPU (se hai una NVIDIA usa l'indirizzo "cu118" indicato su pytorch.org)
python -m pip install torch==1.12.1 torchvision==0.13.1 torchaudio==0.12.1 --extra-index-url https://download.pytorch.org/whl/cpu
python -m pip install -r requirements.txt

# Modelli (3,4 GB) da Hugging Face, nella cartella checkpoints
python -m pip install huggingface_hub
python -c "from huggingface_hub import snapshot_download; snapshot_download('vinthony/SadTalker', local_dir='checkpoints')"
```

Poi aggiungi al blocco `env` del server (sezione 4.1):

```json
"SADTALKER_DIR": "C:\\Users\\giakc\\Progetti\\SadTalker",
"SADTALKER_PYTHON": "C:\\Users\\giakc\\Progetti\\SadTalker\\.venv\\Scripts\\python.exe"
```

`stato_configurazione` deve mostrare `"sadtalker": "pronto"`.

Se usi versioni più recenti di Python/PyTorch, questi sono gli errori che ho incontrato e la cura:

| Errore | Rimedio |
|---|---|
| `No module named 'torchvision.transforms.functional_tensor'` | in `.venv\Lib\site-packages\basicsr\data\degradations.py` sostituisci `functional_tensor` con `functional` |
| `No module named 'pkg_resources'` | `python -m pip install "setuptools<70"` |
| `module 'numpy' has no attribute 'float'` | `python -m pip install numpy==1.23.5 "scipy<1.12" "scikit-image<0.22"` |

---

## 5. Come usarlo (esempi di prompt)

- *"Controlla la configurazione del reel-creator."* → `stato_configurazione`
- *"Crea un Reel di circa 15 secondi con le foto della serra di Camilla. Script in inglese, tono
  caldo e lento, chiudi con 'Ordinary days deserve beautiful moments'."* → `crea_reel` con
  `sorgente="locale"`, `parole_chiave="serra"`.
- *"Fai un Reel su un caffè a Roma la domenica mattina usando video Pexels, voce un po' più lenta
  (-5%), sottotitoli in alto."* → `crea_reel` con `parole_chiave="coffee cup morning rome"`,
  `velocita="-5%"`, `stile_sottotitoli={"posizione": "alto"}`.
- *"Fai un Reel di 10 secondi di presentazione: Camilla in primo piano dice 'A little
  introduction… I'm Camilla', poi lei con un caffè, un bouquet, lei alla finestra, e il nome alla
  fine. Testo sul video: 'Some people collect things. I collect beautiful little moments.'"* →
  `anima_foto_parlante` sul primo piano, poi `crea_reel_storyboard` con la clip come prima scena.
- Flusso a passi, per avere più controllo: `crea_voce` → correggi a mano il `.srt` se serve →
  `elenca_media_locali` → `assembla_reel` passando il `.srt` corretto.

Consigli: uno script parlato di 15-45 secondi (circa 2,5 parole al secondo); parole chiave per
Pexels/Pixabay in inglese; per la musica usa solo brani senza copyright (es. la libreria audio di
YouTube) oppure aggiungi la musica direttamente nell'app di Instagram.

Trasparenza AI: Meta chiede di etichettare i contenuti realistici generati con AI. Oltre alla firma
nel video, attiva l'etichetta "AI info" quando pubblichi.

---

## 6. Test: cosa verificano e come leggerli

```powershell
python -m pytest -q          # tutti
python -m pytest -q -k srt   # solo quelli col nome che contiene "srt"
python -m pytest -v          # un test per riga, con il nome
```

| File | Cosa verifica | Serve FFmpeg? | Usa la rete? |
|---|---|---|---|
| `test_sottotitoli.py` | conversione tempi edge-tts, raggruppamento, formato SRT/ASS, firma | no | no |
| `test_media.py` | scelta della variante video giusta, filtro verticali Pixabay, chiave rifiutata, cache download, filtro cartella locale | no | no (requests simulato) |
| `test_montaggio.py` | Reel reale: 1080x1920, H.264/AAC, 30 fps, durata = audio + 0,4 s; percorsi con spazi e apostrofi; errori FFmpeg leggibili | sì | no |
| `test_pipeline.py` | flusso completo `crea_voce` / `crea_reel` con edge-tts finto | sì | no |
| `test_storyboard.py` | Reel a scene: durate, tempi dei testi, schermata finale, traccia audio anche senza voce; collegamento con un SadTalker finto | sì | no |
| `test_heygen.py` | client HeyGen con API simulata: endpoint, header, corpo JSON 9:16, polling con 429/Retry-After, errori | no | no |
| `test_server.py` | i 10 tool sono registrati con descrizione; gli errori arrivano a Claude in chiaro | no | no |
| `test_stdio.py` | avvia davvero `python reel_server.py` e ci parla con il client MCP ufficiale, come Claude Desktop | no | no |

Le *fixture* in `tests/conftest.py` preparano l'ambiente di ogni test: una cartella temporanea al
posto di `~/ReelCamilla`, foto/video/audio generati al volo con FFmpeg (`testsrc2`, `sine`), e un
finto modulo `edge_tts`. È lo stesso principio dei *mock* HTTP nei test Apex (`HttpCalloutMock`).

---

## 7. Procedura di sviluppo: branch, commit, pull request

Questo codice è arrivato con il flusso standard di GitHub:

```bash
git checkout -b claude/project-thread-8bcy0o   # 1. branch dedicato, main resta intatto
# ... scrittura codice ...
python -m pytest -q                            # 2. test verdi prima del commit
git add reel-mcp/                              # 3. si aggiunge solo la cartella del lavoro
git commit -m "Reel MCP: ..."                  # 4. commit con messaggio descrittivo
git push -u origin claude/project-thread-8bcy0o  # 5. push del branch su GitHub
# 6. pull request verso main → revisione → merge
```

Dopo il merge, sul PC: `git pull` nella cartella del repository e, se `requirements.txt` è
cambiato, `python -m pip install -r requirements.txt` con il `.venv` attivo. Poi riavvia Claude
Desktop: il server viene rilanciato con il codice nuovo. Non c'è altro "deploy": il server vive
solo sul tuo PC.

---

## 8. Problemi comuni

| Sintomo | Causa probabile e rimedio |
|---|---|
| `Programma non trovato: ffmpeg` | FFmpeg non nel PATH di Claude: riavvia il PC dopo `winget`, oppure imposta `FFMPEG_PATH`/`FFPROBE_PATH` nel blocco `env`. |
| `edge-tts non è riuscito a generare la voce` | Manca Internet (edge-tts usa il servizio Microsoft) o il nome voce è sbagliato: usa `elenca_voci`. |
| `Chiave API rifiutata` | Chiave Pexels/Pixabay copiata male. |
| Sottotitoli con un font diverso | Il font scelto non è installato: FFmpeg usa un sostituto. Georgia e Arial sono su ogni Windows. |
| Il server non compare in Claude Desktop | JSON non valido (virgole, `\\` singoli) o Claude non chiuso del tutto. Controlla `%APPDATA%\Claude\logs\`. |
| Montaggio lento | Lo zoom delle foto lavora a 4K per essere fluido: ~2-3 s di calcolo per ogni secondo di Reel su un PC normale. |
