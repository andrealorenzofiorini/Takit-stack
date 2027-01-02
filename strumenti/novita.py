#!/usr/bin/env python3
"""Il numero di versione dello stack e le sue novita'.

(11/12/2026) Fino alla 2.4.2 il numero di versione stava solo in console/takit_console.py: su GitHub non c'erano ne'
etichette ne' release, e non si poteva dire "quella versione" di un commit. Adesso .github/workflows/versioni.yml, a
ogni arrivo in main, mette l'etichetta vX.Y.Z e crea la release; il testo lo prende da docs/novita.md con questo
programma. Chi lavora da una sessione non puo' spingere etichette (il collegamento con GitHub lo rifiuta): per questo
lo fa GitHub.

(12/12/2026) Lo usano anche i server: "Controlla gli aggiornamenti" legge con nuove() che cosa cambia nella versione
che si scaricherebbe, e la console lo fa vedere prima che si prema "Aggiorna"; "Aggiorna lo stack" alla fine dice che
cosa e' cambiato con il comando "dopo". Solo libreria standard.

  novita.py versione [commit]   il numero scritto nel file della console, adesso o in quel commit
  novita.py note X.Y.Z          la voce di quella versione in docs/novita.md (errore se manca o e' vuota)
  novita.py dopo X.Y.Z          le voci delle versioni uscite dopo la X.Y.Z, in breve (niente se non ce ne sono)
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
        raise ValueError(f"{CONSOLE} non trovato in {commit}")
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


RE_TITOLO = re.compile(r"^## (\S+)(?: \(([^)]{1,40})\))?")
VOCI_MASSIME = 8               # quante versioni si raccontano, al massimo, in una volta
PUNTI_MASSIMI = 12             # quanti punti per versione
PUNTO_MASSIMO = 600            # quanto lungo un punto, in caratteri


def voci(testo: str) -> list[dict]:
    """Le voci del file, nell'ordine in cui sono scritte: {"versione", "data", "corpo"}."""
    trovate: list[dict] = []
    for riga in testo.splitlines():
        if riga.startswith("## "):
            m = RE_TITOLO.match(riga)
            trovate.append({"versione": m.group(1) if m else riga[3:].strip(), "data": (m.group(2) or "") if m else "",
                            "righe": []})
        elif trovate:
            trovate[-1]["righe"].append(riga)
    return [{"versione": v["versione"], "data": v["data"], "corpo": "\n".join(v["righe"]).strip()} for v in trovate]


def punti(corpo: str) -> list[str]:
    """Una voce in punti di testo semplice, per una pagina o per un messaggio: un punto per ogni "- ", con le righe che
    lo continuano; senza i segni della scrittura (`codice`, **grassetto**)."""
    trovati: list[str] = []
    for riga in corpo.splitlines():
        pulita = riga.strip()
        if not pulita:
            continue
        if pulita.startswith("- "):
            trovati.append(pulita[2:])
        elif trovati:
            trovati[-1] += " " + pulita
        else:
            trovati.append(pulita)
    puliti = [re.sub(r"\s+", " ", x.replace("**", "").replace("`", "")).strip() for x in trovati]
    return [x if len(x) <= PUNTO_MASSIMO else x[:PUNTO_MASSIMO - 1].rstrip() + "…" for x in puliti if x][:PUNTI_MASSIMI]


def nuove(testo: str, adesso: str, massimo: int = VOCI_MASSIME) -> list[dict]:
    """Le voci delle versioni uscite dopo "adesso" (quelle scritte sopra la sua), dalla piu' nuova: {"versione",
    "data", "punti"}. Se "adesso" non ha una voce (un server di prima che il file ci fosse) si danno le prime."""
    tutte = voci(testo)
    if adesso in [v["versione"] for v in tutte]:
        tutte = tutte[:[v["versione"] for v in tutte].index(adesso)]
    return [{"versione": v["versione"], "data": v["data"], "punti": punti(v["corpo"])} for v in tutte[:massimo]]


