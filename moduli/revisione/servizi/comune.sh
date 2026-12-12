# Pezzo comune ai file del modulo Revisione. Da solo non fa nulla: lo legge con "source" chi lo usa, dopo aver
# controllato che TAKIT_DATI ci sia.

D=${TAKIT_DOCKER:-docker}
CONTENITORE=takit-revisione-1
DB=${TAKIT_PROVA_DB:-takit-nucleo-tak-db-1}            # il database del TAK Server
PORTA=${TAKIT_PROVA_PORTA_REVISIONE:-19520}             # quella di servizi/compose.yaml; le prove la cambiano
CARTELLA="$TAKIT_DATI/revisione"
UTENTE_REVISIONE=10001                                   # l'utente del contenitore (servizi/compose.yaml)

acceso() { [ "$("$D" inspect -f '{{.State.Running}}' "$CONTENITORE" 2>/dev/null)" = "true" ]; }

# Le domande alla pagina le fa servizi/stato.py, un file a parte: niente Python scritto tra apici qui dentro (un
# apostrofo in un testo chiudeva l'apice e fermava il controllo finale, prima installazione in laboratorio, 5/12/2026).
STATO="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)/stato.py"

# La pagina risponde? (0 = si')
risponde() { python3 -I "$STATO" salute --porta "$PORTA" >/dev/null 2>&1; }

# Risponde il programma installato (REVISIONE_VERSIONE), e la pagina si apre? Una riga; 0 = si'.
pronta() { python3 -I "$STATO" pronta --porta "$PORTA" --versione "${REVISIONE_VERSIONE:-}"; }

# Dice in righe come sta la pagina. Esce con 0 se va tutto, 1 se non legge il database del TAK Server, 2 se la pagina
# non risponde, 3 se risponde in un modo che il controllo non capisce, 4 se la pagina non si apre, 5 se risponde
# ancora una versione diversa da quella installata (vedi servizi/stato.py).
dici_lo_stato() { python3 -I "$STATO" stato --porta "$PORTA" --versione "${REVISIONE_VERSIONE:-}"; }

# Aspetta che la pagina risponda (0) o che il contenitore si spenga (1).
aspetta() {
  for _ in $(seq 1 "${TAKIT_ATTESA_REVISIONE:-40}"); do
    risponde && return 0
    acceso || return 1
    sleep "${TAKIT_PAUSA_REVISIONE:-3}"
  done
  return 1
}

registro() {
  echo "  Ultime righe del registro della revisione:"
  "$D" logs --tail 15 "$CONTENITORE" 2>&1 | cut -c1-220 | sed 's/^/    /' || true
}
