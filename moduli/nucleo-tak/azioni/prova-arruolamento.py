#!/usr/bin/env python3
"""Fa al TAK Server, da questo server, le domande di un dispositivo che si arruola con nome e password:

  1. porta dell'arruolamento (8446), con nome e password:  GET /Marti/api/tls/config
     Il TAK Server controlla nome e password dove gli utenti stanno davvero (l'elenco del login, se c'e') e
     risponde con i dati che il certificato deve portare.
  2. stessa porta:  POST /Marti/api/tls/signClient/v2   con una richiesta di certificato fatta qui
     Il TAK Server la firma con l'autorita' intermedia e registra il certificato.
  3. porta dei dispositivi (8443), con il certificato appena firmato:  GET /Marti/api/groups/all
     Il TAK Server dice quali canali da' a quell'utente.
  4. con il certificato dei moduli (amministratore): toglie il certificato di prova dall'elenco del TAK Server.

La chiave del certificato di prova nasce in una cartella provvisoria e viene cancellata alla fine: il
certificato, senza la sua chiave, non serve a nessuno. Non viene revocato: revocare cambia i file
dell'autorita', e per una prova non si toccano.

Le domande e le risposte sono quelle del sorgente pubblico del TAK Server (CertManagerApi.java,
CertManagerService.java, GroupsApi.java, CertManagerAdminApi.java, security-context.xml).

Uso: prova-arruolamento.py NOME_DEL_SERVER AUTORITA CERTIFICATO_DEI_MODULI CHIAVE_DEI_MODULI
Dall'ambiente: U (nome utente), P (la sua password), PS (password della chiave dei moduli).
Scrive il risultato in parole, per la console. Esce con 0 solo se i primi tre passi sono riusciti.
Solo libreria standard di Python; per la chiave e la richiesta usa openssl, che sul server c'e'.
"""
import base64
import http.client
import json
import os
import re
import secrets
import shutil
import socket
import ssl
import subprocess
import sys
import tempfile
import urllib.parse
import xml.etree.ElementTree as ET
from datetime import datetime
from typing import List, Optional, Tuple

PORTA_ARRUOLAMENTO = int(os.environ.get("TAKIT_PORTA_ARRUOLAMENTO", "8446"))
PORTA_DISPOSITIVI = int(os.environ.get("TAKIT_PORTA_DEL_SERVER", "8443"))
ATTESA = float(os.environ.get("TAKIT_ATTESA_PROVA", "40"))
OPENSSL = os.environ.get("TAKIT_OPENSSL", "openssl")
INDIRIZZO = "127.0.0.1"      # il TAK Server e' su questo server: gli si parla da qui, presentandogli il suo nome


def pulito(testo, lungo: int = 90) -> str:
    return "".join(c if c.isprintable() else " " for c in str(testo))[:lungo].strip()


class Collegamento(http.client.HTTPSConnection):
    """Un collegamento cifrato a questo server, presentando al TAK Server il nome con cui lo cercano i dispositivi."""

    def __init__(self, nome: str, porta: int, contesto: ssl.SSLContext):
        super().__init__(INDIRIZZO, porta, timeout=ATTESA, context=contesto)
        self._nome, self._contesto = nome, contesto

    def connect(self):
        grezzo = socket.create_connection((INDIRIZZO, self.port), self.timeout)
        try:
            self.sock = self._contesto.wrap_socket(grezzo, server_hostname=self._nome)
        except Exception:
            grezzo.close()
            raise


class NonRiesce(Exception):
    """Un passo che non riesce, con il motivo gia' in parole."""


