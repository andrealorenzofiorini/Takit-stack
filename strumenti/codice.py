#!/usr/bin/env python3
"""Il codice dal telefono per chi amministra (secondo fattore) e il limite alle password sbagliate (7/12/2026).

Andrea, scegliendo che cosa prendere da infra-TAK: il secondo fattore "Si', per chi amministra". Il login (Authentik)
lo chiede con i due file che scrive il motore (motore.blueprint_del_codice, motore.blueprint_dei_tentativi); qui ci
sono i pulsanti della pagina del login che servono quando qualcosa va storto, e il racconto di com'e' messo:

  togli      "Rimuovi il codice di un utente": via tutti i suoi secondi fattori (telefono perso o cambiato). Al
             prossimo accesso, se amministra, il login gliene fa configurare uno nuovo. Il nome arriva sull'ingresso.
  spegni     "Disattiva il codice per gli amministratori": solo per un guasto. Scrive "secondo_fattore": false nel file
             dell'impianto e riscrive i file del login: Authentik li applica da solo (da pochi secondi a tre minuti).
  riaccendi  il contrario.
  racconta   la parte "Codice per chi amministra" del risultato dell'installazione del login: chi amministra, e chi
             ha gia' il codice. Aspetta che Authentik abbia applicato i file (al primo avvio ci mette un po').

Se nessuno riesce piu' a entrare dal login (telefono perso e nessun altro amministratore): dal terminale del server
si apre il secondo accesso della console (takit_console.py apri-accesso) e da li' si preme "Togli il codice di un
utente". Il secondo accesso non chiede il codice: per questo va richiuso appena finito.

Del nome di un utente si scrive solo quello che il login risponde; nessuna password, nessun codice passa da qui."""
import argparse
import json
import os
import re
import subprocess
import sys
import time
from typing import List, Optional

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from impianto import Impianto, carica_stack, leggi_impianto, leggi_json, riscrivi  # noqa: E402
import motore  # noqa: E402

LOGIN = f"{motore.PROGETTO}-identita-server-1"
RE_CHI = re.compile(r"^[A-Za-z0-9@._+-]{1,150}$")
ATTESA = int(os.environ.get("TAKIT_ATTESA_LOGIN", "12"))       # quante volte chiedere, aspettando i file del login
PAUSA = float(os.environ.get("TAKIT_PAUSA_LOGIN", "10"))
APP = "un'app per i codici sul telefono (per esempio Google Authenticator, Microsoft Authenticator o FreeOTP)"

# Python che gira dentro il login (ak shell). I dati entrano dall'ambiente, escono in una riga JSON.
PY_TOGLI = '''
import json, os
from authentik.core.models import User
from authentik.stages.authenticator import devices_for_user
chi = os.environ["TAKIT_CHI"]
u = User.objects.filter(username=chi).first() or User.objects.filter(email__iexact=chi).first()
if u is None:
    print("TAKIT-CODICE " + json.dumps({"trovato": False}))
else:
    tolti = 0
    for d in list(devices_for_user(u, confirmed=None)):
        d.delete()
        tolti += 1
    print("TAKIT-CODICE " + json.dumps({"trovato": True, "nome": u.username, "tolti": tolti}))
'''
PY_RACCONTA = '''
import json, os
from authentik.core.models import User
from authentik.flows.models import FlowStageBinding
from authentik.stages.authenticator import devices_for_user
def legato(nome):
    return FlowStageBinding.objects.filter(target__slug="default-authentication-flow", stage__name=nome).exists()
chi = []
for u in User.objects.filter(is_active=True).exclude(type__in=["service_account", "internal_service_account"]).order_by("username"):
    if u.all_groups().filter(name=os.environ["TAKIT_GRUPPO"]).exists():
        chi.append([u.username, any(True for _ in devices_for_user(u))])
print("TAKIT-CODICE " + json.dumps({"codice": legato(os.environ["TAKIT_PASSO_CODICE"]),
                                    "tentativi": legato(os.environ["TAKIT_PASSO_TENTATIVI"]), "chi": chi}))
'''


def nel_login(imp: Impianto, codice: str, **ambiente) -> Optional[dict]:
    """Lancia del Python dentro il login; la sua riga "TAKIT-CODICE {...}", oppure None se il login non risponde."""
    comando = [imp.docker, "exec"]
    for k in ambiente:
        comando += ["-e", k]
    try:
        r = subprocess.run(comando + [LOGIN, "ak", "shell", "-c", codice], capture_output=True, text=True,
                           stdin=subprocess.DEVNULL, timeout=180, env=dict(os.environ, **ambiente))
    except (OSError, subprocess.TimeoutExpired):
        return None
    for riga in reversed((r.stdout or "").splitlines()):
        if riga.startswith("TAKIT-CODICE "):
            try:
                d = json.loads(riga[len("TAKIT-CODICE "):])
            except ValueError:
                return None
            return d if isinstance(d, dict) else None
    return None


