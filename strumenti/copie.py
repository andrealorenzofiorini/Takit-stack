#!/usr/bin/env python3
"""Copie di sicurezza dello stack: che cosa copiare lo dicono le schede dei moduli.

Ogni scheda elenca i suoi dati alla voce "dati". Per ogni dato dice dove sta ("percorso", dentro la cartella
dei dati del modulo) oppure come esportarlo ("esporta", un file .sh del modulo, per esempio per un database).
Questo programma li raccoglie tutti, aggiunge il file dell'impianto e quello dei segreti, cifra il pacco e lo
mette nella cartella delle copie (e, se impostato, in un archivio S3 fuori dal server).

Una copia a cui manca anche un solo dato dichiarato e' "incompleta": viene tenuta lo stesso, ma lo si dice
forte, con un'email. Un dato che la scheda dichiara senza dire dove sta conta come mancante.

Uso
  copie.py copia     --impianto FILE    fa una copia adesso (con --da-solo, come la lancia il giro di ogni notte:
                                        se i backup automatici sono spenti, o se su questo server non e' ancora
                                        installato nessun modulo, non fa nulla e non si lamenta)
  copie.py verifica  --impianto FILE    riapre l'ultima copia e controlla che ci sia tutto quello che le schede dichiarano
  copie.py stato     --impianto FILE    dice quando e' stata fatta l'ultima copia riuscita
  copie.py attiva    --impianto FILE    accende i backup automatici di ogni notte
  copie.py disattiva --impianto FILE    li spegne: le copie gia' fatte e le impostazioni restano
  copie.py archivio  --impianto FILE    imposta l'archivio fuori dal server (quattro righe da standard input); lo prova
                                        prima di salvare
  copie.py chiave    --impianto FILE    prepara da scaricare la chiave dei backup (lo lancia la console, con TAKIT_CONSEGNA)
  copie.py elenco    --impianto FILE    i backup che si possono rimettere, qui e nell'archivio fuori dal server
  copie.py rimetti   --impianto FILE    rimette un backup (due righe da standard input: quale, la chiave): vedi ripristino.py
  copie.py scarica   --impianto FILE    prepara da scaricare un backup (una riga da standard input: quale; lo lancia la
                                        console, con TAKIT_CONSEGNA e TAKIT_CONSEGNA_NOME): vedi ripristino.py
  copie.py carica    --impianto FILE    mette tra i backup di questo server quello caricato dalla pagina (lo lancia la
                                        console, con TAKIT_FILE e TAKIT_FILE_NOME): vedi ripristino.py

Nell'archivio fuori dal server le copie stanno in copie/<dominio>/ e ne restano le ultime 30. "verifica" scarica
davvero l'ultima che c'e' li' e la riapre.

Dal 20/11/2026 (inventario formato 2) un backup dice anche con che cosa e' stato fatto: versione dello stack, moduli
installati con le loro versioni, il nome del pacchetto caricato, e porta con se' i file dello stato della console che
servono a rimetterlo (moduli installati, versioni, risposte date all'installazione). I file copiati tengono il loro
proprietario: Node-RED, il portale e il TAK Server leggono i loro dati con un utente loro. Copie e ripristini non si
sovrappongono mai: lavorano uno alla volta (blocco sul file .in-uso nella cartella delle copie).

Nella console il modulo si chiama "Backup" (dal 19/11/2026; prima "Copie di sicurezza"). Dove il profilo lo mette
tra i moduli aggiuntivi si puo' spegnere: nel file dell'impianto la voce "copie" prende "attive": false.

Dal 20/11/2026 (console 2.0.0-alfa.26) un backup si scarica dalla console e si carica dalla console. Quello caricato
sta nella sottocartella "caricati" della cartella delle copie, da solo (uno nuovo prende il suo posto): li' non lo
toccano le copie di ogni notte, che delle loro tengono solo le ultime, e il ripristino lo trova come gli altri.

La chiave che cifra le copie e' il segreto COPIE_CHIAVE_CIFRATURA: senza, una copia non si riapre.
Va conservata anche fuori dal server.
Solo libreria standard di Python, piu' gpg e tar.
"""
import argparse
import contextlib
import fcntl
import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
import tarfile
import tempfile
import time
from typing import Dict, List, Optional, Tuple

import aggiornamenti
import archivio_s3
import misure
import posta
from impianto import (RE_CONTENITORE, RE_SEGRETO_SICURO, Impianto, almeno, ambiente_azione, cambia_segreti, carica_stack,
                      copie_attive, file_sicuro, ha_servizi, in_uso, lancia_e_segui, leggi_installati,
                      leggi_impianto, leggi_json, leggi_segreti, moduli_in_uso, nascondi_segreti, riscrivi, scrivi,
                      scrivi_json, togli)

FILE = ("copie.json",)
RE_NOME_COPIA = re.compile(r"^takit-\d{8}-\d{6}\.tar\.gz\.gpg$")
VECCHIA_ORE = 36
ATTESA_ESPORTA = 30 * 60
# Il formato dell'inventario dentro un backup. Il 2 (20/11/2026) aggiunge con che cosa e' stato fatto (versione dello
# stack, moduli installati e loro versioni, pacchetti caricati) e la cartella impianto/stato: senza, un backup non si
# puo' rimettere su un server nuovo, perche' non si saprebbe che cosa installare e con quali versioni.
INVENTARIO = 2
# I file dello stato della console che un ripristino deve ritrovare: quali moduli erano installati, con quali
# versioni, le risposte date all'installazione (i dati delle autorita' del TAK Server), quale pacchetto era caricato,
# quando e' stata consegnata la chiave dei backup.
STATO_NEL_BACKUP = ("installati.json", "versioni.json", "risposte.json", "pacchetti.json", "chiave-backup.json")
BLOCCO = ".in-uso"         # nella cartella delle copie: chi copia o rimette lo tiene chiuso finche' lavora
CARICATI = "caricati"      # nella cartella delle copie: il backup caricato dalla console (uno solo)


class Occupato(Exception):
    """Un'altra copia, una verifica o un ripristino stanno gia' lavorando."""


