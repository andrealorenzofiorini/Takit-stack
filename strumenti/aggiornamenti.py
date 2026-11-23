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
import os
import re
import subprocess
import sys
import time
import urllib.error
import urllib.request
from typing import Dict, Tuple

import misure
import posta
from impianto import (Impianto, almeno, carica_stack, indirizzo_della_console, leggi_impianto, leggi_json, moduli_in_uso,
                      scrivi_json)

FILE = ("aggiornamenti.json",)
VERSIONI = ("versioni.json",)
RE_VERSIONE = re.compile(r"^[0-9A-Za-z][0-9A-Za-z._-]{0,40}$")
GIT = "git"
GITHUB_VERO = "https://api.github.com"


def novita_dello_stack(radice: str) -> Tuple[int, str]:
    """Quante modifiche sono state pubblicate dopo la versione dello stack che c'e' su questo server.
    Restituisce (quante, "") oppure (-1, perche' non si sa). Scarica solo l'elenco: non cambia i file."""
    if not os.path.isdir(os.path.join(radice, ".git")):
        return -1, "lo stack di questo server non è stato scaricato con git"
    ambiente = dict(os.environ, GIT_TERMINAL_PROMPT="0")
    try:
        subprocess.run([GIT, "-C", radice, "fetch", "--quiet"], check=True, capture_output=True, timeout=90, env=ambiente)
        r = subprocess.run([GIT, "-C", radice, "rev-list", "--count", "HEAD..@{upstream}"], check=True, capture_output=True,
                           text=True, timeout=30, env=ambiente)
        return int(r.stdout.strip()), ""
    except (OSError, subprocess.SubprocessError, ValueError):
        return -1, "non riesco a chiedere al repository se c'è una versione nuova"


def con_versione(m: dict) -> bool:
    return almeno(m, 3) and isinstance(m.get("versione"), dict)


# Le versioni che lo stack installava fino al 19/11/2026, quando non annotava quale aveva installato: per un
# server di allora "la versione installata" era quella provata con lo stack. Da quando la versione provata
# segue l'ultima uscita (decisione di Andrea: un server nuovo parte dalle versioni piu' recenti), un server gia'
# installato deve sapere da se' che cosa ha: altrimenti cambiare la scheda cambierebbe quello che crede di avere
# e, alla prima "Aggiorna l'installazione", anche quello che ha davvero, senza che nessuno l'abbia chiesto.
# L'ingresso fino al 19/11/2026 usava l'immagine "caddy:2", cioe' l'ultima uscita il giorno dell'installazione: sul
# laboratorio, installato il 16/11/2026, e' la 2.11.7 (uscita il 3/10/2026).
PROVATE_PRIMA = {"identita": "2026.8.3", "portale": "2.0.36", "ingresso": "2.11.7"}


def annota_le_versioni(s, imp: Impianto, installati: Dict[str, dict]) -> Dict[str, str]:
    """Scrive in versioni.json la versione dei moduli installati che non ne hanno una annotata. Restituisce
    quelle annotate adesso. Non cambia mai una versione gia' scritta."""
    scelte = leggi_json(imp.p(*VERSIONI))
    scelte = dict(scelte) if isinstance(scelte, dict) else {}
    nuove = {}
    for mid in installati:
        m = s.moduli.get(mid)
        if m and con_versione(m) and not (isinstance(scelte.get(mid), str) and RE_VERSIONE.match(scelte[mid])):
            nuove[mid] = PROVATE_PRIMA.get(mid, m["versione"]["provata"])
    if nuove:
        scrivi_json(imp.p(*VERSIONI), dict(scelte, **nuove), 0o644)
    return nuove


def annota_una_nuova_installazione(imp: Impianto, mid: str, m: dict) -> str:
    """Un modulo che si installa adesso prende la versione provata con lo stack di adesso, e la si annota: da
    qui in poi cambia solo con "Aggiorna alla ..."."""
    scelte = leggi_json(imp.p(*VERSIONI))
    scrivi_json(imp.p(*VERSIONI), dict(scelte if isinstance(scelte, dict) else {}, **{mid: m["versione"]["provata"]}), 0o644)
    return m["versione"]["provata"]


def installata(imp: Impianto, mid: str, m: dict) -> str:
    """La versione in uso: quella annotata per questo server (all'installazione o con un aggiornamento). Per un
    modulo non ancora installato, quella provata con lo stack: e' la versione che prenderebbe."""
    scelte = leggi_json(imp.p(*VERSIONI))
    scelta = scelte.get(mid) if isinstance(scelte, dict) else None
    return scelta if isinstance(scelta, str) and RE_VERSIONE.match(scelta) else m["versione"]["provata"]


def piu_nuova(candidata: str, attuale: str) -> bool:
    """Confronta i numeri delle due versioni, pezzo per pezzo. Senza numeri non si sa: non e' piu' nuova."""
    a, b = ([int(x) for x in re.findall(r"\d+", v)] for v in (candidata, attuale))
    return bool(a) and bool(b) and a > b


RILASCI_GUARDATI = 30
RE_PROVA = re.compile(r"(alpha|beta|rc|dev|pre|next)", re.I)


