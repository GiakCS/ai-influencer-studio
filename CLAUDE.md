# AI Influencer Studio: istruzioni per Claude

## Fanvue

Per **qualsiasi** attività che tocchi Fanvue (pubblicare o programmare post, caricare media, login OAuth, CLI o
server MCP, webhook, scope, rate limit, regole sui contenuti IA, il campo `fanvue_url`), **invoca prima la skill
`fanvue-api`** (`.claude/skills/fanvue-api/SKILL.md`) e segui quello che dice. Se la skill non compare nell'elenco
perché la sessione è partita prima che esistesse, leggi direttamente `SKILL.md` e, per i dettagli, `reference.md`.

- La fonte autorevole è l'OpenAPI di Fanvue. Prima di toccare un endpoint esegui `fanvue_spec.py verify`
  (comando in `SKILL.md`, sezione *Come ri-verificare*).
- Se scopri che la skill è sbagliata o incompleta, correggila **nello stesso commit** del lavoro che l'ha messo in luce.
- Fanvue non ha sandbox: non fare mai scritture di prova sul profilo vero di Camilla.
