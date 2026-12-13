#!/usr/bin/env python3
"""La conservazione dei dati del TAK Server: per quanto tempo restano nel database posizioni e chat.

Di fabbrica il TAK Server tiene tutto per sempre: nel pacchetto `conf/retention/retention-policy.yml` ha ogni voce
a `null` e `retention-service.yml` ha l'orario "-" (mai). Lo strumento che cancella e' il suo ("Data Retention
Tool", servizio `takserver-retention.jar`, che nel contenitore ufficiale parte da solo: `configureInDocker.sh`).
Questo programma non cancella niente: legge e imposta quello strumento con le stesse domande della sua pagina
(`/Marti/data_retention`), lette sul sorgente pubblico 5.7 (`tak/server/retention/RetentionApi.java`):

  GET/PUT  /Marti/api/retention/policy              {"cot": secondi | null, "geochat": ..., "files": ...,
                                                      "missionpackages": ..., "missions": ...}
  GET/PUT  /Marti/api/retention/service/schedule    un orario come quelli di Spring, sei campi; "-" = mai

Che cosa cancella il TAK Server con una durata su "cot" (`LocalQueryService.deleteCotByTtl`): le righe di
`cot_router` piu' vecchie, tranne quelle legate a una missione e tranne le chat; con "geochat", le chat.

Comandi: mostra (dice che cosa e' impostato), riga (una riga sola, per "Controlla il database"), imposta (legge
dall'ingresso due righe: giorni per le posizioni, giorni per le chat; 0 = per sempre).

Si parla con il TAK Server come fa la federazione: a 127.0.0.1 sulla porta dei dispositivi, con il certificato dei
moduli (`takit-servizi`)."""
import argparse
import http.client
import json
import os
import ssl
import sys
from typing import Optional, Tuple

QUI = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.normpath(os.path.join(QUI, "..", "..", "..", "strumenti")))
import impianto as attrezzi  # noqa: E402

PORTA_API = int(os.environ.get("TAKIT_PORTA_DEL_SERVER", "8443"))
GIORNO = 24 * 3600
MASSIMO_GIORNI = 3650
# Ogni notte alle 02:30 dell'orologio del TAK Server (nel contenitore: ora universale). Prima del backup (03:40) e del
# giro di notte (04:30), cosi' la pulizia ordinaria del database trova gia' le righe cancellate.
ORARIO = "0 30 2 * * *"
VOCI = (("cot", "posizioni e oggetti sulla mappa"), ("geochat", "chat"), ("files", "file"),
        ("missionpackages", "pacchetti dati"), ("missions", "missioni"))
PULSANTE = '"Imposta la conservazione dei dati"'


class Errore(Exception):
    pass


class Tak:
    def __init__(self, files: str, password: str):
        self.contesto = ssl.SSLContext(ssl.PROTOCOL_TLS_CLIENT)
        self.contesto.check_hostname = False         # si parla con 127.0.0.1: conta la firma, non il nome
        self.contesto.verify_mode = ssl.CERT_REQUIRED
        try:
            self.contesto.load_verify_locations(cafile=os.path.join(files, "ca.pem"))
            self.contesto.load_cert_chain(os.path.join(files, "takit-servizi.pem"), os.path.join(files, "takit-servizi.key"),
                                          password=password)
        except (OSError, ssl.SSLError):
            raise Errore("impossibile leggere il certificato con cui lo stack comunica con il TAK Server (takit-servizi): nella "
                         "pagina del TAK Server premere \"Aggiorna l'installazione\"")

    def chiama(self, metodo: str, percorso: str, corpo: Optional[bytes] = None, tipo: str = "application/json"):
        intestazioni = {"Accept": "application/json"}
        if corpo is not None:
            intestazioni["Content-Type"] = tipo
        c = http.client.HTTPSConnection("127.0.0.1", PORTA_API, context=self.contesto, timeout=30)
        try:
            c.request(metodo, "/Marti/api/" + percorso, body=corpo, headers=intestazioni)
            r = c.getresponse()
            testo = r.read(1 << 20)
        except (OSError, ssl.SSLError, http.client.HTTPException) as e:
            raise Errore(f"il TAK Server non risponde sulla porta {PORTA_API} ({str(e)[:120]}): è acceso?")
        finally:
            c.close()
        if r.status in (401, 403):
            raise Errore(f"il TAK Server non accetta il certificato dei moduli (risposta {r.status}): nella pagina del "
                         "TAK Server premere \"Aggiorna l'installazione\"")
        if r.status >= 400:
            raise Errore(f"il TAK Server risponde {r.status} a {metodo} {percorso}")
        try:
            d = json.loads(testo.decode("utf-8")) if testo.strip() else None
        except ValueError:
            d = testo.decode("utf-8", "replace")
        return d.get("data") if isinstance(d, dict) and "data" in d else d


