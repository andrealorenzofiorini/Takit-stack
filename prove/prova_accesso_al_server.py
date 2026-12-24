"""Accesso al server dal terminale (modulo accesso-server, dalla alfa.31): chiavi al posto della password.

Le prove girano con programmi finti al posto di sshd, ssh, ssh-keygen, systemctl e journalctl, che si comportano come
quelli veri nelle cose che contano qui: sshd legge i file di sshd_config.d in ordine e tiene il primo valore; il
programma in funzione cambia impostazione solo quando systemctl gliela fa rileggere; ssh-keygen chiede la password a
SSH_ASKPASS solo con SSH_ASKPASS_REQUIRE=force; journalctl risponde con le righe del suo registro."""
import base64
import hashlib
import json
import os
import re
import stat
import struct
import subprocess
import sys
import time
import unittest

QUI = os.path.dirname(os.path.abspath(__file__))
RADICE = os.path.dirname(QUI)
sys.path.insert(0, os.path.join(RADICE, "strumenti"))
sys.path.insert(0, QUI)

import finto  # noqa: E402
import vigilanza  # noqa: E402

MODULO = os.path.join(RADICE, "moduli", "accesso-server")
ACCESSO = os.path.join(MODULO, "azioni", "accesso.py")
FRASE_DI_PROVA = "Una frase lunga per la chiave 42!"

COMUNE = r'''
import json, os, sys
Q = os.environ.get("TAKIT_PROVA_FINTI") or os.path.dirname(os.path.abspath(__file__))   # anche per chi e' stato copiato
PREDEFINITI = {"passwordauthentication": "yes", "kbdinteractiveauthentication": "no", "usepam": "yes",
               "permitrootlogin": "without-password", "pubkeyauthentication": "yes",
               "authorizedkeysfile": ".ssh/authorized_keys .ssh/authorized_keys2", "port": "22"}
def registra(chi):
    with open(os.path.join(Q, "chiamate"), "a") as f:
        f.write(chi + " " + json.dumps(sys.argv[1:]) + "\n")
def f2b():
    try:
        return json.load(open(os.path.join(Q, "f2b.json")))
    except OSError:
        return {"acceso": False, "bloccati": [], "falliti": 0, "totale": 0, "sshd": False}
def salva_f2b(s):
    json.dump(s, open(os.path.join(Q, "f2b.json"), "w"))
def prigione_sshd():
    """Come fail2ban: jail.d, prima i .conf poi i .local; vale l'ultimo "enabled" della sezione [sshd]."""
    cartella = os.environ["TAKIT_PROVA_FAIL2BAN_D"]
    nomi = sorted(n for n in os.listdir(cartella) if n.endswith(".conf")) + sorted(n for n in os.listdir(cartella) if n.endswith(".local"))
    acceso, sezione = False, ""
    for n in nomi:
        for riga in open(os.path.join(cartella, n)).read().splitlines():
            r = riga.strip()
            if r.startswith("["):
                sezione = r
            elif sezione == "[sshd]" and r.replace(" ", "").startswith("enabled="):
                acceso = r.split("=", 1)[1].strip() == "true"
    return acceso
def effettiva():
    """Come sshd: i file di sshd_config.d in ordine alfabetico, poi sshd_config; vale il primo valore trovato."""
    cartella = os.environ["TAKIT_PROVA_SSHD_CONFIG_D"]
    valori, rotti = {}, []
    file = [os.path.join(cartella, n) for n in sorted(os.listdir(cartella)) if n.endswith(".conf")]
    for nome in file + [os.path.join(Q, "sshd_config")]:
        if not os.path.exists(nome):
            continue
        for riga in open(nome).read().splitlines():
            r = riga.strip()
            if not r or r.startswith("#"):
                continue
            k, _, v = r.partition(" ")
            if k.lower() not in ("passwordauthentication", "kbdinteractiveauthentication", "usepam", "permitrootlogin",
                                 "pubkeyauthentication", "authorizedkeysfile", "port"):
                rotti.append(k)
            valori.setdefault(k.lower(), v.strip())
    fuori = dict(PREDEFINITI)
    fuori.update(valori)
    if fuori["permitrootlogin"].lower() == "prohibit-password":
        fuori["permitrootlogin"] = "without-password"
    return {k: (v.lower() if k != "authorizedkeysfile" else v) for k, v in fuori.items()}, rotti
'''

SSHD = COMUNE + r'''
registra("sshd")
run = os.environ.get("TAKIT_PROVA_RUN_SSHD")
if run and not os.path.isdir(run):
    sys.stderr.write("Missing privilege separation directory: %s\n" % run)
    sys.exit(255)
if os.path.exists(os.path.join(Q, "sshd-muto")):
    sys.stderr.write("sshd: non risponde\n")
    sys.exit(255)
valori, rotti = effettiva()
if "-t" in sys.argv:
    if rotti:
        sys.stderr.write("/etc/ssh/sshd_config.d/x.conf line 1: Bad configuration option: %s\n" % rotti[0])
        sys.exit(255)
    sys.exit(0)
if "-T" in sys.argv:
    for k, v in sorted(valori.items()):
        print(k, v)
    sys.exit(0)
sys.exit(1)
'''

