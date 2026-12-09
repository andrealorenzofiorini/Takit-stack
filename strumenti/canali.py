"""I canali del TAK Server che esistono davvero, per farli scegliere da un elenco invece di scriverli a mano.

Un canale del TAK Server e' un gruppo del login (Authentik) il cui nome inizia con "tak_": li crea TAK Portal, e il
TAK Server li legge dall'elenco (groupprefix "cn=tak_", vedi moduli/nucleo-tak/servizi/elenco.py). Il canale si
chiama come il gruppo senza "tak_". I gruppi "tak_ROLE_..." sono di servizio (ruoli), non canali.

Li chiede al login chi lavora con i permessi dell'amministratore (il giro di guardia, ogni cinque minuti) con la
chiave con cui lo stack gestisce il login, e li lascia in un file che la console legge quando prepara il suo stato.
Il servizio web non vede mai la chiave. Se il login non c'e' o non risponde l'elenco resta vuoto, e la pagina
torna a far scrivere i canali a mano: non riuscire a leggerli non ferma niente.

Qui c'e' anche quello che la console ricorda dei campi "canali" che lo chiedono ("ricorda", formato 17 delle
schede): l'ultima risposta andata a buon fine, per riproporla gia' segnata la volta dopo.
"""
import json
import os
import re
import time
import urllib.error
import urllib.request
from typing import Dict, List

from impianto import Impianto, leggi_installati, leggi_json, leggi_segreti, scrivi_json

FILE = ("canali.json",)                  # {"quando": secondi, "canali": [...], "errore": ""}: lo scrive chi lavora
FILE_RICORDATI = ("canali-ricordati.json",)   # {modulo: {azione: {campo: "Canale A, Canale B"}}}
MODULO_DEL_LOGIN = "identita"
SEGRETO = "IDENTITA_TOKEN_GESTIONE"
PREFISSO = "tak_"
PREFISSO_RUOLI = "tak_ROLE_"
RE_CANALE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9 _.-]{0,62}$")     # come lo vuole la console (campo "canali")
MASSIMO = 200                            # oltre, l'elenco non si legge piu' in una pagina: si scrivono a mano
VECCHIO_DOPO_S = 30 * 60                 # un elenco piu' vecchio non si propone: potrebbe non essere piu' vero
ATTESA_S = 6


class NonLetti(Exception):
    pass


def indirizzo_del_login() -> str:
    """Il login come lo raggiunge il server stesso (come fanno il portale e ICARO): senza passare da fuori."""
    return (os.environ.get("TAKIT_LOGIN_QUI") or "http://127.0.0.1:9000").rstrip("/")


def dai_gruppi(nomi: List[str]) -> List[str]:
    """Dai nomi dei gruppi del login ai canali: solo "tak_<canale>", senza i gruppi dei ruoli, senza doppioni."""
    visti: Dict[str, str] = {}
    for n in nomi:
        if not isinstance(n, str) or not n.startswith(PREFISSO) or n.startswith(PREFISSO_RUOLI):
            continue
        canale = n[len(PREFISSO):]
        if RE_CANALE.match(canale) and "  " not in canale:
            visti.setdefault(canale.lower(), canale)
    return sorted(visti.values(), key=str.lower)[:MASSIMO]


def chiedi_al_login(chiave: str, attesa: float = ATTESA_S) -> List[str]:
    """I nomi di tutti i gruppi del login che iniziano con "tak_". NonLetti se il login non risponde come deve."""
    apri = urllib.request.build_opener(urllib.request.ProxyHandler({}))
    nomi: List[str] = []
    for pagina in range(1, 21):
        rq = urllib.request.Request(
            f"{indirizzo_del_login()}/api/v3/core/groups/?include_users=false&search={PREFISSO}&page_size=100&page={pagina}",
            headers={"Authorization": f"Bearer {chiave}", "Accept": "application/json"})
        try:
            with apri.open(rq, timeout=attesa) as r:
                d = json.loads(r.read(4 << 20).decode("utf-8", "replace"))
        except urllib.error.HTTPError as e:
            raise NonLetti(f"il login risponde {e.code}")
        except (urllib.error.URLError, OSError, ValueError) as e:
            raise NonLetti(f"il login non risponde ({type(e).__name__})")
        if not isinstance(d, dict) or not isinstance(d.get("results"), list):
            raise NonLetti("il login ha risposto in un modo che non capisco")
        nomi += [g.get("name") for g in d["results"] if isinstance(g, dict)]
        if not (d.get("pagination") or {}).get("next"):
            break
    return nomi


def aggiorna(imp: Impianto) -> dict:
    """Rilegge i canali dal login e li lascia nel file. Non solleva mai: quello che non va lo scrive in "errore"."""
    voce = {"quando": int(time.time()), "canali": [], "errore": ""}
    try:
        if not (leggi_installati(imp).get(MODULO_DEL_LOGIN) or {}).get("acceso"):
            voce["errore"] = "il login unico non è installato o è spento"
        else:
            chiave = leggi_segreti(imp).get(SEGRETO, "")
            if not chiave:
                voce["errore"] = "manca la chiave con cui lo stack gestisce il login"
            else:
                voce["canali"] = dai_gruppi(chiedi_al_login(chiave))
    except NonLetti as e:
        voce["errore"] = str(e)
    except Exception as e:  # noqa: BLE001 - mai un errore da qui: lo chiama la guardia
        voce["errore"] = f"non riesco a leggere i canali ({type(e).__name__})"
    try:
        scrivi_json(imp.p(*FILE), voce)
    except OSError:
        pass
    return voce


def noti(imp: Impianto, adesso: float = None) -> dict:
    """Per lo stato della console: {"noti": [...], "quando": secondi}. Vuoto se non si sanno o se sono vecchi."""
    d = leggi_json(imp.p(*FILE))
    adesso = time.time() if adesso is None else adesso
    if not isinstance(d, dict) or not isinstance(d.get("canali"), list) or not isinstance(d.get("quando"), int):
        return {"noti": [], "quando": 0}
    if d.get("errore") or not 0 <= adesso - d["quando"] <= VECCHIO_DOPO_S:
        return {"noti": [], "quando": d["quando"]}
    return {"noti": [c for c in d["canali"] if isinstance(c, str) and RE_CANALE.match(c)][:MASSIMO], "quando": d["quando"]}


def ricordati(imp: Impianto) -> dict:
    d = leggi_json(imp.p(*FILE_RICORDATI))
    return d if isinstance(d, dict) else {}


def ricordato(tutti: dict, modulo: str, azione: str, campo: str) -> str:
    v = ((tutti.get(modulo) or {}).get(azione) or {}).get(campo) if isinstance(tutti.get(modulo), dict) else None
    return v if isinstance(v, str) and len(v) <= 700 else ""


def ricorda(imp: Impianto, modulo: str, azione: str, risposte: Dict[str, str]) -> None:
    """Mette da parte le risposte (campo -> canali) di un pulsante andato a buon fine."""
    if not risposte:
        return
    tutti = ricordati(imp)
    del_modulo = tutti.setdefault(modulo, {}) if isinstance(tutti.get(modulo, {}), dict) else {}
    tutti[modulo] = del_modulo
    dell_azione = del_modulo.get(azione) if isinstance(del_modulo.get(azione), dict) else {}
    dell_azione.update(risposte)
    del_modulo[azione] = dell_azione
    scrivi_json(imp.p(*FILE_RICORDATI), tutti)
