"""Unisce i pezzi del dataset v7 senza doppioni.
train_v7.jsonl = v6 riportato al formato di oggi (v6_train_anon) + frasi su cui le regole falliscono (gen_train) + eventi scritti a mano (diff_train)
test_v7.jsonl  = v6 test (v6_test_anon) + esempi distillati su case mai viste (gen_test)
Uso: python prepara_v7.py"""
import json, random


def leggi(f):
    return [l for l in open(f, encoding="utf-8") if l.strip()]


def chiave(l):
    m = json.loads(l)["messages"]
    return m[1]["content"].split("Richiesta: ")[-1].split("Modifica richiesta: ")[-1].strip().lower()


def bilancia(righe, tetto=1500, seme=3):
    """Non piu di 'tetto' esempi per tipo di evento (scritti a mano): evita che un caso domini."""
    import re
    per = {}
    for l in righe:
        a = json.loads(l)["messages"][2]["content"]
        k = (re.search(r"trigger: (\w+)", a) or re.search(r"(.)", a)).group(1) + ("n" if "notify" in a else "") + ("o" if "offset" in a else "")
        per.setdefault(k, []).append(l)
    out = []
    for k, v in per.items():
        random.Random(seme).shuffle(v); out += v[:tetto]
    return out


test = leggi("v6_test_anon.jsonl") + leggi("gen_test.jsonl") + leggi("diff_test.jsonl")
vietate = {chiave(l) for l in leggi("v6_test_anon.jsonl")}   # le frasi del test v6 non entrano nel train; gli esempi generati differiscono per casa
train, visti = [], set()
for l in leggi("v6_train_anon.jsonl") + leggi("gen_train.jsonl") + bilancia(leggi("diff_train.jsonl")):
    k = json.loads(l)["messages"][1]["content"]
    if k in visti or chiave(l) in vietate:
        continue
    visti.add(k); train.append(l)
random.Random(7).shuffle(train)
open("train_v7.jsonl", "w", encoding="utf-8").writelines(train)
open("test_v7.jsonl", "w", encoding="utf-8").writelines(test)
print("train_v7.jsonl:", len(train), " test_v7.jsonl:", len(test))
