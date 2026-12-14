#!/usr/bin/env bash
# Disinstalla aprs2tak dal server: lo lancia il motore quando il modulo si disinstalla. Prima salva, in un backup che
# legge solo l'amministratore del server, organizzazioni, elenchi dei nominativi e certificati delle organizzazioni;
# se il backup non riesce, non rimuove nulla. aprs2tak lascia comunque i suoi dati in /var/lib/aprs2tak: reinstallando
# il modulo le organizzazioni ci sono ancora.
# I certificati delle organizzazioni restano registrati nel TAK Server: per rimuoverne l'accesso, il pulsante
# "Revoca l'accesso a un programma" del TAK Server (i programmi si chiamano aprs-<codice dell'organizzazione>).
set -uo pipefail
: "${TAKIT_DATI:?manca TAKIT_DATI: questo file lo lancia il motore}"
R=${TAKIT_PROVA_RADICE:-}          # solo per le prove: un server finto dentro una cartella
PROGRAMMA="$R/opt/aprs2tak/aprs2tak.py"
if [ ! -f "$PROGRAMMA" ]; then
  echo "  ✔ aprs2tak non è installato su questo server: nessuna modifica"
  exit 0
fi
umask 077
CARTELLA="$TAKIT_DATI/aprs/rimosso"
mkdir -p "$CARTELLA" && chmod 700 "$TAKIT_DATI/aprs" "$CARTELLA"
BACKUP="$CARTELLA/aprs-$(date +%Y%m%d-%H%M%S).tar"
echo "== Backup di organizzazioni e certificati"
dentro=()
for x in impostazioni.json certificati avvisi.json; do
  [ -e "$R/var/lib/aprs2tak/$x" ] && dentro+=("var/lib/aprs2tak/$x")
done
if [ "${#dentro[@]}" -gt 0 ]; then
  if ! tar -C "${R:-/}" -cf "$BACKUP" "${dentro[@]}" 2>/dev/null || [ ! -s "$BACKUP" ]; then
    rm -f "$BACKUP"
    echo "ERRORE: backup di organizzazioni e certificati non riuscito: nessuna modifica. Verificare lo spazio sul disco e riprovare."
    exit 1
  fi
  echo "  ✔ $BACKUP (lo legge solo l'amministratore del server)"
else
  echo "  nessuna organizzazione da salvare"
fi
echo "== Disinstallazione di aprs2tak"
python3 -I "$PROGRAMMA" disinstalla --si || exit 1
echo "  Le registrazioni dei certificati delle organizzazioni nel TAK Server restano: reinstallando il modulo, le"
echo "  organizzazioni riprendono a funzionare. Per revocarle: \"Revoca l'accesso a un programma\" del TAK Server."
