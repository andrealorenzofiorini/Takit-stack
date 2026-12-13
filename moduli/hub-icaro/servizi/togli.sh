#!/usr/bin/env bash
# Quando si disinstalla l'Hub di ICARO, prima che il motore tolga i contenitori: lo scollega dal login unico
# (applicazione, icona, regola e mappa; i gruppi restano) e toglie la sua voce dal file dell'impianto. Se l'Hub
# ascoltava il TAK Server ("Certificato TAK dell'Hub"), il TAK Server gli toglie i canali e il certificato esce dalla
# cartella dell'Hub. I dati dell'Hub restano sul server, in $TAKIT_DATI/hub-icaro: se lo si reinstalla li ritrova, e il
# collegamento con il login si rifa' da solo (l'ascolto del TAK Server no: si ripreme il pulsante).
set -uo pipefail
: "${TAKIT_DATI:?manca TAKIT_DATI: questo file lo lancia il motore}" "${TAKIT_IMPIANTO:?}"
QUI=$(cd "$(dirname "$0")" && pwd)
echo "== Scollegamento dell'Hub di ICARO dal login"
if ! python3 "$QUI/icaro.py" scollega --impianto "$TAKIT_IMPIANTO" > "$TAKIT_DATI/hub-icaro/scollega.log" 2>&1; then
  echo "ERRORE: impossibile scollegare l'Hub di ICARO dal login. Dettagli:"
  grep -E "ERRORE|^!" "$TAKIT_DATI/hub-icaro/scollega.log" | head -n 6 | cut -c1-300
  exit 1
fi
rm -f "$TAKIT_DATI/hub-icaro/login.env"
echo "  ✔ tolti l'icona e l'accesso dal login; i gruppi non sono stati toccati"
PROGRAMMA="$TAKIT_DATI/nucleo-tak/programmi/hub-icaro"
if [ -f "$PROGRAMMA" ] && [ ! -f "$PROGRAMMA.tolto" ]; then
  # in un processo a parte: i file del TAK Server usano nomi di variabili che hanno anche quelli dell'Hub
  if ( NUCLEO="$QUI/../../nucleo-tak/servizi"
       source "$NUCLEO/comune.sh" && source "$NUCLEO/per-i-servizi.sh" && source "$NUCLEO/programmi.sh" \
         && togli_il_programma hub-icaro ) >/dev/null 2>&1; then
    echo "  ✔ tolto all'Hub l'ascolto del TAK Server"
  else
    echo "  ! impossibile togliere all'Hub l'ascolto del TAK Server: nella pagina del TAK Server, \"Togli l'accesso a un"
    echo "    programma\", programma \"hub-icaro\""
  fi
fi
rm -rf "$TAKIT_DATI/hub-icaro/tak"
exit 0
