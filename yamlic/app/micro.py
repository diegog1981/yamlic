"""Micro-frasi: la richiesta viene divisa in pezzi (quando, condizioni, azioni, eccezioni), risolta con regole
e riassemblata qui. Il modello serve solo per le azioni che le regole non capiscono (una micro-frase alla volta).
Regola d'oro: se resta una parola non capita non si indovina (costruisci ritorna None e si usa il metodo classico)."""
import re

import yaml

import core

GIORNI_IT = {"lunedi": "mon", "martedi": "tue", "mercoledi": "wed", "giovedi": "thu", "venerdi": "fri", "sabato": "sat", "domenica": "sun"}
FERIALI, WEEKEND = ["mon", "tue", "wed", "thu", "fri"], ["sat", "sun"]
STANZE = ("soggiorno", "salotto", "salone", "living", "cucina", "bagno", "cameretta", "camera", "giardino", "esterno", "ingresso",
          "corridoio", "studio", "mansarda", "taverna", "lavanderia", "terrazzo", "balcone", "garage", "cantina", "ufficio", "veranda", "isola", "tavolo", "scale", "scala",
          "patio", "portico", "cortile", "box", "disimpegno", "pianerottolo", "sgabuzzino", "dispensa", "sottotetto", "soffitta", "ripostiglio", "androne", "atrio", "loggia", "tettoia", "piscina", "orto", "entrata")
VERBI = {"accend": "turn_on", "riaccend": "turn_on", "spegn": "turn_off", "apr": "open_cover", "riapr": "open_cover", "alz": "open_cover",
         "chiud": "close_cover", "richiud": "close_cover", "abbass": "close_cover",
         "avvia": "start", "riavvia": "start", "ferma": "stop", "blocca": "lock", "sblocca": "unlock"}
_V = r"(?:ri)?(?:accend|spegn|apr|chiud)\w*|alz\w+|abbass\w+|(?:ri)?avvia\w*|ferma\w*|blocca\w*|sblocca\w*|(?:dis)?inserisc\w*|disattiva\w*|disarma\w*|arma(?= l'allarme| il sistema)|attiva(?= l'allarme| lo allarme)"
_NOTIFICA = r"(?:avvisa\s+(?!tutt)[a-z]{3,}|avvisami|avvertimi|notificami|(?:mandami|inviami|manda|invia)\s+(?:una\s+|un\s+)?(?:notifica|avviso|messaggio(?:\s+con\s+scritto)?)(?:\s+(?:sul|al)\s+(?:mio\s+)?(?:telefono|cellulare))?)"
_ANNUNCIO = r"(?:annuncia|annunciami|fai (?:un )?annuncio|di'|dillo|fai dire)"
# dove si puo tagliare: virgole/punti, "poi", e "e/ma" solo se dopo viene un verbo o un nuovo quando/se
_INIZIO = r"(?:(?:metti|imposta|porta|riporta|rimanda)\b|(?:%s)\b|%s\b|%s\b|quando\b|appena\b|se\b|alle\b|all'|al tramonto|a mezz|dopo\b|poi\b|\d+ minuti (?:prima|dopo))" % (_V, _NOTIFICA, _ANNUNCIO)
_TAGLIO = re.compile(r"(?<!\d)[.;!?]+(?!\d)\s*|,\s*(?:(?:e|ma)\s+)?(?:poi\s+)?|\s+(?:e|ed|ma)\s+poi\s+|\s+poi\s+|\s+(?:e|ed|ma|mentre|invece)\s+(?=%s)" % _INIZIO)
# parole che si possono ignorare senza perdere significato
VUOTE = set("""il lo la i gli le l un uno una di del dello della dei degli delle d in nel nello nella nei nelle a al allo alla ai agli alle
su sul sulla sullo e ed che mi me si ci poi anche pure tutte tutti tutta tutto ogni volta giorno giorni per favore automaticamente
allora quindi inoltre per_favore voglio vorrei con ma sera mattina""".split())


def _n(s):
    s = (s or "").lower().replace("’", "'")
    s = re.sub(r"(?<=\w)è", "e", s)
    for a, b in (("ì", "i"), ("à", "a"), ("ò", "o"), ("ù", "u"), ("é", "e")):
        s = s.replace(a, b)
    return s.replace("è", "e'").replace("e''", "e'")


def _togli(testo, m):
    return (testo[:m.start()] + " " + testo[m.end():]).strip()


def _resto(testo):
    return [w for w in re.findall(r"[a-z0-9%]+", testo) if w not in VUOTE]


def _hhmm(h, m, coda=""):
    h, m = int(h), int(m or 0)
    if re.search(r"sera|pomeriggio|notte", coda or "") and 1 <= h < 12 and not ("notte" in coda and h <= 4):
        h += 12
    if h == 24:
        h = 0
    return "%02d:%02d:00" % (h, m) if h < 24 and m < 60 else None


_ORA = r"(\d{1,2})(?:(?:[:.]|\s+e\s+)(\d{2}|mezz[oa]))?(?:\s+(di sera|del pomeriggio|di notte|di mattina))?"


def _ora_gruppi(g):
    mm = g[1]
    return _hhmm(g[0], 30 if mm and mm.startswith("mezz") else mm, g[2])


def _durata(n, u):
    n = 1 if n in ("un", "una") else 30 if n.startswith("mezz") else int(n)
    return {("seconds" if u.startswith("second") else "hours" if u.startswith("or") else "minutes"): n}


_PER = r"(?:per|da)\s+(?:piu\s+di\s+|oltre\s+|almeno\s+)?(\d+|un|una|mezz')\s*(second[oi]|minut[oi]|or[ae]|ora)\b"


# ---------- domande all'utente ----------
class Domanda(Exception):
    """Un pezzo e dubbio: lo chiede Yamlic (non l'AI). La risposta torna in risposte[chiave]."""
    def __init__(self, chiave, testo, opzioni=(), multi=False, riscrivi=False, ricorda=""):
        super().__init__(testo)
        self.d = {"tipo": "micro", "chiave": chiave, "testo": testo, "opzioni": list(opzioni), "multi": multi, "riscrivi": riscrivi, "ricorda": ricorda}


_DOM_VERBO = {"turn_on": ("light", "switch", "fan", "media_player", "input_boolean"), "turn_off": ("light", "switch", "fan", "media_player", "input_boolean"),
              "open_cover": ("cover",), "close_cover": ("cover",), "start": ("vacuum", "switch", "fan"), "stop": ("vacuum", "switch", "fan"),
              "lock": ("lock",), "unlock": ("lock",)}
# parole che cambiano il senso: scegliere solo il dispositivo non basta, il pezzo va riscritto
_PESANTI = re.compile(r"\b(?:non|solo|se|quando|prima|dopo|finche|mentre|altrimenti|oppure|piano|lentamente|gradualmente|meta|volte|ogni|tra|fino)\b|\d")


def _opz(casa, ids):
    return [{"valore": {"entita": [e]}, "nome": casa.nome(e), "dettaglio": e} for e in ids]


def scegli(casa, chiave, testo, ids):
    """Piu dispositivi possibili: torna quelli scelti dall'utente, oppure fa la domanda."""
    r = (casa.risposte.get(chiave) or {}).get("entita")
    r = [e for e in r or [] if e in ids]
    if r:
        return r
    r = ricordata(casa, chiave, ids)
    if r:
        return r
    raise Domanda(chiave, testo, _opz(casa, ids), multi=True, ricorda=chiave)


def ricordata(casa, chiave, ids=None):
    r = [e for e in casa.memoria.get(chiave) or [] if e in casa.by and (ids is None or e in ids)]
    if r and len(r) == len(casa.memoria[chiave]):
        casa.usata.append("uso la scelta che hai gia fatto: %s" % ", ".join(casa.nome(e) for e in r))
        return r
    return []


def candidati(casa, frase, verbo):
    """Dispositivi compatibili col verbo, prima quelli con piu parole in comune col pezzo."""
    parole = set(_resto(frase))
    out = []
    for s in casa.states:
        e = s["entity_id"]
        if core._dom(e) not in _DOM_VERBO.get(verbo, ()) or not casa.vivo(s) or (core._dom(e) == "switch" and core.NOT_LIGHT.search(core._t(s)) and not parole & set(re.findall(r"\w+", casa.testo(s)))):
            continue
        comuni = len(parole & set(re.findall(r"[a-z0-9]+", casa.testo(s))))
        # senza parole in comune propongo solo cose "normali": per accendi/spegni le luci vere
        if not comuni and verbo in ("turn_on", "turn_off") and (not core.is_light_like(e, core._t(s)) or re.search(r"status|display|schermo", casa.testo(s))):
            continue
        out.append((-comuni, casa.nome(e).lower(), e))
    return [x[2] for x in sorted(out)][:8]


def plausibile(azioni, frase):
    """Proposta dell'AI: "spegni la lampada" (uno solo) non puo toccare piu dispositivi."""
    if any(str(a.get("action", "")).split(".")[0] in ("update", "homeassistant", "persistent_notification", "automation", "script", "shell_command", "hassio", "backup")
           or any(str(e).startswith(("update.", "automation.", "script.", "button.")) for e in _lista((a.get("target") or {}).get("entity_id"))) for a in azioni):
        return False   # "spegni la stufa" non puo diventare un aggiornamento firmware o una automazione
    n = sum(len(_lista((a.get("target") or {}).get("entity_id"))) for a in azioni)
    plurale = re.search(r"\b(?:le|i|gli|tutt\w+|e)\b", frase)
    return bool(plurale) or n <= 1


# ---------- entita ----------
class Casa:
    def __init__(self, states):
        aggiungi_stanze(states)
        self.states = [s for s in states]
        self.by = {s["entity_id"]: s for s in states}
        self.risposte, self.domande, self.pezzo = {}, False, ""
        self.memoria, self.usata = {}, []
        self.contesto = []   # stanza citata nel "quando": vale per "accendi i faretti"

    def testo(self, s):
        return _n(core._t(s))

    def vivo(self, s):
        """Disponibile, oppure sistemato dall'utente in "La tua casa" (se e offline per poco resta valido)."""
        a = s.get("attributes") or {}
        return s.get("state") != "unavailable" or bool(a.get("_stanza_utente") or a.get("_funzione"))

    def classe(self, s):
        return (s.get("attributes") or {}).get("device_class")

    def nome(self, eid):
        return (self.by.get(eid, {}).get("attributes") or {}).get("friendly_name") or eid

    def _in_stanza(self, s, stanze, largo=False):
        t = self.testo(s)
        gruppi = set()
        for r in stanze:
            gruppi |= core.room_words(r)
        if not any(re.search(r"\b%s\b" % g, t) for g in gruppi):
            return False
        # "bagno camera" non e la "camera": se il nome ha anche un'altra stanza non citata e l'area non e quella cercata, si scarta
        area = _n((s.get("attributes") or {}).get("_area", ""))
        altre = [r for r in STANZE if r not in gruppi and r not in ("isola", "tavolo", "esterno") and re.search(r"\b%s\b" % r, area)]
        return largo or not altre or any(area == g for g in gruppi)

    def luci(self, stanze=(), largo=False):
        if stanze and list(stanze) in (["giardino"], ["esterno"]):   # "esterni isola" non e il giardino
            lett = [e for e in self.luci() if re.search(r"\bgiardino\b", self.testo(self.by[e]))]
            if lett:
                return lett
        out = []
        for s in self.states:
            e = s["entity_id"]
            if core._dom(e) not in ("light", "switch") or not self.vivo(s):
                continue
            t = core._t(s)
            solo_stanza = _n((s.get("attributes") or {}).get("friendly_name", "")).strip() in stanze   # interruttore chiamato come la stanza
            detta = (s.get("attributes") or {}).get("_funzione")   # correzione dell'utente: vince sulle regole
            if detta and detta != "luce":
                continue
            if not detta and (core.NOT_LIGHT.search(t) or (core._dom(e) == "switch" and not core.LIGHT_LIKE.search(t) and not solo_stanza)):
                continue
            if stanze and not self._in_stanza(s, stanze, largo):
                continue
            out.append(e)
        if stanze and not out and not largo:   # es. nel "bagno" l'unica luce e in "Bagno Camera"
            return self.luci(stanze, True)
        return out

    def incerti(self, stanze):
        """Interruttori della stanza di cui non si sa cosa comandano (potrebbero essere luci)."""
        out = []
        for s in self.states:
            e, t = s["entity_id"], core._t(s)
            if core._dom(e) != "switch" or not self.vivo(s) or core.NOT_LIGHT.search(t) or core.LIGHT_LIKE.search(t):
                continue
            if (s.get("attributes") or {}).get("_funzione") not in (None, "", "luce"):
                continue
            if self._in_stanza(s, stanze, True):
                out.append(e)
        return out

    def dubbia(self, e, stanze):
        """Il nome cita anche un'altra stanza: "Ingresso bagno" fra le luci dell'ingresso."""
        gruppi = set()
        for r in stanze:
            gruppi |= core.room_words(r)
        a = (self.by.get(e) or {}).get("attributes") or {}
        if a.get("_stanza_utente") and _n(a.get("_area", "")) in gruppi:   # la stanza l'ha scelta l'utente: nessun dubbio
            return False
        nm = _n(self.nome(e))
        return any(re.search(r"\b%s\b" % r, nm) for r in STANZE if r not in gruppi and r not in ("isola", "tavolo", "esterno"))

    def tende(self, stanze=(), largo=False):
        out = [s["entity_id"] for s in self.states if core._dom(s["entity_id"]) == "cover" and self.vivo(s)
               and self.classe(s) not in ("garage", "gate", "door") and (not stanze or self._in_stanza(s, stanze, largo))]
        return self.tende(stanze, True) if stanze and not out and not largo else out

    def tv(self, stanze=()):
        best = []
        for s in self.states:
            e, t = s["entity_id"], self.testo(s)
            if core._dom(e) != "media_player" or not self.vivo(s) or not (self.classe(s) == "tv" or re.search(r"\btv\b|televis", t)):
                continue
            if re.search(r"soundbar|spotify|tablet|tab a\d", t):
                continue
            ide = e.split(".")[1].replace("_", " ")
            p = (3 if re.search(r"\btv\b", ide) else 0) + sum(2 for r in stanze if re.search(r"\b%s\b" % r, ide)) \
                + sum(1 for r in stanze if self._in_stanza(s, [r])) - len(ide) / 100.0
            best.append((p, e))
        return [max(best)[1]] if best else []

    def tv_tutte(self, stanze=()):
        out = []
        for s in self.states:
            e, t = s["entity_id"], self.testo(s)
            if core._dom(e) != "media_player" or not self.vivo(s) or not (self.classe(s) == "tv" or re.search(r"\btv\b|televis", t)):
                continue
            if re.search(r"soundbar|spotify|tablet|tab a\d", t) or (stanze and not self._in_stanza(s, stanze, True)):
                continue
            out.append(e)
        return out

    def unico(self, parola):
        """La parola e nel nome di una sola entita comandabile e non e generica."""
        if len(parola) < 6 or parola in STANZE or parola in core.GENERIC or re.fullmatch(_COSE + "|" + _APPARECCHI, parola):
            return None
        h = [s["entity_id"] for s in self.states if core._dom(s["entity_id"]) in ("light", "switch", "fan", "input_boolean") and self.vivo(s)
             and parola in _n((s.get("attributes") or {}).get("friendly_name", "")).split() and not core.NOT_LIGHT.search(core._t(s).replace("stuf", "").replace("caffe", ""))]
        return h[0] if len(h) == 1 else None

    def per_nome(self, frase, domini=("light", "switch", "fan", "input_boolean", "cover", "media_player", "vacuum")):
        """Entita il cui nome (almeno 2 parole, o 1 parola lunga) compare per intero nella frase."""
        hit = []
        for s in self.states:
            if core._dom(s["entity_id"]) not in domini or not self.vivo(s):
                continue
            nm = _n((s.get("attributes") or {}).get("friendly_name", "")).strip()
            corto = re.sub(r"\s+(?:%s)$" % "|".join(STANZE), "", nm)
            sopr = _n((s.get("attributes") or {}).get("_soprannome", "")).strip()
            if sopr and re.search(r"\b%s\b" % re.escape(sopr), frase):
                hit.append((100 + len(sopr), s["entity_id"], sopr))
                continue
            for n_ in dict.fromkeys([nm, corto]):
                if len(n_) >= 5 and (n_ == nm or (len(n_.split()) >= 2 and not re.match(_COSE + r"\b", n_.split()[-1]))) and re.search(r"\b%s\b" % re.escape(n_), frase):
                    hit.append((len(n_), s["entity_id"], n_))
                    break
        if not hit:
            return [], ""
        top = max(h[0] for h in hit)
        sel = [h for h in hit if h[0] == top]
        return [h[1] for h in sel], sel[0][2]


def simile(testo, casa):
    """Unica entita comandabile il cui nome+id contiene tutte le parole dette (almeno 3). None se zero o piu di una."""
    parole = {w for w in _resto(testo) if len(w) > 1}
    if len(parole) < 2:
        return None
    hit = [s["entity_id"] for s in casa.states if core._dom(s["entity_id"]) in ("light", "switch", "fan", "cover", "media_player", "input_boolean")
           and casa.vivo(s) and parole <= set(re.findall(r"[a-z0-9]+", casa.testo(s)))]
    if not hit:   # singolare/plurale: "barre" = "barra", "faretti" = "faretto"
        radici = [w[:-1] if len(w) > 4 else w for w in parole]
        hit = [s["entity_id"] for s in casa.states if core._dom(s["entity_id"]) in ("light", "switch", "fan", "cover", "media_player", "input_boolean")
               and casa.vivo(s) and all(re.search(r"\b%s" % re.escape(r_), casa.testo(s)) for r_ in radici)]
    if len(parole) < 3 and len(hit) != 1:
        return None
    return hit[0] if len(hit) == 1 else None


# ---------- gruppi di bersagli ("le luci del giardino e la tv del soggiorno") ----------
_COSE = r"(luc[ei]|lampade?|lampadina|faretti|illuminazione|tende?|tapparell[ae]|serrand[ae]|tv|tele|televisione|televisore)"
_APPARECCHI = r"(?:ventilatore|ventola|serratura|robot aspirapolvere|robot|aspirapolvere|termostato|climatizzatore|condizionatore|riscaldamento|stufa|caldaia|radiatore|pompa di calore)"
_DOM_APP = {"vent": "fan", "serr": "lock", "robo": "vacuum", "aspi": "vacuum", "term": "climate", "clim": "climate", "cond": "climate", "risc": "climate", "stuf": "climate", "cald": "climate", "radi": "climate", "pomp": "climate"}


def apparecchi(frase, casa, avv):
    """'il ventilatore in camera', 'la serratura': entita del tipo giusto, unica (nella stanza se detta)."""
    ids = []
    rx = re.compile(r"\b(%s)\b(?:\s+(?:della porta|del portone))?(?:\s+(?:d'ingresso|di ingresso))?(?:%s)?" % (_APPARECCHI, _STANZA))
    while True:
        m = rx.search(frase)
        if not m:
            return ids, frase
        dom = _DOM_APP[m.group(1)[:4]]
        cand = [s["entity_id"] for s in casa.states if core._dom(s["entity_id"]) == dom and casa.vivo(s)]
        if m.group(2):
            cand = [e for e in cand if casa._in_stanza(casa.by[e], [m.group(2)], True)]
        if len(cand) != 1:
            return None, frase
        ids += cand
        frase = _togli(frase, m)


_STANZA = r"(?:\s+(?:del|dello|della|dell'|dei|delle|in|nel|nella|nell'|di|al|allo|alla|all')\s*(?:mio\s+|mia\s+)?(%s)\b)" % "|".join(STANZE)
_BASE = STANZE


def aggiungi_stanze(states):
    """Stanze nuove della casa (aree di HA o scritte dall'utente, es. "sala da pranzo") capite anche nelle frasi."""
    global STANZE, _STANZA
    nuove = []
    for s in states:
        ar = " ".join(_n((s.get("attributes") or {}).get("_area") or "").split())
        if len(ar) >= 4 and re.fullmatch(r"[a-z' ]+", ar) and ar not in STANZE and ar not in nuove and not any(re.search(r"\b%s\b" % r, ar) for r in _BASE):
            nuove.append(ar)
    if nuove:
        STANZE = tuple(sorted(nuove, key=len, reverse=True)) + STANZE
        _STANZA = r"(?:\s+(?:del|dello|della|dell'|dei|delle|in|nel|nella|nell'|di|al|allo|alla|all')\s*(?:mio\s+|mia\s+)?(%s)\b)" % "|".join(STANZE)


def _luogo_dopo(p):
    """'spegni in salotto le luci' -> 'spegni le luci in salotto'."""
    p = " ".join(p.split())
    return re.sub(r"\b((?:ri)?(?:accendi|spegni|apri|chiudi|alza|abbassa))\s+((?:in|nel|nella|nell')\s*[a-z]+)\s+((?:le|la|il|i|gli|l')\s*[a-z]+)\b", r"\1 \3 \2", p, count=1)


def bersagli(frase, casa, avv, verbo=None):
    """Ritorna (lista di entita, frase residua)."""
    frase = re.sub(r"^((?:in|nel|nella|nell')\s*[a-z]+)\s+((?:le|la|il|i|gli|l')\s*[a-z]+)\b", r"\2 \1", " ".join((frase or "").split()))   # "in salotto le luci" -> "le luci in salotto"
    def _parole(x):
        return sorted(w for w in re.findall(r"[a-z0-9]+", x) if w not in ("il", "lo", "la", "i", "gli", "le", "l", "di", "del", "dello", "della", "dell", "dei", "delle", "in", "nel", "nella"))
    detto = _parole(frase)
    esatti = [s_["entity_id"] for s_ in casa.states if core._dom(s_["entity_id"]) in ("light", "switch", "fan", "cover") and casa.vivo(s_)
              and _parole(" ".join(_n(casa.nome(s_["entity_id"])).split())) == detto]
    if not esatti and len(detto) == 2 and "luce" in detto:   # "la luce ingresso" = il dispositivo "Ingresso"
        esatti = [s_["entity_id"] for s_ in casa.states if core._dom(s_["entity_id"]) in ("light", "switch") and casa.vivo(s_)
                  and _parole(" ".join(_n(casa.nome(s_["entity_id"])).split())) == [w for w in detto if w != "luce"]]
    if len(esatti) == 1 and len(detto) >= 2:   # nome detto per intero
        return esatti, ""
    for s_ in casa.states:   # "la luce ingresso bagno" = il dispositivo "Ingresso bagno": "luce" non e un secondo bersaglio
        nm = " ".join(_n(casa.nome(s_["entity_id"])).split())
        if core._dom(s_["entity_id"]) in ("light", "switch") and len(nm.split()) >= 2 and casa.vivo(s_) and not re.search(r"\bluc[ei]\b", nm):
            frase = re.sub(r"\bluce (?=%s\b(?! (?:camera|salotto|cucina)))" % re.escape(nm), "", frase)
    ids, frase = apparecchi(frase, casa, avv)
    if ids is None:
        return None, frase
    for w in re.findall(r"[a-z]+", frase):   # "il lampadario", "la piantana"
        u = casa.unico(w)
        intero = casa.per_nome(frase)[1]
        if len(intero.split()) >= 2 and w in intero.split():   # parte di un nome detto per intero ("faretti veletta")
            u = None
        if u and not re.search(r"\b%s\s+(?:del|della|dell'|in|nel)" % w, frase) and u not in ids:
            ids.append(u); frase = re.sub(r"\b%s\b" % w, " ", frase, count=1)
    # "stufetta del bagno" -> entita che si chiama "Stufetta bagno"
    for s_ in casa.states:
        e = s_["entity_id"]
        nm_ = _n((s_.get("attributes") or {}).get("friendly_name", "")).split()
        if core._dom(e) in ("light", "switch", "fan") and casa.vivo(s_) and len(nm_) >= 2 and not re.fullmatch(_COSE, nm_[0]):
            rx_ = r"\b" + r"\s+(?:(?:del|della|dello|dell'|di|in|nel|nella)\s*)?".join(re.escape(x) for x in nm_ if x not in ("del", "della", "di")) + r"\b"
            m_ = re.search(rx_, frase)
            if m_ and e not in ids:
                ids.append(e); frase = _togli(frase, m_)
    esatti, nm = casa.per_nome(frase)
    sopr = bool(esatti) and nm == _n((casa.by[esatti[0]].get("attributes") or {}).get("_soprannome", "")).strip()
    if sopr:
        ids += esatti
        frase = re.sub(r"\b%s\b" % re.escape(nm), " ", frase)
    elif esatti and len(nm.split()) >= 2 and (not re.fullmatch(r"(?:tv|luc[ei]|tend[ae])\s+(?:%s)" % "|".join(STANZE), nm) or len(esatti) == 1):
        ids += esatti[:1]
        frase = re.sub(r"\b%s\b" % re.escape(nm), " ", frase)
    rx = re.compile(r"\b%s\b(?:%s)?" % (_COSE, _STANZA))
    while True:
        m = rx.search(frase)
        if not m:
            break
        cosa, stanza = m.group(1), m.group(2)
        st = [stanza] if stanza else []
        if cosa.startswith(("tv", "tele")):
            trovati = casa.tv(st or ["soggiorno", "salotto"])
        elif cosa.startswith(("tend", "tappar", "serrand")):
            trovati = casa.tende(st)
        else:
            trovati = casa.luci(st)
            if cosa == "faretti":
                solo = [e for e in trovati if "farett" in casa.testo(casa.by[e])]
                trovati = solo or trovati
            tutte = bool(re.search(r"\btutt\w*\s+(?:le\s+|i\s+)?$", frase[:m.start()]))
            if not st and not tutte and casa.contesto:
                vicine = [e for e in casa.luci(casa.contesto) if e in trovati or cosa != "faretti"]
                if not vicine:
                    return None, frase
                trovati = vicine
                avv.append("\"%s\" senza stanza: uso quelle di '%s' (citata nel quando)" % (cosa, " ".join(casa.contesto)))
            elif not st and not tutte and cosa == "faretti" and len(trovati) > 1:
                if not casa.domande:
                    return None, frase
                trovati = scegli(casa, "ent:" + cosa, "Quali faretti?", trovati)
            singolare = cosa in ("luce", "lampada", "lampadina")
            if st and casa.domande:   # stanza detta: guardo anche i nomi che citano piu stanze ("Ingresso bagno", "Luce bagno camera")
                larghi = [e for e in casa.luci(st, True) + casa.incerti(st) if e not in trovati]
                if singolare:
                    trovati = trovati + larghi
                elif not tutte and any(casa.dubbia(e, st) for e in trovati + larghi):
                    # sicuro: un dispositivo si chiama esattamente come la stanza detta ("Ingresso") e gli altri citano un'altra stanza ("Ingresso bagno")
                    esatti = [e for e in trovati if _n(casa.nome(e)).strip() in st or _n(casa.nome(e)).strip() == _n(stanza)]
                    altri = [e for e in trovati + larghi if e not in esatti]
                    if esatti and altri and all(casa.dubbia(e, st) for e in altri) and not casa.risposte.get("ent:" + cosa + " " + stanza):
                        trovati = esatti
                        avv.append("\"%s %s\": ho scelto %s; escluso %s perche il nome cita un'altra stanza" % (cosa, stanza, ", ".join(casa.nome(e) for e in esatti), ", ".join(casa.nome(e) for e in altri)))
                    else:
                        trovati = scegli(casa, "ent:" + cosa + " " + stanza, "\"%s %s\": quali intendi?" % (cosa, stanza), trovati + larghi)
            if singolare and len(trovati) > 1 and casa.domande:
                dove = " " + stanza if stanza else ""
                trovati = scegli(casa, "ent:" + cosa + dove, "\"%s%s\": quale intendi?" % (cosa, dove), trovati)
            elif singolare and len(trovati) > 1:
                veri = [e for e in trovati if e.startswith("light.")]
                avv.append("\"%s%s\" puo essere: %s. Controlla il bersaglio" % (cosa, " " + stanza if stanza else "", ", ".join(casa.nome(e) for e in trovati)))
                trovati = (veri or trovati)[:1]
            if singolare and not stanza and not casa.domande:
                trovati = []
        trovati = decidi(casa, cosa, stanza, trovati, frase[:m.start()], avv)
        if not trovati:
            return None, frase
        ids += [e for e in trovati if e not in ids]
        frase = _togli(frase, m)
    m = re.search(r"\btutto\b", frase)
    if m and not ids and verbo == "turn_off":
        trovati = casa.luci() + casa.tv(["soggiorno", "salotto"])
        avv.append("\"tutto\" = tutte le luci e la TV: aggiungi o togli a mano il resto")
        ids += trovati; frase = _togli(frase, m)
    if not ids and verbo in ("turn_on", "turn_off"):   # "accendi ingresso e corridoio": interruttori chiamati come la stanza
        nude = [w for w in _resto(frase) if w in STANZE]
        if nude and nude == _resto(frase):
            per_s = [[e for e in casa.luci([w]) if _n(casa.nome(e)) == w] for w in nude]
            if all(len(x) == 1 for x in per_s):
                ids += [x[0] for x in per_s]
                for w in nude:
                    frase = re.sub(r"\b%s\b" % w, " ", frase)
    if not ids and esatti:
        ids = esatti[:1]
        frase = re.sub(r"\b%s\b" % re.escape(nm), " ", frase)
    if len(_resto(frase)) >= 2:   # "la striscia luminosa": parole che stanno nel nome o nell'id di una sola entita
        u_ = simile(" ".join(_resto(frase)), casa)
        if u_ and u_ not in ids:
            ids.append(u_)
            frase = " "
    return ids, frase


