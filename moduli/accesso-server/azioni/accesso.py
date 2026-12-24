#!/usr/bin/env python3
"""Accesso al server dal terminale (SSH): le chiavi al posto della password. Dalla console 2.0.0-alfa.31.

Comandi (li lanciano i file .sh dei pulsanti; i campi scritti nella console arrivano sull'ingresso, uno per riga):
  stato      una riga: come si entra adesso. E' il controllo del modulo, ogni cinque minuti
  mostra     le chiavi dell'amministratore, l'ultimo ingresso con ognuna, gli ultimi ingressi, come si entra adesso
  crea       una chiave nuova (nome, password della chiave): la parte pubblica entra nel server, quella privata va a
             chi l'ha chiesta, protetta dalla password, da scaricare una volta sola
  togli      toglie una chiave creata qui (nome)
  spegni     spegne l'accesso con la password: solo dopo aver visto nel registro di sistema un ingresso riuscito, negli
             ultimi GIORNI_PER_SPEGNERE giorni, con una delle chiavi che ci sono adesso
  riaccendi  riaccende l'accesso con la password (toglie il file della console)
  blocco     accende il blocco dei tentativi (fail2ban, prigione "sshd"): chi sbaglia la password troppe volte di
             seguito non puo' piu' provare per un po', solo sulla porta di ssh. Se fail2ban manca lo installa
  sblocca    toglie tutti i blocchi (per chi ha bloccato se stesso sbagliando la password)
  spegni-blocco  spegne il blocco dei tentativi (la prigione "sshd" resta spenta, fail2ban resta installato)

Tocca soltanto le chiavi dell'amministratore (root), un file suo per ssh, /etc/ssh/sshd_config.d/00-takit-accesso.conf, e
uno per fail2ban, /etc/fail2ban/jail.d/takit-ssh.local (dalla alfa.32: Andrea, 21/11, "restiamo con la password e
aggiungiamo fail2ban"). Non si
fida dei file: "sshd -T" dice come e' impostato il programma, e dopo ogni cambio un collegamento di prova da 127.0.0.1 dice
che cosa offre davvero il programma in funzione (la lezione del 20/11: una prova che guarda solo una porta, o solo un
file, puo' dire il falso).

La password di una chiave nuova arriva a ssh-keygen dall'ambiente, attraverso frase.sh (SSH_ASKPASS, con
SSH_ASKPASS_REQUIRE=force: OpenSSH 8.4 o piu' recente), mai dalla riga di comando, che sul server vedono tutti.

Le variabili TAKIT_PROVA_* servono solo alle prove (prove/prova_accesso_al_server.py): la console non le passa."""
import argparse
import base64
import hashlib
import os
import pwd
import re
import shutil
import subprocess
import sys
import tempfile
import time
from typing import Dict, List, Optional, Tuple

QUI = os.path.dirname(os.path.abspath(__file__))
FRASE = os.path.join(QUI, "frase.sh")      # da' a ssh-keygen la password della chiave, presa dall'ambiente


def _programma(variabile: str, nome: str, *posti: str) -> str:
    scelto = os.environ.get(variabile)
    if scelto:
        return scelto
    trovato = shutil.which(nome)
    if trovato:
        return trovato
    for p in posti:
        if os.path.exists(p):
            return p
    return nome


def _casa_di_root() -> str:
    if os.environ.get("TAKIT_PROVA_CASA_ROOT"):
        return os.environ["TAKIT_PROVA_CASA_ROOT"]
    try:
        return pwd.getpwnam("root").pw_dir or "/root"
    except KeyError:
        return "/root"


SSHD = _programma("TAKIT_PROVA_SSHD", "sshd", "/usr/sbin/sshd")
SSH = _programma("TAKIT_PROVA_SSH", "ssh", "/usr/bin/ssh")
KEYGEN = _programma("TAKIT_PROVA_SSH_KEYGEN", "ssh-keygen", "/usr/bin/ssh-keygen")
SYSTEMCTL = _programma("TAKIT_PROVA_SYSTEMCTL", "systemctl", "/usr/bin/systemctl", "/bin/systemctl")
JOURNALCTL = _programma("TAKIT_PROVA_JOURNALCTL", "journalctl", "/usr/bin/journalctl", "/bin/journalctl")
FAIL2BAN = _programma("TAKIT_PROVA_FAIL2BAN", "fail2ban-client", "/usr/bin/fail2ban-client")
APT = _programma("TAKIT_PROVA_APT", "apt-get", "/usr/bin/apt-get")
CARTELLA_FAIL2BAN = os.environ.get("TAKIT_PROVA_FAIL2BAN_D") or "/etc/fail2ban/jail.d"
PAUSA_FAIL2BAN = float(os.environ.get("TAKIT_PROVA_PAUSA_FAIL2BAN") or 2)
CARTELLA_SSHD = os.environ.get("TAKIT_PROVA_SSHD_CONFIG_D") or "/etc/ssh/sshd_config.d"
CHIAVI_DEL_SERVER = os.environ.get("TAKIT_PROVA_CHIAVI_DEL_SERVER") or "/etc/ssh"
SEPARAZIONE = os.environ.get("TAKIT_PROVA_RUN_SSHD") or "/run/sshd"
PAUSA_PROVA = float(os.environ.get("TAKIT_PROVA_PAUSA_SSH") or 1.5)
CASA = _casa_di_root()

# Il file della console. sshd legge i file di sshd_config.d in ordine alfabetico, prima di sshd_config, e tiene il
# primo valore che trova: "00-" viene prima di "50-cloud-init.conf", che sui server nati con una password la accende.
NOME_FILE = "00-takit-accesso.conf"
IMPOSTAZIONE = (
    "# Scritto dalla console takit, pagina \"Accesso al server\": nel server si entra solo con una chiave.\n"
    "# Per tornare alla password: pulsante \"Riattiva l'accesso con la password\", oppure togliere questo file\n"
    "# e poi \"systemctl reload ssh\".\n"
    "PasswordAuthentication no\n"
    "KbdInteractiveAuthentication no\n"
    "PermitRootLogin prohibit-password\n")