def domanda(nome: str, porta: int, contesto: ssl.SSLContext, metodo: str, percorso: str,
            intestazioni: Optional[dict] = None, corpo: Optional[bytes] = None) -> Tuple[int, bytes]:
    """Una domanda e la sua risposta: codice e corpo. I guasti del collegamento diventano NonRiesce."""
    k = Collegamento(nome, porta, contesto)
    try:
        k.request(metodo, percorso, body=corpo, headers=dict({"Host": f"{nome}:{porta}", "Connection": "close"}, **(intestazioni or {})))
        r = k.getresponse()
        return r.status, r.read(2_000_000)
    except ssl.SSLCertVerificationError:
        raise
    except socket.timeout:
        raise NonRiesce(f"non ha risposto entro {int(ATTESA)} secondi")
    except ConnectionRefusedError:
        raise NonRiesce("la porta non si apre: il TAK Server e' spento o sta ripartendo")
    except (OSError, ssl.SSLError, http.client.HTTPException) as e:
        raise NonRiesce("il collegamento non riesce (" + pulito(getattr(e, "reason", None) or e) + ")")
    finally:
        k.close()


def contesto_pubblico() -> ssl.SSLContext:
    """Come un telefono: si fida delle autorita' pubbliche e controlla il nome."""
    c = ssl.create_default_context(cafile=os.environ.get("TAKIT_AUTORITA_PUBBLICHE") or None)
    return c


def contesto_privato(autorita: str, certificato: Optional[str] = None, chiave: Optional[str] = None,
                     password: Optional[str] = None) -> ssl.SSLContext:
    """Si fida dell'autorita' del TAK Server. Come TAK Portal, controlla la firma e non il nome: gli script del
    TAK Server non mettono nel certificato tutto quello che le versioni recenti di Python pretendono."""
    c = ssl.SSLContext(ssl.PROTOCOL_TLS_CLIENT)
    c.check_hostname = False
    c.verify_mode = ssl.CERT_REQUIRED
    c.load_verify_locations(cafile=autorita)
    if certificato:
        c.load_cert_chain(certificato, chiave, password=password)
    return c


def lancia_openssl(*argomenti: str, ingresso: Optional[bytes] = None) -> str:
    try:
        r = subprocess.run([OPENSSL, *argomenti], input=ingresso, capture_output=True, timeout=60)
    except FileNotFoundError:
        raise NonRiesce("su questo server manca openssl")
    except subprocess.TimeoutExpired:
        raise NonRiesce("openssl non ha finito in un minuto")
    if r.returncode != 0:
        raise NonRiesce("openssl non e' riuscito (" + pulito(r.stderr.decode("utf-8", "replace").strip().split("\n")[-1]) + ")")
    return r.stdout.decode("utf-8", "replace")


def in_pem(corpo: str) -> str:
    """Il TAK Server da' i certificati senza le righe di testa e di coda: qui si rimettono."""
    puro = re.sub(r"-----[A-Z ]+-----|\s", "", corpo)
    return "-----BEGIN CERTIFICATE-----\n" + "\n".join(puro[i:i + 64] for i in range(0, len(puro), 64)) + "\n-----END CERTIFICATE-----\n"


def dati_chiesti(xml: bytes) -> List[Tuple[str, str]]:
    """Le voci che il TAK Server vuole nel certificato (di solito O e OU), dalla risposta a /tls/config."""
    voci = []
    for e in ET.fromstring(xml).iter():
        if e.tag.rsplit("}", 1)[-1] == "nameEntry" and e.get("name") and e.get("value") is not None:
            voci.append((e.get("name"), e.get("value")))
    return voci


def soggetto(utente: str, voci: List[Tuple[str, str]]) -> str:
    def protetto(v: str) -> str:
        return v.replace("\\", "\\\\").replace("/", "\\/")
    for nome, valore in voci:
        if not re.match(r"^[A-Za-z]{1,12}$", nome) or not valore or not valore.isprintable():
            raise NonRiesce(f"il TAK Server richiede nel certificato una voce non supportata ({pulito(nome, 20)})")
    return "".join(f"/{nome}={protetto(valore)}" for nome, valore in voci) + f"/CN={protetto(utente)}"