SYSTEMCTL = COMUNE + r'''
registra("systemctl")
a = sys.argv[1:]
if a[-1:] == ["fail2ban.service"]:
    if a[0] == "restart":
        if os.path.exists(os.path.join(Q, "fail2ban-rotto")):
            sys.stderr.write("Job for fail2ban.service failed because the control process exited with error code.\n")
            sys.exit(1)
        s = f2b()
        s.update(acceso=True, sshd=prigione_sshd(), falliti=0 if not s.get("acceso") else s["falliti"])
        salva_f2b(s)
    sys.exit(0)
if a[:1] == ["show"]:
    print("loaded" if a[-1] == "ssh.service" else "not-found")
    sys.exit(0)
if a[:1] == ["try-reload-or-restart"]:
    if os.path.exists(os.path.join(Q, "ricarico-rotto")):
        sys.stderr.write("Job for ssh.service failed.\n")
        sys.exit(1)
    if not os.path.exists(os.path.join(Q, "ricarico-finto")):
        valori, _ = effettiva()
        json.dump(valori, open(os.path.join(Q, "in-funzione.json"), "w"))
    sys.exit(0)
sys.exit(1)
'''

SSH = COMUNE + r'''
registra("ssh")
if os.path.exists(os.path.join(Q, "ssh-muto")):
    sys.stderr.write("ssh: connect to host 127.0.0.1 port 22: Connection refused\n")
    sys.exit(255)
try:
    valori = json.load(open(os.path.join(Q, "in-funzione.json")))
except OSError:
    valori, _ = effettiva()      # acceso con l'impostazione di adesso
metodi = ["publickey"]
if valori["passwordauthentication"] == "yes":
    metodi.append("password")
if valori["kbdinteractiveauthentication"] == "yes" and valori["usepam"] == "yes":
    metodi.append("keyboard-interactive")
sys.stderr.write("root@127.0.0.1: Permission denied (%s).\n" % ",".join(metodi))
sys.exit(255)
'''

KEYGEN = COMUNE + r'''
import base64, hashlib, struct, subprocess
registra("ssh-keygen")
a = sys.argv[1:]
def valore(opzione):
    return a[a.index(opzione) + 1] if opzione in a else None
def chiedi(domanda):
    if os.environ.get("SSH_ASKPASS_REQUIRE") == "force" and os.environ.get("SSH_ASKPASS"):
        r = subprocess.run([os.environ["SSH_ASKPASS"], domanda], capture_output=True, text=True)
        return r.stdout.split("\n")[0]
    return ""
def h(frase):
    return hashlib.sha256(frase.encode()).hexdigest()
if "-t" in a:
    if os.path.exists(os.path.join(Q, "keygen-vecchio")):
        frase = ""          # un ssh-keygen che non conosce SSH_ASKPASS_REQUIRE: senza tastiera, password vuota
    else:
        frase = chiedi("Enter passphrase (empty for no passphrase): ")
        if frase != chiedi("Enter same passphrase again: "):
            sys.stderr.write("Passphrases do not match.  Try again.\n")
            sys.exit(1)
    blob = struct.pack(">I", 11) + b"ssh-ed25519" + struct.pack(">I", 32) + os.urandom(32)
    pub = "ssh-ed25519 " + base64.b64encode(blob).decode() + " " + valore("-C")
    corpo = base64.b64encode(json.dumps({"pub": pub, "frase": h(frase)}).encode()).decode()
    f = valore("-f")
    open(f, "w").write("-----BEGIN OPENSSH PRIVATE KEY-----\n" + corpo + "\n-----END OPENSSH PRIVATE KEY-----\n")
    os.chmod(f, 0o600)
    open(f + ".pub", "w").write(pub + "\n")
    sys.exit(0)
if "-y" in a:
    f = valore("-f")
    dentro = json.loads(base64.b64decode(open(f).read().splitlines()[1]))
    if dentro["frase"] != h(""):
        frase = valore("-P") if "-P" in a else chiedi("Enter passphrase: ")
        if dentro["frase"] != h(frase):
            sys.stderr.write('Load key "%s": incorrect passphrase supplied to decrypt private key\n' % f)
            sys.exit(255)
    print(dentro["pub"])
    sys.exit(0)
sys.exit(1)
'''

FAIL2BAN = COMUNE + r'''
registra("fail2ban-client")
a = sys.argv[1:]
s = f2b()
if a == ["-t"]:
    cartella = os.environ["TAKIT_PROVA_FAIL2BAN_D"]
    if any("rotto" in open(os.path.join(cartella, n)).read() for n in os.listdir(cartella)):
        sys.stderr.write("ERROR   Failed during configuration: rotto\n")
        sys.exit(255)
    print("OK: configuration test is successful")
    sys.exit(0)
if not s["acceso"]:
    sys.stderr.write("Failed to access socket path: /var/run/fail2ban/fail2ban.sock. Is fail2ban running?\n")
    sys.exit(255)
if a == ["status", "sshd"]:
    if not s["sshd"]:
        sys.stderr.write("Sorry but the jail 'sshd' does not exist\n")
        sys.exit(255)
    print("Status for the jail: sshd\n|- Filter\n|  |- Currently failed:\t1\n|  |- Total failed:\t%d\n"
          "|  `- Journal matches:\t_SYSTEMD_UNIT=ssh.service + _COMM=sshd\n`- Actions\n|  |- Currently banned:\t%d\n"
          "|  |- Total banned:\t%d\n   `- Banned IP list:\t%s" % (s["falliti"], len(s["bloccati"]), s["totale"], " ".join(s["bloccati"])))
    sys.exit(0)
if a == ["unban", "--all"]:
    print(len(s["bloccati"]))
    s["bloccati"] = []
    salva_f2b(s)
    sys.exit(0)
sys.exit(1)
'''