# Il blocco dei tentativi. I file .local di jail.d vengono dopo i .conf (defaults-debian.conf) e li correggono.
# backend systemd: su Ubuntu 24.04 sshd scrive nel registro di sistema; il registro si legge con python3-systemd.
# journalmatch: l'unita' di ssh si chiama ssh.service su Debian e Ubuntu, sshd.service altrove; dalla 9.8 di OpenSSH
# chi gestisce un collegamento si chiama sshd-session. Un blocco riguarda solo la porta di ssh: la console resta aperta.
FILE_BLOCCO = "takit-ssh.local"
TENTATIVI, FINESTRA, PRIMO_BLOCCO = 5, "10m", "1h"
BLOCCO = (
    "# Scritto dalla console takit, pagina \"Accesso al server\": chi sbaglia la password del server troppe volte di\n"
    "# seguito non puo' piu' provare per un po' (solo sulla porta di ssh: la console resta raggiungibile).\n"
    "# Si cambia dalla console: i pulsanti riscrivono questo file.\n"
    "[sshd]\n"
    "enabled = true\n"
    "port = {porta}\n"
    "backend = systemd\n"
    "journalmatch = _SYSTEMD_UNIT=ssh.service + _SYSTEMD_UNIT=sshd.service + _COMM=sshd + _COMM=sshd-session\n"
    f"maxretry = {TENTATIVI}\n"
    f"findtime = {FINESTRA}\n"
    f"bantime = {PRIMO_BLOCCO}\n"
    "bantime.increment = true\n"
    "bantime.maxtime = 1w\n"
    "ignoreip = 127.0.0.1/8 ::1\n")
BLOCCO_SPENTO = (
    "# Scritto dalla console takit, pagina \"Accesso al server\": il blocco dei tentativi e' spento.\n"
    "# Si riaccende dalla console, \"Attiva il blocco dei tentativi\".\n"
    "[sshd]\n"
    "enabled = false\n")
MARCA = "takit:"                # nel commento delle chiavi create qui: takit:<nome>:<AAAA-MM-GG>
RE_NOME = re.compile(r"^[A-Za-z0-9][A-Za-z0-9-]{4,39}$")      # come il campo "nome" della console
TIPI_DI_CHIAVE = {"ssh-ed25519": "ED25519", "ssh-rsa": "RSA", "ecdsa-sha2-nistp256": "ECDSA", "ecdsa-sha2-nistp384": "ECDSA",
                  "ecdsa-sha2-nistp521": "ECDSA", "sk-ssh-ed25519@openssh.com": "ED25519-SK",
                  "sk-ecdsa-sha2-nistp256@openssh.com": "ECDSA-SK", "ssh-dss": "DSA"}
RE_CHIAVE = re.compile(r"(?:^|\s)(%s)\s+([A-Za-z0-9+/]{16,}={0,3})(?:\s+(.*))?$" % "|".join(map(re.escape, TIPI_DI_CHIAVE)))
# un collegamento qualunque da internet, come amministratore: le sezioni "Match" che lo riguardano valgono
CONNESSIONE = "user=root,host=prova.takit.invalid,addr=192.0.2.10"
# 1732212345.123456 lab sshd[4242]: Accepted publickey for root from 203.0.113.7 port 50122 ssh2: ED25519 SHA256:...
RE_INGRESSO = re.compile(r"^(\d+)(?:\.\d+)?\s+\S+\s+[^:\s]+:\s+Accepted (\S+) for (\S+) from (\S+) port \d+ [^\s:]+"
                         r"(?::\s+(\S+)\s+(SHA256:[A-Za-z0-9+/]+))?")
RE_RIFIUTO = re.compile(r"Permission denied \(([^)]*)\)")
ORDINE = ("publickey", "password", "keyboard-interactive")    # come si dicono i modi di entrare
GIORNI_DEL_REGISTRO = 400       # quanto indietro si cerca nel registro (di solito ne resta molto meno)
GIORNI_PER_SPEGNERE = 30        # l'ingresso con una chiave che permette di spegnere la password deve essere recente
QUANTI_INGRESSI = 5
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


def in_breve(*righe: str) -> None:
    print("\n== In breve")
    for r in righe:
        if r:
            print(r)
    for a in AVVISI:
        print(f"! {maiuscola(a)}")


def lancia(argomenti: List[str], ingresso: Optional[str] = None, ambiente: Optional[Dict[str, str]] = None,
           attesa: int = 30) -> Tuple[int, str, str]:
    """(codice, uscita, errori) di un programma: 127 se non parte, 124 se non finisce in tempo."""
    try:
        r = subprocess.run(argomenti, input=ingresso, stdin=None if ingresso is not None else subprocess.DEVNULL,
                           capture_output=True, text=True, errors="replace", timeout=attesa, env=ambiente)
    except FileNotFoundError:
        return 127, "", f"{os.path.basename(argomenti[0])} non c'è su questo server"
    except OSError as e:
        return 127, "", f"{os.path.basename(argomenti[0])} non parte ({e.strerror})"
    except subprocess.TimeoutExpired:
        return 124, "", f"{os.path.basename(argomenti[0])} non ha risposto in {attesa} secondi"
    return r.returncode, r.stdout, r.stderr


def ultima_riga(*testi: str) -> str:
    for t in testi:
        righe = [r.strip() for r in (t or "").splitlines() if r.strip()]
        if righe:
            return righe[-1][:200]
    return "nessuna risposta"


def quanti(n: int, uno: str, tanti: str) -> str:
    return f"{n} {uno if n == 1 else tanti}"


def quando(secondi: float) -> str:
    return time.strftime("%-d/%-m/%Y alle %H:%M %Z", time.localtime(secondi))


def giorno(aaaammgg: str) -> str:
    m = re.match(r"^(\d{4})-(\d{2})-(\d{2})$", aaaammgg or "")
    return f"{int(m.group(3))}/{int(m.group(2))}/{m.group(1)}" if m else ""


# --------------------------------------------------------------------------------------------------------------------
# Come e' impostato sshd, e che cosa offre davvero

CREA_SEPARAZIONE = True       # il controllo di ogni cinque minuti guarda e basta: non crea nemmeno quella cartella


def _sshd(*argomenti: str) -> Tuple[int, str, str]:
    """sshd. Se manca la sua cartella di lavoro (su Ubuntu acceso dal socket, finche' nessuno e' entrato dopo
    l'accensione del server) la si crea, come fa il suo servizio, e si riprova."""
    codice, uscita, errore = lancia([SSHD, *argomenti])
    if codice != 0 and "privilege separation directory" in errore.lower() and CREA_SEPARAZIONE:
        try:
            os.makedirs(SEPARAZIONE, mode=0o755, exist_ok=True)
        except OSError:
            return codice, uscita, errore
        codice, uscita, errore = lancia([SSHD, *argomenti])
    return codice, uscita, errore


def impostazione() -> Dict[str, str]:
    """Come e' impostato l'ingresso dal terminale per un collegamento da internet come amministratore (sshd -T)."""
    codice, uscita, errore = _sshd("-T", "-C", CONNESSIONE)
    if codice != 0:
        raise Errore("impossibile leggere la configurazione dell'accesso dal terminale (sshd -T: "
                     f"{ultima_riga(errore, uscita)})")
    voci: Dict[str, str] = {}
    for riga in uscita.splitlines():
        if " " in riga.strip():
            k, v = riga.strip().split(" ", 1)
            voci.setdefault(k.lower(), v.strip())
    return voci


