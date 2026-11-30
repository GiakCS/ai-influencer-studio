"""Interroga e verifica la specifica OpenAPI /v1 di Fanvue (sola lettura, nessuna rete).

Scarica la specifica con curl e passa il percorso del file:

    mkdir -p /tmp/fanvue && curl -sS -o /tmp/fanvue/openapi-v1.json \
        https://api.fanvue.com/docs/openapi-v1.json

    python3 -I fanvue_spec.py paths  /tmp/fanvue/openapi-v1.json posts media   # elenca endpoint e scope
    python3 -I fanvue_spec.py show   /tmp/fanvue/openapi-v1.json "POST /v1/posts"  # campi di richiesta e risposta
    python3 -I fanvue_spec.py verify /tmp/fanvue/openapi-v1.json              # confronta la skill con la specifica

`-I` isola Python dalla cartella corrente: il file scaricato e' un dato non fidato, qui viene solo letto
come JSON. `verify` esce con codice 1 se qualcosa di scritto nella skill non corrisponde piu' alla
specifica: in quel caso aggiorna SKILL.md e reference.md.
"""
import json
import sys

# Cio' che SKILL.md e reference.md affermano sugli endpoint: (metodo, percorso, scope richiesti)
DOCUMENTED_ENDPOINTS = [
    ("POST", "/v1/media/uploads", ["write:media"]),
    ("GET", "/v1/media/uploads/{uploadId}/parts/urls", ["write:media"]),
    ("GET", "/v1/media/uploads/{uploadId}/parts/{partNumber}/url", ["write:media"]),
    ("PATCH", "/v1/media/uploads/{uploadId}", ["write:media"]),
    ("GET", "/v1/media/{uuid}", ["read:media"]),
    ("PATCH", "/v1/media/{uuid}", ["write:media"]),
    ("POST", "/v1/posts", ["write:post"]),
    ("GET", "/v1/posts", ["read:post"]),
    ("GET", "/v1/posts/{uuid}", ["read:post"]),
    ("PATCH", "/v1/posts/{uuid}", ["write:post"]),
    ("DELETE", "/v1/posts/{uuid}", ["write:post"]),
    ("GET", "/v1/users/me", ["read:self"]),
    ("POST", "/v1/webhooks/subscriptions", ["read:self"]),
    ("POST", "/v1/webhooks/test", None),  # scope non documentato nella skill: si controlla solo l'esistenza
]

# Campi e valori citati nella skill: (descrizione, funzione che li legge dalla specifica, valore atteso)
DOCUMENTED_FIELDS = [
    ("POST /v1/posts: campi obbligatori", lambda s: set(body(s, "POST", "/v1/posts").get("required", [])), {"audience"}),
    ("POST /v1/posts: campi del corpo", lambda s: set(body(s, "POST", "/v1/posts")["properties"]),
     {"text", "mediaUuids", "mediaPreviewUuid", "price", "audience", "publishAt", "expiresAt", "collectionUuids", "poll"}),
    ("POST /v1/posts: valori di audience", lambda s: set(body(s, "POST", "/v1/posts")["properties"]["audience"]["enum"]),
     {"subscribers", "followers-and-subscribers"}),
    ("POST /v1/posts: prezzo minimo (centesimi)", lambda s: body(s, "POST", "/v1/posts")["properties"]["price"].get("minimum"), 300),
    ("POST /v1/posts: lunghezza massima del testo", lambda s: body(s, "POST", "/v1/posts")["properties"]["text"].get("maxLength"), 5000),
    ("POST /v1/media/uploads: campi obbligatori", lambda s: set(body(s, "POST", "/v1/media/uploads").get("required", [])),
     {"name", "filename", "mediaType"}),
    ("POST /v1/media/uploads: valori di mediaType", lambda s: set(body(s, "POST", "/v1/media/uploads")["properties"]["mediaType"]["enum"]),
     {"image", "video", "audio", "document"}),
    ("POST /v1/media/uploads: sizeBytes massimo", lambda s: body(s, "POST", "/v1/media/uploads")["properties"]["sizeBytes"].get("maximum"), 1610612736),
    ("PATCH /v1/media/uploads/{id}: chiavi di ogni parte",
     lambda s: set(body(s, "PATCH", "/v1/media/uploads/{uploadId}")["properties"]["parts"]["items"]["properties"]),
     {"PartNumber", "ETag"}),
    ("PATCH /v1/media/uploads/{id}: stati", lambda s: set(response(s, "PATCH", "/v1/media/uploads/{uploadId}")["properties"]["status"]["enum"]),
     {"created", "processing", "ready", "error"}),
    ("GET /v1/users/me: campo isAiCreator", lambda s: "isAiCreator" in response(s, "GET", "/v1/users/me")["properties"], True),
]


