#!/usr/bin/env python3
"""Un piccolo client di Mumble, con la sola libreria di Python: quello che serve allo stack e niente voce.

  risponde    il server comincia un collegamento cifrato e si presenta come Mumble (non entra: nessuno lo vede)
  certificato come "risponde", ma il certificato deve valere per il nome del server ed essere di un'autorita' nota
  elenco      entra con la password della voce ed elenca canali e persone
  prepara     da amministratore: permessi della radice e, se non c'e' nessun canale, il primo (--canale)
  aggiungi    da amministratore: crea i canali dati con --canale (una o piu' volte)
  rimuovi     da amministratore: toglie il canale dato con --canale

Il protocollo: https://mumble-protocol.readthedocs.io e Mumble.proto. Ogni messaggio e' tipo (2 byte), lunghezza
(4 byte) e un messaggio protobuf; qui si leggono e si scrivono solo i campi che servono.
Le password arrivano dall'ambiente: VOCE_PASSWORD e VOCE_AMMINISTRATORE_PASSWORD.
"""
import argparse
import os
import socket
import ssl
import struct
import sys
import time

VERSIONE, AUTENTICA, RIFIUTO, ENTRATO, CANALE_TOLTO, CANALE = 0, 2, 4, 5, 6, 7
UTENTE_USCITO, UTENTE, NEGATO, PERMESSI = 8, 9, 12, 13
MASSIMO = 8 * 1024 * 1024
# I permessi di Mumble (ACL.h)
SCRIVE, CANALE_TEMPORANEO, REGISTRARSI = 0x1, 0x400, 0x80000
MOTIVI = {1: "versione non accettata", 2: "nome non accettato", 3: "password sbagliata", 4: "password sbagliata",
          5: "nome già in uso", 6: "server pieno", 7: "manca il certificato del client"}


class Errore(Exception):
    pass


def varint(n):
    fatto = bytearray()
    while n > 0x7F:
        fatto.append(n & 0x7F | 0x80)
        n >>= 7
    fatto.append(n)
    return bytes(fatto)


def campo(numero, valore):
    if isinstance(valore, (bool, int)):
        return varint(numero << 3) + varint(int(valore))
    if isinstance(valore, str):
        valore = valore.encode()
    return varint(numero << 3 | 2) + varint(len(valore)) + valore


def leggi_campi(dati):
    """{numero: [valori]}: numeri interi per i varint, byte per il resto."""
    campi, i = {}, 0

    def intero():
        nonlocal i
        n = spinta = 0
        while True:
            if i >= len(dati) or spinta > 63:
                raise Errore("il server ha mandato un messaggio che non si legge")
            b = dati[i]
            i += 1
            n |= (b & 0x7F) << spinta
            if b < 0x80:
                return n
            spinta += 7

    while i < len(dati):
        chiave = intero()
        tipo = chiave & 7
        if tipo == 0:
            valore = intero()
        else:
            quanti = intero() if tipo == 2 else {1: 8, 5: 4}.get(tipo, len(dati) + 1)
            if quanti > len(dati) - i:
                raise Errore("il server ha mandato un messaggio che non si legge")
            valore, i = dati[i:i + quanti], i + quanti
        campi.setdefault(chiave >> 3, []).append(valore)
    return campi


