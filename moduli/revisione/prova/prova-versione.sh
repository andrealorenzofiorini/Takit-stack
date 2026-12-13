#!/usr/bin/env bash
# Controllo di compatibilita' di una versione nuova della Revisione con lo stack. Leggero: scarica il pacchetto della
# release (meno di un MB) e non accende nulla. Controlla, con le stesse funzioni dell'installazione (servizi/scarica.py):
#   - che il pacchetto sia quello della release (SHA256SUMS) e quello visto le volte prima;
#   - che dentro ci siano solo i file previsti e la versione giusta;
#   - che il suo patto con lo stack (file FORMATO) sia uno che questo stack conosce.
# Esce con 0 se la versione e' compatibile, 1 se non lo e', 3 se il controllo non si e' potuto fare. Il motivo, in una
# riga, in $TAKIT_PROVA/esito.txt.
set -uo pipefail
: "${TAKIT_VERSIONE_DA_PROVARE:?questo file lo lancia il motore}" "${TAKIT_PROVA:?}" "${TAKIT_DATI:?}"
QUI=$(cd "$(dirname "$0")" && pwd)
exec python3 -I - "$QUI/../servizi" <<'PY'
import os
import sys

sys.path.insert(0, sys.argv[1])
import scarica as s  # noqa: E402

v, prova = os.environ["TAKIT_VERSIONE_DA_PROVARE"], os.environ["TAKIT_PROVA"]


def esito(codice: int, motivo: str) -> None:
    with open(os.path.join(prova, "esito.txt"), "w", encoding="utf-8") as f:
        f.write(motivo + "\n")
    print(("  ✔ " if codice == 0 else "  ! ") + motivo, flush=True)
    sys.exit(codice)


print(f"== Revisione {v} con lo stack", flush=True)
if not s.RE_VERSIONE.match(v):
    esito(3, f"versione non valida ({v})")
viste = os.path.join(os.environ["TAKIT_DATI"], "revisione", "versioni-viste.txt")
provata = s.impronta_da_elenco(os.path.join(sys.argv[1], "versioni-provate.txt"), v)
vista = s.impronta_da_elenco(viste, v)
try:
    pacchetto, attesa = s.dalla_release(v)
except s.Errore as e:
    esito(3, f"impossibile leggere la release {v} della revisione: {e}")
try:
    impronta = s.controlla(pacchetto, v, attesa, provata, vista)
    s.leggi_il_pacchetto(pacchetto, v)
except s.Errore as e:
    esito(1, str(e))
if not provata and not vista:
    try:
        s.annota(viste, v, impronta)
    except OSError:
        print("  ! impossibile annotare l'impronta della versione (verrà annotata dall'aggiornamento)")
esito(0, f"la revisione {v} corrisponde alla sua release ed è installabile da questo stack")
PY
