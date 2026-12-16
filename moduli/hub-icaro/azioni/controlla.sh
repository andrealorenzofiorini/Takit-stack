#!/usr/bin/env bash
# Pulsante "Controlla l'Hub di ICARO": dice se l'Hub risponde e con che versione, se usa il login di questo server,
# se e' collegato al TAK Server (dal 13/12/2026, "Certificato TAK dell'Hub"), se database e lavoratore sono accesi, quanto spazio occupano le sue cartelle e se il disco del database si sta
# riempiendo (anche con i backup che ICARO fa da se'). Non cambia nulla.
set -uo pipefail
: "${TAKIT_DATI:?manca TAKIT_DATI: questo file lo lancia la console}" "${TAKIT_SEGRETI:?}"
source "$(cd "$(dirname "$0")" && pwd)/../servizi/comune.sh"
male=0
echo "== Hub di ICARO"
if salute_dell_hub; then
  echo "  ✔ risponde${VERSIONE_HUB:+ (versione $VERSIONE_HUB)}"
  in_uso=$(cat "$IN_USO" 2>/dev/null || true)
  [ -z "$in_uso" ] || [ -z "$VERSIONE_HUB" ] || [ "$in_uso" = "$VERSIONE_HUB" ] || echo "  ! lo stack ha installato la $in_uso, l'Hub dice di essere la $VERSIONE_HUB"
elif [ "$SALUTE" = "PARTE" ]; then
  male=1; echo "ERRORE: l'Hub risponde, ma segnala un'anomalia. Se e' appena stato avviato, riprovare tra un minuto."
else
  echo "ERRORE: l'Hub non risponde. Provare con \"Riavvia\" in questa pagina; se la situazione non cambia, \"Mostra il registro\"."
  echo "== In breve"
  echo "ERRORE: L'Hub di ICARO non risponde."
  exit 1
fi
if login_dell_hub; then
  echo "  ✔ usa il login di questo server"
else
  male=1; echo "ERRORE: non usa il login di questo server ($LOGIN_HUB): premere \"Aggiorna l'installazione\"."
fi
# Il collegamento con il TAK Server con il certificato dell'Hub: l'Hub lo dice in /api/tak/status, senza login. Il
# file del programma dice canali (riga 1) e verso (riga 2: "legge"; "entrambi" se registrato con la 2.5.7 o la 2.5.8)
programma="$TAKIT_DATI/nucleo-tak/programmi/hub-icaro"
canali=""; tolto=""; verso="legge soltanto"
if [ -f "$programma.tolto" ]; then tolto=1
elif [ -f "$programma" ]; then
  canali="\"$(head -n 1 "$programma" | sed 's/, /", "/g')\""
  [ "$(sed -n 2p "$programma")" = "entrambi" ] && verso="scrive e legge"
fi
tak=$(PORTA="$PORTA" python3 -I - <<'PY' 2>/dev/null || echo "NON-SO"
import json, os, re, urllib.request
with urllib.request.urlopen(f"http://127.0.0.1:{os.environ['PORTA']}/api/tak/status", timeout=10) as r:
    d = json.loads(r.read(200000).decode())
i = d.get("ingress") if isinstance(d, dict) and isinstance(d.get("ingress"), dict) else {}
e = re.sub(r"[^\w .:/()'-]", "", str(i.get("lastError") or ""))[:160]
print("COLLEGATO" if i.get("connected") is True else ("SENZA" if not i.get("certConfigured") else "ATTESA " + e))
PY
)
case "$tak" in
  COLLEGATO)
    if [ -n "$tolto" ]; then
      echo "  ! collegato al TAK Server, ma senza canali: l'accesso è stato revocato dalla pagina del TAK Server"
    else
      echo "  ✔ collegato al TAK Server${canali:+ nei canali $canali} ($verso): ICARO Web mostra quello che vi arriva"
      [ "$verso" = "scrive e legge" ] && echo "    ! scrive anche: per tornare alla sola lettura, premere di nuovo \"Certificato TAK dell'Hub\""
    fi ;;
  SENZA)
    if [ -n "$canali" ]; then
      male=1; echo "ERRORE: il certificato TAK dell'Hub è registrato, ma l'Hub non lo trova: premere di nuovo \"Certificato TAK dell'Hub\"."
    else
      echo "  - non collegato al TAK Server: ICARO Web mostra i dati TAK solo con \"EUD di emergenza\" (pulsante \"Certificato TAK dell'Hub\")"
    fi ;;
  ATTESA*)
    male=1; motivo=${tak#ATTESA }
    echo "ERRORE: l'Hub ha il certificato TAK ma non è collegato al TAK Server${motivo:+ ($motivo)}." ;;
  *) echo "  ! stato del collegamento con il TAK Server non disponibile" ;;
