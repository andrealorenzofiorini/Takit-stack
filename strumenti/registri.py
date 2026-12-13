#!/usr/bin/env python3
"""Registri privati di immagini (come ghcr.io): quali versioni di un'immagine ci sono, e com'e' fatta un'immagine.

Serve ai moduli che si aggiornano da un registro invece che dai rilasci di un progetto su GitHub (voce
"versione.novita.registro" della scheda, dal formato 18), ai loro pulsanti e alle loro prove di versione. L'accesso e'
quello di sola lettura che l'amministratore da' al modulo: nome utente e token, tra i segreti del server. Il token non
compare mai in un messaggio, e non segue un rinvio verso un altro indirizzo (il registro manda le immagini da un
indirizzo suo, che non lo riceve).

Le prove guardano un registro finto: TAKIT_REGISTRO_DI_PROVA=http://127.0.0.1:<porta> vale al posto di ogni
registro vero.

Solo libreria standard di Python.
"""
import base64
import hashlib
import json
import os
import re
import urllib.error
import urllib.request
from typing import List, Optional, Tuple

from controlla import RE_IMMAGINE_IN_REGISTRO

RE_VERSIONE = re.compile(r"^(\d{1,4})\.(\d{1,4})\.(\d{1,4})$")
RE_IMPRONTA = re.compile(r"^sha256:[0-9a-f]{64}$")
DI_PROVA = "TAKIT_REGISTRO_DI_PROVA"
# I formati con cui un registro descrive un'etichetta: un indice (un'immagine per ogni tipo di processore) o
# un'immagine sola. Docker annota come impronta di un'immagine scaricata quella di cio' che l'etichetta indica.
INDICI = ("application/vnd.oci.image.index.v1+json", "application/vnd.docker.distribution.manifest.list.v2+json")
MANIFESTI = ("application/vnd.oci.image.manifest.v1+json", "application/vnd.docker.distribution.manifest.v2+json")
MASSIMO = 4_000_000                  # un indice, un manifesto e una configurazione pesano pochi KB


class Errore(Exception):
    """Il registro non si raggiunge: non si sa niente (diverso da "non fa leggere")."""


def parti(registro: str) -> Tuple[str, str]:
    """("ghcr.io", "proprietario/nome") da "ghcr.io/proprietario/nome". Errore se non e' scritto cosi'."""
    m = RE_IMMAGINE_IN_REGISTRO.match(registro or "")
    if not m:
        raise Errore("nome dell'immagine nel registro non valido")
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


def _grezzo(url: str, accesso: str, accetta: str = "") -> Tuple[int, bytes]:
    """(codice, corpo cosi' com'e'). Alza OSError se il registro non si raggiunge. Un rinvio verso un altro indirizzo
    (le immagini il registro le manda da li') si segue senza l'accesso."""
    intestazioni = {"User-Agent": "takit-stack"}
    if accetta:
        intestazioni["Accept"] = accetta
    richiesta = urllib.request.Request(url, headers=intestazioni)
    richiesta.add_unredirected_header("Authorization", accesso)
    try:
        with urllib.request.urlopen(richiesta, timeout=20) as r:
            return r.status, r.read(MASSIMO + 1)
    except urllib.error.HTTPError as e:
        return e.code, b""


def _accesso(url: str, host: str, immagine: str, utente: str, token: str) -> Optional[str]:
    """L'accesso di sola lettura a un'immagine ("Bearer ..."), o None se il registro non lo concede. Alza OSError."""
    chiave = "Basic " + base64.b64encode(f"{utente}:{token}".encode()).decode()
    codice, corpo = _chiedi(f"{url}/token?service={host}&scope=repository:{immagine}:pull", chiave)
    if codice != 200 or not isinstance(corpo, dict) or not isinstance(corpo.get("token"), str):
        return None
    return "Bearer " + corpo["token"]


def etichette(registro: str, utente: str, token: str, base: str = "") -> Optional[List[str]]:
    """Le etichette dell'immagine che questo accesso fa leggere. None se il registro non le fa leggere (lettura non
    data, token scaduto o revocato, immagine che non c'e'). Errore se il registro non si raggiunge."""
    host, immagine = parti(registro)
    url = (base or indirizzo(host)).rstrip("/")
    try:
        accesso = _accesso(url, host, immagine, utente, token)
        if accesso is None:
            return None
        codice, corpo = _chiedi(f"{url}/v2/{immagine}/tags/list?n=1000", accesso)
    except OSError as e:
        raise Errore(f"registro delle immagini non raggiungibile ({motivo(e)})")
    if codice != 200 or not isinstance(corpo, dict):
        return None
    return [t for t in corpo.get("tags") or [] if isinstance(t, str)]


