#!/usr/bin/env bash
# Pulsante "Controlla l'Hub di ICARO": dice se l'Hub risponde e con che versione, se usa il login di questo server,
# se database e lavoratore sono accesi e quanto spazio occupano le sue cartelle. Non cambia nulla.
set -uo pipefail
: "${TAKIT_DATI:?manca TAKIT_DATI: questo file lo lancia la console}" "${TAKIT_SEGRETI:?}"
source "$(cd "$(dirname "$0")" && pwd)/../servizi/comune.sh"
male=0
echo "== Hub di ICARO"
if salute_dell_hub; then
  echo "  ✔ risponde${VERSIONE_HUB:+ (versione $VERSIONE_HUB)}"
  in_uso=$(cat "$IN_USO" 2>/dev/null || true)
  [ -z "$in_uso" ] || [ -z "$VERSIONE_HUB" ] || [ "$in_uso" = "$VERSIONE_HUB" ] || echo "  ! lo stack ha installato la $in_uso, l'Hub dice di essere la $VERSIONE_HUB"
elif [ "$SALUTE" = "PARTE" ]; then
  male=1; echo "ERRORE: l'Hub risponde, ma dice di non essere a posto. Se e' appena partito, riprova tra un minuto."
else
  echo "ERRORE: l'Hub non risponde. Prova con \"Riavvia\" in questa pagina; se resta cosi', \"Mostra il registro\"."
  echo "== In breve"
  echo "ERRORE: L'Hub di ICARO non risponde."
  exit 1
fi
if login_dell_hub; then
  echo "  ✔ usa il login di questo server"
else
  male=1; echo "ERRORE: non usa il login di questo server ($LOGIN_HUB): premi \"Aggiorna l'installazione\"."
fi
for coppia in "$DB:database" "$LAVORATORE:lavoratore (meteo, radar, vento)" "$PAGINE:pagine"; do
  if acceso "${coppia%%:*}"; then echo "  ✔ ${coppia#*:}: acceso"; else male=1; echo "ERRORE: ${coppia#*:}: non e' acceso."; fi
done
echo "== Spazio"
for coppia in "carte:carte e altimetria" "cache:meteo (si riscarica da solo)" "database:database" "dati:dati dell'Hub" \
              "backup-icaro:backup fatti da ICARO (restano qui, fuori dai backup dello stack)"; do
  quanto=$(du -sm "$CARTELLA/${coppia%%:*}" 2>/dev/null | cut -f1)
  echo "  ${coppia#*:}: ${quanto:-?} MB"
done
libero=$(df -Pk "$CARTELLA/carte" 2>/dev/null | awk 'NR==2 {print int($4/1048576)}')
echo "  spazio libero dove stanno le carte: ${libero:-?} GB"
[ -n "$(ls -A "$CARTELLA/carte/icaro-tiles" 2>/dev/null)" ] || echo "  ! la cartella delle carte e' vuota: l'Hub non ha carte proprie"
echo "== In breve"
if [ "$male" = 0 ]; then
  echo "✔ L'Hub di ICARO funziona e usa il login di questo server."
  exit 0
fi
echo "ERRORE: L'Hub di ICARO e' acceso, ma qualcosa non va: vedi sopra."
exit 1
