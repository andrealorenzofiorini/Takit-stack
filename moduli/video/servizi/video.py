#!/usr/bin/env python3
"""I droni del modulo Video e le impostazioni di MediaMTX. Solo libreria standard di Python.

  video.py scrivi                 scrive le impostazioni di MediaMTX dall'elenco dei droni
  video.py aggiungi NOME          aggiunge un drone, o gli da' una password nuova; stampa la password, che non resta scritta
  video.py rimuovi NOME           toglie un drone (esce con 3 se non c'e')
  video.py stato                  una riga per drone: "NOME si|no" (sta trasmettendo?); esce con 1 se non risponde
  video.py permesso               ICARO tiene chiusi i video a chi non e' entrato? CHIUSO | MANCA | APERTO | SPENTO

Legge TAKIT_DATI e, per "scrivi", TAKIT_DOMINIO e TAKIT_SEGRETI.

L'elenco dei droni (<dati>/video/droni/droni.json) ha per ognuno solo l'impronta SHA-256 della password, che e' a caso e
lunga: chi legge un backup non puo' trasmettere al posto di un drone.
"""
import base64
import hashlib
import json
import os
import re
import secrets
import socket
import string
import sys
import tempfile
import urllib.error
import urllib.request

RE_NOME = re.compile(r"^[a-z0-9][a-z0-9-]{3,38}[a-z0-9]$")
RE_IMPRONTA = re.compile(r"^[A-Za-z0-9+/]{43}=$")
RE_SEGRETO = re.compile(r"^[A-Za-z0-9_-]{20,200}$")
PROVA = "prova"                        # il video di prova: live/prova
UTENTE = 10001                         # l'utente del contenitore (servizi/compose.yaml)
HLS, WEBRTC, MISURE = 19600, 19601, 19602
PORTA_HUB = os.environ.get("TAKIT_PORTA_HUB_ICARO", "19540")
# lo stesso percorso della scheda dell'Hub ("percorsi", voce "permesso"): e' li' che l'ingresso chiede se far passare. C'e' dalla 0.3.6
PERMESSO = "/api/droni/accesso"


class Errore(Exception):
    pass


def cartella(*pezzi: str) -> str:
    return os.path.join(os.environ["TAKIT_DATI"], "video", *pezzi)


def leggi_i_droni() -> dict:
    try:
        with open(cartella("droni", "droni.json"), encoding="utf-8") as f:
            d = json.load(f)
        droni = d["droni"]
        if d["formato"] != 1 or not all(RE_NOME.match(n) and RE_IMPRONTA.match(i) for n, i in droni.items()):
            raise ValueError
        return droni
    except FileNotFoundError:
        return {}
    except (OSError, ValueError, KeyError, TypeError, AttributeError):
        # un elenco rovinato non si prende per vuoto: riscriverlo toglierebbe l'indirizzo a tutti i piloti
        raise Errore("l'elenco dei droni non è leggibile: ripristinarlo da un backup")


def scrivi_il_file(percorso: str, testo: str, permessi: int, utente: int = -1) -> None:
    """Scrive accanto e scambia: chi legge vede il file di prima o quello nuovo, mai uno a meta'."""
    fd, nuovo = tempfile.mkstemp(dir=os.path.dirname(percorso), prefix=".nuovo-")
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            f.write(testo)
        os.chmod(nuovo, permessi)
        if utente >= 0 and os.geteuid() == 0:
            os.chown(nuovo, utente, utente)
        os.replace(nuovo, percorso)
    except BaseException:
        os.unlink(nuovo)
        raise


def impronta(password: str) -> str:
    return base64.b64encode(hashlib.sha256(password.encode()).digest()).decode()


def indirizzi_di(nome: str) -> list:
    try:
        return sorted({x[4][0] for x in socket.getaddrinfo(nome, None, proto=socket.IPPROTO_TCP)})
    except OSError:
        return []


