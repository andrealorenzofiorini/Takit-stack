#!/usr/bin/env python3
"""Un archivio S3 (per esempio Cloudflare R2) per le copie fuori dal server.

Viene dal programma delle copie di Takit-admin, dove e' in uso sul server: stesso autore, stessa licenza.
Solo libreria standard di Python.
"""
import hashlib
import hmac
import http.client
import os
import re
import shutil
import ssl
import time
import urllib.parse
import xml.etree.ElementTree as ET

PREFISSO = "copie/"
VUOTO_SHA256 = hashlib.sha256(b"").hexdigest()


class Errore(Exception):
    """Un problema da dire a chi guarda, in parole semplici."""


def sha256_file(percorso: str) -> str:
    h = hashlib.sha256()
    with open(percorso, "rb") as f:
        for pezzo in iter(lambda: f.read(1024 * 1024), b""):
            h.update(pezzo)
    return h.hexdigest()


def md5_file(percorso: str) -> str:
    h = hashlib.md5()                                   # solo per il confronto con l'ETag dell'archivio
    with open(percorso, "rb") as f:
        for pezzo in iter(lambda: f.read(1024 * 1024), b""):
            h.update(pezzo)
    return h.hexdigest()




def _codifica(testo: str, barra: bool = False) -> str:
    return urllib.parse.quote(testo, safe="-_.~" + ("/" if barra else ""))


def firma_v4(metodo: str, host: str, percorso: str, query: dict, intestazioni: dict, sha_corpo: str,
             chiave_id: str, segreto: str, regione: str, servizio: str, data_ora: str) -> str:
    """Il valore dell'intestazione Authorization. 'intestazioni' sono quelle da firmare, oltre a host;
    'data_ora' e' AAAAMMGGTHHMMSSZ. Provata con gli esempi della documentazione di Amazon S3."""
    tutte = {k.lower(): " ".join(str(v).split()) for k, v in intestazioni.items()}
    tutte["host"] = host
    firmate = ";".join(sorted(tutte))
    richiesta = "\n".join([
        metodo, _codifica(percorso, barra=True),
        "&".join(f"{_codifica(k)}={_codifica(str(v))}" for k, v in sorted(query.items())),
        "".join(f"{k}:{tutte[k]}\n" for k in sorted(tutte)), firmate, sha_corpo])
    giorno = data_ora[:8]
    ambito = f"{giorno}/{regione}/{servizio}/aws4_request"
    da_firmare = "\n".join(["AWS4-HMAC-SHA256", data_ora, ambito,
                            hashlib.sha256(richiesta.encode("utf-8")).hexdigest()])

    def h(chiave: bytes, testo: str) -> bytes:
        return hmac.new(chiave, testo.encode("utf-8"), hashlib.sha256).digest()

    k = h(h(h(h(("AWS4" + segreto).encode("utf-8"), giorno), regione), servizio), "aws4_request")
    firma = hmac.new(k, da_firmare.encode("utf-8"), hashlib.sha256).hexdigest()
    return f"AWS4-HMAC-SHA256 Credential={chiave_id}/{ambito}, SignedHeaders={firmate}, Signature={firma}"


