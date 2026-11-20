#!/usr/bin/env python3
"""Il TAK Server risponde davvero su una sua porta? Una porta che si apre non basta.

Docker tiene aperte sul server le porte pubblicate di un contenitore acceso anche quando dentro nessuno ascolta: il suo
"proxy" accetta il collegamento e lo chiude subito dopo. Il 20/11/2026 in laboratorio la parte web del TAK Server non
era partita (porte 8443 e 8446: pagina di amministrazione, API per il portale e i pulsanti, arruolamento), e le prove
dello stack, che aprivano soltanto la porta, dicevano che rispondeva.

  risponde.py tcp PORTA                       chi c'e' dietro tiene aperto il collegamento (non lo chiude subito)
  risponde.py tls PORTA [REGISTRO PARTITO]    il TAK Server comincia un collegamento cifrato: presenta il suo
                                              certificato, o rifiuta noi perche' non ne abbiamo uno. Con il registro
                                              della parte web (takserver-api.log) e l'ora in cui il contenitore e'
                                              partito (come la dice Docker), se l'applicazione e' morta partendo lo dice

Esce con 0 se risponde; con 2 se non risponde e il registro dice che la parte web non e' partita (sulla prima riga il
motivo, in breve); con 1 se non risponde e basta (puo' ancora partire). Solo libreria standard di Python.
"""
import datetime
import re
import socket
import ssl
import sys
from typing import Optional

INDIRIZZO = "127.0.0.1"
ATTESA = 8          # secondi per aprire il collegamento e per l'inizio di quello cifrato
SILENZIO = 1.0      # secondi di silenzio che dicono "c'e' qualcuno che aspetta noi"
RE_ORA = re.compile(r"^(\d{4})-(\d{2})-(\d{2})-(\d{2}):(\d{2}):(\d{2})")
# i guasti della partenza che si sanno spiegare: (pezzo del registro, che cosa vuol dire)
NOTI = (
    ("the trustAnchors parameter must be non-empty",
     "il deposito delle autorità della federazione (fed-truststore.jks) è vuoto, e senza autorità la porta 8444 non si "
     "accende. \"Aggiorna l'installazione\" del TAK Server ci mette un segnaposto e lo fa ripartire"),
    ("Keystore was tampered with, or password was incorrect",
     "la password di un deposito dei certificati non è quella scritta nella configurazione"),
    ("Address already in use", "una delle sue porte è già occupata da un altro programma"),
)


def tcp(porta: int) -> bool:
    try:
        s = socket.create_connection((INDIRIZZO, porta), timeout=ATTESA)
    except OSError:
        return False
    try:
        s.settimeout(SILENZIO)
        try:
            return s.recv(1) != b""       # ha parlato per primo: c'e' qualcuno
        except socket.timeout:
            return True                   # aspetta che parliamo noi: c'e' qualcuno
        except OSError:
            return False                  # chiuso subito dall'altra parte: dentro non ascolta nessuno
    finally:
        s.close()


def tls(porta: int) -> bool:
    contesto = ssl.SSLContext(ssl.PROTOCOL_TLS_CLIENT)
    contesto.check_hostname = False
    contesto.verify_mode = ssl.CERT_NONE
    try:
        with socket.create_connection((INDIRIZZO, porta), timeout=ATTESA) as s:
            try:
                with contesto.wrap_socket(s):
                    return True
            except ssl.SSLError as e:
                # un rifiuto del TAK Server (vuole un certificato) arriva come avviso del protocollo: e' acceso. Un
                # collegamento chiuso a meta' (UNEXPECTED_EOF) e' il proxy di Docker senza nessuno dietro
                return "ALERT" in str(e.reason or "").upper()
    except OSError:
        return False


def partenza_fallita(registro: str, partito: str) -> Optional[str]:
    """Il motivo, se nel registro c'e' "APPLICATION FAILED TO START" scritto dopo la partenza del contenitore."""
    try:
        with open(registro, "rb") as f:
            f.seek(0, 2)
            f.seek(max(0, f.tell() - 400_000))
            righe = f.read().decode("utf-8", "replace").splitlines()
    except OSError:
        return None
    dove = max((i for i, r in enumerate(righe) if "APPLICATION FAILED TO START" in r), default=-1)
    if dove < 0:
        return None
    # l'ora della riga con l'ora piu' vicina prima del cartello: deve essere dopo la partenza del contenitore
    ora = None
    for r in reversed(righe[:dove]):
        m = RE_ORA.match(r)
        if m:
            ora = datetime.datetime(*map(int, m.groups()), tzinfo=datetime.timezone.utc)
            break
    try:
        da = datetime.datetime.strptime(partito[:19], "%Y-%m-%dT%H:%M:%S").replace(tzinfo=datetime.timezone.utc)
    except ValueError:
        da = None
    if ora is None or da is None or ora < da - datetime.timedelta(seconds=5):
        return None
    vicino = "\n".join(righe[max(0, dove - 300):dove + 20])
    for pezzo, detto in NOTI:
        if pezzo in vicino:
            return detto
    descrizione = next((r.strip() for r in righe[dove + 1:dove + 12] if r.strip() and not r.startswith("*")
                        and not r.strip().endswith(":")), "")
    return "la parte web non è partita" + (f" ({descrizione[:200]})" if descrizione else "")


def main(argomenti) -> int:
    if len(argomenti) < 2 or argomenti[0] not in ("tcp", "tls") or not argomenti[1].isdigit():
        print("uso: risponde.py tcp|tls PORTA [REGISTRO PARTITO]")
        return 1
    porta = int(argomenti[1])
    if (tcp if argomenti[0] == "tcp" else tls)(porta):
        return 0
    if argomenti[0] == "tls" and len(argomenti) >= 4:
        motivo = partenza_fallita(argomenti[2], argomenti[3])
        if motivo:
            print(motivo)
            return 2
    return 1


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
