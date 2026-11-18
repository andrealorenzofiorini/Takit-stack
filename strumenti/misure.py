#!/usr/bin/env python3
"""Misure del server: quanto lavora, quanta memoria e quanto disco restano, da quando e' acceso, se va
riavviato, e quali contenitori lo stanno usando di piu'.

Le legge chi serve la pagina della console, che non e' amministratore: per questo tutto viene da file che
ogni utente puo' leggere (/proc, /sys/fs/cgroup, /run/reboot-required) e non da Docker. L'unica cosa che
quei file non dicono e' il nome dei contenitori: lo scrive in un file il giro di sorveglianza, che gira da
amministratore (vedi salute.py).

Un valore che non si riesce a leggere resta None: su un sistema diverso da quello previsto la console
mostra meno cose, ma funziona.

Uso
  misure.py stato [--impianto FILE]    stampa le misure di adesso

Solo libreria standard di Python.
"""
import argparse
import json
import os
import re
import sys
import time
from typing import Dict, List, Optional

CONTENITORI = ("pubblico", "contenitori.json")   # nella cartella di lavoro, dove scrive solo chi lavora: {"<id>": "<nome>"}
RE_CONTENITORE = re.compile(r"^docker-([0-9a-f]{64})\.scope$")
QUANTI = 6                                   # righe di "chi sta usando il server"


def _leggi(percorso: str) -> str:
    try:
        with open(percorso, encoding="utf-8", errors="replace") as f:
            return f.read(200000)
    except OSError:
        return ""


def _intero(testo: str) -> Optional[int]:
    try:
        return int(testo.strip())
    except ValueError:
        return None


def carico(radice: str = "/proc") -> Optional[List[float]]:
    """La media dei programmi in attesa del processore, negli ultimi 1, 5 e 15 minuti."""
    pezzi = _leggi(os.path.join(radice, "loadavg")).split()
    try:
        return [float(x) for x in pezzi[:3]] if len(pezzi) >= 3 else None
    except ValueError:
        return None


def memoria(radice: str = "/proc") -> Optional[dict]:
    """In byte: quanta ce n'e', quanta se ne puo' ancora usare, e la memoria di scambio."""
    voci = {}
    for riga in _leggi(os.path.join(radice, "meminfo")).splitlines():
        m = re.match(r"^(\w+):\s+(\d+) kB", riga)
        if m:
            voci[m.group(1)] = int(m.group(2)) * 1024
    if "MemTotal" not in voci or "MemAvailable" not in voci:
        return None
    return {"totale": voci["MemTotal"], "libera": voci["MemAvailable"],
            "scambio": voci.get("SwapTotal", 0), "scambio_libero": voci.get("SwapFree", 0)}


def disco(percorso: str) -> Optional[dict]:
    """In byte: quanto e' grande il disco su cui sta una cartella e quanto ne resta."""
    try:
        s = os.statvfs(percorso)
    except OSError:
        return None
    return {"totale": s.f_blocks * s.f_frsize, "libero": s.f_bavail * s.f_frsize}


def acceso_da(radice: str = "/proc") -> Optional[int]:
    pezzi = _leggi(os.path.join(radice, "uptime")).split()
    try:
        return int(float(pezzi[0])) if pezzi else None
    except ValueError:
        return None


def lavoro_dei_processori(radice: str = "/proc") -> Optional[tuple]:
    """(tempo passato a lavorare, tempo in tutto) da quando il server e' acceso, in "tick"."""
    for riga in _leggi(os.path.join(radice, "stat")).splitlines():
        if riga.startswith("cpu "):
            try:
                n = [int(x) for x in riga.split()[1:9]]
            except ValueError:
                return None
            if len(n) < 5:
                return None
            fermo = n[3] + n[4]                      # idle e iowait
            return sum(n) - fermo, sum(n)
    return None


def va_riavviato(segno: str = "/run/reboot-required") -> Optional[dict]:
    """Ubuntu lascia questo file quando un aggiornamento di sistema chiede un riavvio (accanto, chi lo chiede)."""
    if not os.path.exists(segno):
        return None
    pacchetti = sorted({r.strip() for r in _leggi(segno + ".pkgs").splitlines() if r.strip()})
    return {"pacchetti": pacchetti[:8], "quanti": len(pacchetti)}


def contenitori(gruppi: str = "/sys/fs/cgroup/system.slice") -> Dict[str, dict]:
    """Per ogni contenitore acceso: il tempo di processore usato finora (microsecondi) e la memoria (byte)."""
    trovati = {}
    try:
        nomi = os.listdir(gruppi)
    except OSError:
        return trovati
    for nome in nomi:
        m = RE_CONTENITORE.match(nome)
        if not m:
            continue
        usato = re.search(r"^usage_usec (\d+)", _leggi(os.path.join(gruppi, nome, "cpu.stat")), re.M)
        mem = _intero(_leggi(os.path.join(gruppi, nome, "memory.current")))
        if usato:
            trovati[m.group(1)] = {"processore": int(usato.group(1)), "memoria": mem}
    return trovati


def nome_leggibile(nome: str, moduli: Dict[str, str]) -> dict:
    """Da "takit-identita-db-1" a {"modulo": "Login unico (Authentik)", "parte": "db"}: il servizio di un modulo
    si chiama come il modulo, piu' un pezzo. Se non si riconosce resta il nome del contenitore."""
    servizio = re.sub(r"-\d+$", "", nome[6:] if nome.startswith("takit-") else nome)
    for mid in sorted(moduli, key=len, reverse=True):
        if servizio == mid or servizio.startswith(mid + "-"):
            return {"modulo": moduli[mid], "parte": servizio[len(mid) + 1:]}
    return {"modulo": servizio, "parte": ""}