_SINGOLARI = ("luce", "lampada", "lampadina", "tenda", "tapparella", "serranda", "tv", "tele", "televisione", "televisore")


def decidi(casa, cosa, stanza, trovati, prima, avv):
    """Regola unica: uno solo -> quello; plurale/"tutte" -> tutti; singolare con piu candidati -> domanda; nessuno -> "non trovo"."""
    plurale = cosa not in _SINGOLARI or bool(re.search(r"\btutt\w*\s+(?:le\s+|i\s+|gli\s+)?$", prima))
    tv = cosa.startswith(("tv", "tele"))
    if tv:
        tutte = casa.tv_tutte([stanza] if stanza else [])
        if len(tutte) > 1:
            trovati = tutte
    if not trovati and casa.domande:
        altre = casa.tv_tutte() if tv else casa.tende() if cosa.startswith(("tend", "tappar", "serrand")) else casa.luci()
        dove = (" in " + stanza) if stanza else ""
        raise Domanda("ent:" + cosa + (" " + stanza if stanza else ""), "Non trovo %s%s. Quale intendi?" % (cosa, dove), _opz(casa, altre[:8]), multi=True, riscrivi=True)
    if plurale or len(trovati) <= 1:
        return trovati
    if casa.domande:
        return scegli(casa, "ent:" + cosa + (" " + stanza if stanza else ""), "\"%s%s\": quale intendi?" % (cosa, " " + stanza if stanza else ""), trovati)
    avv.append("\"%s%s\" puo essere: %s. Controlla il bersaglio" % (cosa, " " + stanza if stanza else "", ", ".join(casa.nome(e) for e in trovati)))
    return trovati[:1]


def escludi(ids, testo, casa, avv):
    """'tranne X e Y': toglie le entita di X e di Y. Se un'eccezione non e chiara ritorna None (non si indovina)."""
    fuori = set()
    for pezzo in re.split(r"\s+(?:e|ed|o)\s+|,", testo.strip()):
        parole = [w for w in re.findall(r"[a-z]+", pezzo) if w not in VUOTE and w not in core.GENERIC and w not in ("quelle", "quella", "quello", "quelli", "dell", "nell")]
        if not parole:
            return None

        def corr(e):
            t = casa.testo(casa.by[e])
            return all(any(re.search(r"\b%s\b" % g, t) for g in core.room_words(w)) for w in parole)
        via = [e for e in ids if corr(e)]
        if parole in (["giardino"],):
            via = [e for e in ids if re.search(r"\bgiardino\b", casa.testo(casa.by[e]))] or via
        if len(parole) == 1:   # "bagno" non deve escludere "Bagno Camera" se esiste il bagno vero
            esatte = [e for e in via if _n((casa.by[e].get("attributes") or {}).get("_area", "")) == parole[0]]
            via = esatte or via
        if not via:
            if len(parole) == 1 and parole[0] in STANZE:   # stanza che fra i bersagli non c'e: non c'e nulla da escludere, ma lo dico
                avv.append("\"tranne %s\": in casa non c'e nessuna entita con quel nome fra i bersagli, quindi non ho escluso nulla" % parole[0])
                continue
            return None
        fuori |= set(via)
    return [e for e in ids if e not in fuori] or None


def _n_binari(casa, classi, dove):
    c = [s for s in casa.states if core._dom(s["entity_id"]) == "binary_sensor" and casa.vivo(s) and casa.classe(s) in classi]
    parole = [w for w in _resto(dove or "") if w != "casa"]
    if parole:
        c = [s for s in c if all(any(re.search(r"\b%s\b" % g, casa.testo(s)) for g in core.room_words(w)) for w in parole)]
    return len(c)


def binario(casa, classi, dove):
    """Sensore binario unico della classe giusta nella stanza detta."""
    c = [s for s in casa.states if core._dom(s["entity_id"]) == "binary_sensor" and casa.vivo(s) and casa.classe(s) in classi]
    parole = [w for w in _resto(dove or "") if w != "casa"]
    if parole:
        tutti = c
        c = [s for s in c if all(any(re.search(r"\b%s\b" % g, casa.testo(s)) for g in core.room_words(w)) for w in parole)]
        if not c and set(parole) <= {"ingresso", "principale", "entrata", "esterna", "esterno", "d"} and len(tutti) == 1:
            c = tutti   # "la porta d'ingresso" e in casa c'e un solo sensore porta
    return c[0]["entity_id"] if len(c) == 1 else None


def porta_finestra(t, casa):
    """'si apre la finestra della cucina', 'la porta d'ingresso resta aperta' -> (sensore, 'on'/'off')."""
    cosa = r"(?:la |il |lo |una )?(?P<c>porta|finestra|portafinestra|sportello)(?P<d>(?: (?:d'|di |del |della |dell'|in |nel )?\s*\w+)?)"
    for pat in (r"(?:si (?P<v>apre|chiude)|viene (?P<w>aperta|chiusa)) " + cosa, cosa + r" (?:si (?P<v>apre|chiude)|(?P<non>non )?(?:viene|resta|rimane|e'|e) (?P<w>aperta|chiusa))"):
        m = re.fullmatch(pat, t)
        if m:
            classi = ("door", "opening") if m.group("c") in ("porta", "sportello") else ("window", "opening")
            dove = re.sub(r"^(?:\s*(?:d'|di |del |della |dell'|in |nel ))", "", m.group("d").strip() + " ").strip()
            if m.group("c") == "sportello":
                dove = ("sportello " + dove).strip()
            e = binario(casa, classi, dove)
            v = m.group("v") or m.group("w")
            aperta = v.startswith("apr") or v.startswith("aper")
            if m.groupdict().get("non"):
                aperta = not aperta
            return (e, "on" if aperta else "off") if e else None
    return None


# ---------- quando / condizioni ----------
def stato_entita(testo, casa, avv):
    """'la tv del soggiorno' -> entita singola per condizioni e trigger di stato."""
    avv2 = []
    e = simile(testo, casa)
    if e:
        return e
    ids, resto = bersagli(testo, casa, avv2)
    if ids and len(ids) == 1 and not _resto(resto):
        avv.extend(avv2)
        return ids[0]
    alt = re.sub(r"\b(porta|portone) (?:di |d')?(?:ingresso|casa|principale)\b|\b(porta|portone) principale\b", lambda x: x.group(1) or x.group(2), testo)
    if alt != testo:   # "la porta di ingresso" quando in casa c'e solo "Porta" (serratura smart)
        return stato_entita(alt, casa, avv)
    return None


def nomi_persone(t, casa):
    """"Diego" = la persona "DiegoG" se e l'unica che inizia cosi."""
    for w in set(re.findall(r"[a-z]{4,}", t)):
        cand = [_n(casa.nome(s["entity_id"])).split()[0] for s in casa.states if core._dom(s["entity_id"]) == "person" and _n(casa.nome(s["entity_id"]))]
        hit = [c for c in cand if c.startswith(w) and c != w]
        if len(hit) == 1 and w not in cand:
            t = re.sub(r"\b%s\b" % w, hit[0], t)
    return t


def _manca(casa, testo, cosa, alternativa):
    """Evento che la casa non puo dare: messaggio onesto (con alternativa) invece di indovinare o proporre dispositivi estranei."""
    if not getattr(casa, "domande", False):
        return None
    raise Domanda("riscrivi:" + testo, "In casa non trovo %s: scrivi un'altra %s (%s)." % (cosa, "condizione" if getattr(casa, "in_condizione", False) else "cosa che deve succedere", alternativa), riscrivi=True)


_LEMMI_EVENTO = (
    # presenza
    (r"(?:la )?casa si svuota|si svuota la casa|esce l'ultim[oa](?: persona)?|non resta (?:piu )?nessuno(?: in casa)?|rimane vuota la casa|resta vuota la casa", "casa vuota"),
    (r"la casa si riempie|(?:rientra|torna|arriva|entra) (?:la prima persona|il primo|qualcuno)(?: a casa| in casa)?|(?:rientra|torna|arriva) la prima persona", "qualcuno torna"),
    # elettrodomestici: il verbo dopo il nome
    (r"(?:e' )?finit[oa] (?:il (?:ciclo|lavaggio|programma) (?:della |dell'|del )?)?(?:la )?(lavatrice|lavastoviglie|asciugatrice)", r"la \1 finisce"),
    (r"(?:finisce|termina|e' terminat[oa]) (?:il (?:ciclo|lavaggio|programma) (?:della |dell'|del )?)?(?:la )?(lavatrice|lavastoviglie|asciugatrice)", r"la \1 finisce"),
    (r"(?:la )?(lavatrice|lavastoviglie|asciugatrice) (?:e' finita|ha terminato il ciclo|ha finito il ciclo|ha finito il lavaggio)", r"la \1 finisce"),
    (r"(?:il )?(?:ciclo|lavaggio|programma) (?:della |dell'|del )(lavatrice|lavastoviglie|asciugatrice) (?:finisce|termina|e' finito)", r"la \1 finisce"),
    (r"(?:e' )?(?:la )?fine (?:del )?(?:ciclo|lavaggio|programma) (?:della |dell'|del )(lavatrice|lavastoviglie|asciugatrice)", r"la \1 finisce"),
)
_SOLE_TRAMONTO = r"(?:il )?sole (?:tramonta|va giu|cala|se ne va|e' tramontato|scende|va a letto)|tramonta(?: il sole)?|e' tramontato il sole|cala il sole|(?:si fa|fa) buio|cala la sera|(?:il )?sole (?:e' )?(?:sotto|scompare)"
_SOLE_ALBA = r"(?:il )?sole (?:sorge|spunta|nasce|e' sorto|si alza|arriva)|albeggia|sorge il sole|spunta il sole|(?:si fa|fa) giorno|spunta l'alba|e' l'alba|fa chiaro|(?:e' )?(?:l')?alba"
_PIOGGIA_FINE = r"(?:smette|finisce|la smette|ha smesso|e' finito|e' finita) (?:di )?(?:piovere|la pioggia|pioggia)|non piove piu|spiove|(?:la )?pioggia (?:smette|finisce|cessa)|cessa (?:di piovere|la pioggia)|e' finito (?:il )?temporale|(?:il )?temporale (?:finisce|passa|e' finito)"
_PIOGGIA_INIZIO = r"(?:inizia|comincia|si mette|ricomincia) a piovere|piove|pioviggina|(?:arriva|inizia|comincia) (?:la )?pioggia|(?:c'e'|c'e) (?:la )?pioggia|(?:scoppia|arriva|c'e'|c'e) (?:un |il )?temporale|(?:la )?pioggia (?:inizia|comincia|arriva)"


_ESTERNO = {"esterna", "esterno", "fuori", "esterne", "esterni", "esterior"}


def _gruppo_persone(t, casa):
    """'diego e martina sono fuori' -> (ids, 'home'|'not_home') oppure None."""
    pers = {_n(casa.nome(s["entity_id"])).split()[0]: s["entity_id"] for s in casa.states if core._dom(s["entity_id"]) == "person" and _n(casa.nome(s["entity_id"]))}
    if len(pers) < 2:
        return None
    nomi = "|".join(re.escape(n) for n in pers)
    m = re.fullmatch(r"((?:%s)(?:(?:,| e) (?:%s))+) (?:sono |siamo |risultano )?(fuori(?: casa| di casa)?|usciti|usciti di casa|via|a casa|in casa|rientrati|tornati|escono(?: di casa)?|rientrano|tornano|arrivano)" % (nomi, nomi), t)
    if not m:
        return None
    ids = [pers[n] for n in re.findall(nomi, m.group(1))]
    return ids, ("not_home" if re.match(r"fuori|usciti|via|escono", m.group(2)) else "home")


def _vento(m, casa, avv):
    w = _meteo(casa)
    if not w:
        return None
    n = float(m.group("n").replace(",", "."))
    unit = (m.group("u") or "km/h").lower().replace(" ", "")
    att = [s for s in casa.states if s["entity_id"] == w][0].get("attributes") or {}
    eu = str(att.get("wind_speed_unit") or "km/h").lower()
    if unit in ("m/s", "ms") and eu in ("km/h", "kmh"):
        n = round(n * 3.6, 1)
    elif unit in ("km/h", "kmh", "kmall'ora") and eu in ("m/s", "ms"):
        n = round(n / 3.6, 1)
    avv.append("vento preso dal meteo (%s): sono previsioni online, non un anemometro" % casa.nome(w))
    sopra = m.group("o") in ("supera", "e' sopra", "va sopra", "sale sopra")
    d = {"entity_id": w, "attribute": "wind_speed", ("above" if sopra else "below"): int(n) if n == int(n) else n}
    return d


_VENTO = r"(?:il )?vento (?P<o>supera|e' sopra|va sopra|sale sopra|scende sotto|e' sotto|va sotto) (?:i |il )?(?P<n>\d+(?:[.,]\d+)?) ?(?P<u>km/h|kmh|km all'ora|m/s)?"


def _meteo(casa):
    w = [s["entity_id"] for s in casa.states if core._dom(s["entity_id"]) == "weather" and casa.vivo(s) and "temperature" in (s.get("attributes") or {})]
    return w[0] if len(w) == 1 else None


_LUM = r"(?:la )?luminosita (?:(?:del |della |dell'|in |nel |nella )(.+?) )?(scende sotto|va sotto|e' sotto|scende a|sale sopra|va sopra|supera|e' sopra) (?:i |il )?(\d+(?:[.,]\d+)?)\s*(?:lux|lx)?"


def _luminosita(m, casa, t):
    cand = [s["entity_id"] for s in casa.states if core._dom(s["entity_id"]) == "sensor" and casa.vivo(s) and casa.classe(s) == "illuminance"]
    if m.group(1):
        parole = _resto(m.group(1))
        cand = [e for e in cand if parole and all(any(re.search(r"\b%s\b" % g, casa.testo(next(x for x in casa.states if x["entity_id"] == e))) for g in core.room_words(w)) for w in parole)]
    if len(cand) > 1 and getattr(casa, "domande", False):
        nomi = ", ".join(casa.nome(e) for e in cand[:4])
        raise Domanda("riscrivi:" + t, "Ho piu sensori di luminosita (%s): scrivi quale, per esempio \"la luminosita del soggiorno scende sotto 20\"." % nomi, riscrivi=True)
    if len(cand) != 1:
        if not cand:
            _manca(casa, t, "un sensore di luminosita%s" % ((" in " + m.group(1)) if m.group(1) else ""), "per esempio un orario, oppure il buio (dopo il tramonto)")
        return None
    v = float(m.group(3).replace(",", ".")); v = int(v) if v == int(v) else v
    return {"entity_id": cand[0], ("below" if re.search(r"sotto|scende", m.group(2)) else "above"): v}



def evento_lemmi(t, casa, avv):
    """Parole chiave -> famiglia dell'evento anche con verbi mai visti (sole, meteo). Ritorna (trigger, []) o None."""
    for rx, canon in _LEMMI_EVENTO:
        t = re.sub(r"\b(?:%s)\b" % rx, canon, t) if re.fullmatch(rx, t) else t
    if re.fullmatch(_SOLE_TRAMONTO, t):
        return {"trigger": "sun", "event": "sunset"}, [], t
    if re.fullmatch(_SOLE_ALBA, t):
        return {"trigger": "sun", "event": "sunrise"}, [], t
    fine = re.fullmatch(_PIOGGIA_FINE, t)
    if fine or re.fullmatch(_PIOGGIA_INIZIO, t):
        w = [s["entity_id"] for s in casa.states if core._dom(s["entity_id"]) == "weather"]
        if not w:
            _manca(casa, t, "un servizio meteo", "per esempio un orario, oppure aggiungi l'integrazione Meteo (Met.no) in Home Assistant")
            return None
        if len(w) > 1:
            casa_w = [e for e in w if re.search(r"home|casa", e)]
            w = casa_w if len(casa_w) == 1 else w
        if len(w) != 1:
            return None
        if fine:
            avv.append("smette di piovere = il meteo passa da pioggia ad altro; dipende da quanto spesso il tuo servizio meteo si aggiorna")
            return {"trigger": "state", "entity_id": w[0], "from": ["rainy", "pouring"], "to": ["cloudy", "partlycloudy", "sunny", "clear-night", "fog", "windy", "windy-variant", "exceptional"]}, [], t
        return {"trigger": "state", "entity_id": w[0], "to": ["rainy", "pouring"]}, [], t
    return t


