#!/usr/bin/env python3
"""Chiede alla pagina della revisione come sta e lo dice in righe. Lo usano servizi/dopo.sh e azioni/controlla.sh.

    python3 -I stato.py salute --porta N   esce con 0 se la pagina risponde
    python3 -I stato.py stato --porta N    scrive lo stato. Esce con 0 se va tutto, 1 se la pagina non legge il database
                                           del TAK Server, 2 se la pagina non risponde, 3 se risponde in modo strano

E' un file a parte, e non un pezzo di Python scritto tra apici dentro lo script della shell: il 5/12/2026, nella prima
installazione in laboratorio, un apostrofo in un testo ("l'installazione") chiudeva l'apice della shell, il controllo
finale si fermava con un errore di Python e l'installazione diceva, sbagliando, che la pagina non leggeva il database.

Solo libreria standard di Python.
"""
import argparse
import json
import sys
import time
import urllib.error
import urllib.request

try:
    from zoneinfo import ZoneInfo
    ITALIA = ZoneInfo("Europe/Rome")
except Exception:  # noqa: BLE001  (senza fusi orari sul server si usa l'ora del server)
    ITALIA = None


def chiedi(porta: int, percorso: str, attesa: float = 20.0) -> dict:
    # niente proxy: la pagina e' su questo server
    apri = urllib.request.build_opener(urllib.request.ProxyHandler({}))
    with apri.open(f"http://127.0.0.1:{porta}{percorso}", timeout=attesa) as r:
        dati = json.loads(r.read(1 << 22).decode("utf-8"))
    if not isinstance(dati, dict):
        raise ValueError("risposta che non e' un oggetto JSON")
    return dati


def quando(t) -> str:
    if ITALIA is not None:
        from datetime import datetime
        return datetime.fromtimestamp(t, ITALIA).strftime("%d/%m/%Y %H:%M")
    return time.strftime("%d/%m/%Y %H:%M", time.localtime(t))


def dici_lo_stato(s: dict) -> int:
    print("  ✔ La pagina della revisione risponde (versione %s)." % s.get("versione", "?"))
    if not s.get("database"):
        print("  ✘ La pagina non riesce a leggere il database del TAK Server: %s" % (s.get("motivo") or "motivo non detto"))
        print("    Rimedio: in questa pagina, Manutenzione, \"Aggiorna l'installazione\". "
              "Se resta, serve un rapporto per l'assistenza.")
        return 1
    print("  ✔ Legge il database del TAK Server, in sola lettura. Canali: %d." % len(s.get("canali") or []))
    primo, ultimo = s.get("primo"), s.get("ultimo")
    if not isinstance(primo, (int, float)) or not isinstance(ultimo, (int, float)):
        print("  Il TAK Server non ha ancora nessuna posizione: la pagina avrà qualcosa da mostrare dopo il primo "
              "collegamento.")
    else:
        print("  Il TAK Server ha posizioni dal %s al %s (ora italiana)." % (quando(primo), quando(ultimo)))
    print("  Interventi salvati: %d." % int(s.get("salvati") or 0))
    fuso = s.get("fuso_del_tak")
    if isinstance(fuso, int) and fuso:
        print("  Nota: il TAK Server scrive gli orari con un orologio spostato di %+d minuti; la pagina ne tiene conto."
              % (fuso // 60))
    return 0


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description="Stato della pagina della revisione")
    ap.add_argument("cosa", choices=("salute", "stato"))
    ap.add_argument("--porta", type=int, default=19520)
    a = ap.parse_args(argv)
    try:
        if a.cosa == "salute":
            chiedi(a.porta, "/api/salute", 5)
            return 0
        return dici_lo_stato(chiedi(a.porta, "/api/stato"))
    except (urllib.error.URLError, OSError) as e:
        if a.cosa == "stato":
            print("  ✘ La pagina della revisione non risponde (%s)." % getattr(e, "reason", e))
        return 2
    except (ValueError, UnicodeDecodeError) as e:
        if a.cosa == "stato":
            print("  ✘ La pagina della revisione risponde in un modo che questo controllo non capisce (%s)." % e)
        return 3


if __name__ == "__main__":
    sys.exit(main())
