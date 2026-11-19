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
PROGRAMMI="$TAKIT_DATI/nucleo-tak/programmi"
IFS= read -r NOME || true

elenco() {
  local f n trovati=""
  for f in "$PROGRAMMI"/*; do
    [ -f "$f" ] || continue
    n=$(basename "$f"); case "$n" in *.tolto) continue ;; esac
    trovati=si
    if [ -f "$f.tolto" ]; then echo "  - $n: accesso tolto"; else echo "  - $n: canale \"$(head -n 1 "$f")\""; fi
  done
  [ -n "$trovati" ] || echo "  (nessun programma creato da questa console)"
}
fine() { echo; echo "== In breve"; echo "ERRORE: $1"; echo "  I programmi creati da questa console:"; elenco; exit 1; }

[[ "${NOME:-}" =~ ^[A-Za-z][A-Za-z0-9-]{4,39}$ ]] || fine "scrivi il nome del programma com'è stato creato (lettere, cifre e trattini)."
[ -f "$PROGRAMMI/$NOME" ] || fine "\"$NOME\" non è un programma creato da questa console: non tocco certificati fatti in altro modo."
[ -s "$FILES/$NOME.pem" ] || fine "il certificato di \"$NOME\" non c'è più sul server."
"$D" inspect "$SERVER" >/dev/null 2>&1 || fine "il TAK Server non è acceso: prima va acceso dalla sua pagina."

echo "== Programma \"$NOME\""
echo "  lo tolgo dagli utenti del TAK Server..."
if ! "$D" exec -e NOME="$NOME" "$SERVER" bash -c 'cd /opt/tak && java -jar utils/UserManager.jar certmod -D "certs/files/$NOME.pem"' >/dev/null 2>&1; then
  fine "il TAK Server non ha tolto il programma. Riprova tra un minuto; se resta così, prepara un rapporto per l'assistenza."
fi
date +%s > "$PROGRAMMI/$NOME.tolto"
echo
echo "== In breve"
echo "✔ Il programma \"$NOME\" non ha più canali nel TAK Server."
echo "  Se è collegato in questo momento, resta collegato finché non si ricollega: per staccarlo subito, dalla pagina del"
echo "  TAK Server apri \"Lo stack lo fa anche da solo\" e premi \"Fai ripartire il TAK Server\"."
echo "  Non è una revoca: per farlo rientrare basta \"Crea il certificato per un programma\" con lo stesso nome."
echo "  I programmi creati da questa console:"
elenco
exit 0
