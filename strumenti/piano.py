#!/usr/bin/env python3
"""Dice che cosa comporta accendere un profilo.

Dalle schede dei moduli ricava: in che ordine partono, quali indirizzi e porte
servono, quali segreti vanno creati, che cosa entra nelle copie di sicurezza,
che cosa controlla la sorveglianza. Non accende niente: e' il piano, non il motore.

Uso:
    python3 strumenti/piano.py centrale
    python3 strumenti/piano.py campo
    python3 strumenti/piano.py centrale-con-meteo --estensione esempi/estensione-di-esempio

Solo libreria standard di Python. Non tocca nessun server.
"""
import argparse
import os
import sys
from typing import Dict, List, Optional

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import controlla  # noqa: E402


def ordine(nel_profilo: List[str], moduli: Dict[str, dict]) -> List[str]:
    """L'ordine di accensione: ogni modulo dopo quelli che richiede.

    A parita' di condizioni vale l'ordine scritto nel profilo, cosi' il risultato
    e' sempre lo stesso. I profili sono gia' controllati: niente giri, niente buchi.
    """
    messi: List[str] = []
    restano = list(nel_profilo)
    while restano:
        pronto = next((mid for mid in restano
                       if all(d in messi for d in moduli[mid]["richiede"] if d in nel_profilo)), None)
        if pronto is None:  # non succede con un profilo controllato
            raise ValueError("dipendenze in giro tra: " + ", ".join(restano))
        messi.append(pronto)
        restano.remove(pronto)
    return messi


def piano(s: controlla.Stack, pid: str) -> dict:
    """Il piano di un profilo, come dati."""
    p = s.profili[pid]
    nel_profilo, esterni = s.effettivi[pid]
    in_ordine = ordine(nel_profilo, s.moduli)
    offerte = {iid for mid in nel_profilo for iid in s.moduli[mid]["offre"]}

    sottodomini, porte, segreti, dati, controlli, spente = [], [], [], [], [], []
    for mid in in_ordine:
        m = s.moduli[mid]
        for ind in m["indirizzi"]:
            voce = {"valore": ind["valore"], "modulo": mid, "accesso": ind["accesso"]}
            (sottodomini if ind["tipo"] in ("sottodominio", "sottodomini") else porte).append(voce)
        segreti += [{"nome": nome, "modulo": mid} for nome in m["segreti"]]
        dati += [{"modulo": mid, "nome": d["nome"], "tipo": d["tipo"], "nota": d["nota"]} for d in m["dati"]]
        if m["controllo"]["tipo"] != "nessuno":
            controlli.append({"modulo": mid, "tipo": m["controllo"]["tipo"], "bersaglio": m["controllo"]["bersaglio"]})
        for iid in m["usa_se_presente"]:
            if iid not in offerte and iid not in esterni:
                spente.append({"modulo": mid, "interfaccia": iid, "nome": s.interfacce[iid]["nome"]})

    return {
        "profilo": pid,
        "nome": p["nome"],
        "stato": p["stato"],
        "estende": p.get("estende"),
        "ordine": [{"modulo": mid, "nome": s.moduli[mid]["nome"], "tipo": s.moduli[mid]["tipo"],
                    "stato": s.moduli[mid]["stato"], "estensione": s.estensione_di.get(mid, "")}
                   for mid in in_ordine],
        "sottodomini": sorted(sottodomini, key=lambda v: v["valore"]),
        "porte": sorted(porte, key=lambda v: v["valore"]),
        "segreti": segreti,
        "dati": dati,
        "controlli": controlli,
        "esterni": [{"interfaccia": iid, "nome": s.interfacce[iid]["nome"],
                     "usato_da": [mid for mid in in_ordine if iid in s.moduli[mid]["usa"]]} for iid in esterni],
        "funzioni_spente": spente,
        "non_pronti": [mid for mid in in_ordine if s.moduli[mid]["stato"] != "pronto"],
        "domande_aperte": list(p.get("domande_aperte", [])),
    }


