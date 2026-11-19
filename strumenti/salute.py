#!/usr/bin/env python3
"""Salute dei moduli: misura se ogni modulo risponde, come dice la sua scheda, e avvisa quando uno cade.

Come si misura un modulo lo dice la voce "controllo" della sua scheda (formato 3):
  tcp    con "porta": la porta locale deve accettare un collegamento
  http   con "porta" (e "percorso"): la pagina locale deve rispondere senza errori del server
  stato  con "file": un file .sh del modulo, che esce con 0 se va tutto bene e dice perche' nell'ultima riga
Dal formato 6 un controllo tcp o http puo' avere un controllo in piu' ("in_piu"): un file come quello di "stato",
lanciato solo se la porta o la pagina rispondono. Serve per un pezzo del modulo che puo' guastarsi anche quando
il resto risponde. Se la scheda nomina anche un "rimedio", a premerlo ci pensa la console (takit_console.py guardia).
Una scheda che non dice come misurare il modulo non e' un errore: il modulo resta "non misurato".

Uso
  salute.py stato --impianto FILE    misura adesso e stampa
  salute.py giro  --impianto FILE    misura, confronta con il giro prima, avvisa per email se qualcosa cambia

Un modulo e' dato per caduto dopo due giri falliti di fila: un singolo intoppo non manda email.
Solo libreria standard di Python.
"""
import argparse
import http.client
import socket
import sys
import threading
import time
import urllib.request
from typing import Dict, List

import posta
from impianto import (Impianto, almeno, ambiente_azione, carica_stack, file_sicuro, ha_servizi, in_uso, lancia_e_segui,
                      leggi_impianto, leggi_installati, leggi_json, leggi_segreti, moduli_in_uso, nascondi_segreti,
                      scrivi_json)

FILE = ("salute.json",)
ATTESA_RETE = 4
ATTESA_FILE = 30
GIRI_PER_CADERE = 2


def _lancia_il_file(s, imp: Impianto, mid: str, file: str):
    """Lancia un file .sh del modulo. Restituisce (codice, ultima riga scritta), oppure (None, perche' non si puo')."""
    cartella = s.cartella_di[mid]
    percorso, perche = file_sicuro(cartella, file)
    if perche:
        return None, perche
    codice, uscita = lancia_e_segui(["/bin/bash", percorso], cartella, ambiente_azione(imp, mid, cartella, "salute"),
                                    None, ATTESA_FILE)
    righe = [r.strip() for r in nascondi_segreti(uscita, leggi_segreti(imp)).split("\n") if r.strip()]
    return codice, (righe[-1] if righe else "")[:200]


def misura(s, imp: Impianto, mid: str) -> dict:
    """Misura un modulo. Restituisce {"tipo": "ok" | "errore" | "ignoto", "testo": perche'}."""
    esito = _misura(s, imp, mid)
    m = s.moduli[mid]
    in_piu = m["controllo"].get("in_piu") if almeno(m, 6) else None
    if in_piu and esito["tipo"] == "ok":
        # la porta o la pagina rispondono: adesso il pezzo che puo' guastarsi per conto suo
        codice, testo = _lancia_il_file(s, imp, mid, in_piu)
        if codice != 0:
            return {"tipo": "errore", "testo": testo, "modo": "stato", "in_piu": True}
    return esito