def collegamento(imp) -> Tak:
    files = os.path.join(imp.dati, "nucleo-tak", "pacchetto-aperto", "tak", "certs", "files")
    password = attrezzi.leggi_segreti(imp).get("TAK_CERT_PASSWORD", "")
    if not password:
        raise Errore("tra i segreti manca TAK_CERT_PASSWORD: il TAK Server è installato?")
    return Tak(files, password)


def leggi(tak) -> Tuple[dict, str]:
    """Quello che e' impostato: {voce: secondi o None} e l'orario della pulizia ("-" = mai)."""
    regole = tak.chiama("GET", "retention/policy")
    orario = tak.chiama("GET", "retention/service/schedule")
    if not isinstance(regole, dict):
        raise Errore("il TAK Server non dice quali regole di conservazione ha (risposta inattesa)")
    pulite = {}
    for voce, _ in VOCI:
        v = regole.get(voce)
        pulite[voce] = v if isinstance(v, int) and not isinstance(v, bool) and v >= 0 else None
    return pulite, (orario.strip() if isinstance(orario, str) and orario.strip() else "-")


def quanto(secondi: Optional[int]) -> str:
    if secondi is None:
        return "per sempre"
    giorni = secondi / GIORNO
    if giorni >= 1 and abs(giorni - round(giorni)) < 0.01:
        return "un giorno" if round(giorni) == 1 else f"{round(giorni)} giorni"
    ore = max(1, round(secondi / 3600))
    return "un'ora" if ore == 1 else f"{ore} ore"


def riassunto(regole: dict, orario: str) -> Tuple[str, str]:
    """(segno, frase) in una riga: "✔" se posizioni e chat hanno una durata e la pulizia ha un orario, "!" altrimenti."""
    if regole["cot"] is None and regole["geochat"] is None:
        return "!", ("Conservazione dei dati: il TAK Server conserva posizioni e chat per sempre, e il database cresce "
                     f"senza limiti. Premere {PULSANTE}.")
    frase = f"posizioni {quanto(regole['cot'])}, chat {quanto(regole['geochat'])}"
    if orario == "-":
        return "!", (f"Conservazione dei dati: {frase}, ma la pulizia non ha un orario e non si avvia mai. Premere {PULSANTE}.")
    return "✔", f"Conservazione dei dati: {frase}; missioni e file restano. La pulizia parte ogni notte."


def mostra(tak) -> int:
    regole, orario = leggi(tak)
    print("== Conservazione dei dati del TAK Server")
    for voce, nome in VOCI:
        print(f"  - {nome}: {quanto(regole[voce])}")
    print("  - pulizia: " + ("mai (nessun orario)" if orario == "-" else f"orario {orario} (secondi minuti ore giorno mese giorno-della-settimana)"))
    segno, frase = riassunto(regole, orario)
    print("\n== In breve")
    print(f"{segno} {frase}")
    return 0


