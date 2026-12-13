#!/usr/bin/env bash
# Controllo di compatibilita' di una versione nuova di Node-RED con lo stack (23/11/2026).
#
# Leggero (parte da solo dopo il controllo degli aggiornamenti), non scarica e non accende nulla:
#   - l'immagine che lo stack userebbe (nodered/node-red:<versione>-24) e' pubblicata: se ne legge solo la
#     descrizione;
#   - dentro la stessa versione principale (5.x) Node-RED tiene quello che lo stack usa (impostazioni, cartella dei
#     dati, flussi): compatibile;
#   - una versione principale nuova (6.0) puo' cambiarlo: esce con 4, "da verificare", e il server la prova da solo
#     su una copia, di notte e solo se e' libero (o a mano, "Prova su una copia").
#
# A fondo (TAKIT_PROVA_A_FONDO=1). Node-RED in uso non viene toccato: la versione nuova parte senza rete, con una
# COPIA della cartella dei flussi di questo server e le impostazioni dello stack, e si guarda che carichi tutti i nodi
# e faccia partire i flussi. Circa 600 MB di memoria per qualche minuto.
#
# Esce con 0 se la versione e' compatibile, 1 se non lo e', 4 se e' da verificare, 3 se il controllo non si e' potuto
# fare. Il motivo, in una riga, in $TAKIT_PROVA/esito.txt. La copia la spegne e la cancella il motore, comunque vada.
set -uo pipefail
: "${TAKIT_VERSIONE_DA_PROVARE:?questo file lo lancia il motore}" "${TAKIT_PROVA:?}"
QUI=$(cd "$(dirname "$0")" && pwd)
D=${TAKIT_DOCKER:-docker}
V=$TAKIT_VERSIONE_DA_PROVARE
IN_USO=${TAKIT_VERSIONE_IN_USO:-}
IMMAGINE="docker.io/nodered/node-red:$V-24"

esito() {   # codice, motivo
  printf '%s\n' "$2" > "$TAKIT_PROVA/esito.txt"
  if [ "$1" = 0 ]; then echo "  ✔ $2"; else echo "  ! $2"; fi
  exit "$1"
}

echo "== Node-RED $V con lo stack (in uso la ${IN_USO:-?})"
if ! "$D" manifest inspect "$IMMAGINE" > /dev/null 2> "$TAKIT_PROVA/immagine.log"; then
  esito 3 "immagine $IMMAGINE non trovata: forse non è ancora pubblicata"
fi
if [ "${TAKIT_PROVA_A_FONDO:-}" != 1 ]; then
  if [ -n "$IN_USO" ] && [ "${V%%.*}" = "${IN_USO%%.*}" ]; then
    esito 0 "Node-RED $V resta nella versione principale ${V%%.*} in uso: impostazioni, dati e flussi restano quelli che lo stack conosce"
  fi
  esito 4 "è una nuova versione principale di Node-RED: può modificare le impostazioni o i nodi dei flussi"
fi

# --- a fondo: la versione nuova con una copia dei flussi di questo server
: "${TAKIT_PROVA_PROGETTO:?}" "${TAKIT_DATI:?}" "${TAKIT_SEGRETI:?}"
COPIA="$TAKIT_PROVA_PROGETTO-flussi"
ATTESA=${TAKIT_PROVA_ATTESA_AVVIO:-300}
PAUSA=${TAKIT_PROVA_PAUSA:-5}
echo "== Node-RED $V su una copia dei flussi di questo server"
[ -d "$TAKIT_DATI/flussi/dati" ] || esito 3 "cartella dei flussi di questo server non trovata"
cp -a "$TAKIT_DATI/flussi/dati" "$TAKIT_PROVA/dati" || esito 3 "impossibile copiare la cartella dei flussi (spazio sul disco?)"
# le impostazioni sono quelle che lo stack scriverebbe con l'aggiornamento
cp "$QUI/../servizi/settings.js" "$TAKIT_PROVA/dati/settings.js" || esito 3 "impossibile copiare le impostazioni dello stack"
chmod 600 "$TAKIT_PROVA/dati/settings.js"
chown -R 1000:1000 "$TAKIT_PROVA/dati" 2>/dev/null || true    # Node-RED gira come utente 1000, come nel modulo vero
"$D" pull -q "$IMMAGINE" > /dev/null 2>&1 || esito 3 "impossibile scaricare l'immagine $IMMAGINE"
NODE_RED_CREDENTIAL_SECRET=$(sed -n 's/^FLUSSI_CHIAVE_CREDENZIALI=//p' "$TAKIT_SEGRETI" | head -n 1)
export NODE_RED_CREDENTIAL_SECRET
# come il modulo vero (servizi/compose.yaml), ma senza rete e senza porte
if ! "$D" run -d --name "$COPIA" --label "com.docker.compose.project=$TAKIT_PROVA_PROGETTO" --network none \
       --user 1000:1000 --cap-drop ALL --security-opt no-new-privileges:true --memory 1g \
       -e TZ=Europe/Rome -e NODE_RED_CREDENTIAL_SECRET -v "$TAKIT_PROVA/dati:/data" "$IMMAGINE" > /dev/null 2>&1; then
  esito 3 "la copia di Node-RED non si avvia"
fi
fine=$(( $(date +%s) + ATTESA ))
while :; do
  registro=$("$D" logs "$COPIA" 2>&1 | tail -n 400)
  if grep -q "Started flows" <<< "$registro"; then
    esito 0 "Node-RED $V si avvia con una copia dei flussi di questo server, carica tutti i nodi e avvia i flussi"
  fi
  if grep -q "Waiting for missing types" <<< "$registro"; then
    # i nodi dei flussi che la versione nuova non sa piu' caricare, uno per riga dopo l'avviso
    mancano=$(sed -n '/Waiting for missing types/,$p' <<< "$registro" | sed -n 's/.*\[warn\] *- *//p' | head -n 8 | paste -sd, - | sed 's/,/, /g')
    esito 1 "Node-RED $V non carica alcuni nodi dei flussi di questo server${mancano:+: $mancano}"
  fi
  if [ "$("$D" inspect -f '{{.State.Running}}' "$COPIA" 2>/dev/null)" != "true" ]; then
    ultima=$(grep -iE "error|fatal" <<< "$registro" | tail -n 1 | cut -c1-180)
    esito 1 "Node-RED $V non si avvia con i flussi e le impostazioni di questo server${ultima:+: $ultima}"
  fi
  if [ "$(date +%s)" -ge "$fine" ]; then
    esito 3 "la copia di Node-RED $V non ha avviato i flussi entro $(( ATTESA / 60 )) minuti"
  fi
  sleep "$PAUSA"
done