def _si(imp: Dict[str, str], *voci: str) -> bool:
    for v in voci:
        if v in imp:
            return imp[v].lower() == "yes"
    return False


def con_la_password(imp: Dict[str, str]) -> bool:
    """Se qualcuno puo' entrare con una password: anche con la "tastiera" (keyboard-interactive), che con PAM la chiede."""
    return _si(imp, "passwordauthentication") or (_si(imp, "kbdinteractiveauthentication", "challengeresponseauthentication")
                                                  and _si(imp, "usepam"))


def root_con_la_password(imp: Dict[str, str]) -> bool:
    return con_la_password(imp) and imp.get("permitrootlogin", "").lower() == "yes"


def offerti(imp: Dict[str, str]) -> Optional[List[str]]:
    """Con che cosa si puo' entrare adesso come amministratore, secondo il programma ssh in funzione: un collegamento di
    prova da questo server che non prova nessuna chiave e nessuna password, e si fa dire con che cosa potrebbe
    continuare. None se la prova non si riesce a fare."""
    porta = (imp.get("port") or "22").split()[0]
    comando = [SSH, "-F", "/dev/null", "-o", "BatchMode=yes", "-o", "PubkeyAuthentication=no",
               "-o", "PreferredAuthentications=keyboard-interactive,password", "-o", "StrictHostKeyChecking=no",
               "-o", "UserKnownHostsFile=/dev/null", "-o", "GlobalKnownHostsFile=/dev/null", "-o", "ConnectTimeout=8",
               "-o", "LogLevel=ERROR", "-p", porta, "-l", "root", "127.0.0.1", "true"]
    for prova in range(4):
        _, _, errore = lancia(comando, attesa=30)
        m = RE_RIFIUTO.search(errore)
        if m:
            metodi = {x.strip() for x in m.group(1).split(",") if x.strip()}
            return sorted(metodi, key=lambda x: (ORDINE.index(x) if x in ORDINE else len(ORDINE), x))
        if prova < 3:
            time.sleep(PAUSA_PROVA)     # sshd che rilegge l'impostazione: per un attimo puo' non rispondere
    return None


def con_la_password_offerta(metodi: List[str]) -> bool:
    return "password" in metodi or "keyboard-interactive" in metodi


def detti(metodi: List[str]) -> str:
    nomi = {"publickey": "chiave", "password": "password", "keyboard-interactive": "password dalla tastiera"}
    return ", ".join(nomi.get(m, m) for m in metodi) or "niente"


def unita_ssh() -> str:
    for unita in ("ssh.service", "sshd.service"):
        codice, uscita, _ = lancia([SYSTEMCTL, "show", "-p", "LoadState", "--value", unita])
        if codice == 0 and uscita.strip() == "loaded":
            return unita
    return ""


def ricarica() -> str:
    """Fa rileggere l'impostazione al programma ssh in funzione. "" se e' andata, altrimenti perche' no. Chi e' gia'
    collegato resta collegato. Spento (Ubuntu lo accende dal socket al primo collegamento) non serve: il prossimo che
    entra lo accende con l'impostazione nuova."""
    unita = unita_ssh()
    if not unita:
        return "servizio di sistema di ssh non trovato (né ssh.service né sshd.service)"
    codice, uscita, errore = lancia([SYSTEMCTL, "try-reload-or-restart", unita], attesa=60)
    if codice != 0:
        return f"impossibile far rileggere la configurazione a {unita} (systemctl: {ultima_riga(errore, uscita)})"
    return ""


# --------------------------------------------------------------------------------------------------------------------
# Le chiavi dell'amministratore

def file_delle_chiavi(imp: Dict[str, str]) -> List[str]:
    """I file da cui sshd legge le chiavi dell'amministratore (AuthorizedKeysFile): il primo e' quello in cui si scrive."""
    voce = (imp.get("authorizedkeysfile") or ".ssh/authorized_keys .ssh/authorized_keys2").strip()
    if voce.lower() == "none":
        return []
    fuori = []
    for pezzo in voce.split():
        p = pezzo.replace("%%", "\0").replace("%h", CASA).replace("%u", "root").replace("%U", "0").replace("\0", "%")
        fuori.append(p if p.startswith("/") else os.path.join(CASA, p))
    return fuori


def impronta(dati: str) -> str:
    """L'impronta di una chiave come la scrivono ssh-keygen -l e il registro di sshd: SHA256:... senza "=" in fondo."""
    try:
        grezzo = base64.b64decode(dati + "=" * (-len(dati) % 4), validate=True)
    except (ValueError, TypeError):
        return ""
    return "SHA256:" + base64.b64encode(hashlib.sha256(grezzo).digest()).decode().rstrip("=")


def _nome_e_data(commento: str) -> Tuple[str, str]:
    if not commento.startswith(MARCA):
        return "", ""
    pezzi = commento[len(MARCA):].split(":")
    return (pezzi[0], pezzi[1] if len(pezzi) > 1 else "") if RE_NOME.match(pezzi[0]) else ("", "")


def leggi_le_chiavi(percorsi: List[str]) -> List[dict]:
    chiavi, viste = [], set()
    for p in percorsi:
        try:
            with open(p, encoding="utf-8", errors="replace") as f:
                righe = f.read().splitlines()
        except FileNotFoundError:
            continue
        except OSError as e:
            avviso(f"impossibile leggere {p} ({e.strerror})")
            continue
        for riga in righe:
            s = riga.strip()
            m = RE_CHIAVE.search(s) if s and not s.startswith("#") else None
            if not m:
                continue
            fp = impronta(m.group(2))
            if not fp or fp in viste:
                continue
            viste.add(fp)
            commento = (m.group(3) or "").strip()
            nome, creata = _nome_e_data(commento)
            chiavi.append({"file": p, "tipo": TIPI_DI_CHIAVE[m.group(1)], "commento": commento, "impronta": fp,
                           "nome": nome, "creata": creata})
    return chiavi


def etichetta(c: dict) -> str:
    if c["nome"]:
        return c["nome"]
    return f"\"{c['commento']}\" (messa fuori dalla console)" if c["commento"] else "senza nome (messa fuori dalla console)"


def leggi_byte(percorso: str) -> Optional[bytes]:
    try:
        with open(percorso, "rb") as f:
            return f.read()
    except FileNotFoundError:
        return None


def scrivi_sicuro(percorso: str, contenuto: bytes, permessi: int) -> None:
    """Scrive un file per intero o per niente: prima accanto, poi al suo posto."""
    fd, provvisorio = tempfile.mkstemp(dir=os.path.dirname(percorso), prefix=".takit-")
    try:
        with os.fdopen(fd, "wb") as f:
            f.write(contenuto)
            f.flush()
            os.fsync(f.fileno())
        os.chmod(provvisorio, permessi)
        os.replace(provvisorio, percorso)
    except BaseException:
        try:
            os.unlink(provvisorio)
        except OSError:
            pass
        raise


