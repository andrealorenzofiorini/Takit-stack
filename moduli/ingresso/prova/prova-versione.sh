#!/usr/bin/env bash
# Prova di compatibilita' di una versione nuova di Caddy con lo stack (23/11/2026). L'ingresso in uso non viene
# toccato: si scarica l'immagine nuova e le si fa leggere il Caddyfile che lo stack ha scritto per questo server,
# senza rete e senza accendere niente ("caddy validate"). Un Caddyfile che la versione nuova non capisce piu' e'
# proprio quello che fermerebbe l'ingresso dopo un aggiornamento.
# Esce con 0 se la versione e' compatibile, 1 se non lo e', 3 se la prova non si e' potuta fare. Il motivo, in una
# riga, in $TAKIT_PROVA/esito.txt. Lo lancia il motore ("Prova la compatibilita' della versione nuova").
set -uo pipefail
: "${TAKIT_VERSIONE_DA_PROVARE:?questo file lo lancia il motore}" "${TAKIT_PROVA:?}" "${TAKIT_MOTORE:?}"
D=${TAKIT_DOCKER:-docker}
V=$TAKIT_VERSIONE_DA_PROVARE
IMMAGINE="docker.io/library/caddy:$V"

esito() {   # codice, motivo
  printf '%s\n' "$2" > "$TAKIT_PROVA/esito.txt"
  if [ "$1" = 0 ]; then echo "  ✔ $2"; else echo "  ! $2"; fi
  exit "$1"
}

echo "== Caddy $V con il file dell'ingresso di questo server"
[ -s "$TAKIT_MOTORE/Caddyfile" ] || esito 3 "manca il file dell'ingresso scritto dallo stack: premere \"Aggiorna l'installazione\" dell'ingresso"
echo "  download dell'immagine $IMMAGINE..."
"$D" pull -q "$IMMAGINE" > "$TAKIT_PROVA/scarico.log" 2>&1 \
  || esito 3 "impossibile scaricare l'immagine caddy:$V: forse non è ancora pubblicata"
mkdir -p "$TAKIT_PROVA/dati" "$TAKIT_PROVA/config"
# --network none: la prova non parla con nessuno; /data e /config vuoti: niente certificati veri dentro la prova
"$D" run --rm --network none \
  -v "$TAKIT_MOTORE/Caddyfile:/etc/caddy/Caddyfile:ro" -v "$TAKIT_PROVA/dati:/data" -v "$TAKIT_PROVA/config:/config" \
  "$IMMAGINE" caddy validate --config /etc/caddy/Caddyfile --adapter caddyfile > "$TAKIT_PROVA/prova.log" 2>&1
codice=$?
if [ "$codice" = 0 ]; then
  esito 0 "Caddy $V legge senza errori il file dell'ingresso scritto dallo stack"
fi
if [ "$codice" = 1 ]; then
  # Caddy dice che cosa non va in una riga che comincia con "Error:"; senza, l'ultima riga che scrive
  riga=$(grep -m1 "Error" "$TAKIT_PROVA/prova.log" | cut -c1-200)
  [ -n "$riga" ] || riga=$(tail -n 1 "$TAKIT_PROVA/prova.log" | cut -c1-200)
  esito 1 "Caddy $V non accetta il file dell'ingresso scritto dallo stack: ${riga:-senza motivo}"
fi
esito 3 "Docker non è riuscito a lanciare la prova (codice $codice)"
