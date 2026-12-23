#!/usr/bin/env python3
"""Vigilanza sul server: i controlli che non riguardano un modulo solo.

Un modulo che non risponde lo trova salute.py. Qui c'e' quello che puo' guastare tutti i moduli insieme, o
che resta nascosto dietro una porta che risponde: disco pieno, memoria finita, rete caduta, un contenitore
fermo dietro a un modulo che sembra a posto, un riavvio che nessuno ha chiesto, l'orologio sbagliato, un disco
diventato lento.

Da dove vengono le regole: dal "Guard Dog" di infra-TAK 10.4.1-alpha (scripts/guarddog/, Copyright (C) 2026
Andreas Johansson, TAKWERX, AGPL-3.0-or-later), studiato il 19/11/2026. Da li' sono prese le soglie e i casi
(disco a 80 e 90 per cento; memoria di scambio piena con poca memoria libera per due controlli di fila; rete
provata anche senza ping e data per caduta dopo tre controlli; lentezza del disco solo se dura tre ore, o se
e' un blocco; riavvio classificato dal diario del sistema). Il programma e' scritto da capo, in Python, per
un impianto dove tutto gira in contenitori. In piu' rispetto a infra-TAK: i posti per i file (inode), la
previsione di quando il disco si riempie, i processi fermati dal sistema per mancanza di memoria letti dal
contatore del sistema e non da un registro, i contenitori che ripartono di continuo, l'orologio.

Ogni controllo restituisce {"id", "nome", "tipo": "ok" | "avviso" | "errore" | "ignoto", "testo"} e, se e'
un fatto successo in un momento preciso (un riavvio, un processo fermato), "evento": quando. Niente di quello
che c'e' qui cambia qualcosa sul server: misura e basta. Solo libreria standard di Python.
"""
import ipaddress
import json
import os
import re
import socket
import subprocess
import time
import urllib.parse
import urllib.request
from typing import Dict, List, Optional, Set, Tuple

DISCO_AVVISO, DISCO_ERRORE = 80, 90        # per cento usato
POSTI_AVVISO = 90                          # per cento dei posti per i file (inode)
GIORNI_AL_PIENO = 14                       # si avvisa se al ritmo di adesso il disco si riempie prima
STORIA_DISCO = 7 * 24                      # un campione all'ora, sette giorni
SCAMBIO_PIENO = 90                         # per cento della memoria di scambio
MARGINE_MEMORIA = 1.3                      # memoria libera che servirebbe per svuotare lo scambio
SENZA_SCAMBIO = 5                          # per cento di memoria disponibile, dove lo scambio non c'e'
GIRI_MEMORIA = 2
GIRI_RETE = 3
GIRI_OROLOGIO = 3
BERSAGLI = (("1.1.1.1", 443), ("8.8.8.8", 53), ("9.9.9.9", 443))
LENTO_MS, BLOCCO_MS = 10.0, 30.0           # millisecondi per una scrittura confermata dal disco
CAMPIONI_LENTO, CAMPIONI_BLOCCO = 36, 3    # 36 giri sono tre ore
SCRITTURE = 48
RIAVVII_DI_FILA = 3                        # ripartenze di un contenitore tra un giro e l'altro
QUANTO_RESTA_UN_FATTO = 24 * 3600
LAVORATORE_DEL_LOGIN = "takit-identita-worker-1"      # il contenitore di Authentik che invia le email
GIRI_NOME_POSTA = 2                        # un nome che non si trova una volta sola non e' un guasto
TENTATIVI_EMAIL = 2                        # un invio fallito una volta sola si ripete da solo dopo mezzo minuto

ORDINATO = re.compile(r"systemd-shutdown|Reached target.{0,40}(Reboot|Power-Off|System Shutdown|Shutdown)|"
                      r"System is (rebooting|powering down|halting)|The system will (reboot|power off)", re.I)
DA_FUORI = re.compile(r"Power key pressed|guest-shutdown|ACPI.{0,30}power button", re.I)


