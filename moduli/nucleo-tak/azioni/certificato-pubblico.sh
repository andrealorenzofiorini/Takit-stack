#!/usr/bin/env bash
# Mette sulla porta dell'arruolamento il certificato pubblico piu' recente ottenuto dall'ingresso (guida
# ufficiale, Appendice E). Se e' cambiato, il TAK Server riparte per leggerlo.
# Lo lancia la console: da un pulsante, e da sola ogni notte (TAKIT_DI_NOTTE). Di notte, se non c'e' niente
# da fare, non dice niente: cosi' nella console restano solo le notti in cui e' successo qualcosa.
set -uo pipefail
: "${TAKIT_DATI:?manca TAKIT_DATI: questo file lo lancia la console}" "${TAKIT_SEGRETI:?}"
QUI=$(cd "$(dirname "$0")" && pwd)
source "$QUI/../servizi/comune.sh"
source "$QUI/../servizi/arruolamento.sh"
DI_NOTTE=${TAKIT_DI_NOTTE:-}
export TAKIT_ATTESA_CERTIFICATO=${TAKIT_ATTESA_CERTIFICATO:-1}     # qui non si aspetta: o c'e', o se ne riparla

if [ "$("$D" inspect -f '{{.State.Running}}' "$SERVER" 2>/dev/null)" != "true" ]; then
  [ -n "$DI_NOTTE" ] && exit 0       # spento apposta: di notte non lo si riaccende
  echo "ERRORE: il TAK Server non e' acceso: prima va acceso."
  exit 1
fi

detto=$(mktemp)
trap 'rm -f "$detto"' EXIT
if ! certificato_dell_arruolamento > "$detto" 2>&1 || ! scrivi_il_connettore_dell_arruolamento >> "$detto" 2>&1; then
  echo "== In breve"
  cat "$detto"
  exit 1
fi

if [ -z "$LE_CRT" ]; then                   # l'ingresso non ha (ancora) un certificato per questo nome
  [ -n "$DI_NOTTE" ] && exit 0
  echo "== In breve"
  cat "$detto"
  exit 1
fi

if [ -n "$LE_CAMBIATO$CONNETTORE_CAMBIATO" ]; then
  permessi_del_pacchetto
  if ! "$D" restart "$SERVER" >/dev/null; then
    echo "== In breve"
    echo "ERRORE: il certificato pubblico nuovo e' al suo posto, ma e' impossibile riavviare il TAK Server. Provare con \"Riavvia\"."
    exit 1
  fi
  sleep "${TAKIT_ATTESA_RIAVVIO:-15}"
  if ! aspetta_il_server > "$detto.avvio" 2>&1; then
    echo "== In breve"
    cat "$detto.avvio"; rm -f "$detto.avvio"
    exit 1
  fi
  rm -f "$detto.avvio"
  echo "== In breve"
  echo "✔ Certificato pubblico nuovo sulla porta dell'arruolamento, valido fino al $(scadenza "$LE_CRT")."
  echo "✔ Il TAK Server e' ripartito per leggerlo e risponde di nuovo."
  exit 0
fi

# Niente di nuovo. Resta da guardare che quello in uso non stia per scadere: vorrebbe dire che l'ingresso
# non riesce a rinnovarlo, e a quel punto i telefoni nuovi non si arruolano piu'.
# L'ingresso rinnova quando resta un terzo della durata; qui si avvisa quando ne resta meno di un sesto
# (15 giorni su 90): cosi' la regola vale anche se la durata dei certificati pubblici cambia.
inizio=$(date -d "$(openssl x509 -in "$LE_CRT" -noout -startdate 2>/dev/null | cut -d= -f2)" +%s 2>/dev/null) || inizio=""
fine=$(date -d "$(openssl x509 -in "$LE_CRT" -noout -enddate 2>/dev/null | cut -d= -f2)" +%s 2>/dev/null) || fine=""
if [ -z "$inizio" ] || [ -z "$fine" ]; then
  echo "== In breve"
  echo "ERRORE: impossibile leggere le date del certificato pubblico di $NOME_SERVER."
  exit 1
fi
if [ $((fine - $(date +%s))) -lt $(((fine - inizio) / 6)) ]; then
  echo "== In breve"
  echo "ERRORE: il certificato pubblico di $NOME_SERVER scade il $(scadenza "$LE_CRT") e l'ingresso non l'ha ancora rinnovato."
  echo "  Il motivo e' scritto nel registro dell'ingresso (pagina \"Ingresso\", \"Mostra il registro\")."
  exit 1
fi
[ -n "$DI_NOTTE" ] && exit 0
echo "== In breve"
echo "✔ Il certificato pubblico sulla porta dell'arruolamento e' gia' il piu' recente (valido fino al $(scadenza "$LE_CRT")): nessuna operazione necessaria."
