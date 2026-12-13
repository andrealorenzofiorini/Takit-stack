#!/usr/bin/env python3
"""La federazione del TAK Server con altri server TAK, dalla console.

Due server TAK federati si scambiano i dati dei canali scelti (posizioni, chat, oggetti, missioni). Come lo fa il TAK
Server (guida ufficiale, capitolo 12, e sorgente pubblico 5.7):
  - federazione versione 2 sulla porta 9001, con certificato da tutte e due le parti;
  - ognuno si fida delle autorita' dell'altro, in un deposito suo (certs/files/fed-truststore.jks), separato da quello
    dei dispositivi: i telefoni dell'altro server non entrano in questo;
  - uno solo dei due si collega all'altro (il nodo da campo, che da internet non si raggiunge, si collega al centrale);
  - i canali passano solo se sono stati scelti: quelli in cui finisce quello che arriva (in entrata) e quelli il cui
    traffico parte verso l'altro (in uscita). Qui si scelgono per autorita' (voce federateCA), cosi' valgono gia' al
    primo collegamento; per un server gia' collegato si cambiano anche sul suo collegamento;
  - chi si collega controlla che il nome dell'indirizzo sia quello scritto nel certificato dell'altro server.

Tutto passa dall'API del TAK Server (https://127.0.0.1:8443/Marti/api, come la sua pagina di amministrazione), con il
certificato dei moduli (takit-servizi). Solo accendere e spegnere la federazione cambia CoreConfig.xml, a TAK Server
fermo: il TAK Server riscrive quel file da quello che ha in memoria, e un cambiamento fatto a server acceso sparirebbe.

Nel file dell'impianto (voce "federazione") restano: se e' accesa, e per ogni server federato il nome scelto qui, le
sue autorita', i canali, la direzione e, se e' questo server a collegarsi, dove.

Uso (lo lanciano i pulsanti della pagina Federazione; i campi arrivano da standard input, uno per riga):
  federazione.py accendi   --impianto FILE
  federazione.py spegni    --impianto FILE
  federazione.py dati      --impianto FILE    il file da dare all'altro server (TAKIT_CONSEGNA)
  federazione.py aggiungi  --impianto FILE    nome, autorita' (base64 separati da virgole), canali, direzione
  federazione.py collegati --impianto FILE    nome, indirizzo (nome del server, con :porta se non e' 9001)
  federazione.py canali    --impianto FILE    nome, canali, direzione
  federazione.py togli     --impianto FILE    nome
  federazione.py elenco    --impianto FILE
  federazione.py stato     --impianto FILE    il controllo del modulo
"""
import argparse
import base64
import datetime
import hashlib
import http.client
import json
import os
import re
import secrets
import ssl
import subprocess
import sys
import tempfile
import time
import urllib.parse
from typing import Callable, Dict, List, Optional, Tuple
from xml.dom import minidom

QUI = os.path.dirname(os.path.abspath(__file__))
STRUMENTI = os.path.normpath(os.path.join(QUI, "..", "..", "..", "strumenti"))
sys.path.insert(0, STRUMENTI)
import impianto as attrezzi  # noqa: E402

PORTA_FEDERAZIONE = 9001          # federazione versione 2: la porta che il TAK Server usa e che lo stack pubblica
CONTENITORE = os.environ.get("TAKIT_TAK_CONTENITORE", "takit-nucleo-tak-server-1")
PORTA_API = int(os.environ.get("TAKIT_PORTA_DEL_SERVER", "8443"))
# Solo per le prove: dove ascolta la federazione di questo server, e dove sta davvero un server federato
PORTA_LOCALE = int(os.environ.get("TAKIT_PROVA_PORTA_FEDERAZIONE", str(PORTA_FEDERAZIONE)))
INDIRIZZI_DI_PROVA = os.environ.get("TAKIT_PROVA_INDIRIZZI", "")
ATTESA_TAK = int(os.environ.get("TAKIT_ATTESA_RIPARTENZA", "420"))
ATTESA_FEDERAZIONE = int(os.environ.get("TAKIT_ATTESA_FEDERAZIONE", "180"))
ATTESA_COLLEGAMENTO = int(os.environ.get("TAKIT_ATTESA_COLLEGAMENTO", "45"))
PAUSA = float(os.environ.get("TAKIT_PAUSA_FEDERAZIONE", "5"))
OPENSSL = os.environ.get("TAKIT_OPENSSL", "openssl")
DOCKER = os.environ.get("TAKIT_DOCKER", "docker")
FED_TRUSTSTORE = "fed-truststore.jks"
DIREZIONI = {"entrambe": ("INBOUND", "OUTBOUND"), "manda": ("OUTBOUND",), "riceve": ("INBOUND",)}
COME_SI_DICE = {"entrambe": "riceve e invia", "manda": "solo invia", "riceve": "solo riceve"}
PAROLE_DIREZIONE = {
    "entrambe": "entrambe", "entrambi": "entrambe", "tutte e due": "entrambe", "tutti e due": "entrambe",
    "manda e riceve": "entrambe", "riceve e manda": "entrambe",
    "manda": "manda", "solo manda": "manda", "invia": "manda", "solo invia": "manda",
    "riceve": "riceve", "solo riceve": "riceve", "ricevi": "riceve", "solo ricevi": "riceve",
}
RE_IPV4 = re.compile(r"^\d{1,3}(\.\d{1,3}){3}$")


class Errore(Exception):
    pass


class ErroreTak(Errore):
    def __init__(self, codice: int, messaggio: str):
        super().__init__(messaggio)
        self.codice = codice


AVVISI: List[str] = []      # ripetuti alla fine, nella parte "In breve"


def ok(testo: str) -> None:
    print(f"  ✔ {testo}", flush=True)


def nota(testo: str) -> None:
    print(f"  {testo}", flush=True)


def avviso(testo: str) -> None:
    print(f"  ! {testo}", flush=True)
    AVVISI.append(testo)


def passo(testo: str) -> None:
    print(f"\n== {testo}", flush=True)


def maiuscola(testo: str) -> str:
    return testo[:1].upper() + testo[1:]


def in_breve(*righe: str) -> None:
    print("\n== In breve")
    for r in righe:
        if r:
            print(r)
    for a in AVVISI:
        print(f"! {maiuscola(a)}")


# --------------------------------------------------------------------------------------------------------------------
# Certificati

def impronta(der: bytes) -> str:
    """L'impronta SHA-256 come la scrive il TAK Server (RemoteUtil.getCertSHA256Fingerprint): maiuscole e due punti."""
    return ":".join(f"{b:02X}" for b in hashlib.sha256(der).digest())


def corta(fp: str) -> str:
    return fp[:23] + "…"


def openssl(*argomenti: str, attesa: int = 20) -> Tuple[int, str]:
    try:
        p = subprocess.run([OPENSSL, *argomenti], stdin=subprocess.DEVNULL, capture_output=True, timeout=attesa)
    except subprocess.TimeoutExpired:
        return 124, "tempo scaduto"
    except OSError as e:
        raise Errore(f"su questo server manca openssl ({e.strerror})")
    return p.returncode, (p.stdout + p.stderr).decode("utf-8", "replace")


def _nome_comune(testo: str, sezione: str) -> str:
    dentro = False
    for r in testo.splitlines():
        if r.startswith(sezione):
            dentro = True
            continue
        if dentro:
            if not r.startswith((" ", "\t")):
                break
            m = re.match(r"\s*commonName\s*=\s*(.*)$", r)
            if m:
                return m.group(1).strip()
    return ""


class Certificato:
    """Un certificato X.509 letto con openssl: impronta, nome, chi lo firma, scadenza, se e' un'autorita'."""

    def __init__(self, der: bytes):
        self.der = der
        self.impronta = impronta(der)
        with tempfile.TemporaryDirectory() as cartella:
            file = os.path.join(cartella, "c.der")
            with open(file, "wb") as f:
                f.write(der)
            codice, nomi = openssl("x509", "-inform", "DER", "-in", file, "-noout", "-subject", "-issuer", "-enddate",
                                   "-nameopt", "multiline")
            codice2, testo = openssl("x509", "-inform", "DER", "-in", file, "-noout", "-text")
        if codice or codice2:
            raise Errore("uno dei certificati non si legge come certificato X.509")
        self.nome = _nome_comune(nomi, "subject=") or "(senza nome)"
        self.emittente = _nome_comune(nomi, "issuer=") or "(senza nome)"
        m = re.search(r"^notAfter=(.+)$", nomi, re.M)
        try:
            self.scade = int(ssl.cert_time_to_seconds(m.group(1).strip())) if m else 0
        except ValueError:
            self.scade = 0
        self.autorita = bool(re.search(r"X509v3 Basic Constraints:[^\n]*\n\s*CA:TRUE", testo))
        alt = re.search(r"X509v3 Subject Alternative Name:[^\n]*\n\s*([^\n]+)", testo)
        self.nomi_dns = [x.strip()[4:] for x in alt.group(1).split(",") if x.strip().startswith("DNS:")] if alt else []

    def pem(self) -> str:
        b64 = base64.b64encode(self.der).decode()
        return "-----BEGIN CERTIFICATE-----\n" + "\n".join(b64[i:i + 64] for i in range(0, len(b64), 64)) + \
            "\n-----END CERTIFICATE-----\n"

    def data(self) -> str:
        return datetime.datetime.fromtimestamp(self.scade).strftime("%-d/%-m/%Y") if self.scade else "?"

    def scaduto(self) -> bool:
        return bool(self.scade) and self.scade < time.time()

    def per_il_nome(self, ospite: str) -> bool:
        """Il nome con cui ci si collega e' quello del certificato? Come fa Java (HostnameChecker): i nomi DNS se ci
        sono, altrimenti il nome comune."""
        nomi = self.nomi_dns or [self.nome]
        ospite = ospite.lower().rstrip(".")
        for n in nomi:
            n = n.lower().rstrip(".")
            if n == ospite or (n.startswith("*.") and "." in ospite and ospite.split(".", 1)[1] == n[2:]):
                return True
        return False