def evento(testo, casa, io, avv):
    """Testo dopo 'quando/appena': ritorna (trigger, condizioni) oppure None."""
    casa.in_condizione = False
    t = nomi_persone(testo.strip(), casa)
    per = None
    m = re.search(r"\b" + _PER, t)
    if m:
        per = _durata(m.group(1), m.group(2)); t = _togli(t, m)
    t = " ".join(t.split())
    lem = evento_lemmi(t, casa, avv)
    if isinstance(lem, tuple):
        tr_, _c, _t = lem
        if per:
            tr_["for"] = per
        return tr_, []
    t = lem or t

    def fine(tr):
        if per:
            tr["for"] = per
        return tr, []
    if re.fullmatch(r"(?:non (?:c'e'|c'e|ce|e') (?:piu )?(?:nessuno)(?: in casa| a casa)?|(?:in )?casa (?:e' |resta |rimane )?vuota|(?:tutti )?(?:escono|sono usciti)(?: di casa)?)", t):
        return fine({"trigger": "numeric_state", "entity_id": "zone.home", "below": 1})
    if re.fullmatch(r"(?:(?:qualcuno )?(?:torna|rientra|arriva|entra)(?: qualcuno)?(?: a casa| in casa)?)", t):
        return fine({"trigger": "numeric_state", "entity_id": "zone.home", "above": 0})
    if re.fullmatch(r"(?:esco|vado via)(?: di casa| da casa)?|(?:torno|rientro|arrivo|entro)(?: a casa| in casa)?", t):
        if not io:
            esce = bool(re.match(r"esco|vado", t))
            avv.append("non so chi sei (opzione io_person vuota): uso la presenza di casa (%s). Se intendi solo te, imposta io_person" % ("quando esce l'ultima persona" if esce else "quando rientra la prima persona"))
            return fine({"trigger": "numeric_state", "entity_id": "zone.home", **({"below": 1} if esce else {"above": 0})})
        return fine({"trigger": "state", "entity_id": io, "to": "not_home" if re.match(r"esco|vado", t) else "home"})
    # zona: "arrivo al lavoro" / "esco dalla palestra" = trigger zone enter/leave
    mz = re.fullmatch(r"(arrivo|entro|arriva|entra|esco|esce|lascio|lascia|parto|parte)(?: (?:in|a|al|allo|alla|all'|nel|nello|nella|nell'|da|dal|dallo|dalla|dall'))? ?(.+)", t)
    if mz and not re.fullmatch(r"(?:a |in )?casa|(?:di|da) casa", mz.group(2)):
        nz = mz.group(2).strip()
        zs = [s_ for s_ in casa.states if core._dom(s_["entity_id"]) == "zone" and s_["entity_id"] != "zone.home"
              and re.sub(r"[^a-z0-9 ]", "", ((s_.get("attributes") or {}).get("friendly_name") or "").lower().replace("'", " ")).strip() in (nz, re.sub(r"^(?:il|lo|la|l) ", "", nz))]
        if len(zs) == 1:
            esce = bool(re.match(r"esc|lasci|part", mz.group(1)))
            if not io:
                avv.append("non so chi sei (opzione io_person vuota): imposta io_person per usare la zona %s" % zs[0]["entity_id"])
                return None
            return fine({"trigger": "zone", "entity_id": io, "zone": zs[0]["entity_id"], "event": "leave" if esce else "enter"})
    # avvio di Home Assistant
    if re.fullmatch(r"(?:home assistant|ha) (?:parte|si avvia|si riavvia|riparte|si accende|e' avviato|finisce di avviarsi)|(?:avvio|riavvio) di (?:home assistant|ha)|(?:home assistant|ha) viene (?:avviato|riavviato)", t):
        return fine({"trigger": "homeassistant", "event": "start"})
    # calendario: inizia/finisce un evento
    mc = re.fullmatch(r"(inizia|comincia|parte|finisce|termina|scade)(?: un| il| l')? ?(?:evento|appuntamento|impegno)(?: (?:del|nel|sul|di) (?:mio |nostro )?(?:calendario|agenda)(?: (.+))?)?", t)
    if mc:
        cals = [s_["entity_id"] for s_ in casa.states if core._dom(s_["entity_id"]) == "calendar"]
        if mc.group(2):
            cn = mc.group(2).strip()
            cals = [c for c in cals if cn in (casa.nome(c) or "").lower()] or cals
        if not cals:
            _manca(casa, t, "un calendario", "aggiungi l'integrazione Calendario in Home Assistant")
            return None
        if len(cals) > 1:
            avv.append("ci sono piu calendari: ho usato %s" % cals[0])
        return fine({"trigger": "calendar", "event": "end" if re.match(r"fini|termin|scad", mc.group(1)) else "start", "entity_id": cals[0], "offset": "0:0:0"})
    if re.fullmatch(r"(?:inizia a piovere|piove|comincia a piovere)", t):
        w = [s["entity_id"] for s in casa.states if core._dom(s["entity_id"]) == "weather"]
        return fine({"trigger": "state", "entity_id": w[0], "to": ["rainy", "pouring"]}) if w else None
    if re.fullmatch(r"(?:esce il sole|c'e' il sole|splende il sole|(?:e'|torna|diventa) (?:soleggiato|sereno)|(?:il )?cielo (?:e'|diventa) (?:sereno|limpido)|(?:il )?sole (?:esce|splende))", t):
        w = [s["entity_id"] for s in casa.states if core._dom(s["entity_id"]) == "weather"]
        if not w:
            return None
        avv.append("sole = stato del meteo soleggiato/sereno (previsione), non un sensore di luce")
        return fine({"trigger": "state", "entity_id": w[0], "to": ["sunny", "clear-night"] if False else "sunny"})
    m = re.fullmatch(r"(?:vedo (?:del )?movimento|(?:si )?rileva(?:to)?(?: del)? movimento|c'e'? movimento|(?:passa|entra) (?:qualcuno|una persona|gente)|qualcuno (?:passa|entra)|(?:il sensore )?(?:vede|sente) movimento)(?: (?:in|nel|nella|nell'|all'|al|alla) ?(.+))?", t)
    m2 = re.fullmatch(r"(?:non c'e'? (?:piu )?movimento|non (?:si )?rileva (?:piu )?movimento|non c'e (?:piu )?movimento)(?: (?:in|nel|nella|nell'|all'|al|alla) ?(.+))?", t)
    if m or m2:
        dove = (m or m2).group(1)
        e = binario(casa, ("motion", "occupancy"), dove)
        if not e and not _n_binari(casa, ("motion", "occupancy"), dove):
            _manca(casa, t, "un sensore di movimento%s" % ((" in " + dove) if dove else ""), "per esempio usa la presenza di una persona, oppure un orario")
        return fine({"trigger": "state", "entity_id": e, "to": "on" if m else "off"}) if e else None
    ma_ = re.fullmatch(r"(?:il |l')?(?:allarme|antifurto) (?:(?:viene |si |e' |e )?(scatta|suona|scattato|e' scattato|va in allarme|si attiva)|(?:viene |e' |e |si )?(inserito|attivato|armato|disinserito|disattivato|disarmato|inserisce|disinserisce))", t)
    if ma_:
        al = [s_["entity_id"] for s_ in casa.states if core._dom(s_["entity_id"]) == "alarm_control_panel"]
        if len(al) != 1:
            if not al:
                _manca(casa, t, "un allarme (alarm_control_panel)", "per esempio usa la presenza di una persona")
            return None
        w = ma_.group(1) or ma_.group(2)
        if ma_.group(1) and w != "si attiva":
            return fine({"trigger": "state", "entity_id": al[0], "to": "triggered"})
        if w.startswith("dis"):
            return fine({"trigger": "state", "entity_id": al[0], "to": "disarmed"})
        return fine({"trigger": "state", "entity_id": al[0], "to": ["armed_away", "armed_home", "armed_night"]})
    if re.fullmatch(r"(?:il )?(?:robot|aspirapolvere)(?: aspirapolvere)? (?:si (?:e' |e )?)?(?:e' |e )?(?:fermato|ferma|bloccato|blocca)", t):
        rb = [s["entity_id"] for s in casa.states if core._dom(s["entity_id"]) == "vacuum" and casa.vivo(s)]
        if len(rb) != 1:
            return None
        avv.append("robot fermo = passa da pulizia a pausa, errore o inattivo (il rientro normale alla base non conta)")
        return fine({"trigger": "state", "entity_id": rb[0], "from": "cleaning", "to": ["paused", "error", "idle"]})
    if re.fullmatch(r"(?:il )?(?:robot|aspirapolvere)(?: aspirapolvere)? (?:torna|rientra|arriva|e' tornato|e' rientrato|e' arrivato) (?:alla|in|a) base", t):
        rb = [s["entity_id"] for s in casa.states if core._dom(s["entity_id"]) == "vacuum" and casa.vivo(s)]
        if len(rb) != 1:
            return None
        return fine({"trigger": "state", "entity_id": rb[0], "to": "docked"})
    if re.fullmatch(r"(?:il )?(?:robot|aspirapolvere)(?: aspirapolvere)? (?:ha finito|finisce|ha terminato|termina)(?: di pulire| la pulizia| le pulizie)?", t):
        rb = [s["entity_id"] for s in casa.states if core._dom(s["entity_id"]) == "vacuum" and casa.vivo(s)]
        if len(rb) != 1:
            return None
        avv.append("fine pulizia = il robot passa da pulizia a rientro o base: succede anche se torna per ricaricarsi")
        return fine({"trigger": "state", "entity_id": rb[0], "from": "cleaning", "to": ["returning", "docked"]})
    porta = porta_finestra(t, casa)
    if porta:
        return fine({"trigger": "state", "entity_id": porta[0], "to": porta[1]})
    gp = _gruppo_persone(t, casa)
    if gp:
        ids, st = gp
        tmpl = " and ".join("is_state('%s', '%s')" % (i, st) for i in ids)
        return fine({"trigger": "template", "value_template": "{{ %s }}" % tmpl})
    mv = re.fullmatch(_VENTO, t)
    if mv:
        d = _vento(mv, casa, avv)
        if d is None:
            _manca(casa, t, "il meteo (weather)", "per esempio un orario")
            return None
        return fine(dict(d, trigger="numeric_state"))
    persone = {_n(casa.nome(s["entity_id"])).split()[0]: s["entity_id"] for s in casa.states if core._dom(s["entity_id"]) == "person"}
    for nome, eid in persone.items():
        if re.fullmatch(r"(?:%s (?:esce|va via)(?: di casa| da casa)?|(?:esce|va via) %s(?: di casa)?)" % (nome, nome), t):
            return fine({"trigger": "state", "entity_id": eid, "to": "not_home"})
        if re.fullmatch(r"(?:%s (?:rientra|torna|arriva)(?: a casa| in casa)?|(?:rientra|torna|arriva) %s(?: a casa| in casa)?)" % (nome, nome), t):
            return fine({"trigger": "state", "entity_id": eid, "to": "home"})
    m = re.fullmatch(r"(accendo|spengo|qualcuno accende|qualcuno spegne) (.+)", t)
    if m:
        eid = stato_entita(m.group(2), casa, avv)
        if not eid:
            return None
        acc = "accen" in m.group(1)
        if core._dom(eid) == "media_player":
            return fine({"trigger": "state", "entity_id": eid, **({"from": ["off", "standby"]} if acc else {"to": ["off", "standby"]})})
        return fine({"trigger": "state", "entity_id": eid, "to": "on" if acc else "off"})
    m = re.fullmatch(r"(?:il |la )?(?:consumo|potenza)(?: totale| di casa| istantane\w+)? (supera|va sopra|sale sopra|e' sopra|scende sotto|va sotto|e' sotto) (?:i |il )?(\d+)\s*(?:watt|w)?", t)
    if m:
        pot = [s["entity_id"] for s in casa.states if core._dom(s["entity_id"]) == "sensor" and casa.vivo(s) and casa.classe(s) == "power"]
        if not pot:
            _manca(casa, t, "un sensore di potenza", "per esempio un orario")
            return None
        if len(pot) > 1:
            if getattr(casa, "domande", False):
                raise Domanda("riscrivi:" + t, "Ho piu sensori di potenza (%s): scrivi quale, per esempio \"la potenza della lavatrice supera 2000 watt\"." % ", ".join(casa.nome(e) for e in pot[:4]), riscrivi=True)
            return None
        return fine({"trigger": "numeric_state", "entity_id": pot[0], ("below" if re.search(r"sotto", m.group(1)) else "above"): int(m.group(2))})
    m = re.fullmatch(r"(?:se |quando )?(?:(?:il |un )?sensore (?:di |dell')?(acqua|fumo|gas|allagamento|perdite|perdita)(?: d'acqua| di gas)? )?(?:rileva|rilevano|segnala|scatta|suona|si attiva|c'e'|si rileva|viene rilevat[ao]|e' rilevat[ao]|e' stat[ao] rilevat[ao])(?: (?:una |un |del |dell')?(perdita(?: d'acqua| di gas)?|allagamento|acqua|fumo|gas))?", t)
    if m and (m.group(1) or m.group(2)):
        cosa_ = " ".join(x for x in (m.group(1), m.group(2)) if x)
        classe_ = "smoke" if "fumo" in cosa_ else "gas" if "gas" in cosa_ else "moisture"
        sens = [s["entity_id"] for s in casa.states if core._dom(s["entity_id"]) == "binary_sensor" and casa.vivo(s) and casa.classe(s) == classe_]
        if not sens:
            _manca(casa, t, "un sensore di %s" % {"smoke": "fumo", "gas": "gas", "moisture": "perdite d'acqua"}[classe_], "per esempio un orario, oppure una porta")
            return None
        if len(sens) == 1:
            return fine({"trigger": "state", "entity_id": sens[0], "to": "on"})
        return fine({"trigger": "state", "entity_id": sens, "to": "on"})
    m = re.fullmatch(r"(?:apro|apre|si apre|viene aperto|qualcuno apre) (?:il |la )?(cancello|portone|garage)|(?:il |la )?(cancello|portone|garage) (?:si apre|viene aperto)", t)
    if m:
        cosa = m.group(1) or m.group(2)
        sw = [s["entity_id"] for s in casa.states if core._dom(s["entity_id"]) == "switch" and casa.vivo(s) and _n(casa.nome(s["entity_id"])) == cosa]
        porta = [s["entity_id"] for s in casa.states if core._dom(s["entity_id"]) in ("cover", "binary_sensor") and casa.vivo(s) and cosa in casa.testo(s)
                 and casa.classe(s) in ("gate", "garage", "garage_door", "door", "opening")]
        if len(porta) == 1:
            return fine({"trigger": "state", "entity_id": porta[0], "to": "open" if porta[0].startswith("cover.") else "on"})
        if len(sw) != 1:
            return None
        avv.append("il %s e un comando a impulso: scatta quando il comando parte da Home Assistant, non sa se si e aperto davvero (non vede il telecomando)" % cosa)
        return fine({"trigger": "state", "entity_id": sw[0], "to": "on"})
    m = re.fullmatch(r"(?:il |la )?(cancello|portone|garage) (?:e'|e|resta|rimane) (?:ancora )?(apert[oa]|chius[oa])", t)
    if m:
        porta = [s["entity_id"] for s in casa.states if core._dom(s["entity_id"]) in ("cover", "binary_sensor") and casa.vivo(s) and m.group(1) in casa.testo(s)
                 and casa.classe(s) in ("gate", "garage", "garage_door", "door", "opening")]
        if len(porta) != 1:
            if not porta:
                _manca(casa, t, "un sensore di apertura del %s (di solito il %s e solo un interruttore che da l'impulso: non dice se e aperto)" % (m.group(1), m.group(1)), "per esempio un orario, oppure un altro sensore")
            return None
        ap = m.group(2).startswith("apert")
        cover_ = porta[0].startswith("cover.")
        return fine({"trigger": "state", "entity_id": porta[0], "to": ("open" if ap else "closed") if cover_ else ("on" if ap else "off")})
    m = re.fullmatch(r"(?:la |il )?(lavatrice|lavastoviglie|asciugatrice) (?:finisce|ha finito|termina|ha terminato)(?: il (?:ciclo|lavaggio))?(?: di lavare| di asciugare)?", t)
    if m:
        pot = [s["entity_id"] for s in casa.states if core._dom(s["entity_id"]) == "sensor" and m.group(1) in casa.testo(s)
               and (casa.classe(s) == "power" or (s.get("attributes") or {}).get("unit_of_measurement") == "W")]
        if len(pot) != 1:
            return None
        avv.append("fine ciclo %s = potenza sotto 5 W per 3 minuti (e prima era sopra): controlla soglia e durata sul tuo elettrodomestico" % m.group(1))
        tr = {"trigger": "numeric_state", "entity_id": pot[0], "below": 5, "for": per or {"minutes": 3}}
        return tr, []
    ml = re.fullmatch(_LUM, t)
    if ml:
        r_ = _luminosita(ml, casa, t)
        return fine(dict(r_, trigger="numeric_state")) if r_ else None
    m = re.fullmatch(r"(?:la |l')?(temperatura|umidita|potenza|batteria) (?:(?:del |della |dell'|in |nel |nella )?(.+?) )?(supera|va sopra|sale sopra|passa|e' sopra|e' piu' di|scende sotto|va sotto|e' sotto|e' meno di) (?:i |il |le )?(\d+(?:[.,]\d+)?)\s*(?:gradi|°c?|%|per ?cento|watt|w)?", t)
    if m:
        classe = {"temperatura": "temperature", "umidita": "humidity", "potenza": "power", "batteria": "battery"}[m.group(1)]
        parole = _resto(m.group(2) or "")
        cand = [s["entity_id"] for s in casa.states if core._dom(s["entity_id"]) == "sensor" and casa.vivo(s) and casa.classe(s) == classe
                and (classe in ("power", "battery") or not re.search(r"batter|\bcpu\b|chip|processor|\besp\b|dispositivo|device|interna", casa.testo(s)))
                and all(any(re.search(r"\b%s\b" % g, casa.testo(s)) for g in core.room_words(w)) for w in parole)]
        if not cand and classe == "temperature" and parole and set(parole) <= _ESTERNO and _meteo(casa):
            v = float(m.group(4).replace(",", ".")); v = int(v) if v == int(v) else v
            avv.append("temperatura esterna: uso la previsione del meteo (attributo temperature), non un sensore")
            return fine({"trigger": "numeric_state", "entity_id": _meteo(casa), "attribute": "temperature", ("below" if "sotto" in m.group(3) or "meno" in m.group(3) else "above"): v})
        if len(cand) != 1:
            if not cand:
                avv.append("nessun sensore di %s%s" % (m.group(1), (" in \"%s\"" % m.group(2)) if m.group(2) else ""))
                _manca(casa, t, "un sensore di %s%s" % (m.group(1), (" in " + m.group(2)) if m.group(2) else ""), "per esempio un orario, oppure un altro sensore")
            return None
        v = float(m.group(4).replace(",", ".")); v = int(v) if v == int(v) else v
        return fine({"trigger": "numeric_state", "entity_id": cand[0], ("below" if "sotto" in m.group(3) or "meno" in m.group(3) else "above"): v})
    m = re.fullmatch(r"(?P<s>.+?) (?:resta|rimane|restano|rimangono|sono|e') (?P<st>acces[aeoi]|spent[aeoi]|apert[aeoi]|chius[aeoi])", t) or \
        re.fullmatch(r"(?:si (?P<v>accende|spegne|apre|chiude)) (?P<s>.+)", t) or \
        re.fullmatch(r"(?P<s>.+?) (?:si|viene) (?P<v>accende|spegne|apre|chiude|accesa|acceso|spenta|spento|aperta|aperto|chiusa|chiuso)", t)
    if m:
        eid = stato_entita(m.group("s"), casa, avv)
        if not eid:
            return None
        v = m.groupdict().get("st") or m.group("v")
        stato = "on" if v.startswith("acc") else "off" if v.startswith(("spe", "spegn")) else "open" if v.startswith("ap") else "closed"
        if core._dom(eid) == "lock":   # le serrature sono locked/unlocked, mai on/off
            stato = {"open": "unlocked", "closed": "locked"}.get(stato, stato)
        elif core._dom(eid) != "cover":
            stato = {"open": "on", "closed": "off"}.get(stato, stato)
        if core._dom(eid) == "media_player" and stato in ("on", "off"):   # un media player acceso puo essere playing, idle, paused
            return fine({"trigger": "state", "entity_id": eid, **({"from": ["off", "standby"]} if stato == "on" else {"to": ["off", "standby"]})})
        return fine({"trigger": "state", "entity_id": eid, "to": stato})
    return None


def condizione(testo, casa, avv):
    """'la tv del soggiorno e' accesa' / 'c'e' qualcuno in casa'"""
    casa.in_condizione = True
    t = nomi_persone(" ".join(testo.split()), casa)
    mg = re.fullmatch(r"(?:e' )?il (?:giorno )?(\d{1,2}|primo|ultimo) (?:giorno )?del mese", t)
    if mg:
        v = mg.group(1)
        if v == "ultimo":
            return {"condition": "template", "value_template": "{{ (now() + timedelta(days=1)).day == 1 }}"}
        return {"condition": "template", "value_template": "{{ now().day == %d }}" % (1 if v == "primo" else int(v))}
    mg = re.fullmatch(r"(?:il |la )?(cancello|portone|garage) (?:e'|e|resta|rimane) (?:ancora )?(apert[oa]|chius[oa])", t)
    if mg:
        porta = [s["entity_id"] for s in casa.states if core._dom(s["entity_id"]) in ("cover", "binary_sensor") and casa.vivo(s) and mg.group(1) in casa.testo(s)
                 and casa.classe(s) in ("gate", "garage", "garage_door", "door", "opening")]
        if len(porta) != 1:
            return None
        ap = mg.group(2).startswith("apert")
        return {"condition": "state", "entity_id": porta[0], "state": ("open" if ap else "closed") if porta[0].startswith("cover.") else ("on" if ap else "off")}
    mp = re.fullmatch(r"(?:tutte )?le (finestre|porte)(?: (?:di casa|della casa))? (?:sono|e'|e) (?:tutte )?(apert[ae]|chius[ae])", t)
    if mp:   # "le finestre sono chiuse": tutte chiuse; "aperte": almeno una aperta
        classi = ("window", "opening") if mp.group(1) == "finestre" else ("door", "opening")
        ids = [s["entity_id"] for s in casa.states if core._dom(s["entity_id"]) == "binary_sensor" and casa.vivo(s) and casa.classe(s) in classi]
        if not ids:
            _manca(casa, t, "sensori per %s" % mp.group(1), "scrivi un altro evento o un'altra condizione")
            return None
        if mp.group(2).startswith("chius"):
            return {"condition": "state", "entity_id": ids if len(ids) > 1 else ids[0], "state": "off"}
        return {"condition": "state", "entity_id": ids[0], "state": "on"} if len(ids) == 1 else \
            {"condition": "or", "conditions": [{"condition": "state", "entity_id": e_, "state": "on"} for e_ in ids]}
    pf = porta_finestra(t, casa)
    if pf and not re.search(r"\bsi (?:apre|chiude)\b", t):   # "la finestra e chiusa": stato attuale
        return {"condition": "state", "entity_id": pf[0], "state": pf[1]}
    mpf = re.fullmatch(r"(?:la |il )?(finestra|porta) (?:e'|e) (apert[oa]|chius[oa])", t)
    if mpf and not pf:   # piu sensori e nessuna stanza detta: chiedo quale
        classi = ("window", "opening") if mpf.group(1) == "finestra" else ("door", "opening")
        ids = [s["entity_id"] for s in casa.states if core._dom(s["entity_id"]) == "binary_sensor" and casa.vivo(s) and casa.classe(s) in classi]
        if len(ids) > 1 and casa.domande:
            e_ = scegli(casa, "ent:" + mpf.group(1), "\"la %s\": quale intendi?" % mpf.group(1), ids)
            return {"condition": "state", "entity_id": e_[0], "state": "on" if mpf.group(2).startswith("apert") else "off"}
    if re.fullmatch(r"(?:fuori )?(?:sta )?(?:piove(?:ndo)?)(?: fuori)?", t):
        w = [s["entity_id"] for s in casa.states if core._dom(s["entity_id"]) == "weather"]
        if not w:
            avv.append("per la pioggia serve un'entita meteo, in casa non la trovo")
            return None
        avv.append("pioggia presa dal meteo (%s): sono previsioni online, non un sensore" % casa.nome(w[0]))
        return {"condition": "state", "entity_id": w[0], "state": ["rainy", "pouring"]}
    if re.fullmatch(r"non (?:fuori )?(?:sta )?(?:piove(?:ndo)?)(?: fuori)?|(?:non piove|e' asciutto)", t):
        w = [s["entity_id"] for s in casa.states if core._dom(s["entity_id"]) == "weather"]
        if len(w) == 1:
            avv.append("pioggia presa dal meteo (%s): sono previsioni online, non un sensore" % casa.nome(w[0]))
            return {"condition": "not", "conditions": [{"condition": "state", "entity_id": w[0], "state": ["rainy", "pouring"]}]}
        if not w:
            _manca(casa, t, "un servizio meteo", "per esempio un orario, oppure aggiungi l'integrazione Meteo (Met.no) in Home Assistant")
        return None
    # presenza in una stanza = sensore di movimento di quella stanza (non "in casa": quella e la zona)
    mq = re.fullmatch(r"(?:c'e'? qualcuno|qualcuno e'?|qualcuno c'e'?|c'e' gente|ci sono persone) (?:in|nel|nella|nell'|all'|al|alla) (?!casa$)(.+)", t)
    if mq:
        t = "c'e' movimento in " + mq.group(1)
    mq = re.fullmatch(r"(?:non c'e'? nessuno|nessuno e'?|non c'e' piu nessuno) (?:in|nel|nella|nell'|all'|al|alla) (?!casa$)(.+)", t)
    if mq:
        t = "non c'e' movimento in " + mq.group(1)
    mm = re.fullmatch(r"(?:(non) )?(?:c'e'? (?:piu )?movimento|(?:si )?rileva(?:to)?(?: del)? movimento|(?:il sensore )?(?:vede|sente) movimento)(?: (?:in|nel|nella|nell'|all'|al|alla) ?(.+))?", t) or \
        re.fullmatch(r"(non) c'e'? (?:piu )?movimento(?: (?:in|nel|nella|nell'|all'|al|alla) ?(.+))?", t)
    if mm:
        e = binario(casa, ("motion", "occupancy"), mm.group(2))
        if not e and not _n_binari(casa, ("motion", "occupancy"), mm.group(2)):
            _manca(casa, t, "un sensore di movimento%s" % ((" in " + mm.group(2)) if mm.group(2) else ""), "per esempio usa la presenza di una persona, oppure un orario")
        return {"condition": "state", "entity_id": e, "state": "off" if mm.group(1) else "on"} if e else None
    ml = re.fullmatch(_LUM, t)
    if ml:
        r_ = _luminosita(ml, casa, t)
        return dict(r_, condition="numeric_state") if r_ else None
    mt = re.fullmatch(r"(?:la )?(temperatura|umidita|potenza|batteria) (?:del |della |dell'|in |nel |nella )?(.+?) (?:e'|sale|scende|va|resta|rimane|supera) ?(?:ancora )?(sopra|sotto|oltre|piu di|meno di|supera|al di sopra di|al di sotto di)? ?(?:i |il |le )?(\d+(?:[.,]\d+)?)\s*(?:gradi|°c?|%|per ?cento|watt|w)?", t)
    if mt:
        classe = {"temperatura": "temperature", "umidita": "humidity", "potenza": "power", "batteria": "battery"}[mt.group(1)]
        parole = _resto(mt.group(2))
        cand = [s["entity_id"] for s in casa.states if core._dom(s["entity_id"]) == "sensor" and casa.vivo(s) and casa.classe(s) == classe
                and (classe in ("power", "battery") or not re.search(r"batter|\bcpu\b|chip|processor|\besp\b|dispositivo|device|interna", casa.testo(s)))
                and parole and all(any(re.search(r"\b%s\b" % g, casa.testo(s)) for g in core.room_words(w)) for w in parole)]
        if not cand and classe == "temperature" and parole and set(parole) <= _ESTERNO and _meteo(casa):
            v = float(mt.group(4).replace(",", ".")); v = int(v) if v == int(v) else v
            avv.append("temperatura esterna: uso la previsione del meteo (attributo temperature), non un sensore")
            return {"condition": "numeric_state", "entity_id": _meteo(casa), "attribute": "temperature", ("below" if re.search(r"sotto|meno|scende|al di sotto", t) else "above"): v}
        if not cand:
            _manca(casa, t, "un sensore di %s in %s" % (mt.group(1), mt.group(2)), "per esempio un orario, oppure un altro sensore")
            return None
        if len(cand) != 1:
            return None
        v = float(mt.group(4).replace(",", ".")); v = int(v) if v == int(v) else v
        basso = bool(re.search(r"sotto|meno|scende|al di sotto", t))
        return {"condition": "numeric_state", "entity_id": cand[0], ("below" if basso else "above"): v}
    if re.fullmatch(r"(?:non c'e' nessuno|non c'e nessuno|la casa e' vuota|(?:noi )?siamo (?:tutti )?(?:fuori(?: casa| di casa)?|via)|non siamo (?:a|in) casa|(?:io )?(?:non sono|non ci sono) (?:a|in) casa|(?:io )?(?:sono|resto) (?:fuori(?: casa| di casa)?|via)|(?:io )?non ci sono)(?: in casa| a casa)?", t):
        avv.append("\"fuori casa\": uso la presenza di casa (nessuno in casa). Se intendi solo te, scrivi il tuo nome")
        return {"condition": "numeric_state", "entity_id": "zone.home", "below": 1}
    if re.fullmatch(r"(?:c'e' qualcuno|c'e qualcuno|qualcuno e' |(?:io )?(?:sono|ci sono) (?:a|in) casa)(?: in casa| a casa)?", t):
        return {"condition": "numeric_state", "entity_id": "zone.home", "above": 0}
    if re.fullmatch(r"(?:c'e' |c'e |e' |e )?(?:poca|scarsa) luce(?: naturale)?|(?:fa |e' )?(?:quasi )?buio pesto", t):
        avv.append("\"poca luce\": uso il buio (sole sotto l'orizzonte), non un sensore di luminosita. Se vuoi una soglia, scrivi per esempio \"la luminosita cucina scende sotto 100\"")
        return {"condition": "state", "entity_id": "sun.sun", "state": "below_horizon"}
    ma_ = re.fullmatch(r"(?:il |l')?(?:allarme|antifurto) (non )?(?:e'|e) (?:ancora )?(?:su |in )?(away|fuori(?: casa)?|inserito|attivo|attivato|armato|disinserito|disattivato|spento|a casa|home|night|notte)", t)
    if ma_:
        al = [s_["entity_id"] for s_ in casa.states if core._dom(s_["entity_id"]) == "alarm_control_panel"]
        if len(al) != 1:
            if not al:
                _manca(casa, t, "un allarme (alarm_control_panel)", "per esempio usa la presenza di una persona")
            return None
        w = ma_.group(2)
        stati = {"away": ["armed_away"], "fuori": ["armed_away"], "a casa": ["armed_home"], "home": ["armed_home"], "night": ["armed_night"], "notte": ["armed_night"]}
        if w.startswith("fuori"):
            st_ = ["armed_away"]
        elif w in stati:
            st_ = stati[w]
        elif w.startswith("dis") or w == "spento":
            st_ = ["disarmed"]
        else:
            st_ = ["armed_away", "armed_home", "armed_night"]
        c_ = {"condition": "state", "entity_id": al[0], "state": st_ if len(st_) > 1 else st_[0]}
        return {"condition": "not", "conditions": [c_]} if ma_.group(1) else c_
    if re.fullmatch(r"(?:la |il |l')?(?:stanza|camera|cameretta|soggiorno|salotto|cucina|bagno|studio|ufficio|garage|ingresso|corridoio|taverna|mansarda)?(?: \w+)? ?(?:e'|e) (?:buia|buio|scura|scuro|poco illuminata)", t) and t not in ("e' buio", "e buio"):
        lx = [s_ for s_ in casa.states if core._dom(s_["entity_id"]) == "sensor" and casa.vivo(s_) and casa.classe(s_) == "illuminance"]
        parole = [w for w in re.findall(r"\w+", t) if w in STANZE]
        if parole:
            lx = [s_ for s_ in lx if parole[0] in casa.testo(s_)] or lx
        if len(lx) == 1:
            avv.append("\"buia\": sensore %s sotto 50 lx (cambia la soglia se serve)" % casa.nome(lx[0]["entity_id"]))
            return {"condition": "numeric_state", "entity_id": lx[0]["entity_id"], "below": 50}
        avv.append("\"buia\": non ho un solo sensore di luminosita, uso il buio (sole sotto l'orizzonte)")
        return {"condition": "state", "entity_id": "sun.sun", "state": "below_horizon"}
    if re.fullmatch(r"(?:e' |e |fa )?(?:gia |ancora )?buio|e' notte|(?:solo |soltanto )?(?:di|durante la) notte", t):
        return {"condition": "state", "entity_id": "sun.sun", "state": "below_horizon"}
    if re.fullmatch(r"(?:e' |e |c'e' )?(?:ancora )?(?:giorno|chiaro|luce)|(?:solo |soltanto )?(?:di|durante il) giorno", t):
        return {"condition": "state", "entity_id": "sun.sun", "state": "above_horizon"}
    gp = _gruppo_persone(t, casa)
    if gp:
        ids, st = gp
        return {"condition": "and", "conditions": [{"condition": "state", "entity_id": i, "state": st} for i in ids]}
    mv = re.fullmatch(_VENTO, t)
    if mv:
        d = _vento(mv, casa, avv)
        if d is None:
            _manca(casa, t, "il meteo (weather)", "per esempio un orario")
            return None
        return dict(d, condition="numeric_state")
    for s_ in casa.states:
        if core._dom(s_["entity_id"]) == "person":
            nome = _n(casa.nome(s_["entity_id"])).split()[0]
            m_ = re.fullmatch(r"%s (?P<no>non )?(?:e'|e) (?P<d>a casa|in casa|fuori|fuori casa|via)" % nome, t)
            if m_:
                dentro = m_.group("d").endswith("casa") and not m_.group("d").startswith("fuori")
                return {"condition": "state", "entity_id": s_["entity_id"], "state": "home" if dentro != bool(m_.group("no")) else "not_home"}
    if re.fullmatch(r"(?:nessuna luce|nessuna lampada|nessuna delle luci|(?:tutte )?le luci (?:sono )?(?:tutte )?spente|tutte le luci (?:sono )?spente)(?: (?:e'|e|risulta|resta) (?:accesa|accese))?(?: in casa)?", t):
        ids = casa.luci()
        return {"condition": "state", "entity_id": ids, "state": "off", "match": "all"} if ids else None
    if re.fullmatch(r"(?:le )?luci (?:sono )?(?:(?:rimaste|restate|ancora) )?accese", t):
        ids = casa.luci()
        return {"condition": "state", "entity_id": ids, "state": "on", "match": "any"} if ids else None
    mq = re.fullmatch(r"(?:almeno |c'e' |e' )?(?:una|qualche|qualsiasi|una qualsiasi) (finestra|porta)(?: di casa)? (?:e'|resta|risulta) (?:ancora )?apert[ao]|(?:c'e' )?(?:una |qualche )?(finestra|porta) apert[ao]", t)
    if mq:   # "una finestra e aperta" = almeno una: OR tra tutti i sensori di quel tipo
        cl = "window" if (mq.group(1) or mq.group(2)) == "finestra" else "door"
        ids = [s_["entity_id"] for s_ in casa.states if core._dom(s_["entity_id"]) == "binary_sensor" and casa.classe(s_) == cl and casa.vivo(s_)]
        if not ids:
            _manca(casa, t, "un sensore di %s" % (mq.group(1) or mq.group(2)), "per esempio scrivi quale finestra o porta")
            return None
        avv.append("\"una %s aperta\": controllo tutti i sensori di questo tipo (%d)" % (mq.group(1) or mq.group(2), len(ids)))
        return {"condition": "or", "conditions": [{"condition": "state", "entity_id": i, "state": "on"} for i in ids]} if len(ids) > 1 else {"condition": "state", "entity_id": ids[0], "state": "on"}
    pf = porta_finestra(t, casa)
    if pf:
        return {"condition": "state", "entity_id": pf[0], "state": pf[1]}
    m = re.fullmatch(r"(?P<s>.+?) (?P<non>non )?(?:e'|sono|risulta|risultano|e) (?:ancora |gia )?(?P<st>acces[aoei]|spent[aoei]|apert[aoei]|chius[aoei])", t) or \
        re.fullmatch(r"(?P<non>non )?(?:e'|sono|e) (?:ancora |gia )?(?P<st>acces[aoei]|spent[aoei]|apert[aoei]|chius[aoei]) (?P<s>.+)", t)
    if not m:
        return None
    eid = stato_entita(m.group("s"), casa, avv)
    if not eid and re.search(r"\b(?:le|i|gli|tutt\w*)\b", m.group("s")) and re.search(r"[ei]$", m.group("st")):   # plurale: tutte devono essere cosi
        ids, resto = bersagli(m.group("s"), casa, [])
        if ids and not _resto(resto) and len({core._dom(e) for e in ids}) == 1 and core._dom(ids[0]) in ("light", "switch", "cover", "fan"):
            eid = ids
    if not eid:
        return None
    v = m.group("st")
    stato = "on" if v.startswith("acc") else "off" if v.startswith("spe") else "open" if v.startswith("ap") else "closed"
    if m.groupdict().get("non"):   # "non e accesa" = spenta, "non e aperta" = chiusa
        stato = {"on": "off", "off": "on", "open": "closed", "closed": "open"}[stato]
    dom_ = core._dom(eid[0] if isinstance(eid, list) else eid)
    if dom_ == "lock":
        stato = {"open": "unlocked", "closed": "locked"}.get(stato, stato)
    elif dom_ != "cover":
        stato = {"open": "on", "closed": "off"}.get(stato, stato)
    c = {"condition": "state", "entity_id": eid, "state": stato}
    if isinstance(eid, list):
        return c
    if core._dom(eid) == "climate":   # il clima non e mai "on": acceso = qualsiasi modo tranne off
        if stato == "off":
            return {"condition": "state", "entity_id": eid, "state": "off"}
        return {"condition": "not", "conditions": [{"condition": "state", "entity_id": eid, "state": ["off", "unavailable"]}]}
    if core._dom(eid) == "media_player" and stato == "off":
        c = {"condition": "state", "entity_id": eid, "state": ["off", "standby"]}
    if core._dom(eid) == "media_player" and stato == "on":
        c = {"condition": "not", "conditions": [{"condition": "state", "entity_id": eid, "state": ["off", "standby", "unavailable"]}]}
    return c


