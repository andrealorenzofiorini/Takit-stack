#!/usr/bin/env bash
# Configura l'allarme esterno: l'indirizzo che un servizio esterno da' per farsi chiamare, scritto nella console, arriva
# sull'ingresso. Il lavoro lo fa strumenti/salute.py: prima chiama l'indirizzo, e solo se risponde lo salva tra i
# segreti e accende la voce "campanello" dell'impianto. Da li' la sorveglianza lo chiama a ogni giro in cui tutto
# risponde; quando il servizio non lo sente piu' (server spento, senza rete, bloccato) scrive lui a chi amministra.
set -uo pipefail
: "${TAKIT_IMPIANTO:?questo file va lanciato dalla console, su un server che ha il suo file impianto}"
exec python3 "$TAKIT_RADICE/strumenti/salute.py" campanello-imposta --impianto "$TAKIT_IMPIANTO"
