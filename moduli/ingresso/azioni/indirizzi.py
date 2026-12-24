#!/usr/bin/env python3
"""Cambia il nome di una pagina dello stack: il pulsante "Cambia il nome di una pagina" dell'ingresso.

Richiesta del 20/11/2026: "caddy dovrebbe mostrare tutti gli indirizzi degli altri moduli, eventualmente modificabili".
Si cambiano solo le pagine scritte in NOMI_CHE_SI_CAMBIANO (strumenti/impianto.py): la console, il portale e l'editor
di Node-RED. Le altre hanno un nome fisso, e il motivo e' scritto li' accanto (PERCHE_FISSI).

Come lavora, perche' una pagina non resti mai senza un nome che funziona:
  1. controlla il nome nuovo: scritto bene, non usato da un'altra pagina, e nel DNS porta a questo server;
  2. lo prova: l'ingresso risponde anche al nome nuovo (una riga, niente di piu') e ne prende il certificato. Se entro
     qualche minuto quel nome non risponde con un certificato valido, l'ingresso torna com'era e non cambia nulla;
  3. scrive il nome nell'impianto e riscrive ingresso e login: la pagina risponde al nome nuovo, e il suo nome di
     fabbrica porta li' (segnalibri, collegamenti nelle email gia' mandate);
  4. per il portale rifa' le sue impostazioni: il suo indirizzo finisce nelle email che manda;
  5. guarda che il nome nuovo risponda.

Uso: indirizzi.py cambia --impianto FILE      i due campi (pagina, nome nuovo) arrivano da tastiera, uno per riga.

Per le prove: TAKIT_PROVA_MOTORE (un motore finto), TAKIT_PROVA_DNS (JSON: nome -> indirizzi IP),
TAKIT_PROVA_RISPOSTE (un file JSON: nome -> [stato, testo, Location]; un nome che manca non risponde),
TAKIT_PROVA_ATTESA (secondi di attesa al posto dei soliti).
Solo libreria standard di Python.
"""
import argparse
import http.client
import json
import os
import socket
import ssl
import subprocess
import sys
import time
from typing import Dict, List, Optional, Set, Tuple

