#!/usr/bin/env bash
# Il collaudo del server: guarda se i moduli rispondono, che cosa ha detto l'ultimo giro di sorveglianza, e preme in
# fila tutti i pulsanti di prova dei moduli in uso (quelli con "collaudo": true nella scheda). Non ripara niente e non
# cambia niente di importante: fa un backup, manda un'email di prova. Il lavoro lo fa strumenti/collaudo.py; il file
# con tutti i dettagli va in TAKIT_CONSEGNA, e la console lo lascia scaricare anche quando il collaudo non passa.
set -uo pipefail
: "${TAKIT_IMPIANTO:?questo file va lanciato dalla console, su un server che ha il suo file impianto}"
exec python3 "$TAKIT_RADICE/strumenti/collaudo.py" --impianto "$TAKIT_IMPIANTO"
