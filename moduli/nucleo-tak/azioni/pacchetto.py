#!/usr/bin/env python3
"""Passare il TAK Server a un pacchetto nuovo di tak.gov tenendo certificati, utenti, configurazione e database, e
tornare al pacchetto di prima.

Il riferimento e' l'aggiornamento dei contenitori di infra-TAK (app.py, run_takserver_upgrade_container, versione
10.4.1-alpha), che fa quello che dice la guida ufficiale per Docker: apre il pacchetto nuovo accanto al vecchio, ci porta
certificati, CoreConfig.xml e UserAuthenticationFile.xml, rifa' le immagini e riaccende i contenitori sullo stesso
volume del database; il TAK Server aggiorna da solo lo schema del database quando riparte. Qui il codice e' scritto da
capo (da infra-TAK vengono solo i due rimedi della costruzione, in servizi/pacchetto_tak.py) e fa di piu':
  - prima controlla tutto senza toccare niente: che il TAK Server di adesso risponda (dopo si deve poter capire se la
    versione nuova va), che il pacchetto caricato sia piu' nuovo (un database aggiornato non torna indietro), che la
    versione principale di PostgreSQL resti la stessa (con un'altra i dati non si aprono), che ci sia spazio;
  - fa un backup dello stack;
  - costruisce le immagini nuove mentre il TAK Server lavora, e lo ferma solo per lo scambio (infra-TAK ferma tutto
    prima di costruire);
  - a TAK Server fermo copia i dati del database e mette da parte la cartella del pacchetto in uso (infra-TAK la
    cancella prima di costruire, e del database non tiene copia). Se la versione nuova non risponde, con la versione
    giusta, entro il suo tempo, rimette tutto com'era da solo; e si puo' tornare indietro anche dopo, con un pulsante;
  - il punto di ritorno e' sempre una versione che funzionava: quella che rispondeva prima dell'ultimo aggiornamento
    riuscito. La copia di un tentativo sta a parte (tentativo/) e diventa il punto di ritorno solo se la versione nuova
    risponde: un tentativo che non riesce lascia il punto di ritorno com'era;
  - non si fida del registro: chiede al TAK Server, con il certificato dei moduli, che versione e', e prova la porta dei
    dispositivi (infra-TAK aspetta una riga del registro e, se non la vede, avvisa e basta);
  - tiene i conti con il tempo del pulsante: la console ferma un pulsante oltre i suoi minuti, e un ritorno a meta'
    sarebbe il guaio peggiore. Se non c'e' tempo per accendere e, se serve, tornare indietro, non si comincia;
  - tiene un diario: un aggiornamento interrotto (server spento, per esempio) si riprende premendo uno dei due pulsanti.
Con lo stesso pacchetto in uso il pulsante rifa' le immagini da capo: prendono gli aggiornamenti di sicurezza usciti per
il loro sistema operativo, e il resto non cambia. E' anche il modo di provare tutto il giro in laboratorio.

Uso (lo lanciano i pulsanti della pagina del TAK Server):
  pacchetto.py aggiorna --impianto FILE
  pacchetto.py torna    --impianto FILE
"""
import argparse
import http.client
import importlib.util
import os
import re
import shlex
import shutil
import socket
import ssl
import subprocess
import sys
import time
import zipfile
from typing import List, Set, Tuple

QUI = os.path.dirname(os.path.abspath(__file__))
SERVIZI = os.path.normpath(os.path.join(QUI, "..", "servizi"))
STRUMENTI = os.path.normpath(os.path.join(QUI, "..", "..", "..", "strumenti"))
sys.path.insert(0, STRUMENTI)
import impianto as attrezzi  # noqa: E402

_spec = importlib.util.spec_from_file_location("pacchetto_tak", os.path.join(SERVIZI, "pacchetto_tak.py"))
pt = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(pt)

MODULO = "nucleo-tak"
SERVER = os.environ.get("TAKIT_TAK_CONTENITORE", "takit-nucleo-tak-server-1")
DATABASE = os.environ.get("TAKIT_TAK_DATABASE", "takit-nucleo-tak-db-1")
DENTRO_IL_DATABASE = "/var/lib/postgresql/data"      # dove il contenitore del database tiene i suoi dati
VOLUME_DI_SOLITO = "takit_nucleo-tak-db"
PORTA_API = int(os.environ.get("TAKIT_PORTA_DEL_SERVER", "8443"))
PORTA_DISPOSITIVI = int(os.environ.get("TAKIT_PORTA_DISPOSITIVI", "8089"))
# Il tempo dei pulsanti (nella scheda: 90 e 60 minuti). Qualche minuto resta per chiudere.
TEMPI = {"aggiorna": int(os.environ.get("TAKIT_TEMPO_AGGIORNA", str(87 * 60))),
         "torna": int(os.environ.get("TAKIT_TEMPO_TORNA", str(57 * 60)))}
ATTESA_NUOVA = int(os.environ.get("TAKIT_ATTESA_AGGIORNAMENTO", str(25 * 60)))  # lo schema del database si aggiorna qui
ATTESA_RITORNO = int(os.environ.get("TAKIT_ATTESA_RITORNO", str(15 * 60)))     # la versione di prima riparte come sempre
MINIMO_NUOVA = int(os.environ.get("TAKIT_MINIMO_AGGIORNAMENTO", str(10 * 60)))  # meno di cosi', non si comincia
PAUSA = float(os.environ.get("TAKIT_PAUSA_AGGIORNAMENTO", "10"))
FERMARE = 150                      # secondi per fermare TAK Server e database
VELOCITA_COPIA = 30 << 20          # byte al secondo: una stima prudente, per i conti con il tempo
SPAZIO_IMMAGINI = 6 << 30          # due immagini costruite da capo, con quello che Docker tiene mentre costruisce
MARGINE = 1 << 30
PAUSA_AVVISI = 100 * 60            # gli avvisi per posta tacciono al massimo per tanto, poi tornano da soli
IMMAGINI = (("takit/tak-db", "docker/Dockerfile.hardened-takserver-db", "l'immagine del database"),
            ("takit/takserver", "docker/Dockerfile.hardened-takserver", "l'immagine del TAK Server"))
# Quello che e' di questo server dentro la cartella del pacchetto e passa al pacchetto nuovo. La guida, per Docker:
# i certificati (tak/certs/files) e UserAuthenticationFile.xml; poi la configurazione, e le regole su quanto tenere i
# dati che l'amministratore cambia dalla pagina del TAK Server o dal pulsante "Imposta la conservazione dei dati"
# (conf/retention), con le missioni archiviate (mission-archive). Sono i file che anche l'aggiornamento ufficiale del
# pacchetto di sistema mette da parte e rimette (takserver-package/build.gradle nel sorgente pubblico). Fino alla
# 2.0.0-alfa.50 qui c'era scritto retention/*.yml: in quella cartella il pacchetto tiene solo gli script, e le regole
# sarebbero tornate a "per sempre" a ogni pacchetto nuovo.
DA_PORTARE = ("CoreConfig.xml", "UserAuthenticationFile.xml", "certs/files", "conf/retention/retention-policy.yml",
              "conf/retention/retention-service.yml", "conf/retention/mission-archiving-config.yml", "mission-archive")
# Le altre cose che il TAK Server ha creato lavorando (cartelle o file che nel pacchetto nuovo non ci sono) passano anche
# loro, tranne queste: i registri restano con il pacchetto di prima, e TAKIgniteConfig.xml la versione nuova lo rifa'
# dal suo esempio
MAI_PORTATI = ("logs", "certs", "retention", "TAKIgniteConfig.xml")
RE_ETICHETTA = re.compile(r"^[A-Za-z0-9_][A-Za-z0-9_.-]{0,127}$")


class Errore(Exception):
    pass


class Orologio:
    """Il tempo che resta al pulsante."""

    def __init__(self, secondi: int):
        self.fine = time.monotonic() + secondi

    def restano(self) -> float:
        return self.fine - time.monotonic()


def titolo(testo: str) -> None:
    print(f"\n== {testo}", flush=True)


def ok(testo: str) -> None:
    print(f"  ✔ {testo}", flush=True)


def nota(testo: str) -> None:
    print(f"  {testo}", flush=True)


def avviso(testo: str) -> None:
    print(f"! {testo}", flush=True)


def breve(righe: List[str]) -> None:
    print("\n== In breve", flush=True)
    for r in righe:
        print(r, flush=True)


def maiuscola(testo: str) -> str:
    return testo[:1].upper() + testo[1:]


def minuti(n: int) -> str:
    return "1 minuto" if n == 1 else f"{n} minuti"


