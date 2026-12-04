#!/usr/bin/env bash
# Prima di accendere la pagina della revisione:
#   0. il programma: scaricato dalla sua release su GitHub e controllato (servizi/scarica.py), nella versione da
#      installare (REVISIONE_VERSIONE), in <dati>/revisione/scaricate/<versione>;
#   1. le cartelle: <dati>/revisione/programma (la copia di sola lettura che il contenitore usa) e
#      <dati>/revisione/interventi (gli interventi salvati, dell'utente del contenitore);
#   2. nel database del TAK Server, l'utente che puo' solo leggere tre tabelle (utente.sql del pacchetto), con la password
#      del segreto REVISIONE_DB_PASSWORD. Si fa da dentro il contenitore del database, come gli altri controlli dello
#      stack. Non tocca dati, tabelle o impostazioni del TAK Server;
#   3. con che orologio il TAK Server scrive gli orari (di solito l'ora universale): finisce in impostazioni.json.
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
mkdir -p "$CARTELLA/interventi" || { echo "ERRORE: non riesco a creare $CARTELLA."; exit 1; }
nuovo="$CARTELLA/.programma.nuovo"
rm -rf "$nuovo" && mkdir -p "$nuovo" && find "$SCARICATA/app" -maxdepth 1 -type f -exec cp {} "$nuovo"/ \; \
  && [ -f "$nuovo/revisione.py" ] && chmod 755 "$nuovo" && chmod 644 "$nuovo"/* \
  || { echo "ERRORE: non riesco a copiare il programma della revisione."; exit 1; }
rm -rf "$CARTELLA/programma" && mv "$nuovo" "$CARTELLA/programma" \
  || { echo "ERRORE: non riesco a mettere al suo posto il programma della revisione."; exit 1; }
chmod 755 "$CARTELLA" && chmod 700 "$CARTELLA/interventi"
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

echo "== Orologio del TAK Server"
fuso=0
if scarto=$("$D" exec "$TAK" date +%z 2>/dev/null) && [[ "$scarto" =~ ^([+-])([0-9]{2})([0-9]{2})$ ]]; then
  fuso=$(( (10#${BASH_REMATCH[2]} * 3600 + 10#${BASH_REMATCH[3]} * 60) ))
  [ "${BASH_REMATCH[1]}" = "-" ] && fuso=$(( -fuso ))
  if [ "$fuso" -eq 0 ]; then echo "  ✔ il TAK Server scrive gli orari in ora universale"
  else echo "  Il TAK Server scrive gli orari con un orologio spostato di $(( fuso / 60 )) minuti: la pagina ne terrà conto."
  fi
else
  echo "  Non riesco a chiedere l'ora al TAK Server (è spento?): considero che scriva in ora universale, come di solito."
fi
printf '{"fuso_del_tak": %s}\n' "$fuso" > "$CARTELLA/impostazioni.json.nuovo" && chmod 644 "$CARTELLA/impostazioni.json.nuovo" \
  && mv -f "$CARTELLA/impostazioni.json.nuovo" "$CARTELLA/impostazioni.json" \
  || { echo "ERRORE: non riesco a scrivere le impostazioni della revisione."; exit 1; }
exit 0