# L'autorita' segnaposto (dalla alfa.30). Il TAK Server usa il deposito delle autorita' della federazione anche per un
# connettore della sua parte web (8444): se il deposito e' vuoto la parte web non parte (8443, 8446, portale). Il
# 20/11/2026 in laboratorio "Attiva la federazione" aveva tolto l'autorita' di questo stesso server, l'unica: alla
# ripartenza dopo, la parte web non e' partita. Prima di togliere un'autorita' qui si mette sempre il segnaposto: un'autorita'
# fatta su questo server e di cui nessuno ha la chiave (buttata appena fatta), che non fa entrare nessuno. La fa anche
# il modulo del TAK Server (servizi/comune.sh), nello stesso file.
SEGNAPOSTO = "takit-segnaposto-federazione"


def segnaposto(posto) -> "Certificato":
    pem = os.path.join(posto.files, SEGNAPOSTO + ".pem")
    if not os.path.exists(pem):
        with tempfile.TemporaryDirectory() as cartella:
            codice, uscita = openssl("req", "-x509", "-newkey", "ec", "-pkeyopt", "ec_paramgen_curve:prime256v1", "-nodes",
                                     "-keyout", os.path.join(cartella, "chiave.pem"), "-out", pem + ".nuovo", "-days", "7300",
                                     "-subj", f"/O=takit/CN={SEGNAPOSTO}",
                                     "-addext", "basicConstraints=critical,CA:TRUE",
                                     "-addext", "keyUsage=critical,keyCertSign,cRLSign")
        if codice or not os.path.exists(pem + ".nuovo"):
            raise Errore("impossibile creare il segnaposto per il deposito delle autorità della federazione: " + uscita[-200:])
        os.replace(pem + ".nuovo", pem)
        os.chmod(pem, 0o644)
    with open(pem, encoding="utf-8") as f:
        trovati = certificati_da_pem(f.read())
    if not trovati:
        raise Errore(f"il segnaposto della federazione ({pem}) non si legge")
    return trovati[0]


def impronta_del_segnaposto(posto) -> str:
    """L'impronta del segnaposto, se c'e' gia' (per gli elenchi: non e' un'autorita' sconosciuta)."""
    try:
        with open(os.path.join(posto.files, SEGNAPOSTO + ".pem"), encoding="utf-8") as f:
            trovati = certificati_da_pem(f.read())
        return trovati[0].impronta if trovati else ""
    except OSError:
        return ""


def tieni_il_segnaposto(tak, posto) -> str:
    """Prima di togliere autorita' dal deposito della federazione: il segnaposto c'e', cosi' non resta mai vuoto."""
    s = segnaposto(posto)
    if s.impronta not in tak.autorita():
        tak.aggiungi_autorita(s)
        ok("messo nel deposito della federazione il segnaposto: un deposito vuoto non farebbe partire la parte web del "
           "TAK Server, e il segnaposto non fa entrare nessuno")
    return s.impronta


def certificati_da_pem(testo: str) -> List[Certificato]:
    blocchi = re.findall(r"-----BEGIN CERTIFICATE-----(.*?)-----END CERTIFICATE-----", testo, re.S)
    return [Certificato(base64.b64decode("".join(b.split()))) for b in blocchi]


def certificati_dal_campo(valore: str) -> List[Certificato]:
    """Il campo "certificato" della console: base64 (DER) separati da virgole."""
    pezzi = [x for x in valore.strip().split(",") if x]
    if not 1 <= len(pezzi) <= 10:
        raise Errore("servono da uno a dieci certificati")
    try:
        return [Certificato(base64.b64decode(p, validate=True)) for p in pezzi]
    except ValueError:
        raise Errore("uno dei certificati non è leggibile: incollarlo di nuovo, per intero")


def catena_di(ospite: str, porta: int, connetti: str = "") -> Tuple[List[Certificato], str]:
    """I certificati con cui si presenta un server, come li manda, e se non risponde perche'. Non serve fidarsi: si
    guarda soltanto (il TAK Server chiede poi il certificato di chi si collega, e qui non lo si da')."""
    if not connetti:
        for coppia in filter(None, INDIRIZZI_DI_PROVA.split(",")):
            nome, _, dove = coppia.partition("=")
            if nome.strip().lower() == ospite.lower():
                connetti = dove.strip()
    comando = ["s_client", "-connect", connetti or f"{ospite}:{porta}", "-showcerts", "-alpn", "h2"]
    if not RE_IPV4.match(ospite):
        comando += ["-servername", ospite]
    codice, testo = openssl(*comando, attesa=25)
    if codice == 124:
        return [], "non risponde entro 25 secondi"
    try:
        catena = certificati_da_pem(testo)
    except (Errore, ValueError):
        catena = []
    if catena:
        return catena, ""
    basso = testo.lower()
    if "connection refused" in basso or "errno=111" in basso:
        return [], "rifiuta il collegamento (porta chiusa, o nessuno ascolta)"
    if "name or service not known" in basso or "nodename nor servname" in basso or "getaddrinfo" in basso \
            or "no address associated" in basso or "temporary failure in name resolution" in basso:
        return [], "quel nome non esiste (nessun indirizzo nel DNS)"
    if "no route" in basso or "network is unreachable" in basso or "timed out" in basso:
        return [], "non si raggiunge (rete, firewall)"
    return [], "non presenta nessun certificato"


# --------------------------------------------------------------------------------------------------------------------
# L'API del TAK Server

class Tak:
    def __init__(self, files: str, password: str):
        self.contesto = ssl.SSLContext(ssl.PROTOCOL_TLS_CLIENT)
        # come la prova del certificato dei moduli: si chiede la firma giusta, non il nome (si parla con 127.0.0.1)
        self.contesto.check_hostname = False
        self.contesto.verify_mode = ssl.CERT_REQUIRED
        try:
            self.contesto.load_verify_locations(cafile=os.path.join(files, "ca.pem"))
            self.contesto.load_cert_chain(os.path.join(files, "takit-servizi.pem"), os.path.join(files, "takit-servizi.key"),
                                          password=password)
        except (OSError, ssl.SSLError):
            raise Errore("impossibile leggere il certificato con cui lo stack comunica con il TAK Server (takit-servizi): nella "
                         "pagina del TAK Server premere \"Aggiorna l'installazione\"")

    def chiama(self, metodo: str, percorso: str, corpo=None, tipo: str = "application/json", attesa: int = 30):
        intestazioni = {"Accept": "application/json"}
        dati = None
        if corpo is not None:
            dati = corpo if isinstance(corpo, bytes) else json.dumps(corpo).encode()
            intestazioni["Content-Type"] = tipo
        c = http.client.HTTPSConnection("127.0.0.1", PORTA_API, context=self.contesto, timeout=attesa)
        try:
            c.request(metodo, "/Marti/api/" + percorso, body=dati, headers=intestazioni)
            r = c.getresponse()
            testo = r.read(8 << 20)
        except (OSError, ssl.SSLError, http.client.HTTPException) as e:
            raise ErroreTak(0, f"il TAK Server non risponde sulla porta {PORTA_API} ({str(e)[:120]}): è acceso?")
        finally:
            c.close()
        if r.status in (401, 403):
            raise ErroreTak(r.status, f"il TAK Server non accetta il certificato dei moduli (risposta {r.status}): nella "
                                      "pagina del TAK Server premere \"Aggiorna l'installazione\"")
        try:
            d = json.loads(testo.decode("utf-8")) if testo.strip() else None
        except ValueError:
            d = testo.decode("utf-8", "replace")
        if r.status >= 400:
            messaggi = d.get("messages") if isinstance(d, dict) else None
            spiega = "; ".join(str(x) for x in messaggi if x)[:300] if isinstance(messaggi, list) else ""
            raise ErroreTak(r.status, f"il TAK Server risponde {r.status} a {metodo} {percorso.split('?')[0]}"
                                      + (f": {spiega}" if spiega else ""))
        return d.get("data") if isinstance(d, dict) and "data" in d else d

    def elenco(self, percorso: str) -> List[dict]:
        d = self.chiama("GET", percorso)
        return [x for x in d if isinstance(x, dict)] if isinstance(d, list) else []

    def risponde(self) -> bool:
        """Il TAK Server e' acceso e risponde (anche con un rifiuto: quello lo dicono poi le domande vere)."""
        try:
            self.chiama("GET", "version", attesa=15)
            return True
        except ErroreTak as e:
            return e.codice != 0

    # le autorita' di cui la federazione si fida (deposito fed-truststore.jks)
    def autorita(self) -> Dict[str, dict]:
        return {str(x.get("fingerPrint")): x for x in self.elenco("federatecertificates") if x.get("fingerPrint")}

    def aggiungi_autorita(self, cert: Certificato) -> None:
        # il TAK Server legge un certificato solo per ogni file caricato (CertificateFactory.generateCertificate)
        confine = "takit" + secrets.token_hex(12)
        corpo = (f"--{confine}\r\nContent-Disposition: form-data; name=\"file\"; filename=\"autorita.pem\"\r\n"
                 "Content-Type: application/x-x509-ca-cert\r\n\r\n").encode() + cert.pem().encode() + \
            f"\r\n--{confine}--\r\n".encode()
        self.chiama("POST", "federatecertificates", corpo, tipo=f"multipart/form-data; boundary={confine}")

    def togli_autorita(self, fp: str) -> None:
        self.chiama("DELETE", "federatecertificates/" + urllib.parse.quote(fp, safe=":"))

    # i canali per autorita' (voce federateCA): valgono per chi si collega con un certificato da quell'autorita'
    def canali_dell_autorita(self, fp: str) -> Dict[str, set]:
        dentro = {"INBOUND": set(), "OUTBOUND": set()}
        for x in self.elenco("federatecagroups/" + urllib.parse.quote(fp, safe=":")):
            if x.get("direction") in dentro and isinstance(x.get("group"), str):
                dentro[x["direction"]].add(x["group"])
        return dentro

    def metti_canale_all_autorita(self, fp: str, canale: str, direzione: str) -> None:
        self.chiama("POST", "federatecagroups", {"caId": fp, "group": canale, "direction": direzione})

    def togli_canale_all_autorita(self, fp: str, canale: str, direzione: str) -> None:
        q = urllib.parse.urlencode({"group": canale, "direction": direzione})
        self.chiama("DELETE", f"federatecagroups/{urllib.parse.quote(fp, safe=':')}?{q}")

    # i server federati che si sono collegati almeno una volta (voce federate)
    def federati(self) -> List[dict]:
        return self.elenco("federates")

    def canali_del_federato(self, fid: str) -> Dict[str, set]:
        dentro = {"INBOUND": set(), "OUTBOUND": set()}
        for x in self.elenco("federategroups/" + urllib.parse.quote(fid, safe=":")):
            if x.get("direction") in dentro and isinstance(x.get("group"), str):
                dentro[x["direction"]].add(x["group"])
        return dentro

    def metti_canale_al_federato(self, fid: str, canale: str, direzione: str) -> None:
        self.chiama("POST", "federategroups", {"federateId": fid, "group": canale, "direction": direzione})

    def togli_canale_al_federato(self, fid: str, canale: str, direzione: str) -> None:
        q = urllib.parse.urlencode({"group": canale, "direction": direzione})
        self.chiama("DELETE", f"federategroups/{urllib.parse.quote(fid, safe=':')}?{q}")

    def togli_federato(self, fid: str) -> None:
        self.chiama("DELETE", "federatedetails/" + urllib.parse.quote(fid, safe=":"))

    # i collegamenti che partono da questo server
    def uscite(self) -> List[dict]:
        return self.elenco("outgoingconnections")

    def collegati_a(self, nome: str, indirizzo: str, porta: int) -> None:
        # gli stessi valori della pagina di amministrazione del TAK Server (federation/js/controllers.js): versione 2,
        # riprova ogni 30 secondi per sempre, cifrato, nessun collegamento di riserva
        self.chiama("POST", "outgoingconnections", {
            "displayName": nome, "address": indirizzo, "port": porta, "enabled": True, "protocolVersion": 2,
            "reconnectInterval": 30, "maxRetries": 0, "unlimitedRetries": True, "fallback": None, "tls": True})

    def togli_uscita(self, nome: str) -> None:
        self.chiama("DELETE", "outgoingconnections/" + urllib.parse.quote(nome, safe=""))

    def collegamenti_attivi(self) -> List[dict]:
        return self.elenco("activeconnections")

    def canali_noti(self) -> Optional[set]:
        try:
            return {str(x.get("name")) for x in self.elenco("groups/all?useCache=true") if x.get("name")}
        except Errore:
            return None


