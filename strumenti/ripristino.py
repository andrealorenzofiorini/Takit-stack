#!/usr/bin/env python3
"""Rimettere un backup: i moduli tornano com'erano quando il backup e' stato fatto.

Lo lanciano i pulsanti della pagina Backup, attraverso copie.py:
  copie.py elenco  --impianto FILE    i backup che si possono rimettere: su questo server, caricato dalla console e
                                      nell'archivio fuori
  copie.py rimetti --impianto FILE    due righe da standard input: quale backup ("ultimo" o il suo nome) e la chiave
  copie.py scarica --impianto FILE    una riga da standard input: quale backup preparare da scaricare (dalla alfa.26)
  copie.py carica  --impianto FILE    il backup caricato dalla pagina, che la console passa in TAKIT_FILE (dalla alfa.26)

Vale per due casi, con lo stesso programma:
- lo stesso server, con i moduli installati (un dato cancellato per sbaglio, un aggiornamento andato male);
- un server nuovo con lo stesso dominio, appena installato con installa.sh, quando quello di prima e' perso: i moduli
  del backup li installa il ripristino, nell'ordine giusto, e poi ci rimette i dati. Il pacchetto del TAK Server va
  caricato prima, dalla console: lo stack non lo conserva (e' di tak.gov).

Come lavora, nell'ordine:
1. trova il backup, lo scarica se sta fuori dal server, lo riapre con la chiave scritta da chi amministra (anche
   sullo stesso server: e' la prova che la chiave conservata altrove e' quella giusta);
2. controlla tutto quello che si puo' controllare prima di toccare qualcosa (dominio, profilo, completezza, versione
   dello stack, moduli che conosce, pacchetto caricato, segreti, spazio sul disco): se qualcosa non va lo dice e non
   cambia niente;
3. se su questo server c'e' qualcosa di installato, fa un backup di com'e' adesso: e' la strada per tornare indietro;
4. mette in pausa gli avvisi per posta: per qualche minuto i moduli sono spenti apposta;
5. rimette i segreti, le versioni e le risposte del backup; le impostazioni scritte a mano (posta, archivio fuori dal
   server, campanello) restano quelle di questo server, se le ha: sono quelle che funzionano adesso;
6. un modulo alla volta, nell'ordine di accensione: se non c'e' lo installa; lo spegne; rimette i suoi dati (cartelle e
   file li rimette questo programma, i database il file "rimetti" della scheda, che carica il database in uno nuovo e
   lo scambia con quello di prima solo se il caricamento e' riuscito); lo reinstalla, cosi' riparte con i dati, i
   segreti e le versioni del backup;
7. riscrive gli indirizzi dei moduli, toglie la pausa degli avvisi, dice com'e' andata.

Un modulo installato qui e non nel backup resta com'e'. Un modulo che non riesce non ferma gli altri: alla fine il
risultato dice che cosa non e' andato e come rimediare.

Solo libreria standard di Python, piu' gpg, tar e i programmi dello stack.
"""
import contextlib
import errno
import glob
import io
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

QUI = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, QUI)
import archivio_s3  # noqa: E402
import copie  # noqa: E402
import piano as piano_degli_ordini  # noqa: E402
import salute  # noqa: E402
from impianto import (RE_SEGRETO_RIGA, RE_SEGRETO_SICURO, Impianto, almeno, ambiente_azione,  # noqa: E402
                      NOMI_CHE_SI_CAMBIANO, RE_NOME_PAGINA,
                      cambia_segreti, carica_stack, federazione_buona, file_sicuro, ha_servizi, lancia_e_segui,
                      leggi_impianto, leggi_installati, leggi_json, leggi_segreti, moduli_in_uso, nascondi_segreti,
                      riscrivi, scrivi, scrivi_json, togli)

RE_QUALE = re.compile(r"^takit-\d{8}-\d{6}$")
FINE_DEL_NOME = ".tar.gz.gpg"
PREFISSO_CHIAVE = "COPIE_CHIAVE_CIFRATURA="
MARGINE = 512 << 20           # spazio libero in piu' di quello che serve, sul disco dei dati
PAUSA_MINUTI = 100            # avvisi per posta in pausa al massimo per tanto: il pulsante dura al massimo 90 minuti
ATTESA_RIMETTI = 45 * 60      # un file "rimetti" (un database grande) non dura piu' di cosi'
# il segno che la prima installazione e' in corso: lo stesso file di takit_console.py
PRIMA_INSTALLAZIONE = ("prima-installazione.json",)
PRIMA = ".prima-del-ripristino"
ELENCATI = 15                 # quanti backup mostrare per posto, i piu' recenti
# Le impostazioni scritte a mano da chi amministra, con i loro segreti. Su questo server, se ci sono, restano: sono quelle
# che funzionano adesso (una chiave della posta cambiata dopo il backup, l'archivio appena impostato per scaricarlo).
SCRITTE_A_MANO = (
    ("la posta", lambda d: bool(d.get("posta")), ("POSTA_UTENTE", "POSTA_PASSWORD")),
    ("l'archivio fuori dal server", lambda d: bool((d.get("copie") or {}).get("archivio")),
     ("COPIE_ARCHIVIO_ID", "COPIE_ARCHIVIO_SEGRETO")),
    ("il campanello della sorveglianza", lambda d: d.get("campanello") is True, ("SORVEGLIANZA_CAMPANELLO",)),
    # ICARO: nell'impianto solo dove sta l'Hub e il ruolo degli utenti; il collegamento vero sta nel database del login
    ("il collegamento di ICARO", lambda d: bool(d.get("icaro")), ()),
)


def chiave_della_versione(v: str) -> Tuple:
    """Per confrontare due versioni della console: "2.0.0-alfa.9" viene prima di "2.0.0-alfa.23", e tutte le
    "alfa" prima della 2.0.0 vera."""
    base, _, prova = (v or "").partition("-")
    numeri = tuple(int(x) for x in re.findall(r"\d+", base))
    if not prova:
        return numeri, (9,)
    ordine = {"alfa": 0, "alpha": 0, "beta": 1, "rc": 2}
    nome = re.match(r"[A-Za-z]*", prova).group(0).lower()
    return numeri, (ordine.get(nome, 0),) + tuple(int(x) for x in re.findall(r"\d+", prova))


def nome_corto(nome: str) -> str:
    return nome[:-len(FINE_DEL_NOME)] if nome.endswith(FINE_DEL_NOME) else nome


def quando(nome: str) -> str:
    return copie.quando_dal_nome(nome)


def rientra(testo: str, nascosti: Dict[str, str], quanto: str = "    ") -> None:
    """Stampa il risultato di un altro programma rientrato: le sue righe "== In breve" non si confondono con quella del
    ripristino, che e' quella che la console mostra in breve."""
    for riga in nascondi_segreti(testo, nascosti).rstrip("\n").split("\n"):
        if riga.strip():
            print(quanto + riga, flush=True)