@contextlib.contextmanager
def blocco(imp: Impianto):
    """Una copia, una verifica o un ripristino alla volta: una copia fatta mentre un ripristino rimette i dati
    salverebbe un server a meta', e due ripristini insieme si pesterebbero i piedi."""
    os.makedirs(imp.copie["cartella"], mode=0o700, exist_ok=True)
    fd = os.open(os.path.join(imp.copie["cartella"], BLOCCO), os.O_RDWR | os.O_CREAT, 0o600)
    try:
        try:
            fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except OSError:
            raise Occupato()
        yield
    finally:
        os.close(fd)


def versione_della_console(radice: str) -> str:
    """Il numero di versione della console di questo stack ("2.0.0-alfa.23"), letto dal suo file. "" se non si trova."""
    try:
        with open(os.path.join(radice, "console", "takit_console.py"), encoding="utf-8") as f:
            trovato = re.search(r'^VERSIONE = "([0-9A-Za-z.+-]{1,40})"$', f.read(), re.M)
    except OSError:
        return ""
    return trovato.group(1) if trovato else ""


def cartella_del_dato(nome: str) -> str:
    return re.sub(r"[^A-Za-z0-9._-]+", "-", nome).strip("-") or "dato"


def dati_dichiarati(s, imp: Impianto) -> List[dict]:
    """Tutti i dati che le schede dei moduli del profilo dichiarano, uno per riga. Non quelli di un modulo che si
    installa e su questo server non e' installato (un aggiuntivo non scelto): non ha dati da salvare, e il backup non
    deve risultare incompleto per lui."""
    voci = []
    for mid in moduli_in_uso(s, imp):
        m = s.moduli[mid]
        if ha_servizi(m) and not in_uso(s, imp, mid):
            continue
        for d in m["dati"]:
            macchina = almeno(m, 3)
            voci.append({"modulo": mid, "nome": d["nome"], "tipo": d["tipo"], "posto": f"{mid}/{cartella_del_dato(d['nome'])}",
                         "percorso": d.get("percorso") if macchina else None,
                         "esporta": d.get("esporta") if macchina else None})
    return voci


def stesso_proprietario(da: str, a: str) -> None:
    """Il file copiato resta di chi era: Node-RED, il portale, il TAK Server leggono i loro dati con un utente loro, e
    un ripristino che li rimettesse dell'amministratore li fermerebbe. Solo l'amministratore puo' farlo: per gli
    altri (le prove) i file restano di chi copia."""
    try:
        st = os.lstat(da)
        os.lchown(a, st.st_uid, st.st_gid)
    except OSError:
        pass


def copia_albero(sorgente: str, destinazione: str) -> None:
    """Copia una cartella di un modulo acceso, con permessi e proprietari: un file che il programma toglie mentre si
    copia (un file provvisorio di Node-RED o del portale) non ferma il backup, perche' nel backup non serviva."""
    def copia(da: str, a: str) -> None:
        try:
            shutil.copy2(da, a)
        except FileNotFoundError:
            return
        stesso_proprietario(da, a)
    shutil.copytree(sorgente, destinazione, symlinks=True, copy_function=copia)
    # copytree crea le cartelle con i permessi giusti ma come chi copia: il proprietario si rimette dopo
    for radice, cartelle, file in os.walk(sorgente):
        dentro = os.path.relpath(radice, sorgente)
        stesso_proprietario(radice, os.path.normpath(os.path.join(destinazione, dentro)))
        for nome in cartelle + [f for f in file if os.path.islink(os.path.join(radice, f))]:
            stesso_proprietario(os.path.join(radice, nome), os.path.normpath(os.path.join(destinazione, dentro, nome)))


def _peso(percorso: str) -> Tuple[int, int]:
    if os.path.isfile(percorso):
        return 1, os.path.getsize(percorso)
    quanti = byte = 0
    for radice, _, file in os.walk(percorso):
        for f in file:
            p = os.path.join(radice, f)
            if os.path.isfile(p) and not os.path.islink(p):
                quanti, byte = quanti + 1, byte + os.path.getsize(p)
    return quanti, byte


def raccogli(s, imp: Impianto, lavoro: str) -> List[dict]:
    """Mette nella cartella di lavoro ogni dato dichiarato. Restituisce l'inventario, una voce per dato."""
    segreti = leggi_segreti(imp)
    inventario = []
    for v in dati_dichiarati(s, imp):
        destinazione = os.path.join(lavoro, v["posto"])
        voce = {k: v[k] for k in ("modulo", "nome", "tipo", "posto")}
        perche = ""
        if v["percorso"]:
            sorgente = os.path.join(imp.dati, v["modulo"], v["percorso"])
            if not os.path.exists(sorgente):
                perche = f"non c'è {sorgente}"
            else:
                os.makedirs(os.path.dirname(destinazione), exist_ok=True)
                if os.path.isdir(sorgente):
                    copia_albero(sorgente, destinazione)
                else:
                    os.makedirs(destinazione)
                    copiato = shutil.copy2(sorgente, destinazione)
                    stesso_proprietario(sorgente, copiato)
        elif v["esporta"]:
            cartella = s.cartella_di[v["modulo"]]
            file, perche = file_sicuro(cartella, v["esporta"])
            if not perche:
                os.makedirs(destinazione)
                ambiente = ambiente_azione(imp, v["modulo"], cartella, "copie", {"TAKIT_COPIA_CARTELLA": destinazione})
                codice, uscita = lancia_e_segui(["/bin/bash", file], cartella, ambiente, None, ATTESA_ESPORTA)
                righe = [r.strip() for r in nascondi_segreti(uscita, segreti).split("\n") if r.strip()]
                if codice != 0:
                    perche = "l'esportazione non è riuscita: " + (righe[-1] if righe else f"codice {codice}")[:200]
                elif not os.listdir(destinazione):
                    perche = "l'esportazione non ha lasciato nulla"
        else:
            perche = "la scheda non dice dove sta né come esportarlo"
        if perche:
            shutil.rmtree(destinazione, ignore_errors=True)
            voce.update(stato="mancante", perche=perche, file=0, byte=0)
        else:
            quanti, byte = _peso(destinazione)
            voce.update(stato="copiato", perche="", file=quanti, byte=byte)
        inventario.append(voce)
    os.makedirs(os.path.join(lavoro, "impianto", "stato"), exist_ok=True)
    for sorgente, nome in ((imp.file, "impianto.json"), (imp.segreti, "segreti.env")):
        if sorgente and os.path.isfile(sorgente):
            shutil.copy2(sorgente, os.path.join(lavoro, "impianto", nome))
    for nome in STATO_NEL_BACKUP:
        if os.path.isfile(imp.p(nome)):
            shutil.copy2(imp.p(nome), os.path.join(lavoro, "impianto", "stato", nome))
    return inventario


