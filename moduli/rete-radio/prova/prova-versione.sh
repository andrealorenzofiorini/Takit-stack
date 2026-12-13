#!/usr/bin/env bash
# Controllo di compatibilita' di una versione nuova della rete radio (mesh2tak) con lo stack (23/11/2026). Leggero:
# dalla release scarica solo rete-meshtastic.sh e SHA256SUMS (meno di un MB) e non lancia nulla. Controlla:
#   - che il file sia quello della release (SHA256SUMS) e quello visto le volte prima: la prima volta se ne annota
#     l'impronta, ed e' quella che l'aggiornamento pretendera' (servizi/installa.py);
#   - che dentro ci sia scritta proprio questa versione;
#   - che sappia ancora fare quello che lo stack gli chiede: le opzioni del comando "installa" che servizi/installa.py
#     usa (--takit-stack, --dominio, --takit-radice, --takit-impianto, --takit-pagine, --takit-icone).
# mesh2tak e' fatto per funzionare sia accanto a infra-TAK sia nello stack (Andrea, 19/11): questo controlla che la
# release lo dica davvero, prima di proporla.
# Esce con 0 se la versione e' compatibile, 1 se non lo e', 3 se il controllo non si e' potuto fare. Il motivo, in una
# riga, in $TAKIT_PROVA/esito.txt. Usa le funzioni di servizi/installa.py, le stesse dell'aggiornamento.
set -uo pipefail
: "${TAKIT_VERSIONE_DA_PROVARE:?questo file lo lancia il motore}" "${TAKIT_PROVA:?}" "${TAKIT_DATI:?}"
QUI=$(cd "$(dirname "$0")" && pwd)
exec python3 -I - "$QUI/../servizi" <<'PY'
import os
import re
import sys

sys.path.insert(0, sys.argv[1])
import installa as i  # noqa: E402

OPZIONI = ("--takit-stack", "--dominio", "--takit-radice", "--takit-impianto", "--takit-pagine", "--takit-icone")
v, prova = os.environ["TAKIT_VERSIONE_DA_PROVARE"], os.environ["TAKIT_PROVA"]


def esito(codice: int, motivo: str) -> None:
    with open(os.path.join(prova, "esito.txt"), "w", encoding="utf-8") as f:
        f.write(motivo + "\n")
    print(("  ✔ " if codice == 0 else "  ! ") + motivo, flush=True)
    sys.exit(codice)


print(f"== mesh2tak {v} con lo stack", flush=True)
if not i.RE_VERSIONE.match(v):
    esito(3, f"versione non valida ({v})")
cartella = os.path.join(os.environ["TAKIT_DATI"], "rete-radio")
viste = os.path.join(cartella, "versioni-viste.txt")
provata = i.impronta_da_elenco(os.path.join(sys.argv[1], "versioni-provate.txt"), v)
vista = i.impronta_da_elenco(viste, v)
indirizzo = f"{i.GITHUB}/{i.PROGETTO}/releases/download/v{v}"
try:
    somme = i.scarica(f"{indirizzo}/SHA256SUMS", 65536).decode("utf-8", "replace")
    script = i.scarica(f"{indirizzo}/{i.NOME}", i.SCRIPT_MAX)
except i.Errore as e:
    esito(3, f"impossibile leggere la release {v} di mesh2tak: {e}")
attesa = next((r.split()[0].lower() for r in somme.splitlines()
               if len(r.split()) == 2 and r.split()[1].lstrip("*") == i.NOME), "")
if not re.match(r"^[0-9a-f]{64}$", attesa):
    esito(1, f"nella release {v} di mesh2tak manca l'impronta di {i.NOME} (SHA256SUMS)")
try:
    impronta = i.controlla(script, v, attesa, provata, vista)
except i.Errore as e:
    esito(1, str(e))
testo = script.decode("utf-8", errors="replace")
mancano = [o for o in OPZIONI if o not in testo]
if mancano:
    esito(1, f"mesh2tak {v} non supporta più le funzioni richieste dallo stack (manca {', '.join(mancano)})")
# compatibile: l'impronta si annota adesso, ed e' quella che l'aggiornamento pretendera'
if not provata and not vista:
    try:
        os.makedirs(cartella, mode=0o700, exist_ok=True)
        with open(os.open(viste, os.O_WRONLY | os.O_CREAT | os.O_APPEND, 0o600), "a", encoding="utf-8") as f:
            f.write(f"{v} {impronta}\n")
    except OSError:
        print("  ! impossibile annotare l'impronta della versione (verrà annotata dall'aggiornamento)")
esito(0, f"mesh2tak {v} corrisponde alla sua release e supporta le funzioni richieste dallo stack")
PY
