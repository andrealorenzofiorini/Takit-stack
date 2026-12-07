#!/usr/bin/env bash
# Esporta il database dell'Hub di ICARO nella cartella della copia: utenti locali, preferenze, progetti, missioni,
# dati SAR, altimetria. Le carte OSM importate e la memoria delle ricerche restano fuori (solo la forma delle
# tabelle), come nel backup di ogni giorno di ICARO: si ricostruiscono con gli import e possono pesare decine di GB.
set -uo pipefail
: "${TAKIT_COPIA_CARTELLA:?questo file va lanciato dal programma delle copie}" "${TAKIT_DATI:?}" "${TAKIT_SEGRETI:?}"
source "$(dirname "$0")/../servizi/comune.sh"
"$D" exec "$DB" pg_dump -U icaro_user "${FUORI_DAL_BACKUP[@]}" icaro_gis > "$TAKIT_COPIA_CARTELLA/icaro.sql" \
  || { echo "il database dell'Hub di ICARO non risponde"; rm -f "$TAKIT_COPIA_CARTELLA/icaro.sql"; exit 1; }
[ -s "$TAKIT_COPIA_CARTELLA/icaro.sql" ] || { echo "il database dell'Hub di ICARO ha dato un file vuoto"; exit 1; }
echo "database dell'Hub di ICARO esportato (senza le carte importate)"
