#!/usr/bin/env bash
# Controllo di compatibilita' di una versione nuova di MediaMTX con lo stack. Il server in uso non viene toccato: si
# scarica l'immagine nuova e le si fanno leggere le impostazioni scritte per questo server, senza rete, per pochi secondi.
# MediaMTX si spegne subito, con un errore, se trova una voce che non conosce; se resta acceso lo ferma "timeout" (secondo
# l'immagine il codice e' 124, 143 o 0).
# Esce con 0, 1 (non compatibile), 3 (non si e' potuto fare) o 4 (da verificare); il motivo in $TAKIT_PROVA/esito.txt.
set -uo pipefail
: "${TAKIT_VERSIONE_DA_PROVARE:?questo file lo lancia il motore}" "${TAKIT_PROVA:?}" "${TAKIT_DATI:?}"
D=${TAKIT_DOCKER:-docker}
V=$TAKIT_VERSIONE_DA_PROVARE
IMMAGINE="docker.io/bluenviron/mediamtx:$V-ffmpeg"
IMPOSTAZIONI="$TAKIT_DATI/video/impostazioni"

esito() {   # codice, motivo
  printf '%s\n' "$2" > "$TAKIT_PROVA/esito.txt"
  if [ "$1" = 0 ]; then echo "  ✔ $2"; else echo "  ! $2"; fi
  exit "$1"
}

echo "== MediaMTX $V con le impostazioni di questo server"
[ "${V%%.*}" = "${TAKIT_VERSIONE_PROVATA%%.*}" ] || esito 4 "è una versione principale nuova di MediaMTX: può cambiare il modo in cui si danno i permessi"
[ -s "$IMPOSTAZIONI/mediamtx.yml" ] || esito 3 "mancano le impostazioni dei video: premere \"Aggiorna l'installazione\""
"$D" pull -q "$IMMAGINE" > "$TAKIT_PROVA/scarico.log" 2>&1 || esito 3 "impossibile scaricare l'immagine mediamtx:$V-ffmpeg: forse non è ancora pubblicata"
"$D" run --rm --network none --user 10001:10001 --read-only --cap-drop ALL -v "$IMPOSTAZIONI:/impostazioni:ro" \
  --entrypoint timeout "$IMMAGINE" 5 /mediamtx /impostazioni/mediamtx.yml > "$TAKIT_PROVA/prova.log" 2>&1
codice=$?
case $codice in
  0|124|143) esito 0 "MediaMTX $V si avvia con le impostazioni scritte dallo stack" ;;
  1) esito 1 "MediaMTX $V non accetta le impostazioni scritte dallo stack: $(grep -m1 ERR "$TAKIT_PROVA/prova.log" | cut -c1-200)" ;;
esac
esito 3 "Docker non è riuscito a eseguire la prova (codice $codice)"