def canali_dalla_risposta(corpo: bytes) -> List[str]:
    dati = json.loads(corpo.decode("utf-8", "replace")).get("data") or []
    nomi = {}
    for g in dati:
        if isinstance(g, dict) and isinstance(g.get("name"), str) and g["name"]:
            nomi[g["name"]] = nomi.get(g["name"], True) and g.get("active") is not False
    return [n + ("" if nomi[n] else " (spento)") for n in sorted(nomi)]


def togli_il_certificato(nome: str, contesto: ssl.SSLContext, utente: str, dispositivo: str) -> str:
    """Toglie dall'elenco del TAK Server il certificato firmato per questa prova. Risponde "" se e' andata bene,
    altrimenti il motivo."""
    try:
        codice, corpo = domanda(nome, PORTA_DISPOSITIVI, contesto, "GET",
                                "/Marti/api/certadmin/cert?username=" + urllib.parse.quote(utente, safe=""),
                                {"Accept": "application/json"})
        if codice != 200:
            return f"alla domanda sui certificati dell'utente il TAK Server ha risposto {codice}"
        miei = [c.get("id") for c in (json.loads(corpo.decode("utf-8", "replace")).get("data") or [])
                if isinstance(c, dict) and c.get("clientUid") == dispositivo and isinstance(c.get("id"), int)]
        if not miei:
            return "nell'elenco dei certificati dell'utente manca quello di prova"
        codice, _ = domanda(nome, PORTA_DISPOSITIVI, contesto, "DELETE",
                            "/Marti/api/certadmin/cert/delete/" + ",".join(str(i) for i in miei))
        return "" if codice == 200 else f"alla richiesta di toglierlo il TAK Server ha risposto {codice}"
    except NonRiesce as e:
        return str(e)
    except (ValueError, ssl.SSLError, OSError) as e:
        return "risposta che non capisco (" + pulito(e) + ")"