esac
for coppia in "$DB:database" "$LAVORATORE:lavoratore (meteo, radar, vento)" "$PAGINE:pagine"; do
  if acceso "${coppia%%:*}"; then echo "  ✔ ${coppia#*:}: acceso"; else male=1; echo "ERRORE: ${coppia#*:}: non e' acceso."; fi
done
# (14/12/2026) Le pagine (nginx, non l'utente 1000) devono poter leggere le cartelle di carte e meteo che montano: se
# no, "Permission denied" e in ICARO Web niente livelli meteo ne' carte. Le rimette a posto la preparazione.
chiuse=()
for c in carte/icaro-tiles carte/www cache/icaro-meteo cache/www-meteo/gfs cache/www-meteo/openmeteo cache/www-meteo/snow; do
  [ -d "$CARTELLA/$c" ] || continue
  permessi=$(stat -c %a "$CARTELLA/$c" 2>/dev/null)
  case "${permessi: -1}" in 5|7) ;; *) chiuse+=("$c") ;; esac
done
if [ "${#chiuse[@]}" -eq 0 ]; then
  echo "  ✔ pagine: possono leggere carte e meteo"
else
  male=1; echo "ERRORE: le pagine non possono leggere ${chiuse[*]}: in ICARO Web mancano livelli meteo e carte. Premere \"Aggiorna l'installazione\"."
fi
echo "== Spazio"
for coppia in "carte:carte e altimetria" "cache:meteo (si scarica di nuovo automaticamente)" "database:database" "dati:dati dell'Hub" \
              "backup-icaro:backup fatti da ICARO (restano qui, fuori dai backup dello stack)"; do
  quanto=$(du -sm "$CARTELLA/${coppia%%:*}" 2>/dev/null | cut -f1)
  echo "  ${coppia#*:}: ${quanto:-?} MB"
done
libero=$(df -Pk "$CARTELLA/carte" 2>/dev/null | awk 'NR==2 {print int($4/1048576)}')
echo "  spazio libero dove stanno le carte: ${libero:-?} GB"
# (16/12/2026) "carte e altimetria" conta anche le pagine di ICARO Web e le altre carte (1170 MB su takit lab), mentre qui
# si guarda solo la cartella delle carte Topo Alpi: "la cartella delle carte e' vuota" sotto 1170 MB confondeva
[ -n "$(ls -A "$CARTELLA/carte/icaro-tiles" 2>/dev/null)" ] || echo "  ! nessuna carta Topo Alpi sul server (cartella icaro-tiles vuota): ICARO Web non trova base, curve di livello e rilievo"
# ICARO fa da se' un backup ogni giorno (database e impostazioni, ne tiene 7) e ogni settimana delle tabelle OSM (decine
# di GB, ne tiene 2), in backup-icaro: di solito sullo stesso disco del database. La soglia e' quella della sorveglianza.
stretto=""
disco=$(df -Pk "$CARTELLA/backup-icaro" 2>/dev/null | awk 'NR==2 {printf "%d %d %d %s", $2/1048576, $4/1048576, $5+0, $6}')
if [ -n "$disco" ]; then
  read -r totale_gb libero_gb pieno punto <<< "$disco"
  punto_db=$(df -Pk "$CARTELLA/database" 2>/dev/null | awk 'NR==2 {print $6}')
  stesso=""; [ "$punto_db" != "$punto" ] || stesso=", lo stesso del database"
  echo "  disco dei backup di ICARO$stesso: liberi $libero_gb GB su $totale_gb, pieno al $pieno%"
  if [ "$pieno" -ge "${TAKIT_DISCO_AVVISO:-80}" ]; then
    stretto=1
    echo "  ! lo spazio stringe. ICARO fa da se' un backup ogni giorno e uno delle carte OSM ogni settimana, in"
    echo "    backup-icaro. Lo stack mette gia' database e dati dell'Hub nei suoi backup: quelli di ICARO si possono"
    echo "    spegnere dalla sua gestione (\"Apri la gestione di ICARO\", pagina Backup)."
  fi
fi
echo "== In breve"
if [ "$male" = 0 ]; then
  if [ -n "$stretto" ]; then
    echo "✔ L'Hub di ICARO funziona e usa il login di questo server, ma il disco del database si sta riempiendo: vedere sopra."
  else
    echo "✔ L'Hub di ICARO funziona e usa il login di questo server."
  fi
  exit 0
fi
echo "ERRORE: L'Hub di ICARO e' acceso, ma presenta anomalie: vedere sopra."
exit 1
