#!/usr/bin/env bash
# Per i backup: il registro dei programmi che hanno un certificato del TAK Server (nome, canale, che cosa possono fare),
# scritto dai pulsanti "Crea il certificato per un programma" e "Dai a Node-RED il certificato di un programma". I
# certificati stanno con gli altri, nella cartella dei certificati. Se non c'e' nessun programma lascia un file vuoto che
# lo dice: un backup non deve risultare incompleto per una cosa che non c'e'.
set -uo pipefail
: "${TAKIT_COPIA_CARTELLA:?questo file lo lancia il programma dei backup}" "${TAKIT_DATI:?}"
P="$TAKIT_DATI/nucleo-tak/programmi"
if [ -d "$P" ]; then
  tar -C "$P" -cf "$TAKIT_COPIA_CARTELLA/programmi.tar" . || { echo "ERRORE: non riesco a salvare il registro dei programmi"; exit 1; }
  echo "✔ registro dei programmi salvato"
else
  : > "$TAKIT_COPIA_CARTELLA/nessun-programma"
  echo "✔ nessun programma con un certificato"
fi