def condizioni(testo, casa, avv):
    """Una o piu condizioni unite da "e" / "o". Lista di condizioni da mettere insieme, oppure None."""
    c = condizione(testo, casa, avv)
    if c:
        return [c]
    for rx, tipo in ((r"\s+(?:o|oppure)\s+(?:se\s+)?", "or"), (r"\s+(?:e|ed|ma)\s+(?:se\s+|solo se\s+)?", "and")):
        pezzi = [z for z in re.split(rx, testo.strip()) if z]
        if len(pezzi) < 2:
            continue
        fatte = [condizioni(z, casa, avv) for z in pezzi]
        if all(fatte):
            if tipo == "or":
                return [{"condition": "or", "conditions": [x[0] if len(x) == 1 else {"condition": "and", "conditions": x} for x in fatte]}]
            return [x for gruppo in fatte for x in gruppo]
    return None


_MODI = ("piano", "lentamente", "gradualmente", "dolcemente", "delicatamente", "velocemente")


def significato(p, casa):
    """Parole con piu significati: si chiede, non si sceglie in silenzio."""
    m = re.fullmatch(r"(?:lascia|tieni) (.+?) acces[aoei] (?:di sera|la sera|tutta la sera|stasera)", p)
    if m:
        cosa = m.group(1)
        raise Domanda("riscrivi:" + p, "\"La sera\": da quando a quando?",
                      [{"valore": {"testo": "al tramonto accendi %s e %s spegni %s" % (cosa, quando_, cosa)}, "nome": nome_, "dettaglio": ""}
                       for quando_, nome_ in (("alle 23", "Dal tramonto alle 23"), ("alle 0", "Dal tramonto a mezzanotte"), ("all'alba", "Dal tramonto all'alba"))], riscrivi=True)
    if not re.search(r"\d|tramonto|\balba\b|mezzanotte|mezzogiorno|quando|appena|\bbuio\b", p):
        for rx, testo, scelte in ((r"\b(?:tutte le sere|la sera|di sera|stasera)\b", "la sera", (("al tramonto", "al tramonto"), ("alle 20", "alle 20"), ("alle 22", "alle 22"))),
                                  (r"\b(?:tutte le mattine|la mattina|di mattina)\b", "la mattina", (("all'alba", "all'alba"), ("alle 7", "alle 7"), ("alle 8", "alle 8")))):
            m = re.search(rx, p)
            if m:
                raise Domanda("riscrivi:" + m.group(0), "\"%s\": a che ora?" % testo,
                              [{"valore": {"testo": v}, "nome": n, "dettaglio": ""} for v, n in scelte], riscrivi=True)
    if re.search(r"\bvento\b|ventoso", p) and not re.search(r"\bvento forte\b|\b(?:c'e'|tira|soffia) (?:molto |tanto )?vento\b|\bvento (?:supera|e' sopra|va sopra|sale sopra|scende sotto|e' sotto|va sotto) ", p):
        raise Domanda("riscrivi:" + p, "Il vento non lo so gestire: servirebbe un sensore o una soglia sul meteo. Scrivi un altro evento.", riscrivi=True)
    if re.search(r"\bfinestr\w*\b.*\b(?:e'|e|resta|rimane|rimasta|ancora|si apre|si chiude) (?:apert|chius|ancora|per\b)|\bfinestr\w* (?:apert|chius)", p) and not any(casa.classe(s) == "window" or "finestr" in casa.testo(s) for s in casa.states):
        raise Domanda("riscrivi:" + p, "In casa non trovo sensori per le finestre: scrivi un altro evento o un'altra condizione (per esempio una porta o un orario).", riscrivi=True)
    if re.search(r"cancello.*\b(?:rimasto|ancora|e') apert|cancello apert", p) and not any(casa.classe(s) in ("gate", "garage_door", "door", "opening") and "cancell" in casa.testo(s) for s in casa.states):
        raise Domanda("riscrivi:" + p, "Non posso sapere se il cancello e aperto: in casa non trovo un sensore sul cancello.", riscrivi=True)
    m = re.fullmatch(r"(?:lascia|tieni) (.+?) acces([ao]) (?:di notte|la notte|tutta la notte|durante la notte)", p)
    if m:
        cosa, o = m.group(1), m.group(2)
        raise Domanda("riscrivi:" + p, "\"Di notte\": da quando a quando?",
                      [{"valore": {"testo": "al tramonto accendi %s e all'alba spegni %s" % (cosa, cosa)}, "nome": "Dal tramonto all'alba", "dettaglio": ""},
                       {"valore": {"testo": "alle 22 accendi %s e alle 7 spegni %s" % (cosa, cosa)}, "nome": "Dalle 22 alle 7", "dettaglio": ""},
                       {"valore": {"testo": "alle 0 accendi %s e alle 6 spegni %s" % (cosa, cosa)}, "nome": "Da mezzanotte alle 6", "dettaglio": ""}], riscrivi=True)
    m = re.search(r"\bfa (freddo|caldo)\b", p)
    if m:
        ha = any(casa.classe(s) == "temperature" and casa.vivo(s) and not re.search(r"batter|cpu", casa.testo(s)) for s in casa.states)
        raise Domanda("riscrivi:" + m.group(0), ("\"%s\": scrivi la soglia, per esempio \"la temperatura scende sotto 18 gradi\"." % m.group(0)) if ha
                      else "\"%s\": in casa non trovo un sensore di temperatura. Scrivi un altro evento." % m.group(0), riscrivi=True)


# ---------- pezzo ----------
def tempi(seg):
    """Estrae dal pezzo orari/sole (trigger), fasce e giorni (condizioni). Ritorna (trigger, condizioni, giorni, resto)."""
    tr, cond, giorni = [], [], None
    m = re.search(r"\b(?:dalle|tra le|fra le)\s+%s\s+(?:alle|e le)\s+%s" % (_ORA, _ORA), seg)
    if m:
        a, b = _ora_gruppi(m.groups()[:3]), _ora_gruppi(m.groups()[3:])
        if a and b:
            cond.append({"condition": "time", "after": a, "before": b}); seg = _togli(seg, m)
    for pat, key in ((r"\bdopo le\s+", "after"), (r"\bprima delle\s+", "before")):
        m = re.search(pat + _ORA, seg)
        if m and _ora_gruppi(m.groups()):
            cond.append({"condition": "time", key: _ora_gruppi(m.groups())}); seg = _togli(seg, m)
    for pat, key in ((r"\bdopo (?:il |il calar del )?(tramonto)\b|\bdopo (?:l')(alba)\b", "after"), (r"\bprima (?:del |dell')(tramonto|alba)\b", "before")):
        m = re.search(pat, seg)
        if m and not re.search(r"(?:minut\w*|ora|ore)\s+(?:" + pat + ")", seg):
            ev = next(g for g in m.groups() if g)
            cond.append({"condition": "sun", key: "sunset" if ev == "tramonto" else "sunrise"}); seg = _togli(seg, m)
    m = re.search(r"\bdi notte\b", seg)
    if m and not re.search(r"\balle\b", seg):
        cond.append({"condition": "state", "entity_id": "sun.sun", "state": "below_horizon"}); seg = _togli(seg, m)
    seg = re.sub(r"\bogni (?:sera|mattina|giorno|notte)\b(?=.*\balle\b)", " ", seg)
    m = re.search(r"(?:(\d+|mezz'?\s*|un\s*')\s*(minut[oi]|ora|ore)\s+(prima|dopo)\s+(?:del |il |l')?|\b(?:al|all'|il)\s*)\b(tramonto|alba)\b", seg)
    if m:
        t = {"trigger": "sun", "event": "sunset" if m.group(4) == "tramonto" else "sunrise"}
        if m.group(1):
            d = _durata(m.group(1).replace(" ", "").replace("un'", "un"), m.group(2))
            h, mi = d.get("hours", 0), d.get("minutes", 0)
            t["offset"] = "%s%02d:%02d:00" % ("-" if m.group(3) == "prima" else "", h, mi)
        tr.append(t); seg = _togli(seg, m)
    while True:
        m = re.search(r"\balle(?:\s+ore)?\s+" + _ORA, seg)
        if not m:
            break
        o = _ora_gruppi(m.groups())
        if not o:
            break
        tr.append({"trigger": "time", "at": o}); seg = _togli(seg, m)
    m = re.search(r"\bogni (?:(\d+) )?(minut[oi]|ore|ora)\b(?! finche)", seg)
    if m and not tr:
        n_ = int(m.group(1) or 1)
        if m.group(2).startswith("minut") and n_ in (1, 2, 3, 4, 5, 6, 10, 12, 15, 20, 30):
            tr.append({"trigger": "time_pattern", "minutes": "/%d" % n_}); seg = _togli(seg, m)
        elif not m.group(2).startswith("minut") and n_ in (1, 2, 3, 4, 6, 8, 12):
            tr.append({"trigger": "time_pattern", "hours": "/%d" % n_}); seg = _togli(seg, m)
    m = re.search(r"\ba (mezzanotte|mezzogiorno)\b", seg)
    if m:
        tr.append({"trigger": "time", "at": "00:00:00" if m.group(1) == "mezzanotte" else "12:00:00"}); seg = _togli(seg, m)
    m = re.search(r"\b(?:(?:nei|i|solo nei|solo i)\s+(?:giorni\s+)?(?:feriali|lavorativi)|dal lunedi al venerdi)\b", seg)
    if m:
        giorni, seg = FERIALI, _togli(seg, m)
    m = re.search(r"\b(?:(?:nel|il|solo nel|ogni)\s+(?:weekend|fine settimana)|(?:il )?sabato e (?:la )?domenica)\b", seg)
    if m:
        giorni, seg = WEEKEND, _togli(seg, m)
    G_ = "|".join(GIORNI_IT)
    ml = re.search(r"\b(?:il|ogni|di) ((?:%s)(?:,? (?:e )?(?:il |la )?(?:%s))+)\b" % (G_, G_), seg)
    if ml and not giorni:
        giorni = [GIORNI_IT[g] for g in re.findall(G_, ml.group(1))]
        seg = _togli(seg, ml)
    mm = re.search(r"\b(?:il|ogni) (%s) e (?:il |la )?(%s)\b" % (G_, G_), seg)
    if mm and not giorni:
        giorni, seg = [GIORNI_IT[mm.group(1)], GIORNI_IT[mm.group(2)]], _togli(seg, mm)
    m = re.search(r"\b(?:ogni|il|la|solo il|solo la|di)\s+(%s)\b" % "|".join(GIORNI_IT), seg)
    if m and not giorni:
        giorni, seg = [GIORNI_IT[m.group(1)]], _togli(seg, m)
    # "dopo le 23 e prima dell'alba" / "dopo il tramonto e prima delle 6": la fascia attraversa la mezzanotte = OR, mai AND
    ta = [c for c in cond if c.get("condition") == "time" and "after" in c and "before" not in c and int(str(c["after"])[:2]) >= 12]
    sb = [c for c in cond if c.get("condition") == "sun" and c.get("before") == "sunrise" and "after" not in c]
    sa = [c for c in cond if c.get("condition") == "sun" and c.get("after") == "sunset" and "before" not in c]
    tb = [c for c in cond if c.get("condition") == "time" and "before" in c and "after" not in c and int(str(c["before"])[:2]) <= 12]
    t1 = [c for c in cond if c.get("condition") == "time" and "after" in c and "before" not in c]
    t2 = [c for c in cond if c.get("condition") == "time" and "before" in c and "after" not in c]
    if t1 and t2:   # "dopo le 18 e prima delle 22" (anche a cavallo di mezzanotte: HA lo gestisce)
        cond = [c for c in cond if c is not t1[0] and c is not t2[0]] + [{"condition": "time", "after": t1[0]["after"], "before": t2[0]["before"]}]
        seg = re.sub(r"\s+e\s+(?=(?:accendi|spegni|apri|chiudi|alza|abbassa|avvia|ferma|metti|imposta|manda|avvisa)\w*)", " ", seg, count=1)
        ta = tb = []
    for x, y_ in ((ta, sb), (sa, tb)):
        if x and y_:
            cond = [c for c in cond if c is not x[0] and c is not y_[0]] + [{"condition": "or", "conditions": [x[0], y_[0]]}]
            seg = re.sub(r"\s+e\s+(?=(?:accendi|spegni|apri|chiudi|alza|abbassa|avvia|ferma|metti|imposta|manda|avvisa)\w*)", " ", seg, count=1)
            break
    return tr, cond, giorni, seg


def messaggio(originale, chiave):
    m = re.search(chiave + r".*?(?:\b(?:che|dicendo(?: che)?|dimmi)\b|:|\bdi')\s*[\"«]?(.+?)[\"»]?\s*$", originale, re.I)
    if m:
        t = m.group(1).strip().rstrip(".")
        return t[0].upper() + t[1:]
    m = re.search(r"[\"«]([^\"»]+)[\"»]", originale)
    return m.group(1) if m else None


_NUMW = {"due": 2, "tre": 3, "quattro": 4, "cinque": 5, "sei": 6, "sette": 7, "otto": 8, "nove": 9, "dieci": 10, "undici": 11, "dodici": 12,
         "tredici": 13, "quattordici": 14, "quindici": 15, "sedici": 16, "diciassette": 17, "diciotto": 18, "diciannove": 19, "venti": 20,
         "ventuno": 21, "ventidue": 22, "ventitre": 23}
_PARTE = r"(?:(?:del|della|di|in|nel|nella)\s+)?(mattina|mattino|pomeriggio|sera|notte|nottata)"


def ore_lettere(p):
    """'alle sette', 'alle dieci di sera', 'alle 7 del mattino', 'alle otto e mezza' -> 'alle 7', 'alle 22', 'alle 7', 'alle 8:30'."""
    num = r"(\d{1,2}|%s)" % "|".join(sorted(_NUMW, key=len, reverse=True))

    def conv(m):
        pre, h, mn, parte = m.group(1), m.group(2), m.group(3), m.group(4)
        h = int(h) if h.isdigit() else _NUMW[h]
        if mn:
            mn = {"mezza": 30, "mezzo": 30, "un quarto": 15, "tre quarti": 45}.get(mn) if not mn.isdigit() else int(mn)
        if parte in ("pomeriggio", "sera") and h < 12:
            h += 12
        elif parte in ("notte", "nottata"):
            h = (h + 12) if 6 <= h <= 11 else (0 if h == 12 else h)
        if h > 23 or (mn is not None and mn > 59):
            return m.group(0)
        return "%s %d%s" % (pre, h, (":%02d" % mn) if mn else "")
    return re.sub(r"\b(alle|dalle|dopo le|prima delle|tra le|fra le|e le|entro le)\s+(?:ore\s+)?%s(?:\s+e\s+(mezza|mezzo|un quarto|tre quarti|\d{2}))?(?:\s+%s)?\b" % (num, _PARTE), conv, p)


_CHIAVI = ("tramonto", "piovere", "piove", "inizia", "tapparelle", "tapparella", "accendi", "spegni", "ingresso", "corridoio", "soggiorno", "salotto",
          "cucina", "camera", "cameretta", "bagno", "giardino", "garage", "terrazzo", "lavanderia", "taverna", "studio", "temperatura", "movimento",
          "finestra", "notifica", "avvisami", "lunedi", "martedi", "mercoledi", "giovedi", "venerdi", "sabato", "domenica", "minuti", "nessuno",
          "quando", "luce", "luci", "tutte", "chiudi", "abbassa", "ventola", "termostato")


def _refuso(w):
    """Una lettera in piu, in meno o scambiata in una parola chiave: una lettera sbagliata in "tramonto". Solo se la parola non esiste per Yamlic."""
    if w in _CHIAVI or w in _PAROLE_NOTE():
        return w
    import difflib
    m = difflib.get_close_matches(w, _CHIAVI, n=1, cutoff=0.9)
    if not m or m[0][:-1] == w[:-1] or m[0][:-2] == w[:-2]:   # terrazza/terrazzo, camere/camera: parole vere, non refusi
        return w
    return m[0]


_PN = []


def _PAROLE_NOTE():
    if not _PN:
        import os
        try:
            _PN.append(set(re.findall(r"[a-z]{5,}", open(os.path.abspath(__file__), encoding="utf-8").read())))
        except Exception:
            _PN.append(set())
    return _PN[0]