def con_che_cosa(s, imp: Impianto) -> dict:
    """Le voci dell'inventario che dicono con che cosa e' stato fatto il backup: servono a rimetterlo."""
    installati, caricati = leggi_installati(imp), leggi_json(imp.p("pacchetti.json")) or {}
    moduli = {}
    for mid, voce in installati.items():
        m = s.moduli.get(mid)
        if m is None:
            continue
        moduli[mid] = {"versione": aggiornamenti.installata(imp, mid, m) if aggiornamenti.con_versione(m) else "",
                       "acceso": voce.get("acceso", True) is not False}
    pacchetti = {mid: v["nome"] for mid, v in caricati.items()
                 if isinstance(v, dict) and isinstance(v.get("nome"), str) and mid in installati}
    return {"stack": {"versione": versione_della_console(imp.radice), "commit": misure.versione_dello_stack(imp.radice)},
            "installati": moduli, "pacchetti": pacchetti}


def _gpg(argomenti: List[str], chiave: str) -> Optional[str]:
    """Lancia gpg passando la chiave senza scriverla da nessuna parte. Restituisce l'errore, o None."""
    with tempfile.TemporaryDirectory() as casa:
        r = subprocess.run(["gpg", "--homedir", casa, "--batch", "--yes", "--quiet", "--pinentry-mode", "loopback",
                            "--passphrase-fd", "0"] + argomenti, input=(chiave + "\n").encode("utf-8"),
                           capture_output=True)
        subprocess.run(["gpgconf", "--homedir", casa, "--kill", "all"], capture_output=True)
    return None if r.returncode == 0 else r.stderr.decode("utf-8", "replace").strip()[-300:]


def cifra(sorgente: str, destinazione: str, chiave: str) -> Optional[str]:
    return _gpg(["--symmetric", "--cipher-algo", "AES256", "-o", destinazione, sorgente], chiave)


def apri(sorgente: str, destinazione: str, chiave: str) -> Optional[str]:
    return _gpg(["--decrypt", "-o", destinazione, sorgente], chiave)


def copie_presenti(imp: Impianto) -> List[str]:
    try:
        return sorted(n for n in os.listdir(imp.copie["cartella"]) if RE_NOME_COPIA.match(n))
    except OSError:
        return []


def cartella_caricati(imp: Impianto) -> str:
    return os.path.join(imp.copie["cartella"], CARICATI)


def copie_caricate(imp: Impianto) -> List[str]:
    """Il backup caricato dalla console, se c'e' (di solito uno solo)."""
    try:
        return sorted(n for n in os.listdir(cartella_caricati(imp)) if RE_NOME_COPIA.match(n))
    except OSError:
        return []


def _pacchetto_pgp(testa: bytes, da: int) -> Tuple[int, int, int]:
    """Il pacchetto OpenPGP (RFC 4880/9580) che comincia al byte "da": (tipo, dove comincia il contenuto, quanto e'
    lungo; -1 se la lunghezza non e' scritta in testa). (-1, 0, 0) se li' non comincia un pacchetto."""
    if da + 1 >= len(testa) or not testa[da] & 0x80:
        return -1, 0, 0
    b = testa[da]
    if b & 0x40:                                    # intestazione nuova
        tipo, l1 = b & 0x3F, testa[da + 1]
        if l1 < 192:
            return tipo, da + 2, l1
        if l1 < 224:
            return (tipo, da + 3, ((l1 - 192) << 8) + testa[da + 2] + 192) if da + 2 < len(testa) else (-1, 0, 0)
        if l1 == 255:
            return (tipo, da + 6, int.from_bytes(testa[da + 2:da + 6], "big")) if da + 5 < len(testa) else (-1, 0, 0)
        return tipo, da + 2, -1                     # lunghezza a pezzi: va bene solo per i dati cifrati
    tipo, quanti = (b >> 2) & 0x0F, b & 3           # intestazione vecchia (quella che gpg usa per la chiave)
    if quanti == 3:
        return tipo, da + 1, -1
    n = (1, 2, 4)[quanti]
    return (tipo, da + 1 + n, int.from_bytes(testa[da + 1:da + 1 + n], "big")) if da + n < len(testa) else (-1, 0, 0)


def difetto_del_backup(percorso: str) -> str:
    """Perche' un file non sembra un backup dello stack, oppure "". Senza la chiave non si apre: si guarda solo com'e'
    fatto. Un backup e' quello che esce da "gpg --symmetric": prima la chiave della sessione cifrata con una password
    (pacchetto 3), poi i dati cifrati e protetti da modifiche (pacchetto 18, o 20 per i gpg piu' nuovi)."""
    try:
        with open(percorso, "rb") as f:
            testa = f.read(4096)
            grande = os.fstat(f.fileno()).st_size
    except OSError:
        return "illeggibile"
    if testa.startswith(b"-----BEGIN PGP"):
        return "è un file gpg scritto come testo: i backup dello stack sono binari"
    tipo, inizio, lungo = _pacchetto_pgp(testa, 0)
    if tipo != 3 or not 4 <= lungo <= 512 or testa[inizio:inizio + 1] not in (b"\x04", b"\x05", b"\x06"):
        return "non è un file cifrato con una password da gpg, come i backup dello stack"
    dove = inizio + lungo
    while True:                                     # si puo' cifrare per piu' password: altri pacchetti 3
        tipo, inizio, lungo = _pacchetto_pgp(testa, dove)
        if tipo != 3 or lungo < 0:
            break
        dove = inizio + lungo
    if tipo not in (18, 20):
        return "è cifrato con una password, ma i dati dentro non sono protetti come quelli dei backup dello stack"
    if lungo >= 0 and inizio + lungo > grande:
        return "è più corto di quanto indica la sua intestazione: non è arrivato per intero"
    if grande < 64:
        return "è troppo piccolo per essere un backup"
    return ""