def _misura(s, imp: Impianto, mid: str) -> dict:
    m = s.moduli[mid]
    c = m["controllo"]
    if not almeno(m, 3):
        return {"tipo": "ignoto", "testo": ""}
    tipo, porta = c.get("tipo"), c.get("porta")
    if tipo == "tcp" and porta:
        try:
            socket.create_connection(("127.0.0.1", porta), timeout=ATTESA_RETE).close()
        except OSError:
            return {"tipo": "errore", "testo": f"la porta {porta} non accetta collegamenti"}
        return {"tipo": "ok", "testo": f"porta {porta}"}
    if tipo == "http" and porta:
        k = http.client.HTTPConnection("127.0.0.1", porta, timeout=ATTESA_RETE)
        try:
            k.request("GET", c.get("percorso", "/"), headers={"User-Agent": "takit-salute"})
            codice = k.getresponse().status
        except (OSError, http.client.HTTPException):
            return {"tipo": "errore", "testo": f"la pagina sulla porta {porta} non risponde"}
        finally:
            k.close()
        if codice >= 500:
            return {"tipo": "errore", "testo": f"la pagina sulla porta {porta} risponde con un errore ({codice})"}
        return {"tipo": "ok", "testo": f"pagina sulla porta {porta}"}
    if tipo == "stato" and c.get("file"):
        codice, testo = _lancia_il_file(s, imp, mid, c["file"])
        if codice is None:
            return {"tipo": "errore", "testo": testo}
        return {"tipo": "ok" if codice == 0 else "errore", "testo": testo, "modo": "stato"}
    return {"tipo": "ignoto", "testo": ""}


def misura_tutti(s, imp: Impianto) -> Dict[str, dict]:
    """Misura insieme tutti i moduli del profilo: un modulo lento non fa aspettare gli altri."""
    misure: Dict[str, dict] = {}
    installati = leggi_installati(imp)

    def una(mid: str) -> None:
        m = s.moduli[mid]
        if (m["stato"] == "previsto" or (ha_servizi(m) and not installati.get(mid, {}).get("acceso"))
                or (m["origine"]["uso"] == "interno" and not ha_servizi(m) and not in_uso(s, imp, mid, installati))):
            # non ancora fornito da questo stack, non installato, spento apposta, o un pezzo dello stack che su
            # questo server non si usa (la posta mai impostata, i backup spenti):
            # non e' un guasto e non deve far partire avvisi
            misure[mid] = {"tipo": "ignoto", "testo": ""}
            return
        try:
            misure[mid] = misura(s, imp, mid)
        except Exception as e:  # una misura che si rompe non deve fermare le altre
            misure[mid] = {"tipo": "errore", "testo": f"la misura non e' riuscita: {str(e)[:120]}"}

    fili = [threading.Thread(target=una, args=(mid,), daemon=True) for mid in moduli_in_uso(s, imp)]
    for f in fili:
        f.start()
    for f in fili:
        f.join(timeout=ATTESA_FILE + 10)
    return misure


