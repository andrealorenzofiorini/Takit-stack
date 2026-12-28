#!/usr/bin/env bash
# "Cambia la password della voce": una riga con la password nuova. La salva tra i segreti, riscrive le impostazioni e
# riavvia il server: chi e' collegato esce e rientra solo con quella nuova.
set -uo pipefail
: "${TAKIT_DATI:?manca TAKIT_DATI: questo file lo lancia la console}" "${TAKIT_SEGRETI:?}" "${TAKIT_DOMINIO:?}" "${TAKIT_IMPIANTO:?}" "${TAKIT_RADICE:?}"
source "$(cd "$(dirname "$0")" && pwd)/../servizi/comune.sh"
IFS= read -r password
if ! [[ $password =~ ^[A-Za-z0-9._~+=@:/-]{12,200}$ ]]; then
  echo "== In breve"
  echo "ERRORE: la password può contenere solo lettere senza accento, cifre e i segni . _ ~ + = @ : / - (niente spazi). Nessuna modifica."
  exit 1
fi
if ! printf '%s' "$password" | python3 -I -c '
import os, sys
sys.path.insert(0, os.path.join(os.environ["TAKIT_RADICE"], "strumenti"))
from impianto import cambia_segreti, leggi_impianto
cambia_segreti(leggi_impianto(os.environ["TAKIT_IMPIANTO"]), {"VOCE_PASSWORD": sys.stdin.read()})' 2>/dev/null; then
  echo "== In breve"; echo "ERRORE: impossibile salvare la password tra i segreti. Nessuna modifica."
  exit 1
fi
if ! scrivi_le_impostazioni || ! "$D" restart "$CONTENITORE" >/dev/null || ! aspetta_la_voce; then
  echo "== In breve"
  echo "ERRORE: la nuova password è salvata, ma il server della voce non risponde. Premere \"Aggiorna l'installazione\" in questa pagina."
  exit 1
fi
echo "== In breve"
echo "✔ Password della voce cambiata: tutti sono stati scollegati. \"Scarica i dati per i telefoni\" prepara il nuovo file."
