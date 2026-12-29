#!/usr/bin/env bash
# Prima di accendere il server dei video: controlla che ICARO tenga chiusi i video a chi non e' entrato, poi prepara le
# cartelle e le impostazioni. Si puo' rilanciare: i droni e le loro password restano.
set -uo pipefail
: "${TAKIT_DATI:?manca TAKIT_DATI: questo file lo lancia il motore}" "${TAKIT_SEGRETI:?}" "${TAKIT_DOMINIO:?}"
source "$(cd "$(dirname "$0")" && pwd)/comune.sh"

echo "== Preparazione dei video"
controlla_il_permesso
case $? in
  0) echo "  ✔ $PERCHE" ;;
  1) echo "ERRORE: $PERCHE. Segnalarlo al gestore di ICARO: finché non è corretto i video non si installano."; exit 1 ;;
  *) echo "  ! $PERCHE" ;;
esac
C="$TAKIT_DATI/video"
mkdir -p "$C/droni" "$C/impostazioni" && chmod 700 "$C/droni" "$C/impostazioni" \
  || { echo "ERRORE: impossibile creare le cartelle dei video in $C."; exit 1; }
if [ "$(id -u)" -eq 0 ]; then
  chown 10001:10001 "$C/impostazioni" || { echo "ERRORE: impossibile assegnare le impostazioni all'utente del contenitore."; exit 1; }
fi
errore=$(video scrivi 2>&1) || { echo "ERRORE: impossibile scrivere le impostazioni dei video: $(tail -n 1 <<< "$errore")."; exit 1; }
echo "  ✔ impostazioni scritte"
exit 0