# --------------------------------------------------------------------------------------------------------------------
# Lo stack

class Posto:
    """Dove stanno le cose su questo server."""

    def __init__(self, imp):
        self.imp = imp
        self.tak = os.path.join(imp.dati, "nucleo-tak", "pacchetto-aperto", "tak")
        self.files = os.path.join(self.tak, "certs", "files")
        self.configurazione = os.path.join(self.tak, "CoreConfig.xml")
        self.nome_server = f"takserver.{imp.dominio}" if imp.dominio else ""
        self.password = attrezzi.leggi_segreti(imp).get("TAK_CERT_PASSWORD", "")

    def deposito(self) -> str:
        """Il deposito del certificato del server: quello con il nome pubblico, oppure quello di prima."""
        for nome in (f"{self.nome_server}.jks", "takserver.jks"):
            if self.nome_server and os.path.isfile(os.path.join(self.files, nome)) and os.path.getsize(os.path.join(self.files, nome)):
                return nome
        return ""

    def mie(self) -> List[Certificato]:
        """Le autorita' di questo server: prima quella che firma il certificato del server, poi le altre."""
        trovate: Dict[str, Certificato] = {}
        for nome in ("ca.pem", "root-ca.pem"):
            try:
                with open(os.path.join(self.files, nome), encoding="utf-8") as f:
                    for c in certificati_da_pem(f.read()):
                        if c.autorita:
                            trovate.setdefault(c.impronta, c)
            except OSError:
                continue
        firma = ""
        try:
            with open(os.path.join(self.files, f"{self.nome_server}.pem"), encoding="utf-8") as f:
                server = certificati_da_pem(f.read())
            firma = server[0].emittente if server else ""
        except (OSError, Errore):
            pass
        return sorted(trovate.values(), key=lambda c: (c.nome != firma, c.nome == c.emittente))

    def api(self) -> Tak:
        if not self.password:
            raise Errore("tra i segreti manca TAK_CERT_PASSWORD: il TAK Server è installato?")
        return Tak(self.files, self.password)


def controlla_il_tak(posto: Posto) -> None:
    if "nucleo-tak" not in attrezzi.leggi_installati(posto.imp):
        raise Errore("il TAK Server non è installato su questo server: prima va installato dalla sua pagina")
    if not posto.nome_server:
        raise Errore("questo server non ha ancora un dominio")
    codice, uscita = docker("inspect", "-f", "{{.State.Running}}", CONTENITORE)
    if codice != 0 or uscita.strip() != "true":
        raise Errore("il TAK Server non è acceso: prima va acceso dalla sua pagina")


def docker(*argomenti: str, attesa: int = 180) -> Tuple[int, str]:
    try:
        p = subprocess.run([DOCKER, *argomenti], stdin=subprocess.DEVNULL, capture_output=True, timeout=attesa)
    except subprocess.TimeoutExpired:
        return 124, "tempo scaduto"
    except OSError as e:
        return 127, str(e)
    return p.returncode, (p.stdout + p.stderr).decode("utf-8", "replace")


def voce(imp) -> dict:
    f = imp.federazione if isinstance(imp.federazione, dict) else {}
    return {"accesa": f.get("accesa") is True, "server": json.loads(json.dumps(f.get("server", [])))}


def scrivi_la_voce(percorso: str, nuova: Optional[dict]) -> None:
    """Scrive la voce "federazione" del file dell'impianto, solo dopo aver controllato che il file nuovo si legge."""
    with open(percorso, encoding="utf-8") as f:
        dati = json.load(f)
    if nuova is None:
        dati.pop("federazione", None)
    else:
        dati["federazione"] = nuova
    prova = f"{percorso}.prova-{os.getpid()}.json"
    attrezzi.scrivi(prova, json.dumps(dati, ensure_ascii=False, indent=2) + "\n", 0o600)
    try:
        attrezzi.leggi_impianto(prova)
    finally:
        attrezzi.togli(prova)
    attrezzi.riscrivi(percorso, json.dumps(dati, ensure_ascii=False, indent=2) + "\n")


def nome_per_il_tak(nome: str) -> str:
    """Il nome di un collegamento in uscita, come lo accetta il TAK Server: lettere, cifre, trattini bassi, 30 al massimo.
    Un nome piu' lungo si accorcia con un pezzo della sua impronta, cosi' due nomi lunghi simili restano diversi."""
    n = nome.replace("-", "_")
    return n if len(n) <= 30 else n[:25] + "_" + hashlib.sha256(nome.encode()).hexdigest()[:4]


def leggi_nome(testo: str) -> str:
    nome = (testo or "").strip().lower()
    if not attrezzi.RE_NOME_FEDERATO.match(nome):
        raise Errore("il nome del server federato va scritto senza spazi, da 5 a 40 caratteri tra lettere senza accento, "
                     "cifre e trattini, senza un trattino all'inizio o alla fine (per esempio nodo-campo)")
    return nome


def leggi_canali(testo: str) -> List[str]:
    canali = [x.strip() for x in (testo or "").split(",") if x.strip()]
    if not 1 <= len(canali) <= 10 or not all(attrezzi.RE_CANALE.match(c) for c in canali):
        raise Errore("indicare da uno a dieci canali separati da una virgola, come appaiono nel TAK Server (per il gruppo "
                     "\"tak_PROVA Squadra\" il canale è \"PROVA Squadra\")")
    if len({c.lower() for c in canali}) != len(canali):
        raise Errore("un canale è scritto due volte")
    return canali


def leggi_direzione(testo: str) -> str:
    d = PAROLE_DIREZIONE.get(" ".join((testo or "").lower().split()))
    if not d:
        raise Errore("alla domanda sulla direzione rispondere entrambe, manda oppure riceve")
    return d


def trova(v: dict, nome: str) -> dict:
    for s in v["server"]:
        if s["nome"] == nome:
            return s
    nomi = ", ".join(s["nome"] for s in v["server"]) or "nessuno"
    raise Errore(f"non c'è un server federato che si chiama \"{nome}\" (quelli aggiunti: {nomi})")


