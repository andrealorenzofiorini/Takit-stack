#!/usr/bin/env bash
# Dopo l'accensione: il server della voce risponde, il controllo degli accessi ha letto il login e ha messo i canali, e chi
# non ha un account resta fuori. Si puo' rilanciare.
set -uo pipefail
: "${TAKIT_DATI:?manca TAKIT_DATI: questo file lo lancia il motore}" "${TAKIT_SEGRETI:?}" "${TAKIT_DOMINIO:?}"
source "$(cd "$(dirname "$0")" && pwd)/comune.sh"

echo "== Avvio della voce"
# Docker Compose non riavvia un contenitore se cambiano solo i file che legge (impostazioni, certificati, programma)
"$D" restart "$CONTENITORE" "$ACCESSI" >/dev/null 2>&1
if ! aspetta_la_voce; then
  echo "ERRORE: il server della voce non risponde. Ultime righe del suo registro:"
  "$D" logs --tail 15 "$CONTENITORE" 2>&1 | cut -c1-220 | sed 's/^/    /' || true
  exit 1
fi
if ! aspetta_gli_accessi; then
  echo "ERRORE: $(sed -n 's/^ERRORE //p' <<< "$ACCESSI_DETTO" | head -n 1). Nessuno può entrare nella voce. Ultime righe del registro:"
  "$D" logs --tail 15 "$ACCESSI" 2>&1 | cut -c1-220 | sed 's/^/    /' || true
  exit 1
fi
if ! errore=$(mumble chiuso 2>&1); then
  echo "ERRORE: $(tail -n 1 <<< "$errore")."
  exit 1
fi
echo "  ✔ Mumble risponde; entrano solo gli utenti attivi del login ($(sed -n 's/^UTENTI //p' <<< "$ACCESSI_DETTO"))"
echo "  ✔ canali presi da quelli assegnati nel portale: $(sed -n 's/^CANALE //p' <<< "$ACCESSI_DETTO" | tail -n +2 | wc -l)"
sed -n 's/^ATTENZIONE /  ! /p' <<< "$ACCESSI_DETTO"
echo
echo "== Come si usa"
echo "  - Nel firewall del fornitore del server va aperta la porta 64738, in TCP e in UDP."
echo "  - Si entra con lo stesso account del portale. I canali della voce sono quelli assegnati alla persona nel portale:"
echo "    per aggiungerla a un canale o toglierla si cambiano lì, e la voce si adegua in un paio di minuti."
echo "  - \"Scarica le istruzioni per i telefoni\" prepara il foglio da dare a chi deve parlare."
exit 0
