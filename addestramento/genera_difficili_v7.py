"""Esempi scritti a mano (risposta giusta costruita qui) per cose che le regole NON sanno fare:
elettrodomestico finito, campanello, batteria, luminosita, mezz'ora dopo il tramonto, TV accesa come condizione.
Stesso formato dell'add-on (via genera_v7.esempio). Uso: python genera_difficili_v7.py <n_case> <seme> <uscita>"""
import json, random, re, sys
import case_finte as cf
import genera_v7 as g
import verifica

NOT = "- action: notify.notify\n  data:\n    message: %s\n"


def luce(st, stanza):
    for pre in ("light.%s" % stanza, "light.lampadario_%s" % stanza, "light.shelly_%s" % stanza) + (() if stanza == "garage" else ("switch.%s_sonoff" % stanza,)):
        for s in st:
            if s["entity_id"].startswith(pre):
                return s["entity_id"]
    return None


def az_luce(e, on=True):
    return "- action: %s.turn_%s\n  target:\n    entity_id: %s\n" % (e.split(".")[0], "on" if on else "off", e)


def yaml_(alias, trig, azioni, cond="[]"):
    return "alias: %s\nmode: single\ntriggers:\n%sconditions: %s\nactions:\n%s" % (alias, trig, cond, azioni)


def casi(st, stanze, r):
    ids = {s["entity_id"] for s in st}
    out = []
    st_l = [s_ for s_ in stanze if luce(st, s_)]
    for el, nome in (("lavatrice", "lavatrice"), ("lavastoviglie", "lavastoviglie")):
        if "sensor.%s_potenza" % el in ids:
            fr = r.choice(["Quando la %s ha finito avvisami", "Avvisami quando finisce la %s", "Se la %s finisce il lavaggio mandami una notifica",
                           "mandami un messaggio quando la %s e' finita", "quando la %s ha terminato notificamelo"]) % nome
            trig = "- trigger: numeric_state\n  entity_id: sensor.%s_potenza\n  below: 5\n  for:\n    minutes: 2\n" % el
            out.append((fr, yaml_(fr, trig, NOT % ("%s finita" % nome.capitalize()))))
    if "binary_sensor.campanello" in ids:
        trig = "- trigger: state\n  entity_id: binary_sensor.campanello\n  to: 'on'\n"
        if "ingresso" in st_l and r.random() < 0.5:
            fr = r.choice(["Quando suona il campanello accendi la luce dell'ingresso", "se suonano alla porta accendi la luce dell'ingresso",
                           "appena qualcuno suona il campanello accendimi la luce dell'ingresso"])
            out.append((fr, yaml_(fr, trig, az_luce(luce(st, "ingresso")))))
        else:
            fr = r.choice(["Quando suona il campanello avvisami", "Avvisami se suonano alla porta", "mandami una notifica quando qualcuno suona"])
            out.append((fr, yaml_(fr, trig, NOT % "Hanno suonato il campanello")))
    if "sensor.sensore_porta_batteria" in ids:
        n = r.choice([10, 15, 20])
        fr = r.choice(["Avvisami quando la batteria del sensore della porta scende sotto il %d%%", "se la batteria del sensore porta e' sotto il %d%% mandami una notifica",
                       "quando il sensore della porta ha la batteria scarica (sotto %d%%) avvisami"]) % n
        trig = "- trigger: numeric_state\n  entity_id: sensor.sensore_porta_batteria\n  below: %d\n" % n
        out.append((fr, yaml_(fr, trig, NOT % "Batteria del sensore porta sotto il %d%%" % n)))
    for s in st:
        m = re.match(r"sensor\.luminosita_(\w+)$", s["entity_id"])
        if m and luce(st, m.group(1)):
            st_ = m.group(1); n = r.choice([30, 50, 100])
            dl = g.DEL.get(st_, "della " + st_)
            fr = r.choice(["Quando la luminosita in %s scende sotto %d lux accendi la luce %s" % (st_, n, dl),
                           "se in %s diventa buio (meno di %d lux) accendi la luce %s" % (st_, n, dl),
                           "accendi la luce %s quando la luce naturale in %s cala sotto i %d lux" % (dl, st_, n)])
            trig = "- trigger: numeric_state\n  entity_id: %s\n  below: %d\n" % (s["entity_id"], n)
            out.append((fr, yaml_(fr, trig, az_luce(luce(st, st_)))))
    if st_l:
        st_ = r.choice(st_l)
        off, testo = r.choice([("+00:30:00", "mezz'ora dopo il tramonto"), ("+00:15:00", "un quarto d'ora dopo il tramonto"), ("-00:30:00", "mezz'ora prima del tramonto"),
                               ("+01:00:00", "un'ora dopo il tramonto")])
        fr = r.choice(["%s accendi la luce %s", "accendi la luce %s %s"])
        fr = fr % ((testo, g.DEL.get(st_, "della " + st_)) if fr.startswith("%s accendi") else (g.DEL.get(st_, "della " + st_), testo))
        trig = "- trigger: sun\n  event: sunset\n  offset: '%s'\n" % off
        out.append((fr[0].upper() + fr[1:], yaml_(fr, trig, az_luce(luce(st, st_)))))
    if "media_player.tv_salotto" in ids:
        h = r.choice(["23", "0", "1"])
        fr = r.choice(["Alle %s se la TV e' accesa spegnila", "alle %s spegni la TV se e' ancora accesa", "Se alle %s la tv e' rimasta accesa spegnila"]) % h
        trig = "- trigger: time\n  at: '%02d:00:00'\n" % int(h)
        cond = "\n- condition: state\n  entity_id: media_player.tv_salotto\n  state: 'on'"
        out.append((fr, yaml_(fr, trig, "- action: media_player.turn_off\n  target:\n    entity_id: media_player.tv_salotto\n", cond)))
    return out


if __name__ == "__main__":
    n_case, seme, uscita = int(sys.argv[1]), int(sys.argv[2]), sys.argv[3]
    r = random.Random(seme); n = sc = 0
    with open(uscita, "w", encoding="utf-8") as f:
        for c in range(n_case):
            st, persone, stanze = cf.casa(seme * 100000 + c)
            io = "person." + persone[0].lower()
            for fr, y in casi(st, stanze, r):
                fr2 = g.parafrasi(fr, r) if r.random() < 0.4 else fr
                if verifica.controlla(fr, y, st):
                    sc += 1; continue
                ex = g.esempio(fr2, y, st, io)
                if ex:
                    f.write(json.dumps(ex, ensure_ascii=False) + "\n"); n += 1
                else:
                    sc += 1
    print(uscita, "esempi:", n, "scartati:", sc)