class Archivio:
    """Un contenitore S3 (bucket), con l'indirizzo completo del servizio e il nome nel percorso."""

    def __init__(self, conf: dict):
        u = urllib.parse.urlsplit(conf["indirizzo"])
        self.https = u.scheme == "https"
        self.host = u.netloc
        self.contenitore = conf["contenitore"]
        self.chiave_id = conf["chiave_id"]
        self.segreto = conf["segreto"]
        self.regione = conf.get("regione") or "auto"

    def _chiedi(self, metodo: str, nome: str = "", query: dict = None, corpo=None, lunghezza: int = 0,
                sha_corpo: str = VUOTO_SHA256, tempo: int = 120):
        query = query or {}
        percorso = "/" + self.contenitore + ("/" + nome if nome else "")
        data_ora = time.strftime("%Y%m%dT%H%M%SZ", time.gmtime())
        firmate = {"x-amz-content-sha256": sha_corpo, "x-amz-date": data_ora}
        intestazioni = dict(firmate)
        intestazioni["Authorization"] = firma_v4(metodo, self.host, percorso, query, firmate, sha_corpo,
                                                 self.chiave_id, self.segreto, self.regione, "s3", data_ora)
        if corpo is not None:
            intestazioni["Content-Length"] = str(lunghezza)
        url = _codifica(percorso, barra=True)
        if query:
            url += "?" + "&".join(f"{_codifica(k)}={_codifica(str(v))}" for k, v in sorted(query.items()))
        if self.https:
            c = http.client.HTTPSConnection(self.host, timeout=tempo, context=ssl.create_default_context())
        else:
            c = http.client.HTTPConnection(self.host, timeout=tempo)
        try:
            c.request(metodo, url, body=corpo, headers=intestazioni)
            return c, c.getresponse()
        except (OSError, http.client.HTTPException) as e:
            c.close()
            raise Errore(f"l'archivio {self.host} non risponde ({type(e).__name__}: {str(e)[:120]})")

    @staticmethod
    def _errore(r, cosa: str) -> Errore:
        testo = r.read(4096).decode("utf-8", "replace")
        codice = re.search(r"<Code>([^<]+)</Code>", testo)
        messaggio = re.search(r"<Message>([^<]+)</Message>", testo)
        spiega = {"InvalidAccessKeyId": "l'Access Key ID non e' riconosciuto",
                  "SignatureDoesNotMatch": "il Secret Access Key non e' quello giusto",
                  "AccessDenied": "il token non ha il permesso (serve Object Read & Write su questo bucket)",
                  "NoSuchBucket": "il bucket non esiste: verificare il nome",
                  "NoSuchKey": "il backup non e' piu' presente nell'archivio"}.get(codice.group(1) if codice else "", "")
        return Errore(f"{cosa}: l'archivio risponde {r.status}" + (f" {codice.group(1)}" if codice else "")
                      + (f" - {spiega}" if spiega else (f" ({messaggio.group(1)[:160]})" if messaggio else "")))

    def elenco(self, prefisso: str = PREFISSO):
        """[(nome, byte)] degli oggetti con quel prefisso."""
        trovati, seguito = [], None
        for _ in range(50):
            q = {"list-type": "2", "prefix": prefisso}
            if seguito:
                q["continuation-token"] = seguito
            c, r = self._chiedi("GET", query=q)
            try:
                if r.status != 200:
                    raise self._errore(r, "elenco delle copie")
                radice = ET.fromstring(r.read(4 * 1024 * 1024))
            except ET.ParseError:
                raise Errore("elenco delle copie: risposta dell'archivio non leggibile")
            finally:
                c.close()
            spazio = radice.tag[:radice.tag.index("}") + 1] if radice.tag.startswith("{") else ""
            for o in radice.findall(spazio + "Contents"):
                trovati.append((o.findtext(spazio + "Key") or "", int(o.findtext(spazio + "Size") or 0)))
            if (radice.findtext(spazio + "IsTruncated") or "").lower() != "true":
                break
            seguito = radice.findtext(spazio + "NextContinuationToken")
            if not seguito:
                break
        return trovati

    def manda(self, nome: str, percorso: str) -> None:
        lunghezza, sha, md5 = os.path.getsize(percorso), sha256_file(percorso), md5_file(percorso)
        with open(percorso, "rb") as f:
            c, r = self._chiedi("PUT", nome, corpo=f, lunghezza=lunghezza, sha_corpo=sha, tempo=1800)
            try:
                if r.status not in (200, 201):
                    raise self._errore(r, "invio del backup")
                r.read()
            finally:
                c.close()
        # ricontrollo: l'archivio deve avere un oggetto lungo uguale, e se da' l'impronta MD5 deve essere la stessa
        c, r = self._chiedi("HEAD", nome)
        try:
            if r.status != 200:
                raise Errore(f"dopo l'invio l'archivio non trova il backup (risposta {r.status})")
            if int(r.getheader("Content-Length") or -1) != lunghezza:
                raise Errore("dopo l'invio il backup nell'archivio ha una dimensione diversa da quello inviato")
            etag = (r.getheader("ETag") or "").strip('"').lower()
            if re.fullmatch(r"[0-9a-f]{32}", etag) and etag != md5:
                raise Errore("dopo l'invio il backup nell'archivio non corrisponde a quello inviato")
        finally:
            c.close()

    def scarica(self, nome: str, percorso: str) -> None:
        c, r = self._chiedi("GET", nome, tempo=1800)
        try:
            if r.status != 200:
                raise self._errore(r, "download del backup")
            with open(os.open(percorso, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600), "wb") as f:
                shutil.copyfileobj(r, f, 1024 * 1024)
        finally:
            c.close()

    def cancella(self, nome: str) -> None:
        c, r = self._chiedi("DELETE", nome)
        try:
            if r.status not in (200, 204):
                raise self._errore(r, "eliminazione di un backup vecchio")
            r.read()
        finally:
            c.close()