APT = COMUNE + r'''
import shutil
registra("apt-get")
a = sys.argv[1:]
if "install" in a:
    if os.path.exists(os.path.join(Q, "apt-rotto")):
        sys.stderr.write("E: Unable to locate package fail2ban\n")
        sys.exit(100)
    # come il pacchetto di Ubuntu: il programma, la cartella jail.d con il suo defaults-debian.conf, il servizio acceso
    shutil.copy(os.path.join(Q, "fail2ban-client.pronto"), os.environ["TAKIT_PROVA_FAIL2BAN"])
    os.chmod(os.environ["TAKIT_PROVA_FAIL2BAN"], 0o755)
    cartella = os.environ["TAKIT_PROVA_FAIL2BAN_D"]
    os.makedirs(cartella, exist_ok=True)
    open(os.path.join(cartella, "defaults-debian.conf"), "w").write("[DEFAULT]\nbanaction = nftables\nbackend = systemd\n[sshd]\nenabled = true\n")
    salva_f2b({"acceso": True, "bloccati": ["198.51.100.9"], "falliti": 12, "totale": 1, "sshd": True})
sys.exit(0)
'''

JOURNALCTL = COMUNE + r'''
import re, time
registra("journalctl")
a = sys.argv[1:]
if os.path.exists(os.path.join(Q, "registro-rotto")):
    sys.stderr.write("No journal files were found.\n")
    sys.exit(1)
if "-g" in a and os.path.exists(os.path.join(Q, "senza-ricerca")):
    sys.stderr.write("Compiled without pattern matching support\n")
    sys.exit(1)
da = time.mktime(time.strptime(a[a.index("--since") + 1], "%Y-%m-%d %H:%M:%S"))
ricerca = re.compile(a[a.index("-g") + 1]) if "-g" in a else None
formato = a[a.index("-o") + 1]
try:
    righe = open(os.path.join(Q, "registro")).read().splitlines()
except OSError:
    righe = []
for riga in righe:
    quando, _, resto = riga.partition(" ")
    messaggio = resto.split(": ", 1)[1]
    if float(quando) < da or (ricerca and not ricerca.search(messaggio)):
        continue
    print(riga if formato == "short-unix" else messaggio)
'''


def chiave_pubblica(commento: str) -> str:
    blob = struct.pack(">I", 11) + b"ssh-ed25519" + struct.pack(">I", 32) + os.urandom(32)
    return f"ssh-ed25519 {base64.b64encode(blob).decode()} {commento}"


def impronta(riga: str) -> str:
    return "SHA256:" + base64.b64encode(hashlib.sha256(base64.b64decode(riga.split()[1])).digest()).decode().rstrip("=")


class Banco(unittest.TestCase):
    def setUp(self):
        self.base = finto.cartella_temporanea(self)
        self.finti = os.path.join(self.base, "finti")
        os.makedirs(self.finti)
        for nome, testo in (("sshd", SSHD), ("ssh", SSH), ("ssh-keygen", KEYGEN), ("systemctl", SYSTEMCTL),
                            ("journalctl", JOURNALCTL), ("apt-get", APT), ("fail2ban-client.pronto", FAIL2BAN)):
            p = os.path.join(self.finti, nome)
            with open(p, "w") as f:
                f.write("#!" + sys.executable + "\n" + testo)
            os.chmod(p, 0o755)
        self.casa = os.path.join(self.base, "root")
        self.etc = os.path.join(self.base, "etc", "ssh")
        self.cartella_d = os.path.join(self.etc, "sshd_config.d")
        os.makedirs(self.casa)
        os.makedirs(self.cartella_d)
        self.run = os.path.join(self.base, "run", "sshd")
        os.makedirs(self.run)
        self.del_server = chiave_pubblica("root@lab")
        with open(os.path.join(self.etc, "ssh_host_ed25519_key.pub"), "w") as f:
            f.write(self.del_server + "\n")
        # come un server di Hetzner nato con una password: cloud-init la accende in un file suo
        self.scrivi(os.path.join(self.cartella_d, "50-cloud-init.conf"), "PasswordAuthentication yes\n")
        self.scrivi(os.path.join(self.finti, "sshd_config"), "KbdInteractiveAuthentication no\nUsePAM yes\nPermitRootLogin yes\n")
        self.fail2ban = os.path.join(self.base, "usr", "bin", "fail2ban-client")      # c'e' solo dopo l'installazione
        os.makedirs(os.path.dirname(self.fail2ban))
        self.jail_d = os.path.join(self.base, "etc", "fail2ban", "jail.d")
        self.preparazione = os.path.join(self.base, "preparazione")
        os.makedirs(self.preparazione, mode=0o700)
        self.consegna = os.path.join(self.preparazione, "lavoro.dato")
        self.nome_scelto = os.path.join(self.preparazione, "lavoro.nome")
        # il programma ssh in funzione e' partito con l'impostazione di adesso, come all'accensione del server
        subprocess.run([os.path.join(self.finti, "systemctl"), "try-reload-or-restart", "ssh.service"], check=True,
                       env=dict(os.environ, TAKIT_PROVA_SSHD_CONFIG_D=self.cartella_d, TAKIT_PROVA_FAIL2BAN_D=self.jail_d))
        os.unlink(os.path.join(self.finti, "chiamate"))

    def scrivi(self, percorso, testo):
        with open(percorso, "w") as f:
            f.write(testo)

    def leggi(self, percorso):
        try:
            with open(percorso) as f:
                return f.read()
        except OSError:
            return None

    def accesso(self, comando, ingresso="", **ambiente):
        e = dict(os.environ, TAKIT_PROVA_SSHD=os.path.join(self.finti, "sshd"), TAKIT_PROVA_SSH=os.path.join(self.finti, "ssh"),
                 TAKIT_PROVA_SSH_KEYGEN=os.path.join(self.finti, "ssh-keygen"),
                 TAKIT_PROVA_SYSTEMCTL=os.path.join(self.finti, "systemctl"),
                 TAKIT_PROVA_JOURNALCTL=os.path.join(self.finti, "journalctl"), TAKIT_PROVA_SSHD_CONFIG_D=self.cartella_d,
                 TAKIT_PROVA_CHIAVI_DEL_SERVER=self.etc, TAKIT_PROVA_RUN_SSHD=self.run, TAKIT_PROVA_CASA_ROOT=self.casa,
                 TAKIT_PROVA_PAUSA_SSH="0", TAKIT_DOMINIO="lab.esempio.org", TZ="UTC",
                 TAKIT_PROVA_FAIL2BAN=self.fail2ban, TAKIT_PROVA_FAIL2BAN_D=self.jail_d,
                 TAKIT_PROVA_APT=os.path.join(self.finti, "apt-get"), TAKIT_PROVA_PAUSA_FAIL2BAN="0",
                 TAKIT_PROVA_FINTI=self.finti)
        e.update(ambiente)
        return subprocess.run([sys.executable, ACCESSO, comando], input=ingresso, env=e, capture_output=True, text=True,
                              timeout=120)

    def crea(self, nome="pc-andrea", frase=FRASE_DI_PROVA):
        return self.accesso("crea", f"{nome}\n{frase}\n", TAKIT_CONSEGNA=self.consegna, TAKIT_CONSEGNA_NOME=self.nome_scelto)

    @property
    def chiavi(self):
        return os.path.join(self.casa, ".ssh", "authorized_keys")

    def entrato(self, riga_della_chiave, giorni_fa=0.0, metodo="publickey", da="203.0.113.7", utente="root"):
        """Una riga del registro di sshd: un ingresso riuscito."""
        quando = time.time() - giorni_fa * 86400
        coda = f": ED25519 {impronta(riga_della_chiave)}" if metodo == "publickey" else ""
        with open(os.path.join(self.finti, "registro"), "a") as f:
            f.write(f"{quando:.6f} lab sshd[4242]: Accepted {metodo} for {utente} from {da} port 50122 ssh2{coda}\n")

    def sbagliata(self, quante):
        with open(os.path.join(self.finti, "registro"), "a") as f:
            for i in range(quante):
                f.write(f"{time.time() - 60 - i:.6f} lab sshd[{5000 + i}]: Failed password for root from 198.51.100.9 port 4{i} ssh2\n")

    def chiamate(self, chi):
        righe = (self.leggi(os.path.join(self.finti, "chiamate")) or "").splitlines()
        return [json.loads(r.split(" ", 1)[1]) for r in righe if r.split(" ", 1)[0] == chi]


