#!/usr/bin/env bash
# Rimette il database di TAK Portal (agenzie, modelli, richieste di accesso, copia di utenti e gruppi) da un backup. Lo
# lancia il ripristino dei backup con il portale spento: il database di prima resta se il caricamento non riesce.
set -uo pipefail
: "${TAKIT_COPIA_CARTELLA:?questo file lo lancia il ripristino dei backup}"
source "$(dirname "$0")/../../../strumenti/rimetti-database.sh"
rimetti_il_database takit-portale-db-1 takportal takportal "$TAKIT_COPIA_CARTELLA/takportal.sql" "TAK Portal"