def parlato(p):
    """Forme parlate -> forme che le regole capiscono (usata anche dal controllo finale)."""
    p = re.sub(r"\b\u00e8\b", "e'", p)
    # "la finestra e chiusa", "la temperatura e sotto 5": la "e" senza accento davanti a uno stato e il verbo essere, non una congiunzione
    p = re.sub(r"\be\b(?= (?:apert[aeoi]|chius[aeoi]|acces[aeoi]|spent[aeoi]|sotto|sopra|oltre|buio|buia|notte|vuot[aoei]|libero|libera|occupat[aoei])\b)", "e'", p)
    # cortesie e giri di frase davanti alla richiesta
    p = re.sub(r"^(?:per (?:favore|piacere),? |vorrei che |voglio che |fai (?:in modo )?che |puoi fare (?:in modo )?che |potresti |mi fai il favore di |ti chiedo di )+", "", p.strip())
    p = re.sub(r",? (?:per (?:favore|piacere)|grazie)\.?$", "", p)
    # refusi frequenti sulle parole chiave (solo parole che non esistono)
    p = re.sub(r"\b[a-z]{5,}\b", lambda m: _refuso(m.group(0)), p)
    p = re.sub(r"\ball(?= \d)", "alle", p)
    # "ed a casa non c'e nessuno" = "e non c'e nessuno in casa"
    p = re.sub(r"\b(?:e|ed) (?:a|in) casa non c'e'? nessuno\b", "e non c'e' nessuno in casa", p)
    # "accendi X se non sono (gia) accese" / "spegni X se sono (ancora) accese": comandare una luce gia nello stato voluto non cambia niente
    p = re.sub(r"(\baccendi\b.*?)\s+(?:ma )?(?:solo )?se (?:non (?:sono|e') (?:gia )?acces[aoei]|(?:sono|e') (?:ancora )?spent[aoei])$", r"\1", p)
    p = re.sub(r"(\bspegni\b.*?)\s+(?:ma )?(?:solo )?se (?:non (?:sono|e') (?:gia )?spent[aoei]|(?:sono|e') (?:ancora )?acces[aoei])$", r"\1", p)
    # verbi in altre forme
    if not re.search(r"\b(?:allarme|antifurto|sirena)\b", p):
        p = re.sub(r"\bdisattiva(?:re|mi|la|le|lo|li)?\b", "spegni", p)
        p = re.sub(r"\battiva(?:re|mi)?\b(?! (?:la |una |il )?(?:scena|modalita|routine|script))", "accendi", p)
        p = re.sub(r"\battivala\b", "accendila", p)
    p = re.sub(r"\bspeng(?:i|ere|imi)\b", "spegni", p)
    p = re.sub(r"\b(?:stuta|smorza|levami)\b", "spegni", p)
    p = re.sub(r"\bappiccia\b", "accendi", p)
    p = re.sub(r"\b(spegni|accendi) '?sta\b", r"\1 la", p)
    p = re.sub(r"\blampadin[ae]\b", "luce", p)
    p = re.sub(r"\bmetti (?:acces[ao]|accese|accesi)\b", "accendi", p)
    p = re.sub(r"\b(?:cala|tira giu|metti giu)\b(?=(?: tutte)? (?:le |la |i |il )?(?:tapparell|serrand|tend|persian))", "abbassa", p)
    p = re.sub(r"\btira su\b(?=(?: tutte)? (?:le |la |i |il )?(?:tapparell|serrand|tend|persian))", "alza", p)
    p = re.sub(r"\bnotificamelo\b", "avvisami", p)
    # "avvisami e se non ci sono in casa avvisa anche Martina" = azione in piu, solo se la condizione vale
    p = re.sub(r",? ?(?:e )?se (non ci sono (?:in )?casa|non sono (?:a|in) casa|sono (?:a|in) casa|ci sono in casa|non c'e nessuno(?: in casa| a casa)?|c'e qualcuno(?: in casa| a casa)?|e' buio|fa buio) (avvisa|avverti|notifica|manda|chiama)(\w*) anche ", lambda x: ", poi se %s %s%s " % (x.group(1).replace("ci sono in casa", "sono a casa").replace("ci sono casa", "sono a casa"), x.group(2), x.group(3)), p)
    p = re.sub(r"^(?:all'avvio|all'accensione|al riavvio|all'avvio) (?:di|del) (?:home assistant|ha|sistema)\b,?", "quando home assistant si avvia,", p)
    p = re.sub(r"\b(?:quando|appena) (?:parte|si avvia|si riavvia|riparte) (?:home assistant|ha)\b", "quando home assistant si avvia", p)
    # "quando X supera 3000 watt e la lavatrice e accesa": un passaggio + uno stato = evento + condizione (non due eventi)
    p = re.sub(r"\b(quando|appena|se) ((?:(?!\b(?:accendi|spegni|apri|chiudi|alza|abbassa|metti|manda|avvisa\w*|notifica)\b).)*?\b(?:supera|scende|sale|va sopra|va sotto|raggiunge|si apre|si chiude|suona|arriva|esco|torno|rientro|finisce|inizia|parte|scatta|si accende|si spegne|tramonta|sorge)\b[^,]*?) e ((?:la|il|le|i|lo|l')\s?[a-z ]+? e' (?:acces|spent|apert|chius)[aeoi]|la temperatura(?: esterna| (?:del|della|dell')\s?\w+)? e' (?:sotto|sopra) \d+ gradi)(?= (?:accendi|spegni|apri|chiudi|avvisa\w*|notifica|manda|metti|alza|abbassa|ferma|avvia)\b)",
               r"\1 \2, ma solo se \3", p, count=1)
    # "quando si apre la porta e c'e qualcuno in salotto accendi ...": evento + presenza nella stanza (sensore di movimento)
    p = re.sub(r"\b((?:quando|appena) (?:si (?:apre|chiude|accende|spegne)|suona|scatta|arriva|finisce|inizia)\b[^,]*?) (?:e|ed) ((?:non )?c'e'? (?:qualcuno|nessuno) (?:in|nel|nella|nell') (?!casa\b)\w+)(?=,? (?:accendi|spegni|apri|chiudi|avvisa\w*|notifica|manda|metti|alza|abbassa|ferma|avvia)\b)", r"\1, ma solo se \2,", p, count=1)
    # "altrimenti non fare niente": il ramo vuoto non e un'azione, si toglie
    p = re.sub(r"\s*,?\s*(?:altrimenti|se no|in caso contrario) (?:non fare (?:niente|nulla)|niente|nulla|non fare altro)\s*$", "", p)
    # "quando apro la porta se e dopo il tramonto e prima delle 23": evento + fascia oraria; "se e buio" = "e fa buio"
    p = re.sub(r"\b(quando|appena) ((?:(?!\b(?:accendi|spegni|apri|chiudi|alza|abbassa|metti|manda|avvisa\w*|notifica)\b).)+?) se (?:e'|e) (?=(?:dopo|prima|tra le|dalle)\b)", r"\1 \2 e ", p, count=1)
    p = re.sub(r"\b(quando|appena) ((?:(?!\b(?:accendi|spegni|apri|chiudi|alza|abbassa|metti|manda|avvisa\w*|notifica)\b).)+?) se (?:e'|e|fa) (?:gia )?(buio|notte)\b", r"\1 \2 e fa \3", p, count=1)
    # "quando apro la porta se e dopo il tramonto ..." = evento + condizione: il "se" in mezzo diventa ", ma solo se"
    p = re.sub(r"\b(quando|appena|ogni volta che) ((?:(?!\b(?:accendi|spegni|apri|chiudi|alza|abbassa|metti|manda|avvisa\w*|notifica)\b).)+?)(?<!solo) se (?=(?:e'|e|non|c'e'?|ci|qualcuno|nessuno|fa|sono|piove|la|il|le|i|l')\b)",
               r"\1 \2, ma solo se ", p, count=1)
    # "quando arrivo a casa e fa buio" = evento + condizione (non due eventi)
    p = re.sub(r"\b(quando|appena) ((?:arrivo|torno|rientro|esco|arriva|torna|rientra|esce|si apre|si chiude|passa|entra)\b[^,]*?) (?:e|ed) (?:fa|e'|e) (?:gia )?(buio|notte)\b", r"\1 \2, ma solo se e \3", p)
    p = re.sub(r"\b(?:tra|fra) le (\d{1,2}(?:[:.]\d{2})?) e le (\d{1,2}(?:[:.]\d{2})?)", r"dalle \1 alle \2", p)
    p = re.sub(r"\b(temperatura|umidita)((?: (?:del|della|dell'|in|nel|nella) \w+)?) (?:raggiunge|arriva a|sale a) (?:i |il )?(\d)", r"\1\2 supera \3", p)
    p = re.sub(r"\bquando ci sono (?:piu di|oltre) (\d+) gradi(?: (?:in casa|dentro))?", r"quando la temperatura supera \1 gradi", p)
    p = re.sub(r"\b(dalle \S+ alle \S+) tieni (?:acces[aeio]|aperto|aperta|aperti|aperte) (.+)$", lambda x: ("apri " if re.search(r"tapparell|tend|serrand", x.group(2)) else "accendi ") + x.group(2) + " " + x.group(1), p)
    p = re.sub(r"\b(quando|appena|se) (suona|scatta|si attiva|parte) (?:il |l')(allarme|antifurto|sirena)\b", lambda x: "%s l'%s %s" % (x.group(1), "allarme" if x.group(3) == "sirena" else x.group(3), "scatta" if x.group(2) in ("suona", "parte") else x.group(2)), p)
    p = re.sub(r"\bquando il sole (?:e'|va) sotto (?:l')?orizzonte\b", "al tramonto", p)
    p = re.sub(r"\b((?:quando|appena|se) (?!qualcuno|nessuno)[^,]+?[a-z]) e (?:io )?non (?:ci sono|sono a casa|sono in casa)\b", r"\1, ma solo se non sono a casa", p)
    p = re.sub(r"\bil sensore (?:della|di|del|dello|dell') ?(?=porta|finestra|portone|garage|cancello)", "la ", p) if re.search(r"\bsensore (?:della|di|del|dello|dell') ?(?:porta|finestra|portone|garage|cancello)", p) else p
    p = re.sub(r"\bfaccio buio\b", "fa buio", p)
    p = re.sub(r"\bquando fa buio e (c'e' movimento.*|non c'e' movimento.*)$", r"quando \1, ma solo se e' buio", p)
    p = re.sub(r"\b(\d+(?:[.,]\d+)?) ?kw\b", lambda x: "%d watt" % round(float(x.group(1).replace(",", ".")) * 1000), p)
    p = re.sub(r"\b(?:il )?consumo(?: (?:della|di|in|totale della) casa| totale)? (?=(?:supera|e' sopra|scende sotto|e' sotto|va sotto|va sopra))", "la potenza della casa ", p)
    p = re.sub(r"\b(?:il )?consumo (?:del|della|dell'|dello) (\w+) (?=(?:supera|e' sopra|scende sotto|e' sotto))", lambda x: "la potenza %s %s " % ("della" if x.group(1).endswith(("a", "trice")) else "del", x.group(1)), p)
    p = re.sub(r"\b(?:il )?(fotovoltaico|impianto fotovoltaico|solare|impianto solare) produce (piu|meno) di (\d+)", lambda x: "la potenza del fotovoltaico %s %s" % ("supera" if x.group(2) == "piu" else "scende sotto", x.group(3)), p)
    p = re.sub(r"\b(?:c'e'|tira|soffia) (?:molto |tanto )?vento(?: forte)?\b|\bvento forte\b|\bc'e' (?:molto |tanto )vento\b", "il vento supera 40 km/h", p)
    p = re.sub(r"\b(?:il |l')?(?:sensore|igrometro|termometro) (?:di |della |del |dell')?(umidita|temperatura|luminosita|potenza)\b", r"la \1", p)
    p = re.sub(r"\btemperatura (?:del|dal) termometro (?:del |della |dello |dell'|in |nel |nella )", "temperatura \u0001", p).replace("temperatura \u0001", "temperatura del ")
    p = re.sub(r"^(.+?) (?:se|quando) (.+?) (?:quando|mentre|se) (?:io )?(sono|non sono) (fuori(?: di)? casa|via|a casa|in casa)$", lambda x: "quando %s, ma solo se %s, %s" % (x.group(2), ("non sono a casa" if (x.group(4).startswith(("fuori", "via")) and x.group(3) == "sono") or (x.group(3) == "non sono" and x.group(4).endswith("casa") and not x.group(4).startswith("fuori")) else "sono a casa"), x.group(1)), p)
    p = re.sub(r"^((?:imposta|metti|porta|regola) (?:il |la |lo |l')?(?:termostato|climatizzatore|condizionatore|stufa|riscaldamento|caldaia)[\w ]*?) a (\d+) gradi alle (\S+) e a (\d+)(?: gradi)? alle (\S+)$", r"alle \3 \1 a \2 gradi e alle \5 \1 a \4 gradi", p)
    p = re.sub(r"^((?:imposta|metti|porta|regola) (?:il |la |lo |l')?(?:termostato|climatizzatore|condizionatore|stufa|riscaldamento|caldaia)[\w ]*?) a (\d+) gradi (quando (?:esco|vado via)[^,]*?) e a (\d+)(?: gradi)? (quando (?:torno|rientro|arrivo)[^,]*)$", r"\3 \1 a \2 gradi e \5 \1 a \4 gradi", p)
    p = re.sub(r"\b(?:passa|entra|esce|c'e') (?:dell'|l')?acqua\b", "c'e' una perdita", p)
    p = re.sub(r"\b(quando|appena) (apro|chiudo|apri|chiudi) ((?:la |il |lo )\w+(?: d'ingresso| di casa| del \w+)?) (?:ed|e) (?:e'|e|\u00e8) ", r"\1 \2 \3, ma solo se e' ", p)
    p = re.sub(r"\b(?:ma )?(?:solo )?se e' (?=dopo il tramonto|dopo l'alba|prima dell'alba|prima del tramonto|dopo le \d|prima delle \d)", "", p)
    p = re.sub(r"\b(dopo il tramonto|dopo l'alba|prima dell'alba|prima del tramonto|di notte|di giorno|dopo le \d+(?:[:.]\d+)?|prima delle \d+(?:[:.]\d+)?) (?:e|ed) (?=nessuna |nessun |non c'e' |tutte le luci|le luci )", r"\1, ma solo se ", p)
    p = re.sub(r"(ma solo se [^,]+?) (?=(?:%s|metti|imposta)\w*\b)" % _V, r"\1, ", p)
    p = re.sub(r"\b(?:a )?mezzogiorno e mezz[ao]\b", "alle 12:30", p)
    p = re.sub(r"\b(?:a )?mezzanotte e mezz[ao]\b", "alle 0:30", p)
    p = re.sub(r"\bquando sono le (?=\d)", "alle ", p)
    p = re.sub(r"\b(dimmerizza|dimmera|regola|imposta)(?=\b[^,]*\b(?:luc\w*|lamp\w*|faretti)\b)", "metti", p) if re.search(r"\bdimmer", p) else p
    p = re.sub(r"(\b(?:luc[ei]|lampad\w+|faretti|piantana)\b[^,]*?) al (?:massimo|max)\b", r"\1 al 100%", p)
    p = re.sub(r"(\b(?:luc[ei]|lampad\w+|faretti|piantana)\b[^,]*?) al minimo\b", r"\1 al 1%", p)
    p = re.sub(r"\b((?:quando|appena|se) [^,]+?) (?:e|ed) ((?:il|l')(?:'?allarme|antifurto) (?:non )?(?:e'|\u00e8|e) (?:ancora )?(?:su |in )?[\w ]+?)\b,? (?=(?:%s)\b)" % _V, r"\1, ma solo se \2, ", p)
    p = re.sub(r"\b((?:quando|appena|se) [^,]+?) (?:e|ed) ((?:non c'e'|non c'\u00e8) nessuno(?: in| a) casa|la casa (?:e'|\u00e8) vuota)(?=,| (?:%s|avvisami|avvertimi|notificami|mandami|inviami)\b|$)" % _V, r"\1, ma solo se \2", p)
    _nw = dict(_NUMW, quindici=15, venti=20, trenta=30, quaranta=40, cinquanta=50, sessanta=60)
    p = re.sub(r"\b(%s|un) (second[oi]|minut[oi]|ore|ora)\b" % "|".join(_nw), lambda m: "%d %s" % (1 if m.group(1) == "un" else _nw[m.group(1)], m.group(2)), p)   # "cinque minuti" = 5 minuti
    p = re.sub(r"\b(luci|faretti|tende|tapparelle|serrande|lampade)((?: (?:di|del|dello|della|dell'|in|nel|nella) ?\w+)+) e (?:quelle|quelli) ((?:di|del|dello|della|delle|dell'|in|nel|nella) ?\w+)", r"\1\2 e \1 \3", p)   # "le luci del garage e quelle delle scale"
    p = re.sub(r"^(quando|se|appena) ([a-z]+(?:(?:,| e) [a-z]+)+ (?:sono |siamo )?(?:fuori(?: casa| di casa)?|a casa|in casa)) e (il vento (?:supera|sale sopra|e' sopra) \d+(?: ?km/h| ?m/s)?|il vento e' forte|piove|inizia a piovere|comincia a piovere|c'e' vento forte)(?= (?:chiudi|apri|accendi|spegni|metti|manda|avvisa|ferma|abbassa|alza)\w*\b)", r"\1 \3, ma solo se \2", p)   # "se Diego e Martina sono fuori e il vento supera 40 chiudi" -> evento vento + condizione persone
    p = re.sub(r"^(quando|se|appena) (il vento (?:supera|sale sopra|e' sopra) \d+(?: ?km/h| ?m/s)?|il vento e' forte|piove|inizia a piovere|comincia a piovere|c'e' vento forte) e ([a-z]+(?:(?:,| e) [a-z]+)+ (?:sono |siamo )?(?:fuori(?: casa| di casa)?|a casa|in casa))(?= (?:chiudi|apri|accendi|spegni|metti|manda|avvisa|ferma|abbassa|alza)\w*\b)", r"\1 \2, ma solo se \3", p)
    p = re.sub(r"^(quando|se|appena) (piove|inizia a piovere|comincia a piovere|nevica|c'e' il sole) e ((?:la |il |lo |l')?[\w' ]+? (?:e'|e) (?:aperta|aperto|chiusa|chiuso|accesa|acceso|spenta|spento))(?=$| (?:chiudi|apri|accendi|spegni|metti|manda|avvis|notific|avvert|ferma|abbassa|alza)\w*\b)", r"quando \2, ma solo se \3", p)   # meteo + stato
    p = re.sub(r"^se (?=[a-z]+ (?:arriva|rientra|torna|esce|parte|entra)\b)", "quando ", p)   # "se Martina arriva a casa e ..."
    p = re.sub(r"^(quando|se|appena) (?!(?:fa|e') buio|cala|scende|arriva la notte)(.+?) e (?:fa|e') buio(?=$| (?:chiudi|apri|accendi|spegni|metti|manda|avvis|notific|avvert|ferma|abbassa|alza)\w*\b)", r"quando \2, ma solo se e' buio", p)   # "Martina arriva e fa buio"
    p = re.sub(r"\b(qualcuno|nessuno) (?:e'|e) (?:ancora )?(?:in|a) casa\b", lambda x: "c'e' qualcuno in casa" if x.group(1) == "qualcuno" else "non c'e' nessuno in casa", p)
    p = re.sub(r"\b(c'e' qualcuno in casa|non c'e' nessuno in casa) e ((?:la |il |lo |l')?[\w']+(?: (?:del|della|dello|dell')? ?\w+){0,2} (?:e'|e) (?:aperta|aperto|chiusa|chiuso|accesa|acceso|spenta|spento))", r"\1, ma solo se \2", p)
    p = re.sub(r"^(quando|se|appena) ([a-z]+ (?:torna|arriva|rientra|esce|parte|entra)(?: a casa| di casa| in casa)?) e ([a-z]+ (?:e'|e) (?:fuori|a casa|in casa|via))(?=$| (?:chiudi|apri|accendi|spegni|metti|manda|avvis|notific|avvert|ferma|abbassa|alza)\w*\b)", r"quando \2, ma solo se \3", p)
    p = re.sub(r"^(quando|appena) (apro|chiudo|apri|chiudi) ((?:la |il |lo )\w+(?: d'ingresso| di casa| del \w+)?) e ((?:la |il |lo |l')\w+(?: (?:del|della|dello|dell')? ?\w+){0,2} (?:e'|e) (?:aperta|aperto|chiusa|chiuso|accesa|acceso|spenta|spento))(?=\s+(?:accend|spegn|apr|chiud|metti|manda|avvis)|$)", r"\1 \2 \3, ma solo se \4,", p)
    p = re.sub(r"^(quando|se|appena) ([a-z]+ (?:esce|parte|se ne va|e' uscit[ao])(?: di casa)?|esco(?: di casa)?|(?:io )?esco) e non c'e'? (?:piu )?nessuno(?: in casa)?(?=$| (?:chiudi|apri|accendi|spegni|metti|manda|avvis|notific|avvert|ferma|abbassa|alza)\w*\b)", r"quando \2, ma solo se non c'e' nessuno in casa,", p)
    p = re.sub(r"^(?:se|quando) (.+?) (?:resta|rimane) (acces[ao]|spent[ao]|apert[ao]|chius[ao]) (?:dopo|oltre) (?:la )?mezzanotte(?= |$)", r"a mezzanotte, ma solo se \1 e' \2,", p)
    p = re.sub(r"\b(?:manda|invia)(?:gli|le)? (?:una |un )?(?:notifica|messaggio) (?:a|per) ([a-z]{3,})\b(?! (?:con|che|dicendo|__msg__))", r"avvisa \1", p)
    p = re.sub(r"^ogni (primo|ultimo|\d{1,2})(?: giorno)? del mese (alle \S+)", r"\2, ma solo se e' il giorno \1 del mese,", p)
    p = re.sub(r"^(quando|se) (.+?) (?:e'|e) (acces[ao]|spent[ao]) (dopo le \d+(?:[:.]\d+)?|prima delle \d+(?:[:.]\d+)?|di notte)(?=$| (?:chiudi|apri|accendi|spegni|metti|manda|avvis|notific|avvert|ferma|abbassa|alza)\w*\b)", lambda x: "quando %s %s, ma solo %s," % (x.group(2), "si accende" if x.group(3).startswith("acces") else "si spegne", x.group(4)), p)
    p = re.sub(r"^(?:se|quando) ([a-z]+ (?:e'|e) (?:fuori|a casa|in casa)) e (?:la |il )?(porta|finestra|garage|cancello|portone)( \w+)? (?:e'|e) apert[oa](?=$| (?:chiudi|apri|accendi|spegni|metti|manda|avvis|notific|avvert|ferma|abbassa|alza)\w*\b)", r"quando la \2\3 si apre, ma solo se \1,", p)
    p = re.sub(r"\bnessuno (?:e'|e) (?:a|in) casa\b", "non c'e' nessuno in casa", p)
    p = re.sub(r"\bl'ultim[ao] (?:persona|di noi) (?:esce|e' uscit[ao]|lascia la casa)(?: di casa)?", "non c'e' piu nessuno in casa", p)
    p = re.sub(r"\bla prima persona (?:arriva|rientra|torna|entra)(?: a casa| in casa)?", "qualcuno arriva a casa", p)
    p = re.sub(r"(?<!non )\bmentre (?:io )?sono (?:via|fuori|fuori casa|fuori di casa)\b", ", ma solo se non sono a casa,", p)
    p = re.sub(r"\bc'e (?=(?:piu )?nessuno|qualcuno)", "c'e' ", p)
    # movimento: "rilevi movimento", "dopo 2 minuti senza movimento", "se non c'e' movimento per 5 minuti", "quando passa qualcuno"
    p = re.sub(r"\brilev(?:i|ate|iamo|a)\s+(?:del\s+|un\s+)?movimento\b", "rileva movimento", p)
    _st = r"(?:dell'|nell'|all'|dello|della|delle|degli|nella|alla|del|dei|nel|in|al)\s*([a-z]+)"
    def _dove(x):
        m_ = re.search(r"\b" + _st, x)
        return (" in " + m_.group(1)) if m_ and m_.group(1) in STANZE else ""
    p = re.sub(r"^((?:spegni|chiudi|abbassa)\s+.+?),?\s+(?:dopo|se passano)\s+(\d+\s+(?:second\w+|minut\w+|or[ae]))\s+senza\s+(?:nessun\s+)?movimento$",
               lambda m: "quando non c'e' piu movimento%s da %s, %s" % (_dove(m.group(1)), m.group(2), m.group(1)), p)
    p = re.sub(r"^((?:spegni|chiudi|abbassa)\s+.+?),?\s+se\s+non\s+c'e'?\s+(?:piu\s+)?movimento\s+(?:per|da)\s+(?:piu di\s+)?(\d+\s+(?:second\w+|minut\w+|or[ae]))$",
               lambda m: "quando non c'e' piu movimento%s da %s, %s" % (_dove(m.group(1)), m.group(2), m.group(1)), p)
    p = re.sub(r"^((?:accendi)\s+.+?)\s+quando\s+(?:passa|entra|arriva)\s+qualcuno\b(.*)$",
               lambda m: "quando c'e' movimento%s, %s%s" % (_dove(m.group(1)), m.group(1), m.group(2)) if _dove(m.group(1)) else m.group(0), p)
    p = re.sub(r"^quando\s+(?:passa|entra)\s+qualcuno,?\s+((?:accendi)\s+.+)$",
               lambda m: "quando c'e' movimento%s, %s" % (_dove(m.group(1)), m.group(1)) if _dove(m.group(1)) else m.group(0), p)
    p = re.sub(r"\bparto (?:da|di) casa\b", "esco di casa", p)
    p = re.sub(r"\b(parte|partono|e' partit[oa]) (?:da|di) casa\b", lambda x: "esce di casa" if x.group(1) == "parte" else "escono di casa" if x.group(1) == "partono" else "e' uscita di casa", p)
    p = re.sub(r"\b(?:controlla|verifica|guarda|vedi) (?:che|se) ((?:la |il |lo |l')?[\w' ]+?) (?:sia|e'|e) (?:chius[ao]|apert[ao]|acces[ao]|spent[ao]),? e se (?:e'|e|fosse|risulta) (apert[ao]|chius[ao]|acces[ao]|spent[ao])\b,?", r"se \1 e' \2", p)
    p = re.sub(r"\bmentre (piove|nevica|e' buio|fa buio|c'e' il sole|c'e il sole)", lambda x: ", ma solo se " + ("e' buio" if "buio" in x.group(1) else x.group(1)) + ",", p)
    p = re.sub(r"\bdopo mezzanotte\b(?! e prima)", "dopo le 0:00 prima dell'alba", p)
    p = re.sub(r"\b(?:qualcuno|una persona) (apre|chiude) ((?:la|il|lo) (?:porta|finestra|portafinestra|garage|cancello|portone)(?: (?:della|dello|dell'|del|di|d') ?\w+)?)", lambda x: "%s si %s" % (x.group(2), x.group(1)), p)
    p = re.sub(r"^(dopo l'alba|dopo il tramonto|prima dell'alba|prima del tramonto|dopo le \d{1,2}(?::\d{2})?|prima delle \d{1,2}(?::\d{2})?|dopo mezzanotte),? (quando|appena|se) ([^,]+?),? ((?:chiudi|apri|accendi|spegni|metti|manda|avvis|notific|ferma|abbassa|alza)\w*\b.*)$", r"\2 \3, \4, ma solo \1", p)
    p = re.sub(r"^se ((?:il|la|lo|l') ?\w+) (?:e'|e) (acces[ao]|spent[ao]|apert[ao]|chius[ao]) (quando [^,]+?),? (spegn|accend|apr|chiud)(?:ilo|ila|ili|ile)$", lambda x: "%s, ma solo se %s e' %s, %s %s" % (x.group(3), x.group(1), x.group(2), x.group(4) + "i", x.group(1)), p)
    p = re.sub(r"\b(quando|appena) (accendo|spengo|apro|chiudo) ((?:la|il|le|i|lo) [\w' ]+?)(?= (?:dopo|prima) | spegn| accend| abbassa| alza| chiudi| apri| metti| imposta| manda| avvis| ferma| e |,|$)", lambda x: "%s %s si %s" % (x.group(1), x.group(3), {"accendo": "accende", "spengo": "spegne", "apro": "apre", "chiudo": "chiude"}[x.group(2)]), p)
    p = re.sub(r"\b(quando|appena) ([\w' ]+?) (dopo (?:le \d{1,2}(?::\d{2})?|mezzanotte|il tramonto|l'alba)|prima (?:delle \d{1,2}(?::\d{2})?|dell'alba|del tramonto)) (si accende|si spegne|si apre|si chiude)", r"\1 \2 \4, \3,", p)
    p = re.sub(r"\bma solo (?=dopo il tramonto|dopo l'alba|prima dell'alba|prima del tramonto|dopo le \d|prima delle \d|dopo mezzanotte)", "", p)
    p = re.sub(r"^(dalle \S+ alle \S+) (se .+?) tieni (?:acces[aeio]|apert[aeio]) (.+)$", lambda x: "%s, %s %s %s" % (x.group(2), "apri" if re.search(r"tapparell|tend|serrand", x.group(3)) else "accendi", x.group(3), x.group(1)), p)
    p = re.sub(r"^(quando|se|appena) ((?!non c'e|c'e' qualcuno)(?:il |la |lo |l')?[\w' ]+? (?:tramonta|sorge|si accende|si spegne|si apre|si chiude|resta \w+ per \d+ \w+|scatta|suona|arriva|torna|esce|rientra)(?: a casa| di casa)?) e (c'e' qualcuno in casa|non c'e' (?:piu )?nessuno(?: in casa| a casa)?)(?=$| (?:chiudi|apri|accendi|spegni|metti|manda|avvis|notific|avvert|ferma|abbassa|alza)\w*\b)", r"quando \2, ma solo se \3,", p)
    p = re.sub(r"\b(non c'e'? (?:piu )?nessuno) in casa (da piu di \d+ (?:minut|or)\w+)", r"\1 a casa \2", p)
    p = re.sub(r"\b(non c'e'? (?:piu )?nessuno) (?:in|a) casa (?:da|per) (?!piu)(\d+ (?:minut|or)\w+)", r"\1 a casa da piu di \2", p)
    p = re.sub(r"^(?:se|quando) ((?:la |il |lo |l')[\w' ]+?) (?:e'|e) (acces[ao]|spent[ao]) e (non c'e' nessuno in casa|c'e' qualcuno in casa)", lambda x: "quando %s %s, ma solo se %s," % (x.group(1), "si accende" if x.group(2).startswith("acces") else "si spegne", x.group(3)), p)
    p = re.sub(r"\b(luci|luce|lampade|lampada|faretti) (salotto|soggiorno|cucina|camera|camera da letto|bagno|ingresso|corridoio|studio|garage|cameretta|giardino|terrazzo|balcone|taverna|mansarda|lavanderia|sala)\b(?! (?:di|del|della))", lambda x: "%s %s %s" % (x.group(1), "nella" if x.group(2) in ("cucina","camera","camera da letto","cameretta","taverna","mansarda","lavanderia","sala") else "nel" if x.group(2) not in ("ingresso","corridoio","garage") else "in", x.group(2)) if x.group(2) not in ("ingresso","corridoio","garage") else "%s in %s" % (x.group(1), x.group(2)), p)   # "luci salotto" = "luci in salotto"
    p = re.sub(r"\b(?:fai |far |fa' )?lampegg\w+", "accendi lampeggio", p)   # "fai lampeggiare le luci" = accendi con flash
    p = re.sub(r"\b(resta|rimane|restano|rimangono) (apert\w|acces\w|chius\w|spent\w) (\d+ (?:second|minut|or[ae]))", r"\1 \2 per \3", p)
    p = re.sub(r",? (?:ma )?(?:solo |soltanto )(?:di|durante la) notte\s*$", ", ma solo se e' buio", p)
    p = re.sub(r",? (?:ma )?(?:solo |soltanto )(?:di|durante il) giorno\s*$", ", ma solo se e' giorno", p)
    _vv = {"apro": "si apre", "riapro": "si apre", "chiudo": "si chiude", "richiudo": "si chiude", "accendo": "si accende", "spengo": "si spegne"}
    mo = re.search(r"\b(?:quando|appena|se) (?:io )?(apro|chiudo|richiudo|riapro|accendo|spengo) ((?:il|lo|la|l'|le|i|gli) ?[^,]+?)(?=,| (?:%s|metti|imposta|porta|riporta|rimanda|abbassa|alza|riduci|aumenta|avvisami|avvertimi|notificami|mandami|inviami)\b| e quando\b|$)" % _V, p)
    if mo:   # "quando apro la porta" = "quando la porta si apre"; "quando la richiudo" = la stessa cosa
        ogg = mo.group(2)
        p = p[:mo.start(1)] + ogg + " " + _vv[mo.group(1)] + p[mo.end():]
        p = re.sub(r"\b(quando|appena|se) (?:la|lo|le|li|l') ?(apro|chiudo|richiudo|riapro|accendo|spengo)\b", lambda m: "%s %s %s" % (m.group(1), ogg, _vv[m.group(2)]), p)
    p = re.sub(r"\b(?:abbassa|riduci|alza|aumenta|porta|regola)(?:re)? (le luci|la luce|i faretti|le lampade|la lampada|l'illuminazione)(?= .*?\bal \d+ ?(?:%|per ?cento))", r"imposta \1", p)   # "abbassa le luci al 30%" = imposta al 30%
    p = re.sub(r"\b((?:apri|chiudi|abbassa|alza|metti|porta)\b[^,]*?\b(?:tapparell|tend|serrand|veneziane)\w*[^,]*?) a meta\b", r"\1 al 50%", p)   # "apri le tapparelle a meta" = posizione 50
    p = re.sub(r"\b(resta|rimane|restano|e') sbloccat([ao])\b", r"\1 apert\2", p)
    p = re.sub(r"(?<!luce )(?<!luci )\b(?:la |il )?(?:porta|portone|basculante) (?:del |di |dello )?garage\b", "il garage", p)
    p = re.sub(r"\balle (\d{1,2}(?::\d{2})?) ((?:accendi|imposta|metti|porta) (?:la |le |il |i |l')[a-z' ]+?) al (\d{1,3}) ?(?:%|per ?cento) e alle (\d{1,2}(?::\d{2})?) al (\d{1,3}) ?(?:%|per ?cento)", r"alle \1 \2 al \3% e alle \4 \2 al \5%", p)
    p = re.sub(r"^se (non sono a casa|non c'e nessuno a casa|non c'e nessuno|la casa e vuota) e (?:inizia a piovere|piove|comincia a piovere)\b", r"quando inizia a piovere, ma solo se \1", p)
    p = re.sub(r"^se (?:il |la |lo )?((?:garage|cancello|portone|porta|finestra)(?: (?:del|della|dell'|di|d')\s*\w+)?) (?:e'|e|resta|rimane) apert[oa] (dopo le \d{1,2}(?::\d{2})?|prima delle \d{1,2}(?::\d{2})?|di notte)", r"quando \1 si apre \2", p)
    p = re.sub(r"\b(accendi|metti|imposta|porta|regola) (.+?) (al \d{1,3} ?(?:%|per ?cento)) e (alle? [\d:.]+|all'alba|al tramonto) (?:portala|portalo|portale|portali|mettila|mettilo|mettile|mettili|impostala|impostalo|regolala|regolalo) (al \d{1,3} ?(?:%|per ?cento))", r"\1 \2 \3 e \4 \1 \2 \5", p)
    _g = list(GIORNI_IT)
    def _range(x):
        a, b = _g.index(x.group(1)), _g.index(x.group(2))
        l = _g[a:b + 1] if a <= b else _g[a:] + _g[:b + 1]
        return "ogni " + " e ".join(l)
    p = re.sub(r"\bdal (%s) al (%s)\b" % ("|".join(_g), "|".join(_g)), _range, p)
    p = re.sub(r"^(?:modalita|scena|routine) [\w ]+?: ?", "scena: ", p)
    p = re.sub(r"\b(si (?:apre|chiude|accende|spegne|attiva)|scatta|rileva\w*) (?:ma )?solo (?=dopo le|prima delle|di notte|di giorno|dopo il tramonto|dopo l'alba)", r"\1 ", p)
    p = re.sub(r"^(.+?(?<!solo)(?<!anche)(?<!e)),? se ((?:\S+ ){1,4}(?:resta|rimane|restano) (?:acces|spent|apert|chius)\w+ (?:per|piu di|oltre) \d+ \w+|c'e' (?:una |un )?(?:perdita|fumo|gas|allagamento)(?: d'acqua)?|non c'e' (?:piu )?(?:movimento|nessuno)(?: in casa)?)$", r"quando \2, \1", p)
    p = re.sub(r"^(.+?(?<!solo)(?<!anche)(?<!e)),? se (la potenza .+? (?:e' sotto|e' sopra|scende sotto|supera|va sotto|va sopra) \d+ watt per \d+ \w+)$", r"quando \2, \1", p)
    p = re.sub(r"^se (?=la potenza .+? (?:e' sotto|e' sopra|scende sotto|supera) \d+ watt per \d+ )", "quando ", p)
    p = re.sub(r"^se (?=non c'e' (?:piu )?(?:movimento|nessuno|presenza)|l'(?:allarme|antifurto) (?:scatta|suona|si attiva)|qualcuno (?:entra|esce|arriva|rientra)|c'e' (?:una |un )?(?:perdita|fumo|gas|allagamento)|(?:\\S+ ){1,4}(?:resta|rimane|restano) (?:acces|spent|apert|chius)\\w+ per )", "quando ", p)
    p = re.sub(r"\b(?:la |il |l')?(lavatrice|lavastoviglie|asciugatrice|forno|boiler|scaldabagno|frigo\w*|congelatore) (?:consuma|assorbe) (meno|piu) di (\d+)", lambda x: "la potenza %s %s %s %s" % ("della" if x.group(1)[-1] == "a" or x.group(1).endswith("trice") else "del", x.group(1), "scende sotto" if x.group(2) == "meno" else "supera", x.group(3)), p)
    p = re.sub(r"\b(resta|rimane|resto|e') (acces[ao]|spent[ao]|apert[ao]|chius[ao]) (?:per )?(?:piu di|oltre|almeno) (\d+ (?:second|minut|or)\w+)", r"\1 \2 per \3", p)
    p = re.sub(r"^((?:%s)\w* )(.+?) dopo (\d+ (?:minut|second|or)\w+) che (?:e' stat[ao]|e stat[ao]|e'|e|si e'|si e) (acces[ao]|spent[ao]|apert[ao]|chius[ao])$" % _V, r"quando \2 resta \4 per \3, \1\2", p)
    p = re.sub(r"\bgiorn[oi] (feriali|lavorativi)\b", r"giorni \1", p)
    p = re.sub(r"\bogni giorni (feriali|lavorativi)\b", r"nei giorni \1", p)
    p = re.sub(r"\bogni giorno (feriale|lavorativo)\b", "nei giorni feriali", p)
    p = re.sub(r"\bdei giorni (feriali|lavorativi)\b", r"nei giorni \1", p)
    p = re.sub(r"\b(?:abbassa|alza|porta|regola)(?:re)? (la stufa|il termostato|il condizionatore|il riscaldamento|la caldaia|il climatizzatore|il radiatore) (a \d{1,2}(?:[.,]5)? gradi)", r"imposta \1 \2", p)
    p = re.sub(r"\b(?:quando|se) (.+?) sono (acces[ae]|spent[ae]|apert[ae]|chius[ae]) da (?:piu di |almeno |oltre )?(\d+ (?:minut|second|or)\w+)", lambda x: "quando %s restano %s per %s" % (x.group(1), x.group(2), x.group(3)), p)
    p = re.sub(r"\b(accendi|apri) ((?:(?!\bdal\b|\bdalle\b).)+?) (dal tramonto|dall'alba|dalle [\d:.]+) (?:alle|all'|fino alle|fino al) ([\d:.]+|alba|tramonto)\b", lambda x: "%s %s %s e alle %s %s %s" % ({"dal tramonto": "al tramonto", "dall'alba": "all'alba"}.get(x.group(3), "alle " + x.group(3).replace("dalle ", "")), x.group(1), x.group(2), x.group(4), {"accendi": "spegni", "apri": "chiudi"}[x.group(1)], x.group(2)), p)
    p = re.sub(r"\b(?:fuori|all'esterno) (?:fa|ci sono) (?:piu|più) di (\d+)(?: gradi)?", r"la temperatura esterna supera \1 gradi", p)
    p = re.sub(r"\b(?:fuori|all'esterno) (?:fa|ci sono) meno di (\d+)(?: gradi)?", r"la temperatura esterna scende sotto \1 gradi", p)
    p = re.sub(r"\b(al tramonto|all'alba) meno (\d+) (minut\w+|or\w+)", lambda x: "%s %s prima %s" % (x.group(2), x.group(3), "del tramonto" if "tramonto" in x.group(1) else "dell'alba"), p)
    p = re.sub(r"\b(al tramonto|all'alba) (?:piu|più) (\d+) (minut\w+|or\w+)", lambda x: "%s %s dopo %s" % (x.group(2), x.group(3), "il tramonto" if "tramonto" in x.group(1) else "l'alba"), p)
    p = re.sub(r"^((?:%s)\w* )(.+?) se (?:e'|e) (acces[ao]|spent[ao]|apert[ao]|chius[ao]) da (?:piu di |almeno |oltre )?(\d+ (?:minut|second|or)\w+)$" % _V, r"quando \2 resta \3 per \4, \1\2", p)
    p = re.sub(r"\b(?:se|quando) (.+?) (?:e'|e) (acces[ao]|spent[ao]|apert[ao]|chius[ao]) da (?:piu di |almeno |oltre )?(\d+ (?:minut|second|or)\w+)", r"quando \1 resta \2 per \3", p)
    p = re.sub(r"^(?:buonanotte|buon ?giorno|buonasera|buona notte)[ ,:]+", "", p)
    p = re.sub(r"\btra (?:la )?mezzanotte e le (\d{1,2}(?:[:.]\d{2})?)", r"dalle 0 alle \1", p)
    p = re.sub(r"\btra le (\d{1,2}(?:[:.]\d{2})?) e (?:la )?mezzanotte", r"dalle \1 alle 0", p)
    p = re.sub(r"^se (?=(?:(?:il |un )?sensore (?:di |dell')?\w+ )?(?:rileva|rilevano|segnala|scatta|suona|si attiva|si apre|si chiude|arriva|arrivo|esco|torno|rientro|premo)\b)", "quando ", p)
    p = re.sub(r"\bsi sblocca\b", "si apre", p)   # serratura sbloccata = serratura aperta (stato unlocked)
    p = re.sub(r"^(.+?) (\d+ (?:second\w|minut\w|or[ae])) dopo che (?:il movimento (?:e' )?(?:finito|finisce|cessa|smette)|non c'e' piu movimento)((?: (?:in|nel|nella|nell'|all'|al|alla) [^,]+?)?)((?:,? (?:ma )?solo .+)?)$",
               lambda m: "quando non c'e' piu movimento%s da %s, %s%s" % (m.group(3), m.group(2), m.group(1), m.group(4)), p)   # "spegni X 7 minuti dopo che il movimento e finito"
    p = re.sub(r"\b((?:quando|appena|se) [^,]+?) (?:e|ed) ((?:il|lo|la|l'|le|i|gli) [^,]+? (?:e'|e) (?:ancora |gia )?(?:acces|spent|apert|chius)[aoei])\b,? (?=(?:%s)\b)" % _V, r"\1, ma solo se \2, ", p)   # "quando X e la luce e accesa spegni Y": la seconda parte e una condizione
    p = re.sub(r"^se (torno|arrivo|rientro|esco|torna|arriva|rientra|esce)\b", r"quando \1", p)
    p = ore_lettere(p)
    p = re.sub(r"^(?:dai|ecco|allora|ok|senti|scusa|ciao|buongiorno|buonasera|per favore|per piacere|ti prego)\b[, ]*", "", p)
    p = re.sub(r"\b(?:tipo|diciamo|praticamente|cioe'?|magari|per favore|per piacere|per cortesia|ti prego|grazie(?: mille)?|mi raccomando|eh|insomma|quindi|ovviamente|semplicemente)\b,?", " ", p)
    p = " ".join(p.split())
    p = _luogo_dopo(p)
    for da, a_ in ((r"\bfammi sapere\b", "avvisami"), (r"\bfammi (accendere|spegnere|aprire|chiudere)\b", lambda m: {"accendere": "accendi", "spegnere": "spegni", "aprire": "apri", "chiudere": "chiudi"}[m.group(1)]),
                   (r"^(.*?\b(?:avvisami|notificami|avvertimi)(?: (?:sul|al) (?:mio )?(?:telefono|cellulare))?)\s+(?:alla |per la |la )?fine (?:del |della |dello )?(?:ciclo |lavaggio |programma )?(?:della |del )?(lavatrice|lavastoviglie|asciugatrice)\b", r"quando la \2 finisce \1"),
                   (r"\bun quarto d'ora\b", "15 minuti"), (r"\b(alle \d{1,2}) e un quarto\b", r"\1:15"), (r"\b(alle \d{1,2}) e tre quarti\b", r"\1:45"),
                   (r"\ball'una\b(?! e)", "alle 1:00"), (r"\bal calar del sole\b", "al tramonto"), (r"\bmentre\b", "solo se"), (r"\be (?:sono )?(?=dopo le \d)", " "), (r"\bcon scritto\b", "che"), (r"\bmezz'ora\b", "30 minuti"), (r"\ba mezzanotte e mezz[ao]\b", "alle 0:30"),
                   (r"\b(?:quando |appena |non appena )?(?:fa|si fa) buio\b(?= (?:accend|spegn|apr|chiud|alz|abbass))", "al tramonto"),
                   (r"\b(?:tranne|escluso|eccetto) (?:il |nel )?(?:weekend|fine settimana)\b", "nei giorni feriali"),
                   (r"\bfa(?:i|llo|lla) ripartire\b", "riavvialo"), (r"\bfai partire\b", "avvia"),
                   (r"\b(?:la mattina|di mattina|tutte le mattine)\b(?= alle)", " "),
                   (r"\b(?:tutte le sere|la sera|tutti i giorni|ogni giorno)\b(?= alle (?:1[3-9]|2[0-3])\b)", " "),
                   (r"\b(?:ogni giorno|tutti i giorni)\b", " "), (r"\b(?:pero|comunque)\b", " "),
                   (r"\b(?:tutte le sere|tutti i giorni|ogni giorno)(?= *$)", " ")):
        p = re.sub(da, a_, p)
    p = re.sub(r"\b(alle \d{1,2}(?:[:.]\d\d)?) (?:tutte le sere|tutti i giorni|ogni giorno)\b", r"\1", p)
    p = re.sub(r"\b(luce|luci)( (?:del|della|dell') ?\w+) e (?=(?:del|della|dell')\b)", r"\1\2 e le luci ", p)
    p = re.sub(r"\b((?:ri)?(?:accendi|spegni|apri|chiudi|avvia|ferma)) (?=(?:luci|tende|tapparelle|faretti)\b)", lambda m: m.group(1) + (" i " if p[m.end():].startswith("faretti") else " le "), p)
    p = re.sub(r"\b((?:ri)?(?:avvia|ferma)) (?=(?:robot|aspirapolvere)\b)", r"\1 il ", p)
    p = " ".join(p.split())
    # "se sono le 22 (e sono ancora aperte)": e un orario; chiudere cio che e gia chiuso non fa nulla
    ms = re.search(r"\bse sono le (\d{1,2}(?:[:.]\d\d)?)\b(?: e (?:le tende |le tapparelle )?sono (?:ancora )?(?:aperte|accese|accesi))?", p)
    if ms and re.search(r"\b(?:chiudi|spegni)\b", p):
        p = "alle %s %s" % (ms.group(1), (p[:ms.start()] + p[ms.end():]).strip(" ,"))
    p = re.sub(r"\bse (?:e'|e) mezzanotte\b", "a mezzanotte", p)
    if re.search(r"\balle\b|\ba mezzanotte\b", p):   # "spegni X a mezzanotte se e ancora accesa": inutile controllarlo
        for verbo_, stato_ in (("chiudi", "apert"), ("spegni", "acces")):
            if re.search(r"\b%s\b" % verbo_, p):
                p = re.sub(r"\s*\b(?:e |se )+(?:le tende |le tapparelle )?(?:e'|e|sono) (?:ancora )?%s[aoei]\b" % stato_, "", p)
        m_ = re.match(r"^(.*?) (a mezzanotte|alle \d{1,2}(?:[:.]\d\d)?)$", p)
        if m_ and " e " not in m_.group(1) and "quando" not in p:
            p = "%s %s" % (m_.group(2), m_.group(1))
    p = re.sub(r"\bun'ora\b", "1 ora", p)
    p = re.sub(r"\b(resta|rimane) (acces[ao]|apert[ao]) ((?:il |la |l').+?) per (?:piu' di |piu di |oltre |almeno )?(\d+) (second\w|minut\w|ora|ore)\b", r"\3 \1 \2 per \4 \5", p)
    p = re.sub(r"\bfa(?:i)? (?:tornare|rientrare) (il robot|l'aspirapolvere) (?:alla|in) base\b", r"riporta \1 alla base", p)
    if re.search(r"\b(?:robot|aspirapolvere)\b", p):
        p = re.sub(r"\b(?:rimanda|riporta|manda)(?:lo|la) (?:alla|in) base\b", "rimanda il robot alla base", p)
    p = re.sub(r"\bguardo la (tv|televisione)\b", r"accendo la \1", p)
    p = re.sub(r"\bescono tutti\b", "tutti escono", p)
    if re.search(r"\b(?:quando|appena)\b|\bse (?:rimane|resta)\b", p):
        p = re.sub(r"(?<!\d )\bdi sera\b", "di notte", p)
    chi_ = r"(?:torna qualcuno|rientra qualcuno|qualcuno (?:torna|rientra)|tutti escono)(?: a casa| in casa| di casa)?"
    m_ = re.match(r"^se (.+?) e (%s) (.+)$" % chi_, p)
    if m_:
        p = "quando %s %s se %s" % (m_.group(2), m_.group(3), m_.group(1))
    m_ = re.match(r"^(avvisami|avvertimi|mandami una notifica) se (%s) e (.+)$" % chi_, p)
    if m_:
        p = "quando %s %s se %s" % (m_.group(2), m_.group(1), m_.group(3))
    m_ = re.match(r"^(?!se\b|quando\b)(.+?) se (%s)$" % chi_, p)
    if m_:
        p = "quando %s %s" % (m_.group(2), m_.group(1))
    p = re.sub(r"^(avvisami|avvertimi|mandami una notifica) se (.*(?:fermat\w+|si ferma|bloccat\w+|ha finito.*|finisce.*|resta .*|rimane .*|%s))$" % chi_, r"quando \2 \1", p)
    p = re.sub(r"^(di notte )?se (.+? (?:resta|rimane) (?:acces|apert)[ao] per \d+ \w+) (.+)$", lambda m: "quando %s %s%s" % (m.group(2), m.group(1) or "", m.group(3)), p)
    p = " ".join(p.split())
    # "le tende di cucina e soggiorno" -> una frase completa per stanza
    r_ = "|".join(STANZE)
    prep = r"(?:(?:di|del|dello|della|delle|dei|dell'|in|nel|nella|nell') ?)"
    rx = r"\b(tende|tapparelle|serrande|luci|faretti)( %s(?:%s))(?:,| e) (%s)?(?=(?:%s)\b)" % (prep, r_, prep, r_)
    prima = None
    while prima != p:
        prima = p
        p = re.sub(rx, lambda m: "%s%s e %s %s %s" % (m.group(1), m.group(2), "i" if m.group(1) == "faretti" else "le", m.group(1), m.group(3) or "di "), p)
    return p