class Misuratore:
    """Tiene la misura di prima: quanto lavorano processori e contenitori si vede solo dalla differenza."""

    def __init__(self, radice: str = "/proc", gruppi: str = "/sys/fs/cgroup/system.slice",
                 segno: str = "/run/reboot-required"):
        self.radice, self.gruppi, self.segno = radice, gruppi, segno
        self.prima: Optional[dict] = None

    def misura(self, cartella_dati: str, nomi: Optional[Dict[str, str]] = None,
               moduli: Optional[Dict[str, str]] = None, adesso: Optional[float] = None) -> dict:
        adesso = time.monotonic() if adesso is None else adesso
        ora = {"quando": adesso, "processori": lavoro_dei_processori(self.radice), "contenitori": contenitori(self.gruppi)}
        prima, uso, chi = self.prima, None, []
        passato = (adesso - prima["quando"]) if prima else 0
        if prima and passato >= 1:
            a, b = prima["processori"], ora["processori"]
            if a and b and b[1] > a[1]:
                uso = round(100 * (b[0] - a[0]) / (b[1] - a[1]))
            for cid, c in ora["contenitori"].items():
                p = prima["contenitori"].get(cid)
                if not p:
                    continue
                nome = (nomi or {}).get(cid) or cid[:12]
                # 100 vuol dire un processore intero occupato per tutto il tempo
                voce = dict(nome_leggibile(nome, moduli or {}), memoria=c["memoria"],
                            processore=max(0, round((c["processore"] - p["processore"]) / (passato * 10000))))
                chi.append(voce)
            chi.sort(key=lambda v: (-v["processore"], -(v["memoria"] or 0)))
        # la misura di prima si rinnova solo quando e' abbastanza vecchia: due pagine aperte insieme non si disturbano
        if not prima or passato >= 1:
            self.prima = ora
        return {
            "processori": os.cpu_count() or 1, "carico": carico(self.radice), "uso": uso,
            "memoria": memoria(self.radice), "acceso_da": acceso_da(self.radice),
            # se la cartella dei dati non si lascia guardare, quella che la contiene sta quasi sempre sullo stesso disco
            "disco": disco(cartella_dati) or disco(os.path.dirname(cartella_dati.rstrip("/")) or "/"),
            "riavvio": va_riavviato(self.segno), "chi": chi[:QUANTI],
        }


def versione_dello_stack(radice: str) -> str:
    """I primi sette caratteri del commit su cui e' fermo lo stack, letti dai file di git (senza lanciare git:
    chi serve la pagina non e' il proprietario della cartella). Stringa vuota se non si capisce."""
    testa = _leggi(os.path.join(radice, ".git", "HEAD")).strip()
    if re.match(r"^[0-9a-f]{40}$", testa):
        return testa[:7]
    m = re.match(r"^ref: (refs/[A-Za-z0-9._/-]+)$", testa)
    if not m:
        return ""
    diretto = _leggi(os.path.join(radice, ".git", m.group(1))).strip()
    if re.match(r"^[0-9a-f]{40}$", diretto):
        return diretto[:7]
    for riga in _leggi(os.path.join(radice, ".git", "packed-refs")).splitlines():
        pezzi = riga.split()
        if len(pezzi) == 2 and pezzi[1] == m.group(1) and re.match(r"^[0-9a-f]{40}$", pezzi[0]):
            return pezzi[0][:7]
    return ""


def sorgente_dello_stack(radice: str) -> str:
    """L'indirizzo web del repository da cui e' stato scaricato lo stack, per il collegamento "Sorgente" della
    console (la licenza AGPL-3.0 chiede di offrirlo a chi la usa). Letto dal file di git; restano solo
    proprietario e nome del repository: un nome utente o una chiave scritti nell'indirizzo non escono da qui."""
    dentro = False
    for riga in _leggi(os.path.join(radice, ".git", "config")).splitlines():
        riga = riga.strip()
        if riga.startswith("["):
            dentro = riga == '[remote "origin"]'
            continue
        m = re.match(r"^url\s*=\s*(\S+)$", riga) if dentro else None
        if not m:
            continue
        dove = re.match(r"^(?:https://(?:[^/@\s]+@)?github\.com/|git@github\.com:|ssh://git@github\.com/)"
                        r"([A-Za-z0-9][A-Za-z0-9-]{0,38})/([A-Za-z0-9._-]{1,100}?)(?:\.git)?/?$", m.group(1))
        return f"https://github.com/{dove.group(1)}/{dove.group(2)}" if dove else ""
    return ""


def main(argomenti=None) -> int:
    ap = argparse.ArgumentParser(description="Misure del server.")
    ap.add_argument("comando", choices=("stato",))
    ap.add_argument("--impianto")
    a = ap.parse_args(argomenti)
    dati = "/"
    if a.impianto:
        from impianto import leggi_impianto
        try:
            dati = leggi_impianto(a.impianto).dati
        except ValueError as e:
            print(f"ERRORE: {e}")
            return 2
    m = Misuratore()
    m.misura(dati)
    time.sleep(1.1)
    print(json.dumps(m.misura(dati), ensure_ascii=False, indent=1))
    return 0


if __name__ == "__main__":
    sys.exit(main())
