#!/usr/bin/env bash
# "Controlla i video": il server risponde? ICARO tiene chiusi i video? Quali droni ci sono e quali trasmettono? Non
# cambia nulla.
set -uo pipefail
: "${TAKIT_DATI:?manca TAKIT_DATI: questo file lo lancia la console}" "${TAKIT_DOMINIO:?}"
source "$(cd "$(dirname "$0")" && pwd)/../servizi/comune.sh"

if ! acceso || ! droni=$(video stato 2>&1); then
  echo "== In breve"
  echo "ERRORE: il server dei video non risponde. Premere \"Riavvia\" in questa pagina."
  exit 1
fi
echo "== Droni"
if [ -z "$droni" ]; then
  echo "  nessuno: \"Crea l'indirizzo per un drone\" aggiunge il primo"
else
  sed -E 's/^(.*) si$/  ✔ live\/\1: sta trasmettendo/; s/^(.*) no$/  - live\/\1: non trasmette/' <<< "$droni"
fi
quanti=$(grep -c ' si$' <<< "$droni")
controlla_il_permesso
codice=$?
echo "== In breve"
case $codice in
  0) echo "✔ Il server dei video funziona, e $PERCHE. In trasmissione ora: $quanti." ;;
  1) echo "ERRORE: $PERCHE. Premere \"Spegni\" in questa pagina e segnalarlo al gestore di ICARO."; exit 1 ;;
  *) echo "! Il server dei video funziona, ma $PERCHE." ;;
esac
echo "  Se un drone non riesce a trasmettere, verificare che le porte 1935 e 8554 (TCP) siano aperte nel firewall del fornitore."
echo "  Per immagini senza ritardo in ICARO serve aperta anche la 8189 (UDP e TCP)."
exit 0