def _cartella_ssh(percorso: str) -> None:
    """La cartella delle chiavi: se manca la si crea, e se altri potevano scriverci (sshd allora rifiuta le chiavi) no."""
    cartella = os.path.dirname(percorso)
    if not os.path.isdir(cartella):
        os.makedirs(cartella, mode=0o700)
    st = os.stat(cartella)
    if st.st_mode & 0o022:
        os.chmod(cartella, st.st_mode & 0o7755)


def aggiungi_la_chiave(percorso: str, riga: str) -> None:
    _cartella_ssh(percorso)
    prima = leggi_byte(percorso)
    testo = prima or b""
    if testo and not testo.endswith(b"\n"):
        testo += b"\n"
    if prima is not None:
        scrivi_sicuro(percorso + ".takit-prima", prima, 0o600)     # com'era, per chi deve rimediare a mano
    scrivi_sicuro(percorso, testo + riga.strip().encode() + b"\n", 0o600)


def togli_la_chiave(percorso: str, nome: str) -> int:
    prima = leggi_byte(percorso)
    if prima is None:
        return 0
    tenute, tolte = [], 0
    for riga in prima.splitlines(keepends=True):
        m = RE_CHIAVE.search(riga.decode("utf-8", "replace").strip())
        if m and _nome_e_data((m.group(3) or "").strip())[0] == nome:
            tolte += 1
        else:
            tenute.append(riga)
    if tolte:
        scrivi_sicuro(percorso + ".takit-prima", prima, 0o600)
        scrivi_sicuro(percorso, b"".join(tenute), 0o600)
    return tolte


def impronte_del_server() -> List[Tuple[str, str]]:
    """Le impronte con cui il server si presenta: chi entra la prima volta le puo' confrontare."""
    fuori = []
    for nome in ("ssh_host_ed25519_key.pub", "ssh_host_ecdsa_key.pub", "ssh_host_rsa_key.pub"):
        try:
            with open(os.path.join(CHIAVI_DEL_SERVER, nome), encoding="utf-8") as f:
                m = RE_CHIAVE.search(f.read().strip())
        except OSError:
            continue
        if m:
            fuori.append((TIPI_DI_CHIAVE[m.group(1)], impronta(m.group(2))))
    return fuori


# --------------------------------------------------------------------------------------------------------------------
# Il registro di sistema: chi e' entrato

def _registro(giorni: float, ricerca: str, formato: str) -> Optional[str]:
    da = time.strftime("%Y-%m-%d %H:%M:%S", time.localtime(time.time() - giorni * 86400))
    base = [JOURNALCTL, "-q", "--no-pager", "-o", formato, "--since", da, "-t", "sshd", "-t", "sshd-session"]
    codice, uscita, errore = lancia(base + ["-g", ricerca], attesa=90)
    if codice != 0 and errore.strip():
        # un journalctl senza la ricerca nei messaggi: si cerca qui, ma solo nell'ultimo mese
        da = time.strftime("%Y-%m-%d %H:%M:%S", time.localtime(time.time() - min(giorni, 31) * 86400))
        codice, uscita, errore = lancia(base[:6] + [da] + base[7:], attesa=90)
        if codice != 0 and errore.strip():
            return None
    return uscita


def ingressi() -> Optional[List[dict]]:
    """Gli ingressi riusciti dal terminale, dal registro di sistema (il piu' vecchio prima); None se non si legge."""
    uscita = _registro(GIORNI_DEL_REGISTRO, "^Accepted ", "short-unix")
    if uscita is None:
        return None
    trovati = []
    for riga in uscita.splitlines():
        m = RE_INGRESSO.match(riga.strip())
        if m:
            trovati.append({"quando": int(m.group(1)), "metodo": m.group(2), "utente": m.group(3), "da": m.group(4),
                            "tipo": m.group(5) or "", "impronta": m.group(6) or ""})
    return sorted(trovati, key=lambda x: x["quando"])


def password_sbagliate() -> Optional[int]:
    """Quante password sbagliate nelle ultime 24 ore: i tentativi di indovinarla da internet."""
    uscita = _registro(1, "^Failed password ", "cat")
    if uscita is None:
        return None
    return sum(1 for r in uscita.splitlines() if "Failed password " in r)


def come_e_entrato(x: dict, per_impronta: Dict[str, dict]) -> str:
    if x["metodo"] == "publickey":
        if x["utente"] != "root":           # per_impronta ha solo le chiavi di root: delle altre non si puo' dire se ci sono
            return f"con una chiave di quell'utente ({x['impronta'][:19]}…)"
        c = per_impronta.get(x["impronta"])
        return f"con la chiave {etichetta(c)}" if c else f"con una chiave che non c'è più ({x['impronta'][:19]}…)"
    if x["metodo"] == "password":
        return "con la password"
    if x["metodo"].startswith("keyboard-interactive"):
        return "con la password, dalla tastiera"
    return f"con {x['metodo']}"


# --------------------------------------------------------------------------------------------------------------------
# Il blocco dei tentativi (fail2ban)

def fail2ban_presente() -> bool:
    return os.path.exists(FAIL2BAN) if os.path.isabs(FAIL2BAN) else shutil.which(FAIL2BAN) is not None


def _numero(testo: str, voce: str) -> int:
    m = re.search(re.escape(voce) + r":\s*(\d+)", testo)
    return int(m.group(1)) if m else 0


def blocco_adesso() -> Optional[dict]:
    """Come sta la prigione "sshd" di fail2ban: None se fail2ban non c'e'; {"attivo": False, "perche": ...} se non
    lavora; altrimenti quanti tentativi ha contato e chi tiene bloccato."""
    if not fail2ban_presente():
        return None
    codice, uscita, errore = lancia([FAIL2BAN, "status", "sshd"], attesa=20)
    if codice != 0 or "Status for the jail: sshd" not in uscita:
        return {"attivo": False, "perche": ultima_riga(errore, uscita)}
    m = re.search(r"Banned IP list:\s*(.*)$", uscita, re.M)
    return {"attivo": True, "falliti": _numero(uscita, "Total failed"), "bloccati_ora": _numero(uscita, "Currently banned"),
            "bloccati": _numero(uscita, "Total banned"), "elenco": (m.group(1).split() if m else [])}


def blocco_della_console() -> bool:
    """Se il blocco acceso e' quello scritto qui (con i suoi tempi) e non quello di fabbrica di fail2ban."""
    testo = leggi_byte(os.path.join(CARTELLA_FAIL2BAN, FILE_BLOCCO)) or b""
    return b"enabled = true" in testo


def come_blocca() -> str:
    return (f"chi sbaglia la password {TENTATIVI} volte in 10 minuti non può più provare per un'ora, la volta dopo di "
            "più, fino a una settimana")


