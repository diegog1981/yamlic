"""Esempi v7 'distillati' dalle regole di Yamlic.
Per ogni casa finta: frase canonica (che le regole capiscono) -> YAML corretto delle regole (oro);
poi la stessa frase scritta in modo diverso (sinonimi, refusi, ordine, senza accenti) -> stesso oro.
Il formato dell'ingresso e IDENTICO a quello che l'add-on manda oggi alla rete (codici, vocabolario, ripulitura).
Uso: python genera_v7.py <n_case> <frasi_per_casa> <seme> <file_uscita>"""
import json, random, re, sys, os
sys.path.insert(0, os.environ.get("YAMLIC_APP", os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "yamlic", "app")))
import micro, core, verifica
import case_finte as cf

BUCO_DISATTIVO = False   # True: tiene anche le frasi che le regole capiscono

EVENTI = [
    "alle {ora}", "al tramonto", "all'alba", "{n} minuti dopo il tramonto", "{n} minuti prima dell'alba",
    "quando {pers} arriva a casa", "quando {pers} esce di casa", "quando esco di casa", "quando torno a casa",
    "quando la porta di ingresso si apre", "quando c'e' movimento in {st_mov}", "quando la temperatura in {st_temp} scende sotto i {t} gradi",
    "quando la temperatura in {st_temp} supera i {t2} gradi", "quando inizia a piovere", "quando non c'e' piu nessuno in casa",
    "quando la finestra della {st_fin} resta aperta per {n} minuti", "quando la porta di ingresso resta aperta per {n} minuti",
    "ogni giorno alle {ora}", "dal lunedi al venerdi alle {ora}", "ogni sabato alle {ora}",
]
CONDIZIONI = ["", "", "", ", ma solo se e' buio", ", ma solo se piove", ", ma solo se non c'e' nessuno in casa", ", ma solo se {pers} e' a casa",
              ", ma solo dopo il tramonto", ", ma solo nei giorni feriali"]
AZIONI = ["accendi la luce {st}", "spegni la luce {st}", "spegni tutte le luci", "accendi tutte le luci", "chiudi le tapparelle {st_cov}",
          "alza le tapparelle {st_cov}", "chiudi tutte le tapparelle", "mandami una notifica", "accendi la ventola {st_fan}",
          "imposta il termostato {st_cli} a {t} gradi", "accendi la luce {st} al {pct}%", "spegni la luce {st} dopo {n} minuti",
          "accendi la luce {st} e spegnila dopo {n} minuti", "spegni la TV", "accendi la presa {st_pre}"]
DEL = {"ingresso": "dell'ingresso", "studio": "dello studio", "giardino": "del giardino", "terrazzo": "del terrazzo", "garage": "del garage",
       "corridoio": "del corridoio", "soggiorno": "del soggiorno", "salotto": "del salotto", "bagno": "del bagno"}
SIN = [(r"\baccendi\b", ["accendi", "attiva", "metti accesa", "accendimi", "accendere", "appiccia"]), (r"\bspegni\b", ["spegni", "spengi", "disattiva", "spegnimi", "spegnere", "stuta", "smorza", "spegni 'sta", "levami"]),
       (r"\bal tramonto\b", ["al tramonto", "quando tramonta", "quando il sole va giu", "al calar del sole"]),
       (r"\ball'alba\b", ["all'alba", "quando sorge il sole", "al sorgere del sole"]), (r"\bchiudi\b", ["chiudi", "abbassa", "cala"]),
       (r"\balza\b", ["alza", "apri", "tira su"]), (r"\bmandami una notifica\b", ["mandami una notifica", "avvisami", "mandami un avviso sul telefono", "notificamelo"]),
       (r"\bquando esco di casa\b", ["quando esco di casa", "quando esco", "quando vado via di casa", "appena esco"]),
       (r"\bquando torno a casa\b", ["quando torno a casa", "quando rientro", "quando rientro a casa"]),
       (r"\bdal lunedi al venerdi\b", ["dal lunedi al venerdi", "nei giorni feriali", "da lunedi a venerdi"]),
       (r"\bquando inizia a piovere\b", ["quando inizia a piovere", "quando comincia a piovere", "se si mette a piovere"]),
       (r"\bnon c'e' piu nessuno in casa\b", ["non c'e' piu nessuno in casa", "la casa resta vuota", "escono tutti"])]