class CreaUnaChiave(Banco):
    def test_la_chiave_entra_nel_server_e_la_privata_si_consegna_protetta(self):
        r = self.crea()
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        # la parte pubblica nel file delle chiavi di root, con il nome e il giorno
        righe = self.leggi(self.chiavi).splitlines()
        self.assertEqual(len(righe), 1)
        self.assertRegex(righe[0], r"^ssh-ed25519 [A-Za-z0-9+/=]+ takit:pc-andrea:\d{4}-\d{2}-\d{2}$")
        self.assertEqual(stat.S_IMODE(os.stat(self.chiavi).st_mode), 0o600)
        self.assertEqual(stat.S_IMODE(os.stat(os.path.dirname(self.chiavi)).st_mode), 0o700)
        # la privata da scaricare: solo per root finche' la console non la consegna, con il nome scelto
        self.assertTrue(self.leggi(self.consegna).startswith("-----BEGIN OPENSSH PRIVATE KEY-----"))
        self.assertEqual(stat.S_IMODE(os.stat(self.consegna).st_mode), 0o600)
        self.assertEqual(self.leggi(self.nome_scelto), "chiave-pc-andrea")
        # la password non passa mai dalla riga di comando
        self.assertNotIn(FRASE_DI_PROVA, json.dumps(self.chiamate("ssh-keygen")))
        # e' protetta: si riapre con la password scelta, non senza
        prova = subprocess.run([os.path.join(self.finti, "ssh-keygen"), "-y", "-P", FRASE_DI_PROVA, "-f", self.consegna],
                               capture_output=True, text=True, env=dict(os.environ, TAKIT_PROVA_SSHD_CONFIG_D=self.cartella_d))
        self.assertEqual(prova.stdout.split()[:2], righe[0].split()[:2])
        # nessuna copia resta accanto al file da consegnare
        self.assertEqual(sorted(os.listdir(self.preparazione)), ["lavoro.dato", "lavoro.nome"])
        # il risultato: l'impronta, il comando con il dominio, l'impronta del server da confrontare, il passo dopo
        self.assertIn(impronta(righe[0]), r.stdout)
        self.assertIn("ssh -i PERCORSO-DEL-FILE root@lab.esempio.org", r.stdout)
        self.assertIn(impronta(self.del_server) + " (ED25519)", r.stdout)
        self.assertIn("\"Disattiva l'accesso con la password\"", r.stdout)
        self.assertNotIn(FRASE_DI_PROVA, r.stdout)

    def test_le_chiavi_che_ci_sono_restano_come_sono(self):
        os.makedirs(os.path.dirname(self.chiavi), mode=0o755)
        di_hetzner = chiave_pubblica("andrea@mac")
        self.scrivi(self.chiavi, "# messa da Hetzner\n" + di_hetzner)        # senza a capo in fondo
        r = self.crea()
        self.assertEqual(r.returncode, 0, r.stdout)
        righe = self.leggi(self.chiavi).splitlines()
        self.assertEqual(righe[:2], ["# messa da Hetzner", di_hetzner])
        self.assertIn("takit:pc-andrea:", righe[2])
        self.assertEqual(self.leggi(self.chiavi + ".takit-prima"), "# messa da Hetzner\n" + di_hetzner)
        # la cartella che altri non possono scrivere resta com'era
        self.assertEqual(stat.S_IMODE(os.stat(os.path.dirname(self.chiavi)).st_mode), 0o755)

    def test_nomi_doppi_o_sbagliati_e_password_mancante(self):
        self.assertEqual(self.crea().returncode, 0)
        prima = self.leggi(self.chiavi)
        r = self.crea()
        self.assertEqual(r.returncode, 1)
        self.assertIn("Esiste già una chiave chiamata pc-andrea", r.stdout)
        for nome, frase in (("pc", FRASE_DI_PROVA), ("pc andrea", FRASE_DI_PROVA), ("telefono", "")):
            r = self.crea(nome, frase)
            self.assertEqual(r.returncode, 1, nome)
            self.assertIn("ERRORE:", r.stdout)
        self.assertEqual(self.leggi(self.chiavi), prima)

    def test_un_ssh_keygen_che_non_prende_la_password_non_consegna_niente(self):
        self.scrivi(os.path.join(self.finti, "keygen-vecchio"), "")
        r = self.crea()
        self.assertEqual(r.returncode, 1)
        self.assertIn("si apre anche senza password", r.stdout)
        self.assertIsNone(self.leggi(self.chiavi))
        self.assertEqual(os.listdir(self.preparazione), [])

    def test_senza_la_cartella_di_lavoro_di_sshd_la_crea_e_riprova(self):
        os.rmdir(self.run)
        r = self.crea()
        self.assertEqual(r.returncode, 0, r.stdout)
        self.assertTrue(os.path.isdir(self.run))


