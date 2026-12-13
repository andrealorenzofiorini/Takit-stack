#!/usr/bin/env bash
# Configura la posta di servizio: quello che l'amministratore ha scritto nella console arriva sull'ingresso, una
# riga per campo (server, porta, nome utente, password o chiave, mittente, destinatari). Il lavoro lo fa
# strumenti/posta.py: prima manda un'email di prova, e solo se parte scrive il file dell'impianto e i segreti.
set -uo pipefail
: "${TAKIT_IMPIANTO:?questo file va lanciato dalla console, su un server che ha il suo file impianto}"
exec python3 "$TAKIT_RADICE/strumenti/posta.py" imposta --impianto "$TAKIT_IMPIANTO"