def giorni_scritti(testo: str, nome: str) -> Optional[int]:
    """I giorni scritti nel campo, in secondi; None per 0 ("per sempre")."""
    t = testo.strip()
    if not t.isdigit() or len(t) > 4 or int(t) > MASSIMO_GIORNI:
        raise Errore(f"{nome}: indicare un numero di giorni da 1 a {MASSIMO_GIORNI}, oppure 0 per conservarli sempre")
    return int(t) * GIORNO if int(t) else None


def imposta(tak, posizioni: str, chat: str) -> int:
    cot, geochat = giorni_scritti(posizioni, "Posizioni"), giorni_scritti(chat, "Chat")
    prima, orario_prima = leggi(tak)
    print("== Conservazione dei dati del TAK Server")
    print(f"  prima: posizioni {quanto(prima['cot'])}, chat {quanto(prima['geochat'])}, pulizia " + ("mai" if orario_prima == "-" else "con un orario"))
    # La pagina del TAK Server manda una voce alla volta: qui lo stesso. Le voci che lo stack non tocca (file, pacchetti
    # dati, missioni) non vengono mandate: restano come sono.
    for voce, valore in (("cot", cot), ("geochat", geochat)):
        tak.chiama("PUT", "retention/policy", json.dumps({voce: valore}).encode())
    orario = "-" if cot is None and geochat is None else ORARIO
    tak.chiama("PUT", "retention/service/schedule", orario.encode(), "text/plain")
    dopo, orario_dopo = leggi(tak)
    print(f"  ora: posizioni {quanto(dopo['cot'])}, chat {quanto(dopo['geochat'])}, pulizia " + ("mai" if orario_dopo == "-" else "ogni notte"))
    print("\n== In breve")
    if (dopo["cot"], dopo["geochat"], orario_dopo) != (cot, geochat, orario):
        print("ERRORE: il TAK Server ha risposto, ma le regole rilette non corrispondono a quelle richieste. Riprovare; se si ripete, "
              "serve un rapporto per l'assistenza.")
        return 1
    if orario == "-":
        print("✔ Il TAK Server conserva posizioni e chat per sempre: nessuna pulizia. Il database può solo crescere.")
        return 0
    print(f"✔ Il TAK Server tiene le posizioni per {quanto(cot)} e le chat per {quanto(geochat)}; missioni e file restano.")
    print("  La pulizia la fa il TAK Server, ogni notte: la prima cancella tutto quello che è più vecchio, e non si recupera.")
    print("  Quello che è legato a una missione resta, qualunque età abbia.")
    return 0


def riga(tak) -> int:
    """Una riga sola, per "Controlla il database": non fa mai fallire chi la chiama."""
    try:
        segno, frase = riassunto(*leggi(tak))
        print(f"{segno} {frase}")
    except Errore as e:
        print(f"  Conservazione dei dati: non letta ({str(e)[:160]}).")
    return 0


def main(argomenti=None) -> int:
    ap = argparse.ArgumentParser(description="La conservazione dei dati del TAK Server.")
    ap.add_argument("comando", choices=("mostra", "riga", "imposta"))
    ap.add_argument("--impianto", required=True)
    a = ap.parse_args(argomenti)
    try:
        imp = attrezzi.leggi_impianto(a.impianto)
        if a.comando == "riga":
            try:
                tak = collegamento(imp)
            except Errore as e:
                print(f"  Conservazione dei dati: non letta ({str(e)[:160]}).")
                return 0
            return riga(tak)
        tak = collegamento(imp)
        if a.comando == "mostra":
            return mostra(tak)
        righe = sys.stdin.read().split("\n")
        return imposta(tak, righe[0] if righe else "", righe[1] if len(righe) > 1 else "")
    except Errore as e:
        print(f"\n== In breve\nERRORE: {e}.")
        return 1
    except ValueError as e:                  # il file dell'impianto
        print(f"\n== In breve\nERRORE: {e}")
        return 2


if __name__ == "__main__":
    sys.exit(main())
