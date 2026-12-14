#!/usr/bin/env bash
# "Rimuovi un'organizzazione": la rimuove da aprs2tak (con elenco e certificato) e revoca l'accesso al TAK Server del
# suo programma (azioni/comune.sh). Riceve una riga: il codice o il nome dell'organizzazione.
set -uo pipefail
: "${TAKIT_DATI:?manca TAKIT_DATI: questo file lo lancia la console}" "${TAKIT_SEGRETI:?}" "${TAKIT_DOMINIO:?}"
QUI=$(cd "$(dirname "$0")" && pwd)
NUCLEO="$QUI/../../nucleo-tak/servizi"
source "$NUCLEO/comune.sh"
source "$NUCLEO/per-i-servizi.sh"
source "$NUCLEO/programmi.sh"
source "$QUI/comune.sh"
umask 077
IFS= read -r CHI || true
fine() { echo; echo "== In breve"; echo "ERRORE: $1"; shift; for r in "$@"; do echo "  $r"; done; exit 1; }

aprs_installato || fine "Impossibile rimuovere l'organizzazione: aprs2tak non è installato su questo server." "Nessuna modifica."
echo "== Organizzazione \"${CHI:-}\""
if ! uscita=$(aprs organizzazione rimuovi "${CHI:-}" 2>&1); then
  motivo=$(printf '%s\n' "$uscita" | sed -n 's/^ERRORE: //p' | tail -n 1)
  echo "  Le organizzazioni presenti:"
  aprs elenco 2>/dev/null | sed -n 's/^== /  - /p'
  fine "Impossibile rimuovere l'organizzazione: ${motivo:-$(printf '%s' "$uscita" | tail -n 1)}"
fi
echo "  ✔ rimossa da aprs2tak, con il suo certificato"
problema=""
if "$D" inspect "$SERVER" >/dev/null 2>&1; then
  allinea_i_certificati || problema="${CERT_ERRORI[0]}"
else
  problema="il TAK Server non è attivo"
fi
echo
echo "== In breve"
if [ -n "$problema" ]; then
  echo "! Organizzazione rimossa da aprs2tak; revoca dell'accesso al TAK Server non riuscita: $problema."
  echo "  aprs2tak non usa più il suo certificato. Per completare: premere «Aggiorna i certificati delle organizzazioni»."
  exit 0
fi
echo "✔ Organizzazione rimossa: le sue stazioni spariscono dalla mappa alla scadenza delle ultime posizioni."
exit 0