class MostraEStato(Banco):
    def test_chiavi_ultimi_ingressi_e_tentativi(self):
        self.assertEqual(self.crea().returncode, 0)
        os.makedirs(os.path.dirname(self.chiavi), exist_ok=True)
        mia = self.leggi(self.chiavi).splitlines()[0]
        fuori = chiave_pubblica("andrea@mac")
        with open(self.chiavi, "a") as f:
            f.write(fuori + "\n")
        self.entrato("", giorni_fa=3, metodo="password")
        self.entrato(mia, giorni_fa=1)
        self.sbagliata(7)
        r = self.accesso("mostra")
        self.assertEqual(r.returncode, 0, r.stdout)
        self.assertIn("! si entra anche con la password, anche come amministratore (root)", r.stdout)
        self.assertIn("Il programma in funzione offre: chiave, password.", r.stdout)
        self.assertIn("Password sbagliate nelle ultime 24 ore: 7.", r.stdout)
        self.assertRegex(r.stdout, r"✔ pc-andrea, creata qui il \d+/\d+/\d{4}\. ED25519 " + re.escape(impronta(mia))
                         + r"\. Ultimo ingresso il .*, da 203\.0\.113\.7\.")
        self.assertIn("\"andrea@mac\" (messa fuori dalla console). ED25519 " + impronta(fuori) + ". Nel registro non risulta mai usata.",
                      r.stdout)
        self.assertIn(": root, con la chiave pc-andrea, da 203.0.113.7", r.stdout)
        self.assertIn(": root, con la password, da 203.0.113.7", r.stdout)
        self.assertIn("Nel server si entra con la password, senza blocco dei tentativi: \"Attiva il blocco dei tentativi\". "
                      "2 chiavi.", r.stdout)

    def test_la_chiave_di_un_altro_utente_non_risulta_tolta(self):
        self.entrato(chiave_pubblica("casa"), utente="ponte-casa")
        self.entrato(chiave_pubblica("vecchia"))
        r = self.accesso("mostra")
        self.assertRegex(r.stdout, r": ponte-casa, con una chiave di quell'utente \(SHA256:")
        self.assertRegex(r.stdout, r": root, con una chiave che non c'è più \(SHA256:")

    def test_stato_in_una_riga(self):
        r = self.accesso("stato")
        self.assertEqual((r.returncode, r.stdout.strip()), (0, "si entra anche con la password, senza blocco dei tentativi (nessuna chiave)"))
        self.crea()
        r = self.accesso("stato")
        self.assertEqual((r.returncode, r.stdout.strip()), (0, "si entra anche con la password, senza blocco dei tentativi (1 chiave)"))
        # password spenta e nessuna chiave: dal terminale non entra nessuno, ed e' un guasto da dire
        os.unlink(self.chiavi)
        self.scrivi(os.path.join(self.cartella_d, "00-takit-accesso.conf"), "PasswordAuthentication no\n")
        r = self.accesso("stato")
        self.assertEqual(r.returncode, 1)
        self.assertIn("dal terminale non entra nessuno", r.stdout)
        self.scrivi(os.path.join(self.finti, "sshd-muto"), "")
        r = self.accesso("stato")
        self.assertEqual(r.returncode, 1)
        self.assertIn("impossibile leggere la configurazione dell'accesso dal terminale", r.stdout)

    def test_la_tastiera_con_pam_conta_come_password(self):
        os.unlink(os.path.join(self.cartella_d, "50-cloud-init.conf"))
        self.scrivi(os.path.join(self.finti, "sshd_config"), "PasswordAuthentication no\nKbdInteractiveAuthentication yes\nUsePAM yes\n")
        self.assertEqual(self.accesso("stato").stdout.strip(), "si entra anche con la password, senza blocco dei tentativi (nessuna chiave)")


