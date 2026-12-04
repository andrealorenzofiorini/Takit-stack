"""Per il laboratorio automatico: aspetta che la prima installazione abbia installato da sola un modulo, e ne mostra il
risultato. Esce con il codice dell'installazione; 3 se in tempo non e' arrivata.

    sudo python3 prove/installato_da_solo.py --impianto /etc/takit-stack/impianto.json ingresso
"""
import argparse
import os
import sys
import time

QUI = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(os.path.dirname(QUI), "strumenti"))
sys.path.insert(0, os.path.join(os.path.dirname(QUI), "console"))

import takit_console as c  # noqa: E402
from impianto import leggi_impianto, leggi_json  # noqa: E402


def risultato(imp, modulo):
    try:
        nomi = sorted(os.listdir(imp.p(*c.ESITI)), reverse=True)
    except OSError:
        return None
    for n in nomi:
        e = leggi_json(imp.p(*c.ESITI, n))
        if isinstance(e, dict) and (e.get("modulo"), e.get("azione")) == (modulo, "sistema-installa"):
            return e
    return None


def main(argomenti=None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--impianto", required=True)
    ap.add_argument("--minuti", type=int, default=25)
    ap.add_argument("modulo")
    a = ap.parse_args(argomenti)
    imp = leggi_impianto(a.impianto)
    fine = time.time() + a.minuti * 60
    while time.time() < fine:
        e = risultato(imp, a.modulo)
        if e:
            print(str(e.get("uscita") or ""))
            print(f"== {a.modulo}: installato da {e.get('utente')}, codice {e.get('codice')}")
            if e.get("utente") != c.UTENTE_PRIMA_INSTALLAZIONE:
                print("ERRORE: non l'ha installato la prima installazione automatica")
                return 4
            return int(e.get("codice") or 0)
        time.sleep(3)
    print(f"ERRORE: in {a.minuti} minuti l'installazione di {a.modulo} non e' partita o non e' finita")
    print("prima installazione:", leggi_json(imp.p(*c.PRIMA_INSTALLAZIONE)))
    return 3


if __name__ == "__main__":
    sys.exit(main())