def lancia_rientrato(comando: List[str], nascosti: Dict[str, str], cartella: str = QUI,
                     ambiente: Optional[Dict[str, str]] = None) -> int:
    """Lancia un programma dello stack e ne mostra le righe man mano, rientrate e senza segreti."""
    sys.stdout.flush()
    try:
        p = subprocess.Popen(comando, cwd=cartella, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE,
                             stderr=subprocess.STDOUT, env=ambiente)
    except OSError as e:
        print(f"    ERRORE: impossibile avviare {os.path.basename(comando[1] if len(comando) > 1 else comando[0])}: "
              f"{e.strerror}")
        return 127
    for riga in iter(p.stdout.readline, b""):
        rientra(riga.decode("utf-8", "replace"), nascosti)
    p.stdout.close()
    return p.wait()


def motore(imp: Impianto, fai: str, mid: str, nascosti: Dict[str, str]) -> int:
    """Il motore che sta accanto a questo programma, su un modulo solo. Gli si dice che lavora per un ripristino: un
    modulo che installa da capo prende la versione annotata dal backup, non quella provata con lo stack di adesso."""
    return lancia_rientrato([sys.executable, os.path.join(QUI, "motore.py"), "modulo", "--fai", fai, "--modulo", mid,
                             "--impianto", imp.file], nascosti, ambiente=dict(os.environ, TAKIT_DAL_BACKUP="1"))


# ---------------------------------------------------------------------------------------------------------------------
# Quali backup ci sono

def backup_qui(imp: Impianto) -> List[Tuple[str, int]]:
    trovati = []
    for n in copie.copie_presenti(imp) if imp.copie else []:
        try:
            trovati.append((n, os.path.getsize(os.path.join(imp.copie["cartella"], n))))
        except OSError:
            pass
    return trovati


def backup_caricati(imp: Impianto) -> List[Tuple[str, int]]:
    """Il backup caricato dalla console (alfa.26): sta in una cartella sua, dove le copie di ogni notte non lo toccano."""
    trovati = []
    for n in copie.copie_caricate(imp) if imp.copie else []:
        try:
            trovati.append((n, os.path.getsize(os.path.join(copie.cartella_caricati(imp), n))))
        except OSError:
            pass
    return trovati


DOVE = {"qui": "su questo server", "caricato": "caricato dalla console", "fuori": "fuori dal server"}


def percorso_del_backup(imp: Impianto, dove: str, nome: str) -> str:
    """Dove sta su questo server un backup scelto con scegli() ("fuori" non sta qui: va scaricato)."""
    return os.path.join(copie.cartella_caricati(imp) if dove == "caricato" else imp.copie["cartella"], nome)


def backup_fuori(imp: Impianto) -> Tuple[List[Tuple[str, int]], str]:
    """I backup di questo dominio nell'archivio fuori dal server, dal piu' vecchio. Restituisce (elenco, errore)."""
    a = copie.archivio_di(imp)
    if not a:
        return [], ""
    dove = copie.cartella_fuori(imp)
    try:
        return sorted((n[len(dove):], b) for n, b in a.elenco(dove)
                      if n.startswith(dove) and copie.RE_NOME_COPIA.match(n[len(dove):])), ""
    except (archivio_s3.Errore, OSError) as e:
        return [], str(e)[:200]


def elenca(imp: Impianto) -> int:
    print("== Backup su questo server")
    qui = backup_qui(imp)
    for n, b in reversed(qui[-ELENCATI:]):
        print(f"  {nome_corto(n)}   {quando(n)}   {copie.grandezza(b)}")
    if not qui:
        print("  nessuno")
    caricati = backup_caricati(imp)
    if caricati:
        print("\n== Backup caricato dalla console")
        for n, b in reversed(caricati):
            print(f"  {nome_corto(n)}   {quando(n)}   {copie.grandezza(b)}")
    fuori, errore = backup_fuori(imp)
    if copie.archivio_di(imp):
        print("\n== Backup nell'archivio fuori dal server")
        for n, b in reversed(fuori[-ELENCATI:]):
            print(f"  {nome_corto(n)}   {quando(n)}   {copie.grandezza(b)}" + ("   (anche qui)" if n in dict(qui) else ""))
        if errore:
            print(f"  ERRORE: l'archivio non risponde: {errore}")
        elif not fuori:
            print("  nessuno")
    print("\n== In breve")
    tutti = sorted(set(n for n, _ in qui) | set(n for n, _ in caricati) | set(n for n, _ in fuori))
    if errore:
        print(f"ERRORE: l'archivio fuori dal server non risponde ({errore[:120]}): qui sopra solo i backup di questo server.")
    if not tutti:
        print("! Nessun backup da ripristinare" + ("." if copie.archivio_di(imp) else
              ": su questo server non ce ne sono, e l'archivio esterno non è configurato. Su un server nuovo, "
              "prima \"Configura l'archivio esterno\" con i dati di quello precedente."))
        return 1 if errore else 0
    ultimo = tutti[-1]
    print(f"✔ {len(qui)} backup su questo server" + (", 1 caricato dalla console" if caricati else "")
          + (f", {len(fuori)} nell'archivio fuori dal server" if copie.archivio_di(imp) else "")
          + f". Il più recente è {nome_corto(ultimo)}, {quando(ultimo)}.")
    print("  Per ripristinarne uno: \"Ripristina un backup\", indicando \"ultimo\" oppure il suo nome (per esempio "
          f"{nome_corto(ultimo)}) e la chiave dei backup.")
    return 1 if errore else 0


def trovati(imp: Impianto) -> Tuple[Dict[str, Tuple[str, int]], List[str]]:
    """Tutti i backup che si possono rimettere o scaricare: nome -> (dove, grandezza). Se lo stesso backup sta in piu'
    posti vale il piu' vicino: su questo server, poi quello caricato dalla console, poi l'archivio fuori dal server."""
    fuori, errore = backup_fuori(imp)
    tutti = {n: ("fuori", b) for n, b in fuori}
    tutti.update({n: ("caricato", b) for n, b in backup_caricati(imp)})
    tutti.update({n: ("qui", b) for n, b in backup_qui(imp)})
    note = [f"l'archivio esterno non risponde ({errore[:120]}): ricerca eseguita solo su questo server"] if errore else []
    return tutti, note


def scegli(imp: Impianto, quale: str, gia_trovati=None) -> Tuple[str, str, str, List[str]]:
    """Quale backup rimettere o scaricare. Restituisce (dove: "qui", "caricato" o "fuori", nome del file, errore, note).
    "gia_trovati": quello che trovati() ha gia' detto (per non chiedere due volte all'archivio fuori dal server)."""
    tutti, note = gia_trovati or trovati(imp)
    if quale == "ultimo":
        if not tutti:
            fuori_detto = copie.archivio_di(imp) and not note
            return "", "", ("non c'è nessun backup: su questo server non ce ne sono"
                            + (", e nell'archivio fuori dal server nemmeno" if fuori_detto else "")
                            + ("" if copie.archivio_di(imp) else ", e l'archivio fuori dal server non è impostato")), note
        nome = max(tutti)
    else:
        nome = quale + FINE_DEL_NOME
        if nome not in tutti:
            return "", "", (f"il backup {quale} non c'è, né su questo server né nell'archivio fuori dal server. "
                            "Quelli che ci sono li mostra \"Mostra i backup\""), note
    return tutti[nome][0], nome, "", note


