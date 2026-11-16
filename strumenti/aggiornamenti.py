#!/usr/bin/env python3
"""Aggiornamenti dei moduli: controlla se c'e' una versione nuova di ogni modulo e avvisa. Non installa nulla.

Per ogni modulo la scheda dice (voce "versione", formato 3) quale versione e' stata provata con questo stack
e dove guardare se ne e' uscita una nuova (per ora: i rilasci di un progetto su GitHub). Installare la versione
nuova resta una scelta dell'amministratore, con un pulsante nella console: un aggiornamento che parte da solo
durante un intervento puo' lasciare senza server.

Uso
  aggiornamenti.py controlla --impianto FILE    guarda le versioni nuove e, se ne trova, manda un'email

Solo libreria standard di Python.
"""
import argparse
import json
import re
import sys
import time
import urllib.error
import urllib.request
from typing import Dict, Tuple

import posta
from impianto import Impianto, carica_stack, leggi_impianto, leggi_json, moduli_in_uso, scrivi_json

FILE = ("aggiornamenti.json",)
VERSIONI = ("versioni.json",)
RE_VERSIONE = re.compile(r"^[0-9A-Za-z][0-9A-Za-z._-]{0,40}$")


def con_versione(m: dict) -> bool:
    return m.get("formato") == 3 and isinstance(m.get("versione"), dict)


def installata(imp: Impianto, mid: str, m: dict) -> str:
    """La versione in uso: quella scelta con un aggiornamento, altrimenti quella provata con lo stack."""
    scelte = leggi_json(imp.p(*VERSIONI))
    scelta = scelte.get(mid) if isinstance(scelte, dict) else None
    return scelta if isinstance(scelta, str) and RE_VERSIONE.match(scelta) else m["versione"]["provata"]


def piu_nuova(candidata: str, attuale: str) -> bool:
    """Confronta i numeri delle due versioni, pezzo per pezzo. Senza numeri non si sa: non e' piu' nuova."""
    a, b = ([int(x) for x in re.findall(r"\d+", v)] for v in (candidata, attuale))
    return bool(a) and bool(b) and a > b


def ultima_su_github(base: str, progetto: str, togli: str = "") -> Tuple[str, str]:
    """L'ultimo rilascio di un progetto. Restituisce (versione, "") oppure ("", perche' non si sa)."""
    richiesta = urllib.request.Request(f"{base}/repos/{progetto}/releases/latest",
                                       headers={"User-Agent": "takit-stack", "Accept": "application/vnd.github+json"})
    try:
        with urllib.request.urlopen(richiesta, timeout=15) as r:
            etichetta = json.loads(r.read(200000).decode("utf-8")).get("tag_name")
    except urllib.error.HTTPError as e:
        return "", f"GitHub risponde {e.code}"
    except (OSError, ValueError):
        return "", "GitHub non risponde"
    if not isinstance(etichetta, str):
        return "", "GitHub non dice quale sia l'ultimo rilascio"
    if togli and etichetta.startswith(togli):
        etichetta = etichetta[len(togli):]
    versione = etichetta[1:] if re.match(r"^v\d", etichetta) else etichetta
    return (versione, "") if RE_VERSIONE.match(versione) else ("", "l'ultimo rilascio ha un nome che non capisco")


def controlla(imp: Impianto) -> int:
    print("== Controllo degli aggiornamenti")
    s = carica_stack(imp)
    if s.errori:
        print("ERRORE: le schede hanno errori: " + s.errori[0])
        return 2
    prima = (leggi_json(imp.p(*FILE)) or {}).get("moduli", {})
    dopo: Dict[str, dict] = {}
    scoperte = []
    for mid in moduli_in_uso(s, imp):
        m = s.moduli[mid]
        if not con_versione(m):
            continue
        attuale, dove = installata(imp, mid, m), m["versione"].get("novita") or {}
        voce = {"nome": m["nome"], "installata": attuale, "ultima": "", "nuova": False, "errore": ""}
        if dove.get("github"):
            voce["ultima"], voce["errore"] = ultima_su_github(imp.github, dove["github"], dove.get("togli", ""))
            voce["nuova"] = bool(voce["ultima"]) and piu_nuova(voce["ultima"], attuale)
        else:
            voce["errore"] = "non c'è un posto dove controllare da soli: va guardato a mano"
        if voce["nuova"]:
            print(f"  ! {m['nome']}: installata {attuale}, è uscita la {voce['ultima']}")
            if (prima.get(mid) or {}).get("ultima") != voce["ultima"]:
                scoperte.append(voce)
        elif voce["errore"]:
            print(f"  {m['nome']}: non so, {voce['errore']}")
        else:
            print(f"  ✔ {m['nome']}: {attuale}, è l'ultima")
        dopo[mid] = voce
    scrivi_json(imp.p(*FILE), {"quando": int(time.time()), "moduli": dopo}, 0o644)
    if scoperte and imp.posta:
        righe = [f"{v['nome']}: installata {v['installata']}, è uscita la {v['ultima']}" for v in scoperte]
        testo = ("\n".join(righe) + "\n\nNon è stato installato nulla. Quando vuoi, aggiorna dalla pagina del modulo nella console"
                 + (f": https://admin.{imp.dominio}/\n" if imp.dominio else ".\n"))
        riuscito, esito = posta.manda(imp, f"takit {imp.dominio or ''}: ci sono aggiornamenti".replace("  ", " "), testo)
        print(("✔ avviso mandato: " if riuscito else "! avviso non mandato: ") + esito)
    nuove = [v for v in dopo.values() if v["nuova"]]
    print("\n== In breve")
    if nuove:
        print(f"! {len(nuove)} moduli hanno una versione nuova: " + ", ".join(f"{v['nome']} {v['ultima']}" for v in nuove) + ".")
        print("  Non è stato installato nulla: si aggiorna dalla pagina di ogni modulo.")
    else:
        print(f"✔ Nessuna versione nuova tra i {len(dopo)} moduli controllati.")
    return 0


def main(argomenti=None) -> int:
    ap = argparse.ArgumentParser(description="Aggiornamenti dei moduli dello stack.")
    ap.add_argument("comando", choices=("controlla",))
    ap.add_argument("--impianto", required=True)
    a = ap.parse_args(argomenti)
    try:
        imp = leggi_impianto(a.impianto)
    except ValueError as e:
        print(f"ERRORE: {e}")
        return 2
    return controlla(imp)


if __name__ == "__main__":
    sys.exit(main())
