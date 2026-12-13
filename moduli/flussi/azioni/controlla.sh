#!/usr/bin/env bash
# "Controlla Node-RED": se risponde, con che versione e quanti flussi; e per ogni certificato dato a Node-RED,
# fino a quando vale, in che canale e' nel TAK Server e se da dentro Node-RED il collegamento al TAK Server
# riesce (servizi/prova-collegamento.js: si collega come farebbe un flusso, non manda niente). Non cambia nulla.
set -uo pipefail
: "${TAKIT_DATI:?manca TAKIT_DATI: questo file lo lancia la console}" "${TAKIT_DOMINIO:?}"
QUI=$(cd "$(dirname "$0")" && pwd)
source "$QUI/../servizi/comune.sh"
PROGRAMMI="$TAKIT_DATI/nucleo-tak/programmi"
problemi=0

echo "== Node-RED"
if ! acceso; then
  echo "  ✘ Node-RED è spento: premere \"Riavvia\" in questa pagina."
  problemi=1
elif risponde; then
  echo "  ✔ Node-RED $VERSIONE_NODE_RED risponde: $FLUSSI_NODE_RED"
else
  echo "  ✘ Node-RED è acceso ma non risponde. Ultime righe del suo registro:"
  "$D" logs --tail 10 "$CONTENITORE" 2>&1 | cut -c1-220 | sed 's/^/    /' || true
  problemi=1
fi

echo "== Certificati per il TAK Server"
n=0
for f in "$CERTIFICATI"/*.pem; do
  [ -f "$f" ] || continue
  nome=$(basename "$f" .pem)
  [ "$nome" = "ca" ] && continue
  n=$((n + 1))
  scade=$(openssl x509 -in "$f" -noout -enddate 2>/dev/null | sed 's/^notAfter=//')
  quando=$(date -u -d "$scade" '+%-d/%-m/%Y' 2>/dev/null || printf '%s' "$scade")
  if [ -f "$PROGRAMMI/$nome.tolto" ]; then
    canale="nel TAK Server non ha più canali"; problemi=1
  elif [ -f "$PROGRAMMI/$nome" ]; then
    case "$(sed -n 2p "$PROGRAMMI/$nome")" in scrive) cosa="scrive" ;; legge) cosa="legge" ;; *) cosa="legge e scrive" ;; esac
    canale="$cosa nel canale \"$(head -n 1 "$PROGRAMMI/$nome")\""
  else
    canale="non è un programma di questa console"
  fi
  if ! openssl x509 -in "$f" -noout -checkend 0 >/dev/null 2>&1; then
    echo "  ✘ $nome: scaduto il $quando. Premere \"Dai a Node-RED il certificato di un programma\" con un nuovo nome."
    problemi=1; continue
  fi
  collegamento="non provato (Node-RED non è acceso)"
  if acceso; then
    collegamento=$("$D" exec -i "$CONTENITORE" node - "$nome" "$NOME_TAK" 8089 /certs < "$QUI/../servizi/prova-collegamento.js" 2>/dev/null | tail -n 1)
    [ -n "$collegamento" ] || collegamento="errore: la prova non ha risposto"
  fi
  case "$collegamento" in
    ok) echo "  ✔ $nome: vale fino al $quando, $canale; da Node-RED il TAK Server lo accetta" ;;
    errore:*) echo "  ✘ $nome: vale fino al $quando, $canale; collegamento: ${collegamento#errore: }"; problemi=1 ;;
    *) echo "  - $nome: vale fino al $quando, $canale; collegamento $collegamento" ;;
  esac
done
[ "$n" -gt 0 ] || echo "  nessuno: per inviare o leggere dati del TAK Server premere \"Dai a Node-RED il certificato di un programma\""

echo
echo "== In breve"
if [ "$problemi" -eq 0 ]; then
  echo "✔ Node-RED funziona. L'editor è su https://${TAKIT_PAGINA:-flussi.$TAKIT_DOMINIO} (solo amministratori)."
  exit 0
fi
echo "ERRORE: anomalie rilevate: le righe con ✘ qui sopra indicano quali."
exit 1