# ---- (2.12.0) le novita' di un programma che non e' lo stack: il testo che il suo progetto scrive per ogni rilascio
# (su GitHub) o che un modulo legge da dove il suo programma le pubblica. E' un testo scritto da altri: qui lo si
# riduce a punti di testo semplice, corti e in numero limitato; la pagina lo mostra come testo, mai come pagina.
PUNTI_DI_UN_RILASCIO = 10      # quanti punti per versione, al massimo: il resto si legge dal progetto
PUNTO_DI_UN_RILASCIO = 300     # quanto lungo un punto, in caratteri
RE_COMMENTO = re.compile(r"<!--.*?-->", re.S)
RE_SEGNO_DI_PAGINA = re.compile(r"<[^>\n]{1,200}>")
RE_FIGURA = re.compile(r"!\[[^\]]*\]\([^)]*\)")
RE_RIMANDO = re.compile(r"\[([^\]]*)\]\([^)]*\)")
# la coda che GitHub aggiunge da solo a ogni riga: "by @chi in https://github.com/.../pull/123"
RE_CODA_DI_GITHUB = re.compile(r"\s+(?:by\s+@[\w-]+(?:\[bot\])?\s+)?in\s+(?:https://github\.com/\S+|#\d+)\s*$", re.I)
RE_INDIRIZZO = re.compile(r"https?://\S+")
RE_PUNTO_ELENCO = re.compile(r"^(?:[-*+]|\d{1,3}[.)])\s+(.*)$")
RE_TITOLO_DA_SALTARE = re.compile(r"new contributors|nuovi contributori", re.I)
RE_RIGA_DA_SALTARE = re.compile(r"^\**full changelog\**\s*:", re.I)


def punti_di_un_rilascio(corpo, massimo: int = PUNTI_DI_UN_RILASCIO) -> tuple[list[str], int]:
    """Il testo di un rilascio in punti di testo semplice: (i primi "massimo", quanti altri ce ne sono).
    Un punto per ogni voce di elenco, o per ogni paragrafo; i titoli non sono punti; via i segni della scrittura, i
    rimandi, le figure, i ringraziamenti a chi ha contribuito e la riga "Full Changelog"."""
    if not isinstance(corpo, str):
        return [], 0
    testo = RE_SEGNO_DI_PAGINA.sub(" ", RE_COMMENTO.sub(" ", corpo[:200_000].replace("\r", "")))
    trovati: list[str] = []
    salta = in_codice = nuovo = False
    for riga in testo.split("\n"):
        pulita = riga.strip()
        if pulita.startswith("```") or pulita.startswith("~~~"):
            in_codice = not in_codice
            continue
        if in_codice:
            continue
        if not pulita or re.match(r"^[-*_=]{3,}$", pulita):
            nuovo = True
            continue
        if pulita.startswith("#"):
            salta, nuovo = bool(RE_TITOLO_DA_SALTARE.search(pulita)), True
            continue
        if salta or RE_RIGA_DA_SALTARE.match(pulita):
            continue
        voce = RE_PUNTO_ELENCO.match(pulita)
        if voce:
            trovati.append(voce.group(1))
        elif trovati and not nuovo:
            trovati[-1] += " " + pulita
        else:
            trovati.append(pulita)
        nuovo = False
    puliti = []
    for x in trovati:
        x = RE_RIMANDO.sub(r"\1", RE_FIGURA.sub("", x))
        x = RE_CODA_DI_GITHUB.sub("", x)
        x = RE_INDIRIZZO.sub("", x).replace("**", "").replace("__", "").replace("`", "")
        x = re.sub(r"\s+", " ", "".join(c for c in x if c.isprintable())).strip(" :-–—")
        # tolti i rimandi, "See https://..." resta una parola sola: non dice niente
        if len(x.split()) > 1:
            puliti.append(x if len(x) <= PUNTO_DI_UN_RILASCIO else x[:PUNTO_DI_UN_RILASCIO - 1].rstrip() + "…")
    return puliti[:massimo], max(0, len(puliti) - massimo)


def principale(argomenti: list[str]) -> int:
    if len(argomenti) in (1, 2) and argomenti[0] == "versione":
        try:
            print(versione_di(argomenti[1] if len(argomenti) == 2 else ""))
        except ValueError as errore:
            print(f"ERRORE: {errore}", file=sys.stderr)
            return 1
        return 0
    if len(argomenti) == 2 and argomenti[0] == "dopo":
        for v in nuove(NOVITA.read_text(encoding="utf-8"), argomenti[1]):
            print(f"  {v['versione']}" + (f" ({v['data']})" if v["data"] else ""))
            for x in v["punti"]:
                print(f"    - {x}")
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
