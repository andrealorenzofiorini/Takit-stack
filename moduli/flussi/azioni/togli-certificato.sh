#!/usr/bin/env bash
# Toglie a Node-RED il certificato di un programma: il TAK Server non gli da' piu' nessun canale (il comando della
# guida, UserManager.jar certmod -D, come "Revoca l'accesso a un programma") e i suoi file escono da Node-RED.
# Non e' una revoca: con "Dai a Node-RED il certificato di un programma" e lo stesso nome il programma rientra.
# Riceve una riga: il nome del programma. Se il nome non c'e', dice quali programmi ci sono.
set -uo pipefail
: "${TAKIT_DATI:?manca TAKIT_DATI: questo file lo lancia la console}" "${TAKIT_SEGRETI:?}"
QUI=$(cd "$(dirname "$0")" && pwd)
NUCLEO="$QUI/../../nucleo-tak/servizi"
source "$NUCLEO/comune.sh"
source "$NUCLEO/programmi.sh"
source "$QUI/../servizi/comune.sh"
IFS= read -r NOME || true
fine() { echo; echo "== In breve"; echo "ERRORE: $1"; echo "  I programmi creati da questa console:"; elenco_dei_programmi; exit 1; }

[[ "${NOME:-}" =~ $RE_NOME_PROGRAMMA ]] || fine "indicare il nome del programma come è stato creato (lettere, cifre e trattini)."
[ -f "$PROGRAMMI/$NOME" ] || fine "\"$NOME\" non è un programma creato da questa console: non tocco certificati fatti in altro modo."
"$D" inspect "$SERVER" >/dev/null 2>&1 || fine "il TAK Server non è acceso: prima va acceso dalla sua pagina."

echo "== Programma \"$NOME\""
if [ -s "$FILES/$NOME.pem" ] && [ ! -f "$PROGRAMMI/$NOME.tolto" ]; then
  echo "  rimozione dagli utenti del TAK Server..."
  togli_il_programma "$NOME" || fine "$PROGRAMMA_DIFETTO"
else
  echo "  nel TAK Server non aveva già più canali"
fi
rm -f "$CERTIFICATI/$NOME.pem" "$CERTIFICATI/$NOME.key"
echo "  tolti i suoi file da Node-RED"
echo
echo "== In breve"
echo "✔ Il programma \"$NOME\" non ha più canali nel TAK Server e Node-RED non ha più il suo certificato."
echo "  Un flusso che lo usava non si ricollega più: va modificato o rimosso nell'editor."
echo "  Non è una revoca del certificato: per riabilitarlo basta \"Dai a Node-RED il certificato di un programma\" con lo stesso nome."
echo "  I programmi creati da questa console:"
elenco_dei_programmi
exit 0