def federati_del_server(s: dict, v: dict, federati: List[dict], uscite: List[dict]) -> List[dict]:
    """I collegamenti registrati dal TAK Server (voce federate) che vengono da questo server federato. Il TAK Server li
    chiama "nome del certificato:nome dell'autorità che lo firma"; si riconoscono dall'autorita' (se nessun altro server
    federato ne ha una con lo stesso nome) o dal collegamento che parte da qui verso di lui."""
    miei = {a["nome"] for a in s["autorita"]}
    altri = {a["nome"] for x in v["server"] if x["nome"] != s["nome"] for a in x["autorita"]}
    propri = miei - altri
    da_qui = {str((u.get("connectionInfoSummary") or {}).get("federateId") or "") for u in uscite
              if u.get("displayName") == nome_per_il_tak(s["nome"])} - {""}
    trovati = []
    for f in federati:
        nome = str(f.get("name") or "")
        if str(f.get("id") or "") in da_qui or (":" in nome and nome.rsplit(":", 1)[1] in propri):
            trovati.append(f)
    return trovati


def uscita_del_server(s: dict, uscite: List[dict]) -> Optional[dict]:
    return next((u for u in uscite if u.get("displayName") == nome_per_il_tak(s["nome"])), None)


def stato_di(uscita: Optional[dict]) -> Tuple[str, str]:
    """(valore, ultimo errore) di un collegamento in uscita."""
    info = (uscita or {}).get("connectionInfoSummary") or {}
    return str(info.get("connectionStatusValue") or ("DISABLED" if uscita and not uscita.get("enabled", True) else "")), \
        str(info.get("lastError") or "")


def perche_non_si_collega(errore: str) -> str:
    """Il motivo, in parole, di un collegamento che non riesce (dall'ultimo errore che il TAK Server ricorda)."""
    e = errore.lower()
    if not e:
        return "il motivo non lo dice ancora"
    if "connection refused" in e:
        return "l'altro server rifiuta il collegamento: la federazione lì è spenta, o la porta è chiusa"
    if "no name matching" in e or "subject alternative" in e or "hostname" in e:
        return "il nome dell'indirizzo non è quello scritto nel certificato dell'altro server"
    if "unknown_ca" in e or "unknown ca" in e or "certificate_unknown" in e or "bad_certificate" in e or "pkix" in e \
            or "unable to find valid certification path" in e:
        return ("i due server non si fidano ancora l'uno dell'altro: l'altro deve aggiungere l'autorità di questo "
                "server, e questo quella dell'altro")
    if "unresolved" in e or "unknownhost" in e or "nodename" in e:
        return "quel nome non esiste nel DNS"
    if "timed out" in e or "timeout" in e or "no route" in e:
        return "l'altro server non si raggiunge (rete, firewall)"
    if "duplicate" in e:
        return "l'altro server è già collegato a questo (il collegamento parte da lì): un solo collegamento è sufficiente"
    return errore[:200]


# --------------------------------------------------------------------------------------------------------------------
# CoreConfig.xml: solo per accendere e spegnere, a TAK Server fermo

def vivi(regola: str, testo: str, da: int = 0, fino: Optional[int] = None) -> list:
    """Le corrispondenze che non stanno dentro un commento."""
    commenti = [m.span() for m in re.finditer(r"<!--.*?-->", testo, re.S)]
    fino = len(testo) if fino is None else fino
    return [m for m in re.finditer(regola, testo, re.S)
            if da <= m.start() < fino and not any(a <= m.start() < b for a, b in commenti)]


def attributo(etichetta: str, nome: str, valore: str) -> str:
    """Mette nome="valore" in un'etichetta XML (cambia quello che c'e' o lo aggiunge in fondo)."""
    if re.search(rf'\s{nome}="[^"]*"', etichetta):
        return re.sub(rf'(\s{nome}=")[^"]*(")', lambda m: m.group(1) + valore + m.group(2), etichetta, count=1)
    fine = len(etichetta) - (2 if etichetta.endswith("/>") else 1)
    return etichetta[:fine].rstrip() + f' {nome}="{valore}"' + etichetta[fine:]


def deposito_nel_tls(etichetta: str, deposito: str) -> str:
    if re.search(r'\skeystoreFile="[^"]*"', etichetta):
        etichetta = re.sub(r'(\skeystoreFile="[^"]*?)[^"/]*(")', lambda m: m.group(1) + deposito + m.group(2), etichetta, count=1)
    else:
        etichetta = attributo(etichetta, "keystoreFile", f"certs/files/{deposito}")
    return attributo(etichetta, "truststoreFile", f"certs/files/{FED_TRUSTSTORE}")


def configurazione_con_federazione(testo: str, accesa: bool, deposito: str, password: str) -> str:
    """Il testo di CoreConfig.xml con la federazione accesa (versione 2 sulla 9001, deposito del server, autorita' nel
    deposito della federazione) o spenta. Cambia solo quei valori; il resto resta com'e'."""
    def sostituisci(regola: str, cambia: Callable[[str], str], da: int = 0, fino: Optional[int] = None) -> bool:
        nonlocal testo
        trovate = vivi(regola, testo, da, fino)
        if not trovate:
            return False
        m = trovate[0]
        testo = testo[:m.start()] + cambia(m.group(0)) + testo[m.end():]
        return True

    federazione = vivi(r"<federation(?=[\s>/])[^>]*>", testo)
    blocco = (f'<federation enableFederation="true">\n'
              f'        <federation-server port="9000" v1enabled="false" v2port="{PORTA_FEDERAZIONE}" v2enabled="true">\n'
              f'            <tls context="TLSv1.2" keymanager="SunX509" keystore="JKS" keystoreFile="certs/files/{deposito}" '
              f'keystorePass="{password}" truststore="JKS" truststoreFile="certs/files/{FED_TRUSTSTORE}" truststorePass="{password}"/>\n'
              f'        </federation-server>\n        <fileFilter/>\n    </federation>')
    if not federazione or federazione[0].group(0).endswith("/>"):
        if not accesa:
            if federazione:
                sostituisci(r"<federation(?=[\s>/])[^>]*>", lambda e: attributo(e, "enableFederation", "false"))
            return testo
        if federazione:
            sostituisci(r"<federation(?=[\s>/])[^>]*/>", lambda e: blocco)
            return testo
        chiusure = vivi(r"</security>", testo)
        if not chiusure:
            raise Errore("nella configurazione del TAK Server mancano sia la voce <federation> sia la voce <security>: nessuna modifica")
        m = chiusure[0]
        return testo[:m.end()] + "\n\n    " + blocco + testo[m.end():]
    sostituisci(r"<federation(?=[\s>/])[^>]*>", lambda e: attributo(e, "enableFederation", "true" if accesa else "false"))
    if not accesa:
        return testo
    inizio = vivi(r"<federation(?=[\s>/])[^>]*>", testo)[0].end()
    fine = testo.find("</federation>", inizio)
    if fine < 0:
        raise Errore("nella configurazione del TAK Server la voce <federation> non si chiude: non la tocco")

    def server(e: str) -> str:
        for n, v in (("v1enabled", "false"), ("v2enabled", "true"), ("v2port", str(PORTA_FEDERAZIONE))):
            e = attributo(e, n, v)
        return e
    if not sostituisci(r"<federation-server\b[^>]*>", server, inizio, fine):
        raise Errore("nella configurazione del TAK Server manca la voce <federation-server>: non la tocco")
    s = vivi(r"<federation-server\b[^>]*>", testo, inizio)[0]
    fine_server = testo.find("</federation-server>", s.end())
    if fine_server < 0 or not sostituisci(r"<tls\b[^>]*>", lambda e: deposito_nel_tls(e, deposito), s.end(), fine_server):
        raise Errore("nella configurazione del TAK Server la voce <federation-server> non ha la sua voce <tls>: non la tocco")
    return testo


def cambia_la_configurazione(posto: Posto, accesa: bool) -> bool:
    """Scrive la federazione accesa o spenta in CoreConfig.xml. Restituisce True se il file e' cambiato."""
    deposito = posto.deposito()
    if accesa and not deposito:
        raise Errore("deposito del certificato del server non trovato (certs/files/" + posto.nome_server + ".jks)")
    with open(posto.configurazione, encoding="utf-8") as f:
        prima = f.read()
    testo = configurazione_con_federazione(prima, accesa, deposito, posto.password)
    if testo == prima:
        return False
    try:
        minidom.parseString(testo.encode("utf-8"))
    except Exception as e:  # noqa: BLE001 - meglio non scrivere niente che un file che il server non legge
        raise Errore(f"la configurazione modificata non sarebbe più un file valido ({e}): non viene scritta")
    attrezzi.riscrivi(posto.configurazione, testo)
    return True


def federazione_nella_configurazione(posto: Posto) -> bool:
    try:
        with open(posto.configurazione, encoding="utf-8") as f:
            testo = f.read()
    except OSError:
        return False
    voci = vivi(r"<federation(?=[\s>/])[^>]*>", testo)
    return bool(voci) and bool(re.search(r'\senableFederation="true"', voci[0].group(0)))