def grandezza(n: float) -> str:
    for unita in ("byte", "KB", "MB", "GB"):
        if n < 1024 or unita == "GB":
            return f"{n:.0f} {unita}" if unita == "byte" else f"{n:.1f} {unita}".replace(".", ",")
        n /= 1024
    return ""


def occupa(percorso: str) -> int:
    """Quanto occupa una cartella (o un file), senza seguire i collegamenti."""
    if not os.path.isdir(percorso) or os.path.islink(percorso):
        try:
            return os.lstat(percorso).st_size
        except OSError:
            return 0
    totale = 0
    for dove, _, nomi in os.walk(percorso):
        for n in nomi:
            try:
                totale += os.lstat(os.path.join(dove, n)).st_size
            except OSError:
                pass
    return totale


def togli_tutto(percorso: str) -> None:
    if os.path.isdir(percorso) and not os.path.islink(percorso):
        shutil.rmtree(percorso, ignore_errors=True)
    else:
        attrezzi.togli(percorso)


def leggi(percorso: str) -> str:
    try:
        with open(percorso, encoding="utf-8", errors="replace") as f:
            return f.read().strip()
    except OSError:
        return ""


def scrivi_riga(percorso: str, testo: str) -> None:
    with open(percorso, "w", encoding="utf-8") as f:
        f.write(testo + "\n")


def etichetta_di(cartella: str) -> str:
    """Il nome delle immagini di un pacchetto aperto: di solito il nome del pacchetto; ricostruito, un'etichetta sua."""
    return leggi(os.path.join(cartella, ".etichetta")) or leggi(os.path.join(cartella, ".pacchetto"))


