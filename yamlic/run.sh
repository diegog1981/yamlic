#!/bin/bash
# Funziona in Home Assistant (opzioni da /data/options.json) e da solo (variabili YAMLIC_*).
set -eu
get() { python3 -c "import core;v=core.load_options().get('$1','');print(str(v).lower() if isinstance(v,bool) else v)"; }

LLM_URL=$(get llm_url)
NODO=$(get nodo)
USA_RETE=$(get usa_rete)
MODO=$(get modo)
NEED_MODEL=0
# il modello serve se fai da nodo, se scegli "locale" o se non usi la rete (e non hai un tuo server del modello)
if [ -z "$LLM_URL" ]; then
  if [ "$NODO" = "true" ] || [ "$NODO" = "1" ] || [ "$MODO" = "locale" ] || [ "$USA_RETE" = "false" ] || [ "$USA_RETE" = "0" ]; then NEED_MODEL=1; fi
fi

# scarica $2 in $1 (con ripresa e controllo sha256 $3, se dato)
scarica() {
  local dest="$1" url="$2" sha="${3:-}"
  curl -fL --retry 3 -C - -o "$dest.part" "$url" || { rm -f "$dest.part"; return 1; }
  if [ -n "$sha" ] && ! echo "$sha  $dest.part" | sha256sum -c - >/dev/null 2>&1; then
    echo "Controllo sha256 fallito per $(basename "$dest")"; rm -f "$dest.part"; return 1
  fi
  mv "$dest.part" "$dest"
}

if [ "$NEED_MODEL" = "1" ]; then
  MODEL=$(get model); CTX=$(get context)
  [ -n "$CTX" ] || CTX=2048
  SHA=""; BASE_FILE=""; BASE_URL=""
  if [ "$MODEL" = "0.5b" ]; then
    # modello addestrato per Yamlic (v7, 0.5B); se non e raggiungibile si usa il modello base
    FILE=yamlic-v7-0.5b.gguf
    URL=https://llm.narriq.app/modello/yamlic-v7-0.5b.gguf
    SHA=4f9908de5e830446db056c65f0e9f10db1469462706fbc6b33125b22ae9e37b1
    BASE_FILE=qwen2.5-coder-0.5b-instruct-q4_k_m.gguf
    BASE_URL=https://huggingface.co/Qwen/Qwen2.5-Coder-0.5B-Instruct-GGUF/resolve/main/$BASE_FILE
  else
    # modello addestrato per Yamlic (v7, 1.5B); se non e raggiungibile si usa il modello base
    FILE=yamlic-v7-1.5b.gguf
    URL=https://llm.narriq.app/modello/yamlic-v7-1.5b.gguf
    SHA=a58c6dd910aad32e496d6f604be071be55338c3faf57cc84714b78a265472b33
    BASE_FILE=qwen2.5-coder-1.5b-instruct-q4_k_m.gguf
    BASE_URL=https://huggingface.co/Qwen/Qwen2.5-Coder-1.5B-Instruct-GGUF/resolve/main/$BASE_FILE
  fi
  mkdir -p /data/models
  if [ ! -s "/data/models/$FILE" ]; then
    echo "Scarico il modello $FILE ..."
    if ! scarica "/data/models/$FILE" "$URL" "$SHA"; then
      if [ -n "$BASE_FILE" ]; then
        echo "Modello Yamlic non raggiungibile: uso il modello base $BASE_FILE"
        FILE=$BASE_FILE; URL=$BASE_URL
        [ -s "/data/models/$FILE" ] || scarica "/data/models/$FILE" "$URL" ""
      else
        echo "Download del modello fallito"; exit 1
      fi
    fi
  fi
  # tolgo le versioni vecchie del modello Yamlic (solo se quello nuovo e presente)
  if [ "$FILE" = "yamlic-v7-0.5b.gguf" ] || [ "$FILE" = "yamlic-v7-1.5b.gguf" ]; then
    for v in /data/models/yamlic-v2.gguf /data/models/yamlic-v6*.gguf; do
      [ -e "$v" ] && rm -f "$v"
    done
  fi
  THREADS=$(( $(nproc) > 1 ? $(nproc) - 1 : 1 ))
  nice -n 10 /app/llama-server -m "/data/models/$FILE" --host 127.0.0.1 --port 8080 -c "$CTX" -t "$THREADS" &
  until curl -sf http://127.0.0.1:8080/health >/dev/null; do sleep 2; done
  export YAMLIC_LOCAL_MODEL=1
  echo "Modello pronto"
fi

exec python3 /yamlic/server.py
