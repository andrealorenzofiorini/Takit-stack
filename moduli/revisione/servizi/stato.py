#!/usr/bin/env python3
"""Chiede alla pagina della revisione come sta e lo dice in righe. Lo usano servizi/dopo.sh e azioni/controlla.sh.

    python3 -I stato.py salute --porta N                esce con 0 se la pagina risponde
    python3 -I stato.py pronta --porta N [--versione V] una riga: 0 se risponde la versione V e la pagina si apre
    python3 -I stato.py stato  --porta N [--versione V] lo stato in righe

Codici d'uscita di "pronta" e "stato": 0 va tutto, 1 la pagina non legge il database del TAK Server, 2 la pagina non
risponde, 3 risponde in un modo che il controllo non capisce, 4 risponde ma la pagina non si apre, 5 risponde ancora
una versione diversa da quella installata.

Il 4 e il 5 vogliono dire, di solito, che il contenitore sta usando ancora il programma di prima: il 12/12/2026, in
laboratorio, dopo l'aggiornamento alla 1.1.0 rispondevano /api/salute e /api/stato (il programma vecchio, in memoria)
mentre la pagina dava "errore non previsto" (la cartella del programma che il contenitore vedeva era stata tolta).
Il controllo finale guardava solo le risposte del programma, e diceva che andava tutto bene. Adesso apre la pagina.

E' un file a parte, e non un pezzo di Python scritto tra apici dentro lo script della shell: il 5/12/2026 un apostrofo
in un testo chiudeva l'apice della shell e fermava il controllo finale.

Solo libreria standard di Python.
"""
import argparse
import json
import re
import sys
import time
import urllib.error
import urllib.request

try:
    from zoneinfo import ZoneInfo
    ITALIA = ZoneInfo("Europe/Rome")
except Exception:  # noqa: BLE001  (senza fusi orari sul server si usa l'ora del server)
    ITALIA = None

APRI = urllib.request.build_opener(urllib.request.ProxyHandler({}))      # niente proxy: la pagina e' su questo server
TITOLO = re.compile(r"<title>[^<]*Revisione", re.IGNORECASE)


def chiedi(porta: int, percorso: str, attesa: float = 20.0) -> dict:
    with APRI.open(f"http://127.0.0.1:{porta}{percorso}", timeout=attesa) as r:
        dati = json.loads(r.read(1 << 22).decode("utf-8"))
    if not isinstance(dati, dict):
        raise ValueError("risposta che non e' un oggetto JSON")
    return dati


def perche_la_pagina_non_si_apre(porta: int, attesa: float = 20.0) -> str:
    """'' se la pagina si apre (risposta 200, HTML, "Revisione" nel titolo), altrimenti il perche' in poche parole."""
    try:
        with APRI.open(f"http://127.0.0.1:{porta}/", timeout=attesa) as r:
            tipo = r.headers.get("Content-Type") or ""
            testo = r.read(1 << 20).decode("utf-8", "replace")
    except urllib.error.HTTPError as e:
        return f"risponde con un errore ({e.code})"
    except (urllib.error.URLError, OSError) as e:
        return f"non risponde ({getattr(e, 'reason', e)})"
    if not tipo.startswith("text/html") or not TITOLO.search(testo):
        return "al posto della pagina arriva qualcos'altro"
    return ""


def quando(t) -> str:
    if ITALIA is not None:
        from datetime import datetime
        return datetime.fromtimestamp(t, ITALIA).strftime("%d/%m/%Y %H:%M")
    return time.strftime("%d/%m/%Y %H:%M", time.localtime(t))


def pronta(porta: int, versione: str) -> int:
    v = str(chiedi(porta, "/api/salute", 10).get("versione") or "?")
    if versione and v != versione:
        print(f"Risponde ancora la versione {v}, ma quella installata è la {versione}.")
        return 5
    perche = perche_la_pagina_non_si_apre(porta)
    if perche:
        print(f"Il programma risponde (versione {v}), ma la pagina non si apre: {perche}.")
        return 4
    print(f"✔ Risponde la versione {v} e la pagina si apre.")
    return 0


def dici_lo_stato(s: dict, versione: str, perche_pagina: str) -> int:
    v = str(s.get("versione") or "?")
    print("  ✔ La pagina della revisione risponde (versione %s)." % v)
    codice = 0
    if versione and v != versione:
        print("  ✘ Ma la versione installata è la %s: il contenitore usa ancora il programma di prima." % versione)
        codice = 5
    if perche_pagina:
        print("  ✘ La pagina non si apre: %s." % perche_pagina)
        codice = codice or 4
    elif not codice:
        print("  ✔ La pagina si apre.")
    if not s.get("database"):
        print("  ✘ La pagina non riesce a leggere il database del TAK Server: %s" % (s.get("motivo") or "motivo non detto"))
        print("    Rimedio: in questa pagina, Manutenzione, \"Aggiorna l'installazione\". "
              "Se resta, serve un rapporto per l'assistenza.")
        return codice or 1
    print("  ✔ Legge il database del TAK Server, in sola lettura. Canali: %d." % len(s.get("canali") or []))
    primo, ultimo = s.get("primo"), s.get("ultimo")
    if not isinstance(primo, (int, float)) or not isinstance(ultimo, (int, float)):
        print("  Il TAK Server non ha ancora nessuna posizione: la pagina avrà qualcosa da mostrare dopo il primo "
              "collegamento.")
    else:
        print("  Il TAK Server ha posizioni dal %s al %s (ora italiana)." % (quando(primo), quando(ultimo)))
    print("  Interventi salvati: %d." % int(s.get("salvati") or 0))
    return codice


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description="Stato della pagina della revisione")
    ap.add_argument("cosa", choices=("salute", "pronta", "stato"))
    ap.add_argument("--porta", type=int, default=19520)
    ap.add_argument("--versione", default="", help="la versione installata: se risponde un'altra, e' un errore")
    a = ap.parse_args(argv)
    try:
        if a.cosa == "salute":
            chiedi(a.porta, "/api/salute", 5)
            return 0
        if a.cosa == "pronta":
            return pronta(a.porta, a.versione)
        s = chiedi(a.porta, "/api/stato", 60)
        return dici_lo_stato(s, a.versione, perche_la_pagina_non_si_apre(a.porta))
    except (urllib.error.URLError, OSError) as e:
        if a.cosa != "salute":
            print(("  ✘ " if a.cosa == "stato" else "") + "La pagina della revisione non risponde (%s)." % getattr(e, "reason", e))
        return 2
    except (ValueError, UnicodeDecodeError) as e:
        if a.cosa != "salute":
            print(("  ✘ " if a.cosa == "stato" else "")
                  + "La pagina della revisione risponde in un modo che questo controllo non capisce (%s)." % e)
        return 3


if __name__ == "__main__":
    sys.exit(main())
