#!/usr/bin/env python3
"""Registri privati di immagini (come ghcr.io): quali versioni di un'immagine ci sono.

Serve ai moduli che si aggiornano da un registro invece che dai rilasci di un progetto su GitHub (voce
"versione.novita.registro" della scheda, dal formato 18) e ai loro pulsanti. L'accesso e' quello di sola lettura
che l'amministratore da' al modulo: nome utente e token, tra i segreti del server. Il token non compare mai in un
messaggio, e non segue un rinvio verso un altro indirizzo.

Le prove guardano un registro finto: TAKIT_REGISTRO_DI_PROVA=http://127.0.0.1:<porta> vale al posto di ogni
registro vero.

Solo libreria standard di Python.
"""
import base64
import json
import os
import re
import urllib.error
import urllib.request
from typing import List, Optional, Tuple

from controlla import RE_IMMAGINE_IN_REGISTRO

RE_VERSIONE = re.compile(r"^(\d{1,4})\.(\d{1,4})\.(\d{1,4})$")
DI_PROVA = "TAKIT_REGISTRO_DI_PROVA"


class Errore(Exception):
    """Il registro non si raggiunge: non si sa niente (diverso da "non fa leggere")."""


def parti(registro: str) -> Tuple[str, str]:
    """("ghcr.io", "proprietario/nome") da "ghcr.io/proprietario/nome". Errore se non e' scritto cosi'."""
    m = RE_IMMAGINE_IN_REGISTRO.match(registro or "")
    if not m:
        raise Errore("il nome dell'immagine nel registro non e' scritto bene")
    return m.group("host"), m.group("immagine")


def indirizzo(host: str) -> str:
    finto = os.environ.get(DI_PROVA, "")
    return finto if re.match(r"^http://127\.0\.0\.1:[0-9]{2,5}$", finto) else f"https://{host}"


def motivo(e: Exception) -> str:
    return re.sub(r"[^\w .:/()'-]", "", str(getattr(e, "reason", e)))[:120]


def _chiedi(url: str, accesso: str):
    """(codice, corpo JSON o None). Alza OSError se il registro non si raggiunge."""
    richiesta = urllib.request.Request(url, headers={"User-Agent": "takit-stack"})
    richiesta.add_unredirected_header("Authorization", accesso)
    try:
        with urllib.request.urlopen(richiesta, timeout=20) as r:
            corpo, codice = r.read(2_000_000), r.status
    except urllib.error.HTTPError as e:
        return e.code, None
    try:
        return codice, json.loads(corpo.decode("utf-8"))
    except ValueError:
        return codice, None


def etichette(registro: str, utente: str, token: str, base: str = "") -> Optional[List[str]]:
    """Le etichette dell'immagine che questo accesso fa leggere. None se il registro non le fa leggere (lettura non
    data, token scaduto o revocato, immagine che non c'e'). Errore se il registro non si raggiunge."""
    host, immagine = parti(registro)
    url = (base or indirizzo(host)).rstrip("/")
    chiave = "Basic " + base64.b64encode(f"{utente}:{token}".encode()).decode()
    try:
        codice, corpo = _chiedi(f"{url}/token?service={host}&scope=repository:{immagine}:pull", chiave)
        if codice != 200 or not isinstance(corpo, dict) or not isinstance(corpo.get("token"), str):
            return None
        codice, corpo = _chiedi(f"{url}/v2/{immagine}/tags/list?n=1000", "Bearer " + corpo["token"])
    except OSError as e:
        raise Errore(f"non raggiungo il registro delle immagini ({motivo(e)})")
    if codice != 200 or not isinstance(corpo, dict):
        return None
    return [t for t in corpo.get("tags") or [] if isinstance(t, str)]


def chiave(versione: str) -> Tuple[int, ...]:
    return tuple(int(x) for x in RE_VERSIONE.match(versione).groups())


def versioni(registro: str, utente: str, token: str, base: str = "") -> Optional[List[str]]:
    """Le versioni (etichette fatte di tre numeri, come 0.3.0) che questo accesso fa leggere, dalla piu' vecchia.
    None e Errore come per etichette()."""
    tutte = etichette(registro, utente, token, base)
    if tutte is None:
        return None
    return sorted({t for t in tutte if RE_VERSIONE.match(t)}, key=chiave)
