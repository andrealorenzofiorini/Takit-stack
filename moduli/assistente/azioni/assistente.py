#!/usr/bin/env python3
"""I pulsanti del modulo Assistente (connettore per Claude): controllo, collegamenti attivi e registro, scollegamento.
Li lancia la console, da amministratore del server. Leggono i file del connettore senza fidarsi del contenuto."""
import datetime
import json
import os
import subprocess
import sys
import urllib.error
import urllib.request

STATO = os.environ.get("TAKIT_PROVA_STATO_ASSISTENTE", "/var/lib/takit-assistente")
PORTA = 19580
SERVIZIO = "takit-assistente.service"


def ora(t) -> str:
    try:
        return datetime.datetime.fromtimestamp(float(t)).strftime("%d/%m/%Y %H:%M")
    except (TypeError, ValueError, OSError, OverflowError):
        return "?"


def pulito(x, n: int = 60) -> str:
    return "".join(c for c in str(x) if c.isprintable())[:n]


def leggi_json(percorso: str):
    try:
        with open(percorso, "rb") as f:
            return json.loads(f.read(8 << 20).decode("utf-8"))
    except (OSError, ValueError):
        return None


def chiedi(url: str, timeout: int = 8):
    try:
        with urllib.request.build_opener(urllib.request.ProxyHandler({})).open(url, timeout=timeout) as r:
            return r.status, json.loads(r.read(1 << 16).decode("utf-8"))
    except urllib.error.HTTPError as e:
        return e.code, None
    except (urllib.error.URLError, OSError, ValueError):
        return 0, None


def collegamenti() -> list:
    d = leggi_json(os.path.join(STATO, "archivio.json"))
    gettoni = d.get("gettoni") if isinstance(d, dict) and isinstance(d.get("gettoni"), dict) else {}
    clienti = d.get("clienti") if isinstance(d, dict) and isinstance(d.get("clienti"), dict) else {}
    visti = {}
    for v in gettoni.values():
        if isinstance(v, dict) and v.get("tipo") == "rinnovo":
            visti[str(v.get("famiglia"))] = {"utente": pulito(v.get("utente")), "scade": v.get("scade"),
                                             "client": pulito((clienti.get(v.get("cliente")) or {}).get("nome") or "-")}
    return list(visti.values())


def controlla() -> int:
    pagina = "https://" + (os.environ.get("TAKIT_PAGINA") or "mcp." + os.environ.get("TAKIT_DOMINIO", ""))
    problemi = []
    print("== Servizio")
    attivo = subprocess.run(["systemctl", "is-active", "--quiet", SERVIZIO]).returncode == 0
    print(f"  {'✔' if attivo else 'ERRORE:'} {SERVIZIO} {'attivo' if attivo else 'non attivo'}")
    if not attivo:
        problemi.append("servizio non attivo")
    codice, d = chiedi(f"http://127.0.0.1:{PORTA}/salute")
    if codice == 200 and isinstance(d, dict):
        print(f"  ✔ risponde su questo server (versione {pulito(d.get('versione'), 20)})")
    else:
        print("  ERRORE: non risponde su questo server")
        problemi.append("connettore non raggiungibile su questo server")
    print("== Da internet")
    codice, d = chiedi(pagina.rstrip("/") + "/.well-known/oauth-protected-resource", timeout=15)
    if codice == 200 and isinstance(d, dict) and d.get("resource") == pagina.rstrip("/") + "/mcp":
        print(f"  ✔ {pagina}/mcp risponde con certificato valido")
    else:
        print(f"  ERRORE: {pagina} non risponde da internet (codice {codice}): verificare il nome nel DNS e il "
              "certificato pubblico")
        problemi.append("indirizzo pubblico non raggiungibile")
    print("== Collegamenti attivi")
    attivi = collegamenti()
    for c in attivi:
        print(f"  {c['utente']} con {c['client']}, valido fino al {ora(c['scade'])}")
    if not attivi:
        print("  nessuno")
    print("\n== In breve")
    if problemi:
        print("ERRORE: " + "; ".join(problemi) + ".")
        return 1
    print(f"✔ Connettore funzionante: {pagina}/mcp. Collegamenti attivi: {len(attivi)}.")
    return 0


def registro() -> int:
    attivi = collegamenti()
    print("== Collegamenti attivi")
    for c in attivi:
        print(f"  {c['utente']} con {c['client']}, valido fino al {ora(c['scade'])}")
    if not attivi:
        print("  nessuno")
    print("== Ultime 40 richieste")
    righe = []
    try:
        with open(os.path.join(STATO, "registro.jsonl"), encoding="utf-8", errors="replace") as f:
            righe = f.readlines()[-40:]
    except OSError:
        pass
    for r in righe:
        try:
            v = json.loads(r)
        except ValueError:
            continue
        if not isinstance(v, dict):
            continue
        dettagli = " ".join(pulito(v.get(k), 80) for k in ("utente", "strumento", "client", "motivo") if v.get(k))
        argomenti = v.get("argomenti")
        if isinstance(argomenti, dict) and argomenti:
            dettagli += " " + pulito(json.dumps(argomenti, ensure_ascii=False), 120)
        print(f"  {ora(v.get('quando'))}  {pulito(v.get('evento'), 50)}  {dettagli}")
    if not righe:
        print("  nessuna")
    print("\n== In breve")
    print(f"✔ Collegamenti attivi: {len(attivi)}. Richieste mostrate: {len(righe)}.")
    return 0


def scollega() -> int:
    attivi = len(collegamenti())
    print("== Scollegamento")
    subprocess.run(["systemctl", "stop", SERVIZIO])
    for nome in ("archivio.json",):
        try:
            os.unlink(os.path.join(STATO, nome))      # un collegamento simbolico si rimuove, non si segue
        except FileNotFoundError:
            pass
    codice = subprocess.run(["systemctl", "start", SERVIZIO]).returncode
    print("\n== In breve")
    if codice:
        print("! Collegamenti revocati, ma il servizio non è ripartito: premere \"Riavvia\".")
        return 1
    print(f"✔ Collegamenti revocati: {attivi}. Per usare di nuovo il connettore, ricollegarlo da Claude.")
    return 0


if __name__ == "__main__":
    comandi = {"controlla": controlla, "registro": registro, "scollega": scollega}
    if len(sys.argv) != 2 or sys.argv[1] not in comandi:
        print("ERRORE: comando non valido.")
        sys.exit(2)
    sys.exit(comandi[sys.argv[1]]())