def impostazioni(droni: dict, password_di_prova: str, indirizzi: list) -> str:
    """Le impostazioni di MediaMTX. JSON e' anche YAML: scritto cosi' nessun nome puo' rompere il file."""
    def puo_trasmettere(nome: str, password: str) -> dict:
        return {"user": nome, "pass": password, "ips": [], "permissions": [{"action": "publish", "path": "live/" + nome}]}
    qui = ["127.0.0.1", "::1"]
    # Il video di prova nasce quando qualcuno lo guarda e si ferma poco dopo: un cronometro, per misurare il ritardo.
    # H.264 "baseline", senza B-frame: quello che ogni browser legge, anche in WebRTC.
    prova = ("ffmpeg -hide_banner -loglevel error -re -f lavfi -i testsrc=size=1280x720:rate=25 -c:v libx264 "
             "-preset ultrafast -tune zerolatency -profile:v baseline -pix_fmt yuv420p -g 25 -b:v 1500k -f rtsp "
             f"-rtsp_transport tcp rtsp://{PROVA}:{password_di_prova}@127.0.0.1:8554/live/{PROVA}")
    d = {
        "logLevel": "info",
        "authMethod": "internal",
        "authInternalUsers":
            [puo_trasmettere(n, "sha256:" + droni[n]) for n in sorted(droni)]
            + [puo_trasmettere(PROVA, "sha256:" + impronta(password_di_prova)),
               # guardare: solo l'ingresso, che sta su questo server e ha gia' chiesto a ICARO
               {"user": "any", "pass": "", "ips": qui, "permissions": [{"action": "read", "path": ""}, {"action": "metrics"}]}],
        "api": False, "pprof": False, "playback": False, "srt": False, "moq": False,
        "metrics": True, "metricsAddress": f"127.0.0.1:{MISURE}",
        "rtmp": True, "rtmpAddress": ":1935", "rtmpEncryption": "no",
        "rtsp": True, "rtspAddress": ":8554", "rtspEncryption": "no", "rtspTransports": ["tcp"],
        "hls": True, "hlsAddress": f"127.0.0.1:{HLS}", "hlsVariant": "fmp4", "hlsSegmentDuration": "1s",
        "hlsAllowOrigins": [],
        "webrtc": True, "webrtcAddress": f"127.0.0.1:{WEBRTC}", "webrtcAllowOrigins": [],
        "webrtcLocalUDPAddress": ":8189", "webrtcLocalTCPAddress": ":8189", "webrtcAdditionalHosts": indirizzi,
        "paths": {"live/" + PROVA: {"runOnDemand": prova, "runOnDemandRestart": True, "runOnDemandCloseAfter": "10s"},
                  **{"live/" + n: {} for n in sorted(droni)}},
    }
    return json.dumps(d, indent=2) + "\n"


def scrivi() -> None:
    password = ""
    with open(os.environ["TAKIT_SEGRETI"], encoding="utf-8") as f:
        for riga in f:
            if riga.startswith("VIDEO_PROVA_PASSWORD="):
                password = riga.split("=", 1)[1].strip()
    if not RE_SEGRETO.match(password):
        raise Errore("il segreto VIDEO_PROVA_PASSWORD manca o contiene segni non previsti")
    testo = impostazioni(leggi_i_droni(), password, indirizzi_di("takserver." + os.environ["TAKIT_DOMINIO"]))
    scrivi_il_file(cartella("impostazioni", "mediamtx.yml"), testo, 0o400, UTENTE)


def salva(droni: dict) -> None:
    scrivi_il_file(cartella("droni", "droni.json"), json.dumps({"formato": 1, "droni": droni}, indent=1, sort_keys=True) + "\n", 0o600)
    scrivi()


def nome_valido(nome: str) -> str:
    nome = nome.strip().lower()            # nelle app si scrive a mano: niente differenze tra maiuscole e minuscole
    if not RE_NOME.match(nome):
        raise Errore("il nome del drone può contenere solo lettere senza accento, cifre e trattini, da 5 a 40 caratteri, e non inizia né finisce con un trattino")
    if nome == PROVA:
        raise Errore(f"\"{PROVA}\" è il nome del video di prova: sceglierne un altro")
    return nome


def chiedi(indirizzo: str):
    """(codice, testo) di una pagina di questo server, senza seguire i rinvii; (0, "") se non risponde."""
    class Fermo(urllib.request.HTTPRedirectHandler):
        def redirect_request(self, *_):
            return None
    apri = urllib.request.build_opener(urllib.request.ProxyHandler({}), Fermo).open
    try:
        with apri(indirizzo, timeout=8) as r:
            return r.status, r.read(4 << 20).decode("utf-8", "replace")
    except urllib.error.HTTPError as e:
        return e.code, ""
    except (OSError, ValueError):
        return 0, ""


def permesso() -> str:
    codice, _ = chiedi(f"http://127.0.0.1:{PORTA_HUB}{PERMESSO}?flusso=live/{PROVA}")
    if 200 <= codice < 300:
        return "APERTO"
    if codice in (401, 403) or 300 <= codice < 400:
        return "CHIUSO"
    return "MANCA" if codice in (404, 405) else "SPENTO"


def in_onda(misure: str) -> set:
    return {n for n, stato in re.findall(r'^paths\{name="live/([^"]+)",state="([^"]+)"[^}]*\} 1$', misure, re.M)
            if stato != "notReady"}


def main() -> int:
    comando, resto = (sys.argv[1] if len(sys.argv) > 1 else ""), sys.argv[2:]
    if comando == "scrivi":
        scrivi()
    elif comando == "aggiungi":
        nome, droni = nome_valido(resto[0]), leggi_i_droni()
        password = "".join(secrets.choice(string.ascii_letters + string.digits) for _ in range(24))
        droni[nome] = impronta(password)
        salva(droni)
        print(password)
    elif comando == "rimuovi":
        nome, droni = nome_valido(resto[0]), leggi_i_droni()
        if nome not in droni:
            return 3
        del droni[nome]
        salva(droni)
    elif comando == "stato":
        codice, misure = chiedi(f"http://127.0.0.1:{MISURE}/metrics")
        if codice != 200:
            return 1
        for n in sorted(leggi_i_droni()):
            print(n, "si" if n in in_onda(misure) else "no")
    elif comando == "permesso":
        print(permesso())
    else:
        print(__doc__)
        return 2
    return 0


if __name__ == "__main__":
    try:
        sys.exit(main())
    except Errore as e:
        print(e, file=sys.stderr)
        sys.exit(1)
