# Addestramento del modello di Yamlic (v7)

Qui ci sono gli script, il dataset e la valutazione usati per il modello v7 (Qwen2.5-Coder 1.5B e 0.5B, LoRA). Servono per ripetere il processo e per criticarlo.

## Come è fatto il dataset
- **Frasi scritte male** (sinonimi, dialetto, refusi, "per favore", senza virgole) su cui le **regole di Yamlic falliscono**. La risposta giusta viene dalle regole stesse applicate alla stessa frase scritta bene. Quindi il modello impara anche i limiti delle regole.
- **Case finte** (`case_finte.py`), con nomi che si confondono ("Ingresso" e "Ingresso bagno").
- **Eventi che le regole non sanno fare** (lavatrice finita, batteria scarica, luminosità...), scritti da modelli di frase.
- **Pezzi** ("Quando ..., avvisami") e **modifiche** come le chiede l'add-on.
- Entità e nomi sono sostituiti da codici con la stessa funzione che usa l'add-on (`core.Anon`), così il formato di addestramento è quello di produzione.
- Nessun dato di utenti: tutto è generato. I nomi propri che comparivano in alcune frasi sono stati sostituiti da nomi generici prima della pubblicazione.

## File
- `genera_v7.py`, `genera_difficili_v7.py`, `case_finte.py`: generano gli esempi (servono i file dell'add-on in `../yamlic/app`).
- `anonimizza_v7.py`, `prepara_v7.py`: sostituzione dei nomi con i codici, bilanciamento (massimo 1.500 esempi per tipo).
- `train_lora_v7.py`: addestramento con Unsloth. `python train_lora_v7.py 1.5b` oppure `0.5b`. Rango LoRA 64; 1.5B: 2 epoche, 0.5B: 3 epoche; esporta il GGUF Q4_K_M.
- `valuta_v7.py`: misura quante risposte sono giuste.
- `train_v7.jsonl.gz` (78.251 esempi), `test_v7.jsonl.gz` (2.758), `test_v7_pulito.jsonl.gz` (2.688): decomprimi prima dell'uso.

## Come si valuta
`python valuta_v7.py <url llama.cpp> <chiave> 300 1 test_v7_pulito.jsonl`

Una risposta è giusta se ha gli stessi trigger, le stesse azioni (servizio ed entità) e le stesse entità nelle condizioni della risposta attesa; non basta che lo YAML sia valido.

## Risultati e limiti (da leggere)
Su 300 frasi del test: v6 56%, v7 1.5B 94%, v7 0.5B 94%.

- **Misura solo il modello**, chiamato direttamente: non include le regole né i controlli di Yamlic.
- **Il test non è indipendente dall'addestramento.** Viene dagli stessi generatori. In `test_v7.jsonl` una piccola percentuale delle frasi (circa il 2-3%) è identica a frasi di addestramento: `test_v7_pulito.jsonl` le toglie. Restano frasi molto simili con case diverse, che non abbiamo misurato.
- Sono frasi generate, non di utenti veri: sulle frasi reali il risultato sarà più basso. Considera il 94% un limite superiore.
- Le risposte attese vengono dalle regole: il modello non può superarle.
- Alcune frasi generate non hanno senso (per esempio "all'alba, ma solo dopo il tramonto").

Se trovi un errore o vuoi migliorare il dataset, apri una issue.
