#!/usr/bin/env python3
"""Per il laboratorio automatico (9/12/2026): i canali da scegliere nella console, letti dal login vero.

    sudo python3 prove/canali_dal_login.py --impianto /etc/takit-stack/impianto.json

Crea nel login (Authentik) tre gruppi come li crea TAK Portal: un canale ("tak_PROVA Canali"), un gruppo di ruolo
("tak_ROLE_PROVA") e uno che non c'entra. Poi fa quello che fa il giro di guardia (strumenti/canali.py) e controlla
che nello stato della console ci sia il canale, senza "tak_", e non gli altri due. Alla fine toglie i gruppi.
Esce con 0 se tutto e' come deve essere. Solo libreria standard di Python.
"""
import argparse
import json
import os
import sys
import urllib.error
import urllib.parse
import urllib.request

RADICE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(RADICE, "strumenti"))
sys.path.insert(0, os.path.join(RADICE, "console"))
import canali  # noqa: E402
import impianto as attrezzi  # noqa: E402
import takit_console as console  # noqa: E402

GRUPPI = ("tak_PROVA Canali", "tak_ROLE_PROVA", "prova-non-un-canale")


def deve(vero, che_cosa):
    print(("  ✔ " if vero else "  ✘ ") + che_cosa)
    if not vero:
        sys.exit(1)


def chiama(chiave, metodo, percorso, corpo=None):
    rq = urllib.request.Request(f"{canali.indirizzo_del_login()}/api/v3/{percorso}", method=metodo,
                                data=json.dumps(corpo).encode() if corpo is not None else None,
                                headers={"Authorization": f"Bearer {chiave}", "Content-Type": "application/json",
                                         "Accept": "application/json"})
    with urllib.request.build_opener(urllib.request.ProxyHandler({})).open(rq, timeout=30) as r:
        testo = r.read().decode("utf-8", "replace")
    return json.loads(testo) if testo.strip() else None


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--impianto", required=True)
    imp = attrezzi.leggi_impianto(ap.parse_args().impianto)
    chiave = attrezzi.leggi_segreti(imp).get(canali.SEGRETO, "")
    deve(bool(chiave), "c'e' la chiave con cui lo stack gestisce il login")
    creati = []
    try:
        for nome in GRUPPI:
            creati.append(chiama(chiave, "POST", "core/groups/", {"name": nome})["pk"])
        voce = canali.aggiorna(imp)
        print(f"  letti dal login: {voce['canali']} {voce['errore']}")
        deve(not voce["errore"], "il login ha risposto")
        deve("PROVA Canali" in voce["canali"], 'il gruppo "tak_PROVA Canali" e\' il canale "PROVA Canali"')
        deve(not any("ROLE" in c or "non-un-canale" in c for c in voce["canali"]),
             "i gruppi dei ruoli e quelli senza tak_ non sono canali")
        stato = console.genera_stato(imp)
        deve("PROVA Canali" in stato["canali"]["noti"], "la console lo mette nel suo stato, per la pagina")
        deve(chiave not in json.dumps(stato), "nello stato non c'e' la chiave del login")
    finally:
        for pk in creati:
            try:
                chiama(chiave, "DELETE", f"core/groups/{urllib.parse.quote(str(pk))}/")
            except (urllib.error.URLError, OSError):
                pass
    voce = canali.aggiorna(imp)
    deve("PROVA Canali" not in voce["canali"] and not voce["errore"], "tolto il gruppo, al giro dopo il canale non c'e' piu'")
    return 0


if __name__ == "__main__":
    sys.exit(main())
