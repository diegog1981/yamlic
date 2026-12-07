# Yamlic

**Yaml Intelligent Creator**: scrivi cosa vuoi in italiano, Yamlic scrive l'automazione per Home Assistant con le entità vere di casa tua.

> **Versione alpha, solo per test.** Non tutte le automazioni funzionano: alcune frasi non le capisce, altre le capisce male. Controlla sempre il riassunto e lo YAML prima di usarli. Progetto indipendente, non ufficiale e non affiliato a Home Assistant o Nabu Casa.

## Come funziona
1. Scrivi la frase come la diresti a voce, per esempio "al tramonto chiudi le tende del salotto".
2. Yamlic la divide in pezzi (quando, condizioni, cosa fare) e gran parte la capisce da solo con regole che girano in casa tua.
3. I dispositivi li sceglie sempre Yamlic, leggendo le tue entità, le stanze e quello che gli hai detto in "La tua casa". Se due dispositivi sono simili ti chiede quale intendi.
4. Solo i pezzi che le regole non capiscono vanno a un piccolo modello AI. Quello che risponde viene ricontrollato: dispositivi che non c'entrano e comandi inesistenti vengono scartati; serrature e allarmi solo se li nomini tu.
5. Se qualcosa non è chiaro ti fa una domanda con i pulsanti.
6. Ti mostra un riassunto in italiano e lo YAML. Sa fare anche scene, notifiche sul telefono di una persona e annunci sugli assistenti vocali.

Non salva nulla da solo (opzione `allow_create` spenta).

## Installazione
[![Aggiungi il repository a Home Assistant](https://my.home-assistant.io/badges/supervisor_add_addon_repository.svg)](https://my.home-assistant.io/redirect/supervisor_add_addon_repository/?repository_url=https%3A%2F%2Fgithub.com%2Fdiegog1981%2Fyamlic)

1. Clicca il pulsante qui sopra (oppure Impostazioni > App/Add-on > Store > menu in alto a destra > Repository e incolla `https://github.com/diegog1981/yamlic`).
2. Installa "Yamlic" e avvialo.
3. Aprilo dalla barra laterale di Home Assistant (passa dal login di HA).
4. Apri "La tua casa" e rispondi alle domande; nelle opzioni imposta la tua persona (`io_person`).

## Rete o tutto in casa
Al primo avvio Yamlic ti chiede se usare la rete o restare solo in casa: **finché non scegli, non esce niente** (dalla 0.4.94).

- **Di base (`auto`)**: non scarica nessun modello. I pezzi che le regole non capiscono vanno a un nodo della rete (a volte a più di uno, se il primo è lento o per confrontare le risposte). Prima di partire vengono sostituiti da codici nomi, entità, persone, testi tra virgolette, email, numeri di telefono, indirizzi web e ogni parola che non fa parte del vocabolario delle automazioni (per esempio nomi di parenti, luoghi, negozi); restano in chiaro solo parole come "accendi", "luce", "salotto", "alle 21": è **pseudonimizzazione, non anonimizzazione**, e non garantisce di togliere ogni dato personale. Il contenuto è cifrato fino al nodo, ma il nodo lo decifra per rispondere e chi lo gestisce potrebbe registrarlo. Dalla 0.4.93 ogni richiesta usa un'identità crittografica nuova, quindi le richieste non sono collegabili tra loro dall'identità (lo smistatore vede comunque l'indirizzo IP, come ogni server).
- **Cosa si salva**: il codice di Yamlic non salva le richieste: lo smistatore vede solo dati cifrati e il nodo tiene il testo in memoria solo il tempo di rispondere. Chi gestisce un nodo però potrebbe modificare il codice e registrarle: per questo i nomi vengono sostituiti da codici prima di partire. Se non vuoi correre nemmeno questo rischio, usa Locale.
- **Tutto in casa (`locale`)**: metti "Dove far girare il modello" su `locale` e riavvia. Al primo avvio scarica il modello (circa 1 GB con `1.5b`, circa 400 MB con `0.5b`); poi la generazione resta in casa e Yamlic non contatta la rete (dalla 0.4.92). Servono almeno 4 core e 4 GB di RAM liberi con `1.5b`; il modello piccolo `0.5b` è pensato per macchine con meno risorse, così puoi tenere tutto in casa anche su hardware modesto. Nei nostri test (frasi nostre, non di utenti veri) i due modelli sono andati alla pari, ma sulle frasi molto strane il `1.5b` dovrebbe sbagliare meno. Per zero contatti anche all'avvio, spegni pure `usa_rete`.
- **Tuo server del modello**: imposta `llm_url` (e `llm_key`) per usare un tuo server llama.cpp.

Se ti interessano presenza in casa, allarmi e abitudini, usa `locale`.

## Nodo (facoltativo)
Con "Metti a disposizione il tuo server" acceso, il tuo server risponde alle richieste degli altri utenti con il modello: serve solo a distribuire la potenza di calcolo. Non addestra niente e lavora solo quando la macchina è libera. Riceve le frasi degli altri pseudonimizzate (codici al posto dei nomi conosciuti). Al primo avvio scarica il modello (circa 1 GB con `1.5b`, circa 400 MB con `0.5b`); servono almeno 4 core e 4 GB di RAM liberi con `1.5b`.

## Segnalazioni e addestramento
Quando un risultato è sbagliato puoi premere "Invia a Diego": parte solo se lo premi e dopo averti mostrato cosa invia. È pseudonimizzata, non anonima: dalla 0.4.93 anche la nota passa dalla sostituzione dei nomi conosciuti, ma non metterci comunque dati personali. L'indirizzo IP non viene salvato (dalla 0.4.92 del server di raccolta).
Non c'è addestramento automatico, né sui server degli utenti: le segnalazioni vengono controllate a mano, quelle scelte diventano esempi nuovi, il modello viene riaddestrato su un server separato e poi i nodi scaricano la versione nuova.

## Sicurezza della pagina
Dalla 0.4.92 Yamlic si apre dalla barra laterale (ingress) e passa dal login di Home Assistant. L'accesso diretto sulla porta 8099, senza password, è spento: si attiva solo con l'opzione `porta_diretta` e aprendo la porta. Non esporlo mai su internet.

## Opzioni principali
- `modo`: `auto`, `locale` (tutto in casa) o `rete`.
- `nodo`: metti a disposizione il tuo server (spento di default).
- `allow_create`: se acceso compare il pulsante per salvare in Home Assistant.
- `io_person`: la tua entità persona, così "quando esco" si riferisce a te.
- `model`: `0.5b` (più leggero, circa 400 MB) o `1.5b` (più preciso, circa 1 GB). Entrambi addestrati per Yamlic. Si scarica solo se il modello serve in casa.

## Licenza
Codice: MIT. Modello di base: Qwen2.5-Coder (licenza sulla pagina del modello su Hugging Face).