def grandezza(n: int) -> str:
    for unita in ("byte", "KB", "MB", "GB"):
        if n < 1024 or unita == "GB":
            return f"{n:.0f} {unita}" if unita == "byte" else f"{n:.1f} {unita}".replace(".", ",")      # all'italiana
        n /= 1024
    return ""


def fai_copia(imp: Impianto, da_solo: bool = False, chiave: Optional[str] = None, bloccato: bool = False) -> int:
    """Fa un backup adesso. "chiave": cifrarlo con questa e non con quella di questo server (la usa il ripristino per
    il backup di prima, quando la chiave scritta e' diversa: dopo, il server usera' quella). "bloccato": chi chiama
    tiene gia' il blocco delle copie."""
    print("== Backup")
    if da_solo and not copie_attive(imp):
        # il giro di ogni notte: dove i backup automatici sono spenti (o mai impostati) non e' un guasto
        print("Backup automatici non attivi su questo server: questa notte non viene eseguito alcun backup.")
        return 0
    if da_solo and not leggi_installati(imp):
        # Un server appena installato non ha niente da salvare. Una copia vuota, per di piu', finirebbe nell'archivio
        # fuori dal server accanto a quelle del server di prima con lo stesso dominio, e sarebbe "l'ultima".
        print("Su questo server non è ancora installato alcun modulo: questa notte non ci sono dati da salvare.")
        return 0
    if not imp.copie:
        print("ERRORE: nel file dell'impianto manca la voce 'copie': destinazione dei backup sconosciuta.")
        return 2
    if bloccato:
        return _fai_copia(imp, chiave)
    try:
        with blocco(imp):
            return _fai_copia(imp, chiave)
    except Occupato:
        if da_solo:
            print("Un ripristino o un altro backup sono in corso: il backup di questa notte viene rimandato alla prossima.")
            return 0
        print("ERRORE: un ripristino o un altro backup sono in corso. Riprovare al termine.")
        return 1


def _fai_copia(imp: Impianto, chiave_scelta: Optional[str]) -> int:
    segreti = leggi_segreti(imp)
    chiave = chiave_scelta or segreti.get("COPIE_CHIAVE_CIFRATURA", "")
    if len(chiave) < 20:
        print("ERRORE: tra i segreti manca COPIE_CHIAVE_CIFRATURA (almeno 20 caratteri): senza, il backup non può essere cifrato.")
        return 2
    s = carica_stack(imp)
    if s.errori:
        print("ERRORE: le schede hanno errori: impossibile stabilire quali dati salvare: " + s.errori[0])
        return 2
    os.makedirs(imp.copie["cartella"], mode=0o700, exist_ok=True)
    adesso = int(time.time())
    nome = time.strftime("takit-%Y%m%d-%H%M%S.tar.gz.gpg", time.localtime(adesso))
    for _ in range(3):
        # due backup nello stesso secondo (quello che il ripristino fa prima di cominciare, subito dopo un altro) avrebbero
        # lo stesso nome, e il secondo prenderebbe il posto del primo, anche nell'archivio fuori dal server
        if not os.path.exists(os.path.join(imp.copie["cartella"], nome)):
            break
        time.sleep(1.05)
        adesso = int(time.time())
        nome = time.strftime("takit-%Y%m%d-%H%M%S.tar.gz.gpg", time.localtime(adesso))
    errore, caricata, vecchie_fuori = None, "", ""
    with tempfile.TemporaryDirectory(dir=imp.copie["cartella"], prefix=".lavoro-") as lavoro:
        pacco = os.path.join(lavoro, "pacco")
        os.makedirs(pacco)
        inventario = raccogli(s, imp, pacco)
        mancanti = [v for v in inventario if v["stato"] == "mancante"]
        with open(os.path.join(pacco, "inventario.json"), "w", encoding="utf-8") as f:
            json.dump(dict({"formato": INVENTARIO, "quando": adesso, "profilo": imp.profilo, "dominio": imp.dominio,
                            "completa": not mancanti}, **con_che_cosa(s, imp), voci=inventario),
                      f, ensure_ascii=False, indent=1)
        for v in inventario:
            if v["stato"] == "copiato":
                print(f"  ✔ {v['modulo']}: {v['nome']} ({v['file']} file, {grandezza(v['byte'])})")
            else:
                print(f"  ! {v['modulo']}: {v['nome']} MANCA: {v['perche']}")
        tar = os.path.join(lavoro, "pacco.tar.gz")
        with tarfile.open(tar, "w:gz") as t:
            t.add(pacco, arcname=".")
        finale = os.path.join(imp.copie["cartella"], nome)
        errore = cifra(tar, finale + ".tmp", chiave)
        if not errore:
            os.chmod(finale + ".tmp", 0o600)
            os.replace(finale + ".tmp", finale)
    if errore:
        print(f"ERRORE: impossibile cifrare il backup: {errore}")
        esito = {"quando": adesso, "riuscita": False, "completa": False, "file": "", "mancanti": [], "perche": "cifratura"}
    else:
        peso = os.path.getsize(finale)
        for vecchia in copie_presenti(imp)[:-imp.copie["tieni"]]:
            os.unlink(os.path.join(imp.copie["cartella"], vecchia))
        a = archivio_di(imp, segreti)
        if a:
            try:
                a.manda(cartella_fuori(imp) + nome, finale)
                caricata = "inviato anche all'archivio esterno"
                vecchie_fuori = togli_le_vecchie_fuori(a, imp)
            except (archivio_s3.Errore, OSError) as e:
                caricata = f"NON inviato all'archivio esterno: {str(e)[:200]}"
        esito = {"quando": adesso, "riuscita": True, "completa": not mancanti, "file": nome, "byte": peso,
                 "mancanti": [f"{v['modulo']}: {v['nome']} ({v['perche']})" for v in mancanti], "fuori": caricata}
    scrivi_json(imp.p(*FILE), esito, 0o644)
    print("\n== In breve")
    problemi = []
    if errore:
        problemi.append("backup non eseguito (cifratura non riuscita)")
    else:
        print(f"✔ Backup {nome} eseguito: {grandezza(peso)}, cifrato, in {imp.copie['cartella']}.")
        if mancanti:
            problemi.append(f"backup INCOMPLETO, mancano {len(mancanti)} dati: "
                            + "; ".join(f"{v['modulo']}: {v['nome']}" for v in mancanti))
        if caricata.startswith("NON"):
            problemi.append(caricata)
        elif caricata:
            print(f"✔ Backup {caricata}.")
            if vecchie_fuori:
                print(f"! {vecchie_fuori[:1].upper()}{vecchie_fuori[1:]}.")
        else:
            print("! Il backup resta solo su questo server: nel file dell'impianto non c'è un archivio esterno.")
    for p in problemi:
        print(f"ERRORE: {p}")
    if problemi and imp.posta:
        dettagli = "\n".join("- " + x for x in esito.get("mancanti", []))
        riuscito, come = posta.manda(imp, f"takit {imp.dominio or ''}: backup da verificare".replace("  ", " "),
                                     "\n".join(problemi) + ("\n\n" + dettagli if dettagli else "") + "\n", segreti)
        print(("✔ avviso mandato: " if riuscito else "! avviso non mandato: ") + come)
    return 1 if problemi else 0


