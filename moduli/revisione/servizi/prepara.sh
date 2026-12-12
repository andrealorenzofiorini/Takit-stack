#!/usr/bin/env bash
# Prima di accendere la pagina della revisione:
#   0. il programma: scaricato dalla sua release su GitHub e controllato (servizi/scarica.py), nella versione da
#      installare (REVISIONE_VERSIONE), in <dati>/revisione/scaricate/<versione>;
#   1. le cartelle: <dati>/revisione/programma (la copia di sola lettura che il contenitore usa, aggiornata file per
#      file: la cartella non si toglie mai) e <dati>/revisione/interventi (gli interventi salvati, dell'utente del
#      contenitore);
#   2. nel database del TAK Server, l'utente che puo' solo leggere tre tabelle (utente.sql del pacchetto), con la password
#      del segreto REVISIONE_DB_PASSWORD. Si fa da dentro il contenitore del database, come gli altri controlli dello
#      stack. Non tocca dati, tabelle o impostazioni del TAK Server.
# Si puo' rilanciare.
set -uo pipefail
: "${TAKIT_DATI:?manca TAKIT_DATI: questo file lo lancia il motore}" "${TAKIT_SEGRETI:?}"
QUI=$(cd "$(dirname "$0")" && pwd)
source "$QUI/comune.sh"

echo "== Programma della revisione"
: "${REVISIONE_VERSIONE:?manca REVISIONE_VERSIONE: questo file lo lancia il motore}"
python3 -I "$QUI/scarica.py" || exit 1
SCARICATA="$CARTELLA/scaricate/$REVISIONE_VERSIONE"

echo "== Cartelle della revisione"
P="$CARTELLA/programma"
mkdir -p "$CARTELLA/interventi" "$P" || { echo "ERRORE: non riesco a creare $CARTELLA."; exit 1; }
# Il programma si aggiorna DENTRO la cartella che il contenitore monta, un file alla volta; la cartella non si toglie
# mai. Un contenitore acceso continua a vedere la cartella che c'era quando e' partito: tolta e rifatta, vede una
# cartella cancellata e vuota, e la pagina risponde "errore non previsto" mentre il programma vecchio, in memoria,
# continua a rispondere ai controlli (laboratorio, 12/12/2026: fino alla 2.4.5 qui c'erano un "rm -rf" e un "mv").
# Che il contenitore usi poi il programma nuovo lo fanno il file dei servizi (con la versione tra le variabili:
# cambiata la versione, Docker rifà il contenitore) e servizi/dopo.sh (lo controlla, e se serve lo fa ripartire).
rm -rf "$CARTELLA/.programma.nuovo"                    # lasciata dalle versioni dello stack fino alla 2.4.5
for f in "$SCARICATA"/app/*; do
  [ -f "$f" ] || continue
  n=${f##*/}
  install -m 644 "$f" "$P/.$n.nuovo" && mv -f "$P/.$n.nuovo" "$P/$n" \
    || { echo "ERRORE: non riesco a copiare $n nel programma della revisione."; exit 1; }
done
for f in "$P"/* "$P"/.[!.]*; do                        # via quello che la versione installata non ha
  [ -e "$f" ] || [ -L "$f" ] || continue
  [ -f "$SCARICATA/app/${f##*/}" ] && [ ! -L "$f" ] && continue
  rm -rf -- "$f" || { echo "ERRORE: non riesco a togliere ${f##*/} dal programma della revisione."; exit 1; }
done
[ -f "$P/revisione.py" ] || { echo "ERRORE: nel programma della revisione manca revisione.py."; exit 1; }
chmod 755 "$CARTELLA" "$P" && chmod 700 "$CARTELLA/interventi"
if [ "$(id -u)" -eq 0 ]; then
  chown -R "$UTENTE_REVISIONE:$UTENTE_REVISIONE" "$CARTELLA/interventi" \
    || { echo "ERRORE: non riesco a dare la cartella degli interventi all'utente della revisione."; exit 1; }
fi
n=$(find "$CARTELLA/interventi" -maxdepth 1 -name '*.dati.json.gz' 2>/dev/null | wc -l)
echo "  ✔ cartelle pronte; interventi già salvati: $n"

echo "== Utente di sola lettura nel database del TAK Server"
password=$(sed -n "s/^REVISIONE_DB_PASSWORD=//p" "$TAKIT_SEGRETI" | head -n 1)
case "$password" in
  ''|*[!A-Za-z0-9_-]*) echo "ERRORE: il segreto REVISIONE_DB_PASSWORD manca o contiene segni non previsti."; exit 1 ;;
esac
if ! "$D" exec "$DB" pg_isready -U postgres >/dev/null 2>&1; then
  echo "ERRORE: il database del TAK Server non risponde: il TAK Server deve essere installato e acceso."
  exit 1
fi
sql=$(<"$SCARICATA/utente.sql")
if ! uscita=$(printf '%s\n' "${sql//@PASSWORD@/$password}" | timeout 120 "$D" exec -i "$DB" psql -U postgres -d cot -v ON_ERROR_STOP=1 -q -f - 2>&1); then
  echo "ERRORE: non riesco a creare nel database l'utente di sola lettura. Risposta del database:"
  printf '%s\n' "$uscita" | sed "s/$password/•••/g" | tail -n 8 | cut -c1-220 | sed 's/^/    /'
  exit 1
fi
echo "  ✔ utente takit_revisione: può solo leggere posizioni, chat e canali"

# Fino alla 2.4.5 qui si chiedeva l'ora al contenitore del TAK Server e la si scriveva in impostazioni.json, per
# spostare gli orari. Era sbagliato: servertime ha il fuso dalla V8 del TAK Server, e lo scrive il database (e' un
# istante). Le versioni 1.0.0 e 1.1.0 della revisione leggono quel file: senza, non spostano niente.
rm -f "$CARTELLA/impostazioni.json" "$CARTELLA/impostazioni.json.nuovo"
exit 0