def _riparti_fail2ban() -> str:
    """Fa ripartire fail2ban con l'impostazione nuova e aspetta che risponda. "" se e' andata, altrimenti perche' no."""
    lancia([SYSTEMCTL, "enable", "fail2ban.service"], attesa=60)
    codice, uscita, errore = lancia([SYSTEMCTL, "restart", "fail2ban.service"], attesa=120)
    if codice != 0:
        _, registro, _ = lancia([JOURNALCTL, "-q", "--no-pager", "-o", "cat", "-u", "fail2ban.service", "-n", "8"], attesa=30)
        return f"fail2ban non riparte ({ultima_riga(errore, uscita)}; dal suo registro: {ultima_riga(registro)})"
    return ""


def _scrivi_blocco(contenuto: str) -> Optional[bytes]:
    """Scrive il file della console per fail2ban e lo prova (fail2ban-client -t). Restituisce com'era prima."""
    if not os.path.isdir(CARTELLA_FAIL2BAN):
        raise Errore(f"manca la cartella {CARTELLA_FAIL2BAN}: fail2ban non è installato come lo installa Ubuntu")
    p = os.path.join(CARTELLA_FAIL2BAN, FILE_BLOCCO)
    prima = leggi_byte(p)
    scrivi_sicuro(p, contenuto.encode(), 0o644)
    codice, uscita, errore = lancia([FAIL2BAN, "-t"], attesa=60)
    if codice != 0:
        _rimetti_blocco(prima)
        raise Errore(f"fail2ban rifiuta la nuova configurazione ({ultima_riga(errore, uscita)}): rimossa, nessuna modifica")
    return prima


def _rimetti_blocco(prima: Optional[bytes]) -> None:
    p = os.path.join(CARTELLA_FAIL2BAN, FILE_BLOCCO)
    if prima is None:
        try:
            os.unlink(p)
        except FileNotFoundError:
            pass
    else:
        scrivi_sicuro(p, prima, 0o644)


def _aspetta_il_blocco(acceso: bool) -> Optional[dict]:
    """Aspetta (fino a mezzo minuto) che la prigione "sshd" sia accesa, o spenta, come si vuole."""
    stato = None
    for prova in range(16):
        stato = blocco_adesso()
        if bool(stato and stato.get("attivo")) == acceso:
            return stato
        if prova < 15:
            time.sleep(PAUSA_FAIL2BAN)
    return stato


def installa_fail2ban() -> None:
    nota("fail2ban non è presente: installazione dai pacchetti di Ubuntu (qualche minuto).")
    ambiente = dict(os.environ, DEBIAN_FRONTEND="noninteractive")
    aspetta = ["-o", "DPkg::Lock::Timeout=300"]       # se gli aggiornamenti automatici stanno lavorando, si aspetta
    lancia([APT, *aspetta, "-q", "update"], ambiente=ambiente, attesa=300)      # se non riesce si prova lo stesso
    codice, uscita, errore = lancia([APT, *aspetta, "-q", "-y", "install", "fail2ban", "python3-systemd"],
                                    ambiente=ambiente, attesa=600)
    if codice != 0 or not fail2ban_presente():
        raise Errore(f"l'installazione di fail2ban non è riuscita ({ultima_riga(errore, uscita)})")
    ok("fail2ban installato")


# --------------------------------------------------------------------------------------------------------------------
# I comandi

def stato() -> int:
    global CREA_SEPARAZIONE
    CREA_SEPARAZIONE = False
    try:
        imp = impostazione()
    except Errore as e:
        if not os.path.isdir(SEPARAZIONE):
            # dopo un'accensione del server ssh parte al primo collegamento: fino ad allora non si sa, e non e' un guasto
            print("ssh non è ancora partito dopo l'accensione del server: lo dirà al primo collegamento")
            return 0
        raise e
    chiavi = leggi_le_chiavi(file_delle_chiavi(imp))
    quante = "nessuna chiave" if not chiavi else "1 chiave" if len(chiavi) == 1 else f"{len(chiavi)} chiavi"
    if con_la_password(imp):
        b = blocco_adesso()
        con = "con il blocco dei tentativi" if b and b.get("attivo") else "senza blocco dei tentativi"
        print(f"si entra anche con la password, {con} ({quante})")
        return 0
    if not chiavi:
        print("dal terminale non entra nessuno: la password è disattivata e non c'è alcuna chiave")
        return 1
    print(f"si entra solo con una chiave ({quante})")
    return 0


def mostra() -> int:
    passo("Modalità di accesso attuale")
    imp = impostazione()
    chiavi = leggi_le_chiavi(file_delle_chiavi(imp))
    password = con_la_password(imp)
    b = blocco_adesso()
    if password:
        # con il blocco dei tentativi acceso e' una scelta (Andrea, 21/11), non una cosa da fare: si dice e basta
        (nota if b and b["attivo"] else avviso)(
            "si entra anche con la password" + (", anche come amministratore (root)" if root_con_la_password(imp) else
                                                ", ma non come amministratore (root)") + ("." if b and b["attivo"] else ""))
    else:
        ok("accesso con la password disattivato")
    adesso = offerti(imp)
    if adesso is None:
        nota("Impossibile chiedere al programma in funzione quali modalità offre (collegamento di prova da 127.0.0.1).")
    elif con_la_password_offerta(adesso) != password:
        avviso(f"il programma in funzione offre: {detti(adesso)}. Non è quello che dice la sua impostazione: va fatto "
               "ripartire (lo fanno i pulsanti che spengono e riaccendono la password)")
    else:
        nota(f"Il programma in funzione offre: {detti(adesso)}.")
    sbagliate = password_sbagliate() if password else None
    if sbagliate:
        nota(f"Password sbagliate nelle ultime 24 ore: {sbagliate}. Sono tentativi di indovinarla da internet.")

    passo("Blocco dei tentativi")
    if b is None:
        (avviso if password else nota)("non attivo: fail2ban non è installato" + (". Chi prova a indovinare la password non ha "
                                        "limiti di tentativi: \"Attiva il blocco dei tentativi\"" if password else ""))
    elif not b["attivo"]:
        (avviso if password else nota)(f"spento ({b['perche']})" + (": \"Attiva il blocco dei tentativi\"" if password else ""))
    else:
        ok("acceso: " + (come_blocca() if blocco_della_console() else "con l'impostazione di fabbrica di fail2ban"))
        elenco = ", ".join(b["elenco"][:10]) + (", …" if len(b["elenco"]) > 10 else "")
        nota(f"Indirizzi bloccati adesso: {b['bloccati_ora']}" + (f" ({elenco})" if elenco else "") +
             f". Da quando è acceso: {quanti(b['bloccati'], 'blocco', 'blocchi')}, "
             f"{quanti(b['falliti'], 'tentativo sbagliato contato', 'tentativi sbagliati contati')}.")

    passo("Chiavi")
    visti = ingressi()
    per_impronta = {c["impronta"]: c for c in chiavi}
    ultimo = {}
    for x in visti or []:
        if x["metodo"] == "publickey" and x["utente"] == "root":
            ultimo[x["impronta"]] = x
    if not chiavi:
        nota("Nessuna chiave: per crearne una, \"Crea una chiave per entrare nel server\".")
    for c in chiavi:
        parti = [etichetta(c) + (f", creata qui il {giorno(c['creata'])}" if c["nome"] and giorno(c["creata"]) else ""),
                 f"{c['tipo']} {c['impronta']}"]
        x = ultimo.get(c["impronta"])
        if x:
            parti.append(f"ultimo ingresso il {quando(x['quando'])}, da {x['da']}")
        elif visti is not None:
            parti.append("nel registro non risulta mai usata")
        (ok if x else nota)(". ".join([parti[0]] + [maiuscola(p) for p in parti[1:]]) + ".")
    if visti is None:
        avviso("registro di sistema illeggibile: impossibile indicare quando è stata usata ogni chiave")
    elif visti:
        passo("Ultimi ingressi")
        for x in visti[-QUANTI_INGRESSI:][::-1]:
            nota(f"{quando(x['quando'])}: {x['utente']}, {come_e_entrato(x, per_impronta)}, da {x['da']}")

    quante = "Nessuna chiave" if not chiavi else "1 chiave" if len(chiavi) == 1 else f"{len(chiavi)} chiavi"
    if password and b and b["attivo"]:
        in_breve(f"✔ Nel server si entra con la password, protetta dal blocco dei tentativi. {quante}.")
    elif password:
        in_breve(f"Nel server si entra con la password, senza blocco dei tentativi: \"Attiva il blocco dei tentativi\". "
                 f"{quante}.")
    else:
        in_breve(f"✔ {quante}. Nel server si entra solo con una chiave.")
    return 0