def ripeti_verbo(p):
    """"accendi X e le Y" -> "accendi X e accendi le Y": ogni micro-frase e completa (per le regole e per l'AI)."""
    if re.search(r"\b(?:tranne|eccetto|esclus\w+|ma non|volume|per \d+|per un|dopo \d+)\b|%|per ?cento|gradi", p):
        return p
    pezzi = re.split(r"([.;,]| poi )", p)
    for i, z in enumerate(pezzi):
        m = re.search(r"\b((?:ri)?(?:accendi|spegni|apri|chiudi)|alza|abbassa)\s", z)
        if m:
            coda = re.split(r"(\b(?:quando|appena|se)\b)", z[m.end():], maxsplit=1)
            if not re.search(r"\b(?:alle|all'|tramonto|alba|mezzanotte|mezzogiorno)\b", coda[0]):   # l'orario in fondo vale per tutto l'elenco
                testa = z[:m.end()]

                def _verbo(mm, testa=testa, coda0=coda[0]):   # il verbo piu vicino prima di "e la/le ..."
                    vs = re.findall(r"\b((?:ri)?(?:accendi|spegni|apri|chiudi)|alza|abbassa)\s", testa + coda0[:mm.start()])
                    return " e %s " % (vs[-1] if vs else m.group(1))
                coda[0] = re.sub(r" e (?=(?:il |lo |la |i |gli |le |l'))", _verbo, coda[0])
            pezzi[i] = z[:m.end()] + "".join(coda)
    return "".join(pezzi)


_AZIONE_IT = {"turn_on": "accendo", "turn_off": "spengo", "open_cover": "apro", "close_cover": "chiudo", "start": "avvio", "stop": "fermo",
              "lock": "blocco", "unlock": "sblocco", "set_temperature": "imposto la temperatura di", "volume_set": "regolo il volume di",
              "set_cover_position": "sposto", "toggle": "inverto", "return_to_base": "rimando alla base"}


def descrivi(azioni, casa):
    """Azioni in italiano semplice, per le proposte."""
    out = []
    for a in azioni:
        svc = str(a.get("action", "")).split(".")[-1]
        nomi = ", ".join(casa.nome(e) for e in _lista((a.get("target") or {}).get("entity_id")))
        dati = ", ".join("%s %s" % (k, v) for k, v in (a.get("data") or {}).items())
        out.append(" ".join(x for x in (_AZIONE_IT.get(svc, svc), nomi, "(%s)" % dati if dati else "") if x))
    return " + ".join(out)


_ESEMPI = {"evento": "\"la luce del corridoio resta accesa per 10 minuti\", \"il robot torna alla base\", \"Martina esce di casa\"",
           "condizione": "\"la TV e accesa\", \"c'e qualcuno in casa\", \"e buio\""}


def _due_eventi(testo, casa, io, avv):
    """'torno a casa e si apre la porta': due eventi uniti da 'e'. Non si sceglie in silenzio: si chiede quale fa partire l'automazione."""
    t = " ".join(testo.split()).strip(" ,")
    for m in re.finditer(r"\s+e\s+", t):
        a, b = t[:m.start()].strip(" ,"), t[m.end():].strip(" ,")
        if not a or not b:
            continue
        ok = []
        for x in (a, b):
            try:
                ok.append(bool(evento(x, casa, io, [])))
            except Domanda as d:
                ok.append(d.d.get("chiave") == "chi:io")   # manca solo sapere chi e "io": il pezzo e valido
            except Exception:
                ok.append(False)
        if all(ok):
            scelte = (("Parte quando: %s (se c'e qualcuno in casa)" % b, "%s, solo se c'e qualcuno in casa" % b),
                      ("Parte quando: %s (l'altro evento non conta)" % a, a),
                      ("Parte quando: %s (l'altro evento non conta)" % b, b))
            raise Domanda("riscrivi:" + t, "\"%s\": sono due eventi. Quale fa partire l'automazione?" % t,
                          [{"valore": {"testo": v}, "nome": n, "dettaglio": ""} for n, v in scelte], riscrivi=True)
    return None


def pezzo_ai(casa, tipo, testo, avv):
    """Evento o condizione non capiti dalle regole: li chiedo all'AI da soli; se non regge, chiedo all'utente solo questo pezzo."""
    testo = " ".join(testo.split()).strip(" ,")
    testo = re.sub(r"(?:\s+|,\s*)(?:e|ed|poi|e poi)$", "", testo).strip(" ,")  # "suona il campanello e" -> "suona il campanello"
    if not testo:
        return None
    out = casa.chiedi_pezzo(tipo, testo.replace("e'", "è")) if getattr(casa, "chiedi_pezzo", None) else None
    if out:
        out = rifai_entita(casa, testo, out, avv)
    if out:
        avv.append("\"%s\": capito con l'AI, controlla il riassunto" % testo.replace("e'", "è"))
        return out
    if casa.domande:
        raise Domanda("riscrivi:" + testo, "Questo pezzo non lo capisco: \"%s%s\". Riscrivi solo questo, per esempio %s." % ("quando " if tipo == "evento" else "se ", testo.replace("e'", "è"), _ESEMPI[tipo]), riscrivi=True)
    return None


def rifai_entita(casa, testo, out, avv):
    """Dell'entita proposta dall'AI tengo il tipo; la scelta la rifa Yamlic con le parole del pezzo.
    Uguale -> ok; diversa dello stesso tipo -> uso la mia; di un altro tipo -> scarto; dubbia -> domanda (dalla regola unica)."""
    import json as _j
    testo_out = _j.dumps(out)
    for e in sorted(set(re.findall(r'"([a-z_]+\.[a-z0-9_]+)"', testo_out))):
        if e.startswith(("input_number.", "input_select.", "input_text.", "input_datetime.", "number.", "select.", "text.", "update.", "tts.", "stt.", "event.")) and e in casa.by:
            return None   # impostazioni: non sono eventi ne condizioni; l'AI le ha inventate
        if e in ("zone.home", "sun.sun") or e.startswith(("person.", "weather.")) or e not in casa.by:
            continue
        ids, _ = bersagli(testo, casa, [])   # puo fare domanda se la scelta e dubbia
        if not ids or e in ids:
            continue
        if len(ids) == 1 and core._dom(ids[0]) == core._dom(e):
            avv.append("\"%s\": l'AI aveva scelto %s, uso %s" % (testo, casa.nome(e), casa.nome(ids[0])))
            testo_out = testo_out.replace('"%s"' % e, '"%s"' % ids[0])
        else:
            return None
    return _j.loads(testo_out)


_PASSATI = ((r"\bse (.+?) (?:e'|e) (?:finit|terminat)[oa]\b", r"quando \1 finisce"), (r"\bse (.+?) ha (?:finito|terminato)\b", r"quando \1 finisce"),
            (r"\bse sono (?:tornat|rientrat)[oa]\b", "quando torno"), (r"\bse sono arrivat[oa]\b", "quando arrivo"), (r"\bse sono uscit[oa]\b", "quando esco"),
            (r"\bse ([a-z]+) (?:e'|e) (?:tornat|rientrat)[oa]\b", r"quando \1 torna"), (r"\bse ([a-z]+) (?:e'|e) arrivat[oa]\b", r"quando \1 arriva"),
            (r"\bse ([a-z]+) (?:e'|e) uscit[oa]\b", r"quando \1 esce"),
            (r"\bse si (?:e'|e) (apert|chius|aces|acces|spent)[oa] (.+?)(?= (?:%s)\b|$)" % _V, lambda m: "quando si %s %s" % ({"apert": "apre", "chius": "chiude", "acces": "accende", "aces": "accende", "spent": "spegne"}[m.group(1)], m.group(2))),
            (r"\bse (.+?) si (?:e'|e) (apert|chius|acces|spent|fermat|bloccat)[oa]\b", lambda m: "quando %s si %s" % (m.group(1), {"apert": "apre", "chius": "chiude", "acces": "accende", "spent": "spegne", "fermat": "ferma", "bloccat": "blocca"}[m.group(2)])))


def passati(p):
    """"se la lavatrice e finita" = "quando la lavatrice finisce": vale solo se non c'e gia un quando o un orario."""
    if re.search(r"\b(?:quando|appena|ogni volta|alle|dalle|dopo le|prima delle)\b|tramonto|\balba\b|mezzanotte|mezzogiorno", p):
        return p
    for rx, a in _PASSATI:
        p = re.sub(rx, a, p, count=1)
    return p


def telefono(casa, chi, mob):
    """Il servizio notify del telefono di una persona (dal suo device_tracker), oppure domanda."""
    pers = [s for s in casa.states if core._dom(s["entity_id"]) == "person" and (s["entity_id"] == chi or _n(casa.nome(s["entity_id"])).split()[:1] == [chi]
            or _n(casa.nome(s["entity_id"])).startswith(chi))]
    trov = []
    for s in pers[:1]:
        for dt in (s.get("attributes") or {}).get("device_trackers") or []:
            obj = str(dt).split(".", 1)[-1]
            trov += [m for m in mob if m == "mobile_app_" + obj or obj in m]
        if not trov:
            nome = _n(casa.nome(s["entity_id"])).split()[0]
            trov = [m for m in mob if nome in m]
    trov = list(dict.fromkeys(trov))
    r = (casa.risposte.get("tel:" + chi) or {}).get("entita")
    if r:
        return str(r[0]).replace("notify.", "")
    if len(trov) == 1:
        return trov[0]
    if casa.domande:
        raise Domanda("tel:" + chi, "Su quale telefono avviso %s?" % chi.capitalize(), [{"valore": {"entita": ["notify." + m]}, "nome": m.replace("mobile_app_", "").replace("_", " "), "dettaglio": "notify." + m} for m in mob])
    return None


_SCENA = re.compile(r"^(?:crea(?:mi)? |fai(?:mi)? |imposta )?(?:la |una )?scena\s*(?P<nome>[a-z' ]*?)\s*(?::|,|\bche\b|\bcon\b|\bdove\b)\s*(?P<corpo>.+)$")
_TERZA = {"chiude": "chiudi", "spegne": "spegni", "accende": "accendi", "apre": "apri", "abbassa": "abbassa", "alza": "alza", "avvia": "avvia"}
_STATO_SCENA = {"turn_off": "off", "turn_on": "on", "close_cover": "closed", "open_cover": "open"}


def scena(prompt, casa, notify, io, chiedi):
    """"Scena cinema: chiudi le tende, spegni le luci del salotto e lascia accesa solo la striscia led" -> scena di HA."""
    p = " ".join(_n(prompt).split()).rstrip(" .!")
    m = _SCENA.match(p)
    if not m:
        return None
    nome = " ".join(m.group("nome").split()) or "nuova"
    corpo = re.sub(r"\b(%s)\b" % "|".join(_TERZA), lambda x: _TERZA[x.group(1)], m.group("corpo"))
    tieni = None
    mt = re.search(r"\s*(?:,|\be\b)?\s*lascia(?:ndo)? acces[aoei] (?:solo |soltanto )?(.+?)\s*$", corpo)
    if mt:
        tieni, corpo = mt.group(1), corpo[:mt.start()]
    r = _costruisci("alle 12:00 " + corpo, casa, notify, io, chiedi)
    if not r:
        if casa.domande:
            raise Domanda("riscrivi:" + corpo.strip(), "Scena %s: non ho capito cosa deve fare \"%s\". Riscrivi solo questo pezzo." % (nome, corpo.strip()), riscrivi=True)
        return None
    stati = {}
    for a in core._azioni_tutte(yaml.safe_load(r["yaml"]).get("actions")):
        dom, _, srv = a["action"].partition(".")
        st = _STATO_SCENA.get(srv)
        if not st or dom not in ("light", "switch", "cover", "media_player", "fan"):
            return None
        dati = dict(a.get("data") or {})
        pct = dati.pop("brightness_pct", None)
        if dati:   # colore, temperatura, durata...: la scena non sa scriverli, meglio non perderli in silenzio
            return None
        for e in _lista((a.get("target") or {}).get("entity_id")):
            stati[e] = {"state": st, "brightness": int(round(float(pct) * 255 / 100))} if pct is not None and dom == "light" else st
    if tieni:
        ids, resto = bersagli(tieni, casa, [])
        if not ids or _resto(resto):   # parole cercate anche nel codice dell'entita ("striscia" in light.striscia_luminosa)
            parole = [w for w in _resto(tieni) if len(w) > 2]
            cand = [e for e in casa.luci() if parole and all(re.search(r"\b%s" % re.escape(w), casa.testo(casa.by[e])) for w in parole)]
            ids = cand if len(cand) == 1 else ids if ids and not _resto(resto) else []
        if not ids:
            if not casa.domande:
                return None
            ids = scegli(casa, "ent:" + tieni, "Scena %s: quale luce resta accesa (\"%s\")?" % (nome, tieni), sorted(casa.luci(), key=casa.nome))
        for e in ids:
            stati[e] = "on"
    if not stati:
        return None
    cfg = {"name": "Scena " + nome.capitalize() if not nome.startswith("scena") else nome.capitalize(), "entities": stati}
    avv = ["e una SCENA: la attivi a mano o da un'automazione (scene.turn_on)"] + r["avvisi"]
    return {"yaml": yaml.dump(cfg, Dumper=_Dumper, allow_unicode=True, sort_keys=False, width=1000).rstrip("\n"), "avvisi": avv, "modello": r["modello"], "frase": prompt, "fisso": True, "scena": True}


