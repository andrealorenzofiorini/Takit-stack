#!/usr/bin/env python3
"""Preme un pulsante della console dal terminale, come lo premerebbe la pagina.

Serve alla prova automatica di installazione da zero (docs/laboratorio-automatico.md): su quella macchina non c'e' nessuno davanti a
un browser. La richiesta passa dalla stessa coda della pagina e la esegue lo stesso programma, con gli stessi
controlli: quello che riesce da qui riesce anche dalla pagina.

  sudo python3 strumenti/premi.py --impianto /etc/takit-stack/impianto.json ingresso sistema-installa
  sudo python3 strumenti/premi.py --impianto ... copie rimetti --campo quale=ultimo --campo-da-file chiave=/percorso

Stampa quello che il pulsante ha scritto ed esce con il suo codice. Solo l'amministratore del server puo' usarlo: chi
e' amministratore puo' gia' fare tutto, quindi questo programma non apre niente di nuovo. I valori segreti si passano
con --campo-da-file, mai scritti nel comando."""
import argparse
import os
import secrets
import subprocess
import sys
import time

QUI = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, QUI)
sys.path.insert(0, os.path.join(os.path.dirname(QUI), "console"))

import takit_console as console  # noqa: E402
from impianto import leggi_impianto, leggi_json  # noqa: E402

UTENTE = "prova-automatica"


def campi_da(argomenti) -> dict:
    campi = {}
    for voce in argomenti.campo or []:
        nome, uguale, valore = voce.partition("=")
        if not uguale:
            raise ValueError(f"--campo {voce}: si scrive nome=valore")
        campi[nome] = valore
    for voce in argomenti.campo_da_file or []:
        nome, uguale, percorso = voce.partition("=")
        if not uguale:
            raise ValueError(f"--campo-da-file {voce}: si scrive nome=percorso")
        with open(percorso, encoding="utf-8") as f:
            campi[nome] = f.read().strip()
    return campi


def esito_di(imp, ident: str):
    try:
        nomi = [n for n in os.listdir(imp.p(*console.ESITI)) if n.endswith(f"-{ident}.json")]
    except OSError:
        return None
    return leggi_json(imp.p(*console.ESITI, nomi[0])) if nomi else None


def main(argomenti=None) -> int:
    ap = argparse.ArgumentParser(description="Preme un pulsante della console dal terminale.")
    ap.add_argument("--impianto", required=True)
    ap.add_argument("modulo")
    ap.add_argument("azione")
    ap.add_argument("--campo", action="append", help="nome=valore, per i pulsanti che chiedono qualcosa")
    ap.add_argument("--campo-da-file", action="append", help="nome=percorso: il valore e' il contenuto del file")
    ap.add_argument("--attesa", type=int, default=2400, help="quanti secondi aspettare il risultato")
    a = ap.parse_args(argomenti)
    if os.geteuid() != 0 and not os.environ.get("TAKIT_PROVA_PREMI"):
        print("ERRORE: solo l'amministratore del server puo' premere un pulsante da qui.", file=sys.stderr)
        return 1
    try:
        imp = leggi_impianto(a.impianto)
        campi = campi_da(a)
    except (ValueError, OSError) as e:
        print(f"ERRORE: {e}", file=sys.stderr)
        return 2
    lavoro = {"tipo": "azione", "id": secrets.token_hex(8), "utente": UTENTE, "modulo": a.modulo, "azione": a.azione}
    if campi:
        lavoro["campi"] = campi
    if not console.lavoro_valido(lavoro):
        print("ERRORE: questa richiesta la pagina non la manderebbe: controlla modulo, pulsante e campi.", file=sys.stderr)
        return 2
    for d in (console.LAVORI, console.TMP, console.ESITI):
        os.makedirs(imp.p(*d), exist_ok=True)
    console.metti_in_coda(imp, lavoro)
    # chi lavora di solito lo sveglia il sistema appena compare una richiesta; se non c'e' (o non ancora), lo si lancia
    # qui: due insieme non possono lavorare, il secondo esce subito
    scadenza = time.time() + a.attesa
    esito = None
    while esito is None and time.time() < scadenza:
        subprocess.run([sys.executable, os.path.join(os.path.dirname(QUI), "console", "takit_console.py"), "lavora",
                        "--impianto", imp.file], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        esito = esito_di(imp, lavoro["id"])
        if esito is None:
            time.sleep(2)
    if esito is None:
        print(f"ERRORE: dopo {a.attesa} secondi {a.modulo}/{a.azione} non ha ancora un risultato.", file=sys.stderr)
        return 3
    print(f"== {esito.get('nome', a.modulo + ': ' + a.azione)} ({int(esito.get('fine', 0)) - int(esito.get('inizio', 0))} secondi)")
    print(esito.get("uscita", "").rstrip())
    return int(esito.get("codice", 1))


if __name__ == "__main__":
    sys.exit(main())
