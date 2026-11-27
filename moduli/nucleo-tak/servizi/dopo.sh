#!/usr/bin/env bash
# Dopo l'accensione: mette sulla porta dell'arruolamento il certificato pubblico ottenuto dall'ingresso,
# aspetta che il TAK Server risponda, registra il certificato dell'amministratore e prepara quello per gli
# altri moduli dello stack.
# Si puo' rilanciare: quello che e' gia' a posto non viene rifatto.
set -uo pipefail
: "${TAKIT_DATI:?manca TAKIT_DATI: questo file lo lancia il motore}" "${TAKIT_SEGRETI:?}"
QUI_SERVIZI=$(cd "$(dirname "$0")" && pwd)
source "$QUI_SERVIZI/comune.sh"
source "$QUI_SERVIZI/arruolamento.sh"
source "$QUI_SERVIZI/per-i-servizi.sh"

# la configurazione e' stata cambiata a server acceso (lo dice prepara.sh): va riletta
if [ -e "$DA_RIAVVIARE" ]; then TAKIT_RIAVVIA=si; fi
# il database e' ripartito (o e' stato rifatto) dopo il TAK Server: il TAK Server va fatto ripartire dopo di lui
if [ -z "${TAKIT_RIAVVIA:-}" ] && database_partito_dopo; then
  echo "  il database e' partito dopo il TAK Server: il TAK Server riparte, per collegarsi a quello di adesso"
  TAKIT_RIAVVIA=si
fi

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
  rm -f "$DA_RIAVVIARE"
  echo "  ✔ ripartito: risponde sulla porta 8443"
fi

if elenco_in_uso; then
  echo "== Utenti e gruppi"
  # il TAK Server deve arrivare all'elenco del login: stesso controllo che farebbe lui, dal suo contenitore
  if "$D" exec "$SERVER" bash -c '(exec 3<>/dev/tcp/takit-elenco/3389) 2>/dev/null'; then
    echo "  ✔ il TAK Server raggiunge l'elenco del login"
  else
    echo "! Il TAK Server non raggiunge l'elenco di utenti e gruppi: nome e password non verranno accettati."
    echo "    Nella pagina del login premi \"Controlla l'elenco di utenti e gruppi\"."
  fi
fi

echo "== Diario del database"
sistema_il_diario

echo "== Amministratore"
sleep "${TAKIT_ATTESA_PARTI:-20}"     # le parti del server partono una dopo l'altra: quella degli utenti e' tra le ultime
registrato=""
for tentativo in 1 2 3 4 5 6; do
  if "$D" exec "$SERVER" bash -c 'cd /opt/tak && java -jar utils/UserManager.jar certmod -A certs/files/admin.pem' >/dev/null 2>&1; then
    registrato=si
    break
  fi
  sleep "${TAKIT_ATTESA_PARTI:-15}"
done
if [ -z "$registrato" ]; then
  echo "ERRORE: non sono riuscito a registrare il certificato dell'amministratore. Riprova con \"Aggiorna l'installazione\"."
  exit 1
fi
echo "  ✔ certificato dell'amministratore registrato"

echo "== Certificato per gli altri moduli"
certificato_per_i_servizi || exit 1
exit 0
