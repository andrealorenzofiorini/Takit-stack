#!/usr/bin/env bash
# "Controlla la voce": certificato, accessi, canali e persone collegate. Non cambia nulla.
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
  problema=$(tail -n 1 <<< "$v"); echo "  ✘ $problema"
fi
echo "== Accessi"
accessi=$(stato_degli_accessi) || problema=${problema:-$(sed -n 's/^ERRORE //p' <<< "$accessi" | head -n 1)}
sed -n 's/^ERRORE /  ✘ /p; s/^ATTENZIONE /  ! /p; s/^UTENTI \(.*\)/  ✔ utenti attivi del login: \1/p' <<< "$accessi"
if v=$(mumble chiuso 2>&1); then
  echo "  ✔ chi non ha un account non entra"
else
  problema=${problema:-$(tail -n 1 <<< "$v")}; echo "  ✘ $(tail -n 1 <<< "$v")"
fi
echo "== Canali e persone collegate"
sed -n 's/^CANALE /  /p' <<< "$accessi"
echo "== In breve"
if [ -n "$problema" ]; then echo "ERRORE: $problema."; exit 1; fi
attenzione=$(sed -n 's/^ATTENZIONE //p' <<< "$accessi" | head -n 1)
if [ -n "$attenzione" ]; then echo "! La voce funziona in parte: $attenzione."; exit 0; fi
echo "✔ La voce funziona da questo server. Se un telefono non entra, verificare che la porta 64738 (TCP e UDP) sia aperta nel firewall del fornitore."