def quale_scritto(scritto: str) -> str:
    """Quello che l'amministratore ha scritto per dire quale backup: "ultimo", oppure il nome senza la fine (anche se
    l'ha incollato con .tar.gz.gpg in fondo). "" se non si capisce."""
    quale = nome_corto(scritto.strip())
    if quale.lower() in ("ultimo", "l'ultimo", "ultima", "l'ultima"):
        return "ultimo"
    return quale if RE_QUALE.match(quale) else ""


# ---------------------------------------------------------------------------------------------------------------------
# Scaricare un backup dalla console, e caricarne uno (dalla alfa.26)

def scarica(imp: Impianto, righe: List[str]) -> int:
    """Prepara da scaricare un backup ("ultimo" o per nome): da questo server, quello caricato o dall'archivio fuori.
    Lo lancia la console: il file va in TAKIT_CONSEGNA, il suo nome in TAKIT_CONSEGNA_NOME."""
    print("== Backup da scaricare")
    dove_file, dove_nome = os.environ.get("TAKIT_CONSEGNA", ""), os.environ.get("TAKIT_CONSEGNA_NOME", "")
    if not dove_file or not dove_nome:
        print("\n== In breve\nERRORE: questo comando lo lancia la console, che prepara il file da scaricare.")
        return 2
    quale = quale_scritto((righe + [""])[0])
    if not quale:
        print("\n== In breve\nERRORE: indicare \"ultimo\" oppure il nome di un backup, come takit-20261120-034000 (sono elencati in "
              "\"Mostra i backup\").")
        return 2
    if not imp.copie:
        print("\n== In breve\nERRORE: nel file dell'impianto manca la voce 'copie': impossibile sapere dove cercare i backup.")
        return 2
    try:
        with copie.blocco(imp):
            return _scarica(imp, quale, dove_file, dove_nome)
    except copie.Occupato:
        print("\n== In breve\nERRORE: un backup o un ripristino sono in corso. Riprovare al termine.")
        return 1


def _scarica(imp: Impianto, quale: str, dove_file: str, dove_nome: str) -> int:
    tutti, note = trovati(imp)
    dove, nome, errore, _ = scegli(imp, quale, (tutti, note))
    for n in note:
        print(f"! {n[:1].upper()}{n[1:]}.")
    if errore:
        print(f"\n== In breve\nERRORE: {errore[:1].upper()}{errore[1:]}.")
        return 2
    grande = tutti[nome][1]
    print(f"  backup: {nome_corto(nome)}, {quando(nome)}, {copie.grandezza(grande)} ({DOVE[dove]})", flush=True)
    libero = shutil.disk_usage(os.path.dirname(dove_file)).free
    if libero < grande + MARGINE:
        print(f"\n== In breve\nERRORE: spazio su disco insufficiente per prepararlo: servono "
              f"{copie.grandezza(grande + MARGINE)}, liberi {copie.grandezza(libero)}. \"Libera spazio sul disco\", "
              "nella pagina Sistema, poi riprovare.")
        return 1
    try:
        if dove == "fuori":
            print("  download dall'archivio esterno...", flush=True)
            copie.archivio_di(imp).scarica(copie.cartella_fuori(imp) + nome, dove_file)
        else:
            shutil.copyfile(percorso_del_backup(imp, dove, nome), dove_file)
        os.chmod(dove_file, 0o600)
        scrivi(dove_nome, nome + "\n", 0o600)
    except (archivio_s3.Errore, OSError) as e:
        togli(dove_file)
        print(f"\n== In breve\nERRORE: preparazione non riuscita: {str(e)[:200]}")
        return 1
    print("\n== In breve")
    print(f"✔ Il backup {nome_corto(nome)} ({quando(nome)}, {copie.grandezza(grande)}) è pronto da scaricare.")
    print("  È cifrato: senza la chiave dei backup non si apre. Conservalo lontano da questo server, e la chiave in un "
          "posto diverso dal backup.")
    print("  Per ripristinarlo, anche su un server nuovo: \"Carica un backup\", poi \"Ripristina un backup\".")
    return 0


def carica(imp: Impianto) -> int:
    """Mette tra i backup di questo server quello caricato dalla pagina. Lo lancia la console: il file (gia' controllato
    nella grandezza e nell'impronta) e' in TAKIT_FILE, il nome che aveva in TAKIT_FILE_NOME. Qui si controlla che sia
    fatto come un backup dello stack; che cosa c'e' dentro lo controlla "Ripristina un backup", con la chiave."""
    print("== Backup caricato dalla console")
    file, nome = os.environ.get("TAKIT_FILE", ""), os.environ.get("TAKIT_FILE_NOME", "")
    if not file or not os.path.isfile(file):
        print("\n== In breve\nERRORE: questo comando lo lancia la console, con il file caricato dalla pagina.")
        return 2
    if not imp.copie:
        print("\n== In breve\nERRORE: nel file dell'impianto manca la voce 'copie': destinazione dei backup sconosciuta.")
        return 2
    if not copie.RE_NOME_COPIA.match(nome):
        print("\n== In breve\nERRORE: il file deve chiamarsi come lo chiama lo stack, per esempio "
              "takit-20261120-034000.tar.gz.gpg: è lì la data del backup. Se il computer l'ha rinominato (per esempio con "
              "\" (1)\" in fondo), ridagli il suo nome e caricalo di nuovo.")
        return 2
    grande = os.path.getsize(file)
    print(f"  file: {nome}, {copie.grandezza(grande)}, {quando(nome)}", flush=True)
    difetto = copie.difetto_del_backup(file)
    if difetto:
        print(f"\n== In breve\nERRORE: {nome} non sembra un backup dello stack: {difetto}. Il file non è stato conservato.")
        return 2
    try:
        with copie.blocco(imp):
            if nome in copie.copie_presenti(imp):
                print("\n== In breve")
                print(f"✔ Il backup {nome_corto(nome)} è già presente su questo server: non serve caricarlo, e non viene conservato "
                      "due volte.")
                print("  Per ripristinarlo: \"Ripristina un backup\", con il suo nome e la chiave dei backup.")
                return 0
            cartella = copie.cartella_caricati(imp)
            os.makedirs(cartella, mode=0o700, exist_ok=True)
            os.chmod(cartella, 0o700)
            prima = copie.copie_caricate(imp)
            arrivo = os.path.join(cartella, f".{nome}.arrivo")
            shutil.move(file, arrivo)
            os.chmod(arrivo, 0o600)
            os.replace(arrivo, os.path.join(cartella, nome))
            for vecchio in prima:                   # ne resta uno solo: l'ultimo caricato
                if vecchio != nome:
                    togli(os.path.join(cartella, vecchio))
    except copie.Occupato:
        print("\n== In breve\nERRORE: un backup o un ripristino sono in corso: caricarlo di nuovo al termine.")
        return 1
    except OSError as e:
        print(f"\n== In breve\nERRORE: impossibile aggiungerlo ai backup: {str(e)[:200]}")
        return 1
    tolti = [n for n in prima if n != nome]
    print("\n== In breve")
    print(f"✔ Backup {nome_corto(nome)} ({quando(nome)}, {copie.grandezza(grande)}) caricato: sta tra i backup di questo "
          "server.")
    if tolti:
        print(f"  Ha preso il posto di quello caricato prima ({', '.join(nome_corto(n) for n in tolti)}): se ne tiene uno solo.")
    print(f"  Per ripristinarlo: \"Ripristina un backup\", indicando {nome_corto(nome)} e la chiave dei backup del server che "
          "l'ha eseguito.")
    print("  I backup notturni non lo modificano.")
    return 0


