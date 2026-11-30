"""Riporta il dataset v6 (train.jsonl / test.jsonl, nomi veri) nella forma ESATTA che l'add-on manda oggi alla rete:
- elenco entita senza servizi notify (in casa vera non sono entita); nell'oro notify.mobile_app_* -> notify.notify (poi l'add-on mette il telefono giusto)
- codici per nomi, parole fuori vocabolario, testi; ultima ripulitura come nell'add-on
- modifiche: testi dell'automazione attuale come $T e notify personali come notify.nN, come fa l'add-on
Uso: python anonimizza_v7.py <ingresso.jsonl> <uscita.jsonl>"""
import json, os, re, sys
sys.path.insert(0, os.environ.get("YAMLIC_APP", os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "yamlic", "app")))
import core

R = r"^(?:- )?([a-z_]+\.\S+) \((.*)\)$"
ATT = re.compile(r"\n\nAutomazione attuale:\n```yaml\n(.*?)```\n\nModifica richiesta: (.*)$", re.S)


def stati(ents):
    return [{"entity_id": e, "state": "", "attributes": {"friendly_name": n}} for e, n in ents]


def conv(line):
    m = json.loads(line)["messages"]
    u = m[1]["content"]
    mod = ATT.search(u)
    elenco = u.split("\n\nAutomazione attuale:")[0] if mod else u.split("\n\nRichiesta: ")[0]
    ents = [(e, n) for e, n in re.findall(R, elenco, re.M) if not e.startswith("notify.")]
    st = stati(ents)
    gold = re.sub(r"\bnotify\.(?!notify\b)[a-z0-9_]+", "notify.notify", core.extract_yaml(m[2]["content"]))
    nomi = [n for _, n in ents]
    if mod:
        att, prompt = mod.group(1).strip(), mod.group(2).strip()
        a = core.Anon(ents, prompt, nomi)
        a.texts.extend(t for t in core.testi_yaml(att) if t not in a.texts)
        ntf = {n: "notify.n%d" % i for i, n in enumerate(sorted(set(re.findall(r"\bnotify\.[a-z0-9_]+", att)) - core._LIBERI_NOTIFY), 1)}
        for n_, c_ in sorted(ntf.items(), key=lambda x: -len(x[0])):
            att = re.sub(r"(?<![\w.])%s(?![\w])" % re.escape(n_), c_, att)
            gold = gold.replace("notify.notify", c_) if n_ in m[2]["content"] else gold
        user = "Entita disponibili:\n%s\n\nAutomazione attuale:\n```yaml\n%s\n```\n\nModifica richiesta: %s" % (a.entity_lines(), a.forward_yaml(att), a.prompt)
        sysm = core.SYSTEM_MOD
    else:
        prompt = u.split("Richiesta: ", 1)[1]
        a = core.Anon(ents, prompt, nomi)
        user, sysm = a.outgoing(), core.SYSTEM
    user2 = core.ripulisci_uscita(user, st, [])
    out = core.ripulisci_uscita(a.forward_yaml(gold), st, [])
    if re.search(r"\.x\d+\b|_B\d+", user2 + out) or a.leaks(user2):
        return None
    return {"messages": [{"role": "system", "content": sysm}, {"role": "user", "content": user2},
                         {"role": "assistant", "content": "```yaml\n" + out + "\n```"}]}


if __name__ == "__main__":
    n = s = 0
    with open(sys.argv[2], "w", encoding="utf-8") as f:
        for line in open(sys.argv[1], encoding="utf-8"):
            if not line.strip():
                continue
            try:
                ex = conv(line)
            except Exception:
                ex = None
            if ex:
                f.write(json.dumps(ex, ensure_ascii=False) + "\n"); n += 1
            else:
                s += 1
    print(sys.argv[2], "esempi:", n, "scartati:", s)
