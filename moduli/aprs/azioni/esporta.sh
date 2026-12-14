#!/usr/bin/env bash
# Per i backup: organizzazioni, elenchi dei nominativi e certificati delle organizzazioni, in un archivio nella
# cartella indicata dal programma dei backup. L'archivio contiene le chiavi dei certificati: lo cifra il backup.
set -uo pipefail
: "${TAKIT_COPIA_CARTELLA:?questo file lo lancia il programma dei backup}"
R=${TAKIT_PROVA_RADICE:-}          # solo per le prove: un server finto dentro una cartella
dentro=()
for x in impostazioni.json certificati avvisi.json; do
  [ -e "$R/var/lib/aprs2tak/$x" ] && dentro+=("var/lib/aprs2tak/$x")
done
if [ "${#dentro[@]}" -eq 0 ]; then
  echo "ERRORE: Backup di APRS non riuscito: aprs2tak non è installato su questo server (manca /var/lib/aprs2tak)."
  exit 1
fi
umask 077
codice=0
tar -C "${R:-/}" -cf "$TAKIT_COPIA_CARTELLA/aprs.tar" --warning=no-file-changed "${dentro[@]}" || codice=$?
# 1 vuol dire "un file è cambiato durante la copia": il servizio scrive solo con file nuovi, la copia è valida
if [ "$codice" -gt 1 ] || [ ! -s "$TAKIT_COPIA_CARTELLA/aprs.tar" ]; then
  echo "ERRORE: Backup di APRS non riuscito (tar, codice $codice): verificare lo spazio sul disco."
  exit 1
fi
echo "✔ organizzazioni e certificati APRS salvati"