# ---------------------------------------------------------------------------------------------------------------------
# Riaprire e controllare

def apri_il_backup(imp: Impianto, dove: str, nome: str, chiave: str, lavoro: str) -> Tuple[str, str]:
    """Scarica (se serve), decifra e apre il backup. I file tengono permessi e proprietari che avevano.
    Restituisce (cartella con il contenuto, errore)."""
    if dove == "fuori":
        file = os.path.join(lavoro, nome)
        print(f"  download di {nome_corto(nome)} dall'archivio esterno...", flush=True)
        try:
            copie.archivio_di(imp).scarica(copie.cartella_fuori(imp) + nome, file)
        except (archivio_s3.Errore, OSError) as e:
            return "", f"impossibile scaricarlo dall'archivio esterno: {str(e)[:200]}"
    else:
        file = percorso_del_backup(imp, dove, nome)
    tar = os.path.join(lavoro, "backup.tar.gz")
    errore = copie.apri(file, tar, chiave)
    if dove == "fuori":
        togli(file)
    if errore:
        if re.search(r"bad session key|bad key|decryption failed", errore, re.I):
            return "", ("la chiave inserita non apre questo backup. Serve quella scaricata con \"Scarica la chiave dei "
                        "backup\" dal server che lo ha eseguito: la parte dopo COPIE_CHIAVE_CIFRATURA=")
        return "", f"il backup non si apre: {errore[-200:]}"
    dentro = os.path.join(lavoro, "dentro")
    os.makedirs(dentro, mode=0o700)
    try:
        with tarfile.open(tar, "r:gz") as t:
            try:
                # "tar" e non "data": proprietari e permessi restano quelli del server che l'ha fatto (i programmi dei
                # moduli leggono i loro dati con un utente loro), ma niente percorsi fuori dalla cartella
                t.extractall(dentro, filter="tar", numeric_owner=True)
            except TypeError:      # Python piu' vecchio di 3.12 senza il filtro
                t.extractall(dentro, numeric_owner=True)
    except (tarfile.TarError, OSError) as e:
        return "", f"si apre, ma l'archivio interno è danneggiato ({str(e)[:160]})"
    finally:
        togli(tar)
    return dentro, ""


def segreti_di(percorso: str) -> Dict[str, str]:
    trovati: Dict[str, str] = {}
    try:
        with open(percorso, encoding="utf-8") as f:
            for riga in f:
                m = RE_SEGRETO_RIGA.match(riga.rstrip("\n"))
                if m:
                    trovati[m.group(1)] = m.group(2)
    except OSError:
        pass
    return trovati


def scritti_a_mano(s) -> set:
    """I segreti che scrive chi amministra (la voce "segreti_forniti" delle schede): non sono dei moduli."""
    return {n for m in s.moduli.values() if almeno(m, 3) for n in m.get("segreti_forniti", [])}


class Piano:
    """Che cosa fara' il ripristino, deciso prima di toccare qualunque cosa."""

    def __init__(self, nome: str, dentro: str, inventario: dict):
        self.nome, self.dentro, self.inventario = nome, dentro, inventario
        self.moduli: List[str] = []           # quelli del backup, nell'ordine di accensione
        self.da_installare: List[str] = []    # quelli che su questo server non sono installati
        self.lasciati: List[str] = []         # installati qui e non nel backup: restano come sono
        self.segreti: Dict[str, str] = {}     # quelli del backup
        self.problemi: List[str] = []         # se ce n'e' anche uno solo, non si tocca niente
        self.avvisi: List[str] = []


def posto_del_dato(p: Piano, mid: str, d: dict) -> str:
    return os.path.join(p.dentro, mid, copie.cartella_del_dato(d["nome"]))


def dove_sta(imp: Impianto, mid: str, d: dict) -> str:
    return os.path.join(imp.dati, mid, d["percorso"])


