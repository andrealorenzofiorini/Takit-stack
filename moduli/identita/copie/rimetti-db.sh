#!/usr/bin/env bash
# Rimette il database di Authentik (utenti, gruppi, applicazioni, regole) da un backup. Lo lancia il ripristino dei
# backup con il login spento: carica il backup in un database nuovo e lo scambia con quello di prima solo se riesce.
set -uo pipefail
: "${TAKIT_COPIA_CARTELLA:?questo file lo lancia il ripristino dei backup}"
source "$(dirname "$0")/../../../strumenti/rimetti-database.sh"
rimetti_il_database takit-identita-db-1 authentik authentik "$TAKIT_COPIA_CARTELLA/authentik.sql" "Authentik"