def testo(pl: dict) -> str:
    """Il piano in parole, da leggere."""
    r: List[str] = [f"== Piano del profilo: {pl['nome']} ({pl['profilo']}, {pl['stato']})"]
    if pl["estende"]:
        r.append(f"   estende il profilo '{pl['estende']}'")

    r += ["", "== Ordine di accensione"]
    for n, v in enumerate(pl["ordine"], 1):
        note = [v["tipo"], v["stato"]] + ([f"estensione {v['estensione']}"] if v["estensione"] else [])
        r.append(f"{n:>3}. {v['modulo']}: {v['nome']} [{', '.join(note)}]")

    r += ["", "== Indirizzi da creare nel DNS"]
    r += [f"  {v['valore']}.<dominio>  ->  {v['modulo']} ({v['accesso']})" for v in pl["sottodomini"]] or ["  nessuno"]

    r += ["", "== Porte da aprire"]
    r += [f"  {v['valore']:>5}  {v['modulo']} ({v['accesso']})" for v in pl["porte"]] or ["  nessuna"]

    r += ["", "== Servizi esterni necessari"]
    r += [f"  {v['nome']} ({v['interfaccia']}): lo usa {', '.join(v['usato_da']) or 'nessuno'}"
          for v in pl["esterni"]] or ["  nessuno: questo profilo non dipende da internet"]

    r += ["", f"== Segreti da creare ({len(pl['segreti'])})"]
    r += [f"  {v['nome']}  ({v['modulo']})" for v in pl["segreti"]] or ["  nessuno"]

    r += ["", f"== Cosa entra nelle copie di sicurezza ({len(pl['dati'])})"]
    r += [f"  {v['modulo']}: {v['nome']} ({v['tipo']}). {v['nota']}" for v in pl["dati"]] or ["  niente"]

    r += ["", f"== Cosa controlla la sorveglianza ({len(pl['controlli'])})"]
    r += [f"  {v['modulo']}: {v['bersaglio']} ({v['tipo']})" for v in pl["controlli"]] or ["  niente"]

    if pl["funzioni_spente"]:
        r += ["", "== Funzioni che in questo profilo restano spente"]
        r += [f"  {v['modulo']}: senza '{v['nome']}' ({v['interfaccia']})" for v in pl["funzioni_spente"]]

    if pl["domande_aperte"]:
        r += ["", "== Domande aperte"] + [f"  - {d}" for d in pl["domande_aperte"]]

    r += ["", "== In breve"]
    r.append(f"- {len(pl['ordine'])} moduli, {len(pl['sottodomini'])} indirizzi, {len(pl['porte'])} porte, "
             f"{len(pl['segreti'])} segreti.")
    if pl["non_pronti"]:
        r.append(f"! Non si puo' ancora accendere: {len(pl['non_pronti'])} moduli non sono pronti "
                 f"({', '.join(pl['non_pronti'])}).")
    else:
        r.append("✔ Tutti i moduli sono pronti.")
    return "\n".join(r) + "\n"


def main(argomenti: Optional[List[str]] = None) -> int:
    qui = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    ap = argparse.ArgumentParser(description="Dice che cosa comporta accendere un profilo di takit-stack.")
    ap.add_argument("profilo", help="il nome del profilo, per esempio: centrale")
    ap.add_argument("--radice", default=qui, help="cartella del repository (di solito non serve)")
    ap.add_argument("--estensione", action="append", default=[], metavar="CARTELLA",
                    help="una cartella con moduli e profili in piu' (si puo' ripetere)")
    a = ap.parse_args(argomenti)

    s = controlla.carica(a.radice, a.estensione)
    if s.errori:
        controlla.stampa_errori(s)
        return 1
    if a.profilo not in s.effettivi:
        print(f"ERRORE: il profilo '{a.profilo}' non esiste. Ci sono: {', '.join(sorted(s.profili))}.")
        return 1
    print(testo(piano(s, a.profilo)), end="")
    return 0


if __name__ == "__main__":
    sys.exit(main())
