#!/usr/bin/env python3
"""Il numero di versione dello stack e le sue novita', per chi pubblica (non gira sui server).

(11/12/2026) Fino alla 2.4.2 il numero di versione stava solo in console/takit_console.py: su GitHub non c'erano ne'
etichette ne' release, e non si poteva dire "quella versione" di un commit. Adesso .github/workflows/versioni.yml, a
ogni arrivo in main, mette l'etichetta vX.Y.Z e crea la release; il testo lo prende da docs/novita.md con questo
programma. Chi lavora da una sessione non puo' spingere etichette (il collegamento con GitHub lo rifiuta): per questo
lo fa GitHub.

  novita.py versione [commit]   il numero scritto nel file della console, adesso o in quel commit
  novita.py note X.Y.Z          la voce di quella versione in docs/novita.md (errore se manca o e' vuota)
"""
from __future__ import annotations

import re
import subprocess
import sys
from pathlib import Path

RADICE = Path(__file__).resolve().parent.parent
CONSOLE = "console/takit_console.py"
NOVITA = RADICE / "docs" / "novita.md"
RE_VERSIONE = re.compile(r'^VERSIONE = "([^"]+)"', re.M)
# solo le versioni a tre numeri diventano etichette e release: non le vecchie alfa e beta
RE_DA_PUBBLICARE = re.compile(r"^\d+\.\d+\.\d+$")
RE_COMMIT = re.compile(r"^[0-9a-f]{7,40}$")


def versione(testo: str) -> str:
    trovata = RE_VERSIONE.search(testo)
    return trovata.group(1) if trovata else ""


def versione_di(commit: str = "", radice: Path = RADICE) -> str:
    if not commit:
        return versione((radice / CONSOLE).read_text(encoding="utf-8"))
    if not RE_COMMIT.match(commit):
        raise ValueError(f"non è un commit: {commit!r}")
    fatto = subprocess.run(["git", "-C", str(radice), "show", f"{commit}:{CONSOLE}"],
                           capture_output=True, text=True, check=False)
    if fatto.returncode != 0:
        raise ValueError(f"in {commit} non trovo {CONSOLE}")
    return versione(fatto.stdout)


def titoli(testo: str) -> list[str]:
    """Le versioni che hanno una voce, nell'ordine in cui sono scritte."""
    return [riga[3:].split()[0] for riga in testo.splitlines() if riga.startswith("## ") and riga[3:].split()]


def note(testo: str, numero: str) -> str:
    """La voce di una versione: le righe sotto '## numero ...' fino al titolo dopo. Vuota se non c'e'."""
    righe, dentro = [], False
    for riga in testo.splitlines():
        if riga.startswith("## "):
            if dentro:
                break
            dentro = riga[3:].split()[:1] == [numero]
            continue
        if dentro:
            righe.append(riga)
    return "\n".join(righe).strip()


def principale(argomenti: list[str]) -> int:
    if len(argomenti) in (1, 2) and argomenti[0] == "versione":
        try:
            print(versione_di(argomenti[1] if len(argomenti) == 2 else ""))
        except ValueError as errore:
            print(f"ERRORE: {errore}", file=sys.stderr)
            return 1
        return 0
    if len(argomenti) == 2 and argomenti[0] == "note":
        testo = note(NOVITA.read_text(encoding="utf-8"), argomenti[1])
        if not testo:
            print(f"ERRORE: in docs/novita.md manca la voce della versione {argomenti[1]}", file=sys.stderr)
            return 1
        print(testo)
        return 0
    print(__doc__, file=sys.stderr)
    return 2


if __name__ == "__main__":
    sys.exit(principale(sys.argv[1:]))