def prova(nome: str, autorita: str, utente: str, parola: str, dispositivo: str, cartella: str,
          breve: List[str], passi: List[str], stato: dict) -> bool:
    """I primi tre passi. Scrive in "breve" e in "passi" com'e' andata; True solo se l'utente ha i suoi canali."""
    chi = base64.b64encode(f"{utente}:{parola}".encode("utf-8")).decode("ascii")
    # ---- 1. nome e password, sulla porta dell'arruolamento
    contesto = contesto_pubblico()
    try:
        codice, corpo = domanda(nome, PORTA_ARRUOLAMENTO, contesto, "GET", "/Marti/api/tls/config", {"Authorization": "Basic " + chi})
        passi.append(f"  - Porta dell'arruolamento ({PORTA_ARRUOLAMENTO}): il TAK Server presenta un certificato pubblico valido per {nome}.")
    except ssl.SSLCertVerificationError as e:
        # senza certificato pubblico un telefono non si fida; la prova va avanti lo stesso, fidandosi dell'autorita' del server
        contesto = contesto_privato(autorita)
        try:
            codice, corpo = domanda(nome, PORTA_ARRUOLAMENTO, contesto, "GET", "/Marti/api/tls/config", {"Authorization": "Basic " + chi})
        except ssl.SSLCertVerificationError:
            raise NonRiesce("sulla porta dell'arruolamento il TAK Server presenta un certificato che non e' ne' pubblico ne' della sua autorita'")
        breve.append(f"! Sulla porta dell'arruolamento ({PORTA_ARRUOLAMENTO}) non c'e' un certificato pubblico valido per {nome}: "
                     "con il collegamento rapido un telefono non lo considererebbe affidabile. Premere \"Aggiorna il certificato pubblico dell'arruolamento\".")
        passi.append("  - Perche' il certificato della porta dell'arruolamento non e' valido: " + pulito(getattr(e, "verify_message", "") or e) + ".")
    if codice == 401:
        breve.append(f"ERRORE: il TAK Server non accetta nome e password di \"{utente}\".")
        breve.append("  - la password non e' quella dell'utente, oppure il nome e' scritto diversamente da come lo mostra il portale;")
        breve.append("  - se l'utente e' stato creato o modificato da meno di un minuto, riprovare: l'elenco del login si aggiorna ogni minuto;")
        breve.append("  - se tutto e' corretto, premere \"Controlla l'elenco di utenti e gruppi\" nella pagina del login.")
        return False
    if codice != 200:
        breve.append(f"ERRORE: alla prima domanda, con nome e password di \"{utente}\", il TAK Server ha risposto {codice} invece di 200.")
        return False
    breve.append(f"✔ Il TAK Server accetta nome e password di \"{utente}\".")
    try:
        voci = dati_chiesti(corpo)
    except ET.ParseError:
        raise NonRiesce("il TAK Server ha risposto qualcosa che non capisco alla domanda sui dati del certificato")
    passi.append("  - Dati che il TAK Server vuole nel certificato: " + (", ".join(f"{n}={pulito(v, 40)}" for n, v in voci) or "nessuno") + ".")

    # ---- 2. la richiesta di certificato, firmata dal TAK Server
    chiave, richiesta, certificato = (os.path.join(cartella, x) for x in ("chiave.pem", "richiesta.pem", "certificato.pem"))
    lancia_openssl("req", "-new", "-newkey", "rsa:2048", "-nodes", "-keyout", chiave, "-out", richiesta, "-subj", soggetto(utente, voci))
    os.chmod(chiave, 0o600)
    with open(richiesta, encoding="ascii") as f:
        puro = re.sub(r"-----[A-Z ]+-----|\s", "", f.read())
    codice, corpo = domanda(nome, PORTA_ARRUOLAMENTO, contesto, "POST",
                            f"/Marti/api/tls/signClient/v2?clientUid={dispositivo}&version=3",
                            {"Authorization": "Basic " + chi, "Content-Type": "text/plain; charset=utf-8", "Accept": "application/json"},
                            puro.encode("ascii"))
    if codice != 200:
        breve.append(f"ERRORE: il TAK Server accetta nome e password ma non firma il certificato (risposta {codice}).")
        breve.append("  Di solito vuol dire che nella sua configurazione manca la firma dei certificati (certificateSigning) "
                     "o che l'autorita' intermedia non e' al suo posto.")
        return False
    stato["firmato"] = True          # da qui in poi nel TAK Server c'e' un certificato da togliere
    try:
        risposta = json.loads(corpo.decode("utf-8", "replace"))
        with open(certificato, "w", encoding="ascii") as f:
            f.write(in_pem(risposta["signedCert"]))
            for k in sorted(x for x in risposta if re.match(r"^ca\d+$", x)):
                f.write(in_pem(risposta[k]))
    except (ValueError, KeyError, TypeError):
        raise NonRiesce("il TAK Server ha risposto qualcosa che non capisco alla richiesta di firma")
    try:
        righe = lancia_openssl("x509", "-in", certificato, "-noout", "-issuer", "-enddate", "-nameopt", "RFC2253").split("\n")
        da_chi = next((re.search(r"CN=([^,]+)", r).group(1) for r in righe if r.startswith("issuer=") and "CN=" in r), "?")
        fino = next((r.split("=", 1)[1].strip() for r in righe if r.startswith("notAfter=")), "")
        scade = datetime.strptime(fino, "%b %d %H:%M:%S %Y %Z").strftime("%d/%m/%Y")
        breve.append(f"✔ Il TAK Server firma il certificato: firmato da \"{pulito(da_chi, 60)}\", valido fino al {scade}.")
    except (NonRiesce, ValueError):
        breve.append("✔ Il TAK Server firma il certificato.")

    # ---- 3. con quel certificato, i canali
    try:
        con_il_certificato = contesto_privato(autorita, certificato, chiave)
        codice, corpo = domanda(nome, PORTA_DISPOSITIVI, con_il_certificato, "GET",
                                "/Marti/api/groups/all?useCache=true", {"Accept": "application/json"})
    except (NonRiesce, ssl.SSLError, OSError) as e:
        breve.append(f"ERRORE: il TAK Server firma il certificato ma poi non lo accetta sulla porta {PORTA_DISPOSITIVI}: "
                     + pulito(getattr(e, "reason", None) or e) + ".")
        return False
    if codice in (401, 403):
        breve.append(f"ERRORE: con il certificato appena firmato il TAK Server risponde {codice}: l'utente entra ma non ha alcun diritto.")
        breve.append("  Di solito significa che non e' in alcun gruppo usato dal TAK Server come canale: nel portale, inserirlo in un gruppo.")
        return False
    if codice != 200:
        breve.append(f"ERRORE: alla domanda sui canali il TAK Server ha risposto {codice} invece di 200.")
        return False
    try:
        canali = canali_dalla_risposta(corpo)
    except (ValueError, AttributeError):
        raise NonRiesce("il TAK Server ha dato una risposta non riconosciuta alla domanda sui canali")
    passi.append(f"  - Porta dei dispositivi ({PORTA_DISPOSITIVI}): il TAK Server accetta il certificato appena firmato.")
    if not canali:
        breve.append("! Il TAK Server lo fa entrare ma non gli assegna alcun canale: un dispositivo si collegherebbe senza vedere nessuno.")
        breve.append("  Nel portale, inserire l'utente in un gruppo; dopo un minuto riprovare.")
        return False
    breve.append("✔ Canali assegnati: " + ", ".join(pulito(c, 60) for c in canali) + ".")
    return True