class SpegniERiaccendi(Banco):
    def pronta(self, giorni_fa=0.1):
        self.assertEqual(self.crea().returncode, 0)
        riga = self.leggi(self.chiavi).splitlines()[0]
        self.entrato(riga, giorni_fa=giorni_fa)
        return riga

    @property
    def file_della_console(self):
        return os.path.join(self.cartella_d, "00-takit-accesso.conf")

    def test_spegne_solo_dopo_un_ingresso_con_la_chiave_e_lo_verifica(self):
        r = self.accesso("spegni")
        self.assertEqual(r.returncode, 1)
        self.assertIn("Nel server non c'è nessuna chiave", r.stdout)
        self.assertEqual(self.crea().returncode, 0)
        r = self.accesso("spegni")
        self.assertEqual(r.returncode, 1)
        self.assertIn("alcun accesso come amministratore con una delle chiavi", r.stdout)
        riga = self.leggi(self.chiavi).splitlines()[0]
        self.entrato(riga, giorni_fa=40)        # troppo vecchio
        self.assertEqual(self.accesso("spegni").returncode, 1)
        self.assertIsNone(self.leggi(self.file_della_console))
        self.entrato(riga, giorni_fa=0.01)
        r = self.accesso("spegni")
        self.assertEqual(r.returncode, 0, r.stdout)
        self.assertIn("la chiave pc-andrea ha funzionato", r.stdout)
        self.assertIn("✔ disattivato: il programma in funzione offre solo: chiave", r.stdout)
        self.assertIn("Da ora nel server si entra solo con una chiave", r.stdout)
        testo = self.leggi(self.file_della_console)
        for voce in ("PasswordAuthentication no", "KbdInteractiveAuthentication no", "PermitRootLogin prohibit-password"):
            self.assertIn(voce, testo)
        # prima la prova dell'impostazione, poi il ricarico, poi il collegamento di prova
        sshd = [c for c in self.chiamate("sshd") if "-t" in c]
        self.assertTrue(sshd)
        self.assertIn(["try-reload-or-restart", "ssh.service"], self.chiamate("systemctl"))
        prova = self.chiamate("ssh")[-1]
        for opzione in ("BatchMode=yes", "PubkeyAuthentication=no", "UserKnownHostsFile=/dev/null"):
            self.assertIn(opzione, prova)
        self.assertEqual(prova[-4:], ["-l", "root", "127.0.0.1", "true"])
        self.assertEqual(self.accesso("stato").stdout.strip(), "si entra solo con una chiave (1 chiave)")
        # rifatto: e' gia' spento, niente da cambiare
        r = self.accesso("spegni")
        self.assertEqual(r.returncode, 0)
        self.assertIn("è già disattivato", r.stdout)

    def test_un_altra_impostazione_che_tiene_la_password_non_si_scavalca(self):
        self.pronta()
        self.scrivi(os.path.join(self.cartella_d, "00-aaa.conf"), "PasswordAuthentication yes\n")   # viene prima
        r = self.accesso("spegni")
        self.assertEqual(r.returncode, 1)
        self.assertIn("Un'altra impostazione del server tiene accesa la password", r.stdout)
        self.assertIsNone(self.leggi(self.file_della_console))
        self.assertNotIn(["try-reload-or-restart", "ssh.service"], self.chiamate("systemctl"))

    def test_un_impostazione_rifiutata_da_sshd_si_toglie(self):
        self.pronta()
        self.scrivi(os.path.join(self.finti, "sshd_config"), "Rotto si\n")
        r = self.accesso("spegni")
        self.assertEqual(r.returncode, 1)
        self.assertIn("Il programma sshd rifiuta la nuova configurazione", r.stdout)
        self.assertIsNone(self.leggi(self.file_della_console))

    def test_se_il_programma_in_funzione_offre_ancora_la_password_si_torna_indietro(self):
        self.pronta()
        self.scrivi(os.path.join(self.finti, "ricarico-finto"), "")    # systemctl dice si', ma sshd non rilegge
        r = self.accesso("spegni")
        self.assertEqual(r.returncode, 1)
        self.assertIn("offre ancora: chiave, password", r.stdout)
        self.assertIsNone(self.leggi(self.file_della_console))

    def test_un_ricarico_che_non_riesce_non_cambia_niente(self):
        self.pronta()
        self.scrivi(os.path.join(self.finti, "ricarico-rotto"), "")
        r = self.accesso("spegni")
        self.assertEqual(r.returncode, 1)
        self.assertIn("Impossibile far rileggere la configurazione a ssh.service (systemctl: Job for ssh.service failed.)", r.stdout)
        self.assertIsNone(self.leggi(self.file_della_console))

    def test_senza_registro_non_si_spegne(self):
        self.pronta()
        self.scrivi(os.path.join(self.finti, "registro-rotto"), "")
        r = self.accesso("spegni")
        self.assertEqual(r.returncode, 1)
        self.assertIn("Impossibile leggere nel registro di sistema gli accessi", r.stdout)

    def test_un_journalctl_senza_ricerca_si_legge_lo_stesso(self):
        self.pronta()
        self.scrivi(os.path.join(self.finti, "senza-ricerca"), "")
        self.assertEqual(self.accesso("spegni").returncode, 0)

    def test_l_ultima_chiave_non_si_toglie_a_password_spenta(self):
        self.pronta()
        self.assertEqual(self.accesso("spegni").returncode, 0)
        r = self.accesso("togli", "pc-andrea\n")
        self.assertEqual(r.returncode, 1)
        self.assertIn("È l'ultima chiave e l'accesso con la password è spento", r.stdout)
        self.assertIn("takit:pc-andrea:", self.leggi(self.chiavi))

    def test_riaccende_togliendo_solo_il_file_della_console(self):
        self.pronta()
        self.assertEqual(self.accesso("spegni").returncode, 0)
        r = self.accesso("riaccendi")
        self.assertEqual(r.returncode, 0, r.stdout)
        self.assertIn("riattivato: si entra di nuovo anche con la password, anche come amministratore (root)", r.stdout)
        self.assertIsNone(self.leggi(self.file_della_console))
        self.assertTrue(os.path.exists(os.path.join(self.cartella_d, "50-cloud-init.conf")))
        r = self.accesso("riaccendi")
        self.assertEqual(r.returncode, 0)
        self.assertIn("è già acceso", r.stdout)
        # la password spenta da un'altra impostazione non si tocca
        os.unlink(os.path.join(self.cartella_d, "50-cloud-init.conf"))
        self.scrivi(os.path.join(self.cartella_d, "10-mio.conf"), "PasswordAuthentication no\n")
        r = self.accesso("riaccendi")
        self.assertEqual(r.returncode, 1)
        self.assertIn("La password non è stata disattivata dalla console", r.stdout)