class Mumble:
    def __init__(self, ospite, porta, nome, attesa=10, verifica=False):
        contesto = ssl.create_default_context(cafile=os.environ.get("TAKIT_PROVA_AUTORITA") or None)
        if not verifica:
            # e' questo stesso server (127.0.0.1): la validita' del certificato la guarda "certificato"
            contesto.check_hostname, contesto.verify_mode = False, ssl.CERT_NONE
        self.fine = time.monotonic() + attesa
        self.resto = b""
        self.canali, self.utenti, self.io = {}, {}, None
        try:
            self.presa = contesto.wrap_socket(socket.create_connection((ospite, porta), attesa), server_hostname=nome)
        except ssl.SSLCertVerificationError as e:
            raise Errore(f"il certificato non è valido per {nome}: {e.verify_message}")
        except OSError as e:
            raise Errore(f"il server della voce non risponde sulla porta {porta} ({e})")
        # 1.5.0, scritta nei due modi (fino alla 1.4 e dalla 1.5)
        self.manda(VERSIONE, campo(1, 1 << 16 | 5 << 8) + campo(2, "takit-stack") + campo(5, 1 << 48 | 5 << 32))

    def __enter__(self):
        return self

    def __exit__(self, *_):
        self.presa.close()

    def manda(self, tipo, dati):
        try:
            self.presa.sendall(struct.pack(">HI", tipo, len(dati)) + dati)
        except OSError as e:
            raise Errore(f"collegamento interrotto ({e})")

    def _byte(self, quanti):
        while len(self.resto) < quanti:
            manca = self.fine - time.monotonic()
            if manca <= 0:
                raise Errore("il server della voce non ha risposto in tempo")
            self.presa.settimeout(manca)
            try:
                pezzo = self.presa.recv(65536)
            except socket.timeout:
                continue
            except OSError as e:
                raise Errore(f"collegamento interrotto ({e})")
            if not pezzo:
                raise Errore("il server della voce ha chiuso il collegamento")
            self.resto += pezzo
        fatto, self.resto = self.resto[:quanti], self.resto[quanti:]
        return fatto

    def ricevi(self):
        tipo, quanti = struct.unpack(">HI", self._byte(6))
        if quanti > MASSIMO:
            raise Errore("il server ha mandato un messaggio troppo lungo")
        dati = self._byte(quanti)
        if tipo not in (VERSIONE, RIFIUTO, ENTRATO, CANALE_TOLTO, CANALE, UTENTE_USCITO, UTENTE, NEGATO, PERMESSI):
            return tipo, {}
        c = leggi_campi(dati)
        if tipo == CANALE:
            voce = self.canali.setdefault(c.get(1, [0])[-1], {"nome": "", "sopra": None})
            if 3 in c:
                voce["nome"] = c[3][-1].decode("utf-8", "replace")
            if 2 in c:
                voce["sopra"] = c[2][-1]
        elif tipo == CANALE_TOLTO:
            self.canali.pop(c.get(1, [0])[-1], None)
        elif tipo == UTENTE:
            voce = self.utenti.setdefault(c.get(1, [0])[-1], {"nome": "", "canale": 0})
            if 3 in c:
                voce["nome"] = c[3][-1].decode("utf-8", "replace")
            if 5 in c:
                voce["canale"] = c[5][-1]
        elif tipo == UTENTE_USCITO:
            self.utenti.pop(c.get(1, [0])[-1], None)
        return tipo, c

    def aspetta_la_versione(self):
        while True:
            tipo, c = self.ricevi()
            if tipo == VERSIONE:
                return c.get(2, [b""])[-1].decode("utf-8", "replace")

    def entra(self, nome, password):
        self.manda(AUTENTICA, campo(1, nome) + campo(2, password) + campo(5, True))
        while True:
            tipo, c = self.ricevi()
            if tipo == RIFIUTO:
                raise Errore("il server della voce non fa entrare: " + MOTIVI.get(c.get(1, [0])[-1], "motivo non indicato"))
            if tipo == ENTRATO:
                self.io = c.get(1, [None])[-1]
                return

    def aspetta(self, fatto, che_cosa, secondi=10):
        self.fine = time.monotonic() + secondi
        while not fatto():
            tipo, c = self.ricevi()
            if tipo == NEGATO:
                perche = "nome non accettato da Mumble" if c.get(5, [0])[-1] == 3 else "permesso negato"
                raise Errore(f"{che_cosa}: {perche}")

    def trova(self, nome):
        return next((k for k, v in self.canali.items() if v["sopra"] == 0 and k and v["nome"].lower() == nome.lower()), None)

    def aggiungi(self, nome):
        self.manda(CANALE, campo(2, 0) + campo(3, nome))
        self.aspetta(lambda: self.trova(nome) is not None, f"canale \"{nome}\" non creato")

    def togli(self, numero, nome):
        self.manda(CANALE_TOLTO, campo(1, numero))
        self.aspetta(lambda: numero not in self.canali, f"canale \"{nome}\" non rimosso")

    def permessi_della_radice(self):
        """Nella radice, e quindi ovunque: gli amministratori possono tutto; nessun altro puo' registrarsi (chi e'
        registrato entra anche senza la password, quindi cambiarla non lo fermerebbe) o creare canali."""
        def regola(gruppo, concede, nega):
            return campo(4, campo(1, True) + campo(2, True) + campo(3, False) + campo(5, gruppo)
                         + campo(6, concede) + campo(7, nega))
        self.manda(PERMESSI, campo(1, 0) + campo(2, True) + regola("all", 0, REGISTRARSI | CANALE_TEMPORANEO)
                   + regola("admin", SCRIVE, 0) + campo(5, False))
        self.manda(PERMESSI, campo(1, 0) + campo(5, True))         # li si richiede, per vedere se li ha presi
        self.fine = time.monotonic() + 10
        while True:
            tipo, c = self.ricevi()
            if tipo == NEGATO:
                raise Errore("permessi della voce non scritti: permesso negato")
            if tipo == PERMESSI:
                for r in map(leggi_campi, c.get(4, [])):
                    if r.get(5, [b""])[-1] == b"all" and r.get(7, [0])[-1] & REGISTRARSI:
                        return
                raise Errore("permessi della voce non scritti")