def load(path):
    with open(path, encoding="utf-8") as handle:
        return json.load(handle)


def deref(spec, node, depth=0):
    if isinstance(node, dict):
        if "$ref" in node and depth < 8:
            target = spec
            for part in node["$ref"].lstrip("#/").split("/"):
                target = target[part]
            return deref(spec, target, depth + 1)
        return {k: deref(spec, v, depth) for k, v in node.items() if k not in ("example", "examples")}
    if isinstance(node, list):
        return [deref(spec, v, depth) for v in node]
    return node


def operation(spec, method, path):
    return spec["paths"][path][method.lower()]


def body(spec, method, path):
    content = deref(spec, operation(spec, method, path)["requestBody"])["content"]
    return content["application/json"]["schema"]


def response(spec, method, path):
    for code, resp in operation(spec, method, path)["responses"].items():
        if code.startswith("2"):
            content = deref(spec, resp).get("content", {})
            if "application/json" in content:
                return content["application/json"]["schema"]
    raise KeyError(f"nessuna risposta 2xx JSON per {method} {path}")


def scopes_of(op):
    return sorted({scope for requirement in op.get("security", []) for names in requirement.values() for scope in names})


def describe(schema, indent=0):
    pad = "  " * indent
    lines = []
    required = set(schema.get("required", []))
    for name, sub in schema.get("properties", {}).items():
        kind = sub.get("enum") or sub.get("type")
        limits = {k: sub[k] for k in ("minimum", "maximum", "minLength", "maxLength", "minItems", "maxItems") if k in sub}
        note = (sub.get("description") or "").replace("\n", " ")[:150]
        lines.append(f"{pad}- {name}{' *' if name in required else ''}: {kind} {limits or ''} {note}")
        if sub.get("type") == "object" or "properties" in sub:
            lines.extend(describe(sub, indent + 1))
        elif sub.get("type") == "array" and "properties" in sub.get("items", {}):
            lines.extend(describe(sub["items"], indent + 1))
    return lines


def cmd_paths(spec, needles):
    print(f"{len(spec['paths'])} percorsi nella specifica")
    for path, ops in sorted(spec["paths"].items()):
        if not needles or any(n in path for n in needles):
            for method, op in ops.items():
                if method in {"get", "post", "put", "patch", "delete"}:
                    print(f"{method.upper():6} {path}  scope={scopes_of(op)}  | {op.get('summary')}")


def cmd_show(spec, target):
    method, path = target.split(" ", 1)
    op = operation(spec, method, path)
    print(f"{method.upper()} {path}  scope={scopes_of(op)}\n{op.get('summary')}")
    print((op.get("description") or "").strip()[:1200])
    if "requestBody" in op:
        print("\nCORPO:")
        print("\n".join(describe(body(spec, method, path))))
    for code, resp in op["responses"].items():
        schema = deref(spec, resp).get("content", {}).get("application/json", {}).get("schema")
        print(f"\nRISPOSTA {code}: {resp.get('description', '')}")
        if schema and code.startswith("2"):
            print("\n".join(describe(schema)))


def cmd_verify(spec):
    problems = 0
    for method, path, expected_scopes in DOCUMENTED_ENDPOINTS:
        try:
            op = operation(spec, method, path)
        except KeyError:
            print(f"DIFFERENZA  {method} {path}: non esiste piu' nella specifica")
            problems += 1
            continue
        found = scopes_of(op)
        if expected_scopes is not None and found != sorted(expected_scopes):
            print(f"DIFFERENZA  {method} {path}: scope {found}, la skill dice {sorted(expected_scopes)}")
            problems += 1
        else:
            print(f"ok          {method} {path}  {found}")
    for label, read, expected in DOCUMENTED_FIELDS:
        try:
            found = read(spec)
        except (KeyError, TypeError) as exc:
            found = f"non trovato ({exc!r})"
        if found == expected:
            print(f"ok          {label}")
        else:
            print(f"DIFFERENZA  {label}: specifica={found!r}, skill={expected!r}")
            problems += 1
    print(f"\n{'Tutto coerente con la specifica.' if not problems else f'{problems} differenze: aggiorna la skill.'}")
    return 1 if problems else 0


def main(argv):
    if len(argv) < 3 or argv[1] not in {"paths", "show", "verify"}:
        print(__doc__)
        return 2
    spec = load(argv[2])
    if argv[1] == "paths":
        cmd_paths(spec, argv[3:])
    elif argv[1] == "show":
        cmd_show(spec, argv[3])
    else:
        return cmd_verify(spec)
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
