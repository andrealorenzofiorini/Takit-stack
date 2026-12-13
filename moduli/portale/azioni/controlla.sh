#!/usr/bin/env bash
# Pulsante "Controlla i collegamenti del portale": dice se il portale e' in salute e se riesce a parlare con
# il login (per gestire utenti e gruppi) e con il TAK Server (per certificati e canali). Non cambia nulla.
set -uo pipefail
: "${TAKIT_DATI:?manca TAKIT_DATI: questo file lo lancia la console}" "${TAKIT_SEGRETI:?}"
source "$(cd "$(dirname "$0")" && pwd)/../servizi/comune.sh"

echo "== Portale"
V=$("$D" inspect -f '{{.Config.Image}}' "$WEB" 2>/dev/null | sed 's/^.*://') || V=""
if salute_del_portale; then
  echo "  ✔ risponde, con il suo database e il suo lavoratore${V:+ (TAK Portal $V)}"
else
  if [ "$SALUTE" = "PARTE" ]; then
    echo "ERRORE: il portale risponde, ma il suo database o il suo lavoratore non sono pronti. Se e' appena stato avviato, riprovare tra un minuto."
  else
    echo "ERRORE: il portale non risponde. Provare con \"Riavvia\" in questa pagina; se la situazione non cambia, \"Mostra il registro\"."
  fi
  exit 1
fi
echo "== Collegamenti"
if prova_i_collegamenti; then
  echo "== In breve"
  echo "✔ Il portale funziona e parla sia con il login sia con il TAK Server."
  exit 0
fi
echo "== In breve"
echo "ERRORE: il portale e' acceso, ma almeno un collegamento non funziona: finche' e' cosi' non puo' creare utenti o arruolare telefoni."
exit 1
