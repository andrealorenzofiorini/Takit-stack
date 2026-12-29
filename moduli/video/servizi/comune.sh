# Pezzo comune ai file del modulo Video. Da solo non fa nulla: lo legge con "source" chi lo usa, dopo aver controllato
# che TAKIT_DATI ci sia.

D=${TAKIT_DOCKER:-docker}
CONTENITORE=takit-video-1
NOME_VIDEO=takserver.${TAKIT_DOMINIO:-}         # c'e' gia' nel DNS e porta diritto a questo server
QUI_VIDEO=$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)

video() { python3 -I "$QUI_VIDEO/video.py" "$@"; }
acceso() { [ "$("$D" inspect -f '{{.State.Running}}' "$CONTENITORE" 2>/dev/null)" = "true" ]; }

# Aspetta che MediaMTX risponda (0); 1 se si spegne o non risponde in tempo.
aspetta_il_video() {
  local _
  for _ in $(seq 1 "${TAKIT_ATTESA_VIDEO:-20}"); do
    video stato >/dev/null 2>&1 && return 0
    sleep 1
  done
  return 1
}

# ICARO tiene chiusi i video a chi non e' entrato? Lascia in PERMESSO la parola di video.py, in PERCHE la frase.
# 0 = si'; 1 = no, i video sarebbero di tutti; 2 = nessuno li puo' guardare (pannello che manca, Hub spento).
controlla_il_permesso() {
  PERMESSO=$(video permesso 2>/dev/null) || PERMESSO=SPENTO
  case "$PERMESSO" in
    CHIUSO) PERCHE="senza il login di ICARO i video restano chiusi"; return 0 ;;
    APERTO) PERCHE="l'Hub di ICARO risponde sui droni anche a chi non ha fatto il login: i video sarebbero visibili a chiunque"; return 1 ;;
    MANCA)  PERCHE="questa versione dell'Hub di ICARO non ha ancora il pannello DRONI (serve la 0.3.6 o una più nuova): i video restano chiusi a tutti"; return 2 ;;
    *)      PERCHE="l'Hub di ICARO non risponde: finché è fermo nessuno può guardare i video"; return 2 ;;
  esac
}

registro() {
  echo "  Ultime righe del registro:"
  "$D" logs --tail 15 "$CONTENITORE" 2>&1 | cut -c1-220 | sed 's/^/    /' || true
}
