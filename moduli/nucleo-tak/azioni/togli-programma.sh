#!/usr/bin/env bash
# Toglie a un programma l'accesso al TAK Server: lo cancella dagli utenti del TAK Server con il comando della
# guida (UserManager.jar certmod -D). Vale solo per i programmi creati con "Crea il certificato per un programma".
# NON e' una revoca: il certificato resta valido come documento, ma il TAK Server non gli da' piu' nessun canale.
# Si puo' tornare indietro: premendo di nuovo "Crea il certificato per un programma" con lo stesso nome il
# programma rientra, con lo stesso certificato. La revoca vera (che non si disfa) e' un altro lavoro.
# Riceve una riga: il nome del programma. Se il nome non c'e', dice quali programmi ci sono.
set -uo pipefail
: "${TAKIT_DATI:?manca TAKIT_DATI: questo file lo lancia la console}" "${TAKIT_SEGRETI:?}"
QUI=$(cd "$(dirname "$0")" && pwd)
source "$QUI/../servizi/comune.sh"
source "$QUI/../servizi/programmi.sh"
IFS= read -r NOME || true

fine() { echo; echo "== In breve"; echo "ERRORE: $1"; echo "  I programmi creati da questa console:"; elenco_dei_programmi; exit 1; }

[[ "${NOME:-}" =~ $RE_NOME_PROGRAMMA ]] || fine "indicare il nome del programma come è stato creato (lettere, cifre e trattini)."
[ -f "$PROGRAMMI/$NOME" ] || fine "\"$NOME\" non è un programma creato da questa console: non tocco certificati fatti in altro modo."
[ -s "$FILES/$NOME.pem" ] || fine "il certificato di \"$NOME\" non c'è più sul server."
"$D" inspect "$SERVER" >/dev/null 2>&1 || fine "il TAK Server non è acceso: prima va acceso dalla sua pagina."

echo "== Programma \"$NOME\""
echo "  rimozione dagli utenti del TAK Server..."
togli_il_programma "$NOME" || fine "$PROGRAMMA_DIFETTO"
if [ "$(sed -n 3p "$PROGRAMMI/$NOME")" = "flussi" ]; then
  rm -f "$TAKIT_DATI/flussi/certificati/$NOME.pem" "$TAKIT_DATI/flussi/certificati/$NOME.key"
  echo "  era un programma di Node-RED: tolti anche i suoi file da Node-RED"
fi
echo
echo "== In breve"
echo "✔ Il programma \"$NOME\" non ha più canali nel TAK Server."
echo "  Se è collegato in questo momento, resta collegato fino al prossimo collegamento: per scollegarlo subito, dalla pagina del"
echo "  TAK Server aprire \"Operazioni automatiche\" e premere \"Riavvia il TAK Server\"."
echo "  Non è una revoca del certificato: per riabilitarlo basta \"Crea il certificato per un programma\" con lo stesso nome."
echo "  I programmi creati da questa console:"
elenco_dei_programmi
exit 0