def togli(imp: Impianto, righe: List[str]) -> int:
    chi = (righe[0] if righe else "").strip()
    print("== Rimuovi il codice di un utente")
    if not RE_CHI.match(chi):
        print("ERRORE: indicare il nome utente (o l'indirizzo email) usato per accedere: lettere, numeri, . _ - @ +.")
        return 2
    d = nel_login(imp, PY_TOGLI, TAKIT_CHI=chi)
    if d is None:
        print("ERRORE: il login non risponde. Verificare la sua pagina, poi riprovare.")
        return 1
    if not d.get("trovato"):
        print(f"ERRORE: nel login non esiste l'utente {chi}. Il nome è quello usato per accedere (nel portale, la colonna "
              "del nome utente).")
        return 1
    nome, tolti = str(d.get("nome", chi)), int(d.get("tolti", 0))
    if not tolti:
        print(f"✔ {nome} non aveva alcun codice: nulla da rimuovere.")
        return 0
    print(f"✔ Codici di {nome} rimossi ({tolti}).")
    print(f"  Al prossimo accesso, se è un amministratore, il login gli fa configurare un nuovo codice: serve {APP}.")
    print("  Se non è un amministratore, accede con la sola password.")
    return 0


def cambia(imp: Impianto, acceso: bool) -> int:
    print("== Codice per gli amministratori")
    dati = leggi_json(imp.file)
    if not isinstance(dati, dict):
        print("ERRORE: impossibile leggere il file dell'impianto.")
        return 1
    if acceso:
        dati.pop("secondo_fattore", None)
    else:
        dati["secondo_fattore"] = False
    riscrivi(imp.file, json.dumps(dati, ensure_ascii=False, indent=2) + "\n")
    imp = leggi_impianto(imp.file)             # se non si rilegge, meglio saperlo subito
    s = carica_stack(imp)
    if not motore.indirizzo_del_login(s, imp, None):
        print("! Il login non è installato: l'impostazione vale dalla sua installazione.")
        return 0
    motore.scrivi_il_login(s, imp, imp.motore)
    if acceso:
        print("✔ Riattivato: gli amministratori inseriscono di nuovo, oltre alla password, il codice dal telefono. Chi non l'ha")
        print(f"  ancora configurato lo fa al prossimo accesso (serve {APP}).")
        print("  Il login lo applica automaticamente: può richiedere fino a tre minuti, e fino ad allora si entra ancora senza codice.")
    else:
        print("✔ Disattivato: gli amministratori senza codice entrano con la sola password. Il login lo applica automaticamente,")
        print("  in pochi secondi. Chi ha già un codice deve comunque inserirlo: se non funziona, \"Rimuovi il codice di un utente\".")
        print("! Riattivarlo appena risolto il guasto: la console può eseguire qualsiasi operazione, anche eliminare dati.")
    return 0


def racconta(imp: Impianto) -> int:
    """Le righe "Codice per chi amministra" del risultato dell'installazione del login. Non fa fallire nulla."""
    print("== Codice per gli amministratori")
    voluto = imp.secondo_fattore
    d: Optional[dict] = None
    for volta in range(max(1, ATTESA)):
        d = nel_login(imp, PY_RACCONTA, TAKIT_GRUPPO=motore.GRUPPO_AMMINISTRATORI,
                      TAKIT_PASSO_CODICE=motore.PASSO_CODICE, TAKIT_PASSO_TENTATIVI=motore.PASSO_TENTATIVI)
        if d is not None and bool(d.get("codice")) == voluto and d.get("tentativi"):
            break
        if volta + 1 < ATTESA:
            time.sleep(PAUSA)
    if d is None:
        print("! il login non ha risposto: lo stato del codice verrà indicato dalla prossima installazione")
        return 0
    if voluto and d.get("codice"):
        print("✔ gli amministratori inseriscono, oltre alla password, un codice dal telefono (secondo fattore)")
    elif voluto:
        print("! il login non ha ancora applicato il codice per gli amministratori: lo farà automaticamente, verificare tra qualche minuto")
    else:
        print("! il codice per gli amministratori è disattivato (pulsante \"Riattiva il codice per gli amministratori\")"
              + ("; il login non l'ha ancora rimosso, lo farà automaticamente" if d.get("codice") else ""))
    for nome, ha in d.get("chi") or []:
        if ha:
            print(f"✔ {nome}: ha il codice")
        elif voluto:
            print(f"! {nome}: non ancora. Al prossimo accesso il login lo farà configurare: serve {APP}")
        else:
            print(f"! {nome}: accede con la sola password")
    if d.get("tentativi"):
        print(f"✔ dopo {motore.TENTATIVI_SBAGLIATI} password errate per lo stesso nome il login si blocca, per "
              f"{motore.MINUTI_DI_FERMO} minuti al massimo (non per gli amministratori: li protegge il codice)")
    else:
        print("! il limite alle password errate non è ancora applicato: il login lo farà automaticamente")
    return 0


def main(argomenti: Optional[List[str]] = None) -> int:
    ap = argparse.ArgumentParser(description="Il codice per gli amministratori, nel login dello stack.")
    ap.add_argument("comando", choices=("togli", "spegni", "riaccendi", "racconta"))
    ap.add_argument("--impianto", required=True)
    a = ap.parse_args(argomenti)
    try:
        imp = leggi_impianto(a.impianto)
    except ValueError as e:
        print(f"ERRORE: {e}")
        return 2
    if a.comando == "togli":
        return togli(imp, sys.stdin.read(4096).split("\n"))
    if a.comando == "racconta":
        return racconta(imp)
    return cambia(imp, a.comando == "riaccendi")


if __name__ == "__main__":
    sys.exit(main())