def controlla_il_backup(s, imp: Impianto, nome: str, dentro: str) -> Piano:
    inv = leggi_json(os.path.join(dentro, "inventario.json"))
    p = Piano(nome, dentro, inv if isinstance(inv, dict) else {})
    breve = nome_corto(nome)
    if not isinstance(inv, dict):
        p.problemi.append(f"nel backup {breve} manca l'inventario: non è un backup dello stack, oppure è danneggiato")
        return p
    if not isinstance(inv.get("formato"), int) or inv["formato"] < 2:
        p.problemi.append(f"il backup {breve} è stato eseguito da una versione dello stack che non supportava ancora il ripristino dei "
                          "backup (fino alla 2.0.0-alfa.22): non indica quali moduli erano installati e con quali versioni. "
                          "Si ripristinano i backup eseguiti da questa versione in poi: per averne uno subito, \"Esegui un backup ora\"")
        return p
    if inv.get("dominio") != imp.dominio:
        p.problemi.append(f"il backup {breve} è del server {inv.get('dominio') or '(senza dominio)'}, questo è "
                          f"{imp.dominio or '(senza dominio)'}: un backup si ripristina solo su un server con lo stesso dominio, "
                          "perché i certificati e gli indirizzi contengono quel nome")
    if inv.get("profilo") != imp.profilo:
        p.problemi.append(f"il backup {breve} è di un server \"{inv.get('profilo')}\", questo è \"{imp.profilo}\"")
    if not inv.get("completa"):
        mancano = [f"{v.get('modulo')}: {v.get('nome')}" for v in inv.get("voci", []) if isinstance(v, dict)
                   and v.get("stato") == "mancante"]
        p.problemi.append(f"il backup {breve} è incompleto (mancano: {'; '.join(mancano) or 'non determinabile'}): ripristinarlo "
                          "lascerebbe alcuni moduli incompleti. Sceglierne un altro con \"Mostra i backup\"")
    fatto_con = str((inv.get("stack") or {}).get("versione") or "")
    questa = copie.versione_della_console(imp.radice)
    if fatto_con and questa and chiave_della_versione(fatto_con) > chiave_della_versione(questa):
        p.problemi.append(f"il backup {breve} è stato eseguito con lo stack {fatto_con}, più recente di questo ({questa}): "
                          "prima aggiornare lo stack (pagina Sistema, \"Aggiorna lo stack all'ultima versione\"), poi riprovare")
    installati_la = inv.get("installati") if isinstance(inv.get("installati"), dict) else {}
    if not installati_la:
        p.problemi.append(f"il backup {breve} non contiene alcun modulo installato: nulla da ripristinare (è il "
                          "backup di un server appena installato?). Sceglierne un altro con \"Mostra i backup\"")
    del_profilo = moduli_in_uso(s, imp)
    sconosciuti = [mid for mid in installati_la if mid not in del_profilo or not ha_servizi(s.moduli[mid])]
    for mid in sconosciuti:
        p.problemi.append(f"nel backup c'è il modulo {mid}, che questo stack non conosce (un'estensione che qui manca?)")
    installati_qui = leggi_installati(imp)
    p.moduli = [mid for mid in piano_degli_ordini.ordine(del_profilo, s.moduli) if mid in installati_la and mid not in sconosciuti]
    p.da_installare = [mid for mid in p.moduli if mid not in installati_qui]
    p.lasciati = [mid for mid in piano_degli_ordini.ordine(del_profilo, s.moduli) if mid in installati_qui and mid not in installati_la]

    # i dati di ogni modulo: ci devono essere, e un dato esportato si deve saper rimettere
    for mid in p.moduli:
        m = s.moduli[mid]
        for d in m["dati"]:
            posto = posto_del_dato(p, mid, d)
            if not os.path.exists(posto):
                p.avvisi.append(f"{m['nome']}: \"{d['nome']}\" non c'è nel backup (fatto con una versione dello stack che "
                                "non lo salvava): resta com'è adesso")
                continue
            if d.get("percorso"):
                if d["tipo"] == "file" and not os.path.isfile(os.path.join(posto, os.path.basename(d["percorso"]))):
                    p.problemi.append(f"{m['nome']}: nel backup \"{d['nome']}\" non è un file")
                elif d["tipo"] != "file" and not os.path.isdir(posto):
                    p.problemi.append(f"{m['nome']}: nel backup \"{d['nome']}\" non è una cartella")
            elif d.get("esporta"):
                rimetti = d.get("rimetti") if almeno(m, 9) else None
                if not rimetti:
                    p.problemi.append(f"{m['nome']}: la scheda non indica come si ripristina \"{d['nome']}\" (manca la voce "
                                      "\"rimetti\"): occorre aggiornare lo stack, o il modulo")
                    continue
                _, perche = file_sicuro(s.cartella_di[mid], rimetti)
                if perche:
                    p.problemi.append(f"{m['nome']}: {perche}")
            else:
                p.problemi.append(f"{m['nome']}: la scheda non dice dove sta \"{d['nome']}\"")

    # il pacchetto da cui si installa un modulo (il TAK Server): deve essere lo stesso del backup
    caricati = leggi_json(imp.p("pacchetti.json")) or {}
    for mid in p.moduli:
        m = s.moduli[mid]
        if not (almeno(m, 3) and isinstance(m.get("pacchetto"), dict)):
            continue
        voluto = (inv.get("pacchetti") or {}).get(mid)
        qui = caricati.get(mid, {}).get("nome") if isinstance(caricati.get(mid), dict) else None
        if voluto and qui != voluto:
            p.problemi.append(f"{m['nome']} nel backup è installato con il pacchetto {voluto}: "
                              + ("su questo server non è ancora caricato" if not qui else f"qui è caricato {qui}")
                              + f". Caricarlo dalla pagina di {m['nome']} (\"Carica {m['pacchetto']['nome']}\"), poi riprovare")

    # i segreti: un modulo gia' installato qui deve avere gli stessi del backup, altrimenti dopo non parte piu'
    p.segreti = segreti_di(os.path.join(dentro, "impianto", "segreti.env"))
    if len(p.segreti.get("COPIE_CHIAVE_CIFRATURA", "")) < 20:
        p.problemi.append("nel backup mancano i segreti dello stack (impianto/segreti.env)")
    for n, v in p.segreti.items():
        if v and not RE_SEGRETO_SICURO.match(v):
            p.problemi.append(f"nel backup il segreto {n} contiene un carattere che il file dei segreti non può tenere")
    attuali, a_mano = leggi_segreti(imp), scritti_a_mano(s)
    for mid in installati_qui:
        m = s.moduli.get(mid)
        if not m:
            continue
        diversi = [n for n in m["segreti"] if n not in a_mano and attuali.get(n) and p.segreti.get(n)
                   and attuali[n] != p.segreti[n]]
        if diversi:
            p.problemi.append(f"{m['nome']} è già installato su questo server con segreti diversi da quelli del backup "
                              f"({', '.join(diversi)}): con quelli del backup non ripartirebbe. Un backup si ripristina sul "
                              "server da cui viene, oppure su un server appena installato e senza moduli: reinstallare il "
                              "sistema operativo, eseguire installa.sh e rispondere sì alla domanda sul ripristino di un backup")
    # lo spazio: i dati, piu' i database caricati accanto a quelli di prima finche' non si scambiano
    byte = sum(int(v.get("byte") or 0) for v in inv.get("voci", []) if isinstance(v, dict))
    try:
        libero = shutil.disk_usage(imp.dati if os.path.isdir(imp.dati) else os.path.dirname(imp.dati)).free
    except OSError:
        libero = 0
    if libero < 2 * byte + MARGINE:
        p.problemi.append(f"spazio insufficiente sul disco dei dati: per ripristinarlo servono almeno {copie.grandezza(2 * byte + MARGINE)}, "
                          f"liberi {copie.grandezza(libero)}")
    for mid in p.lasciati:
        p.avvisi.append(f"{s.moduli[mid]['nome']} è installato qui ma non c'era nel backup: resta com'è. Quello che ha "
                        "creato nel TAK Server o nel login dopo il backup (certificati, utenti) non ci sarà più")
    return p


# ---------------------------------------------------------------------------------------------------------------------
# Rimettere

def metti_in_pausa(imp: Impianto) -> int:
    """Gli avvisi per posta in pausa mentre si lavora. Restituisce il momento in cui la pausa e' stata messa (0 se c'era
    gia' una pausa piu' lunga, messa da chi amministra: quella non si tocca)."""
    adesso = int(time.time())
    fino = adesso + PAUSA_MINUTI * 60
    if salute.pausa_fino(imp) >= fino:
        return 0
    scrivi_json(imp.p(*salute.PAUSA), {"fino": fino, "da": adesso, "chi": "ripristino"}, 0o644)
    return adesso


def togli_la_pausa(imp: Impianto, da: int) -> None:
    v = leggi_json(imp.p(*salute.PAUSA))
    if da and isinstance(v, dict) and v.get("da") == da:
        togli(imp.p(*salute.PAUSA))


def scrivi_l_impianto(percorso: str, dati: dict) -> None:
    """Riscrive il file dell'impianto solo dopo aver controllato che il nuovo si legge."""
    prova = f"{percorso}.prova-{os.getpid()}.json"
    scrivi(prova, json.dumps(dati, ensure_ascii=False, indent=2) + "\n", 0o600)
    try:
        leggi_impianto(prova)
    finally:
        togli(prova)
    riscrivi(percorso, json.dumps(dati, ensure_ascii=False, indent=2) + "\n")


