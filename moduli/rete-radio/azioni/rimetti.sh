#!/usr/bin/env bash
# Rimette la rete dei gateway da un backup (registro, chiavi, certificato e canale dei gateway nuovi, icone, dati degli
# impianti). Lo lancia il ripristino dei backup con la rete radio spenta; dopo, il ripristino la reinstalla: mesh2tak
# rifa' gli utenti dei gateway e ripubblica le loro registrazioni, cosi' i gateway non vanno approvati di nuovo. Su un
# server nuovo le chiavi SSH del server sono diverse: i gateway le rileggono dalla loro registrazione, via HTTPS.
# Rilievo e luoghi non stanno nel backup (si riscaricano): se su questo server c'erano, restano.
set -uo pipefail
: "${TAKIT_COPIA_CARTELLA:?questo file lo lancia il ripristino dei backup}"
R=${TAKIT_PROVA_RADICE:-}          # solo per le prove: un server finto dentro una cartella
ARCHIVIO="$TAKIT_COPIA_CARTELLA/rete-radio.tar"
PRIMA=.prima-del-ripristino
if [ ! -s "$ARCHIVIO" ]; then
  echo "ERRORE: nel backup manca rete-radio.tar"
  exit 1
fi
if ! elenco=$(tar -tf "$ARCHIVIO" 2>/dev/null); then
  echo "ERRORE: rete-radio.tar del backup è danneggiato: la rete radio è rimasta invariata"
  exit 1
fi
fuori=$(printf '%s\n' "$elenco" | grep -vE '^(\./)?(etc/mesh2tak-rete|var/lib/mesh2tak-rete)(/|$)' | head -n 1)
if [ -n "$fuori" ]; then
  echo "ERRORE: rete-radio.tar del backup contiene altri file ($fuori): non viene aperto"
  exit 1
fi
rimetti_com_era() {
  for d in etc/mesh2tak-rete var/lib/mesh2tak-rete; do
    if [ -e "$R/$d$PRIMA" ]; then rm -rf "$R/$d"; mv "$R/$d$PRIMA" "$R/$d"; fi
  done
}
for d in etc/mesh2tak-rete var/lib/mesh2tak-rete; do
  rm -rf "$R/$d$PRIMA"
  if [ -e "$R/$d" ] && ! mv "$R/$d" "$R/$d$PRIMA"; then
    rimetti_com_era
    echo "ERRORE: impossibile mettere da parte /$d: la rete radio è rimasta invariata"
    exit 1
  fi
done
if ! tar -C "${R:-/}" -xpf "$ARCHIVIO" --same-owner; then
  rimetti_com_era
  echo "ERRORE: rete-radio.tar del backup non si apre: la rete radio è rimasta com'era"
  exit 1
fi
for x in terreno luoghi; do
  vecchio="$R/var/lib/mesh2tak-rete$PRIMA/servizio/$x"
  if [ -d "$vecchio" ] && [ -d "$R/var/lib/mesh2tak-rete/servizio" ] && [ ! -e "$R/var/lib/mesh2tak-rete/servizio/$x" ]; then
    mv "$vecchio" "$R/var/lib/mesh2tak-rete/servizio/$x"
  fi
done
rm -rf "$R/etc/mesh2tak-rete$PRIMA" "$R/var/lib/mesh2tak-rete$PRIMA"
echo "✔ rete dei gateway rimessa: $(find "$R/etc/mesh2tak-rete/chiavi" -mindepth 1 -maxdepth 1 -type f 2>/dev/null | wc -l) gateway con la loro chiave"