def crea(righe: List[str]) -> int:
    nome = (righe[0] if righe else "").strip()
    frase = righe[1] if len(righe) > 1 else ""
    if not RE_NOME.match(nome):
        raise Errore("il nome della chiave deve essere senza spazi, da 5 a 40 caratteri: lettere senza accento, cifre e trattini")
    if not frase:
        raise Errore("non è arrivata la password della chiave")
    consegna, scelta = os.environ.get("TAKIT_CONSEGNA", ""), os.environ.get("TAKIT_CONSEGNA_NOME", "")
    if not consegna:
        raise Errore("questo pulsante va premuto dalla console: manca dove lasciare il file da scaricare")
    passo("Chiave nuova")
    imp = impostazione()
    if imp.get("pubkeyauthentication", "yes").lower() != "yes":
        raise Errore("questo server non accetta chiavi (PubkeyAuthentication no): da verificare dal terminale con i manutentori dello stack")
    percorsi = file_delle_chiavi(imp)
    if not percorsi:
        raise Errore("questo server non legge le chiavi da alcun file (AuthorizedKeysFile none): da verificare dal "
                     "terminale con i manutentori dello stack")
    chiavi = leggi_le_chiavi(percorsi)
    if any(c["nome"] == nome for c in chiavi):
        raise Errore(f"esiste già una chiave chiamata {nome}: scegliere un altro nome, oppure rimuoverla prima con \"Rimuovi una chiave\"")
    if not os.access(FRASE, os.X_OK):
        try:
            os.chmod(FRASE, 0o755)
        except OSError:
            raise Errore(f"{FRASE} non si può eseguire: senza, la password della chiave non arriva a ssh-keygen")
    commento = f"{MARCA}{nome}:{time.strftime('%Y-%m-%d')}"
    with tempfile.TemporaryDirectory(prefix=".takit-chiave-", dir=os.path.dirname(consegna) or None) as cartella:
        privata = os.path.join(cartella, "chiave")
        con_la_frase = dict(os.environ, SSH_ASKPASS=FRASE, SSH_ASKPASS_REQUIRE="force", TAKIT_FRASE_DELLA_CHIAVE=frase)
        codice, uscita, errore = lancia([KEYGEN, "-q", "-t", "ed25519", "-a", "64", "-C", commento, "-f", privata],
                                        ambiente=con_la_frase, attesa=120)
        if codice != 0 or not os.path.exists(privata) or not os.path.exists(privata + ".pub"):
            raise Errore(f"ssh-keygen non è riuscito a creare la chiave ({ultima_riga(errore, uscita)})")
        with open(privata + ".pub", encoding="utf-8") as f:
            pubblica = f.read().strip()
        m = RE_CHIAVE.search(pubblica)
        if not m or m.group(1) != "ssh-ed25519":
            raise Errore("ssh-keygen ha creato una chiave che non riconosco")
        # la prova, prima di consegnarla: con la password scelta si riapre ed e' la stessa; senza password no. La
        # parte pubblica si toglie prima, perche' la prova possa riuscire solo aprendo davvero quella privata
        os.unlink(privata + ".pub")
        codice, uscita, _ = lancia([KEYGEN, "-y", "-f", privata], ambiente=con_la_frase, attesa=60)
        if codice != 0 or uscita.split()[:2] != pubblica.split()[:2]:
            raise Errore("la chiave creata non si apre con la password impostata: non viene consegnata, riprovare")
        senza = {k: v for k, v in os.environ.items() if not k.startswith("SSH_ASKPASS")}
        codice, _, _ = lancia([KEYGEN, "-y", "-P", "", "-f", privata], ambiente=dict(senza, SSH_ASKPASS_REQUIRE="never"),
                              attesa=60)
        if codice == 0:
            raise Errore("la chiave creata si apre anche senza password: questo ssh-keygen non ha applicato la password impostata "
                         "(serve OpenSSH 8.4 o più recente). La chiave non viene consegnata")
        with open(privata, "rb") as f:
            dati = f.read()
        fd = os.open(consegna, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)     # mai leggibile da altri, nemmeno un attimo
        with os.fdopen(fd, "wb") as f:
            f.write(dati)
        os.chmod(consegna, 0o600)
    if scelta:
        with open(scelta, "w", encoding="utf-8") as f:
            f.write(f"chiave-{nome}")
    try:
        aggiungi_la_chiave(percorsi[0], pubblica)
    except OSError as e:
        try:
            os.unlink(consegna)
        except OSError:
            pass
        raise Errore(f"impossibile scrivere la chiave nel server ({percorsi[0]}: {e.strerror})")
    fp = impronta(m.group(2))
    ok(f"chiave {nome} creata: il server la accetta da ora (ED25519 {fp})")
    dominio = os.environ.get("TAKIT_DOMINIO") or "INDIRIZZO-DEL-SERVER"
    server = impronte_del_server()
    passo("Istruzioni")
    nota("1. Scaricare il file qui sotto (si scarica una sola volta) e conservarlo solo su quel computer o telefono: è protetto")
    nota("   dalla password impostata, e senza quella è inutilizzabile.")
    nota("2. Dal computer: aprire il Terminale (su Windows, PowerShell) e scrivere")
    nota(f"     ssh -i PERCORSO-DEL-FILE root@{dominio}")
    nota("   al posto di PERCORSO-DEL-FILE, il file scaricato (si può trascinare nella finestra). Su macOS e Linux, la")
    nota("   prima volta, prima: chmod 600 PERCORSO-DEL-FILE")
    nota("   Viene richiesta la password della chiave, non quella del server.")
    nota(f"3. Dal telefono: un'app come Termius. Tra le chiavi, importare questo file; poi aggiungere un server {dominio}, utente root,")
    nota("   con questa chiave.")
    if server:
        nota("4. La prima volta il programma chiede se fidarsi del server. Rispondere sì solo se mostra una di queste impronte:")
        for tipo, fp_server in server:
            nota(f"     {fp_server} ({tipo})")
    nota(f"{5 if server else 4}. Dopo il primo accesso riuscito con la chiave, tornare qui: \"Disattiva l'accesso con la password\".")
    in_breve(f"✔ Chiave {nome} creata e già accettata dal server. Il file da scaricare è qui sotto.")
    return 0


