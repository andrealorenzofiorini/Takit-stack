#!/usr/bin/env bash
# Mette al primo amministratore del login (akadmin) la password scelta da chi amministra nella guida della prima
# installazione. Lo lancia la console (chi lavora), dopo aver lasciato l'impronta della password nel suo file: vedi
# primo-amministratore.sh, qui accanto. Non riceve la password e non la scrive.
set -uo pipefail
: "${TAKIT_SEGRETI:?manca TAKIT_SEGRETI: questo file lo lancia la console}"
source "$(cd "$(dirname "$0")" && pwd)/primo-amministratore.sh"

indirizzo=${TAKIT_PAGINA:-https://authentik.${TAKIT_DOMINIO:-}}
# akadmin nasce un paio di minuti dopo la prima accensione del login: se e' solo presto, si aspetta un po'
for ((i = 0; i < ${TAKIT_ATTESA_PRIMO:-24}; i++)); do
  applica_la_password_scelta
  [ "$SCELTA_APPLICATA" = "PRESTO" ] || [ "$SCELTA_APPLICATA" = "NON-SO" ] || break
  sleep "${TAKIT_PAUSA_PRIMO:-5}"
done
echo "== In breve"
case "$SCELTA_APPLICATA" in
  FATTO)
    echo "✔ Il primo amministratore del login (akadmin) ha la password che hai scelto. Si entra da ${indirizzo%/}/"
    exit 0 ;;
  CAMBIATA)
    echo "! akadmin ha già una password sua: non l'ho toccata. Si cambia entrando nel login, dalle impostazioni dell'utente."
    exit 1 ;;
  NIENTE)
    echo "! Non c'è nessuna password scelta in attesa: sceglila dal Riepilogo della console."
    exit 1 ;;
  MANCA)
    echo "! Nel login non c'è l'utente akadmin: gli amministratori sono quelli che avete creato voi."
    rm -f "$FILE_DELLA_SCELTA"
    exit 1 ;;
  NO)
    echo "ERRORE: il login non ha preso la password scelta. Sceglila di nuovo dal Riepilogo della console."
    exit 1 ;;
  *)
    echo "! Il login non è ancora pronto: la password scelta resta in attesa e la metto appena risponde."
    exit 3 ;;
esac