def stato(imp: Impianto) -> int:
    """Il controllo del modulo copie: l'ultima copia e' riuscita, completa e recente?"""
    ultimo = leggi_json(imp.p(*FILE))
    if not isinstance(ultimo, dict) or not ultimo.get("quando"):
        if not leggi_installati(imp):
            print("nessun modulo installato: ancora nessun dato da salvare")
            return 0
        print("nessun backup eseguito finora")
        return 1
    ore = (int(time.time()) - int(ultimo["quando"])) // 3600
    if not ultimo.get("riuscita"):
        print("l'ultimo backup non è riuscito")
        return 1
    if not ultimo.get("completa"):
        print(f"l'ultimo backup è incompleto: mancano {len(ultimo.get('mancanti', []))} dati")
        return 1
    if str(ultimo.get("fuori", "")).startswith("NON"):
        print("l'ultimo backup non è arrivato nell'archivio esterno")
        return 1
    print(f"ultimo backup completo {ore} ore fa")
    return 0 if ore <= VECCHIA_ORE else 1


def accendi_o_spegni(percorso: str, imp: Impianto, accese: bool) -> int:
    """Accende o spegne i backup automatici di ogni notte. Spegnerli non cancella nulla: le copie gia' fatte
    restano, e restano le impostazioni (dove metterle, quante tenerne, l'archivio fuori dal server)."""
    print("== In breve")
    try:
        with open(percorso, encoding="utf-8") as f:
            dati = json.load(f)
        voce = dati.get("copie") if isinstance(dati.get("copie"), dict) else None
        if voce is None and not accese:
            print("✔ I backup automatici erano già disattivati: nessuna modifica.")
            return 0
        if voce is None:
            # un server su cui non sono mai stati impostati: la cartella accanto a quella dei dati, come fa installa.sh
            voce = {"cartella": os.path.join(os.path.dirname(imp.dati.rstrip("/")), "copie")}
        erano_accese = "copie" in dati and voce.get("attive", True) is not False
        if accese:
            voce.pop("attive", None)
        else:
            voce["attive"] = False
        dati["copie"] = voce
        prova = f"{percorso}.prova-{os.getpid()}.json"
        scrivi(prova, json.dumps(dati, ensure_ascii=False, indent=2) + "\n", 0o600)
        try:
            leggi_impianto(prova)
        finally:
            togli(prova)
        riscrivi(percorso, json.dumps(dati, ensure_ascii=False, indent=2) + "\n")
    except (OSError, ValueError) as e:
        print(f"ERRORE: impossibile modificare il file dell'impianto: {str(e)[:200]}. Nessuna modifica.")
        return 1
    if accese:
        print("✔ I backup automatici " + ("erano già attivi." if erano_accese else "sono attivi.")
              + f" Ogni notte lo stack salva i dati dei moduli, cifrati, in {voce['cartella']}.")
        if not voce.get("archivio"):
            print("! I backup restano solo su questo server: un guasto del disco li farebbe perdere. "
                  "L'archivio esterno non è ancora configurato.")
        if not erano_accese:
            print("  Per eseguire subito il primo: \"Esegui un backup ora\".")
    else:
        print("✔ I backup automatici " + ("sono disattivati: da questa notte lo stack non salva più i dati dei moduli."
                                           if erano_accese else "erano già disattivati."))
        print(f"  I backup già eseguiti restano in {voce['cartella']}. \"Esegui un backup ora\" resta disponibile, manualmente.")
        print("! Senza backup, un guasto del disco di questo server comporterebbe la perdita di utenti, certificati e dati dei moduli: "
              "tutti i telefoni andrebbero arruolati da capo.")
    return 0


CAMPI_ARCHIVIO = ("Indirizzo dell'archivio", "Nome del contenitore", "Identificativo della chiave", "Chiave segreta")
PROVA_ARCHIVIO = "takit-prova-di-collegamento.txt"   # fuori da "copie/": non si confonde mai con un backup
TIENI_FUORI = 30                                      # quante copie di questo server tenere nell'archivio fuori dal server
CHIAVE_CONSEGNATA = ("chiave-backup.json",)          # quando la chiave dei backup e' stata consegnata, e quale chiave


def archivio_di(imp: Impianto, segreti: Optional[Dict[str, str]] = None):
    """L'archivio fuori dal server impostato su questo server, oppure None."""
    conf = (imp.copie or {}).get("archivio")
    if not conf:
        return None
    segreti = leggi_segreti(imp) if segreti is None else segreti
    return archivio_s3.Archivio(dict(conf, chiave_id=segreti.get("COPIE_ARCHIVIO_ID", ""),
                                     segreto=segreti.get("COPIE_ARCHIVIO_SEGRETO", "")))


def cartella_fuori(imp: Impianto) -> str:
    """Dove stanno le copie di questo server nell'archivio. Ogni server ha la sua cartella: due server che usano lo
    stesso archivio non si cancellano le copie a vicenda."""
    return archivio_s3.PREFISSO + (re.sub(r"[^A-Za-z0-9.-]", "-", imp.dominio or "") or "server") + "/"


def quando_dal_nome(nome: str) -> str:
    trovato = re.match(r"^takit-(\d{4})(\d{2})(\d{2})-(\d{2})(\d{2})", nome)
    return f"del {trovato[3]}/{trovato[2]}/{trovato[1]} alle {trovato[4]}:{trovato[5]}" if trovato else ""