STRUMENTI = os.path.normpath(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", "..", "strumenti"))
sys.path.insert(0, STRUMENTI)
import impianto as attrezzi  # noqa: E402

# quello che risponde un nome in prova: lo stesso testo che scrive il motore (motore.RIGA_DELLA_PROVA)
RIGA_DELLA_PROVA = "takit: nome nuovo in prova"
ATTESA_CERTIFICATO = 180        # secondi per il certificato del nome nuovo: di solito ne bastano 10-30
ATTESA_LOGIN = 90               # secondi perche' il login conosca il nome nuovo (lo legge da solo dal file del motore)
# una pagina dietro al login, a chi non e' entrato, risponde rimandando al login (302) o dicendo di no (401, 403)
RISPOSTE_BUONE = (200, 301, 302, 303, 307, 308, 401, 403)

AVVISI: List[str] = []


class Errore(Exception):
    pass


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


def attesa(secondi: int) -> float:
    prova = os.environ.get("TAKIT_PROVA_ATTESA", "")
    return float(prova) if prova.replace(".", "", 1).isdigit() else float(secondi)


# --------------------------------------------------------------------------------------------------------------------
# Le pagine

class Pagina:
    def __init__(self, mid: str, nome_modulo: str, valore: str, tipo: str):
        self.mid, self.nome_modulo, self.valore, self.tipo = mid, nome_modulo, valore, tipo
        self.chiave = f"{mid}/{valore}"


def tutte_le_pagine(s) -> List[Pagina]:
    """Tutti i nomi delle schede, anche dei moduli non installati: un nome nuovo non deve prendere quello di un modulo
    che si installera' dopo."""
    pagine = []
    for mid in sorted(s.moduli):
        m = s.moduli[mid]
        for i in m.get("indirizzi", []):
            if isinstance(i, dict) and i.get("tipo") in ("sottodominio", "sottodomini") and isinstance(i.get("valore"), str):
                pagine.append(Pagina(mid, m.get("nome", mid), i["valore"], i["tipo"]))
    return pagine


def pulito(scritto: str, dominio: str) -> str:
    """Il nome come lo scrive una persona (anche intero, con https:// o con lo spazio in fondo) ridotto alla parte prima
    del dominio, minuscola."""
    n = scritto.strip().lower()
    for inizio in ("https://", "http://"):
        if n.startswith(inizio):
            n = n[len(inizio):]
    n = n.split("/", 1)[0].rstrip(".")
    if dominio and n.endswith("." + dominio):
        n = n[:-len(dominio) - 1]
    return n


def trova(pagine: List[Pagina], imp, scritto: str) -> Pagina:
    n = pulito(scritto, imp.dominio)
    for p in pagine:
        if p.tipo == "sottodominio" and n in (p.valore, attrezzi.nome_della_pagina(imp, p.mid, p.valore)):
            return p
    for p in pagine:
        if p.tipo == "sottodomini" and n.startswith(p.valore[:-1]):
            return p
    raise Errore(f"nessuna pagina si chiama \"{n or scritto.strip()}\". Indicare il nome attuale, la parte prima del "
                 "dominio, come compare nella pagina dell'ingresso")


def occupati(pagine: List[Pagina], imp, tranne: Pagina) -> Tuple[Set[str], List[str]]:
    """I nomi che una pagina non puo' prendere (quelli delle altre, di fabbrica e scelti) e i prefissi degli elenchi."""
    nomi, prefissi = set(), []
    for p in pagine:
        if p.tipo == "sottodomini":
            prefissi.append(p.valore[:-1])
        elif p.chiave != tranne.chiave:
            nomi |= {p.valore, attrezzi.nome_della_pagina(imp, p.mid, p.valore)}
    return nomi, prefissi


# --------------------------------------------------------------------------------------------------------------------
# DNS e risposte

def indirizzi_di(ospite: str) -> Set[str]:
    prova = os.environ.get("TAKIT_PROVA_DNS")
    if prova is not None:
        return set(json.loads(prova).get(ospite, []))
    try:
        return {x[4][0] for x in socket.getaddrinfo(ospite, 443, type=socket.SOCK_STREAM)}
    except (OSError, UnicodeError):
        return set()


def chiedi(ospite: str) -> Tuple[int, str, str]:
    """La pagina "/" di un nome, chiesta all'ingresso di questo server (127.0.0.1, porta 443) con quel nome: cosi' la
    risposta non dipende da come la rete del server tratta i collegamenti verso il suo stesso indirizzo pubblico. Il
    certificato si controlla davvero: deve essere valido per quel nome. Restituisce (stato, testo, Location)."""
    prova = os.environ.get("TAKIT_PROVA_RISPOSTE")
    if prova:
        try:
            with open(prova, encoding="utf-8") as f:
                voce = json.load(f).get(ospite)
        except (OSError, ValueError):
            voce = None
        if not voce:
            raise OSError("non risponde")
        return int(voce[0]), str(voce[1]), str(voce[2])
    contesto = ssl.create_default_context()
    grezzo = socket.create_connection(("127.0.0.1", 443), timeout=10)
    try:
        cifrato = contesto.wrap_socket(grezzo, server_hostname=ospite)
    except BaseException:
        grezzo.close()
        raise
    c = http.client.HTTPConnection(ospite, 443, timeout=10)
    c.sock = cifrato
    try:
        c.request("GET", "/", headers={"Host": ospite, "User-Agent": "takit-stack"})
        r = c.getresponse()
        return r.status, r.read(4096).decode("utf-8", "replace"), r.getheader("Location") or ""
    finally:
        c.close()


def perche_no(e: BaseException) -> str:
    if isinstance(e, ssl.SSLCertVerificationError):
        return "il certificato per questo nome non c'è ancora (o non è valido)"
    if isinstance(e, ssl.SSLError):
        return "l'ingresso non ha ancora un certificato per questo nome"
    if isinstance(e, ConnectionRefusedError):
        return "l'ingresso non risponde sulla porta 443"
    if isinstance(e, socket.timeout):
        return "nessuna risposta entro 10 secondi"
    return str(e) or e.__class__.__name__


def aspetta(ospite: str, buona, secondi: float) -> Tuple[bool, str]:
    """Chiede la pagina finche' la risposta e' buona o il tempo finisce. Restituisce (riuscito, l'ultimo motivo)."""
    fine, motivo = time.monotonic() + secondi, "nessuna risposta"
    pausa = min(5.0, max(secondi / 20, 0.05))
    while True:
        try:
            stato, testo, dove = chiedi(ospite)
            if buona(stato, testo, dove):
                return True, ""
            motivo = f"risponde {stato}"
        except (OSError, ssl.SSLError, http.client.HTTPException) as e:
            motivo = perche_no(e)
        if time.monotonic() >= fine:
            return False, motivo
        time.sleep(pausa)


# --------------------------------------------------------------------------------------------------------------------
# Motore e impianto

def motore(imp, *argomenti: str) -> int:
    """Lancia il motore; le sue righe si vedono man mano, rientrate, senza segreti."""
    programma = os.environ.get("TAKIT_PROVA_MOTORE") or os.path.join(STRUMENTI, "motore.py")
    segreti = attrezzi.leggi_segreti(imp)
    sys.stdout.flush()
    try:
        p = subprocess.Popen([sys.executable, programma, *argomenti, "--impianto", imp.file], stdin=subprocess.DEVNULL,
                             stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
    except OSError as e:
        print(f"    ERRORE: impossibile avviare il motore: {e.strerror}", flush=True)
        return 127
    for riga in iter(p.stdout.readline, b""):
        testo = attrezzi.nascondi_segreti(riga.decode("utf-8", "replace"), segreti).rstrip()
        if testo.strip() and not testo.startswith("== In breve"):
            print("    " + testo, flush=True)
    return p.wait()


def scrivi_i_nomi(percorso: str, nomi: Dict[str, str]) -> None:
    """Scrive la voce "nomi" del file dell'impianto, solo dopo aver controllato che il file nuovo si legge."""
    with open(percorso, encoding="utf-8") as f:
        dati = json.load(f)
    if nomi:
        dati["nomi"] = dict(sorted(nomi.items()))
    else:
        dati.pop("nomi", None)
    prova = f"{percorso}.prova-{os.getpid()}.json"
    attrezzi.scrivi(prova, json.dumps(dati, ensure_ascii=False, indent=2) + "\n", 0o600)
    try:
        attrezzi.leggi_impianto(prova)
    finally:
        attrezzi.togli(prova)
    attrezzi.riscrivi(percorso, json.dumps(dati, ensure_ascii=False, indent=2) + "\n")


def rimetti(imp, nomi_di_prima: Dict[str, str]) -> None:
    """Dopo un guaio: i nomi di prima nell'impianto (se sono cambiati), e l'ingresso e il login riscritti con quelli."""
    try:
        if attrezzi.leggi_impianto(imp.file).nomi != nomi_di_prima:
            scrivi_i_nomi(imp.file, nomi_di_prima)
    except (OSError, ValueError) as e:
        avviso(f"impossibile ripristinare i nomi precedenti nel file dell'impianto: {e}")
    if motore(imp, "indirizzi"):
        avviso("l'ingresso non si è riavviato con gli indirizzi precedenti: nella pagina del Sistema premere "
               "\"Aggiorna gli indirizzi dei moduli\"")
    else:
        ok("ingresso e login sono tornati come prima")


# --------------------------------------------------------------------------------------------------------------------

def cambia(imp, righe: List[str]) -> int:
    scritto_pagina = righe[0] if righe else ""
    scritto_nuovo = righe[1] if len(righe) > 1 else ""
    if not imp.dominio:
        raise Errore("nel file dell'impianto manca il dominio: senza, le pagine non hanno un nome")
    s = attrezzi.carica_stack(imp)
    if s.errori:
        raise Errore("le schede dei moduli hanno errori, quindi non tocco gli indirizzi: " + s.errori[0])
    pagine = tutte_le_pagine(s)
    p = trova(pagine, imp, scritto_pagina)
    attuale = attrezzi.nome_della_pagina(imp, p.mid, p.valore) if p.tipo == "sottodominio" else p.valore
    passo(f"La pagina {attuale}.{imp.dominio} ({p.nome_modulo})")
    if p.chiave not in attrezzi.NOMI_CHE_SI_CAMBIANO:
        perche = attrezzi.PERCHE_FISSI.get(p.chiave, "il nome di questa pagina non è ancora modificabile dalla console")
        raise Errore(f"il nome di questa pagina resta invariato: {perche}")
    installati = attrezzi.leggi_installati(imp)
    if p.mid not in installati and s.moduli[p.mid]["origine"]["uso"] != "interno":
        raise Errore(f"{p.nome_modulo} non è installato su questo server: il nome della sua pagina si modifica dopo "
                     "l'installazione")
    nuovo = pulito(scritto_nuovo, imp.dominio)
    if not attrezzi.RE_NOME_PAGINA.match(nuovo):
        raise Errore(f"\"{scritto_nuovo.strip()}\" non è un nome valido: servono da 2 a 40 caratteri tra lettere minuscole "
                     "senza accento, cifre e trattini; deve iniziare con una lettera, non può terminare con un trattino né "
                     f"contenere punti. Va indicata solo la parte prima di .{imp.dominio}")
    if nuovo == attuale:
        ok(f"si chiama già {nuovo}.{imp.dominio}: nessuna modifica")
        print("\n== In breve")
        print(f"✔ La pagina si chiama già {nuovo}.{imp.dominio}: nessuna modifica.")
        return 0
    nomi, prefissi = occupati(pagine, imp, p)
    if nuovo in nomi:
        raise Errore(f"il nome {nuovo} appartiene già a un'altra pagina dello stack (o le apparterrà, all'installazione del "
                     "suo modulo): sceglierne un altro")
    if any(nuovo.startswith(x) for x in prefissi):
        raise Errore(f"i nomi che iniziano con {next(x for x in prefissi if nuovo.startswith(x))} sono riservati alle "
                     "pagine dei gateway della rete radio: sceglierne un altro")
    ospite, di_fabbrica, di_adesso = f"{nuovo}.{imp.dominio}", f"{p.valore}.{imp.dominio}", f"{attuale}.{imp.dominio}"
    torna_di_fabbrica = nuovo == p.valore
    ok(f"il nuovo nome, {ospite}, è valido e non appartiene a un'altra pagina")

    passo("Il nome nel DNS")
    trovati = indirizzi_di(ospite)
    questo = indirizzi_di(imp.dominio) | indirizzi_di(di_adesso) | indirizzi_di(di_fabbrica)
    if not trovati:
        verso = ", ".join(sorted(questo)) if questo else "l'indirizzo di questo server"
        raise Errore(f"il nome {ospite} non è presente nel DNS. Va creato prima, come gli altri nomi dello stack: un record A verso "
                     f"{verso} (oppure un CNAME verso {di_adesso}). Poi attendere qualche minuto e riprovare")
    if questo and not trovati & questo:
        raise Errore(f"il nome {ospite} nel DNS porta a {', '.join(sorted(trovati))}, ma questo server è "
                     f"{', '.join(sorted(questo))}: va corretto il record nel DNS, poi riprovare")
    ok(f"{ospite} porta a questo server ({', '.join(sorted(trovati))})")

    nomi_di_prima = dict(imp.nomi)
    if torna_di_fabbrica:
        # il nome di fabbrica risponde gia' (porta al nome scelto): il suo certificato c'e', non serve la prova
        passo("Il nome di fabbrica")
        riuscito, motivo = aspetta(ospite, lambda stato, testo, dove: stato in RISPOSTE_BUONE, attesa(20))
        if not riuscito:
            raise Errore(f"il nome {ospite} non risponde come dovrebbe ({motivo}): il nome di adesso resta")
        ok(f"{ospite} risponde, con il suo certificato")
    else:
        passo("Prova del nuovo nome")
        nota("L'ingresso risponde anche al nuovo nome, con una sola riga, e ne richiede il certificato. Si riavvia: "
             "qualche secondo senza pagine.")
        if motore(imp, "indirizzi", "--prova", ospite):
            rimetti(imp, nomi_di_prima)
            raise Errore("l'ingresso non è riuscito a provare il nome nuovo: non è cambiato nulla")
        nota(f"Attesa della risposta di {ospite} con un certificato valido (fino a {int(attesa(ATTESA_CERTIFICATO))} secondi)...")
        riuscito, motivo = aspetta(ospite, lambda stato, testo, dove: stato == 200 and RIGA_DELLA_PROVA in testo,
                                   attesa(ATTESA_CERTIFICATO))
        if not riuscito:
            nota("Rimozione del nome in prova.")
            rimetti(imp, nomi_di_prima)
            raise Errore(f"il nome {ospite} non ha risposto con un certificato valido ({motivo}). Di solito il record nel DNS è "
                         "appena stato creato e non si è ancora propagato ovunque: riprovare tra dieci minuti. Il nome "
                         f"della pagina resta {di_adesso}")
        ok(f"{ospite} punta a questo server e ha il suo certificato")

    passo("Cambio del nome")
    nuovi = dict(nomi_di_prima)
    if torna_di_fabbrica:
        nuovi.pop(p.chiave, None)
    else:
        nuovi[p.chiave] = nuovo
    try:
        scrivi_i_nomi(imp.file, nuovi)
    except (OSError, ValueError) as e:
        rimetti(imp, nomi_di_prima)
        raise Errore(f"impossibile scrivere il nome nel file dell'impianto ({e}): nessuna modifica")
    imp = attrezzi.leggi_impianto(imp.file)
    if motore(imp, "indirizzi"):
        rimetti(imp, nomi_di_prima)
        raise Errore("l'ingresso non si è riavviato con il nuovo nome: è stato ripristinato quello precedente")
    ok(f"la pagina risponde a {ospite}" + ("" if torna_di_fabbrica else f"; {di_fabbrica} porta lì"))

    if p.chiave == "portale/takportal":
        passo("Le impostazioni del portale")
        nota("Il portale scrive il suo indirizzo nelle email che invia: le sue impostazioni vengono riscritte (si riavvia una volta).")
        if motore(imp, "modulo", "--fai", "installa", "--modulo", "portale"):
            avviso("le impostazioni del portale non sono state riscritte: nelle email c'è ancora il nome precedente. "
                   "Nella pagina del portale, Manutenzione, premere \"Aggiorna l'installazione\"")
        else:
            ok(f"il portale scrive {ospite} nelle sue email")

    passo("Controllo")
    riuscito, motivo = aspetta(ospite, lambda stato, testo, dove: stato in RISPOSTE_BUONE and RIGA_DELLA_PROVA not in testo,
                               attesa(ATTESA_LOGIN))
    if riuscito:
        ok(f"{ospite} risponde")
    else:
        avviso(f"il nome {ospite} non risponde ancora come previsto ({motivo}): di solito il login impiega meno di un minuto a "
               "riconoscere un nuovo nome. Se tra cinque minuti la pagina non si apre, nella pagina del Sistema premere "
               "\"Aggiorna gli indirizzi dei moduli\"")
    if not torna_di_fabbrica:
        riuscito, motivo = aspetta(di_fabbrica, lambda stato, testo, dove: stato == 308 and dove.startswith(f"https://{ospite}"),
                                   attesa(10))
        if riuscito:
            ok(f"{di_fabbrica} rimanda a {ospite}")
        else:
            avviso(f"il nome {di_fabbrica} non rimanda ancora al nuovo nome ({motivo})")

    print("\n== In breve")
    print(f"✔ La pagina {p.nome_modulo} ora si chiama {ospite}." +
          ("" if torna_di_fabbrica else f" Il nome {di_fabbrica} resta attivo e rimanda lì."))
    if p.chiave == "sistema/admin":
        print(f"  Questa console ora si apre da https://{ospite}/ : aprire quell'indirizzo (quello precedente vi rimanda "
              "automaticamente). Il login può richiedere un nuovo accesso.")
    if di_adesso not in (ospite, di_fabbrica):
        print(f"  {di_adesso} non porta più ad alcuna pagina: il suo record nel DNS si può rimuovere.")
    for a in AVVISI:
        print(f"! {maiuscola(a)}")
    return 0


def main(argomenti=None) -> int:
    ap = argparse.ArgumentParser(description="Cambia il nome di una pagina dello stack.")
    ap.add_argument("comando", choices=("cambia",))
    ap.add_argument("--impianto", required=True)
    a = ap.parse_args(argomenti)
    try:
        imp = attrezzi.leggi_impianto(a.impianto)
    except ValueError as e:
        print(f"ERRORE: {e}")
        return 2
    righe = sys.stdin.read(attrezzi.INGRESSO_MAX).split("\n")
    print("== Nome di una pagina", flush=True)
    try:
        return cambia(imp, righe)
    except Errore as e:
        print("\n== In breve")
        print(f"ERRORE: {maiuscola(str(e))}.")
        for x in AVVISI:
            print(f"! {maiuscola(x)}")
        return 1


if __name__ == "__main__":
    sys.exit(main())