def giro(imp: Impianto) -> int:
    """Un giro di sorveglianza. Restituisce 0 se nessun modulo e' caduto."""
    adesso = int(time.time())
    s = carica_stack(imp)
    prima = (leggi_json(imp.p(*FILE)) or {}).get("moduli", {})
    if s.errori:
        misure = {"schede": {"tipo": "errore", "testo": "le schede hanno errori: " + s.errori[0][:160]}}
        nomi = {"schede": "Schede dei moduli"}
    else:
        misure = misura_tutti(s, imp)
        nomi = {mid: s.moduli[mid]["nome"] for mid in misure}
    dopo, caduti, tornati = {}, [], []
    for mid, x in misure.items():
        v = prima.get(mid) if isinstance(prima.get(mid), dict) else {}
        falliti = int(v.get("falliti") or 0) + 1 if x["tipo"] == "errore" else 0
        giu = falliti >= GIRI_PER_CADERE
        if giu and not v.get("giu"):
            caduti.append(mid)
        if not giu and v.get("giu") and x["tipo"] != "errore":
            tornati.append(mid)
        dopo[mid] = {"tipo": x["tipo"], "testo": x["testo"], "falliti": falliti, "nome": nomi[mid], "modo": x.get("modo", ""),
                     "in_piu": bool(x.get("in_piu")),
                     "giu": giu or (bool(v.get("giu")) and x["tipo"] == "errore"),
                     "da": v.get("da", adesso) if v.get("tipo") == x["tipo"] else adesso}
    ancora_giu = [mid for mid, x in dopo.items() if x["giu"]]
    print("== Giro di sorveglianza")
    for mid, x in dopo.items():
        segno = {"ok": "✔", "errore": "!"}.get(x["tipo"], " ")
        print(f"  {segno} {x['nome']}: " + {"ok": "a posto", "errore": "non va, " + x["testo"]}.get(x["tipo"], "non misurato"))
    avviso = ""
    if caduti or tornati:
        dove = imp.dominio or "questo server"
        righe = [("DA GUARDARE" if dopo[m]["modo"] == "stato" else "NON RISPONDE") + f": {dopo[m]['nome']} ({dopo[m]['testo']})"
                 for m in caduti]
        righe += [f"Tornato a posto: {dopo[m]['nome']}" for m in tornati]
        altri = [m for m in ancora_giu if m not in caduti]
        if altri:
            righe.append("Ancora fermi da prima: " + ", ".join(dopo[m]["nome"] for m in altri))
        elif not caduti:
            righe.append("Adesso risponde tutto.")
        oggetto = (f"takit {dove}: da guardare {', '.join(dopo[m]['nome'] for m in caduti)}" if caduti
                   else f"takit {dove}: tornato a posto {', '.join(dopo[m]['nome'] for m in tornati)}")
        testo = "\n".join(righe) + f"\n\nControllato alle {time.strftime('%H:%M del %d/%m/%Y', time.localtime(adesso))}.\n"
        if imp.dominio:
            testo += f"Console: https://admin.{imp.dominio}/\n"
        riuscito, esito = posta.manda(imp, oggetto, testo)
        avviso = esito if riuscito else "NON MANDATO: " + esito
        if riuscito:
            print("✔ avviso mandato: " + esito)
        elif imp.posta:
            print("ERRORE: avviso non mandato: " + esito)
        else:       # dove la posta non si usa non e' un errore: quello che e' successo si vede nella console
            print("  avviso non mandato per email: su questo server la posta non è in uso. Si vede nella console.")
    campanello = ""
    if imp.campanello and not ancora_giu:
        indirizzo = leggi_segreti(imp).get("SORVEGLIANZA_CAMPANELLO", "")
        if indirizzo.startswith("https://"):
            try:
                urllib.request.urlopen(indirizzo, timeout=10).close()
                campanello = "suonato"
            except OSError:
                campanello = "non raggiunto"
    scrivi_json(imp.p(*FILE), {"quando": adesso, "moduli": dopo, "ultimo_avviso": avviso, "campanello": campanello}, 0o644)
    print("\n== In breve")
    if ancora_giu:
        print("ERRORE: da guardare: " + ", ".join(dopo[m]["nome"] for m in ancora_giu))
    else:
        misurati = len([x for x in dopo.values() if x["tipo"] != "ignoto"])
        print(f"✔ A posto tutti i {misurati} moduli misurati.")
    return 1 if ancora_giu else 0


def main(argomenti: List[str] = None) -> int:
    ap = argparse.ArgumentParser(description="Salute dei moduli dello stack.")
    ap.add_argument("comando", choices=("stato", "giro", "fresco"))
    ap.add_argument("--impianto", required=True)
    ap.add_argument("--minuti", type=int, default=30, help="per 'fresco': quanto puo' essere vecchio l'ultimo giro")
    a = ap.parse_args(argomenti)
    try:
        imp = leggi_impianto(a.impianto)
    except ValueError as e:
        print(f"ERRORE: {e}")
        return 2
    if a.comando == "giro":
        return giro(imp)
    if a.comando == "fresco":   # e' il controllo del modulo sorveglianza: l'ultimo giro e' recente?
        ultimo = int((leggi_json(imp.p(*FILE)) or {}).get("quando") or 0)
        if not ultimo:
            print("nessun giro di sorveglianza fatto finora")
            return 1
        minuti = (int(time.time()) - ultimo) // 60
        print(f"ultimo giro {minuti} minuti fa")
        return 0 if minuti <= a.minuti else 1
    s = carica_stack(imp)
    if s.errori:
        print("ERRORE: le schede hanno errori: " + s.errori[0])
        return 2
    misure = misura_tutti(s, imp)
    for mid, x in misure.items():
        print(f"{mid}: {x['tipo']} {x['testo']}".rstrip())
    return 1 if any(x["tipo"] == "errore" for x in misure.values()) else 0


if __name__ == "__main__":
    sys.exit(main())
