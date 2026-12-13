#!/usr/bin/env bash
# Prova l'arruolamento di un utente senza un telefono: fa al TAK Server, da questo server, le stesse domande
# di un dispositivo che si arruola con nome e password (prova-arruolamento.py, qui accanto, dice quali e da dove
# vengono). Dice se il TAK Server accetta nome e password, se firma il certificato e quali canali da'
# all'utente. Non lascia nulla: il certificato di prova viene tolto e la sua chiave cancellata.
# Lo lancia la console: nome e password arrivano sulle prime due righe dell'ingresso, e non vengono scritti
# da nessuna parte.
set -euo pipefail
: "${TAKIT_DATI:?manca TAKIT_DATI: questo file lo lancia la console}" "${TAKIT_SEGRETI:?}"
QUI=$(cd "$(dirname "$0")" && pwd)
source "$QUI/../servizi/comune.sh"

IFS= read -r NOME || true
IFS= read -r PAROLA || true
[[ ${NOME:-} =~ ^[A-Za-z0-9][A-Za-z0-9._-]{3,63}$ ]] || { echo "ERRORE: il nome utente non e' valido."; exit 1; }
[ -n "${PAROLA:-}" ] || { echo "ERRORE: manca la password dell'utente."; exit 1; }
[ -n "${TAKIT_DOMINIO:-}" ] || { echo "ERRORE: manca il dominio del server: senza, non si sa con quale nome cercare il TAK Server."; exit 1; }
if [ "$("$D" inspect -f '{{.State.Running}}' "$SERVER" 2>/dev/null)" != "true" ]; then
  echo "ERRORE: il TAK Server non e' acceso: la prova richiede il server acceso."
  exit 1
fi
for f in ca.pem takit-servizi.pem takit-servizi.key; do
  if [ ! -s "$FILES/$f" ]; then
    echo "ERRORE: manca il certificato dei moduli, necessario per rimuovere il certificato di prova al termine."
    echo "  Nella pagina del TAK Server premere \"Aggiorna l'installazione\", poi riprovare."
    exit 1
  fi
done

codice=0
# nome e password passano dall'ambiente del programma, non dalla riga di comando
U="$NOME" P="$PAROLA" PS="$PASS_CERT" python3 -I "$QUI/prova-arruolamento.py" \
  "$NOME_SERVER" "$FILES/ca.pem" "$FILES/takit-servizi.pem" "$FILES/takit-servizi.key" | nascondi || codice=$?

if [ "$codice" -eq 0 ]; then
  echo "== Che cosa vuol dire"
  echo "  - Sono le domande che fa un dispositivo quando si arruola con nome e password, nello stesso ordine."
  echo "  - Se qui va tutto bene e un dispositivo non riesce ad arruolarsi con lo stesso utente, il guasto e' dal lato del dispositivo o della rete, non del server."
  if elenco_in_uso; then
    echo "  - Nome e password li ha controllati il login, attraverso l'elenco di utenti e gruppi; i canali vengono dai gruppi del portale."
  fi
fi
exit "$codice"
