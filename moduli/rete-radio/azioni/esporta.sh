#!/usr/bin/env bash
# Per i backup: la rete dei gateway (registro, chiavi, certificato e canale dei gateway nuovi, icone, dati degli
# impianti) in un archivio nella cartella che dice il programma dei backup. Rilievo e luoghi no: si riscaricano.
set -uo pipefail
: "${TAKIT_COPIA_CARTELLA:?questo file lo lancia il programma dei backup}"
R=${TAKIT_PROVA_RADICE:-}          # solo per le prove: un server finto dentro una cartella
[ -d "$R/etc/mesh2tak-rete" ] || { echo "ERRORE: la rete radio non e' installata su questo server (manca /etc/mesh2tak-rete)"; exit 1; }
codice=0
tar -C "${R:-/}" -cf "$TAKIT_COPIA_CARTELLA/rete-radio.tar" --warning=no-file-changed \
    --exclude=var/lib/mesh2tak-rete/servizio/terreno --exclude=var/lib/mesh2tak-rete/servizio/luoghi \
    --exclude=var/lib/mesh2tak-rete/servizio/tmp etc/mesh2tak-rete var/lib/mesh2tak-rete || codice=$?
# 1 vuol dire "un file e' cambiato mentre lo copiavo": il servizio della pagina scrive ogni minuto, la copia c'e' lo stesso
if [ "$codice" -gt 1 ]; then
  echo "ERRORE: non riesco a salvare la rete dei gateway (tar, codice $codice)"
  exit 1
fi
echo "✔ rete dei gateway salvata"
