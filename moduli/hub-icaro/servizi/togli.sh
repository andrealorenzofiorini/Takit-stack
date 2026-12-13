#!/usr/bin/env bash
# Quando si disinstalla l'Hub di ICARO, prima che il motore tolga i contenitori: lo scollega dal login unico
# (applicazione, icona, regola e mappa; i gruppi restano) e toglie la sua voce dal file dell'impianto. I dati dell'Hub
# restano sul server, in $TAKIT_DATI/hub-icaro: se lo si reinstalla li ritrova, e il collegamento si rifa' da solo.
set -uo pipefail
: "${TAKIT_DATI:?manca TAKIT_DATI: questo file lo lancia il motore}" "${TAKIT_IMPIANTO:?}"
QUI=$(cd "$(dirname "$0")" && pwd)
echo "== Scollego l'Hub di ICARO dal login"
if ! python3 "$QUI/icaro.py" scollega --impianto "$TAKIT_IMPIANTO" > "$TAKIT_DATI/hub-icaro/scollega.log" 2>&1; then
  echo "ERRORE: non riesco a scollegare l'Hub di ICARO dal login. Che cosa ha detto:"
  grep -E "ERRORE|^!" "$TAKIT_DATI/hub-icaro/scollega.log" | head -n 6 | cut -c1-300
  exit 1
fi
rm -f "$TAKIT_DATI/hub-icaro/login.env"
echo "  ✔ tolti l'icona e l'accesso dal login; i gruppi non sono stati toccati"
exit 0