def rimetti_le_impostazioni(s, percorso: str, imp: Impianto, p: Piano) -> List[str]:
    """Segreti, impostazioni e stato della console come nel backup. Restituisce le cose da dire."""
    detto = []
    attuali = leggi_segreti(imp)
    with open(percorso, encoding="utf-8") as f:
        d = json.load(f)
    vecchio = leggi_json(os.path.join(p.dentro, "impianto", "impianto.json")) or {}
    tenuti, presi, da_non_toccare = [], [], set()
    for cosa, c_e, nomi in SCRITTE_A_MANO:
        if c_e(d):
            tenuti.append(cosa)
            da_non_toccare.update(nomi)
        elif c_e(vecchio):
            presi.append(cosa)
            if cosa == "la posta":
                d["posta"] = vecchio["posta"]
            elif cosa == "l'archivio fuori dal server":
                d["copie"] = dict(d.get("copie") or {"cartella": imp.copie["cartella"]}, archivio=vecchio["copie"]["archivio"])
            elif cosa == "il collegamento di ICARO":
                d["icaro"] = vecchio["icaro"]
            else:
                d["campanello"] = True
        else:
            da_non_toccare.update(nomi)
    # La federazione segue il backup: quello che il TAK Server fa davvero (autorita', canali, collegamenti, accesa o spenta)
    # torna con la sua configurazione e i suoi certificati, quindi anche i nomi e le scelte scritti qui vengono da li'.
    if "nucleo-tak" in p.moduli:
        if federazione_buona(vecchio.get("federazione")):
            if d.get("federazione") != vecchio["federazione"]:
                presi.append("la federazione")
            d["federazione"] = vecchio["federazione"]
        elif "federazione" in d:
            d.pop("federazione")
            presi.append("la federazione (nel backup non c'era)")
    # I nomi scelti per le pagine (dalla alfa.28) restano quelli di questo server. Da un backup non tornano da soli: un
    # nome che nel DNS non porta qui lascerebbe la pagina senza certificato (e la console potrebbe non aprirsi piu').
    # Con il nome di fabbrica una pagina si apre sempre; si dice quali erano, per rifarli con "Cambia".
    di_allora = vecchio.get("nomi") if isinstance(vecchio.get("nomi"), dict) else {}
    di_allora = {k: v for k, v in di_allora.items() if k in NOMI_CHE_SI_CAMBIANO and isinstance(v, str) and RE_NOME_PAGINA.match(v)}
    if di_allora and not d.get("nomi"):
        detto.append("! Nel backup c'erano nomi scelti per le pagine (" + ", ".join(
            f"{v} al posto di {k.split('/', 1)[1]}" for k, v in sorted(di_allora.items())) + "): qui le pagine hanno il "
            "nome di fabbrica, che funziona sempre. Per riaverli: Ingresso (Caddy), \"Cambia\" sulla riga della pagina.")
    a_mano = scritti_a_mano(s)
    nuovi = {}
    for n, v in p.segreti.items():
        if not v or n in da_non_toccare or (n in a_mano and attuali.get(n)):
            continue
        if attuali.get(n) != v:
            nuovi[n] = v
    if isinstance(vecchio.get("copie"), dict) and isinstance(vecchio["copie"].get("tieni"), int):
        d["copie"] = dict(d.get("copie") or {"cartella": imp.copie["cartella"]}, tieni=vecchio["copie"]["tieni"])
    if nuovi:
        cambia_segreti(imp, nuovi)
    scrivi_l_impianto(percorso, d)
    if "COPIE_CHIAVE_CIFRATURA" in nuovi:
        detto.append("! Da ora i backup di questo server vengono cifrati con la chiave inserita (quella del backup).")
    if tenuti:
        detto.append("  Restano quelle di questo server: " + ", ".join(tenuti) + ".")
    if presi:
        detto.append("  Dal backup: " + ", ".join(presi) + ".")
    # lo stato della console: versioni e risposte dei moduli del backup, la chiave consegnata
    stato = os.path.join(p.dentro, "impianto", "stato")
    for nome in ("versioni.json", "risposte.json"):
        dal_backup = leggi_json(os.path.join(stato, nome))
        if not isinstance(dal_backup, dict):
            continue
        qui = leggi_json(imp.p(nome))
        qui = dict(qui) if isinstance(qui, dict) else {}
        qui.update({mid: v for mid, v in dal_backup.items() if mid in p.moduli})
        scrivi_json(imp.p(nome), qui, 0o644)
    if os.path.isfile(os.path.join(stato, "chiave-backup.json")):
        consegnata = leggi_json(os.path.join(stato, "chiave-backup.json"))
        if isinstance(consegnata, dict):
            scrivi_json(imp.p(*copie.CHIAVE_CONSEGNATA), consegnata, 0o600)
    return detto


def versione_del_backup(p: Piano, mid: str) -> str:
    dal_backup = leggi_json(os.path.join(p.dentro, "impianto", "stato", "versioni.json"))
    if isinstance(dal_backup, dict) and isinstance(dal_backup.get(mid), str):
        return dal_backup[mid]
    return str(((p.inventario.get("installati") or {}).get(mid) or {}).get("versione") or "")


def usa_la_versione_del_backup(imp: Impianto, p: Piano, mid: str) -> None:
    """Un modulo appena installato dal motore prende la versione provata con lo stack: per i suoi dati serve quella del
    backup (un database di una versione piu' nuova non si apre con una piu' vecchia, e viceversa va aggiornato)."""
    voluta = versione_del_backup(p, mid)
    if not voluta:
        return
    scelte = leggi_json(imp.p("versioni.json"))
    scelte = dict(scelte) if isinstance(scelte, dict) else {}
    if scelte.get(mid) != voluta:
        scrivi_json(imp.p("versioni.json"), dict(scelte, **{mid: voluta}), 0o644)


def sposta(da: str, a: str) -> None:
    """Sposta un file o una cartella tenendo proprietari e permessi, anche tra due dischi diversi."""
    try:
        os.rename(da, a)
        return
    except OSError as e:
        if e.errno != errno.EXDEV:
            raise
    if os.path.isdir(da) and not os.path.islink(da):
        copie.copia_albero(da, a)
        shutil.rmtree(da)
    else:
        shutil.copy2(da, a)
        copie.stesso_proprietario(da, a)
        os.unlink(da)


def togli_del_tutto(percorso: str) -> None:
    if os.path.isdir(percorso) and not os.path.islink(percorso):
        shutil.rmtree(percorso, ignore_errors=True)
    else:
        togli(percorso)


