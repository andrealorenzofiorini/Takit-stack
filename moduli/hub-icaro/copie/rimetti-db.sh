#!/usr/bin/env bash
# Rimette il database dell'Hub di ICARO da un backup. Lo lancia il ripristino dei backup con l'Hub spento: il database
# di prima resta se il caricamento non riesce. Le carte OSM e l'altimetria non erano nel backup: dopo vanno importate
# di nuovo dall'Hub.
set -uo pipefail
: "${TAKIT_COPIA_CARTELLA:?questo file lo lancia il ripristino dei backup}"
source "$(dirname "$0")/../../../strumenti/rimetti-database.sh"
rimetti_il_database takit-hub-icaro-db-1 icaro_user icaro_gis "$TAKIT_COPIA_CARTELLA/icaro.sql" "l'Hub di ICARO"
