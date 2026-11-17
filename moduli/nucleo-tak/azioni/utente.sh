#!/usr/bin/env bash
# Crea (o cambia) un utente del TAK Server con nome e password: con quelli un dispositivo chiede il suo
# certificato sulla porta dell'arruolamento. E' il comando della guida ufficiale:
#   java -jar UserManager.jar usermod -p <password> <nome>
# Lo lancia la console: nome e password arrivano sulle prime due righe dell'ingresso.
set -euo pipefail
: "${TAKIT_DATI:?manca TAKIT_DATI: questo file lo lancia la console}" "${TAKIT_SEGRETI:?}"
source "$(cd "$(dirname "$0")" && pwd)/../servizi/comune.sh"

IFS= read -r NOME || true
IFS= read -r PAROLA || true
[[ ${NOME:-} =~ ^[A-Za-z0-9][A-Za-z0-9-]{4,39}$ ]] || { echo "ERRORE: il nome utente non e' valido."; exit 1; }
# le regole del TAK Server sulla password (guida, "User Management"): meglio dirle qui che farsele dire da lui
SEGNI='[][_!@#$%^&*(){}+=~`|:;<>,./\?-]'      # i segni che la guida elenca
if [ "${#PAROLA}" -lt 15 ] || ! [[ $PAROLA =~ [A-Z] ]] || ! [[ $PAROLA =~ [a-z] ]] || ! [[ $PAROLA =~ [0-9] ]] \
   || ! printf '%s' "$PAROLA" | grep -q "$SEGNI"; then
  echo "ERRORE: il TAK Server vuole una password di almeno 15 caratteri con una maiuscola, una minuscola, una cifra e un segno."
  echo "  I segni che accetta: - _ ! @ # \$ % ^ & * ( ) { } [ ] + = ~ | : ; < > , . / ?"
  exit 1
fi
if elenco_in_uso; then
  echo "ERRORE: su questo server utenti e password stanno nel login, non nel TAK Server: un utente creato qui non potrebbe entrare."
  echo "  L'utente va creato nella pagina del login. Per farlo vedere in un canale va messo in un gruppo il cui nome inizia con tak_"
  exit 1
fi
if [ "$("$D" inspect -f '{{.State.Running}}' "$SERVER" 2>/dev/null)" != "true" ]; then
  echo "ERRORE: il TAK Server non e' acceso: l'utente si crea a server acceso."
  exit 1
fi
# nome e password passano dall'ambiente del comando dentro il contenitore, non da questa riga
if ! esito=$(U="$NOME" P="$PAROLA" "$D" exec -e U -e P "$SERVER" bash -c \
      'cd /opt/tak && java -jar utils/UserManager.jar usermod -p "$P" "$U"' 2>&1); then
  echo "ERRORE: il TAK Server non ha accettato l'utente. Ultime righe:"
  printf '%s\n' "$esito" | tail -n 6 | sed "s/$PASS_CERT/•••/g"
  exit 1
fi
echo "== In breve"
echo "✔ Utente \"$NOME\" pronto: puo' arruolare un dispositivo con il suo nome e la sua password."
echo "== Come si arruola un dispositivo"
echo "  - Indirizzo del server: $NOME_SERVER"
echo "  - Nell'app si sceglie il collegamento rapido (\"Quick Connect\") e si scrivono indirizzo, nome utente e password."
if [ ! -s "$FILES/$LE_NOME.jks" ]; then
  echo "! Il certificato pubblico per l'arruolamento non c'e' ancora: finche' manca, il collegamento rapido non funziona."
fi
