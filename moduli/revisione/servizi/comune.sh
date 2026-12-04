# Pezzo comune ai file del modulo Revisione. Da solo non fa nulla: lo legge con "source" chi lo usa, dopo aver
# controllato che TAKIT_DATI ci sia.

D=${TAKIT_DOCKER:-docker}
CONTENITORE=takit-revisione-1
DB=${TAKIT_PROVA_DB:-takit-nucleo-tak-db-1}            # il database del TAK Server
TAK=${TAKIT_PROVA_TAK:-takit-nucleo-tak-server-1}       # il TAK Server
PORTA=${TAKIT_PROVA_PORTA_REVISIONE:-19520}             # quella di servizi/compose.yaml; le prove la cambiano
CARTELLA="$TAKIT_DATI/revisione"
UTENTE_REVISIONE=10001                                   # l'utente del contenitore (servizi/compose.yaml)

acceso() { [ "$("$D" inspect -f '{{.State.Running}}' "$CONTENITORE" 2>/dev/null)" = "true" ]; }

# Fa una domanda alla pagina della revisione e stampa la risposta (JSON). Fallisce se non risponde.
chiedi() {
  python3 - "$PORTA" "$1" <<'FINE_PY' 2>/dev/null
import sys, urllib.request
with urllib.request.urlopen(f"http://127.0.0.1:{sys.argv[1]}{sys.argv[2]}", timeout=20) as r:
    sys.stdout.write(r.read(1 << 22).decode("utf-8"))
FINE_PY
}

# Legge lo stato della pagina (/api/stato) e lo dice in righe. Esce con 1 se la pagina non legge il database.
dici_lo_stato() {
  local stato
  stato=$(chiedi /api/stato) || { echo "  ✘ La pagina della revisione non risponde."; return 1; }
  printf '%s' "$stato" | python3 -c '
import json, sys, time
s = json.load(sys.stdin)
def giorno(t):
    return time.strftime("%d/%m/%Y %H:%M", time.localtime(t))
print("  ✔ La pagina della revisione risponde (versione %s)." % s.get("versione", "?"))
if not s.get("database"):
    print("  ✘ La pagina non riesce a leggere il database del TAK Server: %s" % (s.get("motivo") or "motivo non detto"))
    print("    Rimedio: in questa pagina, Manutenzione, \"Aggiorna l'installazione\". Se resta, serve un rapporto per l'assistenza.")
    sys.exit(1)
print("  ✔ Legge il database del TAK Server, in sola lettura. Canali: %d." % len(s.get("canali") or []))
if s.get("primo") is None:
    print("  Il TAK Server non ha ancora nessuna posizione: la pagina avrà qualcosa da mostrare dopo il primo collegamento.")
else:
    print("  Il TAK Server ha posizioni dal %s al %s." % (giorno(s["primo"]), giorno(s["ultimo"])))
print("  Interventi salvati: %d." % s.get("salvati", 0))
if s.get("fuso_del_tak"):
    print("  Nota: il TAK Server scrive gli orari con un orologio spostato di %+d minuti; la pagina ne tiene conto." % (s["fuso_del_tak"] // 60))
'
}