def riparti_con(posto: Posto, accesa: bool, rifai: bool = False) -> bool:
    """Ferma il TAK Server, scrive la federazione, lo riaccende (con "rifai": rifacendo il suo contenitore, per le porte
    nuove). Se non torna a rispondere rimette la configurazione di prima. Restituisce True se e' ripartito."""
    with open(posto.configurazione, encoding="utf-8") as f:
        adesso = f.read()
    if configurazione_con_federazione(adesso, accesa, posto.deposito(), posto.password) == adesso and not rifai:
        ok("la configurazione del TAK Server è già questa: nessuna modifica, nessun riavvio")
        return False
    nota("arresto del TAK Server: i telefoni si scollegano e si ricollegano automaticamente al riavvio (due-cinque minuti)...")
    codice, uscita = docker("stop", "-t", "60", CONTENITORE, attesa=150)
    if codice != 0:
        raise Errore(f"impossibile fermare il TAK Server ({uscita.strip()[-200:]}): nessuna modifica")
    # a server fermo si rilegge: fino all'ultimo il TAK Server puo' aver riscritto il file
    with open(posto.configurazione, encoding="utf-8") as f:
        prima = f.read()
    try:
        if cambia_la_configurazione(posto, accesa):
            ok("federazione " + ("attivata" if accesa else "disattivata") + " nella configurazione del TAK Server")
    finally:
        if rifai:
            nota("ricostruzione del contenitore del TAK Server, come \"Aggiorna l'installazione\" (qualche minuto)...")
            codice = rifai_il_contenitore(posto)
            uscita = "il motore non è riuscito a ricostruirlo (il motivo è indicato qui sopra)"
            if codice != 0 and docker("inspect", "-f", "{{.State.Running}}", CONTENITORE)[1].strip() == "true":
                codice = 0          # acceso: e' un passo dopo l'accensione che non e' riuscito, si guarda se risponde
        else:
            codice, uscita = docker("start", CONTENITORE)
    if codice != 0:
        raise Errore(f"impossibile riavviare il TAK Server ({uscita.strip()[-200:]}): dalla sua pagina, \"Riavvia\"")
    nota("riavvio e attesa della risposta...")
    tak = posto.api()
    if aspetta(tak.risponde, ATTESA_TAK):
        ok("il TAK Server è ripartito e risponde")
        return True
    # non torna: si rimette com'era, e si dice
    avviso("il TAK Server non risponde dopo la modifica: ripristino della configurazione precedente")
    docker("stop", "-t", "60", CONTENITORE, attesa=150)
    attrezzi.riscrivi(posto.configurazione, prima)
    docker("start", CONTENITORE)
    if aspetta(tak.risponde, ATTESA_TAK):
        raise Errore("con la federazione " + ("attivata" if accesa else "disattivata") + " il TAK Server non si avviava: la configurazione precedente è stata ripristinata e ora "
                     "risponde. Preparare un rapporto per l'assistenza (pagina Sistema)")
    raise Errore("il TAK Server non risponde nemmeno con la configurazione precedente: dalla sua pagina, \"Manutenzione\", "
                 "\"Mostra il registro\", e prepara un rapporto per l'assistenza")


def aspetta(prova: Callable[[], bool], secondi: float) -> bool:
    fine = time.monotonic() + secondi
    while True:
        if prova():
            return True
        if time.monotonic() >= fine:
            return False
        time.sleep(PAUSA)


def porta_pubblicata(posto: Posto) -> Optional[bool]:
    """Il contenitore del TAK Server pubblica la porta della federazione sul server? None se non si capisce. Le porte
    pubblicate sono quelle del file dei servizi di quando il contenitore e' stato creato: un riavvio non le cambia."""
    codice, uscita = docker("inspect", "-f", "{{json .HostConfig.PortBindings}}", CONTENITORE)
    if codice != 0:
        return None
    try:
        porte = json.loads(uscita.strip() or "null")
    except ValueError:
        return None
    if not isinstance(porte, dict) or not porte:
        return None
    return f"{PORTA_FEDERAZIONE}/tcp" in porte


def ascolta_dentro(posto: Posto) -> Optional[bool]:
    """Dentro il contenitore qualcuno ascolta sulla porta della federazione? Lo dicono /proc/net/tcp e tcp6, che ci sono
    sempre (le immagini del TAK Server non hanno ss o netstat). None se non si capisce."""
    _, uscita = docker("exec", CONTENITORE, "cat", "/proc/net/tcp", "/proc/net/tcp6", attesa=30)
    righe = [r.split() for r in uscita.split("\n")]
    righe = [c for c in righe if len(c) > 3 and re.fullmatch(r"[0-9A-Fa-f]+:[0-9A-Fa-f]{4}", c[1])]
    if not righe:
        return None
    porta = f"{PORTA_FEDERAZIONE:04X}"
    return any(c[1].upper().endswith(":" + porta) and c[3] == "0A" for c in righe)      # 0A: in ascolto


def errori_della_federazione(posto: Posto, quante: int = 3) -> List[str]:
    """Le ultime righe del registro del TAK Server con un errore della federazione, senza segreti."""
    file = os.path.join(posto.tak, "logs", "takserver-messaging.log")
    try:
        with open(file, "rb") as f:
            f.seek(max(0, os.path.getsize(file) - (2 << 20)))
            righe = f.read().decode("utf-8", "replace").split("\n")
    except OSError:
        return []
    segreti = attrezzi.leggi_segreti(posto.imp)
    trovate = [r.strip() for r in righe if re.search(r"(?i)federat", r)
               and re.search(r"(?i)error|exception|fail|refus|unable|cannot|denied|invalid", r)]
    return [attrezzi.nascondi_segreti(r, segreti)[:220] for r in trovate[-quante:]]


def perche_non_risponde(posto: Posto, perche: str) -> Tuple[str, bool]:
    """Il motivo per cui la federazione non risponde sulla sua porta, il piu' preciso che si riesce a capire dal server; e
    se lo si sistema rifacendo il contenitore del TAK Server."""
    if "rifiuta il collegamento" not in perche and "non risponde" not in perche:
        return perche, False
    if porta_pubblicata(posto) is False:
        return (f"il contenitore del TAK Server non pubblica la porta {PORTA_FEDERAZIONE} (è stato creato prima della "
                "versione dello stack che la pubblica, e un riavvio non basta: va ricostruito)"), True
    dentro = ascolta_dentro(posto)
    if dentro is False:
        righe = errori_della_federazione(posto)
        return (f"la porta {PORTA_FEDERAZIONE} è pubblicata, ma dentro il contenitore il TAK Server non ci ascolta: la sua "
                "federazione non è partita" + (". Nel suo registro: " + " | ".join(righe) if righe else
                                                " (nel suo registro non ci sono errori della federazione: vedere \"Mostra il "
                                                "registro\" del TAK Server)")), False
    if dentro:
        return (f"dentro il contenitore il TAK Server ascolta sulla {PORTA_FEDERAZIONE}, ma dal server non ci si arriva "
                "(il collegamento tra server e contenitore)"), True
    return perche, False