def copie_fuori(a, imp: Impianto) -> List[str]:
    """I nomi delle copie di questo server che ci sono nell'archivio, dalla piu' vecchia alla piu' recente."""
    dove = cartella_fuori(imp)
    return sorted(n[len(dove):] for n, _ in a.elenco(dove) if n.startswith(dove) and RE_NOME_COPIA.match(n[len(dove):]))


def togli_le_vecchie_fuori(a, imp: Impianto) -> str:
    """Nell'archivio restano le ultime TIENI_FUORI copie di questo server. Tocca solo i file che si chiamano come le
    copie dello stack, e solo nella cartella di questo server. Restituisce una frase se qualcosa non e' andato."""
    try:
        vecchie = copie_fuori(a, imp)[:-TIENI_FUORI]
        for n in vecchie:
            a.cancella(cartella_fuori(imp) + n)
    except (archivio_s3.Errore, OSError) as e:
        return f"i backup vecchi nell'archivio non sono stati rimossi: {str(e)[:160]}"
    return ""


def _controlla_copia(s, imp: Impianto, cifrata: str, chiave: str, lavoro: str) -> Tuple[Optional[str], List[str]]:
    """Riapre una copia cifrata e la confronta con quello che dichiarano le schede.
    Restituisce (perche' non si riapre, oppure None; i dati che mancano)."""
    tar = os.path.join(lavoro, "pacco.tar.gz")
    errore = apri(cifrata, tar, chiave)
    if errore:
        return errore[-200:], []
    dentro = os.path.join(lavoro, "dentro")
    try:
        with tarfile.open(tar, "r:gz") as t:
            try:
                t.extractall(dentro, filter="data")
            except TypeError:      # Python piu' vecchio di 3.12
                t.extractall(dentro)
    except (tarfile.TarError, OSError) as e:
        return f"si apre, ma l'archivio interno è danneggiato ({str(e)[:120]})", []
    inventario = leggi_json(os.path.join(dentro, "inventario.json")) or {}
    voci = {v.get("posto"): v for v in inventario.get("voci", []) if isinstance(v, dict)}
    problemi = []
    for v in dati_dichiarati(s, imp):
        posto = os.path.join(dentro, v["posto"])
        scritta = voci.get(v["posto"], {})
        quanti, byte = _peso(posto) if os.path.exists(posto) else (0, 0)
        # Una cartella che sul server c'e' ma e' vuota (i certificati di Node-RED prima di dargliene uno) e' un dato
        # copiato, non un dato che manca: la copia l'ha scritto cosi' nell'inventario ("copiato", 0 file). Fino alla
        # alfa.47 la verifica la dava per mancante e non passava (visto sul laboratorio con il collaudo, 26/11).
        if quanti == 0 and scritta.get("stato") == "copiato" and scritta.get("file") == 0 and not scritta.get("perche"):
            print(f"  ✔ {v['modulo']}: {v['nome']} (vuoto: sul server non c'erano ancora dati)")
        elif not os.path.exists(posto) or quanti == 0:
            problemi.append(f"{v['modulo']}: {v['nome']}")
            print(f"  ! {v['modulo']}: {v['nome']} NON è nel backup" + (f" ({scritta['perche']})" if scritta.get("perche") else ""))
        elif (quanti, byte) != (scritta.get("file"), scritta.get("byte")):
            problemi.append(f"{v['modulo']}: {v['nome']} (diverso dall'inventario)")
            print(f"  ! {v['modulo']}: {v['nome']} non corrisponde all'inventario")
        else:
            print(f"  ✔ {v['modulo']}: {v['nome']} ({quanti} file, {grandezza(byte)})")
    for nome in ("impianto/impianto.json", "impianto/segreti.env"):
        if not os.path.isfile(os.path.join(dentro, nome)):
            problemi.append(nome)
            print(f"  ! {nome} non è nel backup")
    return None, problemi


def verifica(imp: Impianto) -> int:
    """La prova del nove: riapre l'ultima copia e controlla che ci sia ogni dato che le schede dichiarano. Se c'e'
    un archivio fuori dal server fa lo stesso con l'ultima copia che c'e' li': e' quella che serve se il server si
    perde, e si prova solo scaricandola davvero."""
    print("== Verifica dell'ultimo backup")
    if not imp.copie:
        print("ERRORE: nessun backup da verificare.")
        return 1
    try:
        with blocco(imp):
            return _verifica(imp)
    except Occupato:
        print("ERRORE: un ripristino o un backup sono in corso. Riprovare al termine.")
        return 1


def _verifica(imp: Impianto) -> int:
    presenti = copie_presenti(imp) if imp.copie else []
    if not presenti:
        print("ERRORE: nessun backup da verificare.")
        return 1
    chiave = leggi_segreti(imp).get("COPIE_CHIAVE_CIFRATURA", "")
    s = carica_stack(imp)
    if s.errori:
        print("ERRORE: le schede hanno errori: " + s.errori[0])
        return 2
    ultima = presenti[-1]
    with tempfile.TemporaryDirectory(dir=imp.copie["cartella"], prefix=".verifica-") as lavoro:
        errore, problemi = _controlla_copia(s, imp, os.path.join(imp.copie["cartella"], ultima), chiave, lavoro)
    if errore:
        print(f"\n== In breve\nERRORE: il backup {ultima} non si apre con la chiave di questo server: {errore}")
        return 1
    a, fuori, errore_fuori, problemi_fuori = archivio_di(imp), "", "", []
    if a:
        print("\n== Il backup nell'archivio esterno")
        try:
            nomi = copie_fuori(a, imp)
            if not nomi:
                errore_fuori = "nell'archivio non c'è alcun backup di questo server"
            else:
                fuori = nomi[-1]
                print(f"  download di {fuori}...")
                with tempfile.TemporaryDirectory(dir=imp.copie["cartella"], prefix=".verifica-fuori-") as lavoro:
                    scaricata = os.path.join(lavoro, fuori)
                    a.scarica(cartella_fuori(imp) + fuori, scaricata)
                    errore_fuori, problemi_fuori = _controlla_copia(s, imp, scaricata, chiave, lavoro)
        except (archivio_s3.Errore, OSError) as e:
            errore_fuori = str(e)[:220]
    print("\n== In breve")
    codice = 0
    if problemi:
        print(f"ERRORE: nel backup {ultima} mancano {len(problemi)} dati dichiarati dalle schede: " + "; ".join(problemi))
        codice = 1
    else:
        print(f"✔ Il backup {ultima} si apre e contiene tutti i dati dichiarati dalle schede.")
    if not a:
        if os.environ.get("TAKIT_COLLAUDO") != "1":      # nel collaudo lo ha gia' detto la copia fatta un attimo prima
            print("! Nessun archivio esterno: se il server va perso, si perdono anche i backup.")
    elif errore_fuori:
        print(f"ERRORE: backup nell'archivio esterno{' ' + fuori if fuori else ''} non valido: {errore_fuori}.")
        codice = 1
    elif problemi_fuori:
        print(f"ERRORE: nel backup dell'archivio esterno {fuori} mancano {len(problemi_fuori)} dati: " + "; ".join(problemi_fuori))
        codice = 1
    else:
        print(f"✔ Anche il backup più recente dell'archivio esterno ({fuori}, {quando_dal_nome(fuori)}) è stato scaricato, "
              "si apre ed è completo.")
        if fuori < ultima:
            print(f"! È meno recente dell'ultimo eseguito qui ({quando_dal_nome(ultima)}): l'ultimo non è arrivato nell'archivio esterno.")
    return codice


