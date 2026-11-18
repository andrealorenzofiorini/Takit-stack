#!/usr/bin/env python3
"""Fa al TAK Server, da questo server, una domanda con il certificato dei moduli: dice se lo accetta e in
quanto tempo. La usa servizi/per-i-servizi.sh dopo aver registrato il certificato.

Serve a due cose. La prima: sapere qui, nella pagina del TAK Server, se un altro modulo dello stack potra'
entrarci, senza aspettare di scoprirlo dal modulo. La seconda: la prima risposta del TAK Server dopo un
riavvio puo' farsi aspettare; la si aspetta qui, con pazienza, invece di farla aspettare al primo modulo.

Uso: prova-servizi.py CERTIFICATO CHIAVE AUTORITA PORTA SECONDI     (la password della chiave in P)
Risponde con una riga:
  PRONTO <secondi> <versione>     il TAK Server ha risposto
  RIFIUTATO <codice> <secondi>    ha risposto di no (401, 403)
  MUTO <secondi>                  il collegamento cifrato c'e', ma la risposta non e' arrivata in tempo
  CHIUSO <motivo>                 il collegamento non si apre o la cifratura non riesce
Come fa TAK Portal, si controlla che il certificato del server sia firmato dalle autorita' date, non il nome.

Per chi cerca un guasto (il rapporto per l'assistenza), due cose in piu', dall'ambiente:
  TAKIT_PROVA_NOME=<nome>    presenta al server quel nome, come fa un programma che lo chiama per nome
  TAKIT_PROVA_COME_NODE=1    fa la domanda con le intestazioni che usa il portale (collegamento tenuto aperto)
Solo libreria standard di Python.
"""
import os
import socket
import ssl
import sys
import time


def pulito(testo: str) -> str:
    return "".join(c if c.isalnum() or c in " ._:()/-" else " " for c in str(testo))[:80].strip()


def main() -> int:
    if len(sys.argv) != 6:
        print("CHIUSO uso sbagliato")
        return 2
    certificato, chiave, autorita, porta, secondi = sys.argv[1:]
    attesa, inizio = float(secondi), time.monotonic()

    def passati() -> int:
        return int(round(time.monotonic() - inizio))

    try:
        # Un contesto semplice, non quello "predefinito": dalle versioni recenti di Python quello pretende dai
        # certificati piu' di quanto gli script del TAK Server ci mettano. Qui si chiede solo la firma giusta.
        contesto = ssl.SSLContext(ssl.PROTOCOL_TLS_CLIENT)
        contesto.check_hostname = False
        contesto.verify_mode = ssl.CERT_REQUIRED
        contesto.load_verify_locations(cafile=autorita)
        contesto.load_cert_chain(certificato, chiave, password=os.environ.get("P", ""))
    except (OSError, ssl.SSLError) as e:
        print("CHIUSO non leggo il certificato dei moduli (" + pulito(getattr(e, "reason", None) or e) + ")")
        return 1
    try:
        grezzo = socket.create_connection(("127.0.0.1", int(porta)), timeout=min(attesa, 10))
    except OSError as e:
        print("CHIUSO la porta non si apre (" + pulito(e.strerror or e) + ")")
        return 1
    try:
        grezzo.settimeout(min(attesa, 20))
        try:
            cifrato = contesto.wrap_socket(grezzo, server_hostname=os.environ.get("TAKIT_PROVA_NOME") or None)
        except (OSError, ssl.SSLError) as e:
            print("CHIUSO il collegamento cifrato non riesce (" + pulito(getattr(e, "reason", None) or e) + ")")
            return 1
        cifrato.settimeout(max(1.0, attesa - (time.monotonic() - inizio)))
        try:
            if os.environ.get("TAKIT_PROVA_COME_NODE"):
                nome = os.environ.get("TAKIT_PROVA_NOME") or "takserver"
                domanda = f"GET /Marti/api/version HTTP/1.1\r\nAccept: application/json\r\nHost: {nome}:{porta}\r\nConnection: keep-alive\r\n\r\n"
            else:
                domanda = "GET /Marti/api/version HTTP/1.1\r\nHost: takserver\r\nAccept: */*\r\nConnection: close\r\n\r\n"
            cifrato.sendall(domanda.encode("ascii", "replace"))
            risposta = b""
            while len(risposta) < 20000:
                pezzo = cifrato.recv(4096)
                if not pezzo:
                    break
                risposta += pezzo
                # con il collegamento tenuto aperto il server non chiude: ci si ferma quando la risposta e' intera
                testa, fine, corpo = risposta.partition(b"\r\n\r\n")
                if fine:
                    lunga = [r.split(b":", 1)[1].strip() for r in testa.split(b"\r\n") if r.lower().startswith(b"content-length:")]
                    if (lunga and lunga[0].isdigit() and len(corpo) >= int(lunga[0])) or corpo.endswith(b"0\r\n\r\n"):
                        break
        except socket.timeout:
            print(f"MUTO {passati()}")
            return 1
        except (OSError, ssl.SSLError) as e:
            # il TAK Server chiude cosi' un certificato che non riconosce
            print("CHIUSO il TAK Server ha chiuso il collegamento (" + pulito(getattr(e, "reason", None) or e) + ")")
            return 1
    finally:
        try:
            grezzo.close()
        except OSError:
            pass
    testa, _, corpo = risposta.partition(b"\r\n\r\n")
    prima = testa.split(b"\r\n")[0].decode("latin-1", "replace").split()
    codice = prima[1] if len(prima) > 1 and prima[1].isdigit() else "?"
    if codice in ("401", "403"):
        print(f"RIFIUTATO {codice} {passati()}")
        return 1
    if codice == "?":
        print("CHIUSO il TAK Server ha risposto qualcosa che non capisco")
        return 1
    # la versione e' l'ultima riga non vuota del corpo (che puo' arrivare a pezzi numerati)
    righe = [r.strip() for r in corpo.decode("utf-8", "replace").replace('"', " ").split("\n") if r.strip()]
    versione = next((r for r in reversed(righe) if any(c.isdigit() for c in r) and "." in r), "") if codice == "200" else ""
    print(f"PRONTO {passati()} {pulito(versione)[:40] or '?'}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