class BloccoDeiTentativi(Banco):
    @property
    def file_della_console(self):
        return os.path.join(self.jail_d, "takit-ssh.local")

    def test_lo_installa_lo_accende_e_lo_verifica(self):
        r = self.accesso("blocco")
        self.assertEqual(r.returncode, 0, r.stdout)
        self.assertIn("fail2ban non è presente: installazione dai pacchetti di Ubuntu", r.stdout)
        self.assertIn("✔ attivo: chi sbaglia la password 5 volte in 10 minuti non può più provare per un'ora", r.stdout)
        self.assertIn("Blocca solo la porta di ssh (22): la console resta raggiungibile", r.stdout)
        self.assertIn("\"Rimuovi tutti i blocchi\"", r.stdout)
        installa = [c for c in self.chiamate("apt-get") if "install" in c][0]
        self.assertIn("fail2ban", installa)
        self.assertIn("python3-systemd", installa)
        self.assertIn("DPkg::Lock::Timeout=300", installa)
        testo = self.leggi(self.file_della_console)
        for voce in ("[sshd]", "enabled = true", "port = 22", "backend = systemd", "maxretry = 5", "findtime = 10m",
                     "bantime = 1h", "bantime.increment = true", "ignoreip = 127.0.0.1/8 ::1", "_COMM=sshd-session"):
            self.assertIn(voce, testo)
        # prima la prova dell'impostazione, poi il riavvio di fail2ban
        f2b = self.chiamate("fail2ban-client")
        self.assertIn(["-t"], f2b)
        self.assertIn(["restart", "fail2ban.service"], self.chiamate("systemctl"))
        # rifatto: non lo reinstalla
        self.assertEqual(self.accesso("blocco").returncode, 0)
        self.assertEqual(len([c for c in self.chiamate("apt-get") if "install" in c]), 1)
        # come si entra e il controllo del modulo lo dicono
        r = self.accesso("mostra")
        self.assertIn("✔ acceso: chi sbaglia la password 5 volte in 10 minuti", r.stdout)
        self.assertIn("Indirizzi bloccati adesso: 1 (198.51.100.9)", r.stdout)
        self.assertIn("✔ Nel server si entra con la password, protetta dal blocco dei tentativi", r.stdout)
        self.assertEqual(self.accesso("stato").stdout.strip(), "si entra anche con la password, con il blocco dei tentativi (nessuna chiave)")

    def test_senza_blocco_lo_dice_e_lo_propone(self):
        r = self.accesso("mostra")
        self.assertIn("! non attivo: fail2ban non è installato. Chi prova a indovinare la password non ha limiti di tentativi", r.stdout)
        self.assertIn("senza blocco dei tentativi: \"Attiva il blocco dei tentativi\"", r.stdout)
        self.assertEqual(self.accesso("stato").stdout.strip(), "si entra anche con la password, senza blocco dei tentativi (nessuna chiave)")

    def test_un_impostazione_rifiutata_o_un_riavvio_che_non_riesce_non_cambiano_niente(self):
        self.assertEqual(self.accesso("blocco").returncode, 0)
        prima = self.leggi(self.file_della_console)
        self.scrivi(os.path.join(self.jail_d, "zz-mio.local"), "rotto\n")
        r = self.accesso("blocco")
        self.assertEqual(r.returncode, 1)
        self.assertIn("Fail2ban rifiuta la nuova configurazione", r.stdout)
        self.assertEqual(self.leggi(self.file_della_console), prima)
        os.unlink(os.path.join(self.jail_d, "zz-mio.local"))
        os.unlink(self.file_della_console)
        self.scrivi(os.path.join(self.finti, "fail2ban-rotto"), "")
        r = self.accesso("blocco")
        self.assertEqual(r.returncode, 1)
        self.assertIn("Fail2ban non riparte (Job for fail2ban.service failed", r.stdout)
        self.assertIsNone(self.leggi(self.file_della_console))

    def test_un_installazione_che_non_riesce(self):
        self.scrivi(os.path.join(self.finti, "apt-rotto"), "")
        r = self.accesso("blocco")
        self.assertEqual(r.returncode, 1)
        self.assertIn("L'installazione di fail2ban non è riuscita (E: Unable to locate package fail2ban)", r.stdout)

    def test_togli_tutti_i_blocchi_e_spegnilo(self):
        r = self.accesso("sblocca")
        self.assertEqual(r.returncode, 1)
        self.assertIn("Il blocco dei tentativi non è attivo", r.stdout)
        self.assertEqual(self.accesso("blocco").returncode, 0)
        r = self.accesso("sblocca")
        self.assertEqual(r.returncode, 0, r.stdout)
        self.assertIn("tolti tutti i blocchi (1)", r.stdout)
        self.assertIn("Indirizzi bloccati adesso: 0", self.accesso("mostra").stdout)
        r = self.accesso("spegni-blocco")
        self.assertEqual(r.returncode, 0, r.stdout)
        self.assertIn("✔ disattivato: chi sbaglia la password può riprovare senza limiti", r.stdout)
        self.assertIn("enabled = false", self.leggi(self.file_della_console))
        self.assertTrue(os.path.exists(self.fail2ban))                 # fail2ban resta installato
        self.assertEqual(self.accesso("stato").stdout.strip(), "si entra anche con la password, senza blocco dei tentativi (nessuna chiave)")
        r = self.accesso("spegni-blocco")
        self.assertIn("è già disattivato", r.stdout)
        # si riaccende senza reinstallare
        self.assertEqual(self.accesso("blocco").returncode, 0)
        self.assertIn("enabled = true", self.leggi(self.file_della_console))
        self.assertEqual(len([c for c in self.chiamate("apt-get") if "install" in c]), 1)

    def test_il_controllo_del_modulo_non_crea_la_cartella_di_ssh(self):
        os.rmdir(self.run)
        r = self.accesso("stato")
        self.assertEqual(r.returncode, 0)
        self.assertIn("ssh non è ancora partito dopo l'accensione del server", r.stdout)
        self.assertFalse(os.path.isdir(self.run))