def imposta_archivio(percorso: str, imp: Impianto, righe: List[str]) -> int:
    """Scrive dove mandare i backup fuori dal server (un archivio S3: Cloudflare R2, Backblaze, ...). Prima lo prova
    davvero: scrive un file piccolo, lo riscarica e lo confronta, lo cancella. Se la prova non riesce non cambia
    niente, cosi' un errore di battitura non toglie un archivio che funzionava. Un backup che resta solo sul server
    non protegge dal guasto piu' probabile: il disco, o il server intero."""
    righe = [r.strip() for r in righe[:len(CAMPI_ARCHIVIO)]]
    print("== In breve")
    if len(righe) < len(CAMPI_ARCHIVIO) or not all(righe):
        print("ERRORE: dati mancanti: servono " + ", ".join(CAMPI_ARCHIVIO).lower() + ".")
        return 2
    indirizzo, contenitore, chiave_id, segreto = righe
    indirizzo = (indirizzo if "://" in indirizzo else "https://" + indirizzo).rstrip("/")
    difetti = []
    if not re.match(r"^https://[A-Za-z0-9.-]{4,120}$", indirizzo):
        difetti.append("Indirizzo dell'archivio: deve avere la forma https://NUMERO-DEL-CONTO.r2.cloudflarestorage.com, senza "
                       "altro dopo (il nome del contenitore va nel suo campo)")
    if not RE_CONTENITORE.match(contenitore):
        difetti.append("Nome del contenitore: lettere minuscole, cifre, punti e trattini, da 3 a 63 caratteri")
    for nome, valore in (("Identificativo della chiave", chiave_id), ("Chiave segreta", segreto)):
        if not RE_SEGRETO_SICURO.match(valore):
            difetti.append(f"{nome}: può contenere solo lettere senza accento, cifre e i segni . _ ~ + = @ : / -")
    if difetti:
        for d in difetti:
            print(f"ERRORE: {d}.")
        print("  Nessuna modifica.")
        return 1
    nuovo = {"indirizzo": indirizzo, "contenitore": contenitore}
    come_era = "resta l'archivio precedente" if (imp.copie or {}).get("archivio") else "i backup restano solo su questo server"
    scritto = f"Prova di collegamento della console takit, {time.strftime('%d/%m/%Y %H:%M')}.\n"
    nota = ""
    with tempfile.TemporaryDirectory(dir=imp.lavoro, prefix=".prova-archivio-") as lavoro:
        mandato, tornato = os.path.join(lavoro, "mandato.txt"), os.path.join(lavoro, "tornato.txt")
        scrivi(mandato, scritto, 0o600)
        try:
            a = archivio_s3.Archivio(dict(nuovo, chiave_id=chiave_id, segreto=segreto))
            a.manda(PROVA_ARCHIVIO, mandato)
            a.scarica(PROVA_ARCHIVIO, tornato)
            with open(tornato, encoding="utf-8", errors="replace") as f:
                if f.read() != scritto:
                    raise archivio_s3.Errore("il file di prova scaricato di nuovo non corrisponde a quello inviato")
        except (archivio_s3.Errore, OSError, ValueError) as e:
            print(f"ERRORE: la prova dell'archivio non è riuscita: {str(e)[:220]}.")
            print("  Cause frequenti: la chiave non può leggere e scrivere in quel contenitore, oppure il nome del contenitore è diverso.")
            print(f"  Nessuna modifica: {come_era}.")
            return 1
        try:
            a.cancella(PROVA_ARCHIVIO)
        except (archivio_s3.Errore, OSError) as e:
            nota = ("! La chiave può scrivere ma non eliminare: nell'archivio è rimasto il file di prova, e i backup vecchi "
                    f"non verranno rimossi ({str(e)[:120]}). Perché lo stack ne conservi solo gli ultimi {TIENI_FUORI}, "
                    "assegnare alla chiave anche il permesso di eliminare.")
    try:
        with open(percorso, encoding="utf-8") as f:
            dati = json.load(f)
        voce = dati.get("copie") if isinstance(dati.get("copie"), dict) else {
            "cartella": os.path.join(os.path.dirname(imp.dati.rstrip("/")), "copie")}
        dati["copie"] = dict(voce, archivio=nuovo)
        di_prova = f"{percorso}.prova-{os.getpid()}.json"
        scrivi(di_prova, json.dumps(dati, ensure_ascii=False, indent=2) + "\n", 0o600)
        try:
            leggi_impianto(di_prova)
        finally:
            togli(di_prova)
        cambia_segreti(imp, {"COPIE_ARCHIVIO_ID": chiave_id, "COPIE_ARCHIVIO_SEGRETO": segreto})
        riscrivi(percorso, json.dumps(dati, ensure_ascii=False, indent=2) + "\n")
    except (OSError, ValueError) as e:
        print(f"ERRORE: la prova è riuscita, ma è stato impossibile salvare le impostazioni: {str(e)[:200]}.")
        return 1
    print(f"✔ Archivio configurato e provato: contenitore {contenitore} su {indirizzo.split('://', 1)[1]} "
          "(un file di prova inviato, scaricato di nuovo ed eliminato).")
    if nota:
        print(nota)
    print(f"  I backup di questo server vanno nella cartella {cartella_fuori(imp)} dell'archivio; lì vengono conservati gli ultimi {TIENI_FUORI}.")
    if dati["copie"].get("attive", True) is False:
        print("  I backup automatici non sono attivi: l'archivio verrà usato dalla loro riattivazione.")
    else:
        print('  Dal prossimo backup una copia cifrata viene inviata anche lì. Per inviarla subito: "Esegui un backup ora".')
    print("  La chiave che cifra i backup è solo su questo server: se non è già stato fatto, scaricarla e conservarla altrove.")
    return 0