def versione_del_rilascio(etichetta, togli: str = "") -> str:
    """Il numero di versione scritto nel nome di un rilascio ("version/2026.8.5", "v2.11.7", "5.0.10"), o ""."""
    if not isinstance(etichetta, str):
        return ""
    if togli and etichetta.startswith(togli):
        etichetta = etichetta[len(togli):]
    versione = etichetta[1:] if re.match(r"^v\d", etichetta) else etichetta
    return versione if RE_VERSIONE.match(versione) and re.match(r"^\d", versione) and not RE_PROVA.search(versione) else ""


def ultima_su_github(base: str, progetto: str, togli: str = "") -> Tuple[str, str]:
    """La versione piu' nuova di un progetto, per numero, tra i suoi ultimi rilasci (non le bozze, non le prove).
    Restituisce (versione, "") oppure ("", perche' non si sa).
    Non quello che GitHub chiama "l'ultimo": per GitHub e' il rilascio fatto per ultimo, e un progetto che ripara
    anche una serie vecchia (Node-RED 4.1 accanto alla 5.0, Authentik con le correzioni per le versioni di prima)
    farebbe sembrare l'ultimo un rilascio piu' vecchio di quello installato, e la versione nuova non si vedrebbe."""
    richiesta = urllib.request.Request(f"{base}/repos/{progetto}/releases?per_page={RILASCI_GUARDATI}",
                                       headers={"User-Agent": "takit-stack", "Accept": "application/vnd.github+json"})
    try:
        with urllib.request.urlopen(richiesta, timeout=20) as r:
            rilasci = json.loads(r.read(8 << 20).decode("utf-8"))
    except urllib.error.HTTPError as e:
        return "", f"GitHub risponde {e.code}"
    except (OSError, ValueError):
        return "", "GitHub non risponde"
    if not isinstance(rilasci, list):
        return "", "GitHub non dice quali sono i rilasci"
    migliore = ""
    for r in rilasci:
        if not isinstance(r, dict) or r.get("draft") or r.get("prerelease"):
            continue
        versione = versione_del_rilascio(r.get("tag_name"), togli)
        if versione and (not migliore or piu_nuova(versione, migliore)):
            migliore = versione
    if not migliore:
        return "", "tra gli ultimi rilasci nessuno ha un nome che capisco"
    return migliore, ""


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
            # (23/11/2026) una versione piu' nuova di quella provata non e' ancora stata letta da chi cura lo stack
            voce["controllata"] = not piu_nuova(voce["ultima"], str(m["versione"].get("provata") or ""))
            print(f"  ! {m['nome']}: installata {attuale}, è uscita la {voce['ultima']}"
                  + ("" if voce["controllata"] else " (non ancora controllata con lo stack: per ora non installarla)"))
            if (prima.get(mid) or {}).get("ultima") != voce["ultima"]:
                scoperte.append(voce)
        elif voce["errore"]:
            print(f"  {m['nome']}: non so, {voce['errore']}")
        else:
            print(f"  ✔ {m['nome']}: {attuale}, è l'ultima")
        dopo[mid] = voce
    # dove l'impianto guarda un GitHub finto (le prove) non si va a cercare nemmeno il repository vero dello stack
    quante, perche = novita_dello_stack(imp.radice) if imp.github == GITHUB_VERO else (-1, "su questo impianto il controllo non si fa")
    if quante > 0:
        print(f"  ! Stack: {'è uscita una modifica' if quante == 1 else f'sono uscite {quante} modifiche'} dopo la versione di questo server")
    elif quante == 0:
        print("  ✔ Stack: è all'ultima versione")
    else:
        print(f"  Stack: non so, {perche}")
    # Il conto delle modifiche vale per la versione dello stack che c'e' adesso: la si scrive accanto, cosi' dopo
    # un aggiornamento dello stack la console sa che quel conto non dice piu' niente.
    scrivi_json(imp.p(*FILE), {"quando": int(time.time()), "moduli": dopo,
                               "stack": {"nuove": quante, "errore": perche,
                                         "versione": misure.versione_dello_stack(imp.radice)}}, 0o644)
    if scoperte and imp.posta:
        righe = [f"{v['nome']}: installata {v['installata']}, è uscita la {v['ultima']}"
                 + ("" if v.get("controllata", True) else " (non ancora controllata con lo stack: per ora non installarla)")
                 for v in scoperte]
        testo = ("\n".join(righe) + "\n\nNon è stato installato nulla. Quando vuoi, aggiorna dalla pagina del modulo nella console"
                 + (f": {indirizzo_della_console(imp)}\n" if imp.dominio else ".\n"))
        riuscito, esito = posta.manda(imp, f"takit {imp.dominio or ''}: ci sono aggiornamenti".replace("  ", " "), testo)
        print(("✔ avviso mandato: " if riuscito else "! avviso non mandato: ") + esito)
    nuove = [v for v in dopo.values() if v["nuova"]]
    print("\n== In breve")
    if nuove:
        print(f"! {len(nuove)} moduli hanno una versione nuova: " + ", ".join(f"{v['nome']} {v['ultima']}" for v in nuove) + ".")
        print("  Non è stato installato nulla: si aggiorna dalla pagina di ogni modulo.")
    else:
        print(f"✔ Nessuna versione nuova tra i {len(dopo)} moduli controllati.")
    if quante > 0:
        print("! C'è una versione nuova dello stack: nella pagina \"Sistema\" premi \"Aggiorna lo stack all'ultima versione\".")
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