def riempi(t, r, ctx):
    return t.format(**{k: (r.choice(v) if isinstance(v, list) else v) for k, v in ctx.items()})


def parafrasi(f, r):
    for pat, alt in SIN:
        if re.search(pat, f) and r.random() < 0.7:
            f = re.sub(pat, r.choice(alt), f, count=1)
    if r.random() < 0.3:   # azione prima dell'evento
        m = re.match(r"^(.+?), (accendi|spegni|chiudi|alza|mandami|imposta|attiva|disattiva|abbassa|apri)(.+)$", f)
        if m and "ma solo" not in f:
            f = m.group(2) + m.group(3) + " " + m.group(1)
    if r.random() < 0.2:
        f = r.choice(["per favore ", "vorrei che ", "fai che ", "puoi fare che ", "senti, ", "allora ", "mi serve che ", "ogni volta che posso, "]) + f
    if r.random() < 0.2:
        f = f.replace(",", "")
    if r.random() < 0.15:
        f = f.replace(" luce ", " lampadina ").replace(" tapparelle ", " serrande ")
    if r.random() < 0.1:   # due refusi
        for _ in range(2):
            i = r.randrange(1, max(2, len(f) - 1))
            if f[i].isalpha():
                f = f[:i] + f[i] + f[i:]
    if r.random() < 0.15:   # refuso
        i = r.randrange(1, max(2, len(f) - 1))
        if f[i].isalpha():
            f = f[:i] + f[i + 1:]
    f = f.replace("e'", r.choice(["è", "e'", "e"]))
    return f[0].upper() + f[1:] if r.random() < 0.7 else f


def esempio(prompt, oro, st, io):
    oro = re.sub(r"^alias: .*$", lambda m: "alias: " + json.dumps(prompt[:60], ensure_ascii=False)[1:-1].replace(": ", " - "), oro, count=1, flags=re.M)
    ents, _ = core.select_entities(st, prompt, io)
    ids = {e for e, _ in ents}
    usati = set(re.findall(r"\b(?:light|switch|cover|fan|climate|binary_sensor|sensor|person|media_player|weather)\.[a-z0-9_]+", oro))
    usati &= {x["entity_id"] for x in st}   # solo entita (non servizi come light.turn_off)
    if not usati <= ids:
        return None
    a = core.Anon(ents, prompt, [(s.get("attributes") or {}).get("friendly_name", "") for s in st])
    out = core.ripulisci_uscita(a.outgoing(), st, [])
    sm = core.SYSTEM + ((" L'utente che scrive e %s." % a.alias[io]) if io in a.alias else "")
    gold = core.ripulisci_uscita(a.forward_yaml(oro), st, [])
    if re.search(r"\.x\d+\b|_B\d+", gold + out):   # qualcosa senza codice coerente: scarto
        return None
    return {"messages": [{"role": "system", "content": sm}, {"role": "user", "content": out}, {"role": "assistant", "content": "```yaml\n" + gold + "\n```"}]}