def main():
    a = argparse.ArgumentParser()
    a.add_argument("comando", choices=("risponde", "certificato", "elenco", "prepara", "aggiungi", "rimuovi"))
    a.add_argument("--ospite", default="127.0.0.1")
    a.add_argument("--porta", type=int, default=64738)
    a.add_argument("--nome", required=True)
    a.add_argument("--canale", action="append", default=[])
    a = a.parse_args()
    with Mumble(a.ospite, a.porta, a.nome, verifica=a.comando == "certificato") as m:
        if a.comando in ("risponde", "certificato"):
            print(m.aspetta_la_versione())
            return 0
        if a.comando == "elenco":
            m.entra("takit-controllo", os.environ.get("VOCE_PASSWORD", ""))
            for numero, c in sorted(m.canali.items()):
                dentro = sorted(u["nome"] for k, u in m.utenti.items() if u["canale"] == numero and k != m.io)
                nome = "(radice, chi non ha scelto un canale)" if numero == 0 else c["nome"]
                print(f"{nome}: " + (", ".join(dentro) if dentro else "nessuno"))
            return 0
        m.entra("SuperUser", os.environ.get("VOCE_AMMINISTRATORE_PASSWORD", ""))
        if a.comando == "prepara":
            m.permessi_della_radice()
            if len(m.canali) > 1:
                return 0
        for i, nome in enumerate(a.canale):
            numero = m.trova(nome)
            if a.comando == "rimuovi":
                if numero is None:
                    raise Errore(f"il canale \"{nome}\" non esiste. Canali presenti: "
                                 + (", ".join(sorted(v["nome"] for k, v in m.canali.items() if k)) or "nessuno"))
                m.togli(numero, m.canali[numero]["nome"])
                print(f"canale \"{nome}\" rimosso")
            elif numero is not None:
                print(f"canale \"{nome}\" già presente")
            else:
                if i:
                    time.sleep(1.1)            # Mumble ignora, senza dirlo, chi manda piu' di un comando al secondo
                m.aggiungi(nome)
                print(f"canale \"{nome}\" creato")
    return 0


if __name__ == "__main__":
    try:
        sys.exit(main())
    except Errore as e:
        print(e, file=sys.stderr)
        sys.exit(1)
