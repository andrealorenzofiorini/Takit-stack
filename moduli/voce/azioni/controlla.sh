#!/usr/bin/env bash
# "Controlla la voce": entra come un telefono, guarda il certificato ed elenca canali e persone. Non cambia nulla.
set -uo pipefail
: "${TAKIT_DATI:?manca TAKIT_DATI: questo file lo lancia la console}" "${TAKIT_SEGRETI:?}" "${TAKIT_DOMINIO:?}"
source "$(cd "$(dirname "$0")" && pwd)/../servizi/comune.sh"

if ! acceso; then
  echo "== In breve"
  echo "ERRORE: il server della voce è spento. Premere \"Riavvia\" in questa pagina."
  exit 1
fi
problema=""
echo "== Server della voce"
if v=$(mumble certificato 2>&1); then
  echo "  ✔ Mumble $v risponde su $NOME_VOCE, porta $PORTA; certificato valido fino al $(scadenza "$IMPOSTAZIONI/certificato.pem")"
else
  problema=$(printf '%s\n' "$v" | tail -n 1); echo "  ✘ $problema"
fi
echo "== Canali e persone collegate"
if canali=$(mumble elenco 2>&1); then
  printf '%s\n' "$canali" | sed 's/^/  /'
else
  problema=$(printf '%s\n' "$canali" | tail -n 1); echo "  ✘ $problema"
fi
echo "== In breve"
if [ -n "$problema" ]; then echo "ERRORE: $problema."; exit 1; fi
echo "✔ La voce funziona da questo server. Se un telefono non entra, verificare che la porta 64738 (TCP e UDP) sia aperta nel firewall del fornitore."