class Sonde:
    """Come si legge il server vero. Le prove ne usano una finta."""

    def spazio(self, percorso: str) -> Optional[dict]:
        try:
            v, dove = os.statvfs(percorso), os.stat(percorso).st_dev
        except OSError:
            return None
        usati, liberi = (v.f_blocks - v.f_bfree) * v.f_frsize, v.f_bavail * v.f_frsize
        if usati + liberi <= 0:
            return None
        posti = 0 if not v.f_files else round((v.f_files - v.f_ffree) * 100 / v.f_files)
        return {"dove": dove, "usati": usati, "liberi": liberi, "posti": posti,
                "pieno": -(-usati * 100 // (usati + liberi))}          # arrotondato in su, come fa df

    def memoria(self) -> Optional[Dict[str, int]]:
        try:
            with open("/proc/meminfo", encoding="ascii") as f:
                righe = f.read().splitlines()
        except OSError:
            return None
        m = {}
        for r in righe:
            nome, _, resto = r.partition(":")
            pezzi = resto.split()
            if pezzi and pezzi[0].isdigit():
                m[nome] = int(pezzi[0])
        return m if "MemTotal" in m else None

    def uccisi(self) -> Optional[int]:
        """Quanti processi il sistema ha fermato per mancanza di memoria da quando e' acceso."""
        try:
            with open("/proc/vmstat", encoding="ascii") as f:
                for r in f:
                    if r.startswith("oom_kill "):
                        return int(r.split()[1])
        except (OSError, ValueError):
            pass
        return None

    def avvio(self) -> str:
        try:
            with open("/proc/sys/kernel/random/boot_id", encoding="ascii") as f:
                return f.read().strip()
        except OSError:
            return ""

    def acceso_da(self) -> Optional[int]:
        try:
            with open("/proc/uptime", encoding="ascii") as f:
                return int(float(f.read().split()[0]))
        except (OSError, ValueError, IndexError):
            return None

    def collega(self, indirizzo: str, porta: int) -> bool:
        try:
            socket.create_connection((indirizzo, porta), timeout=4).close()
            return True
        except OSError:
            return False

    def _chiedi(self, comando: List[str], attesa: int = 15) -> Optional[str]:
        try:
            r = subprocess.run(comando, capture_output=True, text=True, timeout=attesa, check=False)
        except (OSError, subprocess.SubprocessError):
            return None
        return r.stdout if r.returncode == 0 else None

    def orologio(self) -> Optional[bool]:
        uscita = self._chiedi(["timedatectl", "show", "-p", "NTPSynchronized", "--value"], 8)
        return None if uscita is None or uscita.strip() not in ("yes", "no") else uscita.strip() == "yes"

    def lentezza(self, cartella: str) -> Optional[float]:
        """Millisecondi che il disco impiega a confermare una scrittura piccola: e' quello che aspetta un
        database a ogni operazione. 48 scritture da 4 KB, meno di un decimo di secondo su un disco sano."""
        percorso = os.path.join(cartella, f".prova-disco-{os.getpid()}")
        pezzo = b"\0" * 4096
        try:
            fd = os.open(percorso, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
        except OSError:
            return None
        try:
            inizio = time.monotonic()
            for _ in range(SCRITTURE):
                os.write(fd, pezzo)
                os.fsync(fd)
            return round((time.monotonic() - inizio) * 1000 / SCRITTURE, 2)
        except OSError:
            return None
        finally:
            os.close(fd)
            try:
                os.unlink(percorso)
            except OSError:
                pass

    def contenitori(self, docker: str) -> Optional[List[dict]]:
        """I contenitori dello stack (si chiamano tutti takit-...), accesi e fermi."""
        nomi = self._chiedi([docker, "ps", "-aq", "--filter", "name=^takit-"])
        if nomi is None:
            return None
        if not nomi.split():
            return []
        uscita = self._chiedi([docker, "inspect", "--format", "{{json .}}"] + nomi.split(), 30)
        if uscita is None:
            return None
        trovati = []
        for riga in uscita.splitlines():
            try:
                c = json.loads(riga)
            except ValueError:
                continue
            st = c.get("State") or {}
            trovati.append({"nome": str(c.get("Name", "")).lstrip("/"), "stato": st.get("Status", ""),
                            "salute": (st.get("Health") or {}).get("Status", ""),
                            "riavvii": int(c.get("RestartCount") or 0), "senza_memoria": bool(st.get("OOMKilled")),
                            "riparte": ((c.get("HostConfig") or {}).get("RestartPolicy") or {}).get("Name", "")})
        return trovati

    def accesso_ssh(self) -> Optional[Dict[str, str]]:
        """Come e' impostato davvero l'ingresso nel server dal terminale (quello che dice il programma, non il file)."""
        # (su Ubuntu ssh si accende dal socket al primo collegamento: fino ad allora sshd -T non risponde, e il
        # controllo resta "non si sa". La sorveglianza guarda e basta: non crea nemmeno la cartella che gli manca)
        uscita = self._chiedi(["sshd", "-T"], 10)
        if uscita is None:
            return None
        return {r.split(" ", 1)[0].lower(): r.split(" ", 1)[1].strip().lower() for r in uscita.splitlines() if " " in r}

    def blocco_ssh(self) -> Optional[Dict[str, int]]:
        """Il blocco dei tentativi (fail2ban, prigione "sshd"): None se non c'e' o non lavora, altrimenti i suoi conti."""
        uscita = self._chiedi(["fail2ban-client", "status", "sshd"], 15)
        if not uscita or "Status for the jail: sshd" not in uscita:
            return None
        conto = lambda voce: int((re.search(re.escape(voce) + r":\s*(\d+)", uscita) or [0, 0])[1])
        return {"bloccati_ora": conto("Currently banned"), "bloccati": conto("Total banned"), "falliti": conto("Total failed")}

    def aggiornamenti_di_sicurezza(self) -> Tuple[Optional[bool], Optional[int]]:
        """(se il sistema li installa da solo, quanti ne aspettano). None dove non si riesce a sapere."""
        accesi, aspettano = None, None
        try:
            with open("/etc/apt/apt.conf.d/20auto-upgrades", encoding="utf-8") as f:
                accesi = bool(re.search(r'Unattended-Upgrade\s+"1"', f.read()))
        except OSError:
            accesi = False if os.path.exists("/usr/bin/apt-get") else None
        try:
            with open("/var/lib/update-notifier/updates-available", encoding="utf-8") as f:
                testo = f.read()
            trovato = re.search(r"(\d+) of these updates? (?:is a|are) (?:standard )?security updates?", testo)
            aspettano = int(trovato.group(1)) if trovato else (0 if re.search(r"\d+ updates? can be applied", testo) else None)
        except (OSError, ValueError):
            pass
        return accesi, aspettano

    def permessi(self, percorso: str) -> Optional[int]:
        try:
            return os.stat(percorso).st_mode & 0o777
        except OSError:
            return None

    def porte_in_ascolto(self) -> Optional[Set[int]]:
        """Le porte che si raggiungono da internet: quelle su cui il server ascolta da qualunque indirizzo
        e quelle legate a un suo indirizzo pubblico. Non contano quelle sul server stesso (127.0.0.1, ::1)
        e quelle su indirizzi privati (le reti dei contenitori, una rete privata tra server)."""
        uscita = self._chiedi(["ss", "-H", "-ltn"], 10)
        if uscita is None:
            return None
        porte = set()
        for riga in uscita.splitlines():
            pezzi = riga.split()
            if len(pezzi) >= 4:
                dove, _, porta = pezzi[3].rpartition(":")
                if porta.isdigit() and da_fuori(dove):
                    porte.add(int(porta))
        return porte

    def amministratori_del_login(self, segreti: str) -> Optional[List[Tuple[str, bool]]]:
        """Chi amministra il login dello stack, e se ha un secondo fattore: [(nome utente, ce l'ha)]. None se non si
        riesce a saperlo. Lo chiede al login (Authentik) su questo server, con la chiave della gestione che lo stack
        tiene tra i segreti: le persone attive del gruppo "authentik Admins" (non gli account di servizio, che
        entrano con una chiave e non dalla pagina), e per ognuna i suoi secondi fattori confermati. Legge e basta."""
        chiave = ""
        try:
            with open(segreti, encoding="utf-8") as f:
                for riga in f:
                    if riga.startswith("IDENTITA_TOKEN_GESTIONE="):
                        chiave = riga.split("=", 1)[1].strip()
        except OSError:
            return None
        if not chiave:
            return None
        qui = os.environ.get("TAKIT_LOGIN_QUI", "http://127.0.0.1:9000") + "/api/v3/"

        def chiedi(percorso: str):
            domanda = urllib.request.Request(qui + percorso, headers={"Authorization": "Bearer " + chiave,
                                                                      "Accept": "application/json"})
            with urllib.request.urlopen(domanda, timeout=10) as risposta:
                return json.loads(risposta.read(4000000).decode("utf-8"))
        try:
            utenti = chiedi("core/users/?" + urllib.parse.urlencode({"groups_by_name": GRUPPO_CHI_AMMINISTRA,
                                                                     "is_active": "true", "page_size": 200}))
            chi = []
            for u in utenti.get("results", []):
                if u.get("type") in ("service_account", "internal_service_account"):
                    continue
                suoi = chiedi("authenticators/admin/all/?" + urllib.parse.urlencode({"user": u["pk"]}))
                chi.append((str(u.get("username", ""))[:80], any(d.get("confirmed") for d in suoi)))
            return chi
        except Exception:      # noqa: BLE001  il login spento, che riparte o che risponde altro: non si sa
            return None

    def invii_del_login(self, docker: str, secondi: int) -> Optional[List[Tuple[str, str, str]]]:
        """Come sono finiti gli invii di email del login negli ultimi secondi: [(quando, quale, errore)], con l'errore
        vuoto se l'email e' partita. Dal registro del suo lavoratore; None se non si riesce a leggerlo."""
        try:
            r = subprocess.run([docker, "logs", "--since", f"{int(secondi)}s", LAVORATORE_DEL_LOGIN], stdout=subprocess.PIPE,
                               stderr=subprocess.STDOUT, text=True, errors="replace", timeout=30, check=False)
        except (OSError, subprocess.SubprocessError):
            return None
        return invii_nel_registro(r.stdout) if r.returncode == 0 else None

    def nome_dal_login(self, docker: str, nome: str) -> Optional[bool]:
        """Vero se da dentro il lavoratore del login il nome porta a un indirizzo; None se non si riesce a chiederlo."""
        try:
            r = subprocess.run([docker, "exec", LAVORATORE_DEL_LOGIN, "getent", "ahosts", nome], capture_output=True,
                               timeout=30, check=False)
        except (OSError, subprocess.SubprocessError):
            return None
        return {0: True, 2: False}.get(r.returncode)       # 2: getent non lo ha trovato; il resto e' un errore di Docker

    def nome_dal_server(self, nome: str) -> bool:
        try:
            return bool(socket.getaddrinfo(nome, None))
        except OSError:
            return False

    def diario_di_prima(self) -> Optional[str]:
        """Le ultime righe del diario del sistema prima dell'ultimo riavvio."""
        return self._chiedi(["journalctl", "-b", "-1", "-n", "400", "--no-pager", "-o", "cat"], 20)


def invii_nel_registro(testo: str) -> List[Tuple[str, str, str]]:
    """Le righe "Task finished" dell'invio di un'email nel registro del lavoratore di Authentik. Dell'errore si tiene
    solo il tipo (per esempio "gaierror"): il testo puo' contenere indirizzi e nomi utente."""
    trovati = []
    for riga in testo.splitlines():
        if "Task finished" not in riga or "stages.email.tasks.send_mail" not in riga:
            continue
        try:
            d = json.loads(riga[riga.index("{"):])
        except ValueError:
            continue
        if (not isinstance(d, dict) or d.get("event") != "Task finished" or not d.get("task_id") or not d.get("timestamp")
                or not str(d.get("task_name", "")).endswith("stages.email.tasks.send_mail")):
            continue
        errore = "" if d.get("exc") in (None, "", "None") else re.split(r"[^\w.]", str(d["exc"]), maxsplit=1)[0][:60] or "errore"
        trovati.append((str(d["timestamp"]), str(d["task_id"]), errore))
    return trovati


def da_fuori(indirizzo: str) -> bool:
    """Vero se un programma che ascolta su questo indirizzo (come lo scrive ss) si raggiunge da internet."""
    indirizzo = indirizzo.strip("[]").split("%", 1)[0]
    if indirizzo in ("*", "0.0.0.0", "::", ""):
        return True
    try:
        ip = ipaddress.ip_address(indirizzo)
    except ValueError:
        return True   # un indirizzo che non si capisce si conta: meglio un avviso in piu' che una porta aperta non vista
    if isinstance(ip, ipaddress.IPv6Address) and ip.ipv4_mapped is not None:
        ip = ip.ipv4_mapped
    return ip.is_global


def _gb(byte: float) -> str:
    return f"{byte / 1e9:.1f}".replace(".", ",") + " GB"


def _maiuscola(testo: str) -> str:
    return testo[:1].upper() + testo[1:]


def _uno(cid: str, nome: str, tipo: str, testo: str, **altro) -> dict:
    d = {"id": cid, "nome": nome, "tipo": tipo, "testo": testo}
    d.update({k: v for k, v in altro.items() if v})
    return d


def _di_fila(mem: dict, voce: str, successo: bool) -> int:
    """Quante volte di fila e' successo, contando questa."""
    mem[voce] = int(mem.get(voce) or 0) + 1 if successo else 0
    return mem[voce]


def _disco(sonde: Sonde, imp, mem: dict, adesso: int) -> dict:
    visti, frasi, tipo = set(), [], "ok"
    storia = mem.get("disco") if isinstance(mem.get("disco"), dict) else {}
    for percorso, nome in (("/", "disco del server"), (getattr(imp, "dati", "") or "", "disco dei dati")):
        s = sonde.spazio(percorso) if percorso else None
        if not s or s["dove"] in visti:
            continue
        visti.add(s["dove"])
        frase = f"{nome} pieno al {s['pieno']}%, liberi {_gb(s['liberi'])}"
        qui = "errore" if s["pieno"] >= DISCO_ERRORE else "avviso" if s["pieno"] >= DISCO_AVVISO else "ok"
        if s["posti"] >= POSTI_AVVISO:
            frase += f"; usati il {s['posti']}% dei posti per i file"
            qui = "avviso" if qui == "ok" else qui
        # la previsione: un campione all'ora, e si guarda quanto e' cresciuto da quando c'e' storia
        campioni = [c for c in storia.get(str(s["dove"]), []) if isinstance(c, list) and len(c) == 2 and adesso - c[0] <= STORIA_DISCO * 3600]
        if not campioni or adesso - campioni[-1][0] >= 3600:
            campioni.append([adesso, s["usati"]])
        storia[str(s["dove"])] = campioni[-STORIA_DISCO:]
        da, prima = campioni[0]
        if adesso - da >= 24 * 3600 and s["usati"] > prima:
            giorni = s["liberi"] / ((s["usati"] - prima) / ((adesso - da) / 86400))
            if giorni <= GIORNI_AL_PIENO:
                frase += f"; al ritmo degli ultimi {round((adesso - da) / 86400)} giorni si riempie tra {max(1, round(giorni))} giorni"
                qui = "avviso" if qui == "ok" else qui
        frasi.append(frase)
        tipo = max(tipo, qui, key=("ok", "avviso", "errore").index)
    tenuti = {str(d) for d in visti}
    mem["disco"] = {k: c for k, c in storia.items() if k in tenuti}
    if not frasi:
        return _uno("disco", "Spazio sul disco", "ignoto", "impossibile leggere lo spazio sul disco")
    return _uno("disco", "Spazio sul disco", tipo, _maiuscola("; ".join(frasi)) + ".", rimedio="libera-spazio" if tipo != "ok" else "")


def _memoria(sonde: Sonde, mem: dict) -> dict:
    m = sonde.memoria()
    if not m or not m.get("MemTotal"):
        return _uno("memoria", "Memoria", "ignoto", "impossibile leggere la memoria")
    libera, tutta = m.get("MemAvailable", 0) * 1024, m["MemTotal"] * 1024
    scambio, usato = m.get("SwapTotal", 0) * 1024, (m.get("SwapTotal", 0) - m.get("SwapFree", 0)) * 1024
    if scambio:
        stretta = usato * 100 >= scambio * SCAMBIO_PIENO and libera < usato * MARGINE_MEMORIA
        testo = f"disponibili {_gb(libera)} di {_gb(tutta)}; memoria di scambio usata al {round(usato * 100 / scambio)}%"
    else:
        stretta = libera * 100 < tutta * SENZA_SCAMBIO
        testo = f"disponibili {_gb(libera)} di {_gb(tutta)}; nessuna memoria di scambio"
    if _di_fila(mem, "memoria_stretta", stretta) >= GIRI_MEMORIA:
        return _uno("memoria", "Memoria", "avviso", "Memoria quasi esaurita da due controlli consecutivi: " + testo +
                    ". Se la situazione continua, il sistema ferma un processo a caso: il consumo di ogni contenitore è nel Riepilogo.")
    return _uno("memoria", "Memoria", "ok", _maiuscola(testo) + ".")


def _uccisi(sonde: Sonde, mem: dict, adesso: int, contenitori: Optional[List[dict]]) -> dict:
    nome = "Processi fermati per mancanza di memoria"
    quanti, avvio = sonde.uccisi(), sonde.avvio()
    if quanti is None:
        return _uno("uccisi", nome, "ignoto", "questo sistema non tiene il conto")
    v = mem.get("uccisi") if isinstance(mem.get("uccisi"), dict) else {}
    if v.get("avvio") == avvio and quanti > int(v.get("conto") or 0):
        ancora = v.get("fatto") and adesso - int(v.get("fatto") or 0) < QUANTO_RESTA_UN_FATTO
        v["quanti"] = (int(v.get("quanti") or 0) if ancora else 0) + quanti - int(v.get("conto") or 0)
        v["fatto"] = adesso
        v["chi"] = sorted(c["nome"] for c in contenitori or [] if c.get("senza_memoria"))[:6]
    v["avvio"], v["conto"] = avvio, quanti
    mem["uccisi"] = v
    if v.get("fatto") and adesso - int(v["fatto"]) < QUANTO_RESTA_UN_FATTO:
        chi = " Contenitori colpiti: " + ", ".join(v["chi"]) + "." if v.get("chi") else ""
        return _uno("uccisi", nome, "errore" if v["fatto"] == adesso else "avviso",
                    f"Nelle ultime 24 ore il sistema ha fermato {v['quanti']} " + ("processo" if v["quanti"] == 1 else "processi") +
                    " perché la memoria era esaurita." + chi + " Docker li riavvia automaticamente, ma gli utenti collegati sono stati disconnessi.",
                    evento=int(v["fatto"]))
    return _uno("uccisi", nome, "ok", "Nessuno nelle ultime 24 ore.")


def _rete(sonde: Sonde, mem: dict) -> dict:
    fuori = not any(sonde.collega(i, p) for i, p in BERSAGLI)
    giri = _di_fila(mem, "rete_giu", fuori)
    if giri >= GIRI_RETE:
        return _uno("rete", "Collegamento a internet", "errore",
                    f"Il server non raggiunge internet da {giri} controlli consecutivi (circa {giri * 5} minuti): né 1.1.1.1 né 8.8.8.8 "
                    "né 9.9.9.9 rispondono. I telefoni in rete locale possono ancora funzionare, quelli esterni no. "
                    "Di solito la causa è il fornitore del server.")
    return _uno("rete", "Collegamento a internet", "ok", "Un controllo non è riuscito: si attende il successivo." if fuori else "Internet raggiungibile.")


def _contenitori(lista: Optional[List[dict]], mem: dict, accesi: Set[str]) -> dict:
    nome = "Contenitori dei moduli accesi"
    if lista is None:
        return _uno("contenitori", nome, "ignoto", "Docker non risponde")
    prima = mem.get("riavvii") if isinstance(mem.get("riavvii"), dict) else {}
    guai, adesso_riavvii, guardati = [], {}, 0
    for c in lista:
        servizio = re.sub(r"-\d+$", "", c["nome"][len("takit-"):]) if c["nome"].startswith("takit-") else ""
        if c.get("riparte") in ("", "no") or not any(servizio == m or servizio.startswith(m + "-") for m in accesi):
            continue        # un contenitore che fa una cosa e finisce, o di un modulo spento apposta
        guardati += 1
        adesso_riavvii[c["nome"]] = c["riavvii"]
        if c["stato"] != "running":
            guai.append(f"{c['nome']} è fermo ({c['stato'] or 'stato ignoto'})" + (", fermato per mancanza di memoria" if c.get("senza_memoria") else ""))
        elif c["salute"] == "unhealthy":
            guai.append(f"{c['nome']} è acceso, ma il suo controllo interno segnala un malfunzionamento")
        elif c["nome"] in prima and c["riavvii"] - int(prima[c["nome"]]) >= RIAVVII_DI_FILA:
            guai.append(f"{c['nome']} si è riavviato {c['riavvii'] - int(prima[c['nome']])} volte dall'ultimo controllo")
    mem["riavvii"] = adesso_riavvii
    if guai:
        return _uno("contenitori", nome, "errore", "; ".join(guai)[:400] + ". La pagina del modulo può comunque indicare \"risponde\": "
                    "aprire \"Manutenzione\", \"Mostra il registro\".")
    return _uno("contenitori", nome, "ok", f"Tutti i {guardati} contenitori sono accesi e funzionanti." if guardati else "Nessun modulo acceso.")


def come_si_e_spento(diario: Optional[str]) -> Tuple[str, str]:
    """Dal diario del sistema prima del riavvio: ("chiesto" | "da-fuori" | "non-ordinato" | "ignoto", frase)."""
    if diario is None or not diario.strip():
        return "ignoto", "Modalità di spegnimento sconosciuta: il registro di sistema precedente non è disponibile."
    if DA_FUORI.search(diario):
        return "da-fuori", ("Spegnimento dal tasto di accensione: su un server in affitto significa il pannello del "
                            "fornitore o il fornitore stesso.")
    if ORDINATO.search(diario):
        return "chiesto", "Spegnimento regolare: riavvio richiesto dalla console, dal terminale o da un aggiornamento."
    return "non-ordinato", ("Spegnimento non regolare: il registro di sistema si interrompe senza la procedura di spegnimento. Possibili "
                            "cause: interruzione di corrente, blocco della macchina o spegnimento forzato dal fornitore.")


def _riavvio(sonde: Sonde, mem: dict, adesso: int) -> dict:
    nome = "Riavvii del server"
    avvio, acceso = sonde.avvio(), sonde.acceso_da()
    v = mem.get("riavvio") if isinstance(mem.get("riavvio"), dict) else {}
    if avvio and v.get("avvio") and v["avvio"] != avvio:
        partito = adesso - (acceso or 0)
        come, frase = come_si_e_spento(sonde.diario_di_prima())
        fermo = max(0, partito - int(mem.get("giro") or partito))
        v.update({"fatto": partito, "come": come, "frase": frase, "fermo": fermo})
    if avvio:
        v["avvio"] = avvio
    mem["riavvio"] = v
    if v.get("fatto") and adesso - int(v["fatto"]) < QUANTO_RESTA_UN_FATTO:
        quando = time.strftime("%H:%M del %d/%m", time.localtime(int(v["fatto"])))
        fermo = f" Tra l'ultimo controllo precedente e il riavvio sono trascorsi circa {max(1, round(int(v.get('fermo') or 0) / 60))} minuti."
        if v.get("come") == "chiesto":       # un riavvio chiesto non e' un guasto: resta scritto, non avvisa nessuno
            return _uno("riavvio", nome, "ok", f"Il server si è riavviato alle {quando}. {v.get('frase', '')}")
        return _uno("riavvio", nome, "avviso", f"Il server si è riavviato alle {quando} senza una richiesta dello stack. {v.get('frase', '')}{fermo}",
                    evento=int(v["fatto"]))
    return _uno("riavvio", nome, "ok", "Nessun riavvio nelle ultime 24 ore." if acceso is None or acceso >= QUANTO_RESTA_UN_FATTO
                else "Acceso da meno di un giorno; nessun riavvio rilevato dalla sorveglianza.")


def _orologio(sonde: Sonde, mem: dict) -> dict:
    giusto = sonde.orologio()
    if giusto is None:
        mem["orologio_fermo"] = 0
        return _uno("orologio", "Orologio", "ignoto", "il sistema non indica se l'ora è sincronizzata")
    if _di_fila(mem, "orologio_fermo", not giusto) >= GIRI_OROLOGIO:
        return _uno("orologio", "Orologio", "avviso", "L'ora del server non è sincronizzata. Certificati, login e arruolamento dipendono "
                    "dall'ora esatta: se l'orologio si sposta, i telefoni vengono rifiutati senza un motivo apparente.")
    return _uno("orologio", "Orologio", "ok", "Sincronizzato.")


def _lentezza(sonde: Sonde, imp, mem: dict) -> dict:
    nome = "Velocità del disco"
    ms = sonde.lentezza(imp.lavoro)
    campioni = [float(x) for x in mem.get("lentezza", []) if isinstance(x, (int, float))] if isinstance(mem.get("lentezza"), list) else []
    if ms is None:
        return _uno("lentezza", nome, "ignoto", "impossibile scrivere il file di prova")
    campioni = (campioni + [ms])[-CAMPIONI_LENTO:]
    mem["lentezza"] = campioni
    dice = f"{ms:.1f}".replace(".", ",") + " millisecondi per scrittura"
    if len(campioni) >= CAMPIONI_BLOCCO and all(x > BLOCCO_MS for x in campioni[-CAMPIONI_BLOCCO:]):
        return _uno("lentezza", nome, "errore", f"Disco quasi bloccato: {dice} negli ultimi tre controlli (un disco efficiente resta sotto i 5). "
                    "I database rallentano tutto il sistema. Di solito la causa è il fornitore del server: contattarlo.")
    if len(campioni) >= CAMPIONI_LENTO and all(x > LENTO_MS for x in campioni):
        return _uno("lentezza", nome, "avviso", f"Disco lento da tre ore: {dice} (un disco efficiente resta sotto i 5). Se continua, contattare il fornitore del server.")
    return _uno("lentezza", nome, "ok", _maiuscola(dice) + ".")


# ---- sicurezza: come e' messo il server contro chi prova a entrarci. Si guarda e si dice; non si cambia nulla,
# perche' cambiare da soli come si entra in un server e' il modo piu' rapido per restarne chiusi fuori.
GIORNI_DI_ATTESA = 3           # un aggiornamento di sicurezza che aspetta da piu' di cosi' non si installa da solo
GRUPPO_CHI_AMMINISTRA = "authentik Admins"     # come motore.GRUPPO_AMMINISTRATORI: chi entra nella console e nel portale
ORE_SENZA_CODICE = 24          # chi amministra ha un giorno per configurare il codice prima che diventi un avviso
PORTE_DI_SEMPRE = (22, 80, 443)


def _sicuro(cid: str, nome: str, tipo: str, testo: str, **altro) -> dict:
    return dict(_uno(cid, nome, tipo, testo, **altro), gruppo="sicurezza")


def _accesso(sonde: Sonde) -> dict:
    nome = "Ingresso nel server dal terminale"
    s = sonde.accesso_ssh()
    if not s:
        return _sicuro("accesso", nome, "ignoto", "impossibile leggere la configurazione (il programma sshd non risponde)")
    # anche la "tastiera" (keyboard-interactive) fa entrare con una password, quando passa da PAM
    tastiera = (s.get("kbdinteractiveauthentication") or s.get("challengeresponseauthentication")) == "yes" and s.get("usepam") == "yes"
    if s.get("passwordauthentication") == "yes" or tastiera:
        chi = ", anche come amministratore (root)" if s.get("permitrootlogin") == "yes" else ""
        b = sonde.blocco_ssh()
        if b is not None:
            # la scelta del 21/11 (Andrea): la password resta, con il blocco dei tentativi. Non e' piu' una cosa da
            # fare: resta scritta qui, con quello che la rende accettabile
            return _sicuro("accesso", nome, "ok", f"Accesso con password{chi}; chi la sbaglia più volte di seguito viene "
                           f"bloccato (fail2ban: {b['bloccati_ora']} indirizzi bloccati ora). Accettabile se la password è lunga, "
                           "casuale e usata solo qui; una chiave resta più sicura (pagina \"Accesso al server\").",
                           pagina="accesso-server")
        return _sicuro("accesso", nome, "avviso", f"Accesso al server con password{chi}, senza limite ai tentativi di "
                       "indovinarla: su internet i tentativi sono continui, giorno e notte. Dalla pagina \"Accesso al "
                       "server\": \"Attiva il blocco dei tentativi\", oppure una chiave al posto della password. La password deve "
                       "essere lunga, casuale e usata solo qui.", pagina="accesso-server")
    return _sicuro("accesso", nome, "ok", "Accesso solo con chiave: le password vengono rifiutate.")


def _aggiornamenti(sonde: Sonde, mem: dict, adesso: int) -> dict:
    nome = "Aggiornamenti di sicurezza del sistema"
    accesi, aspettano = sonde.aggiornamenti_di_sicurezza()
    if accesi is None and aspettano is None:
        mem.pop("aspettano_da", None)
        return _sicuro("aggiornamenti", nome, "ignoto", "il sistema non indica come sono configurati")
    if aspettano:
        mem.setdefault("aspettano_da", adesso)
    else:
        mem.pop("aspettano_da", None)
    if accesi is False:
        return _sicuro("aggiornamenti", nome, "avviso", "Il sistema non installa automaticamente gli aggiornamenti di sicurezza: le vulnerabilità "
                       "corrette dal produttore restano aperte su questo server. Da riattivare (pacchetto unattended-upgrades) con i manutentori dello stack.")
    da = adesso - int(mem.get("aspettano_da") or adesso)
    if aspettano and da >= GIORNI_DI_ATTESA * 86400:
        return _sicuro("aggiornamenti", nome, "avviso", f"{aspettano} aggiornamenti di sicurezza in attesa da {da // 86400} giorni: "
                       "il sistema dovrebbe installarli automaticamente ogni notte, ma non lo sta facendo. Da verificare con i manutentori dello stack.")
    return _sicuro("aggiornamenti", nome, "ok", "Installazione automatica attiva" + (f"; {aspettano} in attesa per stanotte." if aspettano else "; nessuno in attesa."))


def _segreti(sonde: Sonde, imp) -> dict:
    nome = "File con i segreti"
    guai, visti = [], 0
    for percorso, che in ((getattr(imp, "segreti", ""), "il file dei segreti"), (getattr(imp, "file", ""), "il file dell'impianto")):
        modo = sonde.permessi(percorso) if percorso else None
        if modo is None:
            continue
        visti += 1
        if modo & 0o007:
            guai.append(f"{che} ({percorso}) è {'leggibile e modificabile' if modo & 0o002 else 'leggibile'} da qualunque utente del server")
    if guai:
        return _sicuro("segreti", nome, "errore", _maiuscola("; ".join(guai)) + ". Contiene le password di database, login e "
                       "certificati. Rimedio, dal terminale: chmod o-rwx sul file; poi occorre capire chi ha modificato i permessi.")
    return _sicuro("segreti", nome, "ok" if visti else "ignoto", "Accessibili solo agli utenti autorizzati." if visti else "file da controllare non trovati")


def _porte(sonde: Sonde, attese: Set[int]) -> dict:
    nome = "Porte aperte verso internet"
    aperte = sonde.porte_in_ascolto()
    if aperte is None:
        return _sicuro("porte", nome, "ignoto", "impossibile leggere su quali porte ascolta il server")
    ssh = (sonde.accesso_ssh() or {}).get("port", "")
    previste = set(attese) | set(PORTE_DI_SEMPRE) | ({int(ssh)} if ssh.isdigit() else set())
    in_piu = sorted(aperte - previste)
    if in_piu:
        return _sicuro("porte", nome, "avviso", "Il server accetta collegamenti da qualunque indirizzo anche su porte non previste dallo stack: "
                       + ", ".join(str(p) for p in in_piu[:12]) + ". Se dietro c'è un database o una pagina di amministrazione, chiunque "
                       "su internet può tentare l'accesso. Se non sono state aperte intenzionalmente, vanno chiuse con i manutentori dello stack.")
    return _sicuro("porte", nome, "ok", "Aperte solo quelle previste: " + ", ".join(str(p) for p in sorted(aperte & previste)) + ".")


def _codice(sonde: Sonde, imp, mem: dict, adesso: int, accesi: Set[str]) -> dict:
    """(9/12/2026) Chi amministra da', oltre alla password, un codice dal telefono (2.3.0). Il login lo fa configurare
    al primo accesso: finche' uno non entra, il suo conto ha solo la password. Ed e' un conto escluso dal limite alle
    password sbagliate (perche' nessuno lo possa chiudere fuori sbagliando apposta col suo nome), quindi chi prova a
    indovinarla non ha limiti, e il primo che entra con la password sceglie anche il codice. Capita ad akadmin, se si
    entra sempre con un altro nome; capita a tutti finche' il codice resta spento dopo un guasto. Qui lo si dice."""
    nome = "Codice dal telefono per gli amministratori"
    if "identita" not in accesi:
        mem.pop("senza_codice_da", None)
        return _sicuro("codice", nome, "ok", "Il login dello stack non è attivo: nessun controllo da eseguire.")
    chi = sonde.amministratori_del_login(getattr(imp, "segreti", ""))
    if chi is None:
        return _sicuro("codice", nome, "ignoto", "il login non ha indicato gli amministratori e chi ha il codice")
    senza = sorted(n for n, ha in chi if not ha)
    spento = getattr(imp, "secondo_fattore", True) is False
    if not senza and not spento:
        mem.pop("senza_codice_da", None)
        return _sicuro("codice", nome, "ok", f"Tutti gli amministratori hanno il codice ({len(chi)} su {len(chi)}).")
    nomi = ", ".join(senza[:8]) + (f" e altri {len(senza) - 8}" if len(senza) > 8 else "")
    da = adesso - int(mem.setdefault("senza_codice_da", adesso))
    quanto = f"{da // 86400} giorni" if da >= 2 * 86400 else f"{max(1, da // 3600)} ore"
    if spento:
        frase = ("Il codice per gli amministratori è disattivato (pulsante \"Disattiva il codice per gli amministratori\", nella pagina del login)"
                 + (f": {nomi} accede con la sola password" if senza else "") + ". Risolto il guasto, va riattivato.")
        return _sicuro("codice", nome, "avviso" if da >= ORE_SENZA_CODICE * 3600 else "ok",
                       frase + (f" Situazione invariata da {quanto}." if da >= ORE_SENZA_CODICE * 3600 else ""))
    if da < ORE_SENZA_CODICE * 3600:
        return _sicuro("codice", nome, "ok", f"Codice non ancora configurato: {nomi}. Il login lo farà configurare al "
                       "prossimo accesso.")
    return _sicuro("codice", nome, "avviso", f"Amministratore senza codice dal telefono da {quanto}: {nomi}. Per accedere al suo "
                   "posto basta indovinare la password, e per gli amministratori i tentativi non hanno limite; il primo che entra con "
                   "quella password sceglie anche il codice. Eseguire un accesso con quel nome (il login fa configurare il codice), "
                   "oppure rimuoverlo dagli amministratori.")


def _email_del_login(sonde: Sonde, imp, mem: dict, adesso: int, accesi: Set[str]) -> dict:
    """(23/12/2026) Le email di "Password dimenticata?" le invia il login per conto suo: la Posta di servizio puo'
    risultare a posto mentre quelle non partono, e la pagina del login dice comunque di controllare la posta. Il login
    ripete un invio non riuscito 5 volte, in circa un quarto d'ora, poi lo abbandona. Qui si guardano due cose: se da
    dentro il login il nome del fornitore si trova, e come sono finiti gli ultimi invii."""
    cid, nome = "email-login", "Email del login"
    posta = getattr(imp, "posta", None)
    if "identita" not in accesi or not posta or posta.get("sicurezza") not in ("starttls", "ssl"):
        mem.pop("email_login", None)
        mem["nome_posta_perso"] = 0
        return _uno(cid, nome, "ok", "Il login non invia email: nessun controllo da eseguire.")
    docker = getattr(imp, "docker", "") or "docker"
    v = mem.get("email_login") if isinstance(mem.get("email_login"), dict) else {}
    aperti = {k: x for k, x in (v.get("aperti") or {}).items() if adesso - int(x["quando"]) < QUANTO_RESTA_UN_FATTO}
    visto = str(v.get("visto") or "")
    # dall'ultima lettura riuscita, con un margine; quello che si e' gia' contato si riconosce dall'ora scritta nella riga
    da = min(QUANTO_RESTA_UN_FATTO, max(600, adesso - int(v.get("letto") or adesso - 3600) + 120))
    invii = sonde.invii_del_login(docker, da)
    for quando, quale, errore in sorted(invii or []):
        if quando <= visto:
            continue
        visto = quando
        if errore:
            x = aperti.setdefault(quale, {"volte": 0})
            x.update({"volte": int(x["volte"]) + 1, "quando": adesso, "errore": errore})
        else:
            aperti = {}         # le email ora partono: quelle perse prima non arriveranno, ma il guasto e' finito
    mem["email_login"] = {"aperti": aperti, "visto": visto, "letto": adesso if invii is not None else v.get("letto")}
    trovato = sonde.nome_dal_login(docker, posta["server"])
    if trovato is None and invii is None:
        return _uno(cid, nome, "ignoto", "il login non risponde: impossibile controllare le sue email")
    persi = [x for x in aperti.values() if x["volte"] >= TENTATIVI_EMAIL]
    giri = _di_fila(mem, "nome_posta_perso", trovato is False)
    frasi = []
    if persi:
        quante = "un'email" if len(persi) == 1 else f"{len(persi)} email"
        errori = ", ".join(sorted({x["errore"] for x in persi}))
        frasi.append(f"Il login non è riuscito a inviare {quante} (per esempio \"Password dimenticata?\"; errore: {errori}). "
                     "Chi attende un'email deve richiederla di nuovo, a guasto risolto.")
    if giri >= GIRI_NOME_POSTA or (persi and trovato is False):
        # dove si perde il nome: se il server lo trova e il login no, il guasto e' tra i contenitori e il DNS
        dove = ("Il server invece lo trova: il problema è nel DNS usato dai contenitori (Docker)." if sonde.nome_dal_server(posta["server"])
                else "Non lo trova nemmeno il server: il problema è nel DNS del server o del suo fornitore.")
        frasi.append(f"Il login non trova l'indirizzo del fornitore di posta ({posta['server']}). {dove}")
    if frasi:
        return _uno(cid, nome, "errore", " ".join(frasi) + " Verifica: pagina del login, \"Invia un'email di prova dal login\".")
    if trovato is False:
        return _uno(cid, nome, "ok", "Il fornitore di posta non è stato trovato una volta: si attende il controllo successivo.")
    return _uno(cid, nome, "ok", "Il login trova il fornitore di posta; nessun invio non riuscito in attesa." if trovato and invii is not None
                else "Nessun problema rilevato, ma il controllo è parziale: il login ha risposto solo in parte.")


def controlli(imp, mem: Optional[dict], adesso: int, accesi: Set[str], sonde: Optional[Sonde] = None,
              porte_attese: Optional[Set[int]] = None) -> Tuple[List[dict], dict]:
    """Fa tutti i controlli. "mem" e' quello che questa funzione ha restituito al giro prima (contatori e storia)."""
    sonde = sonde or Sonde()
    mem = dict(mem) if isinstance(mem, dict) else {}
    try:
        contenitori = sonde.contenitori(getattr(imp, "docker", "") or "docker")
    except Exception:      # noqa: BLE001
        contenitori = None
    passi = (lambda: _disco(sonde, imp, mem, adesso), lambda: _memoria(sonde, mem),
             lambda: _uccisi(sonde, mem, adesso, contenitori), lambda: _rete(sonde, mem),
             lambda: _contenitori(contenitori, mem, accesi), lambda: _riavvio(sonde, mem, adesso),
             lambda: _orologio(sonde, mem), lambda: _lentezza(sonde, imp, mem),
             lambda: _accesso(sonde), lambda: _aggiornamenti(sonde, mem, adesso), lambda: _segreti(sonde, imp),
             lambda: _porte(sonde, set(porte_attese or ())), lambda: _codice(sonde, imp, mem, adesso, accesi),
             lambda: _email_del_login(sonde, imp, mem, adesso, accesi))
    nomi = ("disco", "memoria", "uccisi", "rete", "contenitori", "riavvio", "orologio", "lentezza",
            "accesso", "aggiornamenti", "segreti", "porte", "codice", "email-login")
    fatti = []
    for cid, passo in zip(nomi, passi):
        try:
            fatti.append(passo())
        except Exception as e:      # noqa: BLE001  un controllo che si rompe non deve fermare gli altri
            fatti.append(_uno(cid, cid.capitalize(), "ignoto", f"il controllo non è riuscito: {str(e)[:120]}"))
    mem["giro"] = adesso
    return fatti, mem


GRADO = {"ok": 0, "ignoto": 0, "avviso": 1, "errore": 2}


def che_cosa_e_cambiato(prima: List[dict], dopo: List[dict]) -> Tuple[List[dict], List[dict]]:
    """Che cosa va detto a chi amministra: (peggiorati o fatti nuovi, tornati a posto)."""
    vecchi = {c.get("id"): c for c in prima if isinstance(c, dict)}
    peggio, tornati = [], []
    for c in dopo:
        v = vecchi.get(c["id"]) or {}
        adesso, allora = GRADO.get(c["tipo"], 0), GRADO.get(v.get("tipo"), 0)
        if adesso > allora or (adesso and c.get("evento") and c.get("evento") != v.get("evento")):
            peggio.append(c)
        elif not adesso and allora and not v.get("evento"):
            tornati.append(c)
    return peggio, tornati