def da_condizioni(cs):
    """"se A e B fai X": un trigger per ogni condizione che diventa vera. None se una non si sa trasformare."""
    out = []
    for c in cs:
        k = c.get("condition")
        if k == "numeric_state":
            out.append({"trigger": "numeric_state", **{x: c[x] for x in ("entity_id", "above", "below") if x in c}})
        elif k == "state" and c.get("entity_id") == "sun.sun":
            out.append({"trigger": "sun", "event": "sunset" if c["state"] == "below_horizon" else "sunrise"})
        elif k == "state":
            out.append({"trigger": "state", "entity_id": c["entity_id"], "to": c["state"]})
        else:
            return None
    return out


_PRESENZA = r"\b(?:simul\w+\b.*\bpresenza|presenza simulata|(?:random|a caso|casual\w*)\b.*\b(?:luc[ei])|luc[ei]\b.*\b(?:random|a caso|casual\w*))"


def presenza(prompt, casa):
    """Simulazione di presenza: le luci le sceglie sempre l'utente."""
    p = " ".join(_n(prompt).split())
    if not re.search(_PRESENZA, p) or not re.search(r"fuori|\bvia\b|vacanza|non (?:c'e|ci siamo|siamo)|nessuno|vuota|presenza", p):
        return None
    if re.search(r"\balle\b|\bdalle\b|tranne|ogni \d", p):
        return None
    scelta = (casa.risposte.get("presenza:luci") or {}).get("entita")
    if not scelta:
        if not casa.domande:
            return None
        raise Domanda("presenza:luci", "Quali luci accendo e spengo a caso quando non c'e nessuno?", _opz(casa, sorted(casa.luci(), key=casa.nome)), multi=True)
    scelta = [e for e in scelta if re.fullmatch(r"[a-z_]+\.[a-z0-9_]+", str(e))]
    cfg = {"alias": "Simulazione presenza", "mode": "single",
           "triggers": [{"trigger": "time_pattern", "minutes": "/20"}],
           "conditions": [{"condition": "numeric_state", "entity_id": "zone.home", "below": 1}, {"condition": "state", "entity_id": "sun.sun", "state": "below_horizon"}],
           "actions": [{"delay": {"minutes": "{{ range(0, 10) | random }}"}},
                       {"action": "homeassistant.toggle", "target": {"entity_id": "{{ [%s] | random }}" % ", ".join("'%s'" % e for e in scelta)}}]}
    avv = ["ogni 20-30 minuti circa cambio stato a una luce a caso tra: %s" % ", ".join(casa.nome(e) for e in scelta),
           "solo con casa vuota e quando e buio; al rientro le luci restano come sono"]
    return {"yaml": yaml.dump(cfg, Dumper=_Dumper, allow_unicode=True, sort_keys=False, width=1000).rstrip("\n"), "avvisi": avv, "modello": 0, "frase": prompt, "fisso": True}


_OPPOSTO = {"on": "off", "off": "on", "open": "closed", "closed": "open", "opening": "closed", "unlocked": "locked", "locked": "unlocked", "home": "not_home", "not_home": "home"}


def _ripeti(r, rep, casa, io):
    """"... ripetila ogni 5 minuti finche non la chiudo": azioni dentro un repeat/until con delay. Se non capisco la fine, niente (mai ignorarla)."""
    n, unita, fine = int(rep.group(1)), rep.group(2).lower(), _n(rep.group(3)).strip()
    cfg = yaml.safe_load(r["yaml"])
    trs = [t for t in cfg.get("triggers", []) if t.get("trigger") == "state" and t.get("entity_id")]
    ent = stato = None
    m1 = re.fullmatch(r"(?:la|lo|l')\s*(chiudo|apro|spengo|accendo)", fine)
    if m1 and len(trs) >= 1:
        ent = trs[0]["entity_id"]; to = trs[0].get("to")
        to = to[0] if isinstance(to, list) and to else to
        stato = _OPPOSTO.get(str(to))
    else:
        m2 = re.fullmatch(r"(apro|chiudo|accendo|spengo) (.+)", fine)
        if m2:
            verbo = {"apro": "si apre", "chiudo": "si chiude", "accendo": "si accende", "spengo": "si spegne"}[m2.group(1)]
            ev = evento("%s %s" % (verbo, m2.group(2)), casa, io, [])
            if ev:
                tr_ = ev[0][0] if isinstance(ev[0], list) else ev[0]
                if tr_.get("trigger") == "state" and tr_.get("entity_id"):
                    ent = tr_["entity_id"]; to = tr_.get("to")
                    stato = to[0] if isinstance(to, list) and to else to
    if not ent or not stato:
        return None
    az = list(cfg["actions"])
    ore = unita.startswith("or")
    cfg["actions"] = [{"repeat": {"sequence": az + [{"delay": {"hours" if ore else "minutes": n}}], "until": [{"condition": "state", "entity_id": ent, "state": str(stato)}]}}]
    r["yaml"] = yaml.dump(cfg, Dumper=_Dumper, allow_unicode=True, sort_keys=False, width=1000).rstrip("\n")
    r["avvisi"] = list(r.get("avvisi", [])) + ["ripeto ogni %d %s finche %s diventa %s; se riavvii Home Assistant il ciclo si interrompe" % (n, "ore" if ore else "minuti", casa.nome(ent), stato)]
    return r


def costruisci(prompt, states, notify=(), io="", chiedi=None, risposte=None, domande=False, memoria=None, pezzo=None):
    """Come _costruisci; con domande=True un pezzo dubbio diventa {"domanda": ...} invece di None."""
    casa = Casa(states)
    casa.risposte, casa.domande, casa.memoria = dict(risposte or {}), domande, dict(memoria or {})
    casa.chiedi_pezzo = pezzo
    rep = re.search(r"\s*,?\s*(?:e\s+)?(?:(?:ripetilo|ripetila|ripeti(?: l'avviso| la notifica)?)\s+)?ogni\s+(\d+)\s+(minut\w+|or[ae])\s+finch[eé]\s+non\s+(.+?)\s*[.!]*$", prompt.strip(), re.I)
    prompt_intero = prompt
    if rep:
        prompt = prompt.strip()[:rep.start()]
    try:
        if re.search(r"\s(?:tra|fra) \d+ (?:minut|second|or)\w*\s*$", prompt, re.I) and not re.search(r"\b(?:quando|appena|se|dopo|alle|al)\b", prompt, re.I):
            raise Domanda("riscrivi:relativo", "\"%s\" dipende da quando avvii l'automazione, e un'automazione parte da un evento. Scrivi l'orario preciso (\"alle 21:30 spegni la luce\") oppure l'evento (\"quando esco di casa, dopo 10 minuti spegni la luce\")." % " ".join(prompt.split()[-3:]), riscrivi=True)
        if re.match(r"\s*(?:tra|fra|entro) (?:\d+|un|mezz'ora|un'ora)\b", prompt, re.I) and re.search(r"(?:minut|second|\bor[ae]\b|mezz'ora|un'ora)", prompt[:30], re.I):
            raise Domanda("riscrivi:relativo", "\"%s\" dipende da quando avvii l'automazione, e un'automazione parte da un evento. Scrivi l'orario preciso (\"alle 21:30 spegni la luce\") oppure l'evento (\"quando esco di casa, dopo 10 minuti spegni la luce\")." % " ".join(prompt.split()[:3]), riscrivi=True)
        if re.search(r"\bprima (?:che (?:mi )?svegli\w*|della sveglia|di svegliarmi|che suoni la sveglia)", prompt, re.I):
            raise Domanda("riscrivi:sveglia", "Non so a che ora ti svegli e non posso saperlo prima. Riscrivi la frase con l'orario gia calcolato, per esempio: se ti svegli alle 7 e vuoi la stufa un'ora prima, \"alle 6 accendi la stufa\".", riscrivi=True)
        attesa_ev = None
        mw = re.search(r"^(.*?)[\s,]*(?:e\s+)?aspett\w+ che (.+?)[\s,]+(?:e\s+)?poi[\s,]+(.+)$", " ".join(_n(prompt).split()))
        if mw:
            # "quando si apre la porta aspetta che si chiuda e poi accendi la luce" = evento, attesa del secondo evento, azione
            w = mw.group(2)
            w = re.sub(r"\b(apr|chiud|accend|spegn)(a|ano)\b", lambda x: {"apr": "apre", "chiud": "chiude", "accend": "accende", "spegn": "spegne"}[x.group(1)], w)
            w = re.sub(r"^((?:la|il|lo|le|i|l')\s?[\w' ]+?) (apre|chiude|accende|spegne)$", r"\1 si \2", w)
            w = re.sub(r"^(apre|chiude|accende|spegne)\b", r"si \1", w)
            ms = re.fullmatch(r"si (apre|chiude|accende|spegne)", w)
            if ms:   # "si chiude" senza soggetto: e lo stesso del primo evento ("quando si apre la porta di casa ...")
                mo = re.search(r"\bsi (?:apre|chiude|accende|spegne) ((?:la|il|lo|le|i|l')\s?.+)$", mw.group(1))
                if mo:
                    w = mo.group(1) + " " + w
            prompt = (mw.group(1) + " " + mw.group(3)).strip()
            tmp_avv = []
            ev = evento(w, casa, io, tmp_avv)
            if not ev:
                raise Domanda("riscrivi:" + w, "Non ho capito cosa aspettare: \"%s\". Riscrivi questo pezzo (per esempio \"la porta si chiude\")." % w, riscrivi=True)
            attesa_ev = ev[0]
        r = presenza(prompt, casa) or scena(prompt, casa, notify, io, chiedi) or _costruisci(prompt, casa, notify, io, chiedi)
        if r and r.get("yaml") and attesa_ev:
            import yaml as _y
            blocco_w = _y.safe_dump({"x": [{"wait_for_trigger": [attesa_ev]}]}, sort_keys=False, allow_unicode=True).split("\n", 1)[1].rstrip("\n")
            r["yaml"] = r["yaml"].replace("\nactions:\n", "\nactions:\n" + blocco_w + "\n", 1)
            r["avvisi"].append("dopo il primo evento aspetto il secondo (wait_for_trigger); se non arriva mai, l'automazione resta in attesa")
        if r and r.get("yaml") and rep:
            r = _ripeti(r, rep, casa, io)
            if r:
                r["frase"] = prompt_intero.strip()
    except Domanda as d:
        return {"domanda": d.d}
    if r is None and domande and casa.pezzo:
        return {"domanda": Domanda("riscrivi:" + casa.pezzo, "Non ho capito \"%s\". Riscrivi questo pezzo con altre parole." % casa.pezzo.replace("e'", "è"), riscrivi=True).d}
    if r and r.get("yaml"):
        for e in sorted(set(re.findall(r"\b[a-z_]+\.[a-z0-9_]+\b", r["yaml"])) & set(casa.by)):
            if casa.by[e].get("state") == "unavailable":
                r["avvisi"].append("%s adesso e offline: l'automazione funzionera quando torna disponibile" % casa.nome(e))
    if r and casa.usata:
        r["avvisi"] += list(dict.fromkeys(casa.usata))
    return r


