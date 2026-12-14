#!/usr/bin/env bash
# "Aggiorna i certificati delle organizzazioni": allinea i programmi del TAK Server alle organizzazioni di aprs2tak
# (azioni/comune.sh). La esegue anche la pagina APRS, attraverso la console (takit_console.py chiedi, permesso scritto
# in SI_PUO_CHIEDERE), quando un'organizzazione nuova, o con un canale diverso, ha bisogno del suo certificato:
# l'amministratore non deve premere niente. Non riceve campi.
set -uo pipefail
: "${TAKIT_DATI:?manca TAKIT_DATI: questo file lo lancia la console}" "${TAKIT_SEGRETI:?}" "${TAKIT_DOMINIO:?}"
QUI=$(cd "$(dirname "$0")" && pwd)
NUCLEO="$QUI/../../nucleo-tak/servizi"          # chi offre l'interfaccia tak-dati: il TAK Server
source "$NUCLEO/comune.sh"
source "$NUCLEO/per-i-servizi.sh"
source "$NUCLEO/programmi.sh"
source "$QUI/comune.sh"
umask 077
fine() { echo; echo "== In breve"; echo "ERRORE: $1"; shift; for r in "$@"; do echo "  $r"; done; exit 1; }

aprs_installato || fine "Impossibile aggiornare i certificati: aprs2tak non è installato su questo server." \
  "Installare il modulo APRS dalla console e riprovare."
command -v openssl >/dev/null 2>&1 || fine "Impossibile aggiornare i certificati: su questo server manca openssl."
"$D" inspect "$SERVER" >/dev/null 2>&1 || fine "Impossibile aggiornare i certificati: il TAK Server non è attivo." \
  "Avviarlo dalla sua pagina della console e riprovare."
[ -s "$FILES/ca.pem" ] || fine "Impossibile aggiornare i certificati: autorità del TAK Server non trovata." \
  "Verificare l'installazione del TAK Server."

echo "== Certificati delle organizzazioni APRS"
allinea_i_certificati
echo
echo "== In breve"
if [ "${#CERT_ERRORI[@]}" -gt 0 ]; then
  echo "ERRORE: Aggiornamento dei certificati non riuscito per ${#CERT_ERRORI[@]} organizzazioni: ${CERT_ERRORI[0]}"
  for e in "${CERT_ERRORI[@]:1}"; do echo "  $e"; done
  echo "  Le organizzazioni senza certificato non arrivano sulla mappa. Risolvere il problema e premere di nuovo"
  echo "  «Aggiorna i certificati delle organizzazioni»: quello che è già pronto non viene modificato."
  exit 1
fi
if [ "$CERT_PRONTI" -eq 0 ] && [ "$CERT_REVOCATI" -eq 0 ]; then
  echo "✔ Nessuna organizzazione: nessun certificato da creare. Nessuna modifica."
  exit 0
fi
riga="✔ Certificati delle organizzazioni pronti: $CERT_PRONTI"
[ "$CERT_CONSEGNATI" -gt 0 ] && riga="$riga, $CERT_CONSEGNATI nuovi o aggiornati"
[ "$CERT_REVOCATI" -gt 0 ] && riga="$riga; accesso revocato a $CERT_REVOCATI organizzazioni rimosse"
echo "$riga."
echo "  Ogni organizzazione scrive solo nel suo canale e non riceve nulla dal TAK Server."
exit 0