class TogliUnaChiave(Banco):
    def test_toglie_solo_quella_creata_qui_con_quel_nome(self):
        os.makedirs(os.path.dirname(self.chiavi), mode=0o700)
        fuori = chiave_pubblica("andrea@mac")
        self.scrivi(self.chiavi, fuori + "\n")
        self.assertEqual(self.crea("pc-andrea").returncode, 0)
        self.assertEqual(self.crea("telefono-andrea").returncode, 0)
        r = self.accesso("togli", "pc-andrea\n")
        self.assertEqual(r.returncode, 0, r.stdout)
        righe = self.leggi(self.chiavi).splitlines()
        self.assertEqual(righe[0], fuori)
        self.assertEqual(len(righe), 2)
        self.assertIn("takit:telefono-andrea:", righe[1])
        r = self.accesso("togli", "portatile\n")
        self.assertEqual(r.returncode, 1)
        self.assertIn("Non c'è una chiave creata qui che si chiama portatile. Quelle create qui: telefono-andrea", r.stdout)


class SicurezzaDelServer(unittest.TestCase):
    """Il controllo della sorveglianza che guarda come si entra: manda alla pagina dell'accesso al server."""
    def controllo(self, impostazione, blocco=None):
        class Sonde:
            def accesso_ssh(self):
                return impostazione

            def blocco_ssh(self):
                return blocco
        return vigilanza._accesso(Sonde())

    def test_password_e_tastiera(self):
        c = self.controllo({"passwordauthentication": "yes", "permitrootlogin": "yes"})
        self.assertEqual((c["tipo"], c["pagina"], c["gruppo"]), ("avviso", "accesso-server", "sicurezza"))
        self.assertIn("anche come amministratore (root)", c["testo"])
        self.assertIn("pagina \"Accesso al server\": \"Attiva il blocco dei tentativi\"", c["testo"])
        # la scelta di Andrea: password e blocco dei tentativi. Esce da "Da fare", resta scritto in Sorveglianza
        c = self.controllo({"passwordauthentication": "yes", "permitrootlogin": "yes"}, {"bloccati_ora": 2, "bloccati": 9, "falliti": 80})
        self.assertEqual(c["tipo"], "ok")
        self.assertIn("una chiave resta più sicura", c["testo"])
        c = self.controllo({"passwordauthentication": "no", "kbdinteractiveauthentication": "yes", "usepam": "yes"})
        self.assertEqual(c["tipo"], "avviso")
        c = self.controllo({"passwordauthentication": "no", "kbdinteractiveauthentication": "yes", "usepam": "no"})
        self.assertEqual(c["tipo"], "ok")
        self.assertNotIn("pagina", c)


class LaPagina(unittest.TestCase):
    def test_il_modulo_e_tra_quelli_del_sistema_e_l_avviso_porta_alla_sua_pagina(self):
        import controlla
        s = controlla.carica(RADICE, [])
        self.assertEqual(s.moduli["accesso-server"]["icona"], "lucchetto")
        self.assertEqual(s.errori, [])
        self.assertNotIn("accesso-server", " ".join(s.avvisi))
        with open(os.path.join(RADICE, "console", "pagina.html"), encoding="utf-8") as f:
            t = f.read()
        self.assertIn("vai:x.pagina&&stato.moduli.some(m=>m.id===x.pagina)?x.pagina:\"sorveglianza\"", t)
        self.assertIn("if(m.id===\"accesso-server\"){const c=cartaControlli(\"sicurezza\",\"Modalità di accesso attuale\",\"accesso\");", t)
        self.assertIn("La soluzione più semplice: \\\"Attiva il blocco dei tentativi\\\"", t)
        for profilo in ("centrale", "campo"):
            with open(os.path.join(RADICE, "profili", profilo + ".json"), encoding="utf-8") as f:
                self.assertIn("accesso-server", json.load(f)["moduli"])
        # il programma che da' la password a ssh-keygen si deve poter eseguire, anche dopo un aggiornamento con git
        r = subprocess.run(["git", "-C", RADICE, "ls-files", "-s", "moduli/accesso-server/azioni/frase.sh"], capture_output=True,
                           text=True)
        if r.stdout.strip():
            self.assertTrue(r.stdout.startswith("100755"), r.stdout)


if __name__ == "__main__":
    unittest.main()
