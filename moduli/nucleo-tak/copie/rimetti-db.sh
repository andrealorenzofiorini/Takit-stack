#!/usr/bin/env bash
# Rimette il database del TAK Server (missioni, pacchetti dati, storico) da un backup. Lo lancia il ripristino dei backup
# con il TAK Server spento: il database di prima resta se il caricamento non riesce. PostGIS lo crea il file del backup.
set -uo pipefail
: "${TAKIT_COPIA_CARTELLA:?questo file lo lancia il ripristino dei backup}"
source "$(dirname "$0")/../../../strumenti/rimetti-database.sh"
rimetti_il_database takit-nucleo-tak-db-1 postgres cot "$TAKIT_COPIA_CARTELLA/cot.sql" "TAK Server"