def togli(righe: List[str]) -> int:
    nome = (righe[0] if righe else "").strip()
    if not RE_NOME.match(nome):
        raise Errore("il nome della chiave deve essere senza spazi, da 5 a 40 caratteri: lettere senza accento, cifre e trattini")
    passo("Rimuovi una chiave")
    imp = impostazione()
    chiavi = leggi_le_chiavi(file_delle_chiavi(imp))
    sue = [c for c in chiavi if c["nome"] == nome]
    if not sue:
        nomi = sorted({c["nome"] for c in chiavi if c["nome"]})
        raise Errore(f"non c'è una chiave creata qui che si chiama {nome}"
                     + (f". Quelle create qui: {', '.join(nomi)}" if nomi else ": dalla console non ne è stata creata nessuna"))
    if not con_la_password(imp) and len(chiavi) == len(sue):
        raise Errore("è l'ultima chiave e l'accesso con la password è spento: senza, dal terminale non entrerebbe più nessuno. "
                     "Prima creare un'altra chiave, oppure riattivare l'accesso con la password")
    tolte = 0
    for p in sorted({c["file"] for c in sue}):
        tolte += togli_la_chiave(p, nome)
    if not tolte:
        raise Errore(f"la chiave {nome} non si è lasciata togliere")
    ok(f"tolta la chiave {nome}: da adesso il server la rifiuta. Chi è già entrato con lei resta collegato finché non esce")
    in_breve(f"✔ Chiave {nome} tolta.")
    return 0


def _rimetti(prima: Optional[bytes]) -> None:
    p = os.path.join(CARTELLA_SSHD, NOME_FILE)
    if prima is None:
        try:
            os.unlink(p)
        except FileNotFoundError:
            pass
    else:
        scrivi_sicuro(p, prima, 0o644)


def spegni() -> int:
    passo("Accesso con la password")
    imp = impostazione()
    if not con_la_password(imp):
        ok("è già disattivato: si entra solo con una chiave")
        in_breve("✔ Nel server si entra solo con una chiave. Nessuna modifica.")
        return 0
    chiavi = leggi_le_chiavi(file_delle_chiavi(imp))
    if not chiavi:
        raise Errore("nel server non c'è nessuna chiave: spenta la password, dal terminale non entrerebbe più nessuno. Prima "
                     "\"Crea una chiave per entrare nel server\" ed entrare una volta con quella")
    visti = ingressi()
    if visti is None:
        raise Errore("impossibile leggere nel registro di sistema gli accessi: senza un accesso riuscito con una chiave "
                     "la password non viene disattivata")
    per_impronta = {c["impronta"]: c for c in chiavi}
    da = time.time() - GIORNI_PER_SPEGNERE * 86400
    buoni = [x for x in visti if x["metodo"] == "publickey" and x["utente"] == "root" and x["impronta"] in per_impronta
             and x["quando"] >= da]
    if not buoni:
        raise Errore(f"nel registro non risulta, negli ultimi {GIORNI_PER_SPEGNERE} giorni, alcun accesso come "
                     "amministratore con una delle chiavi presenti. Prima entrare con la chiave (come spiega \"Crea una "
                     "chiave per entrare nel server\"), poi premere di nuovo questo pulsante")
    ultimo = buoni[-1]
    ok(f"la chiave {etichetta(per_impronta[ultimo['impronta']])} ha funzionato: ingresso del {quando(ultimo['quando'])}, "
       f"da {ultimo['da']}")
    if not os.path.isdir(CARTELLA_SSHD):
        raise Errore(f"manca la cartella {CARTELLA_SSHD}: questo server non legge l'impostazione di ssh a pezzi, e da qui "
                     "non la cambio")
    p = os.path.join(CARTELLA_SSHD, NOME_FILE)
    prima = leggi_byte(p)
    scrivi_sicuro(p, IMPOSTAZIONE.encode(), 0o644)
    codice, uscita, errore = _sshd("-t")
    if codice != 0:
        _rimetti(prima)
        raise Errore(f"il programma sshd rifiuta la nuova configurazione ({ultima_riga(errore, uscita)}): rimossa, nessuna "
                     "modifica")
    try:
        dopo = impostazione()
    except Errore:
        _rimetti(prima)
        raise
    if con_la_password(dopo) or dopo.get("permitrootlogin", "").lower() == "yes":
        _rimetti(prima)
        raise Errore(f"un'altra impostazione del server tiene accesa la password: un file in {CARTELLA_SSHD} che viene prima "
                     f"di {NOME_FILE}, una sezione Match in /etc/ssh/sshd_config, oppure /etc/ssh/sshd_config che non legge "
                     "quella cartella (manca la riga Include). Nessuna modifica: da verificare dal terminale con i manutentori "
                     "dello stack")
    perche = ricarica()
    if perche:
        _rimetti(prima)
        raise Errore(f"{perche}: nuova configurazione rimossa, nessuna modifica")
    adesso = offerti(dopo)
    if adesso is not None and con_la_password_offerta(adesso):
        _rimetti(prima)
        ricarica()
        raise Errore(f"dopo averle fatto rileggere l'impostazione, il programma in funzione offre ancora: {detti(adesso)}. "
                     "Configurazione precedente ripristinata")
    if adesso is None:
        ok("disattivato nella configurazione, che il programma ssh ha riletto")
        avviso("prova di collegamento da 127.0.0.1 non riuscita: \"Mostra le modalità di accesso\" la ripete")
    else:
        ok(f"disattivato: il programma in funzione offre solo: {detti(adesso)}")
    in_breve("✔ Da ora nel server si entra solo con una chiave. Chi è già collegato resta collegato.",
             "  In caso di perdita delle chiavi: da questa pagina, \"Riattiva l'accesso con la password\".")
    return 0


