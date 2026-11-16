#!/usr/bin/env bash
# Dopo l'accensione: aspetta che il TAK Server risponda e registra il certificato dell'amministratore.
# Si puo' rilanciare: registrare due volte lo stesso certificato non fa danni.
set -uo pipefail
D=${TAKIT_DOCKER:-docker}
SERVER=takit-nucleo-tak-server-1
echo "== Avvio del TAK Server"
echo "  aspetto che risponda (al primo avvio servono alcuni minuti)..."
pronto=""
for _ in $(seq 1 90); do
  if (exec 3<>/dev/tcp/127.0.0.1/8443) 2>/dev/null; then pronto=si; break; fi
  if [ "$("$D" inspect -f '{{.State.Running}}' "$SERVER" 2>/dev/null)" != "true" ]; then break; fi
  sleep 5
done
if [ -z "$pronto" ]; then
  echo "ERRORE: il TAK Server non risponde sulla porta 8443. Ultime righe del suo registro:"
  "$D" logs --tail 25 "$SERVER" 2>&1 || true
  exit 1
fi
echo "  ✔ risponde sulla porta 8443"
sleep 20     # le parti del server partono una dopo l'altra: quella degli utenti e' tra le ultime
for tentativo in 1 2 3 4 5 6; do
  if "$D" exec "$SERVER" bash -c 'cd /opt/tak && java -jar utils/UserManager.jar certmod -A certs/files/admin.pem' >/dev/null 2>&1; then
    echo "  ✔ certificato dell'amministratore registrato"
    exit 0
  fi
  sleep 15
done
echo "ERRORE: non sono riuscito a registrare il certificato dell'amministratore. Riprova con \"Aggiorna l'installazione\"."
exit 1