def _impronta(chiave: str) -> str:
    return hashlib.sha256(("takit-chiave-backup:" + chiave).encode("utf-8")).hexdigest()[:16]


def chiave_da_conservare(imp: Impianto) -> bool:
    """I backup si fanno, ma la loro chiave non e' mai stata consegnata (o e' cambiata da allora): se si perde il
    server, i backup non si riaprono, nemmeno quelli fuori dal server."""
    if not copie_attive(imp):
        return False
    try:
        chiave = leggi_segreti(imp).get("COPIE_CHIAVE_CIFRATURA", "")
    except OSError:
        return False
    fatto = leggi_json(imp.p(*CHIAVE_CONSEGNATA))
    return bool(chiave) and not (isinstance(fatto, dict) and fatto.get("impronta") == _impronta(chiave))


def consegna_chiave(imp: Impianto) -> int:
    """Prepara, da scaricare una volta sola, la chiave che cifra i backup, con le istruzioni per riaprirli a mano."""
    print("== Chiave dei backup")
    dove = os.environ.get("TAKIT_CONSEGNA", "")
    if not dove:
        print("ERRORE: questo comando lo lancia la console, che prepara il file da scaricare.")
        return 2
    chiave = leggi_segreti(imp).get("COPIE_CHIAVE_CIFRATURA", "")
    if len(chiave) < 20:
        print("ERRORE: tra i segreti manca COPIE_CHIAVE_CIFRATURA: su questo server i backup non si possono cifrare.")
        return 1
    server = imp.dominio or "questo server"
    testo = (f"Chiave dei backup di takit, server {server}\n"
             f"Scaricata dalla console il {time.strftime('%d/%m/%Y alle %H:%M')}.\n\n"
             f"COPIE_CHIAVE_CIFRATURA={chiave}\n\n"
             "CHE COSA È\n"
             "  La chiave con cui sono cifrati tutti i backup di questo server, anche quelli nell'archivio fuori dal server.\n"
             "  Senza, un backup non si riapre. Con questa chiave e un backup si leggono utenti, certificati e password\n"
             "  dei moduli: va custodita come la password più importante.\n\n"
             "DOVE CONSERVARLA\n"
             "  In un gestore di password, oppure stampata e chiusa in un posto sicuro, lontano dal server.\n"
             "  Non inviarla per email e non lasciarla in questa cartella: dopo averla messa al sicuro, eliminare il file.\n\n"
             "COME SI RIAPRE UN BACKUP A MANO (da un computer con gpg)\n"
             "  gpg --decrypt takit-AAAAMMGG-HHMMSS.tar.gz.gpg > backup.tar.gz\n"
             "  Quando gpg chiede la passphrase, inserire la chiave qui sopra: solo la parte dopo il segno =.\n"
             "  tar -xzf backup.tar.gz\n"
             "  Dentro: inventario.json (che cosa c'è), impianto/ (file dell'impianto e dei segreti), una cartella per modulo.\n")
    try:
        scrivi(dove, testo, 0o600)
        scrivi_json(imp.p(*CHIAVE_CONSEGNATA), {"quando": int(time.time()), "impronta": _impronta(chiave)}, 0o600)
    except OSError as e:
        print(f"ERRORE: impossibile preparare il file: {str(e)[:160]}")
        return 1
    print("\n== In breve")
    print("✔ La chiave dei backup è pronta da scaricare, per pochi minuti.")
    print("  Mettila in un gestore di password o stampala, e conservala lontano dal server. Poi cancella il file scaricato.")
    print("  Senza questa chiave i backup non si riaprono, nemmeno quelli fuori dal server.")
    return 0


def main(argomenti=None) -> int:
    ap = argparse.ArgumentParser(description="Copie di sicurezza dello stack.")
    ap.add_argument("comando", choices=("copia", "verifica", "stato", "attiva", "disattiva", "archivio", "chiave",
                                        "elenco", "rimetti", "scarica", "carica"))
    ap.add_argument("--impianto", required=True)
    ap.add_argument("--da-solo", action="store_true",
                    help="il backup di ogni notte: se i backup automatici non sono attivi non fa nulla")
    a = ap.parse_args(argomenti)
    try:
        imp = leggi_impianto(a.impianto)
    except ValueError as e:
        print(f"ERRORE: {e}")
        return 2
    if a.comando in ("elenco", "rimetti", "scarica", "carica"):
        import ripristino                      # qui e non in cima: ripristino.py usa questo file
        if a.comando == "elenco":
            return ripristino.elenca(imp)
        if a.comando == "scarica":
            return ripristino.scarica(imp, sys.stdin.read().split("\n"))
        if a.comando == "carica":
            return ripristino.carica(imp)
        return ripristino.rimetti(a.impianto, imp, sys.stdin.read().split("\n"))
    if a.comando in ("attiva", "disattiva"):
        return accendi_o_spegni(a.impianto, imp, a.comando == "attiva")
    if a.comando == "archivio":
        return imposta_archivio(a.impianto, imp, sys.stdin.read().split("\n"))
    if a.comando == "chiave":
        return consegna_chiave(imp)
    if a.comando == "copia":
        return fai_copia(imp, a.da_solo)
    return {"verifica": verifica, "stato": stato}[a.comando](imp)


if __name__ == "__main__":
    sys.exit(main())