def genera(n_case, per_casa, seme, uscita):
    r = random.Random(seme)
    n = scarti = 0
    with open(uscita, "w", encoding="utf-8") as f:
        for c in range(n_case):
            st, persone, stanze = cf.casa(seme * 100000 + c)
            io = "person." + persone[0].lower()
            has = lambda pre: [s["entity_id"].split(".", 1)[1].split("_", 1)[-1].split("_sonoff")[0] for s in st if s["entity_id"].startswith(pre)]
            luci = [s_ for s_ in stanze]
            ctx = {"ora": ["%d" % h for h in range(6, 24)] + ["7:30", "22:15", "18:45"], "n": ["2", "5", "10", "15", "30"], "t": ["18", "19", "20", "21"],
                   "t2": ["26", "27", "28"], "pct": ["30", "50", "80"], "pers": persone[1:] or persone,
                   "st": [DEL.get(s_, "della " + s_) for s_ in luci],
                   "st_mov": [s_ for s_ in stanze if "binary_sensor.movimento_" + s_ in {x["entity_id"] for x in st}] or None,
                   "st_temp": [s_ for s_ in stanze if "sensor.temperatura_" + s_ in {x["entity_id"] for x in st}] or None,
                   "st_fin": [s_ for s_ in stanze if "binary_sensor.finestra_" + s_ in {x["entity_id"] for x in st}] or None,
                   "st_cov": [DEL.get(s_, "della " + s_) for s_ in stanze if "cover.tapparella_" + s_ in {x["entity_id"] for x in st}] or None,
                   "st_fan": [DEL.get(s_, "della " + s_) for s_ in stanze if "fan.ventola_" + s_ in {x["entity_id"] for x in st}] or None,
                   "st_cli": [DEL.get(s_, "della " + s_) for s_ in stanze if "climate." + s_ in {x["entity_id"] for x in st}] or None,
                   "st_pre": [DEL.get(s_, "della " + s_) for s_ in stanze if "switch.presa_" + s_ in {x["entity_id"] for x in st}] or None}
            usabili = lambda ts: [t for t in ts if all(ctx.get(k) for k in re.findall(r"\{(\w+)\}", t))]
            ev, co, az = usabili(EVENTI), usabili(CONDIZIONI), usabili(AZIONI)
            if "media_player.tv_salotto" not in {x["entity_id"] for x in st}:
                az = [a for a in az if "TV" not in a]
            fatti = 0
            for _ in range(per_casa * 4):
                if fatti >= per_casa:
                    break
                pezzo = r.random() < 0.2
                e = riempi(r.choice(ev), r, ctx)
                if pezzo:   # come l'add-on chiede i pezzi all'AI
                    can = "Quando %s, avvisami" % re.sub(r"^quando ", "", e) if e.startswith("quando") else "%s, avvisami" % e
                else:
                    az_ = r.sample(az, r.choice([1, 1, 2]))
                    can = e + riempi(r.choice(co), r, ctx) + ", " + " e ".join(riempi(a, r, ctx) for a in az_)
                    can = can[0].upper() + can[1:]
                try:
                    res = micro.costruisci(can, st, [], io, None, {}, True, {})
                except Exception:
                    res = None
                if not res or "yaml" not in res or res.get("domanda"):
                    scarti += 1; continue
                oro = res["yaml"]
                if verifica.controlla(can, oro, st):
                    scarti += 1; continue
                varianti = [parafrasi(can, r) for _ in range(3)]
                if r.random() < 0.08:
                    varianti.append(can)   # poche frasi "pulite" per tenere il formato
                for variante in dict.fromkeys(varianti):
                    if variante != can and not BUCO_DISATTIVO:
                        try:
                            rv = micro.costruisci(variante, st, [], io, None, {}, True, {})
                        except Exception:
                            rv = None
                        if rv and "yaml" in rv and not rv.get("domanda"):
                            continue   # le regole la capiscono gia: all'AI non arriva, non serve
                    ex = esempio(variante, oro, st, io)
                    if ex:
                        f.write(json.dumps(ex, ensure_ascii=False) + "\n"); n += 1; fatti += 1
    print(uscita, "esempi:", n, "scartati:", scarti)


if __name__ == "__main__":
    genera(int(sys.argv[1]), int(sys.argv[2]), int(sys.argv[3]), sys.argv[4])
