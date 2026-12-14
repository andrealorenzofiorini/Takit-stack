#!/usr/bin/env bash
# "Aggiungi un'organizzazione": aggiunge un'organizzazione ad aprs2tak (nome, canale, nominativi) e crea subito il suo
# certificato (azioni/comune.sh). I campi arrivano sull'ingresso, uno per riga: nome, canale, nominativi.
# Per elenchi lunghi, zona, aspetto sulla mappa e nomi delle stazioni c'e' la pagina APRS: il campo "riga" della
# console non ha spazi e ha al massimo 128 caratteri.
set -uo pipefail
: "${TAKIT_DATI:?manca TAKIT_DATI: questo file lo lancia la console}" "${TAKIT_SEGRETI:?}" "${TAKIT_DOMINIO:?}"
QUI=$(cd "$(dirname "$0")" && pwd)
NUCLEO="$QUI/../../nucleo-tak/servizi"
source "$NUCLEO/comune.sh"
source "$NUCLEO/per-i-servizi.sh"
source "$NUCLEO/programmi.sh"
source "$QUI/comune.sh"
umask 077
IFS= read -r NOME || true
IFS= read -r CANALE || true
IFS= read -r NOMINATIVI || true
fine() { echo; echo "== In breve"; echo "ERRORE: $1"; shift; for r in "$@"; do echo "  $r"; done; exit 1; }

aprs_installato || fine "Impossibile aggiungere l'organizzazione: aprs2tak non è installato su questo server." \
  "Installare il modulo APRS dalla console e riprovare. Nessuna modifica."
case "${CANALE:-}" in
  *,*) fine "Impossibile aggiungere l'organizzazione: va indicato un solo canale." \
         "Ogni organizzazione scrive in un canale suo: scegliere un solo canale e riprovare. Nessuna modifica." ;;
esac
CANALE=$(printf '%s' "${CANALE:-}" | sed 's/^ *//; s/ *$//')
canale_del_programma_valido "$CANALE" || fine "Impossibile aggiungere l'organizzazione: $PROGRAMMA_DIFETTO" "Nessuna modifica."

echo "== Organizzazione \"${NOME:-}\""
if ! uscita=$(aprs organizzazione aggiungi --nome "${NOME:-}" --canale "$CANALE" --nominativi "${NOMINATIVI:-}" 2>&1); then
  motivo=$(printf '%s\n' "$uscita" | sed -n 's/^ERRORE: //p' | tail -n 1)
  fine "Impossibile aggiungere l'organizzazione: ${motivo:-$(printf '%s' "$uscita" | tail -n 1)}"
fi
CODICE=$(printf '%s\n' "$uscita" | sed -n 's/.*(codice \([a-z0-9-]*\)).*/\1/p' | head -n 1)
echo "  ✔ aggiunta ad aprs2tak (codice ${CODICE:-?}): $(printf '%s\n' "$uscita" | sed -n 's/.*: \([0-9]* nominativi\)\.$/\1/p' | head -n 1)"

problema=""
if ! command -v openssl >/dev/null 2>&1; then problema="su questo server manca openssl"
elif ! "$D" inspect "$SERVER" >/dev/null 2>&1; then problema="il TAK Server non è attivo"
elif [ ! -s "$FILES/ca.pem" ]; then problema="autorità del TAK Server non trovata"
else
  echo "== Certificato"
  allinea_i_certificati || problema="${CERT_ERRORI[0]}"
fi
echo
echo "== In breve"
if [ -n "$problema" ]; then
  echo "ERRORE: Organizzazione \"$NOME\" aggiunta, ma creazione del certificato non riuscita: $problema."
  echo "  Senza certificato le sue stazioni non arrivano sulla mappa. Risolvere il problema e premere"
  echo "  «Aggiorna i certificati delle organizzazioni»."
  exit 1
fi
echo "✔ Organizzazione \"$NOME\" aggiunta: le sue stazioni compaiono nel canale \"$CANALE\" appena trasmettono."
echo "  Il codice è \"${CODICE:-?}\". Zona, aspetto sulla mappa e nomi delle stazioni si impostano dalla pagina APRS."
echo "  Per vederle, gli utenti devono far parte del canale \"$CANALE\" (gruppo \"tak_$CANALE\" del portale)."
exit 0
