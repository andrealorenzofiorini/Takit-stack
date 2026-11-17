#!/usr/bin/env bash
# Dopo l'accensione: mette sulla porta dell'arruolamento il certificato pubblico ottenuto dall'ingresso,
# aspetta che il TAK Server risponda e registra il certificato dell'amministratore.
# Si puo' rilanciare: quello che e' gia' a posto non viene rifatto.
set -uo pipefail
: "${TAKIT_DATI:?manca TAKIT_DATI: questo file lo lancia il motore}" "${TAKIT_SEGRETI:?}"
QUI_SERVIZI=$(cd "$(dirname "$0")" && pwd)
source "$QUI_SERVIZI/comune.sh"
source "$QUI_SERVIZI/arruolamento.sh"

aspetta_il_server() {
  local pronto=""
  for _ in $(seq 1 90); do
    if (exec 3<>"/dev/tcp/127.0.0.1/${TAKIT_PORTA_DEL_SERVER:-8443}") 2>/dev/null; then pronto=si; break; fi
    if [ "$("$D" inspect -f '{{.State.Running}}' "$SERVER" 2>/dev/null)" != "true" ]; then break; fi
    sleep 5
  done
  if [ -z "$pronto" ]; then
    echo "ERRORE: il TAK Server non risponde sulla porta 8443. Ultime righe del suo registro:"
    "$D" logs --tail 25 "$SERVER" 2>&1 | nascondi || true
    return 1
  fi
}

# In una installazione il server sta partendo proprio adesso: lo si lascia finire prima di qualunque riavvio.
# Chi ha appena cambiato i certificati (TAKIT_RIAVVIA) lo riavvia comunque: inutile aspettarlo due volte.
if [ -z "${TAKIT_RIAVVIA:-}" ]; then
  echo "== Avvio del TAK Server"
  echo "  aspetto che risponda (servono alcuni minuti)..."
  aspetta_il_server || exit 1
  echo "  ✔ risponde sulla porta 8443"
fi

echo "== Certificato pubblico per l'arruolamento"
certificato_dell_arruolamento || exit 1
scrivi_il_connettore_dell_arruolamento || exit 1

if [ -n "$LE_CAMBIATO$CONNETTORE_CAMBIATO${TAKIT_RIAVVIA:-}" ]; then
  echo "== Riavvio del TAK Server"
  permessi_del_pacchetto
  echo "  lo riavvio per fargli leggere certificati e configurazione (servono alcuni minuti)..."
  "$D" restart "$SERVER" >/dev/null || { echo "ERRORE: non riesco a riavviare il TAK Server. Prova con \"Riavvia\" nella sua pagina."; exit 1; }
  sleep "${TAKIT_ATTESA_RIAVVIO:-15}"    # la porta di prima resta aperta qualche istante: si aspetta che riparta davvero
  aspetta_il_server || exit 1
  echo "  ✔ ripartito: risponde sulla porta 8443"
fi

echo "== Amministratore"
sleep "${TAKIT_ATTESA_PARTI:-20}"     # le parti del server partono una dopo l'altra: quella degli utenti e' tra le ultime
for tentativo in 1 2 3 4 5 6; do
  if "$D" exec "$SERVER" bash -c 'cd /opt/tak && java -jar utils/UserManager.jar certmod -A certs/files/admin.pem' >/dev/null 2>&1; then
    echo "  ✔ certificato dell'amministratore registrato"
    exit 0
  fi
  sleep "${TAKIT_ATTESA_PARTI:-15}"
done
echo "ERRORE: non sono riuscito a registrare il certificato dell'amministratore. Riprova con \"Aggiorna l'installazione\"."
exit 1
