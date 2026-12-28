#!/usr/bin/env python3
"""Bussa al server della voce come farebbe un telefono, con la sola libreria di Python.

  risponde    il server comincia un collegamento cifrato e si presenta come Mumble (non entra)
  certificato come "risponde", ma il certificato deve valere per il nome del server ed essere di un'autorita' nota
  chiuso      chi non ha un account non entra: prova un nome inventato, e riesce solo se il server lo rifiuta

Il protocollo: https://mumble-protocol.readthedocs.io e Mumble.proto. Ogni messaggio e' tipo (2 byte), lunghezza
(4 byte) e un messaggio protobuf; qui si leggono e si scrivono solo i campi che servono.
"""
import argparse
import os
import secrets
import socket
import ssl
import struct
import sys
import time

VERSIONE, AUTENTICA, RIFIUTO, ENTRATO = 0, 2, 4, 5
MASSIMO = 8 * 1024 * 1024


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
        return tipo, leggi_campi(dati) if tipo in (VERSIONE, RIFIUTO) else {}

    def aspetta_la_versione(self):
        while True:
            tipo, c = self.ricevi()
            if tipo == VERSIONE:
                return c.get(2, [b""])[-1].decode("utf-8", "replace")

    def entra(self, nome, password):
        """True se il server fa entrare, False se rifiuta."""
        self.manda(AUTENTICA, campo(1, nome) + campo(2, password) + campo(5, True))
        while True:
            tipo, _ = self.ricevi()
            if tipo in (ENTRATO, RIFIUTO):
                return tipo == ENTRATO


def main():
    a = argparse.ArgumentParser()
    a.add_argument("comando", choices=("risponde", "certificato", "chiuso"))
    a.add_argument("--ospite", default="127.0.0.1")
    a.add_argument("--porta", type=int, default=64738)
    a.add_argument("--nome", required=True)
    a = a.parse_args()
    with Mumble(a.ospite, a.porta, a.nome, verifica=a.comando == "certificato") as m:
        if a.comando == "chiuso":
            if m.entra("takit-controllo", secrets.token_urlsafe(12)):
                raise Errore("il server della voce fa entrare anche chi non ha un account")
        else:
            print(m.aspetta_la_versione())
    return 0


if __name__ == "__main__":
    try:
        sys.exit(main())
    except Errore as e:
        print(e, file=sys.stderr)
        sys.exit(1)
