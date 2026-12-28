#!/usr/bin/env bash
# Controllo di compatibilita' di una versione nuova di Mumble con lo stack. Leggero: non scarica e non accende nulla.
#   - l'immagine ufficiale di quella versione e' pubblicata;
#   - dentro la stessa serie (1.5.x) impostazioni, database e protocollo restano quelli che lo stack conosce;
#   - una serie nuova (1.6) cambia il formato del database e non torna indietro: "da verificare" (4), la provano prima i
#     manutentori dello stack.
# Esce con 0, 3 (non si e' potuto fare) o 4; il motivo, in una riga, in $TAKIT_PROVA/esito.txt.
set -uo pipefail
: "${TAKIT_VERSIONE_DA_PROVARE:?questo file lo lancia il motore}" "${TAKIT_PROVA:?}"
D=${TAKIT_DOCKER:-docker}
V=$TAKIT_VERSIONE_DA_PROVARE
PROVATA=${TAKIT_VERSIONE_PROVATA:-}
IMMAGINE="docker.io/mumblevoip/mumble-server:v$V"

esito() {   # codice, motivo
  printf '%s\n' "$2" > "$TAKIT_PROVA/esito.txt"
  if [ "$1" = 0 ]; then echo "  ✔ $2"; else echo "  ! $2"; fi
  exit "$1"
}

echo "== Mumble $V con lo stack (in uso la ${TAKIT_VERSIONE_IN_USO:-?})"
"$D" manifest inspect "$IMMAGINE" > /dev/null 2>&1 || esito 3 "immagine $IMMAGINE non trovata: forse non è ancora pubblicata"
if [ -n "$PROVATA" ] && [ "${V%.*}" = "${PROVATA%.*}" ]; then
  esito 0 "Mumble $V resta nella serie ${V%.*}: impostazioni, canali e protocollo restano quelli che lo stack conosce"
fi
esito 4 "è una nuova serie di Mumble: può cambiare le impostazioni e il formato del database, senza ritorno"