def _documento(url: str, accesso: str, cosa: str, impronta: str = "", accetta: str = "") -> dict:
    """Un documento del registro (indice, manifesto o configurazione) come dizionario. Con l'impronta, controlla che il
    contenuto sia proprio quello. Errore se non arriva o non e' quello."""
    codice, corpo = _grezzo(url, accesso, accetta)
    if codice != 200 or not corpo or len(corpo) > MASSIMO:
        raise Errore(f"il registro non restituisce {cosa} (risposta {codice})")
    if impronta and "sha256:" + hashlib.sha256(corpo).hexdigest() != impronta:
        raise Errore(f"{cosa} non corrisponde alla sua impronta")
    try:
        documento = json.loads(corpo.decode("utf-8"))
    except ValueError:
        raise Errore(f"{cosa} non è leggibile")
    if not isinstance(documento, dict):
        raise Errore(f"{cosa} non è leggibile")
    return documento


def descrizione(registro: str, etichetta: str, utente: str, token: str, architettura: str, base: str = "") -> Optional[dict]:
    """Com'e' fatta un'etichetta di un'immagine del registro, senza scaricare l'immagine (pochi KB).

    {"impronta": quella dell'etichetta, cioe' quella che Docker annota dopo averla scaricata,
     "configurazione": {"etichette", "utente", "avvio", "comando", "cartella", "porte"} dell'immagine per questo tipo di
     processore ("amd64", "arm64")}. Al posto di "configurazione": {"manca": "linux/arm64"} se l'immagine c'e' ma non per
    questo processore, {"assente": True} se l'etichetta non c'e'. None se il registro non fa leggere l'immagine (lettura
    non data, token scaduto o revocato). Errore se il registro non si raggiunge o risponde in un modo che non si capisce."""
    host, immagine = parti(registro)
    url = (base or indirizzo(host)).rstrip("/")
    tutti = ", ".join(INDICI + MANIFESTI)
    try:
        accesso = _accesso(url, host, immagine, utente, token)
        if accesso is None:
            return None
        codice, corpo = _grezzo(f"{url}/v2/{immagine}/manifests/{etichetta}", accesso, tutti)
        if codice in (401, 403):
            return None
        if codice == 404:
            return {"assente": True}
        if codice != 200 or not corpo or len(corpo) > MASSIMO:
            raise Errore(f"il registro risponde {codice} per l'etichetta {etichetta}")
        impronta = "sha256:" + hashlib.sha256(corpo).hexdigest()
        try:
            documento = json.loads(corpo.decode("utf-8"))
        except ValueError:
            raise Errore(f"la descrizione dell'etichetta {etichetta} non è leggibile")
        if not isinstance(documento, dict):
            raise Errore(f"la descrizione dell'etichetta {etichetta} non è leggibile")
        if documento.get("mediaType") in INDICI or isinstance(documento.get("manifests"), list):
            # un'immagine per ogni tipo di processore (e, di solito, qualche voce "unknown" con le attestazioni)
            adatte = [d for d in documento.get("manifests") or [] if isinstance(d, dict)
                      and isinstance(d.get("platform"), dict) and d["platform"].get("os") == "linux"
                      and d["platform"].get("architecture") == architettura]
            if not adatte:
                return {"impronta": impronta, "manca": f"linux/{architettura}"}
            scelta = str(adatte[0].get("digest") or "")
            if not RE_IMPRONTA.match(scelta):
                raise Errore(f"l'indice dell'etichetta {etichetta} non è leggibile")
            manifesto = _documento(f"{url}/v2/{immagine}/manifests/{scelta}", accesso, "il manifesto dell'immagine",
                                   scelta, ", ".join(MANIFESTI))
        else:
            manifesto = documento
        dove = str((manifesto.get("config") or {}).get("digest") or "") if isinstance(manifesto.get("config"), dict) else ""
        if not RE_IMPRONTA.match(dove):
            raise Errore(f"il manifesto dell'etichetta {etichetta} non indica la configurazione")
        config = _documento(f"{url}/v2/{immagine}/blobs/{dove}", accesso, "la configurazione dell'immagine", dove)
    except OSError as e:
        raise Errore(f"registro delle immagini non raggiungibile ({motivo(e)})")
    c = config.get("config") if isinstance(config.get("config"), dict) else {}
    elenco = lambda x: [str(v) for v in x] if isinstance(x, list) else []  # noqa: E731
    return {"impronta": impronta, "configurazione": {
        "etichette": {str(k): str(v) for k, v in (c.get("Labels") or {}).items()} if isinstance(c.get("Labels"), dict) else {},
        "utente": str(c.get("User") or ""), "avvio": elenco(c.get("Entrypoint")), "comando": elenco(c.get("Cmd")),
        "cartella": str(c.get("WorkingDir") or ""),
        "porte": sorted(str(p) for p in c.get("ExposedPorts") or {}) if isinstance(c.get("ExposedPorts"), dict) else []}}


def chiave(versione: str) -> Tuple[int, ...]:
    return tuple(int(x) for x in RE_VERSIONE.match(versione).groups())


def versioni(registro: str, utente: str, token: str, base: str = "") -> Optional[List[str]]:
    """Le versioni (etichette fatte di tre numeri, come 0.3.0) che questo accesso fa leggere, dalla piu' vecchia.
    None e Errore come per etichette()."""
    tutte = etichette(registro, utente, token, base)
    if tutte is None:
        return None
    return sorted({t for t in tutte if RE_VERSIONE.match(t)}, key=chiave)