def _costruisci(prompt, casa, notify, io, chiedi):
    """Ritorna dict {yaml, avvisi, modello(n. micro-frasi chieste)} oppure None se la richiesta non e capita del tutto."""
    states, avv = casa.states, []
    originale = prompt.strip()
    p = " ".join(_n(originale).split()).rstrip(" .!")
    if not p or len(p) > 400:
        return None
    p = re.sub(r"^ricordami (alle \S+|(?:il|ogni) \w+ alle \S+) (?:di |che )(.+)$", r"\1 manda una notifica con scritto \2", p)
    p = re.sub(r"^ricordami (?:di |che )(.+?) ((?:il|ogni) \w+ alle \S+|alle \S+|ogni \w+)$", r"\2 manda una notifica con scritto \1", p)
    p = re.sub(r"^ricordami (alle \S+|(?:il|ogni) \w+ alle \S+) (.+)$", r"\1 manda una notifica con scritto \2", p)
    # il testo di notifiche/annunci non va spezzato: lo metto da parte
    testo_msg = None
    m = re.search(r"\b(?:%s|%s)\b[^,.;]*?\b(che dice|che recita|con scritto|con il testo|con testo|che|dicendo che|dicendo|:|di'|dimmi)\s+" % (_NOTIFICA, _ANNUNCIO), p)
    if m:
        coda = p[m.end():]
        stop = re.search(r"[.;]| e poi |, poi |,? e (?=(?:%s)\b|alle |quando )" % _V, coda)
        fine = m.end() + (stop.start() if stop else len(coda))
        om = messaggio(originale if not stop else originale[:len(originale)], r"(?:avvis|avvert|notific|annunc|manda|invia|dire)")
        grezzo = p[m.end():fine]
        if om and _n(om).startswith(grezzo[:12]):
            testo_msg = om[:len(grezzo)].rstrip(" .")
        testo_msg = testo_msg or (grezzo[:1].upper() + grezzo[1:])
        testo_msg = re.sub(r"\b(perche|poiche|finche|affinche|benche|anziche|ne|cosicche)'(?=\s|$|[.,!?])", lambda x: x.group(1) + "\u00e9", testo_msg, flags=re.I)
        testo_msg = re.sub(r"\be'(?=\s|$|[.,!?])", "\u00e8", testo_msg)
        testo_msg = re.sub(r"\bE'(?=\s)", "\u00c8", testo_msg)
        p = p[:m.start(1)] + " __msg__ " + p[fine:]
    m = re.search(r"\b(luce|tapparella|tenda)\b(?=.*\bquell[ae] (?:del|della|dell'|in))", p)
    if m:
        p = re.sub(r"\bquella (?=del|della|dell'|in )", m.group(1) + " ", p)
    p = ripeti_verbo(parlato(p))
    riscritta, applicate = False, set()
    for _ in range(4):   # pezzi riscritti dall'utente (ognuno una volta sola)
        for k, v in casa.risposte.items():
            if k in applicate:
                continue
            vecchio = k[9:] if k.startswith("riscrivi:") else k[6:] if k.startswith("pezzo:") else None
            nuovo = " ".join(_n(str((v or {}).get("testo") or "")).split()).rstrip(" .!")
            if vecchio and nuovo and k.startswith("riscrivi:") and re.search(r"\b(?:%s)\b" % _V, vecchio) and not re.search(r"\b(?:%s)\b|%s|%s" % (_V, _NOTIFICA, _ANNUNCIO), nuovo):
                nuovo = nuovo + " " + vecchio   # ha scritto solo quando: lo aggiungo alla frase
            if vecchio and nuovo and nuovo != vecchio and vecchio in p:
                p, riscritta = p.replace(vecchio, ripeti_verbo(parlato(nuovo)), 1), True
                applicate.add(k)
    p = passati(p)
    # "un po'", "qualche minuto", "poco dopo": un tempo senza numero non si indovina, si chiede
    mv = re.search(r"\b(?:(?:dopo|tra|fra|per|aspetta\w*|attendi) (?:un po'?|un pochino|un attimo|un momento|qualche (?:minut|second|or)\w+|poco)"
                   r"|(?:un po'?|un pochino|un attimo|un momento|qualche (?:minut|second|or)\w+|poco) (?:dopo|piu tardi)|tra poco|fra poco|piu tardi"
                   r"|un po'? (?=(?:%s)\b))" % _V, p)
    if mv:
        mt = mv.group(0).strip()
        dur = mt.startswith("per ")
        raise Domanda("riscrivi:" + mt, "\"%s\": quanto tempo? Non posso indovinarlo." % mt.replace("e'", "è"),
                      [{"valore": {"testo": ("per " if dur else "dopo ") + n_}, "nome": n_, "dettaglio": ""} for n_ in ("5 minuti", "10 minuti", "30 minuti", "1 ora")], riscrivi=True)
    casa.dest = None
    md_ = re.search(r"\s*\b(?:sul|al) (?:telefono|cellulare) (?:di|del|della) ([a-z]+)\b", p)
    if md_:
        casa.dest, p = md_.group(1), _togli(p, md_)
    md_ = re.search(r"\bavvisa(?:re)? ([a-z]{3,})\b", p)
    if md_ and md_.group(1) not in ("mi", "anche", "tutti"):
        casa.dest, p = md_.group(1), p[:md_.start()] + "avvisami" + p[md_.end():]
    frase_vera = p
    p = re.sub(r"\s*[,;.]?\s*\b(?:(?:e |ma )?altrimenti|se no|in caso contrario)\b\s*,?\s*", ". __else__ ", p)
    ultimo_if = ramo_else = None
    if casa.domande:
        significato(p, casa)
        persone = [s_["entity_id"] for s_ in casa.states if core._dom(s_["entity_id"]) == "person"]
        if not io and len(persone) >= 2 and re.search(r"\b(?:esco|rientro|torno|arrivo|me ne vado|(?:non )?sono (?:a casa|in casa|fuori|via)|(?:non )?ci sono)\b", p) and not re.search(r"\b(?:qualcuno|tutti|nessuno|di [a-z]+o)\b", p):
            chi = (casa.risposte.get("chi:io") or {}).get("entita")
            if not chi:
                raise Domanda("chi:io", "Chi intendi con \"io\"?", _opz(casa, persone) + [{"valore": {"entita": ["zone.home"]}, "nome": "Tutti: quando la casa resta vuota o torna qualcuno", "dettaglio": ""}])
            io = chi[0] if chi[0] in persone else ""
    segs = [s.strip(" ,") for s in _TAGLIO.split(p) if s and s.strip(" ,")]
    rami, cur = [], {"tr": [], "cond": [], "az": []}
    giorni_tutti, sospese, ultimi, chieste = None, [], [], 0
    verbo_prec = None
    comandate = False
    apri_blocco = False
    blocco = None   # "se X, spegni ... e annuncia ...": le azioni che seguono restano dentro lo stesso if

    def chiudi():
        if cur["tr"] or cur["az"]:
            rami.append(dict(cur))

    for seg in segs:
        if seg.startswith("__else__"):
            seg = seg[8:].strip()
            if ultimo_if is None or "else" in ultimo_if or re.search(r"\b(?:se|quando|appena|alle)\b", seg):
                return None
            ramo_else = ultimo_if["else"] = []
            blocco, verbo_prec = None, verbo_prec
        casa.pezzo = seg if "__msg__" not in seg else ""
        eccez = None
        m = re.search(r"\b(?:tranne|eccetto|escluse?|escluso|esclusi|ma non)\b(.*)$", seg)
        if m:
            eccez, seg = m.group(1), seg[:m.start()].strip()
            if re.search(r"\b(%s)\b" % _V, eccez):
                return None
        attesa = durata_azione = None
        m = re.search(r"\b(?:dopo|(?:aspetta|attendi))\s+(\d+|un|una|mezz')\s*(second[oi]|minut[oi]|or[ae]|ora)\b(?!\s+(?:prima|dopo)\b)", seg)
        if m:
            attesa, seg = _durata(m.group(1), m.group(2)), _togli(seg, m)
        m = re.search(r"\bper\s+(\d+|un|una|mezz')\s*(second[oi]|minut[oi]|or[ae]|ora)\b", seg)
        va = re.search(r"\baccendi\w*", seg)
        if m and va and not (m.start() < va.start() and re.search(r"\b(?:quando|appena|se)\b", seg[:m.start()])) and not re.search(r"\b(?:quando|se|appena)\b[^,]*\bper\b(?![^,]*accendi)", seg[:m.start()] if False else ""):
            if not re.search(r"\b(?:resta|rimane)\b", seg):
                durata_azione, seg = _durata(m.group(1), m.group(2)), _togli(seg, m)
        trig, cond, giorni, seg = tempi(seg)
        seg = _luogo_dopo(seg)
        if giorni:
            giorni_tutti = giorni
        ev_cond = []
        # quando ...  (l'evento va fino al primo verbo di comando)
        m = re.search(r"\b(?:quando|appena|ogni volta che|non appena)\b\s*(.*)$", seg)
        if not m and not cur["tr"] and not trig and re.match(r"se\b", seg) and re.search(r"\b(?:resta|rimane|si (?:accende|spegne|apre|chiude))\b", seg):
            m = re.match(r"se\b\s*(.*)$", seg)
            if cond and re.search(r"\b(?:resta|rimane)\b", seg):
                avv.append("\"resta acceso dopo le...\": scatta solo quando la durata si completa nella fascia oraria. Se era gia acceso da prima non parte")
        if not m and not cur["tr"] and not trig and not rami and re.match(r"se\b", seg) and not re.search(r"\balle\b|tramonto|\balba\b|quando|mezzanotte|mezzogiorno", re.sub(r"\bdalle \d+ alle \d+", " ", p)):
            ms_ = re.match(r"se\s+((?:piove|rileva movimento.*?|(?:non )?c'e'? (?:piu )?movimento.*?))(?=\s+(?:accendi|spegni|apri|chiudi|alza|abbassa|avvia|avvisami|mandami)|$)", seg)
            if ms_:
                m = re.match(r"se\b\s*(.*)$", seg)
        if m:
            corpo = m.group(1)
            cmd = re.search(r"(?<!si )\b(?!(?:fermat[oa]|bloccat[oa]|apro|apre|chiudo|chiude|accendo|accende|spengo|spegne|avvio|avvia il ciclo)\b)(?:(?:%s|metti|imposta|riporta|rimanda)\b|%s|%s)" % (_V, _NOTIFICA, _ANNUNCIO), corpo)
            if cmd and re.match(r"si (?:accende|spegne|apre|chiude)", corpo):
                cmd = re.search(r"\b(?:(?:accendi|spegni|apri|chiudi|alza|abbassa|avvia|ferma|blocca|sblocca|metti|imposta)\w*|%s|%s)" % (_NOTIFICA, _ANNUNCIO), corpo)
            testo_ev = corpo[:cmd.start()] if cmd else corpo
            if "__msg__" in testo_ev:
                testo_ev = re.sub(r"\s*(?:,|\be\b)?\s*__msg__\s*", " ", testo_ev).strip()
                if not cmd:
                    corpo = corpo + " __msg__"
                    cmd = re.search(r"__msg__", corpo)
            ms = re.fullmatch(r"\s*si (accende|spegne|apre|chiude)\s*", testo_ev)
            prima_tr = [t_ for r_ in rami + [cur] for t_ in r_["tr"] if str(t_.get("entity_id", "")).startswith(("light.", "switch.", "media_player.", "cover.", "fan.", "binary_sensor."))]
            if ms and prima_tr:
                testo_ev = "si %s %s" % (ms.group(1), _n(casa.nome(prima_tr[-1]["entity_id"])))
                soggetto = prima_tr[-1]["entity_id"]
                stato = {"accende": "on", "spegne": "off", "apre": "open", "chiude": "closed"}[ms.group(1)]
                r = ({"trigger": "state", "entity_id": soggetto, "to": stato}, [])
            else:
                r = evento(testo_ev, casa, io, avv) or _due_eventi(testo_ev, casa, io, avv) or pezzo_ai(casa, "evento", testo_ev, avv)
            if not r:
                return None
            trs_ = r[0] if isinstance(r[0], list) else [r[0]]
            trig += trs_; ev_cond = r[1]
            ee = str(trs_[0].get("entity_id", "")) if trs_ else ""
            if ee.startswith(("light.", "switch.", "cover.", "media_player.", "fan.")) and not comandate:
                ultimi = [ee]
            seg = (seg[:m.start()] + " " + (corpo[cmd.start():] if cmd else "")).strip()
        if m:
            casa.contesto = [r_ for r_ in STANZE if re.search(r"\b%s\b" % r_, testo_ev)] or casa.contesto
        # se ... (condizione sui pezzi che seguono)
        m = re.search(r"\b(?:solo se|se|ma solo se|purche)\b\s+(.*)$", seg)
        if m:
            corpo = m.group(1)
            cmd = re.search(r"\b(?:(?:accendi|spegni|apri|chiudi|alza|abbassa|avvia|ferma|blocca|sblocca|metti|imposta)\w*|%s|%s)" % (_NOTIFICA, _ANNUNCIO), corpo)
            cs = condizioni(corpo[:cmd.start()] if cmd else corpo, casa, avv) or pezzo_ai(casa, "condizione", corpo[:cmd.start()] if cmd else corpo, avv)
            if not cs:
                return None
            prima = seg[:m.start()].strip()
            resto_seg = corpo[cmd.start():] if cmd else ""
            if not _resto(resto_seg) and not _resto(prima) and re.search(r"\bsolo se\b|\bpurche\b", m.group(0)) and cur["az"] and not trig:
                cur["cond"] += cs   # "accendi X, ma solo se Y, e poi...": la condizione riguarda quello gia detto
                continue
            prefisso = bool(_resto(resto_seg) or not _resto(prima))
            if prefisso:
                sospese += cs; seg = (prima + " " + resto_seg).strip()
                for c in reversed(cs):   # l'ultima condizione su un dispositivo e a cui si riferisce "spegnila / chiudile"
                    ee_ = c.get("entity_id") or (c.get("conditions") or [{}])[0].get("entity_id") or ""
                    ee_ = ee_ if isinstance(ee_, list) else [ee_]
                    if ee_ and str(ee_[0]).startswith(("light.", "switch.", "cover.", "media_player.", "fan.")):
                        ultimi = list(ee_)
                        break
            else:   # "spegni X se Y": la condizione vale per questa azione
                sospese += cs; seg = prima
            apri_blocco = apri_blocco or prefisso
        # nuovo quando => nuovo ramo
        if trig:
            blocco = None
            if cur["az"]:
                chiudi(); cur = {"tr": [], "cond": [], "az": []}
                sospese = sospese if not cur["az"] else []
            cur["tr"] += trig
        cur["cond"] += cond + ev_cond
        if not _resto(seg.replace("__msg__", "")) and eccez is None:
            if attesa:
                (blocco["then"] if blocco is not None else cur["az"]).append({"delay": attesa})
            if durata_azione:
                return None
            continue
        # azioni
        azioni = []
        mn = re.search(r"\b%s" % _NOTIFICA, seg)
        ma = re.search(r"\b%s\b" % _ANNUNCIO, seg)
        if mn:
            seg = _togli(seg, mn)
            txt = testo_msg if "__msg__" in seg else None
            seg = seg.replace("__msg__", " ")
            mob = sorted({str(n).replace("notify.", "", 1) for n in notify if str(n).replace("notify.", "", 1).startswith("mobile_app_")})
            srv = mob[0] if len(mob) == 1 else "notify"
            chi_ = casa.dest or (io if io.startswith("person.") and len(mob) > 1 else None)
            if chi_ and len(mob) > 1:
                srv = telefono(casa, chi_, mob) or srv
            if len(mob) != 1 and srv == "notify":
                avv.append("notifica: ho messo notify.notify, scegli il tuo telefono (notify.mobile_app_...)")
            if not txt:
                avv.append("testo della notifica scritto da Yamlic: cambialo se vuoi")
                txt = _testo_evento(cur["tr"], casa, originale)
            azioni.append({"action": "notify." + srv, "data": {"message": txt}})
            if _resto(seg):
                return None
        elif ma:
            seg = _togli(seg, ma)
            txt = testo_msg if "__msg__" in seg else None
            seg = seg.replace("__msg__", " ")
            sat = [s for s in casa.states if core._dom(s["entity_id"]) == "assist_satellite" and casa.vivo(s)]
            nominati = []
            for s_ in sat:   # "su Casa Voce": il nome del dispositivo senza "assist satellite"
                corto = re.sub(r"\s*assist(?:ente)?\s*satellite\s*$", "", " ".join(_n(casa.nome(s_["entity_id"])).split()))
                mm = re.search(r"\b(?:su|sul|sulla|con|da)?\s*(?:il |la |l')?%s\b" % re.escape(corto), seg) if corto else None
                if mm:
                    nominati.append(s_); seg = _togli(seg, mm)
            if not nominati:
                nominati = [s for s in sat if all(w in casa.testo(s) for w in _resto(seg)[:3])]
            if not txt and len(nominati) == 1:   # "annuncia su Casa Voce buongiorno a tutti": il resto e il testo
                resto_ = " ".join(seg.replace("__msg__", " ").split()).strip(" ,")
                resto_ = re.sub(r"^(?:e|ed)\s+", "", resto_)
                if resto_:
                    i_ = _n(originale).find(resto_)
                    txt = originale[i_:i_ + len(resto_)] if i_ >= 0 else resto_
                    txt, seg = txt[:1].upper() + txt[1:], ""
            if not txt or len(nominati) != 1:
                return None
            azioni.append({"action": "assist_satellite.announce", "target": {"entity_id": nominati[0]["entity_id"]}, "data": {"message": txt}})
        elif re.search(r"\b(?:apri|riapri|chiudi|richiudi)\b (?:il |la |lo )?(?:(?:portone|basculante|porta)(?: del)? )?garage\b|\b(?:apri|riapri|chiudi|richiudi)\b (?:il |lo )?(?:portone|basculante)\b", seg):
            cov = [s_["entity_id"] for s_ in casa.states if core._dom(s_["entity_id"]) == "cover" and casa.vivo(s_) and (casa.classe(s_) in ("garage", "garage_door") or re.search(r"garage|basculante|portone", casa.testo(s_)))]
            if len(cov) != 1:
                return None
            resto_ = re.sub(r"\b(?:apri|riapri|chiudi|richiudi|il|la|lo|portone|basculante|porta|del|garage|e|ed)\b", " ", seg)
            if _resto(resto_):
                return None
            azioni.append({"action": "cover." + ("open_cover" if re.search(r"\b(?:apri|riapri)\b", seg) else "close_cover"), "target": {"entity_id": cov[0]}})
        elif re.search(r"\ballarme\b", seg) and re.search(r"\b(?:inserisci|inserire|attiva|attivare|arma|armare|disinserisci|disinserire|disattiva|disattivare|disarma|disarmare)\b", seg):
            pan = [s_["entity_id"] for s_ in casa.states if core._dom(s_["entity_id"]) == "alarm_control_panel" and casa.vivo(s_)]
            if len(pan) != 1:
                return None
            spento = bool(re.search(r"\b(?:disinserisci|disinserire|disattiva|disattivare|disarma|disarmare)\b", seg))
            modo_ = "away" if re.search(r"\b(?:fuori|away|completo|totale)\b", seg) else "home" if re.search(r"\b(?:a casa|home|presenza)\b", seg) else "night" if re.search(r"\b(?:notte|night|notturn\w+)\b", seg) else None
            if not spento and not modo_:
                return None   # "inserisci l'allarme" senza modalita: meglio chiedere
            resto_ = re.sub(r"\b(?:inserisci|inserire|attiva|attivare|arma|armare|disinserisci|disinserire|disattiva|disattivare|disarma|disarmare|l|lo|la|il|allarme|in|modalita|di|a casa|home|presenza|fuori|away|completo|totale|notte|night|notturna|notturno|e|ed)\b", " ", seg)
            if _resto(resto_):
                return None
            avv.append("allarme: se il tuo pannello chiede un codice, aggiungi `code` all'azione")
            azioni.append({"action": "alarm_control_panel.alarm_disarm" if spento else "alarm_control_panel.alarm_arm_" + modo_, "target": {"entity_id": pan[0]}})
        elif re.search(r"\bmetti in pausa (?:il |l')?(?:robot|aspirapolvere)", seg):
            rb = [s_["entity_id"] for s_ in casa.states if core._dom(s_["entity_id"]) == "vacuum" and casa.vivo(s_)]
            if len(rb) != 1 or _resto(re.sub(r"\b(?:metti|in|pausa|robot|aspirapolvere)\b", " ", seg)):
                return None
            azioni.append({"action": "vacuum.pause", "target": {"entity_id": rb[0]}})
        elif re.search(r"\b(?:riporta|rimanda|manda|torna)\b.*\b(?:robot|aspirapolvere)\b.*\bbase\b", seg):
            rb = [s_["entity_id"] for s_ in casa.states if core._dom(s_["entity_id"]) == "vacuum" and casa.vivo(s_)]
            if len(rb) != 1 or _resto(re.sub(r"\b(?:riporta|rimanda|manda|robot|aspirapolvere|base)\b", " ", seg)):
                return None
            azioni.append({"action": "vacuum.return_to_base", "target": {"entity_id": rb[0]}})
        elif re.search(r"\bvolume\b", seg) and re.search(r"\d{1,3}", seg):
            mvol = re.search(r"\b(?:metti|imposta|porta|abbassa|alza|regola)\b", seg)
            mn_ = re.search(r"\b(?:al|a)\s+(\d{1,3})\s*(?:%|per ?cento)?", seg) or re.search(r"(\d{1,3})\s*(?:%|per ?cento)", seg)
            if not mvol or not mn_ or int(mn_.group(1)) > 100:
                return None
            resto = _togli(_togli(seg, mn_), mvol) if mn_.start() > mvol.start() else _togli(_togli(seg, mvol), mn_)
            parole = [w for w in _resto(resto) if w not in ("volume",)]
            cand = [s_["entity_id"] for s_ in casa.states if core._dom(s_["entity_id"]) == "media_player" and casa.vivo(s_)
                    and parole and all(re.search(r"\b%s\b" % w, casa.testo(s_)) for w in parole)]
            if len(cand) > 1 and casa.domande:
                cand = scegli(casa, "vol:" + " ".join(parole), "Di quale dispositivo regolo il volume?", cand)[:1]
            if len(cand) > 1:   # nome piu corto = quello detto
                avv.append("piu dispositivi per il volume (%s): controlla il bersaglio" % ", ".join(casa.nome(e) for e in cand))
                cand = sorted(cand, key=len)[:1]
            if not cand:
                return None
            azioni.append({"action": "media_player.volume_set", "target": {"entity_id": cand[0]}, "data": {"volume_level": int(mn_.group(1)) / 100}})
        elif re.search(r"\b(?:termostato|climatizzatore|condizionatore|riscaldamento)\b", seg) and re.search(r"\b(?:in )?modalita (?:di )?(?:caldo|freddo|raffrescamento|raffreddamento|riscaldamento|deumidific\w+|dry|heat|cool|auto|ventilazione)\b|\bin (?:caldo|freddo|raffrescamento|raffreddamento|deumidificazione|ventilazione)\b", seg):
            _modi = (("caldo", "heat"), ("riscaldamento", "heat"), ("heat", "heat"), ("freddo", "cool"), ("raffrescamento", "cool"), ("raffreddamento", "cool"), ("cool", "cool"),
                     ("deumidific", "dry"), ("dry", "dry"), ("ventilazione", "fan_only"), ("auto", "auto"))
            mm_ = re.search(r"(?:\bin )?(?:modalita (?:di )?)?\b(caldo|freddo|raffrescamento|raffreddamento|riscaldamento|deumidific\w+|dry|heat|cool|auto|ventilazione)\b", seg[re.search(r"\bmodalita\b|\bin (?:caldo|freddo|raffrescamento|raffreddamento|deumidificazione|ventilazione)\b", seg).start():])
            modo = next((v for k, v in _modi if mm_ and mm_.group(1).startswith(k)), None)
            mg = re.search(r"\b(?:a|ai|su)\s+(\d{1,2}(?:[.,]5)?)\s*(?:gradi|°c?)", seg)
            resto = seg
            if mm_:
                resto = _togli(resto, re.search(r"(?:\bin )?(?:modalita (?:di )?)?\b%s\b" % re.escape(mm_.group(1)), resto))
            if mg:
                resto = _togli(resto, re.search(r"\b(?:a|ai|su)\s+%s\s*(?:gradi|°c?)" % re.escape(mg.group(1)), resto))
            resto = re.sub(r"\b(?:accendi|attiva|imposta|metti|porta|regola)\b", " ", resto)
            ids, resto = apparecchi(resto, casa, avv)
            if not modo or not ids or _resto(resto):
                return None
            modi_ok = ((casa.by.get(ids[0]) or {}).get("attributes") or {}).get("hvac_modes")
            if modi_ok and modo not in modi_ok:
                avv.append("%s non ha la modalita %s (ha: %s)" % (casa.nome(ids[0]), modo, ", ".join(modi_ok)))
                return None
            azioni.append({"action": "climate.set_hvac_mode", "target": {"entity_id": ids[0]}, "data": {"hvac_mode": modo}})
            if mg:
                gr = float(mg.group(1).replace(",", ".")); gr = int(gr) if gr == int(gr) else gr
                azioni.append({"action": "climate.set_temperature", "target": {"entity_id": ids[0]}, "data": {"temperature": gr}})
        elif re.search(r"\b(?:termostato|climatizzatore|condizionatore|riscaldamento|stufa|caldaia|radiatore|pompa di calore)\b", seg) and re.search(r"\b(?:a|ai|su)\s+\d{1,2}(?:[.,]5)?\s*(?:gradi|°)", seg):
            mg = re.search(r"\b(?:a|ai|su)\s+(\d{1,2}(?:[.,]5)?)\s*(?:gradi|°c?)", seg)
            resto = _togli(seg, mg)
            mi_ = re.search(r"\b(?:imposta|metti|porta|regola)\b", resto)
            if not mi_:
                return None
            ids, resto = apparecchi(_togli(resto, mi_), casa, avv)
            if not ids or _resto(resto):
                return None
            gr = float(mg.group(1).replace(",", ".")); gr = int(gr) if gr == int(gr) else gr
            azioni.append({"action": "climate.set_temperature", "target": {"entity_id": ids[0]}, "data": {"temperature": gr}})
        else:
            if re.search(r"\b(?:metti|imposta)\b.*\b(?:luc\w*|lamp\w*|farett\w*|piantana)\b.*\bal\s+\d{1,3}\s*(?:%|per ?cento)", seg):
                seg = re.sub(r"\b(?:metti|imposta)\b", "accendi", seg)
            flash = bool(re.search(r"\blampeggio\b", seg))
            if flash:
                seg = re.sub(r"\s*\blampeggio\b", "", seg)
            colore = None
            if re.search(r"\b(?:luc\w*|lamp\w*|farett\w*|piantana|illuminazione)\b", seg) and not re.search(r"condizionator|clima|termostat|stuf|caldai|riscald|raffresc", seg):
                _w = lambda m: not any(m.group(1) in _n(casa.nome(x)) for x in casa.by)   # se una luce si chiama "rossa" e il nome, non il colore
                mk = re.search(r"\b(?:a|di|su)\s+(\d{4})\s*(?:k|kelvin)\b", seg)
                mf = re.search(r"\b(?:bianc[oa] )?(calda|caldo|fredda|freddo|neutra|neutro)\b", seg)
                mc = re.search(r"\b(ross[oa]|verd[ei]|blu|azzurr[oa]|giall[oa]|aranci\w*|viola|rosa|bianc[oa])\b", seg)
                if mk:
                    colore = {"color_temp_kelvin": int(mk.group(1))}; seg = _togli(seg, mk)
                elif mf and _w(mf):
                    k = {"calda": 2700, "caldo": 2700, "fredda": 6500, "freddo": 6500, "neutra": 4000, "neutro": 4000}[mf.group(1)]
                    colore = {"color_temp_kelvin": k}; seg = _togli(seg, mf)
                    avv.append("\"%s\": uso %d K (cambialo se vuoi una temperatura diversa)" % (mf.group(1), k))
                elif mc and _w(mc) and not mc.group(1).startswith("bianc"):
                    rgb = {"ross": (255, 0, 0), "verd": (0, 200, 0), "blu": (0, 0, 255), "azzu": (0, 170, 255), "gial": (255, 200, 0),
                           "aran": (255, 120, 0), "viol": (150, 0, 255), "rosa": (255, 105, 180)}
                    colore = {"rgb_color": list(next(v for k_, v in rgb.items() if mc.group(1).startswith(k_)))}; seg = _togli(seg, mc)
                elif mc and _w(mc):
                    colore = {"color_temp_kelvin": 4000}; seg = _togli(seg, mc)
                    avv.append("\"bianco\": uso 4000 K (neutro)")
                if colore:
                    seg = re.sub(r"\b(?:metti|imposta|cambia|porta)\b", "accendi", seg)
            mv = re.search(r"\b(%s)\b" % _V, seg)
            if mv:
                parola = mv.group(1)
                base = next((k for k in sorted(VERBI, key=len, reverse=True) if parola.startswith(k)), None)
                if base is None:   # verbo riconosciuto ma senza servizio (es. "disattiva" fuori dall'allarme): non so farlo
                    return None
                verbo = VERBI[base]
                verbo_prec = verbo
                resto = _togli(seg, mv)
                anafora = bool(re.search(r"(?:la|lo|le|li)$", parola)) and parola not in ("apri",)
            elif verbo_prec and eccez is None:
                verbo, resto, anafora = verbo_prec, seg, False
            elif eccez is not None and not _resto(seg) and cur["az"]:
                return None
            else:
                verbo = None
            if verbo is None:
                return None
            lum = None
            ml = re.search(r"\bal\s+(\d{1,3})\s*(?:%|per ?cento)", resto)
            if ml:
                lum, resto = int(ml.group(1)), _togli(resto, ml)
            ids, resto = bersagli(resto, casa, avv, verbo)
            if ids == [] and anafora and ultimi:
                ids = list(ultimi)
            if not ids or _resto(resto):
                # il pezzo non e capito: lo chiedo al modello, da solo
                frase = " ".join((parola if mv else "") .split() + [seg if not mv else _togli(seg, mv)]).strip()
                frase = frase.replace("e'", "è")
                modi = _resto(resto or "")
                if casa.domande and modi and all(w in _MODI for w in modi):
                    senza = " ".join(w for w in casa.pezzo.split() if w not in _MODI)
                    raise Domanda("riscrivi:" + casa.pezzo, "Non so fare \"%s\". Continuo senza?" % " ".join(modi),
                                  [{"valore": {"testo": senza}, "nome": "Si, senza \"%s\"" % " ".join(modi), "dettaglio": ""}], riscrivi=True)
                cosa_ = "pezzo:" + " ".join(_resto(resto or frase))
                risp = casa.risposte.get("pezzo:" + frase) or {}
                if not risp and casa.domande and eccez is None and not anafora and not _PESANTI.search(" ".join(_resto(resto or ""))):
                    ric = ricordata(casa, cosa_, set(e_ for e_ in casa.by if core._dom(e_) in _DOM_VERBO.get(verbo, ())))
                    if ric:
                        risp = {"entita": ric}
                if risp.get("azioni"):
                    fatte, ids = risp["azioni"], None
                elif risp.get("entita"):
                    ids = [e for e in risp["entita"] if e in casa.by]
                    if not ids:
                        return None
                    avv.append("\"%s\": bersaglio scelto da te%s" % (frase, "; parole ignorate: " + " ".join(_resto(resto)) if _resto(resto) else ""))
                    fatte, resto = None, ""
                else:
                    fatte = chiedi(frase) if chiedi and not anafora and eccez is None else None
                    if casa.domande:   # non decido io: propongo
                        opz = []
                        if eccez is None and not anafora and not _PESANTI.search(" ".join(_resto(resto or ""))):
                            opz += _opz(casa, candidati(casa, frase, verbo))
                        if fatte and plausibile(fatte, frase):
                            opz.append({"valore": {"azioni": fatte}, "nome": "Proposta AI: " + descrivi(fatte, casa), "dettaglio": ""})
                        if opz:
                            raise Domanda("pezzo:" + frase, "Non ho capito \"%s\". Cosa intendi?" % frase, opz, multi=True, riscrivi=True, ricorda=cosa_ if _resto(resto or "") else "")
                        return None
                    if not fatte:
                        return None
                    chieste += 1
                    avv.append("\"%s\": azione scritta dall'AI, controllala" % frase)
                    ids = None
                if ids is None:
                    azioni += fatte
                    ultimi = [e for a in fatte for e in _lista((a.get("target") or {}).get("entity_id"))]
            if ids is not None:
                if eccez is not None:
                    ids = escludi(ids, eccez, casa, avv)
                    if not ids:
                        return None
                    eccez = None
                ultimi = ids
                comandate = True
                per_dom = {}
                for e in ids:
                    per_dom.setdefault(core._dom(e), []).append(e)
                for d, es in per_dom.items():
                    if d in ("switch", "fan") and verbo in ("start", "stop"):
                        srv = "turn_on" if verbo == "start" else "turn_off"
                    elif verbo in ("start", "stop"):
                        if d != "vacuum":
                            return None
                        srv = verbo
                    elif verbo in ("lock", "unlock"):
                        if d != "lock":
                            return None
                        srv = verbo
                    elif d == "lock":
                        if verbo != "close_cover":   # "apri la serratura" resta da scrivere a mano: sblocco solo se detto "sblocca"
                            return None
                        srv = "lock"
                    elif d == "vacuum":
                        if verbo != "turn_on":
                            return None
                        srv = "start"
                    elif d == "cover":
                        srv = {"turn_on": "open_cover", "turn_off": "close_cover"}.get(verbo, verbo)
                    elif verbo in ("turn_on", "turn_off"):
                        srv = verbo
                    else:
                        return None
                    a = {"action": "%s.%s" % (d, srv), "target": {"entity_id": es[0] if len(es) == 1 else es}}
                    if flash:
                        if d != "light":
                            return None
                        a["data"] = {"flash": "long"}
                    if colore:
                        if d != "light" or srv != "turn_on":
                            return None
                        for e_ in es:
                            md_ = (casa.by[e_].get("attributes") or {}).get("supported_color_modes")
                            if md_ is not None and not (set(md_) & ({"hs", "xy", "rgb", "rgbw", "rgbww"} if "rgb_color" in colore else {"color_temp", "hs", "xy", "rgb", "rgbw", "rgbww"})):
                                avv.append("%s non supporta %s" % (casa.nome(e_), "il colore" if "rgb_color" in colore else "la temperatura colore"))
                                return None
                        a["data"] = dict(a.get("data") or {}, **colore)
                    if lum is not None and d == "cover" and ((srv == "close_cover" and lum >= 100) or (srv == "open_cover" and lum <= 0)):
                        return None   # "chiudi al 100%": ambiguo (100 in HA = aperta), meglio chiedere
                    if lum is not None and d == "cover" and 0 <= lum <= 100:   # "chiudi le tapparelle al 30%" = posizione 30
                        a = {"action": "cover.set_cover_position", "target": a["target"], "data": {"position": lum}}
                        avv.append("tapparelle/tende al %d%%: e la posizione (0 = chiusa, 100 = aperta)" % lum)
                    elif lum is not None:
                        if d != "light" or srv != "turn_on":
                            avv.append("luminosita %d%% non applicabile a %s (e un interruttore)" % (lum, ", ".join(casa.nome(e) for e in es)))
                        else:
                            a["data"] = dict(a.get("data") or {}, brightness_pct=lum)
                    azioni.append(a)
        if eccez is not None:
            return None
        if attesa:
            azioni = [{"delay": attesa}] + azioni
        if durata_azione:
            accese = [a for a in azioni if a.get("action", "").endswith(".turn_on")]
            if not accese:
                return None
            azioni += [{"delay": durata_azione}] + [{"action": a["action"].replace("turn_on", "turn_off"), "target": a["target"]} for a in accese]
        md = re.search(r"\bper\s+(\d+)\s*(second|minut|or)", seg)
        if md:
            return None
        if ramo_else is not None:
            if sospese:
                return None
            ramo_else += azioni
        elif sospese:
            nuovo = {"if": sospese, "then": azioni}
            ultimo_if = nuovo
            cur["az"].append(nuovo); sospese = []
            blocco = nuovo if apri_blocco else None
            apri_blocco = False
        elif blocco is not None:
            blocco["then"] += azioni
        else:
            cur["az"] += azioni
    casa.pezzo = ""
    chiudi()
    if ramo_else is not None and not ramo_else:
        return None
    if not sospese and len(rami) == 1 and not rami[0]["tr"] and len(rami[0]["az"]) == 1 and set(rami[0]["az"][0]) == {"if", "then"}:
        blocco_se = rami[0]["az"][0]
        trs = da_condizioni(blocco_se["if"])
        if trs:
            rami[0] = {"tr": trs, "cond": rami[0]["cond"] + (blocco_se["if"] if len(trs) > 1 else []), "az": blocco_se["then"]}
            avv.append("non hai detto quando controllare: parte appena la condizione diventa vera")
    if casa.domande and rami and not sospese and all(not r["tr"] and r["az"] for r in rami):
        raise Domanda("riscrivi:" + frase_vera, "Quando deve succedere? (puoi anche scrivere l'orario, es. \"alle 20\")",
                      [{"valore": {"testo": v + frase_vera}, "nome": n, "dettaglio": ""} for v, n in
                       (("al tramonto ", "Al tramonto"), ("all'alba ", "All'alba"), ("quando torna qualcuno a casa ", "Quando qualcuno torna a casa"), ("scena: ", "Crea una scena da attivare a mano"))], riscrivi=True)
    if sospese or not rami or any(not r["tr"] or not r["az"] for r in rami):
        return None
    cfg = {"alias": originale if len(originale) <= 60 else originale[:59].rsplit(" ", 1)[0] + "…", "mode": "single"}
    if len(rami) == 1:
        cfg["triggers"] = rami[0]["tr"]; cfg["conditions"] = list(rami[0]["cond"]); cfg["actions"] = rami[0]["az"]
    else:
        trs, scelte = [], []
        for i, r in enumerate(rami, 1):
            for t in r["tr"]:
                trs.append(dict(t, id="ramo%d" % i))
            scelte.append({"conditions": [{"condition": "trigger", "id": "ramo%d" % i}] + r["cond"], "sequence": r["az"]})
        cfg["triggers"] = trs; cfg["conditions"] = []; cfg["actions"] = [{"choose": scelte}]
        cfg["mode"] = "queued"
    if any("delay" in n for r in rami for n in r["az"] + [x for a in r["az"] for x in a.get("then", [])]):
        cfg["mode"] = "restart"
    if giorni_tutti:
        cfg["conditions"].append({"condition": "time", "weekday": giorni_tutti})
        if len(rami) > 1:
            avv.append("i giorni indicati valgono per tutta l'automazione, anche per gli altri orari")
    y = yaml.dump(cfg, Dumper=_Dumper, allow_unicode=True, sort_keys=False, width=1000).rstrip("\n")
    return {"yaml": y, "avvisi": avv, "modello": chieste, "frase": frase_vera if riscritta else originale}


def _testo_evento(tr, casa, originale):
    t = tr[0] if tr else {}
    e = t.get("entity_id", "")
    if t.get("trigger") == "numeric_state" and ("lavatrice" in e or "lavastoviglie" in e or "asciugatrice" in e):
        return "%s: ciclo finito" % casa.nome(e).rsplit(" ", 1)[0]
    if t.get("trigger") == "numeric_state" and t.get("attribute") == "temperature" and e.startswith("weather."):
        return "Temperatura esterna: %s %s °C" % ("sotto" if "below" in t else "sopra", t.get("below", t.get("above")))
    if t.get("trigger") == "numeric_state" and e and e != "zone.home" and ("below" in t or "above" in t) and e in casa.by:
        u = (casa.by[e].get("attributes") or {}).get("unit_of_measurement", "")
        v = t.get("below", t.get("above"))
        return "%s: %s %s%s" % (casa.nome(e), "sotto" if "below" in t else "sopra", v, (" " + u) if u and u != "%" else u)
    if e == "zone.home":
        return "Casa vuota" if "below" in t else "Qualcuno e tornato a casa"
    if t.get("trigger") == "state" and isinstance(t.get("to"), str) and t.get("for"):
        d = t["for"]
        n = casa.nome(e)
        if t["to"] in ("locked", "unlocked"):
            return "%s %s da %s" % (n, "sbloccata" if t["to"] == "unlocked" else "bloccata",
                                  " ".join("%s %s" % (v, {"minutes": "minuti", "seconds": "secondi", "hours": "ore"}[k]) for k, v in d.items()))
        _un = lambda k, v: ({"minutes": ("minuto", "minuti"), "seconds": ("secondo", "secondi"), "hours": ("ora", "ore")}[k][0 if v == 1 else 1])
        _dur = " ".join("%s %s" % (v, _un(k, v)) for k, v in d.items())
        if e.startswith(("light.", "switch.")) and t["to"] in ("on", "off"):
            return "%s %s da %s" % (n, "acceso" if t["to"] == "on" else "spento", _dur)
        if e.startswith("cover.") and t["to"] in ("open", "closed"):
            return "%s %s da %s" % (n, "aperto" if t["to"] == "open" else "chiuso", _dur)
        if t["to"] in ("on", "off") and re.search(r"\b(porta|finestra|garage|sportello|cancello|portone|basculante)\b", n.lower()):
            return "%s %s da %s" % (n, ("aperta" if re.search(r"\b(porta|finestra)\b", n.lower()) else "aperto") if t["to"] == "on" else ("chiusa" if re.search(r"\b(porta|finestra)\b", n.lower()) else "chiuso"),
                                  " ".join("%s %s" % (v, {"minutes": "minuti", "seconds": "secondi", "hours": "ore"}[k]) for k, v in d.items()))
        return "%s: %s da %s" % (casa.nome(e), {"on": "stato acceso", "off": "stato spento", "open": "stato aperto", "closed": "stato chiuso"}.get(t["to"], t["to"]),
                               " ".join("%s %s" % (v, {"minutes": "minuti", "seconds": "secondi", "hours": "ore"}[k]) for k, v in d.items()))
    if t.get("trigger") == "state" and e in casa.by and t.get("to") in ("on", "open"):
        cl, n = casa.classe(casa.by[e]), casa.nome(e)
        testo_ = {"moisture": "Perdita d'acqua rilevata: %s", "smoke": "Fumo rilevato: %s", "gas": "Gas rilevato: %s", "motion": "Movimento: %s", "occupancy": "Presenza: %s"}.get(cl)
        if testo_:
            return testo_ % n
        if cl in ("door", "window", "garage", "garage_door", "gate", "opening") or e.startswith("cover."):
            return "%s: aperto" % n
    _o = re.sub(r"[ ,]*\b(?:avvisami|avvertimi|notificami|mandami una notifica)\b.*$", "", originale or "", flags=re.I)
    _o = re.sub(r"^\s*(?:(?:ogni \w+ |tutti i giorni |ogni giorno )?(?:alle|dopo le|prima delle) \d+(?:[:.]\d+)? )?(?:se|quando|appena)\s+", "", _o, flags=re.I)
    _o = re.sub(r"\be\b(?= (?:aperta|aperto|chiusa|chiuso|accesa|acceso|spenta|spento|buio|fuori|via|a casa|in casa)\b)", "\u00e8", _o)
    if _o.strip() and _o.strip() != (originale or "").strip():
        return "Yamlic: " + _o.strip()[:1].upper() + _o.strip()[1:100]
    return "Yamlic: " + originale[:100]


def _lista(x):
    return x if isinstance(x, list) else [x] if x else []


class _Dumper(yaml.SafeDumper):
    def ignore_aliases(self, data):
        return True