def stima_copia(byte: int) -> int:
    return max(60, byte // VELOCITA_COPIA)


def riserva_per_tornare(byte_db: int) -> int:
    """Quanto tempo deve restare per rimettere tutto com'era: fermare, rimettere il database, riaccendere."""
    return FERMARE + stima_copia(byte_db) + ATTESA_RITORNO + 120


def serve_dopo_la_preparazione(byte_db: int) -> int:
    """Quanto tempo deve restare, a immagini pronte, per cominciare lo scambio."""
    return FERMARE + stima_copia(byte_db) + MINIMO_NUOVA + riserva_per_tornare(byte_db)


class Posto:
    """Dove stanno le cose del TAK Server su questo server."""

    def __init__(self, imp):
        self.imp = imp
        self.radice = os.path.join(imp.dati, MODULO)
        self.aperto = os.path.join(self.radice, "pacchetto-aperto")      # quello in uso (montato in /opt/tak)
        self.nuovo = os.path.join(self.radice, "pacchetto-nuovo")        # quello che si prepara
        self.prima = os.path.join(self.radice, "prima")                  # il punto di ritorno: l'ultima versione buona
        self.tentativo = os.path.join(self.radice, "tentativo")          # la copia di sicurezza dell'aggiornamento in corso
        self.prima_pacchetto = os.path.join(self.prima, "pacchetto")
        self.prima_database = os.path.join(self.prima, "database")
        self.prima_scheda = os.path.join(self.prima, "prima.json")
        self.tolto = os.path.join(self.radice, "pacchetto-tolto")        # quello lasciato tornando indietro, con i registri
        self.diario = os.path.join(self.radice, "aggiornamento.json")
        self.registri = os.path.join(self.radice, "costruzione")
        self.da_riavviare = os.path.join(self.radice, "da-riavviare")
        self.segni_guardia = os.path.join(self.radice, "guardia")
        self.docker = os.environ.get("TAKIT_DOCKER") or imp.docker
        self.segreti = attrezzi.leggi_segreti(imp)

    @staticmethod
    def files(cartella: str) -> str:
        return os.path.join(cartella, "tak", "certs", "files")

    def caricato(self) -> str:
        """Il pacchetto caricato nella console, se il file c'e'."""
        voce = (attrezzi.leggi_json(self.imp.p("pacchetti.json")) or {}).get(MODULO)
        if not (isinstance(voce, dict) and isinstance(voce.get("nome"), str) and voce["nome"].endswith(".zip")
                and "/" not in voce["nome"]):
            return ""
        file = os.path.join(self.radice, "pacchetto", voce["nome"])
        return file if os.path.isfile(file) else ""


# --------------------------------------------------------------------------------------------------------------------
# Docker, il motore, il TAK Server

def docker(posto: Posto, *argomenti: str, attesa: int = 300) -> Tuple[int, str]:
    try:
        r = subprocess.run([posto.docker, *argomenti], capture_output=True, text=True, timeout=attesa)
        return r.returncode, (r.stdout or "") + (r.stderr or "")
    except subprocess.TimeoutExpired:
        return 124, "Docker non ha risposto in tempo"
    except OSError as e:
        return 127, f"impossibile avviare Docker: {e.strerror}"


def stato_contenitore(posto: Posto, contenitore: str) -> str:
    """running, restarting, exited... e "" se il contenitore non c'e'."""
    codice, uscita = docker(posto, "inspect", "-f", "{{.State.Status}}", contenitore, attesa=60)
    return uscita.strip() if codice == 0 else ""


def acceso(posto: Posto, contenitore: str) -> bool:
    return stato_contenitore(posto, contenitore) in ("running", "restarting")


def c_e_l_immagine(posto: Posto, nome: str) -> bool:
    return docker(posto, "image", "inspect", nome, attesa=60)[0] == 0


def rientra(testo: str, posto: Posto) -> None:
    """Le righe di un altro programma, rientrate (le sue "== In breve" non si confondono con la nostra) e senza segreti."""
    for riga in attrezzi.nascondi_segreti(testo, posto.segreti).rstrip("\n").split("\n"):
        if riga.strip():
            print("    " + riga, flush=True)


def lancia_rientrato(posto: Posto, comando: List[str]) -> int:
    """Lancia un programma dello stack e ne mostra le righe man mano."""
    sys.stdout.flush()
    try:
        p = subprocess.Popen(comando, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
    except OSError as e:
        print(f"    ERRORE: impossibile avviare {os.path.basename(comando[1] if len(comando) > 1 else comando[0])}: "
              f"{e.strerror}", flush=True)
        return 127
    for riga in iter(p.stdout.readline, b""):
        rientra(riga.decode("utf-8", "replace"), posto)
    p.stdout.close()
    return p.wait()


def accendi(posto: Posto) -> int:
    """Il TAK Server con quello che c'e' adesso nella cartella in uso, come "Aggiorna l'installazione": il motore
    prepara, rifa' i contenitori con le immagini "corrente" e fa i passi dopo l'accensione."""
    motore = os.environ.get("TAKIT_PROVA_MOTORE") or os.path.join(STRUMENTI, "motore.py")
    return lancia_rientrato(posto, [sys.executable, motore, "modulo", "--fai", "installa", "--modulo", MODULO,
                                    "--impianto", posto.imp.file])


def ferma(posto: Posto) -> bool:
    """Ferma TAK Server e database, in quest'ordine. True se sono fermi tutti e due."""
    for contenitore in (SERVER, DATABASE):
        if acceso(posto, contenitore):
            docker(posto, "stop", "-t", "60", contenitore, attesa=FERMARE)
    return not acceso(posto, SERVER) and not acceso(posto, DATABASE)


def riaccendi_com_era(posto: Posto) -> None:
    """Il TAK Server di prima, cosi' com'era, senza averlo cambiato: si riaccendono i suoi contenitori."""
    for contenitore in (DATABASE, SERVER):
        docker(posto, "start", contenitore, attesa=120)


def versione_che_risponde(posto: Posto) -> str:
    """Chiede al TAK Server che versione e', con il certificato dei moduli. "" se non risponde."""
    files = posto.files(posto.aperto)
    try:
        contesto = ssl.SSLContext(ssl.PROTOCOL_TLS_CLIENT)
        contesto.check_hostname = False     # si parla con 127.0.0.1: conta chi ha firmato il certificato del server
        contesto.verify_mode = ssl.CERT_REQUIRED
        contesto.load_verify_locations(cafile=os.path.join(files, "ca.pem"))
        contesto.load_cert_chain(os.path.join(files, "takit-servizi.pem"), os.path.join(files, "takit-servizi.key"),
                                 password=posto.segreti.get("TAK_CERT_PASSWORD", ""))
        # dopo un riavvio la prima risposta puo' farsi aspettare (servizi/prova-servizi.py): le si da' un minuto
        c = http.client.HTTPSConnection("127.0.0.1", PORTA_API, context=contesto, timeout=60)
        try:
            c.request("GET", "/Marti/api/version")
            r = c.getresponse()
            testo = r.read(4096).decode("utf-8", "replace")
        finally:
            c.close()
    except (OSError, ssl.SSLError, http.client.HTTPException, ValueError):
        return ""
    return testo.strip() if r.status == 200 else ""


def risponde_con(posto: Posto, versione: str) -> Tuple[bool, str]:
    """Il TAK Server risponde con questa versione, e la porta dei dispositivi accetta collegamenti?"""
    detta = versione_che_risponde(posto)
    if not detta:
        return False, f"il TAK Server non risponde sulla porta {PORTA_API}"
    if not pt.stessa_versione(detta, versione):
        return False, f"il TAK Server risponde, ma con la versione \"{detta[:60]}\" e non con la {versione}"
    try:
        socket.create_connection(("127.0.0.1", PORTA_DISPOSITIVI), timeout=5).close()
    except OSError:
        return False, f"il TAK Server risponde, ma la porta dei dispositivi ({PORTA_DISPOSITIVI}) non accetta collegamenti"
    return True, ""


def aspetta_la_versione(posto: Posto, versione: str, fino: float, inizio: float) -> Tuple[bool, str]:
    """Aspetta, fino a "fino", che il TAK Server risponda con la versione voluta. Ogni minuto dice a che punto e'.
    Se il suo contenitore si ferma (e non riparte da solo) non aspetta oltre."""
    detto, fermo = time.monotonic(), 0
    while True:
        pronto, perche = risponde_con(posto, versione)
        if pronto or time.monotonic() >= fino:
            return pronto, perche
        fermo = 0 if acceso(posto, SERVER) else fermo + 1
        if fermo >= 3:
            return False, "il contenitore del TAK Server si è fermato"
        if time.monotonic() - detto >= 60:
            nota(f"attesa in corso ({minuti(int((time.monotonic() - inizio) // 60))}): {perche}")
            detto = time.monotonic()
        time.sleep(max(0.0, min(PAUSA, fino - time.monotonic())))


# --------------------------------------------------------------------------------------------------------------------
# I pezzi del lavoro

def scrivi_il_diario(posto: Posto, diario: dict) -> None:
    attrezzi.scrivi_json(posto.diario, diario, 0o600)


def il_volume(posto: Posto) -> Tuple[str, str]:
    """Il volume con i dati del database e dove sta sul disco del server."""
    codice, uscita = docker(posto, "inspect", "-f", "{{range .Mounts}}{{if eq .Destination \"" + DENTRO_IL_DATABASE +
                            "\"}}{{.Name}}{{end}}{{end}}", DATABASE, attesa=60)
    volume = uscita.strip() if codice == 0 and uscita.strip() else VOLUME_DI_SOLITO
    codice, uscita = docker(posto, "volume", "inspect", "-f", "{{.Mountpoint}}", volume, attesa=60)
    dove = uscita.strip()
    if codice != 0 or not dove.startswith("/") or not os.path.isdir(dove):
        raise Errore(f"dati del database del TAK Server non trovati (volume {volume})")
    return volume, dove


def postgres_dei_dati(dove: str) -> int:
    """La versione principale di PostgreSQL dei dati (il file PG_VERSION, nella cartella o una piu' giu')."""
    candidati = [os.path.join(dove, "PG_VERSION")]
    try:
        candidati += [os.path.join(dove, n, "PG_VERSION") for n in sorted(os.listdir(dove))]
    except OSError:
        pass
    for file in candidati:
        m = re.match(r"\s*(\d+)", leggi(file))
        if m:
            return int(m.group(1))
    return 0


def postgres_dell_immagine(posto: Posto, immagine: str) -> int:
    """Quale PostgreSQL c'e' in un'immagine del database: quella del TAK Server prepara i suoi dati gia' costruendola."""
    _, uscita = docker(posto, "run", "--rm", "--network", "none", "--entrypoint", "/bin/sh", immagine, "-c",
                       f"cat {DENTRO_IL_DATABASE}/PG_VERSION 2>/dev/null || cat {DENTRO_IL_DATABASE}/*/PG_VERSION "
                       "2>/dev/null || ls -d /usr/pgsql-* 2>/dev/null", attesa=180)
    m = re.search(r"(\d+)", uscita)
    return int(m.group(1)) if m else 0


def libero(percorso: str) -> Tuple[int, int]:
    """(spazio libero, disco) della cartella, o della prima cartella sopra di lei che esiste."""
    while percorso and percorso != "/" and not os.path.exists(percorso):
        percorso = os.path.dirname(percorso)
    percorso = percorso or "/"
    return shutil.disk_usage(percorso).free, os.stat(percorso).st_dev


def nomi_in_tak(zip_file: str) -> Set[str]:
    """I nomi che il pacchetto ha nella sua cartella tak/ (solo il primo livello)."""
    with zipfile.ZipFile(zip_file) as z:
        nomi = z.namelist()
    taglio = pt._cima(nomi)
    return {n[taglio + 4:].split("/")[0] for n in nomi if n[taglio:].startswith("tak/") and n[taglio + 4:]}


def da_portare(da_tak: str, nel_nuovo: Set[str]) -> List[str]:
    """Che cosa passa dalla cartella tak/ del pacchetto in uso a quella del pacchetto nuovo."""
    quali = [q for q in DA_PORTARE if os.path.lexists(os.path.join(da_tak, q))]
    vicini = {q.split("/")[0] for q in DA_PORTARE}
    for voce in sorted(os.listdir(da_tak)):
        if voce.startswith(".") or voce in MAI_PORTATI or voce in vicini or voce in nel_nuovo:
            continue
        quali.append(voce)
    return quali


def _uguali(a: str, b: str) -> bool:
    """Lo stesso file (o collegamento) nei due posti: stesso tipo, stessa grandezza, stessa ora di modifica."""
    try:
        x, y = os.lstat(a), os.lstat(b)
    except OSError:
        return False
    if os.path.islink(a) or os.path.islink(b):
        return os.path.islink(a) and os.path.islink(b) and os.readlink(a) == os.readlink(b)
    return x.st_size == y.st_size and int(x.st_mtime) == int(y.st_mtime) and (x.st_mode & 0o7777) == (y.st_mode & 0o7777)


def allinea(sorgente: str, arrivo: str) -> None:
    """Fa di "arrivo" la copia di "sorgente", copiando solo quello che e' cambiato: la seconda volta, a TAK Server fermo,
    e' quasi niente anche con cartelle grandi."""
    if not os.path.isdir(sorgente) or os.path.islink(sorgente):
        if not _uguali(sorgente, arrivo):
            togli_tutto(arrivo)
            os.makedirs(os.path.dirname(arrivo), exist_ok=True)
            shutil.copy2(sorgente, arrivo, follow_symlinks=False)
        return
    if os.path.lexists(arrivo) and (os.path.islink(arrivo) or not os.path.isdir(arrivo)):
        togli_tutto(arrivo)
    os.makedirs(arrivo, exist_ok=True)
    nomi = set(os.listdir(sorgente))
    for n in os.listdir(arrivo):
        if n not in nomi:
            togli_tutto(os.path.join(arrivo, n))
    for n in sorted(nomi):
        allinea(os.path.join(sorgente, n), os.path.join(arrivo, n))
    shutil.copystat(sorgente, arrivo)


def porta(da: str, a: str, quali: List[str]) -> None:
    """Porta quei pezzi dalla cartella tak/ di "da" a quella di "a", al posto di quello che c'e'. Un pezzo creato dal
    TAK Server che nel frattempo non c'e' piu' sparisce anche dall'arrivo."""
    for pezzo in quali:
        sorgente, arrivo = os.path.join(da, "tak", pezzo), os.path.join(a, "tak", pezzo)
        if not os.path.lexists(sorgente):
            if pezzo not in DA_PORTARE:
                togli_tutto(arrivo)
            continue
        allinea(sorgente, arrivo)


def il_paese(cartella: str) -> None:
    """Guida, Appendice B: in cert-metadata.sh il paese e' scritto nel file (come fa l'installazione)."""
    file = os.path.join(cartella, "tak", "certs", "cert-metadata.sh")
    paese = os.environ.get("TAKIT_RISPOSTA_PAESE", "")
    testo = leggi(file)
    if testo and re.fullmatch(r"[A-Z]{2}", paese):
        scrivi_riga(file, re.sub(r"(?m)^COUNTRY=.*$", f"COUNTRY={paese}", testo))


def configura(posto: Posto, cartella: str) -> None:
    """Le parti di servizi/comune.sh che scrivono la configurazione, sulla cartella data: le stesse dell'installazione.
    Lo scrivono a TAK Server acceso, ma non per lui: un "da riavviare" lasciato qui non vale per quello che lavora."""
    c_era = os.path.exists(posto.da_riavviare)
    comandi = ("set -uo pipefail\n"
               f"source {shlex.quote(os.path.join(SERVIZI, 'comune.sh'))}\n"
               f"APERTO={shlex.quote(cartella)}\nFILES=\"$APERTO/tak/certs/files\"\n"
               "dati_dell_autorita || { echo \"ERRORE: $AUT_DIFETTO\"; exit 1; }\n"
               "scrivi_configurazione || exit 1\nscrivi_l_elenco || exit 1\npermessi_del_pacchetto\n")
    r = subprocess.run(["bash", "-c", comandi], capture_output=True, text=True)
    if not c_era:
        attrezzi.togli(posto.da_riavviare)
    rientra((r.stdout or "") + (r.stderr or ""), posto)
    if r.returncode != 0:
        raise Errore("impossibile scrivere la configurazione nel nuovo pacchetto (il motivo è indicato qui sopra)")


def costruisci(posto: Posto, cartella: str, immagine: str, file: str, etichetta: str, detto: str, tempo: float) -> None:
    """Costruisce un'immagine da capo (--pull --no-cache: con gli ultimi aggiornamenti del suo sistema operativo).
    Se si ferma su un guaio noto, corregge il file di costruzione e riprova una volta."""
    os.makedirs(posto.registri, exist_ok=True)
    registro = os.path.join(posto.registri, os.path.basename(immagine) + "-aggiornamento.log")
    comando = [posto.docker, "build", "--progress=plain", "--pull", "--no-cache", "-t", f"{immagine}:{etichetta}",
               "-f", file, "."]
    fine = time.monotonic() + tempo
    troppo = Errore(f"la costruzione di {detto} richiede troppo tempo: non resterebbe il tempo per avviare la nuova versione e, se "
                    "necessario, tornare indietro entro il tempo del pulsante. Di solito la causa è la rete del server, lenta "
                    "in quel momento: riprovare più tardi")

    def prova() -> bool:
        resta = fine - time.monotonic()
        if resta < 60:
            raise troppo
        with open(registro, "w", encoding="utf-8") as f:
            try:
                return subprocess.run(comando, cwd=cartella, stdout=f, stderr=subprocess.STDOUT, timeout=resta,
                                      env=dict(os.environ, DOCKER_BUILDKIT="1")).returncode == 0
            except subprocess.TimeoutExpired:
                raise troppo
            except OSError as e:
                f.write(f"impossibile avviare Docker: {e.strerror}\n")
                return False

    if prova():
        return
    corretti = pt.rimedi(registro, [os.path.join(cartella, file)])
    if corretti:
        nota("la costruzione si è fermata su un problema noto: correzione e nuovo tentativo")
        for c in corretti:
            nota(f"corretto {c}")
        shutil.copy(registro, registro + ".primo-tentativo")
        if prova():
            return
    with open(registro, encoding="utf-8", errors="replace") as f:
        coda = f.readlines()[-40:]
    print(f"  ultime righe della costruzione (il resto è in {registro}):", flush=True)
    rientra("".join(coda), posto)
    raise Errore(f"impossibile costruire {detto}")


def segna_corrente(posto: Posto, etichetta: str) -> bool:
    """Le immagini in uso ("corrente", quelle del file dei servizi) diventano quelle di questa etichetta."""
    tutte = True
    for immagine, _, _ in IMMAGINI:
        if c_e_l_immagine(posto, f"{immagine}:{etichetta}"):
            tutte = docker(posto, "tag", f"{immagine}:{etichetta}", f"{immagine}:corrente")[0] == 0 and tutte
        else:
            tutte = False
    return tutte


def togli_le_immagini(posto: Posto, tenere: Set[str]) -> None:
    """Toglie le immagini del TAK Server dei pacchetti che non servono piu': liberano qualche GB."""
    for immagine, _, _ in IMMAGINI:
        _, uscita = docker(posto, "image", "ls", "--format", "{{.Tag}}", immagine, attesa=60)
        for e in uscita.split():
            if e not in tenere and e not in ("corrente", "<none>") and RE_ETICHETTA.match(e):
                docker(posto, "image", "rm", f"{immagine}:{e}", attesa=120)


def togli_etichetta(posto: Posto, etichetta: str) -> None:
    if etichetta and RE_ETICHETTA.match(etichetta):
        for immagine, _, _ in IMMAGINI:
            docker(posto, "image", "rm", f"{immagine}:{etichetta}", attesa=120)


def rimetti_il_database(copia: str, dove: str) -> None:
    """I dati del database tornano quelli della copia (a database fermo)."""
    for voce in os.listdir(dove):
        togli_tutto(os.path.join(dove, voce))
    r = subprocess.run(["cp", "-a", copia + "/.", dove], capture_output=True, text=True)
    if r.returncode != 0:
        raise Errore(f"impossibile ripristinare i dati del database: {(r.stderr or r.stdout).strip()[:200]}")


def dopo_lo_scambio(posto: Posto) -> None:
    """Quello che valeva per la cartella di prima e non vale per l'altra: un riavvio chiesto, la lettura dei registri."""
    attrezzi.togli(posto.da_riavviare)        # i contenitori rifatti leggono tutto da capo
    for p in ("messaging", "api"):            # i registri ricominciano: la guardia li legge dall'inizio
        attrezzi.togli(os.path.join(posto.segni_guardia, f"{p}.letto"))


class Avvisi:
    """Mentre il TAK Server e' fermo apposta: gli avvisi per posta in pausa, e nessun backup o ripristino insieme."""

    def __init__(self, imp):
        self.imp, self.mia, self.di_prima, self.blocco = imp, 0, None, None

    def apri(self) -> None:
        import copie
        import salute
        if self.imp.copie:
            b = copie.blocco(self.imp)
            try:
                b.__enter__()
            except copie.Occupato:
                raise Errore("un backup o un ripristino sono in corso: riprovare al termine")
            self.blocco = b
        adesso = int(time.time())
        if salute.pausa_fino(self.imp) < adesso + PAUSA_AVVISI:
            self.di_prima = attrezzi.leggi_json(self.imp.p(*salute.PAUSA))
            attrezzi.scrivi_json(self.imp.p(*salute.PAUSA), {"fino": adesso + PAUSA_AVVISI, "da": adesso}, 0o644)
            self.mia = adesso

    def chiudi(self) -> None:
        import salute
        if self.blocco is not None:
            self.blocco.__exit__(None, None, None)
            self.blocco = None
        if self.mia:
            adesso = time.time()
            v = attrezzi.leggi_json(self.imp.p(*salute.PAUSA))
            if isinstance(v, dict) and v.get("da") == self.mia:      # nessuno l'ha cambiata nel frattempo
                prima = self.di_prima
                if isinstance(prima, dict) and isinstance(prima.get("fino"), (int, float)) and prima["fino"] > adesso:
                    attrezzi.scrivi_json(self.imp.p(*salute.PAUSA), prima, 0o644)    # la pausa di chi amministra
                else:
                    attrezzi.togli(self.imp.p(*salute.PAUSA))
            self.mia = 0


def fai_il_backup(posto: Posto) -> str:
    """Un backup dello stack prima di cambiare: lo stesso di "Esegui un backup ora". Restituisce il suo nome ("" se i
    backup su questo server non sono impostati)."""
    imp = posto.imp
    if not imp.copie:
        avviso("Su questo server i backup non sono configurati: l'aggiornamento prosegue, e per tornare indietro resta la "
               "copia del database eseguita a TAK Server fermo.")
        return ""
    titolo("Backup dello stato attuale")
    da = int(time.time()) - 1
    lancia_rientrato(posto, [sys.executable, os.path.join(STRUMENTI, "copie.py"), "copia", "--impianto", imp.file])
    esito = attrezzi.leggi_json(imp.p("copie.json"))
    if not (isinstance(esito, dict) and int(esito.get("quando") or 0) >= da and esito.get("riuscita")
            and isinstance(esito.get("file"), str) and esito["file"]):
        raise Errore("backup preliminare non riuscito (il motivo è qui sopra): senza un backup l'operazione non viene avviata")
    if not esito.get("completa"):
        avviso("Backup incompleto (qui sopra i dati mancanti): l'aggiornamento prosegue, perché per tornare indietro resta "
               "anche la copia del database eseguita a TAK Server fermo.")
    nome = esito["file"]
    return nome[:-len(".tar.gz.gpg")] if nome.endswith(".tar.gz.gpg") else nome


def togli_la_preparazione(posto: Posto, diario: dict) -> None:
    """Un aggiornamento finito prima dello scambio: via il pacchetto nuovo e le sue immagini. Il pacchetto di prima
    dell'aggiornamento precedente resta: si puo' ancora tornare li'."""
    togli_tutto(posto.nuovo)
    a = (diario.get("a") or {}).get("etichetta", "")
    if a and a != etichetta_di(posto.aperto) and a != (diario.get("da") or {}).get("etichetta"):
        togli_etichetta(posto, a)
    attrezzi.togli(posto.diario)


def da_dove_si_torna(posto: Posto, diario: dict) -> str:
    """Un aggiornamento non riuscito torna alla sua copia di sicurezza (tentativo/); "Torna al pacchetto di prima" al
    punto di ritorno (prima/)."""
    return posto.prima if diario.get("modo") == "torna" else posto.tentativo


def punto_di_ritorno(posto: Posto) -> dict:
    """Il punto di ritorno, se c'e' tutto: la scheda (nome, versione, etichetta, quando), altrimenti {}."""
    scheda = attrezzi.leggi_json(os.path.join(posto.prima, "prima.json"))
    if not (isinstance(scheda, dict) and all(isinstance(scheda.get(k), str) and scheda[k]
                                             for k in ("nome", "versione", "etichetta"))
            and os.path.isdir(os.path.join(posto.prima, "pacchetto")) and os.path.isdir(os.path.join(posto.prima, "database"))
            and etichetta_di(os.path.join(posto.prima, "pacchetto")) == scheda["etichetta"]):
        return {}
    return scheda


def promuovi(posto: Posto) -> None:
    """Aggiornamento riuscito: la sua copia di sicurezza (la versione che rispondeva prima) diventa il punto di ritorno,
    al posto di quello vecchio."""
    if os.path.isdir(posto.tentativo):
        togli_tutto(posto.prima)
        os.rename(posto.tentativo, posto.prima)


def detto_del_punto_di_ritorno(posto: Posto) -> str:
    scheda = punto_di_ritorno(posto)
    if not scheda:
        return ("  Un punto di ritorno non c'era e non c'è: si tiene dopo un aggiornamento riuscito. La versione in uso è "
                "quella che funzionava.")
    quando = time.strftime("%d/%m/%Y", time.localtime(int(scheda.get("quando") or 0)))
    return (f"  Il punto di ritorno non è cambiato: è ancora la {scheda['versione']}, con il database del {quando} "
            "(\"Torna al pacchetto di prima\").")


def pulisci_dopo_il_ritorno(posto: Posto, diario: dict) -> None:
    """Tornati indietro, quello che serviva per tornare non serve piu': la copia del tentativo, o il punto di ritorno
    usato da "Torna al pacchetto di prima". Il punto di ritorno resta dopo un tentativo non riuscito. La cartella
    lasciata, con i suoi registri, resta (per il rapporto dell'assistenza) fino al prossimo aggiornamento."""
    togli_tutto(posto.nuovo)
    togli_tutto(da_dove_si_torna(posto, diario))
    a = (diario.get("a") or {}).get("etichetta", "")
    if a and a != etichetta_di(posto.aperto):
        togli_etichetta(posto, a)
    attrezzi.togli(posto.diario)


def torna_a_prima(posto: Posto, verso: dict, diario: dict, orologio: Orologio) -> Tuple[bool, str]:
    """Rimette il TAK Server con il pacchetto e il database di prima (della copia del tentativo, o del punto di ritorno).
    Si puo' rilanciare: ogni passo guarda com'e' adesso. Restituisce (risponde con la versione di prima, perche' no)."""
    base = da_dove_si_torna(posto, diario)
    pacchetto_di_prima, database_di_prima = os.path.join(base, "pacchetto"), os.path.join(base, "database")
    diario["fase"] = "ritorno"
    scrivi_il_diario(posto, diario)
    nota("arresto del TAK Server...")
    if not ferma(posto):
        return False, "impossibile fermare il TAK Server"
    if diario.get("avviato"):
        # la versione nuova e' partita: puo' aver cambiato il database, che torna quello copiato prima dello scambio
        if not os.path.isdir(database_di_prima):
            return False, f"manca la copia precedente del database ({database_di_prima})"
        nota("ripristino dei dati precedenti del database...")
        rimetti_il_database(database_di_prima, diario["dati"])
        ok("database precedente")
    if os.path.isdir(posto.aperto) and etichetta_di(posto.aperto) != verso["etichetta"]:
        togli_tutto(posto.tolto)
        os.rename(posto.aperto, posto.tolto)
    if not os.path.isdir(posto.aperto) and os.path.isdir(pacchetto_di_prima):
        os.rename(pacchetto_di_prima, posto.aperto)
    if not os.path.isdir(posto.aperto) or etichetta_di(posto.aperto) != verso["etichetta"]:
        return False, "cartella del pacchetto precedente non più presente"
    ok(f"pacchetto precedente: {verso['nome']}")
    if not segna_corrente(posto, verso["etichetta"]):
        nota("le immagini precedenti non sono più presenti: vengono rigenerate durante la preparazione (qualche minuto in più)")
    dopo_lo_scambio(posto)
    nota("riavvio del TAK Server...")
    inizio = time.monotonic()
    fino = min(inizio + ATTESA_RITORNO, orologio.fine - 60)
    codice = accendi(posto)
    if codice != 0 and not acceso(posto, SERVER):
        return False, "l'accensione non è riuscita (il motivo è qui sopra)"
    pronto, perche = aspetta_la_versione(posto, verso["versione"], fino, inizio)
    if pronto and codice != 0:
        accendi(posto)        # i passi dopo l'accensione, che prima non avevano trovato il TAK Server pronto
    return pronto, perche


# --------------------------------------------------------------------------------------------------------------------
# I controlli prima di cominciare

def controlla(posto: Posto) -> dict:
    """Tutto quello che si puo' sapere prima di toccare qualcosa. Restituisce il piano, o solleva Errore."""
    imp = posto.imp
    if MODULO not in attrezzi.leggi_installati(imp) or not os.path.isfile(os.path.join(posto.aperto, ".pacchetto")):
        raise Errore("il TAK Server non è installato su questo server: prima va installato dalla sua pagina")
    if os.path.exists(posto.tentativo):
        raise Errore(f"c'è la copia di sicurezza di un aggiornamento ({posto.tentativo}) senza il suo diario: potrebbe "
                     "essere l'unica copia di una versione funzionante, e non viene modificata. Va verificata manualmente: \"Prepara "
                     "un rapporto per l'assistenza\" (pagina Sistema)")
    zip_nuovo = posto.caricato()
    if not zip_nuovo:
        raise Errore("nessun pacchetto caricato: caricare prima quello nuovo, scaricato da tak.gov, nel riquadro "
                     "\"Pacchetto di TAK Server\" di questa pagina")
    da_nome, a_nome = leggi(os.path.join(posto.aperto, ".pacchetto")), os.path.basename(zip_nuovo)[:-len(".zip")]
    da_v, a_v = pt.versione_aperta(posto.aperto), pt.versione_del_pacchetto(zip_nuovo)
    if not pt.chiave(da_v):
        raise Errore("impossibile leggere la versione del pacchetto in uso (tak/version.txt): senza, non si può stabilire se "
                     "quello caricato è più recente")
    if not pt.chiave(a_v):
        raise Errore("impossibile leggere la versione del pacchetto caricato (tak/version.txt): senza, non si può stabilire se è "
                     "più recente di quello in uso")
    if pt.chiave(a_v) < pt.chiave(da_v):
        raise Errore(f"il pacchetto caricato ({a_v}) è più vecchio di quello in uso ({da_v}): un database già aggiornato "
                     "non torna indietro. Per tornare alla versione precedente a un aggiornamento c'è \"Torna al "
                     "pacchetto di prima\"")
    rifai = pt.chiave(a_v) == pt.chiave(da_v)
    try:
        with zipfile.ZipFile(zip_nuovo) as z:
            nomi = z.namelist()
        nel_nuovo = nomi_in_tak(zip_nuovo)
    except (OSError, zipfile.BadZipFile):
        raise Errore("il pacchetto caricato non si apre: caricalo di nuovo")
    taglio = pt._cima(nomi)
    dentro = {n[taglio:] for n in nomi}
    mancano = [f for _, f, _ in IMMAGINI if f not in dentro]
    if mancano:
        raise Errore("il pacchetto caricato non è quello \"hardened\" per Docker: dentro manca " + ", ".join(mancano))
    files = posto.files(posto.aperto)
    if not all(os.path.isfile(os.path.join(files, f)) for f in ("takit-servizi.pem", "takit-servizi.key", "ca.pem")):
        raise Errore("manca il certificato con cui lo stack parla al TAK Server (takit-servizi): senza, dopo non potrei "
                     "controllare che la versione nuova risponda. Prima premere \"Aggiorna l'installazione\" (Manutenzione)")
    # si parte da un TAK Server che funziona: dopo, si deve poter capire se la versione nuova va, e tornare a una che va
    if not (acceso(posto, SERVER) and acceso(posto, DATABASE)):
        raise Errore("il TAK Server non è acceso: si aggiorna solo un TAK Server funzionante, così, se la nuova versione non "
                     "funziona, si torna a una che funziona. Avviarlo, poi riprovare")
    pronto, perche = risponde_con(posto, da_v)
    if not pronto:
        raise Errore(f"prima di cominciare il TAK Server deve rispondere con la sua versione, e invece {perche}: dopo "
                     "l'aggiornamento non potrei capire se la versione nuova va. Prima va sistemato questo")
    volume, dati = il_volume(posto)
    pg = postgres_dei_dati(dati)
    if not pg:
        raise Errore(f"nei dati del database ({dati}) manca la versione di PostgreSQL")
    # lo spazio: mentre si prepara e a TAK Server fermo. Il punto di ritorno resta finche' l'aggiornamento non e' riuscito
    da_tak = os.path.join(posto.aperto, "tak")
    quali = da_portare(da_tak, nel_nuovo)
    db = occupa(dati)
    pacchetto = pt.grandezza_aperto(zip_nuovo) + sum(occupa(os.path.join(da_tak, q)) for q in quali)
    spazio, disco = libero(posto.radice)
    spazio += occupa(posto.nuovo)
    codice, uscita = docker(posto, "info", "-f", "{{.DockerRootDir}}", attesa=60)
    radice_docker = uscita.strip() if codice == 0 and uscita.strip().startswith("/") else ""
    immagini = SPAZIO_IMMAGINI
    if radice_docker:
        spazio_docker, disco_docker = libero(radice_docker)
        if disco_docker != disco:
            immagini = 0
            if spazio_docker < SPAZIO_IMMAGINI:
                raise Errore(f"dove Docker tiene le immagini ({radice_docker}) ci sono {grandezza(spazio_docker)} liberi: "
                             f"per costruire quelle nuove ne servono almeno {grandezza(SPAZIO_IMMAGINI)}. \"Libera spazio "
                             "sul disco\" nella pagina Sistema, poi riprovare")
    if spazio < pacchetto + immagini + MARGINE:
        raise Errore(f"sul disco ci sono {grandezza(spazio)} liberi, e per preparare la versione nuova ne servono "
                     f"{grandezza(pacchetto + immagini + MARGINE)}. \"Libera spazio sul disco\" nella pagina Sistema, "
                     "poi riprovare")
    al_fermo = spazio + occupa(posto.tolto)
    if al_fermo < pacchetto + immagini + db + MARGINE:
        ritorno = punto_di_ritorno(posto)
        raise Errore(f"sul disco ci sono {grandezza(al_fermo)} liberi, e ne servono {grandezza(pacchetto + immagini + db + MARGINE)}: "
                     f"il pacchetto nuovo, le sue immagini e la copia del database ({grandezza(db)}) per tornare indietro"
                     + (f". Il punto di ritorno di adesso (la {ritorno['versione']}, {grandezza(occupa(posto.prima))}) resta "
                        "finché l'aggiornamento non è riuscito" if ritorno else "")
                     + ". \"Libera spazio sul disco\" nella pagina Sistema, poi riprovare; se non basta, il disco va ingrandito")
    if imp.copie:
        import copie
        try:
            with copie.blocco(imp):
                pass
        except copie.Occupato:
            raise Errore("un backup o un ripristino sono in corso: riprovare al termine")
    etichetta = a_nome
    if rifai or a_nome == etichetta_di(posto.aperto):
        etichetta = f"{a_nome[:100]}-r{time.strftime('%Y%m%d%H%M%S')}"
    if not RE_ETICHETTA.match(etichetta):
        raise Errore(f"il nome del pacchetto caricato ({a_nome}) non è valido per le immagini: caricarlo con il nome che "
                     "ha su tak.gov")
    return {"modo": "rifai" if rifai else "aggiorna", "volume": volume, "dati": dati, "postgres": pg, "grandezza_db": db,
            "quali": quali,
            "da": {"nome": da_nome, "versione": da_v, "etichetta": etichetta_di(posto.aperto)},
            "a": {"nome": a_nome, "versione": a_v, "etichetta": etichetta, "zip": zip_nuovo}}


# --------------------------------------------------------------------------------------------------------------------
# "Aggiorna il TAK Server al pacchetto caricato"

def aggiorna(imp) -> int:
    orologio = Orologio(TEMPI["aggiorna"])
    posto = Posto(imp)
    print("== Pacchetto del TAK Server", flush=True)
    if os.path.exists(posto.diario):
        return riprendi(posto, orologio)
    try:
        piano = controlla(posto)
    except Errore as e:
        breve([f"ERRORE: {maiuscola(str(e))}. Nessuna modifica."])
        return 2
    da, a = piano["da"], piano["a"]
    if piano["modo"] == "rifai":
        ok(f"il pacchetto caricato è quello in uso ({da['versione']}): le immagini vengono ricostruite da zero, con gli ultimi "
           "aggiornamenti di sicurezza del loro sistema operativo")
    else:
        ok(f"dalla {da['versione']} alla {a['versione']} (pacchetto {a['nome']})")
    ok(f"risponde la {da['versione']}; database: PostgreSQL {piano['postgres']}, {grandezza(piano['grandezza_db'])}")
    try:
        backup = fai_il_backup(posto)
    except Errore as e:
        breve([f"ERRORE: {maiuscola(str(e))}. Nessuna modifica."])
        return 1
    diario = {"fase": "preparazione", "modo": piano["modo"], "inizio": int(time.time()), "volume": piano["volume"],
              "dati": piano["dati"], "da": da, "a": {k: a[k] for k in ("nome", "versione", "etichetta")},
              "portati": piano["quali"], "avviato": False}
    scrivi_il_diario(posto, diario)

    # 1. Il pacchetto nuovo, accanto a quello in uso, mentre il TAK Server lavora
    titolo("Preparazione, mentre il TAK Server lavora")
    dopo = serve_dopo_la_preparazione(piano["grandezza_db"])
    try:
        togli_tutto(posto.nuovo)
        pt.apri(a["zip"], posto.nuovo)
        scrivi_riga(os.path.join(posto.nuovo, ".pacchetto"), a["nome"])
        scrivi_riga(os.path.join(posto.nuovo, ".etichetta"), a["etichetta"])
        for dove, _, nomi in os.walk(posto.nuovo):
            for n in nomi:
                if n.endswith(".sh"):
                    os.chmod(os.path.join(dove, n), os.stat(os.path.join(dove, n)).st_mode | 0o500)
        ok(f"pacchetto {a['nome']} aperto")
        porta(posto.aperto, posto.nuovo, piano["quali"])
        ok("portati nel pacchetto nuovo: " + ", ".join(piano["quali"]))
        il_paese(posto.nuovo)
        configura(posto, posto.nuovo)
        if orologio.restano() - dopo < 15 * 60:
            raise Errore("non resta abbastanza tempo per costruire le immagini nuove e poi, entro il tempo del pulsante, "
                         "accendere la versione nuova e, se serve, tornare indietro (il backup ci ha messo molto). "
                         "Riprovare; se si ripete, \"Prepara un rapporto per l'assistenza\" (pagina Sistema)")
        for immagine, file, detto in IMMAGINI:
            nota(f"costruzione di {detto} (può richiedere una decina di minuti)...")
            costruisci(posto, posto.nuovo, immagine, file, a["etichetta"], detto, orologio.restano() - dopo)
            ok(f"{detto}: costruita")
        pg_nuovo = postgres_dell_immagine(posto, f"takit/tak-db:{a['etichetta']}")
        if pg_nuovo != piano["postgres"]:
            raise Errore(f"il pacchetto nuovo usa PostgreSQL {pg_nuovo or '(sconosciuto)'} e i dati di questo server sono "
                         f"di PostgreSQL {piano['postgres']}: con un'altra versione principale i dati non si aprono, e "
                         "vanno spostati con un'esportazione. Questo passaggio non è ancora previsto")
        ok(f"stesso PostgreSQL dei dati di adesso ({pg_nuovo})")
        if orologio.restano() < dopo:
            raise Errore("la preparazione ha richiesto troppo tempo: non resterebbe quello per accendere la versione "
                         "nuova e, se necessario, tornare indietro entro il tempo del pulsante. Riprovare più tardi")
    except (Errore, OSError, ValueError, zipfile.BadZipFile) as e:
        togli_la_preparazione(posto, diario)
        breve([f"ERRORE: {maiuscola(str(e))}.",
               "  Il TAK Server non è stato modificato: ha continuato a funzionare con la versione precedente."])
        return 1

    # 2. Lo scambio e l'accensione, a TAK Server fermo
    avvisi = Avvisi(imp)
    try:
        avvisi.apri()
    except Errore as e:
        togli_la_preparazione(posto, diario)
        breve([f"ERRORE: {maiuscola(str(e))}. Il TAK Server non è stato toccato."])
        return 1
    try:
        return _scambia_e_accendi(posto, piano, diario, backup, orologio)
    except Exception as e:  # noqa: BLE001 — un guaio inatteso a meta': prima di tutto si rimette com'era
        return _guaio_inatteso(posto, diario, e, orologio)
    finally:
        avvisi.chiudi()


def _annulla_prima_dello_scambio(posto: Posto, diario: dict, perche: str) -> int:
    togli_tutto(posto.tentativo)
    riaccendi_com_era(posto)
    togli_la_preparazione(posto, diario)
    breve([f"ERRORE: {maiuscola(perche)}.", "  Nessuna modifica: il TAK Server è stato riavviato com'era."])
    return 1


def _scambia_e_accendi(posto: Posto, piano: dict, diario: dict, backup: str, orologio: Orologio) -> int:
    da, a = piano["da"], piano["a"]
    titolo("Scambio, a TAK Server fermo")
    diario["fase"] = "fermo"
    scrivi_il_diario(posto, diario)
    fermo_da = time.monotonic()
    nota("arresto del TAK Server: i telefoni si scollegano e si ricollegano automaticamente al riavvio...")
    if not ferma(posto):
        riaccendi_com_era(posto)
        togli_la_preparazione(posto, diario)
        breve(["ERRORE: impossibile fermare il TAK Server. Nessuna modifica: è rimasto com'era."])
        return 1
    togli_tutto(posto.tolto)             # il tentativo non riuscito dell'altra volta, con i suoi registri
    nota(f"copia dei dati del database ({grandezza(piano['grandezza_db'])}): servono per tornare indietro...")
    parte = os.path.join(posto.tentativo, "database.parte")
    os.makedirs(parte)
    r = subprocess.run(["cp", "-a", piano["dati"] + "/.", parte], capture_output=True, text=True)
    if r.returncode != 0:
        return _annulla_prima_dello_scambio(posto, diario, "impossibile copiare i dati del database "
                                            f"({(r.stderr or r.stdout).strip()[:160]})")
    os.rename(parte, os.path.join(posto.tentativo, "database"))
    ok("copia del database eseguita")
    try:
        # a TAK Server fermo, quello che e' di questo server e' quello definitivo: si riporta nel pacchetto nuovo
        porta(posto.aperto, posto.nuovo, piano["quali"])
        il_paese(posto.nuovo)
        configura(posto, posto.nuovo)
    except (Errore, OSError) as e:
        return _annulla_prima_dello_scambio(posto, diario, str(e))
    diario["fase"] = "scambio"
    scrivi_il_diario(posto, diario)
    os.rename(posto.aperto, os.path.join(posto.tentativo, "pacchetto"))
    os.rename(posto.nuovo, posto.aperto)
    attrezzi.scrivi_json(os.path.join(posto.tentativo, "prima.json"),
                         dict(da, quando=int(time.time()), volume=piano["volume"], verso=a["nome"], backup=backup), 0o600)
    segna_corrente(posto, a["etichetta"])
    dopo_lo_scambio(posto)
    ok(f"in uso il pacchetto {a['nome']}; quello precedente è conservato a parte")

    # 3. L'accensione, e la prova che risponde la versione nuova
    titolo("Accensione")
    diario["fase"], diario["avviato"] = "avvio", True
    scrivi_il_diario(posto, diario)
    inizio = time.monotonic()
    fino = min(inizio + ATTESA_NUOVA, orologio.fine - riserva_per_tornare(piano["grandezza_db"]))
    codice = accendi(posto)
    if codice != 0 and not acceso(posto, SERVER):
        pronto, perche = False, "l'accensione non è riuscita (il motivo è qui sopra)"
    else:
        pronto, perche = aspetta_la_versione(posto, a["versione"], fino, inizio)
    if pronto:
        fermo = max(1, round((time.monotonic() - fermo_da) / 60))
        if codice != 0:
            nota("il TAK Server ha risposto dopo il tempo dell'accensione: finisco i passi dopo l'accensione")
            codice = accendi(posto)
        return _riuscito(posto, piano, backup, fermo, codice)

    # 4. Non risponde come deve: si torna a com'era
    titolo("Ritorno al pacchetto precedente")
    avviso(f"La versione {a['versione']} non è pronta: {perche}. Ripristino del TAK Server allo stato precedente.")
    try:
        tornato, perche_no = torna_a_prima(posto, da, diario, orologio)
    except (Errore, OSError) as e:
        tornato, perche_no = False, str(e)
    if tornato:
        pulisci_dopo_il_ritorno(posto, diario)
        breve([f"ERRORE: la versione {a['versione']} non è ripartita come doveva: {perche}.",
               f"  Il TAK Server è stato ripristinato com'era, con la {da['versione']} e il database precedente: risponde, e i "
               "dispositivi possono collegarsi.",
               detto_del_punto_di_ritorno(posto),
               f"  I registri del tentativo sono in {os.path.join(posto.tolto, 'tak', 'logs')}: prima di riprovare, "
               "\"Prepara un rapporto per l'assistenza\" (pagina Sistema)."])
        return 1
    breve([f"ERRORE: la versione {a['versione']} non si è avviata ({perche}), e il ripristino di quella precedente non è "
           f"riuscito: {perche_no}.",
           "  Premere \"Torna al pacchetto di prima\": riprende dal punto in cui si è fermato. Se non basta, \"Prepara un rapporto "
           "per l'assistenza\" (pagina Sistema)."])
    return 1


def _riuscito(posto: Posto, piano: dict, backup: str, fermo: int, codice: int) -> int:
    da, a = piano["da"], piano["a"]
    promuovi(posto)
    attrezzi.togli(posto.diario)
    togli_tutto(posto.tolto)
    togli_le_immagini(posto, {a["etichetta"], da["etichetta"]})
    ok(f"risponde la {a['versione']}, e la porta dei dispositivi accetta collegamenti")
    if piano["modo"] == "rifai":
        righe = [f"✔ Immagini del TAK Server rifatte dal pacchetto {a['versione']}, con gli ultimi aggiornamenti di "
                 "sicurezza del loro sistema operativo."]
    else:
        righe = [f"✔ Il TAK Server è passato dalla {da['versione']} alla {a['versione']}."]
    righe.append("  Certificati, utenti, configurazione e database restano invariati: sui telefoni non serve alcuna "
                 "operazione.")
    righe.append(f"  È rimasto fermo circa {minuti(fermo)}.")
    if backup:
        righe.append(f"  Backup preliminare eseguito: {backup}.")
    righe.append(f"  Il punto di ritorno adesso è la {da['versione']}, che funzionava, con il database di questo momento: "
                 "se la nuova versione dà problemi, \"Torna al pacchetto di prima\" (Azioni delicate) ripristina quella, e "
                 "quello che arriva da adesso si perde. Occupa "
                 f"{grandezza(occupa(posto.prima))} e cambia solo con il prossimo aggiornamento riuscito.")
    if codice != 0:
        righe.append("! L'ultima parte dell'avvio non è riuscita (motivo qui sopra): premere \"Aggiorna "
                     "l'installazione\" nella Manutenzione del TAK Server.")
    breve(righe)
    return 0


def _guaio_inatteso(posto: Posto, diario: dict, e: Exception, orologio: Orologio) -> int:
    avviso(f"Errore imprevisto: {type(e).__name__}: {str(e)[:200]}. Ripristino del TAK Server allo stato precedente.")
    try:
        tornato, perche = torna_a_prima(posto, diario["da"], diario, orologio)
    except Exception as e2:  # noqa: BLE001
        tornato, perche = False, f"{type(e2).__name__}: {str(e2)[:200]}"
    if tornato:
        pulisci_dopo_il_ritorno(posto, diario)
        breve([f"ERRORE: l'aggiornamento si è fermato per un errore imprevisto ({type(e).__name__}).",
               f"  Il TAK Server è stato ripristinato com'era, con la {diario['da']['versione']}: risponde.",
               detto_del_punto_di_ritorno(posto),
               "  \"Prepara un rapporto per l'assistenza\" (pagina Sistema): l'errore va analizzato."])
        return 1
    breve([f"ERRORE: l'aggiornamento si è fermato per un errore imprevisto ({type(e).__name__}), e il ripristino del TAK "
           f"Server allo stato precedente non è riuscito: {perche}.",
           "  Premere \"Torna al pacchetto di prima\": riprende dal punto in cui si è fermato. Se non basta, \"Prepara un rapporto "
           "per l'assistenza\" (pagina Sistema)."])
    return 1


# --------------------------------------------------------------------------------------------------------------------
# "Torna al pacchetto di prima", e un lavoro interrotto

def torna(imp) -> int:
    """L'ultimo aggiornamento non va bene: si torna a com'era quel giorno, prima dello scambio."""
    orologio = Orologio(TEMPI["torna"])
    posto = Posto(imp)
    print("== Ritorno al pacchetto precedente del TAK Server", flush=True)
    if os.path.exists(posto.diario):
        return riprendi(posto, orologio)
    verso = punto_di_ritorno(posto)
    if not verso:
        breve(["ERRORE: nessun pacchetto precedente a cui tornare: il punto di ritorno viene conservato dopo un aggiornamento "
               "riuscito. Nessuna modifica."])
        return 2
    if MODULO not in attrezzi.leggi_installati(imp) or not os.path.isdir(posto.aperto):
        breve(["ERRORE: il TAK Server non è installato su questo server. Nessuna modifica."])
        return 2
    try:
        volume, dati = il_volume(posto)
    except Errore as e:
        breve([f"ERRORE: {maiuscola(str(e))}. Nessuna modifica."])
        return 2
    adesso = {"nome": leggi(os.path.join(posto.aperto, ".pacchetto")), "versione": pt.versione_aperta(posto.aperto),
              "etichetta": etichetta_di(posto.aperto)}
    quando = time.strftime("%d/%m/%Y alle %H:%M", time.localtime(int(verso.get("quando") or 0)))
    ok(f"dalla {adesso['versione'] or '(sconosciuta)'} alla {verso['versione']}, con il database del {quando}")
    try:
        backup = fai_il_backup(posto)
    except Errore as e:
        breve([f"ERRORE: {maiuscola(str(e))}. Nessuna modifica."])
        return 1
    diario = {"fase": "ritorno", "modo": "torna", "inizio": int(time.time()), "volume": volume, "dati": dati,
              "da": {k: verso[k] for k in ("nome", "versione", "etichetta")}, "a": adesso, "portati": [],
              "avviato": True}
    avvisi = Avvisi(imp)
    try:
        avvisi.apri()
    except Errore as e:
        breve([f"ERRORE: {maiuscola(str(e))}. Nessuna modifica."])
        return 1
    try:
        titolo("Ritorno")
        scrivi_il_diario(posto, diario)
        nota("arresto del TAK Server: i telefoni si scollegano e si ricollegano automaticamente al riavvio...")
        if not ferma(posto):
            raise Errore("impossibile fermare il TAK Server")
        # i certificati fatti dopo l'aggiornamento (programmi, server federati) e gli utenti restano: sono file che il
        # TAK Server di prima legge uguale. La configurazione invece torna quella di prima: quella della versione nuova
        # puo' avere voci che la vecchia non conosce, e allora non partirebbe.
        porta(posto.aperto, posto.prima_pacchetto, ["certs/files", "UserAuthenticationFile.xml"])
        ok("certificati e utenti attuali trasferiti nel pacchetto precedente")
        tornato, perche = torna_a_prima(posto, diario["da"], diario, orologio)
    except (Errore, OSError) as e:
        tornato, perche = False, str(e)
    finally:
        avvisi.chiudi()
    if tornato:
        pulisci_dopo_il_ritorno(posto, diario)
        breve([f"✔ Il TAK Server è tornato alla {verso['versione']}, con il database del {quando}: risponde, e i "
               "dispositivi possono collegarsi.",
               "  Quello che era arrivato dopo quel momento (posizioni, messaggi, missioni, pacchetti) non c'è più"
               + (f": è nel backup {backup}, fatto prima di tornare." if backup else "."),
               "  La configurazione è quella precedente all'aggiornamento: le modifiche successive (per esempio un "
               "server federato aggiunto) vanno ripetute. Certificati e utenti sono quelli di adesso.",
               f"  Il pacchetto caricato resta {adesso['nome']}: per riprovare, \"Aggiorna il TAK Server al pacchetto "
               "caricato\"."])
        return 0
    breve([f"ERRORE: ritorno alla {verso['versione']} non riuscito: {perche}.",
           "  Premere di nuovo \"Torna al pacchetto di prima\": riprende dal punto in cui si è fermato. Se non basta, \"Prepara un "
           "rapporto per l'assistenza\" (pagina Sistema)."])
    return 1


def diario_buono(diario) -> bool:
    return (isinstance(diario, dict) and isinstance(diario.get("dati"), str) and diario["dati"].startswith("/")
            and all(isinstance(diario.get(p), dict) and all(isinstance(diario[p].get(k), str)
                                                            for k in ("nome", "versione", "etichetta"))
                    for p in ("da", "a"))
            and bool(diario["da"]["etichetta"]))


def riprendi(posto: Posto, orologio: Orologio) -> int:
    """Un aggiornamento (o un ritorno) si era interrotto a meta': prima di tutto si sistema quello."""
    diario = attrezzi.leggi_json(posto.diario)
    if not diario_buono(diario):
        breve([f"ERRORE: c'è un aggiornamento del pacchetto interrotto, ma il suo diario ({posto.diario}) non si legge: va "
               "guardato a mano. \"Prepara un rapporto per l'assistenza\" (pagina Sistema)."])
        return 2
    da, a, fase = diario["da"], diario["a"], diario.get("fase")
    quando = time.strftime("%d/%m/%Y alle %H:%M", time.localtime(int(diario.get("inizio") or 0)))
    cosa = "Un ritorno al pacchetto precedente" if diario.get("modo") == "torna" else "Un aggiornamento del pacchetto"
    avviso(f"{cosa} cominciato il {quando} si è interrotto a metà (fase \"{fase}\"): viene prima completato o annullato.")
    if fase == "preparazione":
        togli_la_preparazione(posto, diario)
        breve(["✔ L'aggiornamento si era fermato mentre preparava la versione nuova: il TAK Server non era stato toccato. "
               "Preparazione incompleta rimossa.",
               "  Per riprovare, premere di nuovo \"Aggiorna il TAK Server al pacchetto caricato\"."])
        return 0
    if fase == "avvio" and diario.get("modo") != "torna" and etichetta_di(posto.aperto) == a["etichetta"]:
        pronto, _ = risponde_con(posto, a["versione"])
        if pronto:
            # la versione nuova era partita e risponde: l'aggiornamento e' riuscito, mancava solo la fine
            nota(f"la {a['versione']} risponde: finisco i passi dopo l'accensione...")
            codice = accendi(posto)
            promuovi(posto)
            attrezzi.togli(posto.diario)
            togli_tutto(posto.tolto)
            togli_le_immagini(posto, {a["etichetta"], da["etichetta"]})
            righe = [f"✔ L'aggiornamento alla {a['versione']} si era interrotto dopo l'accensione, ma la versione nuova "
                     "risponde: registrato come riuscito.",
                     f"  Per tornare alla {da['versione']} c'è \"Torna al pacchetto di prima\" (Azioni delicate)."]
            if codice != 0:
                righe.append("! L'ultima parte dell'avvio non è riuscita (motivo qui sopra): premere \"Aggiorna "
                             "l'installazione\" nella Manutenzione del TAK Server.")
            breve(righe)
            return 0
    avvisi = Avvisi(posto.imp)
    try:
        avvisi.apri()
    except Errore as e:
        breve([f"ERRORE: {maiuscola(str(e))}."])
        return 1
    try:
        tornato, perche = torna_a_prima(posto, da, diario, orologio)
    except (Errore, OSError) as e:
        tornato, perche = False, str(e)
    finally:
        avvisi.chiudi()
    if tornato:
        pulisci_dopo_il_ritorno(posto, diario)
        righe = [f"✔ Il TAK Server è com'era prima che cominciasse, con la {da['versione']}"
                 + (" e il database di quel momento" if diario.get("avviato") else "")
                 + ": risponde, e i dispositivi possono collegarsi."]
        if diario.get("modo") != "torna":
            righe.append(detto_del_punto_di_ritorno(posto))
        righe.append("  Per riprovare, premere di nuovo il pulsante.")
        breve(righe)
        return 0
    breve([f"ERRORE: ripristino del TAK Server allo stato precedente non riuscito: {perche}.",
           "  Premere di nuovo il pulsante: riprende dal punto in cui si è fermato. Se non basta, \"Prepara un rapporto per "
           "l'assistenza\" (pagina Sistema)."])
    return 1


def main(argomenti=None) -> int:
    ap = argparse.ArgumentParser(description="Il pacchetto del TAK Server: aggiornarlo e tornare a quello di prima.")
    ap.add_argument("comando", choices=("aggiorna", "torna"))
    ap.add_argument("--impianto", required=True)
    a = ap.parse_args(argomenti)
    try:
        imp = attrezzi.leggi_impianto(a.impianto)
    except ValueError as e:
        print(f"ERRORE: {e}")
        return 2
    return aggiorna(imp) if a.comando == "aggiorna" else torna(imp)


if __name__ == "__main__":
    sys.exit(main())