def rimetti_i_dati(s, imp: Impianto, p: Piano, mid: str, nascosti: Dict[str, str]) -> Tuple[str, List[str]]:
    """Rimette i dati di un modulo spento. Prima quelli esportati (i database: e' li' che un guaio e' piu' probabile, e il
    file che li rimette lascia com'era quello di prima), poi cartelle e file. Restituisce (errore, copie di prima)."""
    m, cartella = s.moduli[mid], s.cartella_di[mid]
    for d in m["dati"]:
        posto = posto_del_dato(p, mid, d)
        if not d.get("esporta") or not os.path.exists(posto):
            continue
        print(f"  ripristino di \"{d['nome']}\" (può richiedere qualche minuto)...", flush=True)
        file, _ = file_sicuro(cartella, d["rimetti"])
        ambiente = ambiente_azione(imp, mid, cartella, "copie", {"TAKIT_COPIA_CARTELLA": posto})
        codice, uscita = lancia_e_segui(["/bin/bash", file], cartella, ambiente, None, ATTESA_RIMETTI)
        rientra(uscita, nascosti)
        if codice:
            righe = [r.strip() for r in nascondi_segreti(uscita, nascosti).split("\n") if r.strip()]
            return f"\"{d['nome']}\" non si è rimesso: " + (righe[-1] if righe else f"codice {codice}")[:200], []
    fatti: List[Tuple[str, str]] = []
    try:
        for d in m["dati"]:
            posto = posto_del_dato(p, mid, d)
            if not d.get("percorso") or not os.path.exists(posto):
                continue
            bersaglio = dove_sta(imp, mid, d)
            # come lo mette nel backup copie.raccogli: un file dentro la sua cartella, una cartella com'e'
            sorgente = os.path.join(posto, os.path.basename(d["percorso"])) if d["tipo"] == "file" else posto
            prima = bersaglio + PRIMA
            togli_del_tutto(prima)
            os.makedirs(os.path.dirname(bersaglio), exist_ok=True)
            c_era = os.path.lexists(bersaglio)
            if c_era:
                os.rename(bersaglio, prima)
            fatti.append((bersaglio, prima if c_era else ""))
            sposta(sorgente, bersaglio)
            print(f"  ✔ \"{d['nome']}\" rimesso", flush=True)
    except OSError as e:
        # si rimette com'era: un modulo con meta' dati del backup e meta' di adesso sarebbe peggio di tutti e due
        for bersaglio, prima in reversed(fatti):
            togli_del_tutto(bersaglio)
            if prima and os.path.lexists(prima):
                os.rename(prima, bersaglio)
        return f"i file non si sono rimessi ({e.strerror or e}): sono rimasti quelli di prima", []
    return "", [prima for _, prima in fatti if prima]


ATTESA_FINALE = 180      # secondi: quanto si aspetta, alla fine, un modulo che non risponde (TAKIT_ATTESA_FINALE)


def controllo_finale(s, imp: Impianto, moduli: List[str]) -> Dict[str, str]:
    """Dopo l'ultimo modulo: quelli rimessi rispondono ancora? Restituisce {modulo: perche' no}.

    Ogni modulo viene provato appena riacceso, ma quello che succede dopo puo' fermarne uno gia' provato. Laboratorio,
    26/11/2026: la rete radio, installata per quinta, ha riavviato per errore tutti i contenitori; il database del TAK
    Server non e' ripartito e il ripristino ha detto "✔" lo stesso. La misura e' quella della sorveglianza, con il
    controllo in piu' di ogni modulo (per il TAK Server: il database visto da dentro)."""
    try:
        attesa = float(os.environ.get("TAKIT_ATTESA_FINALE", ATTESA_FINALE))
    except ValueError:
        attesa = ATTESA_FINALE
    fine = time.time() + attesa
    while True:
        fermi: Dict[str, str] = {}
        for mid in moduli:
            try:
                esito = salute.misura(s, imp, mid)
            except Exception as e:  # una misura che si rompe non deve far saltare la fine del ripristino
                esito = {"tipo": "errore", "testo": f"la misura non è riuscita: {str(e)[:120]}"}
            if esito.get("tipo") == "errore":
                fermi[mid] = " ".join((esito.get("testo") or "non risponde").split())[:240]
        if not fermi or time.time() >= fine:
            return fermi
        time.sleep(min(10.0, max(0.5, fine - time.time())))


def rimetti(percorso: str, imp: Impianto, righe: List[str]) -> int:
    print("== Ripristino di un backup")
    scritto, chiave = [(righe + ["", ""])[i].strip() for i in (0, 1)]
    if chiave.startswith(PREFISSO_CHIAVE):
        chiave = chiave[len(PREFISSO_CHIAVE):].strip()
    quale = quale_scritto(scritto)
    if not quale:
        print("\n== In breve\nERRORE: indicare \"ultimo\" oppure il nome di un backup, come takit-20261120-034000 (sono elencati in "
              "\"Mostra i backup\"). Nessuna modifica.")
        return 2
    if len(chiave) < 20:
        print("\n== In breve\nERRORE: la chiave dei backup è lunga almeno 20 caratteri: è quella scaricata con \"Scarica la "
              "chiave dei backup\", la parte dopo COPIE_CHIAVE_CIFRATURA=. Nessuna modifica.")
        return 2
    if not imp.copie or not imp.file:
        print("\n== In breve\nERRORE: nel file dell'impianto manca la voce 'copie': impossibile sapere dove cercare i backup.")
        return 2
    try:
        with copie.blocco(imp):
            return _rimetti(percorso, imp, quale, chiave)
    except copie.Occupato:
        print("\n== In breve\nERRORE: un altro backup o un altro ripristino sono in corso. Riprovare al termine. "
              "Nessuna modifica.")
        return 1