def rifai_il_contenitore(posto: Posto) -> int:
    """Il contenitore del TAK Server rifatto con il file dei servizi di adesso (e le sue porte), come "Aggiorna
    l'installazione": lo fa il motore. Le sue righe si vedono man mano, rientrate."""
    motore = os.environ.get("TAKIT_PROVA_MOTORE") or os.path.join(STRUMENTI, "motore.py")
    segreti = attrezzi.leggi_segreti(posto.imp)
    sys.stdout.flush()
    try:
        p = subprocess.Popen([sys.executable, motore, "modulo", "--fai", "installa", "--modulo", "nucleo-tak", "--impianto",
                              posto.imp.file], stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
    except OSError as e:
        print(f"    ERRORE: impossibile avviare il motore: {e.strerror}", flush=True)
        return 127
    for riga in iter(p.stdout.readline, b""):
        testo = attrezzi.nascondi_segreti(riga.decode("utf-8", "replace"), segreti).rstrip()
        if testo.strip():
            print("    " + testo, flush=True)
    p.stdout.close()
    return p.wait()


def federazione_risponde(posto: Posto) -> Tuple[bool, str, List[Certificato]]:
    """La federazione di questo server risponde sulla sua porta con il certificato del server?"""
    catena, perche = catena_di(posto.nome_server, PORTA_FEDERAZIONE, f"127.0.0.1:{PORTA_LOCALE}")
    if not catena:
        return False, f"sulla porta {PORTA_FEDERAZIONE} {perche}", []
    if not catena[0].per_il_nome(posto.nome_server):
        return False, (f"sulla porta {PORTA_FEDERAZIONE} risponde con il certificato \"{catena[0].nome}\", non con quello "
                       f"del server ({posto.nome_server})"), catena
    return True, "", catena


# --------------------------------------------------------------------------------------------------------------------
# I pulsanti

def accendi(percorso: str, imp) -> int:
    posto = Posto(imp)
    controlla_il_tak(posto)
    for nome, cosa in ((FED_TRUSTSTORE, "il deposito delle autorità della federazione"),):
        if not os.path.isfile(os.path.join(posto.files, nome)):
            raise Errore(f"manca {cosa} (certs/files/{nome}): lo crea lo script ufficiale dell'autorità radice")
    if not posto.deposito():
        raise Errore("deposito del certificato del server non trovato: nella pagina del TAK Server, \"Aggiorna l'installazione\"")
    tak = posto.api()
    tak.chiama("GET", "version")        # prima di toccare: lo stack deve poter parlare con il TAK Server
    passo("Configurazione del TAK Server")
    rifatto = porta_pubblicata(posto) is False
    if rifatto:
        nota(f"il contenitore del TAK Server non pubblica ancora la porta {PORTA_FEDERAZIONE} (è stato creato prima della "
             "versione dello stack che la pubblica): viene ricostruito ora")
    riparti_con(posto, True, rifai=rifatto)
    passo("La federazione sulla porta 9001")
    nota("attesa della risposta della federazione (il TAK Server la avvia dopo una trentina di secondi)...")
    risposta: List = []

    def prova() -> bool:
        risposta[:] = list(federazione_risponde(posto))
        return risposta[0]
    risponde = aspetta(prova, ATTESA_FEDERAZIONE)
    if not risponde:
        motivo, da_rifare = perche_non_risponde(posto, risposta[1] if risposta else "non risponde")
        if da_rifare and not rifatto:
            nota(f"{motivo}: viene rigenerato")
            rifatto = True
            riparti_con(posto, True, rifai=True)
            risponde = aspetta(prova, ATTESA_FEDERAZIONE)
            if not risponde:
                motivo, _ = perche_non_risponde(posto, risposta[1] if risposta else "non risponde")
    if risponde:
        catena = risposta[2]
        firma = catena[1].nome if len(catena) > 1 else "?"
        ok(f"risponde con il certificato del server ({posto.nome_server}), firmato da \"{firma}\"")
    else:
        avviso(f"la federazione non risponde: {motivo}")
    passo("Di chi si fida la federazione")
    mie = {c.impronta: c for c in posto.mie()}
    fp_segnaposto = tieni_il_segnaposto(tak, posto)
    tolte = []
    for fp, x in tak.autorita().items():
        if fp in mie:
            tak.togli_autorita(fp)
            tolte.append(mie[fp].nome)
    if tolte:
        ok("tolte le autorità di questo stesso server (" + ", ".join(tolte) + "): con quelle avrebbe potuto presentarsi come "
           "server federato qualunque dispositivo arruolato qui")
    altre = [x for fp, x in tak.autorita().items()
             if fp != fp_segnaposto and fp not in {a['impronta'] for s in voce(imp)['server'] for a in s['autorita']}]
    if altre:
        avviso(f"la federazione si fida anche di {len(altre)} autorità che lo stack non conosce (aggiunte dalla pagina di "
               "amministrazione del TAK Server): \"Mostra i server federati\" le elenca")
    else:
        ok("si fida solo dei server federati che aggiungerai")
    v = voce(imp)
    v["accesa"] = True
    scrivi_la_voce(percorso, v)
    ok("annotato nell'impianto: la federazione è in uso su questo server")
    if not risponde:
        in_breve("  La federazione è scritta nella configurazione del TAK Server, ma non risponde: gli altri server non "
                 "possono collegarsi. Il motivo è qui sotto; \"Prepara un rapporto per l'assistenza\" (pagina Sistema) se "
                 "la soluzione non è chiara.")
        return 1
    in_breve(f"✔ La federazione è attiva: il TAK Server accetta collegamenti sulla porta {PORTA_FEDERAZIONE} solo dai server "
             "federati aggiunti qui.",
             "  Ora: \"Scarica i dati per la federazione\" e inviare il file all'amministratore dell'altro server; "
             "il file dell'altro server si aggiunge con \"Aggiungi un server federato\".",
             f"  Da internet deve arrivare la porta {PORTA_FEDERAZIONE} (TCP): se il server ha un firewall nel pannello del "
             "fornitore, va aperta lì.")
    return 0


def spegni(percorso: str, imp) -> int:
    posto = Posto(imp)
    controlla_il_tak(posto)
    posto.api().chiama("GET", "version")
    passo("Configurazione del TAK Server")
    riparti_con(posto, False)
    v = voce(imp)
    v["accesa"] = False
    scrivi_la_voce(percorso, v)
    ok("annotato nell'impianto: la federazione non è in uso")
    in_breve("✔ La federazione è disattivata: nessun server federato riceve o invia dati.",
             "  Autorità, canali e collegamenti restano registrati: alla riattivazione ripartono come prima.")
    return 0


def dati(imp) -> int:
    posto = Posto(imp)
    if not posto.nome_server:
        raise Errore("questo server non ha ancora un dominio")
    mie = posto.mie()
    if not mie:
        raise Errore("autorità di questo server non trovate (certs/files/ca.pem): il TAK Server è installato?")
    accesa = attrezzi.federazione_accesa(imp)
    passo("Le autorità di questo server")
    for c in mie:
        ok(f"\"{c.nome}\" (vale fino al {c.data()}), impronta {c.impronta}")
    if accesa:
        passo("La federazione di questo server")
        bene, perche, catena = federazione_risponde(posto)
        if bene and len(catena) > 1 and catena[1].impronta == mie[0].impronta:
            ok(f"sulla porta {PORTA_FEDERAZIONE} si presenta con il certificato del server firmato da \"{mie[0].nome}\"")
        elif bene:
            avviso(f"sulla porta {PORTA_FEDERAZIONE} si presenta con un certificato firmato da \"{catena[1].nome if len(catena) > 1 else '?'}\", "
                   "non dalle autorità di questo file")
        else:
            avviso(perche)
    oggi = datetime.date.today().strftime("%-d/%-m/%Y")
    righe = [f"# Federazione TAK: i dati del server {posto.nome_server} (stack takit, {oggi})", "#"]
    if accesa:
        righe += [f"# Per collegarsi a questo server: indirizzo {posto.nome_server} (proprio questo nome, non il numero IP),",
                  f"# porta {PORTA_FEDERAZIONE}, federazione versione 2 (protocollo 2)."]
    else:
        righe += ["# Su questo server la federazione e' ancora spenta: chi lo amministra la accende dalla pagina Federazione.",
                  f"# Poi ci si collega a {posto.nome_server} (proprio questo nome, non il numero IP), porta {PORTA_FEDERAZIONE},",
                  "# federazione versione 2 (protocollo 2)."]
    righe += ["#", "# Le autorita' di questo server, da aggiungere tra quelle di cui l'altro server si fida (impronte SHA-256):"]
    for i, c in enumerate(mie):
        righe.append(f"#   {c.nome}: {c.impronta}" + ("   (firma il certificato del server)" if i == 0 else ""))
    righe += ["#",
              "# Con lo stack takit: pagina Federazione, \"Aggiungi un server federato\", e si sceglie questo file.",
              "# Con un altro TAK Server: Configuration > Manage Federate Certificate Authorities, si carica questo file:",
              "#   il TAK Server legge il primo certificato, l'autorita' che firma il server, e basta quello.",
              "# Questo file non contiene segreti: si puo' mandare per email.", ""]
    testo = "\n".join(righe) + "".join(c.pem() for c in mie)
    dove = os.environ.get("TAKIT_CONSEGNA", "")
    if not dove:
        raise Errore("questo comando lo lancia la console, che prepara il file da scaricare")
    attrezzi.scrivi(dove, testo, 0o600)
    in_breve(f"✔ Il file con i dati di questo server è pronto da scaricare: indirizzo {posto.nome_server}, porta "
             f"{PORTA_FEDERAZIONE}, autorità \"{mie[0].nome}\" e le altre.",
             "  Va all'amministratore dell'altro server (anche per email: non contiene segreti). Per controllare al "
             f"telefono: l'impronta dell'autorità che firma il server comincia con {mie[0].impronta[:11]}.",
             "" if accesa else "! Su questo server la federazione è ancora spenta: \"Attiva la federazione\".")
    return 0


def serve_accesa(imp) -> None:
    if not attrezzi.federazione_accesa(imp):
        raise Errore("la federazione è disattivata: prima \"Attiva la federazione\"")


def aggiungi(percorso: str, imp, righe: List[str]) -> int:
    nome_scritto, campo, canali_scritti, direzione_scritta = (righe + ["", "", "", ""])[:4]
    nome = leggi_nome(nome_scritto)
    canali, direzione = leggi_canali(canali_scritti), leggi_direzione(direzione_scritta)
    serve_accesa(imp)
    posto = Posto(imp)
    controlla_il_tak(posto)
    v = voce(imp)
    if any(s["nome"] == nome for s in v["server"]):
        raise Errore(f"esiste già un server federato chiamato \"{nome}\": per modificarne i canali c'è \"Modifica i canali di "
                     "un server federato\"; per cambiarne l'autorità, rimuoverlo e aggiungerlo di nuovo")
    if len(v["server"]) >= attrezzi.FEDERATI_MASSIMI:
        raise Errore(f"ci sono già {attrezzi.FEDERATI_MASSIMI} server federati, il massimo")
    passo("Le autorità dell'altro server")
    certificati = certificati_dal_campo(campo)
    mie = {c.impronta for c in posto.mie()}
    usate = {a["impronta"]: s["nome"] for s in v["server"] for a in s["autorita"]}
    autorita: Dict[str, Certificato] = {}
    saltati = []
    for c in certificati:
        if not c.autorita:
            saltati.append(c)
            continue
        if c.impronta in mie:
            raise Errore(f"\"{c.nome}\" è l'autorità di questo stesso server: serve quella dell'altro server (il file fornito "
                         "dal suo amministratore)")
        if c.impronta in usate:
            raise Errore(f"l'autorità \"{c.nome}\" è già del server federato \"{usate[c.impronta]}\"")
        if c.scaduto():
            raise Errore(f"l'autorità \"{c.nome}\" è scaduta il {c.data()}: chiedere all'altro server quella attuale")
        autorita.setdefault(c.impronta, c)
    if not autorita:
        if saltati:
            raise Errore(f"\"{saltati[0].nome}\" è il certificato di un server o di un utente, non di un'autorità: serve il file "
                         "dell'autorità dell'altro server (per un TAK Server, ca.pem; per lo stack, \"Dati di questo server per "
                         "la federazione\")")
        raise Errore("non c'è nessuna autorità tra i certificati")
    for c in saltati:
        nota(f"\"{c.nome}\" non è un'autorità (è il certificato di un server o di un utente): lo salto")
    for c in autorita.values():
        ok(f"\"{c.nome}\", firmata da \"{c.emittente}\", vale fino al {c.data()}: impronta {c.impronta}")
        if c.scade and c.scade - time.time() < 60 * 86400:
            avviso(f"l'autorità \"{c.nome}\" scade fra meno di due mesi ({c.data()}): quando l'altro server la rinnova va "
                   "aggiunta quella nuova")
    tak = posto.api()
    passo("Nel TAK Server")
    presenti = tak.autorita()
    for fp, c in autorita.items():
        if fp in presenti:
            ok(f"\"{c.nome}\": la federazione se ne fidava già")
        else:
            tak.aggiungi_autorita(c)
    presenti = tak.autorita()
    mancanti = [c.nome for fp, c in autorita.items() if fp not in presenti]
    if mancanti:
        raise Errore("il TAK Server non ha accettato le autorità " + ", ".join(mancanti) + ": il motivo è nel suo registro")
    ok("la federazione si fida delle sue autorità (" + ", ".join(c.nome for c in autorita.values()) + ")")
    for fp in autorita:
        for d in DIREZIONI[direzione]:
            for canale in canali:
                tak.metti_canale_all_autorita(fp, canale, d)
    ok(f"canali per chi si collega da quel server: {', '.join(canali)} ({COME_SI_DICE[direzione]})")
    noti = tak.canali_noti()
    if noti:
        for canale in canali:
            if canale not in noti:
                avviso(f"il canale \"{canale}\" non è tra quelli attualmente noti al TAK Server: verificare di averlo scritto "
                       "esattamente così (maiuscole comprese)")
    v["server"].append({"nome": nome, "autorita": [{"impronta": fp, "nome": c.nome[:128]} for fp, c in autorita.items()],
                        "canali": canali, "direzione": direzione})
    scrivi_la_voce(percorso, v)
    ok("annotato nell'impianto")
    in_breve(f"✔ \"{nome}\" è un server federato: il TAK Server si fida della sua autorità \"{next(iter(autorita.values())).nome}\" "
             f"e, quando si collega, gli dà i canali {', '.join(canali)} ({COME_SI_DICE[direzione]}).",
             "  Adesso uno dei due server si collega all'altro: se questo server si raggiunge da internet e l'altro no (un "
             "nodo da campo), si collega lui; altrimenti \"Avvia il collegamento a un server federato\".",
             "  Anche l'altro server deve aggiungere l'autorità di questo e scegliere i suoi canali: finché non lo fa, il "
             "collegamento non riesce.")
    return 0


def collegati(percorso: str, imp, righe: List[str]) -> int:
    nome_scritto, indirizzo_scritto = (righe + ["", ""])[:2]
    nome = leggi_nome(nome_scritto)
    serve_accesa(imp)
    v = voce(imp)
    s = trova(v, nome)
    scritto = (indirizzo_scritto or "").strip().lower()
    if scritto.startswith(("https://", "http://", "ssl://", "tls://")):
        scritto = scritto.split("://", 1)[1].rstrip("/")
    ospite, _, porta_scritta = scritto.partition(":")
    porta = PORTA_FEDERAZIONE
    if porta_scritta:
        if not porta_scritta.isdigit() or not 1 <= int(porta_scritta) <= 65535:
            raise Errore("dopo i due punti va la porta, un numero (di solito 9001)")
        porta = int(porta_scritta)
    if RE_IPV4.match(ospite):
        raise Errore("per collegarsi serve il nome del server, non il numero IP: il TAK Server controlla che sia quello scritto "
                     "nel suo certificato (per un server con lo stack: takserver.<il suo dominio>)")
    if not attrezzi.RE_OSPITE_FEDERATO.match(ospite or "-"):
        raise Errore("l'indirizzo va scritto come nome del server, per esempio takserver.esempio.org (con :porta se non è 9001)")
    posto = Posto(imp)
    if ospite == posto.nome_server:
        raise Errore("questo è l'indirizzo di questo stesso server")
    controlla_il_tak(posto)
    passo(f"Il server {ospite}, porta {porta}")
    catena, perche = catena_di(ospite, porta)
    autorita = {a["impronta"] for a in s["autorita"]}
    if not catena:
        avviso(f"al momento {perche}: il collegamento viene comunque registrato, e il TAK Server riproverà automaticamente ogni 30 secondi")
    else:
        foglia = catena[0]
        if not foglia.per_il_nome(ospite):
            raise Errore(f"il server risponde con il certificato \"{foglia.nome}\": per il collegamento va indicato esattamente quel nome "
                         "(il TAK Server controlla che l'indirizzo e il nome nel certificato coincidano)")
        if foglia.scaduto():
            raise Errore(f"il certificato di quel server è scaduto il {foglia.data()}: va rinnovato là")
        if len(catena) < 2:
            raise Errore("quel server presenta il suo certificato senza l'autorità che lo firma: il TAK Server non riuscirebbe "
                         "a collegarsi")
        if catena[1].impronta not in autorita and not any(c.impronta in autorita for c in catena[1:]):
            raise Errore(f"il server risponde, ma con un certificato firmato da \"{catena[1].nome}\" (impronta "
                         f"{corta(catena[1].impronta)}), che non è l'autorità aggiunta per \"{nome}\": verificare di aver "
                         "usato il file corretto, e che l'indirizzo sia quello del server corretto")
        ok(f"risponde con il certificato \"{foglia.nome}\", firmato da \"{catena[1].nome}\": è l'autorità aggiunta per \"{nome}\"")
    tak = posto.api()
    passo("Il collegamento")
    tak_nome = nome_per_il_tak(nome)
    uscite = tak.uscite()
    for u in uscite:
        if u.get("displayName") == tak_nome:
            if str(u.get("address") or "").lower() == ospite and int(u.get("port") or 0) == porta:
                ok("il collegamento c'era già")
                break
            tak.togli_uscita(tak_nome)
            ok(f"tolto il collegamento di prima (verso {u.get('address')}:{u.get('port')})")
        elif str(u.get("address") or "").lower() == ospite and int(u.get("port") or 0) == porta:
            raise Errore(f"esiste già un collegamento verso {ospite}:{porta} con un altro nome (\"{u.get('displayName')}\"): ne basta uno")
    else:
        tak.collegati_a(tak_nome, ospite, porta)
        ok(f"collegamento registrato: verso {ospite}, porta {porta}, federazione versione 2, nuovo tentativo ogni 30 secondi")
    s["collegamento"] = {"indirizzo": ospite, "porta": porta}
    scrivi_la_voce(percorso, v)
    nota("attesa del primo collegamento...")
    trovato: List = []

    def collegato() -> bool:
        trovato[:] = [uscita_del_server(s, tak.uscite())]
        return stato_di(trovato[0])[0] == "CONNECTED"
    if aspetta(collegato, ATTESA_COLLEGAMENTO):
        in_breve(f"✔ Collegato a \"{nome}\" ({ospite}): passano i canali {', '.join(s['canali'])} ({COME_SI_DICE[s['direzione']]}), "
                 "nei limiti scelti anche dall'altro server.",
                 "  Se il collegamento cade, il TAK Server riprova automaticamente ogni 30 secondi.")
        return 0
    valore, errore = stato_di(trovato[0] if trovato else None)
    in_breve(f"! Il collegamento verso \"{nome}\" è registrato, ma per ora non riesce: {perche_non_si_collega(errore)}.",
             "  Il TAK Server riprova automaticamente ogni 30 secondi: \"Mostra i server federati\" indica l'esito.")
    return 0


def canali(percorso: str, imp, righe: List[str]) -> int:
    nome_scritto, canali_scritti, direzione_scritta = (righe + ["", "", ""])[:3]
    nome = leggi_nome(nome_scritto)
    nuovi, direzione = leggi_canali(canali_scritti), leggi_direzione(direzione_scritta)
    v = voce(imp)
    s = trova(v, nome)
    posto = Posto(imp)
    controlla_il_tak(posto)
    tak = posto.api()
    voluti = {d: (set(nuovi) if d in DIREZIONI[direzione] else set()) for d in ("INBOUND", "OUTBOUND")}
    passo("Per chi si collega da quel server")
    cambiati = 0
    for a in s["autorita"]:
        ci_sono = tak.canali_dell_autorita(a["impronta"])
        for d in ("INBOUND", "OUTBOUND"):
            for c in sorted(voluti[d] - ci_sono[d]):
                tak.metti_canale_all_autorita(a["impronta"], c, d)
                cambiati += 1
            for c in sorted(ci_sono[d] - voluti[d]):
                tak.togli_canale_all_autorita(a["impronta"], c, d)
                cambiati += 1
    ok(f"canali: {', '.join(nuovi)} ({COME_SI_DICE[direzione]})")
    passo("Sui collegamenti già registrati")
    federati = federati_del_server(s, v, tak.federati(), tak.uscite())
    for f in federati:
        fid = str(f.get("id") or "")
        ci_sono = tak.canali_del_federato(fid)
        for d in ("INBOUND", "OUTBOUND"):
            for c in sorted(voluti[d] - ci_sono[d]):
                tak.metti_canale_al_federato(fid, c, d)
            for c in sorted(ci_sono[d] - voluti[d]):
                tak.togli_canale_al_federato(fid, c, d)
        ok(f"\"{f.get('name')}\": canali cambiati anche lì (valgono subito)")
    if not federati:
        ok("da quel server non si è ancora collegato nessuno: i canali valgono dal primo collegamento")
    s["canali"], s["direzione"] = nuovi, direzione
    scrivi_la_voce(percorso, v)
    in_breve(f"✔ \"{nome}\": canali {', '.join(nuovi)} ({COME_SI_DICE[direzione]}).",
             "  Quello che arriva dall'altro server dipende anche dai canali che sceglie lui.")
    return 0


def togli(percorso: str, imp, righe: List[str]) -> int:
    nome = leggi_nome((righe + [""])[0])
    v = voce(imp)
    s = trova(v, nome)
    posto = Posto(imp)
    controlla_il_tak(posto)
    tak = posto.api()
    passo(f"Rimozione di \"{nome}\"")
    uscite = tak.uscite()
    federati = federati_del_server(s, v, tak.federati(), uscite)
    if uscita_del_server(s, uscite):
        tak.togli_uscita(nome_per_il_tak(nome))
        ok("tolto il collegamento verso quel server")
    for f in federati:
        tak.togli_federato(str(f.get("id") or ""))
        ok(f"tolto il collegamento registrato \"{f.get('name')}\"")
    tieni_il_segnaposto(tak, posto)
    presenti = tak.autorita()
    for a in s["autorita"]:
        ci_sono = tak.canali_dell_autorita(a["impronta"])
        for d, gruppi in ci_sono.items():
            for c in sorted(gruppi):
                tak.togli_canale_all_autorita(a["impronta"], c, d)
        if a["impronta"] in presenti:
            tak.togli_autorita(a["impronta"])
        ok(f"la federazione non si fida più di \"{a['nome']}\"")
    v["server"] = [x for x in v["server"] if x["nome"] != nome]
    scrivi_la_voce(percorso, v)
    in_breve(f"✔ \"{nome}\" non è più un server federato: non si collega più, e se ci prova viene respinto.",
             "  Gli utenti collegati da quel server sono stati scollegati. Sull'altro server questo resta registrato: lo rimuove "
             "il suo amministratore.")
    return 0


def elenco(imp) -> int:
    v = voce(imp)
    accesa = attrezzi.federazione_accesa(imp)
    posto = Posto(imp)
    controlla_il_tak(posto)
    tak = posto.api()
    passo("La federazione")
    if accesa:
        bene, perche, _ = federazione_risponde(posto)
        if bene:
            ok(f"attiva: risponde sulla porta {PORTA_FEDERAZIONE} con il certificato di {posto.nome_server}")
        else:
            motivo, da_rifare = perche_non_risponde(posto, perche)
            avviso(f"la federazione non risponde: {motivo}"
                   + (". Rimedio: nella pagina del TAK Server, Manutenzione, \"Aggiorna l'installazione\": ricostruisce il suo "
                      "contenitore con la porta (il TAK Server si riavvia una volta)" if da_rifare else ""))
    else:
        nota("disattivata: i server qui sotto restano registrati, ma non si collegano")
    autorita, uscite, attivi, federati = tak.autorita(), tak.uscite(), tak.collegamenti_attivi(), tak.federati()
    righe = []
    conosciute = set()
    collegati_adesso = 0
    for s in v["server"]:
        passo(f"\"{s['nome']}\"")
        for a in s["autorita"]:
            conosciute.add(a["impronta"])
            if a["impronta"] in autorita:
                ok(f"si fida della sua autorità \"{a['nome']}\"")
            else:
                avviso(f"\"{s['nome']}\": la federazione non si fida più della sua autorità \"{a['nome']}\" (tolta dalla pagina di "
                       "amministrazione del TAK Server?): toglilo e aggiungilo di nuovo")
            ci_sono = tak.canali_dell_autorita(a["impronta"])
            voluti = {d: (set(s["canali"]) if d in DIREZIONI[s["direzione"]] else set()) for d in ("INBOUND", "OUTBOUND")}
            if ci_sono != voluti:
                avviso(f"\"{s['nome']}\": nel TAK Server i canali dell'autorità \"{a['nome']}\" non sono quelli scelti qui "
                       "(modificati dalla pagina di amministrazione?): premere \"Modifica i canali di un server federato\"")
        nota(f"canali: {', '.join(s['canali'])} ({COME_SI_DICE[s['direzione']]})")
        suoi = federati_del_server(s, v, federati, uscite)
        attivi_suoi = [c for c in attivi if any(str(c.get("federateId") or "") == str(f.get("id") or "") for f in suoi)]
        u = uscita_del_server(s, uscite)
        if u:
            valore, errore = stato_di(u)
            dove = f"{u.get('address')}:{u.get('port')}"
            if valore == "CONNECTED":
                ok(f"questo server si collega a lui ({dove}): collegato adesso")
            else:
                nota(f"questo server si collega a lui ({dove}): adesso non collegato, {perche_non_si_collega(errore)}")
        elif attivi_suoi:
            ok("si collega lui a questo server: collegato adesso")
        else:
            nota("si collega lui a questo server: adesso non è collegato")
        if attivi_suoi or (u and stato_di(u)[0] == "CONNECTED"):
            collegati_adesso += 1
            righe.append(f"✔ {s['nome']}: collegato adesso; canali {', '.join(s['canali'])} ({COME_SI_DICE[s['direzione']]}).")
        else:
            righe.append(f"  {s['nome']}: non collegato adesso; canali {', '.join(s['canali'])} ({COME_SI_DICE[s['direzione']]}).")
        nomi_certificati = sorted({str(f.get("name") or "?") for f in suoi})
        if len(nomi_certificati) > 1:
            avviso(f"\"{s['nome']}\": si sono presentati {len(nomi_certificati)} certificati diversi ({', '.join(nomi_certificati)}). "
                   "Dovrebbe essercene uno, quello del suo server (due, dopo un rinnovo): se uno non è riconosciuto, rimuovere il "
                   "server federato e aggiungerlo di nuovo")
    conosciute.add(impronta_del_segnaposto(posto))      # il segnaposto della federazione: lo mette lo stack
    estranee = [x for fp, x in autorita.items() if fp not in conosciute]
    uscite_estranee = [u for u in uscite if u.get("displayName") not in {nome_per_il_tak(s["nome"]) for s in v["server"]}]
    if estranee or uscite_estranee:
        passo("Nel TAK Server ma non scritti qui")
        for x in estranee:
            nota(f"autorità \"{x.get('subjectDN')}\", impronta {corta(str(x.get('fingerPrint')))}")
        for u in uscite_estranee:
            nota(f"collegamento \"{u.get('displayName')}\" verso {u.get('address')}:{u.get('port')}")
        avviso("nel TAK Server ci sono autorità o collegamenti della federazione aggiunti dalla sua pagina di amministrazione: "
               "lo stack non li conosce e non li tocca")
    if not v["server"]:
        righe.append("  Nessun server federato: \"Aggiungi un server federato\".")
    stato = "attiva" if accesa else "disattivata"
    in_breve(f"{'✔' if accesa else ' '} Federazione {stato}: {len(v['server'])} server federati, {collegati_adesso} collegati ora.",
             *righe)
    return 0


def stato(imp) -> int:
    """Il controllo del modulo: la federazione e' scritta nella configurazione e risponde sulla sua porta."""
    if not attrezzi.federazione_accesa(imp):
        print("federazione disattivata")
        return 1
    posto = Posto(imp)
    if not federazione_nella_configurazione(posto):
        print("nella configurazione del TAK Server la federazione è disattivata: premere \"Attiva la federazione\"")
        return 1
    bene, perche, _ = federazione_risponde(posto)
    if not bene:
        motivo, da_rifare = perche_non_risponde(posto, perche)
        print(motivo + ("; rimedio: \"Aggiorna l'installazione\" del TAK Server" if da_rifare else ""))
        return 1
    quanti = len(voce(imp)["server"])
    try:
        attivi = len(posto.api().collegamenti_attivi())
        print(f"federazione attiva: {quanti} server federati, {attivi} collegamenti attivi")
    except Errore:
        print(f"federazione attiva: {quanti} server federati")
    return 0


def main(argomenti=None) -> int:
    ap = argparse.ArgumentParser(description="La federazione del TAK Server con altri server TAK.")
    ap.add_argument("comando", choices=("accendi", "spegni", "dati", "aggiungi", "collegati", "canali", "togli", "elenco", "stato"))
    ap.add_argument("--impianto", required=True)
    a = ap.parse_args(argomenti)
    try:
        imp = attrezzi.leggi_impianto(a.impianto)
    except ValueError as e:
        print(f"ERRORE: {e}")
        return 2
    righe = sys.stdin.read().split("\n") if a.comando in ("aggiungi", "collegati", "canali", "togli") else []
    if a.comando != "stato":
        print("== Federazione", flush=True)
    try:
        if a.comando == "accendi":
            return accendi(a.impianto, imp)
        if a.comando == "spegni":
            return spegni(a.impianto, imp)
        if a.comando == "dati":
            return dati(imp)
        if a.comando == "aggiungi":
            return aggiungi(a.impianto, imp, righe)
        if a.comando == "collegati":
            return collegati(a.impianto, imp, righe)
        if a.comando == "canali":
            return canali(a.impianto, imp, righe)
        if a.comando == "togli":
            return togli(a.impianto, imp, righe)
        if a.comando == "elenco":
            return elenco(imp)
        return stato(imp)
    except Errore as e:
        if a.comando == "stato":
            print(str(e)[:200])
            return 1
        AVVISI.clear()
        print(f"\n== In breve\nERRORE: {maiuscola(str(e))}.")
        return 1


if __name__ == "__main__":
    sys.exit(main())
