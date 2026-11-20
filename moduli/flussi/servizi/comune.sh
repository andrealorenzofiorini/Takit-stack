# Pezzo comune ai file del modulo Flussi (Node-RED). Da solo non fa nulla: lo legge con "source" chi lo usa,
# dopo aver controllato che TAKIT_DATI ci sia.

D=${TAKIT_DOCKER:-docker}
CONTENITORE=takit-flussi-1
PORTA=${TAKIT_PROVA_PORTA_FLUSSI:-19480}          # quella di servizi/compose.yaml; le prove la cambiano
DATI_FLUSSI="$TAKIT_DATI/flussi/dati"
CERTIFICATI="$TAKIT_DATI/flussi/certificati"
UTENTE_NODE_RED=1000                              # l'utente dell'immagine ufficiale
NOME_TAK="takserver.${TAKIT_DOMINIO:-IL-TUO-DOMINIO}"

# Node-RED risponde? Lascia in VERSIONE_NODE_RED la sua versione e in FLUSSI_NODE_RED quanti flussi ci sono.
risponde() {
  local r
  VERSIONE_NODE_RED=""; FLUSSI_NODE_RED=""
  r=$(python3 - "$PORTA" <<'FINE_PY' 2>/dev/null
import json, sys, urllib.request
porta = sys.argv[1]
def chiedi(percorso, intestazioni=None):
    richiesta = urllib.request.Request(f"http://127.0.0.1:{porta}{percorso}", headers=intestazioni or {})
    with urllib.request.urlopen(richiesta, timeout=5) as r:
        return json.loads(r.read(1 << 24))
impostazioni = chiedi("/settings")
versione = str(impostazioni.get("version") or "")
try:
    flussi = chiedi("/flows", {"Node-RED-API-Version": "v1"})
    schede = [x for x in flussi if isinstance(x, dict) and x.get("type") == "tab"]
    spente = [x for x in schede if x.get("disabled")]
    nodi = [x for x in flussi if isinstance(x, dict) and x.get("z")]
    quanti = f"{len(schede)} flussi ({len(spente)} spenti), {len(nodi)} nodi"
except Exception:
    quanti = "non so quanti"
print(versione)
print(quanti)
FINE_PY
) || return 1
  VERSIONE_NODE_RED=$(printf '%s\n' "$r" | sed -n 1p)
  FLUSSI_NODE_RED=$(printf '%s\n' "$r" | sed -n 2p)
  [ -n "$VERSIONE_NODE_RED" ]
}

acceso() { [ "$("$D" inspect -f '{{.State.Running}}' "$CONTENITORE" 2>/dev/null)" = "true" ]; }

# Cartella e permessi giusti per un file letto da Node-RED (utente 1000), quando lancia l'amministratore.
di_node_red() {
  if [ "$(id -u)" -eq 0 ]; then chown "$UTENTE_NODE_RED:$UTENTE_NODE_RED" "$@"; fi
}
