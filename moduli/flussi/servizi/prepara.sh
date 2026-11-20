#!/usr/bin/env bash
# Prima di accendere Node-RED: le sue due cartelle (dati e certificati) e il file delle impostazioni.
#   - <dati>/flussi/dati         la cartella di Node-RED (/data): flussi, credenziali cifrate, contesto, nodi
#                                aggiunti dalla tavolozza. Di proprieta' dell'utente 1000 del contenitore.
#   - <dati>/flussi/certificati  i certificati per il TAK Server (/certs, di sola lettura per Node-RED).
#   - settings.js                riscritto a ogni installazione e aggiornamento, da servizi/settings.js.
# Non tocca i flussi. Si puo' rilanciare.
set -uo pipefail
: "${TAKIT_DATI:?manca TAKIT_DATI: questo file lo lancia il motore}"
QUI=$(cd "$(dirname "$0")" && pwd)
source "$QUI/comune.sh"

echo "== Cartelle di Node-RED"
mkdir -p "$DATI_FLUSSI" "$CERTIFICATI" || { echo "ERRORE: non riesco a creare le cartelle di Node-RED in $TAKIT_DATI/flussi."; exit 1; }
chmod 700 "$DATI_FLUSSI" "$CERTIFICATI"
nuovo="$DATI_FLUSSI/.settings.js.nuovo"
cp "$QUI/settings.js" "$nuovo" && chmod 600 "$nuovo" && mv -f "$nuovo" "$DATI_FLUSSI/settings.js" \
  || { echo "ERRORE: non riesco a scrivere le impostazioni di Node-RED."; exit 1; }
if [ "$(id -u)" -eq 0 ]; then
  # solo quello che non e' gia' suo: la cartella puo' contenere migliaia di file dei nodi aggiunti
  find "$DATI_FLUSSI" "$CERTIFICATI" ! -uid "$UTENTE_NODE_RED" -exec chown -h "$UTENTE_NODE_RED:$UTENTE_NODE_RED" {} + \
    || { echo "ERRORE: non riesco a dare le cartelle all'utente di Node-RED."; exit 1; }
fi
echo "  ✔ cartelle pronte, impostazioni scritte (login: quello dello stack, solo amministratori)"
n=$(find "$CERTIFICATI" -maxdepth 1 -name '*.pem' ! -name 'ca.pem' 2>/dev/null | wc -l)
echo "  certificati per il TAK Server già dati a Node-RED: $n"
exit 0
