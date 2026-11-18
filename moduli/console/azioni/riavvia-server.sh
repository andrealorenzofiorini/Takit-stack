#!/usr/bin/env bash
# Riavvia il server, tra un minuto: il tempo di lasciare scritto il risultato. Serve dopo gli aggiornamenti di
# sicurezza del sistema che lo chiedono (il Riepilogo lo dice: "va riavviato").
# Al riavvio i contenitori dello stack ripartono da soli (visto in laboratorio il 16/11/2026).
set -uo pipefail
: "${TAKIT_RADICE:?questo file va lanciato dalla console}"
SPEGNI=${TAKIT_SPEGNI:-shutdown}

echo "== Riavvio del server"
if "$SPEGNI" -r +1 "takit: riavvio chiesto dalla console" >/dev/null 2>&1; then
  echo "✔ Il server si riavvia tra un minuto."
  echo
  echo "== In breve"
  echo "✔ Riavvio chiesto. Per tre-cinque minuti la console e i moduli non rispondono: poi tornano da soli."
  echo "  Ricarica questa pagina tra cinque minuti e guarda il Riepilogo."
  exit 0
fi
echo "ERRORE: non sono riuscito a chiedere il riavvio del server."
exit 1
