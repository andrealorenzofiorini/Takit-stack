#!/usr/bin/env bash
# Azione di esempio: mostra come un modulo aggiunto da fuori porta nella console un pulsante suo.
# Non contatta nessuno e non cambia nulla: dice soltanto che cosa sa del posto in cui gira.
set -uo pipefail

echo "== Modulo di esempio"
echo "  modulo: ${TAKIT_MODULO:-?}"
echo "  profilo: ${TAKIT_PROFILO:-?}"
echo "  chiesto da: ${TAKIT_UTENTE:-?}"
case "${1:-}" in
  --breve) echo "  modo: breve" ;;
  *) echo "  modo: completo" ;;
esac

echo
echo "== In breve"
echo "✔ Il pulsante arriva dalla scheda del modulo: la console non è stata toccata."
echo "! È un esempio: non c'è nessun servizio meteo dietro."