def _rimetti(percorso: str, imp: Impianto, quale: str, chiave: str) -> int:
    s = carica_stack(imp)
    if s.errori:
        print("\n== In breve\nERRORE: le schede hanno errori: impossibile stabilire che cosa ripristinare: " + s.errori[0])
        return 2
    dove, nome, errore, note = scegli(imp, quale)
    for n in note:
        print(f"! {n[:1].upper()}{n[1:]}.")
    if errore:
        print(f"\n== In breve\nERRORE: {errore[:1].upper()}{errore[1:]}. Nessuna modifica.")
        return 2
    print(f"  backup: {nome_corto(nome)}, {quando(nome)} ({DOVE[dove]})", flush=True)
    # Un ripristino o una copia fermati a meta' (il pulsante oltre il suo tempo, il server spento) lasciano qui la loro
    # cartella di lavoro, con dentro i segreti in chiaro. Con il blocco in mano nessun altro sta lavorando: si toglie.
    for vecchia in glob.glob(os.path.join(imp.copie["cartella"], ".ripristino-*")) + \
            glob.glob(os.path.join(imp.copie["cartella"], ".lavoro-*")):
        shutil.rmtree(vecchia, ignore_errors=True)
    with tempfile.TemporaryDirectory(dir=imp.copie["cartella"], prefix=".ripristino-") as lavoro:
        os.chmod(lavoro, 0o700)
        dentro, errore = apri_il_backup(imp, dove, nome, chiave, lavoro)
        if errore:
            print(f"\n== In breve\nERRORE: {errore[:1].upper()}{errore[1:]}. Nessuna modifica.")
            return 2
        p = controlla_il_backup(s, imp, nome, dentro)
        print("\n== Controlli prima di cominciare")
        for x in p.problemi:
            print(f"  ✘ {x}")
        if p.problemi:
            print("\n== In breve")
            print(f"ERRORE: il backup {nome_corto(nome)} non si può ripristinare su questo server: {p.problemi[0]}.")
            if len(p.problemi) > 1:
                print(f"  E altri {len(p.problemi) - 1} motivi, scritti qui sopra.")
            print("  Nessuna modifica.")
            return 2
        inv = p.inventario
        print(f"  ✔ backup completo, dello stesso server ({imp.dominio}), eseguito con lo stack "
              f"{(inv.get('stack') or {}).get('versione') or '?'}")
        print("  moduli da ripristinare, in quest'ordine: " + ", ".join(s.moduli[x]["nome"] for x in p.moduli))
        if p.da_installare:
            print("  da installare prima, perché su questo server non ci sono: "
                  + ", ".join(s.moduli[x]["nome"] for x in p.da_installare))
        for a in p.avvisi:
            print(f"  ! {a}")
        nascosti = dict(leggi_segreti(imp))
        nascosti.update({f"backup {n}": v for n, v in p.segreti.items()})
        nascosti["la chiave scritta"] = chiave

        # il backup di com'e' adesso: la strada per tornare indietro
        di_prima = ""
        if leggi_installati(imp):
            print("\n== Backup di com'è adesso, prima di cambiare qualcosa", flush=True)
            testo = io.StringIO()
            with contextlib.redirect_stdout(testo):
                copie._fai_copia(imp, chiave)
            rientra(testo.getvalue(), nascosti)
            esito = leggi_json(imp.p(*copie.FILE)) or {}
            if not esito.get("riuscita") or not esito.get("file"):
                print("\n== In breve\nERRORE: backup dello stato attuale non riuscito, quindi nessun ripristino "
                      "(senza, non si potrebbe tornare indietro). Il motivo è indicato qui sopra.")
                return 1
            di_prima = esito["file"]
        pausa = metti_in_pausa(imp)
        risultati: Dict[str, str] = {}
        rimaste: Dict[str, List[str]] = {}
        fermi: Dict[str, str] = {}
        try:
            print("\n== Segreti e impostazioni", flush=True)
            try:
                detto = rimetti_le_impostazioni(s, percorso, imp, p)
            except (OSError, ValueError) as e:
                print(f"\n== In breve\nERRORE: impossibile ripristinare segreti e impostazioni: {str(e)[:200]}. "
                      "I moduli non sono stati modificati.")
                return 1
            print("  ✔ segreti, versioni e risposte come nel backup")
            for r in detto:
                print("  " + r.strip())
            imp = leggi_impianto(percorso)
            for mid in p.moduli:
                risultati[mid] = rimetti_un_modulo(s, imp, p, mid, nascosti, rimaste)
            print("\n== Indirizzi dei moduli", flush=True)
            codice_indirizzi = lancia_rientrato([sys.executable, os.path.join(QUI, "motore.py"), "indirizzi",
                                                 "--impianto", imp.file], nascosti)
            print("\n== Controllo finale", flush=True)
            ripartiti = [x for x in p.moduli if not risultati.get(x)]
            fermi = controllo_finale(s, imp, ripartiti)
            for mid in ripartiti:
                if mid in fermi:
                    print(f"  ✖ {s.moduli[mid]['nome']}: {fermi[mid]}")
                else:
                    print(f"  ✔ {s.moduli[mid]['nome']} risponde")
        finally:
            togli_la_pausa(imp, pausa)
        # (2.9.1) i segreti sono ormai quelli del backup: su un server appena installato la guida "Ripristino di un backup"
        # ha finito, e un modulo che non fosse tornato si puo' installare dalla sua pagina
        attesa = leggi_json(imp.p(*PRIMA_INSTALLAZIONE))
        if isinstance(attesa, dict) and attesa.get("ripristino"):
            togli(imp.p(*PRIMA_INSTALLAZIONE))

    print("\n== In breve")
    riusciti = [s.moduli[x]["nome"] for x in p.moduli if not risultati.get(x)]
    falliti = [(x, risultati[x]) for x in p.moduli if risultati.get(x)]
    for mid, perche in fermi.items():
        print(f"ERRORE: {s.moduli[mid]['nome']} è stato ripristinato e riavviato, ma al termine del ripristino non risponde: "
              f"{perche}.")
    if fermi:
        print("  I suoi dati sono quelli del backup. Nella sua pagina: Manutenzione, \"Riavvia\"; se dopo qualche minuto non "
              "risponde, inviare ai manutentori dello stack il rapporto per l'assistenza.")
    if riusciti:
        print(f"✔ Ripristinato il backup {nome_corto(nome)} ({quando(nome)}): " + ", ".join(riusciti) + ".")
    for mid, perche in falliti:
        print(f"ERRORE: {s.moduli[mid]['nome']}: {perche}.")
    if di_prima:
        print(f"✔ Backup preliminare dello stato precedente: {nome_corto(di_prima)}. Per tornare allo stato precedente, ripristinare quello.")
    if falliti:
        print("  Per un modulo che non si è riavviato: nella sua pagina \"Aggiorna l'installazione\"; se non basta, "
              + (f"ripristinare {nome_corto(di_prima)}." if di_prima else "inviare ai manutentori dello stack il rapporto per l'assistenza."))
        for mid, cartelle in rimaste.items():
            if cartelle:
                print(f"  I dati che {s.moduli[mid]['nome']} aveva prima sono rimasti accanto, con il nome che finisce in {PRIMA}.")
    if codice_indirizzi:
        print("! Gli indirizzi dei moduli non sono stati riscritti: premere \"Aggiorna gli indirizzi dei moduli\" nella pagina Sistema.")
    if "identita" in p.moduli and not risultati.get("identita"):
        print("! Il login è tornato allo stato del backup: si entra con gli utenti e le password di allora, e chi era già "
              "entrato deve accedere di nuovo (ricaricando la pagina).")
    if "nucleo-tak" in p.moduli and not risultati.get("nucleo-tak"):
        print("  I telefoni arruolati prima del backup si ricollegano automaticamente: certificati e autorità sono gli stessi.")
    for a in p.lasciati:
        print(f"! {s.moduli[a]['nome']} non c'era nel backup: è rimasto com'era.")
    return 1 if falliti or fermi or codice_indirizzi else 0


def rimetti_un_modulo(s, imp: Impianto, p: Piano, mid: str, nascosti: Dict[str, str],
                      rimaste: Dict[str, List[str]]) -> str:
    """Un modulo: installato se manca, spento, dati rimessi, reinstallato con le versioni del backup. "" se e' andato."""
    m = s.moduli[mid]
    print(f"\n== {m['nome']}", flush=True)
    if mid not in leggi_installati(imp):
        print("  non presente su questo server: installazione, poi ripristino dei dati", flush=True)
        usa_la_versione_del_backup(imp, p, mid)       # il motore, per un ripristino, tiene quella annotata
        if motore(imp, "installa", mid, nascosti):
            return "l'installazione non è riuscita (il motivo è nel risultato completo)"
    if motore(imp, "spegni", mid, nascosti):
        # senza spegnerlo i dati non si rimettono: lo si riaccende com'era
        motore(imp, "installa", mid, nascosti)
        return "non si è spento, quindi i suoi dati non sono stati toccati"
    errore, prima = rimetti_i_dati(s, imp, p, mid, nascosti)
    usa_la_versione_del_backup(imp, p, mid)
    print("  riavvio con i dati e le versioni del backup...", flush=True)
    riacceso = motore(imp, "installa", mid, nascosti) == 0
    if errore:
        return errore + (" (il modulo è ripartito con i dati di prima)" if riacceso else "; e non è ripartito")
    if not riacceso:
        rimaste[mid] = prima
        return "i dati sono stati rimessi, ma non è ripartito"
    for x in prima:
        togli_del_tutto(x)
    return ""


if __name__ == "__main__":
    sys.exit(copie.main(sys.argv[1:]))       # gli stessi comandi di copie.py: elenco, rimetti
