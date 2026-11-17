#!/usr/bin/env bash
# Il pulsante "Crea o cambia un utente": un nome e una password per una persona, e il canale in cui metterla.
# Di norma gli utenti li crea il portale; questo serve per le prove e per quando il portale non c'e'.
# Lo lancia la console: nome, password e canale arrivano sulle prime tre righe dell'ingresso.
set -uo pipefail
: "${TAKIT_SEGRETI:?manca TAKIT_SEGRETI: questo file lo lancia la console}"
QUI=$(cd "$(dirname "$0")" && pwd)
source "$QUI/../servizi/elenco/controlla.sh"

IFS= read -r NOME || true
IFS= read -r PAROLA || true
IFS= read -r CANALE || true
RE='^[A-Za-z0-9][A-Za-z0-9-]{4,39}$'
[[ ${NOME:-} =~ $RE ]] || { echo "ERRORE: il nome utente non e' valido."; exit 1; }
[[ ${CANALE:-} =~ $RE ]] || { echo "ERRORE: il nome del canale non e' valido."; exit 1; }
[ "${#PAROLA}" -ge 12 ] || { echo "ERRORE: la password deve avere almeno 12 caratteri."; exit 1; }
if [ "$("$D" inspect -f '{{.State.Running}}' "$LOGIN" 2>/dev/null)" != "true" ]; then
  echo "ERRORE: il login non e' acceso: l'utente si crea a login acceso."
  exit 1
fi

# Il programma gira dentro Authentik; nome, password e canale passano dall'ambiente, non dalla riga di comando.
detto=$(mktemp)
trap 'rm -f "$detto"' EXIT
esito=$(U="$NOME" P="$PAROLA" C="$CANALE" "$D" exec -e U -e P -e C "$LOGIN" ak shell -c "$(cat "$QUI/../servizi/elenco/utente.py")" \
          2>"$detto" | sed -n 's/^TAKIT-ESITO //p' | tail -n 1)

echo "== In breve"
case "$esito" in
  CREATO\ *|CAMBIATO\ *)
    if [ "${esito%% *}" = "CREATO" ]; then
      echo "✔ Utente \"$NOME\" creato nel login."
    else
      echo "✔ Utente \"$NOME\": c'era gia'. La password e' quella nuova."
    fi
    if [ "${esito##* }" = "GRUPPO-NUOVO" ]; then
      echo "✔ Canale \"$CANALE\" creato (nel login e' il gruppo tak_$CANALE): l'utente c'e' dentro."
    else
      echo "✔ L'utente e' nel canale \"$CANALE\" (nel login e' il gruppo tak_$CANALE)."
    fi ;;
  PROTETTO)
    echo "ERRORE: \"$NOME\" esiste gia' e non e' un utente qualunque (un amministratore del login o un utente di servizio): da qui non si cambia."
    exit 1 ;;
  GRUPPO-PROTETTO)
    echo "ERRORE: nel login il gruppo tak_$CANALE da' i poteri di amministratore: da qui non ci si mette nessuno."
    exit 1 ;;
  *)
    echo "ERRORE: il login non ha creato l'utente${esito:+ (${esito#ERRORE })}. Ultime righe:"
    tail -n 6 "$detto" | cut -c1-220 | sed 's/^/  /'
    exit 1 ;;
esac

# Il TAK Server lo vedra'? Lo si chiede all'elenco, con le sue stesse domande.
if prova_l_elenco; then
  read -r _ _ canali <<< "$ELENCO_ESITO"
  case ", $canali," in
    *", tak_$CANALE,"*) echo "✔ L'elenco che legge il TAK Server lo mostra gia'." ;;
    *) echo "! L'utente e' nel login, ma l'elenco che legge il TAK Server non mostra ancora il canale: riprova tra un minuto con \"Controlla l'elenco di utenti e gruppi\"." ;;
  esac
else
  echo "! L'utente e' nel login, ma l'elenco che legge il TAK Server non risponde: premi \"Controlla l'elenco di utenti e gruppi\"."
fi