def main() -> int:
    if len(sys.argv) != 5:
        print("ERRORE: prova-arruolamento.py va avviato dalla console.")
        return 2
    nome, autorita, cert_moduli, chiave_moduli = sys.argv[1:]
    utente, parola = os.environ.get("U", ""), os.environ.get("P", "")
    if not utente or not parola:
        print("ERRORE: mancano il nome utente o la password.")
        return 2
    breve: List[str] = []          # le righe di "In breve"
    passi: List[str] = []          # il dettaglio
    stato = {"firmato": False}
    dispositivo = "takit-prova-" + secrets.token_hex(6)
    cartella = tempfile.mkdtemp(prefix="takit-prova-")
    riuscita = False
    try:
        os.chmod(cartella, 0o700)
        try:
            riuscita = prova(nome, autorita, utente, parola, dispositivo, cartella, breve, passi, stato)
        except NonRiesce as e:
            breve.append("ERRORE: " + str(e) + ".")
        # ---- 4. non deve restare nulla: il certificato via dall'elenco del TAK Server, la chiave via dal disco
        if stato["firmato"]:
            try:
                difetto = togli_il_certificato(nome, contesto_privato(autorita, cert_moduli, chiave_moduli, os.environ.get("PS", "")),
                                               utente, dispositivo)
            except (OSError, ssl.SSLError) as e:
                difetto = "impossibile leggere il certificato dei moduli (" + pulito(getattr(e, "reason", None) or e) + ")"
            if difetto:
                breve.append(f"! Il certificato di prova e' rimasto nell'elenco del TAK Server: {difetto}. La sua chiave e' stata "
                             f"eliminata, quindi nessuno puo' usarlo. Nella pagina di amministrazione si riconosce dal dispositivo \"{dispositivo}\".")
            else:
                breve.append("✔ Nessun residuo: il certificato di prova e' stato rimosso dal TAK Server e la sua chiave eliminata.")
    finally:
        shutil.rmtree(cartella, ignore_errors=True)
    print("== In breve")
    print("\n".join(breve))
    if passi:
        print("== I passi, uno per uno")
        print("\n".join(passi))
    return 0 if riuscita else 1


if __name__ == "__main__":
    sys.exit(main())
