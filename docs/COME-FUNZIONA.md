# Yamlic: come funziona

Yamlic (Yaml Intelligent Creator) e un add-on di Home Assistant: scrivi in italiano cosa vuoi e scrive l'automazione YAML usando le entita vere di casa tua. Progetto indipendente, non ufficiale e non affiliato a Home Assistant o Nabu Casa. Versione di prova: l'YAML va sempre controllato prima di usarlo.

## Cosa succede quando scrivi una frase
1. L'add-on legge entità e aree di Home Assistant.
2. Regole fisse, in casa, capiscono la frase a pezzi (quando, condizioni, cosa fare) e scelgono i dispositivi. Se qualcosa è ambiguo fanno una domanda.
3. Solo i pezzi non capiti vanno a un piccolo modello AI (Qwen2.5-Coder 1.5B o 0.5B, addestrati con LoRA): in casa (modo locale) o sulla rete di nodi, se l'hai scelta al primo avvio.
4. La risposta dell'AI viene ricontrollata: dispositivi che la frase non nomina, servizi inesistenti, serrature e allarmi non richiesti vengono scartati.
5. Ti mostra un riassunto e l'YAML con gli avvisi. Non salva nulla da solo: `allow_create` è spento di default.

## Modello e rete
- Tre ruoli facoltativi per ogni installazione: cliente, nodo, smistatore. Solo connessioni in uscita (WebSocket su 443).
- Prima di uscire da casa nomi, entità, testi, email, telefoni e parole fuori dal vocabolario delle automazioni sono sostituiti da codici (`light.e1`, `_A1`, `$T1`) e rimessi a posto al ritorno. È pseudonimizzazione, non anonimato.
- La richiesta è cifrata dal cliente al nodo: lo smistatore non la legge; il nodo la decifra per rispondere. A volte la richiesta va a più di un nodo (se il primo è lento o per confrontare le risposte).
- Ogni richiesta usa un'identità nuova; lo smistatore vede l'indirizzo IP.

## Segnalare un errore
- **Segnala a Diego** (sotto "Non è giusto?") mostra prima esattamente cosa parte e lo invia solo dopo il tuo clic. È pseudonimizzata, non anonima: non scrivere dati personali nella nota. L'indirizzo IP non viene salvato.

## Limiti noti
Frasi vaghe ("fa freddo"), campanello e citofono, robot aspirapolvere, confronti di luminosità. L'YAML va sempre controllato prima di usarlo.

## Per sviluppatori
Codice in `yamlic/app/` (`core.py` selezione e regole, `server.py` pagina e API, `rete.py` rete). Si pubblica aumentando `version` in `yamlic/config.yaml`: GitHub Actions costruisce l'immagine `ghcr.io/diegog1981/yamlic:<versione>`.