def riaccendi() -> int:
    passo("Accesso con la password")
    p = os.path.join(CARTELLA_SSHD, NOME_FILE)
    prima = leggi_byte(p)
    if prima is None:
        imp = impostazione()
        if con_la_password(imp):
            ok("è già acceso")
            in_breve("✔ Nel server si entra anche con la password. Nessuna modifica.")
            return 0
        raise Errore("la password non è stata disattivata dalla console, ma da un'altra impostazione del server. Da qui non "
                     "viene modificata: da verificare dal terminale con i manutentori dello stack")
    os.unlink(p)
    codice, uscita, errore = _sshd("-t")
    if codice != 0:
        _rimetti(prima)
        raise Errore(f"senza il file della console il programma sshd rifiuta la configurazione ({ultima_riga(errore, uscita)}): "
                     "il file è stato ripristinato")
    perche = ricarica()
    if perche:
        _rimetti(prima)
        raise Errore(f"{perche}: configurazione precedente ripristinata")
    imp = impostazione()
    adesso = offerti(imp)
    if not con_la_password(imp):
        avviso("impostazione della console rimossa, ma la password resta disattivata per un'altra impostazione del server")
        in_breve("Nel server si entra ancora solo con una chiave.")
        return 1
    if root_con_la_password(imp):
        ok("riattivato: si entra di nuovo anche con la password, anche come amministratore (root)")
    else:
        ok("riattivato, ma non per l'amministratore (root): per questo utente l'impostazione del server ammette solo le chiavi")
    if adesso is not None and not con_la_password_offerta(adesso):
        avviso(f"il programma in funzione offre ancora solo: {detti(adesso)}")
    in_breve("✔ Nel server si entra di nuovo anche con la password. Con una nuova chiave, disattivarlo di nuovo da qui.")
    return 0


def blocco() -> int:
    passo("Blocco dei tentativi")
    if not fail2ban_presente():
        installa_fail2ban()
    porta = "ssh"
    try:
        porta = (impostazione().get("port") or "ssh").split()[0]
    except Errore as e:
        avviso(f"{e}: blocco la porta di ssh di fabbrica (22)")
    prima = _scrivi_blocco(BLOCCO.format(porta=porta))
    perche = _riparti_fail2ban()
    if perche:
        _rimetti_blocco(prima)
        _riparti_fail2ban()
        raise Errore(f"{perche}. Configurazione precedente ripristinata")
    b = _aspetta_il_blocco(True)
    if not b or not b.get("attivo"):
        _rimetti_blocco(prima)
        _riparti_fail2ban()
        raise Errore("fail2ban è ripartito, ma il blocco per ssh non risulta acceso"
                     + (f" ({b['perche']})" if b and b.get("perche") else "") + ". Configurazione precedente ripristinata")
    ok(f"attivo: {come_blocca()}")
    nota(f"Blocca solo la porta di ssh ({porta}): la console resta raggiungibile. Si riattiva automaticamente al riavvio del server.")
    nota(f"Indirizzi bloccati ora: {b['bloccati_ora']}. Tentativi errati già contati: {b['falliti']}.")
    in_breve(f"✔ Blocco dei tentativi attivo: {come_blocca()}.",
             "  Se blocca l'amministratore dopo più password errate: da questa pagina \"Rimuovi tutti i blocchi\".")
    return 0


def sblocca() -> int:
    passo("Blocco dei tentativi")
    b = blocco_adesso()
    if not b or not b.get("attivo"):
        raise Errore("il blocco dei tentativi non è attivo: nulla da sbloccare")
    codice, uscita, errore = lancia([FAIL2BAN, "unban", "--all"], attesa=60)
    if codice != 0:
        raise Errore(f"fail2ban non è riuscito a togliere i blocchi ({ultima_riga(errore, uscita)})")
    tolti = uscita.strip() if uscita.strip().isdigit() else str(b["bloccati_ora"])
    ok(f"tolti tutti i blocchi ({tolti}): chiunque può riprovare a entrare. Il blocco resta acceso per i prossimi errori")
    in_breve(f"✔ Tolti tutti i blocchi ({tolti}).")
    return 0


def spegni_blocco() -> int:
    passo("Blocco dei tentativi")
    b = blocco_adesso()
    if not b or not b.get("attivo"):
        ok("è già disattivato")
        in_breve("✔ Il blocco dei tentativi è disattivato. Nessuna modifica.")
        return 0
    prima = _scrivi_blocco(BLOCCO_SPENTO)
    perche = _riparti_fail2ban()
    if perche:
        _rimetti_blocco(prima)
        _riparti_fail2ban()
        raise Errore(f"{perche}. Configurazione precedente ripristinata")
    b = _aspetta_il_blocco(False)
    if b and b.get("attivo"):
        raise Errore("disattivazione scritta, ma fail2ban lo mantiene attivo: lo attiva un'altra impostazione di fail2ban")
    ok("disattivato: chi sbaglia la password può riprovare senza limiti. fail2ban resta installato")
    in_breve("✔ Blocco dei tentativi disattivato. Si riattiva da qui, \"Attiva il blocco dei tentativi\".")
    return 0


def main(argomenti=None) -> int:
    ap = argparse.ArgumentParser(description="Accesso al server dal terminale: chiavi al posto della password.")
    ap.add_argument("comando", choices=("stato", "mostra", "crea", "togli", "spegni", "riaccendi", "blocco", "sblocca",
                                        "spegni-blocco"))
    a = ap.parse_args(argomenti)
    righe = sys.stdin.read().split("\n") if a.comando in ("crea", "togli") else []
    if a.comando != "stato":
        print("== Accesso al server", flush=True)
    try:
        if a.comando == "stato":
            return stato()
        if a.comando == "mostra":
            return mostra()
        if a.comando == "crea":
            return crea(righe)
        if a.comando == "togli":
            return togli(righe)
        if a.comando == "spegni":
            return spegni()
        if a.comando == "blocco":
            return blocco()
        if a.comando == "sblocca":
            return sblocca()
        if a.comando == "spegni-blocco":
            return spegni_blocco()
        return riaccendi()
    except Errore as e:
        if a.comando == "stato":
            print(str(e)[:200])
            return 1
        AVVISI.clear()
        print(f"\n== In breve\nERRORE: {maiuscola(str(e))}.")
        return 1


if __name__ == "__main__":
    sys.exit(main())
