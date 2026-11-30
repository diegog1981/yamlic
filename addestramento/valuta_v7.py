"""Valuta un modello su test_v7.jsonl confrontando con la risposta giusta (non solo 'YAML valido').
Corretto = stessi trigger (tipo + entita + to/at/event), stesse azioni (servizio + entita), stesse entita nelle condizioni.
Uso: python valuta_v7.py <url llama.cpp> <chiave> [n=300] [seme=1] [file di test]
Esempio: python valuta_v7.py http://127.0.0.1:8091 test 300
Servizi online: imposta la variabile MODELLO (es. llama-3.3-70b-versatile) e usa come url la base del servizio (es. https://api.groq.com/openai)."""
import json, os, random, re, sys, urllib.request
import yaml


def estrai(t):
    m = re.search(r"```(?:yaml)?\n(.*?)```", t, re.S)
    return (m.group(1) if m else t).strip()


def firma(y):
    try:
        d = yaml.safe_load(y)
        if isinstance(d, list):
            d = d[0]
        if not isinstance(d, dict):
            return None
    except Exception:
        return None
    lista = lambda x: x if isinstance(x, list) else ([x] if x else [])
    trig = set()
    for t in lista(d.get("triggers") or d.get("trigger")):
        if isinstance(t, dict):
            trig.add((t.get("trigger") or t.get("platform"), str(sorted(lista(t.get("entity_id")))), str(t.get("to")), str(t.get("at")), str(t.get("event"))))
    az, cond = set(), set()

    def passi(xs):
        for a in lista(xs):
            if not isinstance(a, dict):
                continue
            s = a.get("action") or a.get("service")
            if s:
                es = lista(a.get("entity_id")) + lista((a.get("target") or {}).get("entity_id"))
                az.add((s, str(sorted(es))))
            for k in ("then", "else", "sequence"):
                passi(a.get(k))
            for o in lista(a.get("choose")):
                if isinstance(o, dict):
                    passi(o.get("sequence"))
            for c in lista(a.get("if")) + lista(a.get("conditions")):
                if isinstance(c, dict):
                    cond.add(str(sorted(lista(c.get("entity_id")))) + str(c.get("condition")))
    passi(d.get("actions") or d.get("action"))
    for c in lista(d.get("conditions") or d.get("condition")):
        if isinstance(c, dict):
            cond.add(str(sorted(lista(c.get("entity_id")))) + str(c.get("condition")))
    return trig, az, cond


def chiedi(url, key, msgs):
    corpo = {"messages": msgs, "temperature": 0.2, "max_tokens": 600}
    if os.environ.get("MODELLO"):   # per servizi online che vogliono il nome del modello
        corpo["model"] = os.environ["MODELLO"]
    body = json.dumps(corpo).encode()
    rq = urllib.request.Request(url.rstrip("/") + "/v1/chat/completions", data=body, headers={"Content-Type": "application/json", "Authorization": "Bearer " + key})
    with urllib.request.urlopen(rq, timeout=180) as r:
        return json.loads(r.read())["choices"][0]["message"]["content"]


if __name__ == "__main__":
    url, key = sys.argv[1], sys.argv[2]
    n = int(sys.argv[3]) if len(sys.argv) > 3 else 300
    L = [json.loads(l) for l in open(sys.argv[5] if len(sys.argv) > 5 else "test_v7.jsonl", encoding="utf-8") if l.strip()]
    random.Random(int(sys.argv[4]) if len(sys.argv) > 4 else 1).shuffle(L)
    tot = valide = giuste = 0
    per = {"modifica": [0, 0], "pezzo": [0, 0], "frase": [0, 0]}
    for ex in L[:n]:
        m = ex["messages"]
        tipo = "modifica" if "Modifica richiesta" in m[1]["content"] else ("pezzo" if m[1]["content"].rstrip().endswith("avvisami") else "frase")
        try:
            out = chiedi(url, key, m[:2])
        except Exception as e:
            out = ""
        p, g = firma(estrai(out)), firma(estrai(m[2]["content"]))
        tot += 1; per[tipo][1] += 1
        if p:
            valide += 1
        if p and g and p == g:
            giuste += 1; per[tipo][0] += 1
        print("\r%d/%d  validi %d  giusti %d" % (tot, n, valide, giuste), end="", flush=True)
    print("\nRISULTATO: validi %d/%d, GIUSTI %d/%d (%.0f%%)" % (valide, tot, giuste, tot, 100 * giuste / max(1, tot)))
    for k, (a, b) in per.items():
        if b:
            print("  %s: %d/%d" % (k, a, b))
