#!/usr/bin/env python3
"""L'impianto: che cosa gira su questo server, e gli attrezzi comuni a console, sorveglianza, copie e motore.

Il file dell'impianto (per esempio /etc/takit-stack/impianto.json) dice quale profilo gira su questo server,
con quale dominio, con quali estensioni, dove stanno i segreti e i dati, a chi mandare gli avvisi e dove
mandare le copie. Nel file non ci sono segreti: quelli stanno in un file a parte, leggibile solo
dall'amministratore.

Solo libreria standard di Python.
"""
import hashlib
import ipaddress
import json
import os
import re
import secrets
import signal
import stat
import subprocess
import sys
import threading
import time
from typing import Dict, List, Optional, Tuple

QUI = os.path.dirname(os.path.abspath(__file__))
RADICE_STACK = os.path.dirname(QUI)
sys.path.insert(0, QUI)
import controlla  # noqa: E402

FORMATO_IMPIANTO = 1
PORTA_PREDEFINITA = 19391
LAVORO_PREDEFINITO = "/var/lib/takit-stack/console"
SEGRETI_PREDEFINITI = "/etc/takit-stack/segreti.env"
DATI_PREDEFINITI = "/var/lib/takit-stack/dati"
MOTORE_PREDEFINITO = "/etc/takit-stack/motore"
ACCESSO_PREDEFINITO = "/etc/takit-stack/accesso"
PORTA_DIRETTA_PREDEFINITA = 19392
RE_PERCORSO = re.compile(r"^/[A-Za-z0-9_./-]{1,200}$")   # niente spazi ne' due punti: finiscono in un elenco
RE_DOMINIO = re.compile(r"^(?=.{4,120}$)[a-z0-9]([a-z0-9-]{0,61}[a-z0-9])?(\.[a-z0-9]([a-z0-9-]{0,61}[a-z0-9])?)+$")
RE_OSPITE = re.compile(r"^(?=.{1,120}$)[A-Za-z0-9]([A-Za-z0-9.-]*[A-Za-z0-9])?$")
RE_EMAIL = re.compile(r"^[A-Za-z0-9._%+-]{1,64}@[A-Za-z0-9.-]{1,120}\.[A-Za-z]{2,24}$")
RE_CONTENITORE = re.compile(r"^[a-z0-9][a-z0-9.-]{1,61}[a-z0-9]$")
RE_SEGRETO_RIGA = re.compile(r"^([A-Z][A-Z0-9_]{2,40})=(.*)$")
RE_COLORI = re.compile(r"\x1b\[[0-9;?]*[A-Za-z]|\x1b[()][A-Za-z0-9]|\r")
RE_SPORCO = re.compile(r"[\x00-\x08\x0b-\x1f\x7f]")
USCITA_MAX = 60000          # caratteri tenuti del risultato di un'azione
USCITA_INIZIO = 15000       # di questi, quanti dall'inizio; il resto dalla fine
ATTESA_SCRIPT = 15 * 60     # dopo questo tempo l'azione viene fermata
INGRESSO_MAX = 4096         # quello che un'azione riceve "da tastiera": poche righe
CHIAVI_IMPIANTO = ("formato", "profilo", "dominio", "estensioni", "radice", "lavoro", "porta", "segreti", "dati",
                   "posta", "copie", "campanello", "motore", "docker", "accesso", "porta_diretta", "github", "icaro",
                   "federazione", "nomi", "certificati", "collegamento", "secondo_fattore")
# Da dove vengono i certificati delle pagine (dal 2/12/2026). "pubblici": Let's Encrypt, serve un nome
# vero su internet (ogni server in uso). "interni": l'ingresso se li firma da solo; serve dove il nome non esiste fuori
# dalla macchina, cioe' nella prova automatica di installazione da zero. Con "interni" telefoni e browser non si fidano.
CERTIFICATI = ("pubblici", "interni")
# I nomi delle pagine (dal 20/11/2026, Andrea: "caddy dovrebbe mostrare tutti gli indirizzi degli altri moduli,
# eventualmente modificabili"). Nell'impianto, voce "nomi": per una pagina ("modulo/nome scritto nella sua scheda") il
# nome scelto qui, la parte prima del dominio. Si cambiano solo queste tre: il loro nome lo usa soltanto chi le apre
# dal browser, e il nome di fabbrica resta e porta a quello nuovo. Le altre restano fisse, per i motivi scritti sotto.
NOMI_CHE_SI_CAMBIANO = ("sistema/admin", "portale/takportal", "flussi/flussi")
PERCHE_FISSI = {
    "identita/authentik": "è l'indirizzo del login: lo conoscono ICARO, il portale e ogni pagina che passa dal login. "
                          "Cambiarlo vuol dire rifare il collegamento con ICARO, insieme a chi gestisce l'Hub.",
    "nucleo-tak/takserver": "è scritto nei certificati del TAK Server e nella configurazione di ogni dispositivo "
                            "arruolato: cambiarlo vuol dire rifare l'arruolamento di tutti.",
    "rete-radio/meshtastic": "lo usa mesh2tak, che si installa e si aggiorna per conto suo: il nome lo decide lui.",
    "rete-radio/meshtastic-*": "una pagina per ogni gateway, con il nome del gateway: le crea e le toglie mesh2tak.",
    "assistente/mcp": "è l'indirizzo scritto nel connettore di Claude e nel login unico: cambiarlo vuol dire rimuovere e "
                      "aggiungere di nuovo il connettore in Claude.",
}
# la parte prima del dominio: da 2 a 40 caratteri tra lettere minuscole, cifre e trattini; comincia con una lettera,
# non finisce con un trattino e non ha due trattini di seguito (xn--... e' la scrittura dei nomi con gli accenti)
RE_NOME_PAGINA = re.compile(r"^(?!.*--)[a-z][a-z0-9-]{0,38}[a-z0-9]$")
# ICARO (dal 20/11/2026): l'Hub e' di un altro gestore; nell'impianto c'e' solo dove sta e che ruolo hanno in ICARO gli
# utenti che non amministrano. I ruoli sono quelli di ICARO (auth/oidc_routes.py), tranne i due che danno i gruppi.
RUOLI_ICARO = ("user", "sar", "dispatcher", "geodata manager", "guest")
RE_HUB = re.compile(r"^https://[A-Za-z0-9]([A-Za-z0-9.-]{0,118}[A-Za-z0-9])?(:[0-9]{2,5})?$")
SICUREZZE_POSTA = ("starttls", "ssl", "nessuna")
# La federazione con altri server TAK (dal 20/11/2026): se e' accesa, e per ogni server federato il nome scelto qui, le
# sue autorita' (impronta SHA-256 come la scrive il TAK Server, e il nome), i canali e la direzione scelti qui e, se e'
# questo server a collegarsi, dove. Quello che il TAK Server fa davvero sta nella sua configurazione (e nei backup del
# TAK Server): qui ci sono i nomi e le scelte, per mostrarli e per accorgersi se sono cambiati.
RE_NOME_FEDERATO = re.compile(r"^[a-z0-9][a-z0-9-]{3,38}[a-z0-9]$")
RE_IMPRONTA = re.compile(r"^(?:[0-9A-F]{2}:){31}[0-9A-F]{2}$")
RE_CANALE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9 _.-]{0,62}$")
RE_OSPITE_FEDERATO = re.compile(r"^(?=.{1,253}$)[A-Za-z0-9](?:[A-Za-z0-9-]{0,61}[A-Za-z0-9])?(?:\.[A-Za-z0-9](?:[A-Za-z0-9-]{0,61}[A-Za-z0-9])?)*$")
DIREZIONI_FEDERAZIONE = ("entrambe", "manda", "riceve")
FEDERATI_MASSIMI = 20


RE_UTENTE_DEL_RELAY = re.compile(r"^[a-z_][a-z0-9_-]{0,31}$")
PORTE_DEL_TUNNEL = (51820, 443)


def collegamento_buono(c) -> bool:
    """La voce "collegamento" del file dell'impianto e' scritta bene? C'e' da quando la macchina e' collegata a un
    relay (modulo Collegamento): l'indirizzo del relay, l'utente con cui lo stack ci entra, la porta del tunnel."""
    if not isinstance(c, dict) or not isinstance(c.get("relay"), str) or not isinstance(c.get("utente"), str):
        return False
    try:
        if ipaddress.ip_address(c["relay"]).version != 4:
            return False
    except ValueError:
        return False
    return bool(RE_UTENTE_DEL_RELAY.match(c["utente"])) and c.get("porta") in PORTE_DEL_TUNNEL


def federazione_buona(f) -> bool:
    """La voce "federazione" del file dell'impianto e' scritta bene?"""
    if not (isinstance(f, dict) and set(f) <= {"accesa", "server"} and isinstance(f.get("accesa"), bool)
            and isinstance(f.get("server", []), list) and len(f.get("server", [])) <= FEDERATI_MASSIMI):
        return False
    nomi, impronte = set(), set()
    for s in f.get("server", []):
        if not (isinstance(s, dict) and {"nome", "autorita", "canali", "direzione"} <= set(s)
                and set(s) <= {"nome", "autorita", "canali", "direzione", "collegamento"}):
            return False
        if not (isinstance(s["nome"], str) and RE_NOME_FEDERATO.match(s["nome"]) and s["nome"] not in nomi):
            return False
        nomi.add(s["nome"])
        aut = s["autorita"]
        if not (isinstance(aut, list) and 1 <= len(aut) <= 10):
            return False
        for a in aut:
            if not (isinstance(a, dict) and set(a) == {"impronta", "nome"} and isinstance(a["impronta"], str)
                    and RE_IMPRONTA.match(a["impronta"]) and a["impronta"] not in impronte
                    and isinstance(a["nome"], str) and 0 < len(a["nome"]) <= 128 and a["nome"].isprintable()):
                return False
            impronte.add(a["impronta"])
        canali = s["canali"]
        if not (isinstance(canali, list) and 1 <= len(canali) <= 10
                and all(isinstance(c, str) and RE_CANALE.match(c) for c in canali)):
            return False
        if s["direzione"] not in DIREZIONI_FEDERAZIONE:
            return False
        col = s.get("collegamento")
        if col is not None and not (isinstance(col, dict) and set(col) == {"indirizzo", "porta"}
                                    and isinstance(col["indirizzo"], str) and RE_OSPITE_FEDERATO.match(col["indirizzo"])
                                    and isinstance(col["porta"], int) and not isinstance(col["porta"], bool)
                                    and 1 <= col["porta"] <= 65535):
            return False
    return True


class Impianto:
    def __init__(self, profilo: str, radice: str = RADICE_STACK, estensioni: Tuple[str, ...] = (),
                 dominio: str = "", lavoro: str = LAVORO_PREDEFINITO, porta: int = PORTA_PREDEFINITA,
                 segreti: str = SEGRETI_PREDEFINITI, dati: str = DATI_PREDEFINITI,
                 posta: Optional[dict] = None, copie: Optional[dict] = None, campanello: bool = False,
                 motore: str = MOTORE_PREDEFINITO, docker: str = "docker",
                 accesso: str = ACCESSO_PREDEFINITO, porta_diretta: int = PORTA_DIRETTA_PREDEFINITA):
        self.profilo, self.radice, self.estensioni = profilo, radice, tuple(estensioni)
        self.dominio, self.lavoro, self.porta = dominio, lavoro, porta
        self.segreti, self.dati, self.posta, self.copie = segreti, dati, posta, copie
        self.motore, self.docker = motore, docker   # dove il motore scrive, e il programma Docker da usare
        # il secondo accesso alla console (con password, senza passare dal login): certificato e porta
        self.accesso, self.porta_diretta = accesso, porta_diretta
        self.github = "https://api.github.com"      # dove si chiede se un modulo ha una versione nuova
        self.file = ""         # da quale file e' stato letto, se da un file
        self.campanello = campanello    # se chiamare, a ogni giro riuscito, l'indirizzo segreto di chi sorveglia da fuori
        self.icaro: Optional[dict] = None    # {"hub": "https://...", "ruolo": "user"} quando ICARO e' collegato al login
        self.federazione: Optional[dict] = None   # {"accesa": True, "server": [...]} da quando la federazione e' stata accesa
        self.nomi: Dict[str, str] = {}   # {"sistema/admin": "console"}: i nomi delle pagine scelti qui (NOMI_CHE_SI_CAMBIANO)
        self.certificati = "pubblici"    # oppure "interni": vedi CERTIFICATI
        self.collegamento: Optional[dict] = None   # {"relay": "1.2.3.4", "utente": "ubuntu", "porta": 51820} da quando c'e' un relay
        # il codice dal telefono per chi amministra (7/12/2026): acceso se la voce manca; false solo per un guasto,
        # dal pulsante "Disattiva il codice per gli amministratori" (strumenti/codice.py)
        self.secondo_fattore = True

    def p(self, *pezzi: str) -> str:
        return os.path.join(self.lavoro, *pezzi)


def leggi_impianto(percorso: str) -> Impianto:
    """Legge il file dell'impianto. Se qualcosa non va lo dice con ValueError, in parole semplici."""
    try:
        with open(percorso, encoding="utf-8") as f:
            d = json.load(f)
    except OSError as e:
        raise ValueError(f"impossibile leggere {percorso}: {e.strerror}")
    except ValueError as e:
        raise ValueError(f"{percorso} non e' scritto bene: {e}")
    if not isinstance(d, dict) or d.get("formato") != FORMATO_IMPIANTO:
        raise ValueError(f"{percorso}: 'formato' deve essere {FORMATO_IMPIANTO}")
    for k in d:
        if k not in CHIAVI_IMPIANTO and not k.startswith(controlla.PREFISSO_LIBERO):
            raise ValueError(f"{percorso}: voce '{k}' non prevista")
    profilo = d.get("profilo")
    if not isinstance(profilo, str) or not controlla.RE_ID.match(profilo):
        raise ValueError(f"{percorso}: 'profilo' deve essere il nome di un profilo, per esempio centrale")
    dominio = d.get("dominio", "")
    if not isinstance(dominio, str) or (dominio and not RE_DOMINIO.match(dominio)):
        raise ValueError(f"{percorso}: 'dominio' deve essere un dominio, per esempio tak.example.org")
    estensioni = d.get("estensioni", [])
    if (not isinstance(estensioni, list) or len(estensioni) > 20
            or not all(isinstance(x, str) and RE_PERCORSO.match(x) and ".." not in x for x in estensioni)):
        raise ValueError(f"{percorso}: 'estensioni' deve essere un elenco di cartelle scritte per intero (/...)")
    percorsi = {}
    for chiave, predefinito in (("radice", RADICE_STACK), ("lavoro", LAVORO_PREDEFINITO),
                                ("segreti", SEGRETI_PREDEFINITI), ("dati", DATI_PREDEFINITI),
                                ("motore", MOTORE_PREDEFINITO), ("accesso", ACCESSO_PREDEFINITO)):
        v = d.get(chiave, predefinito)
        if not isinstance(v, str) or not RE_PERCORSO.match(v) or ".." in v:
            raise ValueError(f"{percorso}: '{chiave}' deve essere una cartella scritta per intero (/...)")
        percorsi[chiave] = v
    porta = d.get("porta", PORTA_PREDEFINITA)
    if not isinstance(porta, int) or isinstance(porta, bool) or not 1024 <= porta <= 65535:
        raise ValueError(f"{percorso}: 'porta' deve essere un numero tra 1024 e 65535")
    posta = d.get("posta")
    if posta is not None:
        buona = (isinstance(posta, dict) and set(posta) <= {"server", "porta", "sicurezza", "mittente", "destinatari"}
                 and isinstance(posta.get("server"), str) and RE_OSPITE.match(posta["server"])
                 and isinstance(posta.get("porta"), int) and 1 <= posta["porta"] <= 65535
                 and posta.get("sicurezza", "starttls") in SICUREZZE_POSTA
                 and isinstance(posta.get("mittente"), str) and RE_EMAIL.match(posta["mittente"])
                 and isinstance(posta.get("destinatari"), list) and 1 <= len(posta["destinatari"]) <= 10
                 and all(isinstance(x, str) and RE_EMAIL.match(x) for x in posta["destinatari"]))
        if not buona:
            raise ValueError(f"{percorso}: 'posta' deve avere server, porta, mittente e destinatari scritti bene")
        if posta.get("sicurezza") == "nessuna" and posta["server"] not in ("127.0.0.1", "localhost"):
            raise ValueError(f"{percorso}: la posta senza cifratura si puo' usare solo verso questo stesso server")
        posta = dict(posta, sicurezza=posta.get("sicurezza", "starttls"))
    copie = d.get("copie")
    if copie is not None:
        archivio = copie.get("archivio") if isinstance(copie, dict) else None
        buona = (isinstance(copie, dict) and set(copie) <= {"cartella", "tieni", "archivio", "attive"}
                 and isinstance(copie.get("attive", True), bool)
                 and isinstance(copie.get("cartella"), str) and RE_PERCORSO.match(copie["cartella"])
                 and ".." not in copie["cartella"]
                 and isinstance(copie.get("tieni", 7), int) and 1 <= copie.get("tieni", 7) <= 400
                 and (archivio is None or (isinstance(archivio, dict) and set(archivio) == {"indirizzo", "contenitore"}
                                           and isinstance(archivio["indirizzo"], str)
                                           and re.match(r"^https://[A-Za-z0-9.-]{4,120}$", archivio["indirizzo"])
                                           and isinstance(archivio["contenitore"], str)
                                           and RE_CONTENITORE.match(archivio["contenitore"]))))
        if not buona:
            raise ValueError(f"{percorso}: 'copie' deve avere una cartella scritta per intero; 'tieni', 'archivio' e "
                             "'attive' sono facoltativi")
        copie = dict(copie, tieni=copie.get("tieni", 7))
    campanello = d.get("campanello", False)
    if not isinstance(campanello, bool):
        raise ValueError(f"{percorso}: 'campanello' deve essere true o false")
    docker = d.get("docker", "docker")
    if docker != "docker" and not (isinstance(docker, str) and RE_PERCORSO.match(docker) and ".." not in docker):
        raise ValueError(f"{percorso}: 'docker' deve essere il programma Docker scritto per intero (/...)")
    porta_diretta = d.get("porta_diretta", PORTA_DIRETTA_PREDEFINITA)
    if not isinstance(porta_diretta, int) or isinstance(porta_diretta, bool) or not 1024 <= porta_diretta <= 65535 \
            or porta_diretta == porta:
        raise ValueError(f"{percorso}: 'porta_diretta' deve essere un numero tra 1024 e 65535, diverso da 'porta'")
    imp = Impianto(profilo, percorsi["radice"], tuple(estensioni), dominio, percorsi["lavoro"], porta,
                   percorsi["segreti"], percorsi["dati"], posta, copie, campanello, percorsi["motore"], docker,
                   percorsi["accesso"], porta_diretta)
    secondo_fattore = d.get("secondo_fattore", True)
    if not isinstance(secondo_fattore, bool):
        raise ValueError(f"{percorso}: 'secondo_fattore' deve essere true o false")
    imp.secondo_fattore = secondo_fattore
    github = d.get("github", imp.github)
    if not isinstance(github, str) or not re.match(r"^(https://[A-Za-z0-9.-]{4,120}|http://127\.0\.0\.1:[0-9]{2,5})$", github):
        raise ValueError(f"{percorso}: 'github' deve essere un indirizzo https://")
    imp.github = github
    icaro = d.get("icaro")
    if icaro is not None:
        buona = (isinstance(icaro, dict) and set(icaro) == {"hub", "ruolo"} and isinstance(icaro["hub"], str)
                 and RE_HUB.match(icaro["hub"]) and icaro["ruolo"] in RUOLI_ICARO)
        if not buona:
            raise ValueError(f"{percorso}: 'icaro' deve avere 'hub' (https://...) e 'ruolo' (uno tra {', '.join(RUOLI_ICARO)})")
        imp.icaro = dict(icaro)
    federazione = d.get("federazione")
    if federazione is not None:
        if not federazione_buona(federazione):
            raise ValueError(f"{percorso}: 'federazione' deve avere 'accesa' (true o false) e 'server', l'elenco dei server "
                             "federati con nome, autorita', canali e direzione")
        imp.federazione = json.loads(json.dumps(federazione))
    nomi = d.get("nomi")
    if nomi is not None:
        buona = (isinstance(nomi, dict) and set(nomi) <= set(NOMI_CHE_SI_CAMBIANO)
                 and all(isinstance(v, str) and RE_NOME_PAGINA.match(v) for v in nomi.values())
                 and len(set(nomi.values())) == len(nomi))
        if not buona:
            raise ValueError(f"{percorso}: 'nomi' dice il nome scelto per le pagine che si possono rinominare "
                             f"({', '.join(NOMI_CHE_SI_CAMBIANO)}): lettere minuscole, cifre e trattini, uno diverso per pagina")
        imp.nomi = {k: v for k, v in nomi.items() if v != k.split("/", 1)[1]}
    collegamento = d.get("collegamento")
    if collegamento is not None:
        if not collegamento_buono(collegamento):
            raise ValueError(f"{percorso}: 'collegamento' deve avere 'relay' (un indirizzo IPv4), 'utente' e 'porta' "
                             "(51820 o 443)")
        imp.collegamento = json.loads(json.dumps(collegamento))
    certificati = d.get("certificati", "pubblici")
    if certificati not in CERTIFICATI:
        raise ValueError(f"{percorso}: 'certificati' deve essere uno tra {', '.join(CERTIFICATI)}")
    imp.certificati = certificati
    imp.file = os.path.abspath(percorso)
    return imp


def nome_della_pagina(imp: "Impianto", mid: str, valore: str) -> str:
    """Il nome (la parte prima del dominio) della pagina di un modulo su questo server: quello scritto nella sua scheda
    oppure, per le pagine che si possono rinominare, quello scelto dall'amministratore."""
    chiave = f"{mid}/{valore}"
    return (imp.nomi or {}).get(chiave, valore) if chiave in NOMI_CHE_SI_CAMBIANO else valore


def pagina_del_modulo(imp: "Impianto", mid: str) -> str:
    """Il nome intero della pagina di un modulo che si puo' rinominare (console, portale, flussi), "" per gli altri:
    i loro file lo ricevono in TAKIT_PAGINA, per scriverlo dove serve (il portale nelle email che manda)."""
    for chiave in NOMI_CHE_SI_CAMBIANO:
        modulo, valore = chiave.split("/", 1)
        if modulo == mid and imp.dominio:
            return f"{nome_della_pagina(imp, mid, valore)}.{imp.dominio}"
    return ""


def indirizzo_della_console(imp: "Impianto") -> str:
    """L'indirizzo della console, per le email e i messaggi: "" se il dominio non c'e'."""
    return f"https://{nome_della_pagina(imp, 'sistema', 'admin')}.{imp.dominio}/" if imp.dominio else ""


def leggi_segreti(imp: Impianto) -> Dict[str, str]:
    """I segreti di questo server: righe NOME=valore in un file che legge solo l'amministratore."""
    trovati: Dict[str, str] = {}
    try:
        with open(imp.segreti, encoding="utf-8") as f:
            for riga in f:
                m = RE_SEGRETO_RIGA.match(riga.rstrip("\n"))
                if m:
                    trovati[m.group(1)] = m.group(2)
    except OSError:
        pass
    return trovati


almeno = controlla.almeno      # "la scheda e' almeno di questo formato?": lo usano tutti gli attrezzi

# Le risposte date dall'amministratore alle domande che un modulo fa all'installazione (voce "servizi.chiede").
# Le scrive chi lavora per la console; le leggono il motore e i file dei moduli. Non sono segreti.
RISPOSTE = ("risposte.json",)


def domande_di(m: dict) -> List[dict]:
    """Le domande che un modulo fa all'installazione. Solo dal formato 4."""
    servizi = m.get("servizi")
    chiede = servizi.get("chiede") if almeno(m, 4) and isinstance(servizi, dict) else None
    return list(chiede) if isinstance(chiede, list) else []


def risposte_del_modulo(imp: "Impianto", mid: str) -> Dict[str, str]:
    tutte = leggi_json(imp.p(*RISPOSTE))
    sue = tutte.get(mid) if isinstance(tutte, dict) else None
    return {k: v for k, v in sue.items() if isinstance(k, str) and isinstance(v, str)} if isinstance(sue, dict) else {}


def domande_senza_risposta(imp: "Impianto", mid: str, m: dict) -> List[str]:
    """I nomi delle domande a cui l'amministratore non ha ancora risposto."""
    date = risposte_del_modulo(imp, mid)
    return [c["nome"] for c in domande_di(m) if not date.get(c["id"])]


def cartella_dei_certificati_pubblici(imp: "Impianto") -> str:
    """Dove l'ingresso (Caddy) tiene i certificati pubblici che ottiene: una cartella per nome.
    I moduli che dichiarano "certificato_pubblico" li trovano li', in sola lettura."""
    return os.path.join(imp.dati, "ingresso", "caddy", "caddy", "certificates")


def ambiente_delle_risposte(risposte: Dict[str, str]) -> Dict[str, str]:
    """Le risposte come le riceve un file del modulo: TAKIT_RISPOSTA_<NOME DELLA DOMANDA>."""
    return {"TAKIT_RISPOSTA_" + k.upper().replace("-", "_"): v for k, v in risposte.items()}


def ha_servizi(m: dict) -> bool:
    """Il modulo si installa con il motore (ha i suoi servizi, Docker o di sistema)?"""
    return almeno(m, 3) and isinstance(m.get("servizi"), dict)


def di_sistema(m: dict) -> bool:
    """I servizi del modulo sono del server (unita' di systemd, dal formato 8) e non di Docker?"""
    return ha_servizi(m) and almeno(m, 8) and "sistema" in m["servizi"]


def leggi_installati(imp: Impianto) -> Dict[str, dict]:
    """Quali moduli sono stati installati su questo server dal motore: {modulo: {"quando", "acceso"}}."""
    d = leggi_json(imp.p("installati.json"))
    return {k: v for k, v in d.items() if isinstance(v, dict)} if isinstance(d, dict) else {}


# I file con cui si installa un modulo (dalla alfa.29). Il 20/11/2026 in laboratorio la porta 9001 non rispondeva: il
# contenitore del TAK Server era di prima della versione dello stack che la pubblica, e "Aggiorna l'installazione" non
# era stato premuto, perche' l'aggiornamento dello stack lo dice una volta sola, nel suo risultato. Ogni installazione
# riuscita annota in installati.json (voce "servizi") l'impronta di ogni file della cartella servizi/ del modulo; la
# console la confronta con quella dei file di adesso e, se e' diversa, lo dice in "Da fare" finche' non si preme.
# Regola gia' scritta (19/11): quello che viene installato sta in servizi/, quello che serve solo a un pulsante in azioni/.
def da_contare_nei_servizi(relativo: str) -> bool:
    """Un file di servizi/ che conta: non i programmi Python compilati e non i file nascosti (di un editor, di git)."""
    pezzi = relativo.split("/")
    return not (relativo.endswith(".pyc") or "__pycache__" in pezzi or any(x.startswith(".") for x in pezzi))


def impronte_dei_servizi(cartella_modulo: str, sottocartella: str = "servizi") -> Dict[str, str]:
    """{file: sha256 del contenuto} per i file della cartella servizi/ di un modulo (o di un'altra sua cartella), con il
    percorso relativo a lei. Un collegamento simbolico conta per dove punta. Vuoto se la cartella non c'e'."""
    base = os.path.join(cartella_modulo, sottocartella)
    impronte: Dict[str, str] = {}
    for qui, cartelle, file in os.walk(base):
        cartelle.sort()
        for nome in sorted(file):
            percorso = os.path.join(qui, nome)
            relativo = os.path.relpath(percorso, base).replace(os.sep, "/")
            if not da_contare_nei_servizi(relativo):
                continue
            try:
                if os.path.islink(percorso):
                    impronte[relativo] = "link:" + hashlib.sha256(os.readlink(percorso).encode("utf-8", "surrogateescape")).hexdigest()
                else:
                    with open(percorso, "rb") as f:
                        impronte[relativo] = hashlib.sha256(f.read()).hexdigest()
            except OSError:
                continue
    return impronte


# (24/11/2026) Il codice con cui il motore, di notte, dice "stanotte non si e' potuto, riprovo la notte dopo" (la prova
# su una copia con il server occupato, un controllo di compatibilita' che ancora non riesce). Non e' un risultato: la
# console non lo tiene tra le operazioni e non ne scrive per posta; quante notti sono passate lo conta il motore, che
# scrive lui quando diventano troppe. Prima ogni notte rimandata lasciava un'operazione e mandava un'email.
RIMANDATA = 75


def servizi_cambiati(annotate, adesso: Dict[str, str]) -> List[str]:
    """I file di servizi/ diversi da quelli dell'ultima installazione: cambiati, nuovi o tolti. Senza impronte annotate
    (un'installazione di prima che si annotassero, e che non si e' potuta ricostruire) non si sa: nessuno."""
    if not isinstance(annotate, dict) or not annotate:
        return []
    return sorted(k for k in set(annotate) | set(adesso) if annotate.get(k) != adesso.get(k))


def e_installato(m: dict, mid: str, installati: Dict[str, dict]) -> bool:
    """I moduli scritti in questo repository (la console) ci sono per forza: senza, non si sarebbe qui."""
    return m["origine"]["uso"] == "interno" or mid in installati


def nascondi_segreti(testo: str, segreti: Dict[str, str]) -> str:
    """Toglie dal testo i valori dei segreti: un risultato finisce nella pagina e nelle email."""
    for valore in sorted((v for v in segreti.values() if len(v) >= 6), key=len, reverse=True):
        testo = testo.replace(valore, "•••")
    return testo


def leggi_json(percorso: str, altrimenti=None):
    try:
        with open(percorso, encoding="utf-8") as f:
            return json.load(f)
    except (OSError, ValueError):
        return altrimenti


def leggi(percorso: str) -> str:
    try:
        with open(percorso, encoding="utf-8", errors="replace") as f:
            return f.read()
    except OSError:
        return ""


def scrivi(percorso: str, testo: str, modo: int = 0o644) -> None:
    os.makedirs(os.path.dirname(percorso), exist_ok=True)
    tmp = f"{percorso}.{secrets.token_hex(4)}.tmp"
    with open(os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_EXCL, modo), "w", encoding="utf-8") as f:
        # i permessi devono essere proprio quelli chiesti, qualunque sia la "maschera" di chi lancia il comando:
        # un file che il servizio web deve leggere non puo' nascere leggibile solo dall'amministratore
        os.fchmod(f.fileno(), modo)
        f.write(testo)
    os.replace(tmp, percorso)


def scrivi_json(percorso: str, dati, modo: int = 0o644) -> None:
    scrivi(percorso, json.dumps(dati, ensure_ascii=False), modo)


def riscrivi(percorso: str, testo: str) -> None:
    """Riscrive un file che c'e' gia' lasciandogli il proprietario e i permessi che ha. Il file dell'impianto lo
    deve poter leggere il servizio web (che non e' amministratore), quello dei segreti solo l'amministratore:
    un file riscritto con i permessi sbagliati ferma la console, o mostra i segreti a chi non deve."""
    com_era = os.stat(percorso)
    tmp = f"{percorso}.{secrets.token_hex(4)}.tmp"
    try:
        with open(os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600), "w", encoding="utf-8") as f:
            try:
                os.fchown(f.fileno(), com_era.st_uid, com_era.st_gid)
            except OSError:
                pass                     # chi non e' amministratore non puo' dare un file a un altro: resta suo
            os.fchmod(f.fileno(), stat.S_IMODE(com_era.st_mode))
            f.write(testo)
        os.replace(tmp, percorso)
    except BaseException:
        togli(tmp)
        raise


# Il file dei segreti viene dato cosi' com'e' anche a Docker (--env-file), per tutti i moduli: una riga scritta
# male li fermerebbe tutti. Un segreto scritto da una persona puo' quindi contenere solo caratteri che in quel
# file non vogliono dire niente: niente spazi, virgolette, dollaro, cancelletto, barra rovesciata.
RE_SEGRETO_SICURO = re.compile(r"^[A-Za-z0-9._~+=@:/-]{1,200}$")


def cambia_segreti(imp: "Impianto", nuovi: Dict[str, str]) -> None:
    """Scrive (o cambia) dei segreti dati dall'amministratore, lasciando gli altri come sono."""
    for nome, valore in nuovi.items():
        if not RE_SEGRETO_RIGA.match(f"{nome}=") or not RE_SEGRETO_SICURO.match(valore):
            raise ValueError(f"il segreto {nome} contiene un carattere che il file dei segreti non puo' tenere")
    try:
        with open(imp.segreti, encoding="utf-8") as f:
            righe = f.read().split("\n")
    except OSError:
        righe = None
    if righe is None:
        scrivi(imp.segreti, "".join(f"{n}={v}\n" for n, v in nuovi.items()), 0o600)
        return
    while righe and righe[-1] == "":
        righe.pop()
    mancano = dict(nuovi)
    for i, riga in enumerate(righe):
        m = RE_SEGRETO_RIGA.match(riga)
        if m and m.group(1) in mancano:
            righe[i] = f"{m.group(1)}={mancano.pop(m.group(1))}"
    righe += [f"{n}={v}" for n, v in mancano.items()]
    riscrivi(imp.segreti, "\n".join(righe) + "\n")


def togli_segreti(imp: "Impianto", nomi) -> None:
    """Toglie dei segreti dati dall'amministratore (per esempio la chiave di una posta che non si usa piu')."""
    try:
        with open(imp.segreti, encoding="utf-8") as f:
            righe = f.read().split("\n")
    except OSError:
        return
    while righe and righe[-1] == "":
        righe.pop()
    restano = [r for r in righe if not (RE_SEGRETO_RIGA.match(r) and RE_SEGRETO_RIGA.match(r).group(1) in nomi)]
    if len(restano) != len(righe):
        riscrivi(imp.segreti, "\n".join(restano) + ("\n" if restano else ""))


def togli(percorso: str) -> None:
    try:
        os.unlink(percorso)
    except OSError:
        pass


def carica_stack(imp: Impianto) -> "controlla.Stack":
    return controlla.carica(imp.radice, list(imp.estensioni))

def moduli_in_uso(s, imp: Impianto) -> List[str]:
    """I moduli del profilo di questo impianto, nell'ordine in cui il profilo li elenca."""
    if imp.profilo not in s.effettivi:
        return []
    return [mid for mid in s.effettivi[imp.profilo][0] if mid in s.moduli]

def moduli_aggiuntivi(s, imp: Impianto) -> List[str]:
    """I moduli del profilo che non servono al funzionamento del sistema: si installano solo su richiesta e si
    possono togliere. Lo dice il profilo, con la voce "aggiuntivi"."""
    return [mid for mid in getattr(s, "aggiuntivi", {}).get(imp.profilo, []) if mid in s.moduli]


def copie_attive(imp: Impianto) -> bool:
    """I backup automatici di ogni notte sono accesi? Lo sono se il file dell'impianto ha la voce "copie" e
    nessuno li ha spenti ("attive": false, scritto dal pulsante "Disattiva")."""
    return bool(imp.copie) and imp.copie.get("attive", True) is not False


def in_uso(s, imp: Impianto, mid: str, installati: Optional[Dict[str, dict]] = None) -> bool:
    """Il modulo c'e', su questo server?

    Un modulo con i suoi servizi c'e' se e' stato installato. Quello che fa parte dello stack c'e' sempre, con
    un'eccezione: i pezzi di cui si puo' fare a meno (controlla.SI_PUO_FARE_SENZA), quando il profilo li mette
    tra gli aggiuntivi. Quelli sono in uso se nel file dell'impianto c'e' la loro voce: la posta quando e' stata
    impostata, i backup finche' non vengono spenti, la federazione quando e' accesa. Un modulo senza servizi che non fa parte dello stack (non
    ancora scritto, o gestito da altri) non c'e'."""
    m = s.moduli[mid]
    if ha_servizi(m):
        return mid in (leggi_installati(imp) if installati is None else installati)
    if m["origine"]["uso"] != "interno":
        return False
    if mid in moduli_aggiuntivi(s, imp):
        if mid == "posta":
            return bool(imp.posta)
        if mid == "copie":
            return copie_attive(imp)
        if mid == "federazione":
            return federazione_accesa(imp)
        if mid == "collegamento":
            return bool(imp.collegamento)
    return True


def federazione_accesa(imp: Impianto) -> bool:
    """La federazione e' accesa su questo server? Lo e' dal pulsante "Attiva la federazione" finche' non la si spegne."""
    return isinstance(imp.federazione, dict) and imp.federazione.get("accesa") is True


def classe_del_modulo(s, imp: Impianto, mid: str) -> str:
    """A quale delle tre famiglie appartiene un modulo su questo server.

    "sistema": fa parte dello stack (e' scritto qui e non ha servizi da installare): c'e' sempre.
    "necessario": serve perche' il sistema funzioni: si installa con la prima installazione e non si toglie.
    "aggiuntivo": una funzione in piu': si aggiunge solo se chi amministra lo chiede, e si puo' togliere. Lo e'
    chi il profilo mette tra gli aggiuntivi: anche un pezzo dello stack di cui si puo' fare a meno (posta, backup)."""
    if mid in moduli_aggiuntivi(s, imp):
        return "aggiuntivo"
    m = s.moduli[mid]
    return "sistema" if m["origine"]["uso"] == "interno" and not ha_servizi(m) else "necessario"


def interfacce_pronte(s, imp: Impianto) -> List[str]:
    """Le interfacce offerte dai moduli installati su questo server: quelle su cui un modulo puo' contare
    davvero, adesso. I file dei moduli le ricevono in TAKIT_INTERFACCE_PRONTE, separate da uno spazio."""
    installati, pronte = leggi_installati(imp), set()
    for mid in moduli_in_uso(s, imp):
        if e_installato(s.moduli[mid], mid, installati):
            pronte.update(s.moduli[mid].get("offre", []))
    return sorted(pronte)


def pulisci_uscita(grezzo: bytes) -> str:
    testo = grezzo.decode("utf-8", errors="replace")
    return RE_SPORCO.sub("", RE_COLORI.sub("", testo))

def file_sicuro(cartella: str, file: str) -> Tuple[str, str]:
    """Il file di un'azione, solo se sta davvero nella cartella del modulo e nessun altro puo' cambiarlo.

    Restituisce (percorso, "") oppure ("", perche' no)."""
    percorso = os.path.join(cartella, file)
    vera = os.path.realpath(cartella)
    if os.path.islink(percorso) or not os.path.realpath(percorso).startswith(vera + os.sep):
        return "", f"il file {file} non sta nella cartella del modulo"
    try:
        st = os.lstat(percorso)
    except OSError:
        return "", f"manca il file {file}"
    if not stat.S_ISREG(st.st_mode):
        return "", f"{file} non e' un file"
    da_guardare, qui = [percorso], os.path.dirname(os.path.realpath(percorso))
    while qui.startswith(vera):
        da_guardare.append(qui)
        if qui == vera:
            break
        qui = os.path.dirname(qui)
    for x in da_guardare:
        st = os.stat(x)
        if st.st_mode & 0o022 or st.st_uid not in (0, os.geteuid()):
            return "", f"{os.path.relpath(x, vera)} puo' essere modificato da altri utenti del server: non viene eseguito"
    return percorso, ""

def posta_per_i_moduli(imp: Impianto) -> Optional[dict]:
    """La posta dello stack, se la possono usare anche i programmi dei moduli che mandano email da soli (il login per
    "Password dimenticata?", il portale per le sue email): impostata, e verso un fornitore con il collegamento cifrato.
    Una posta "senza cifratura" va per forza a un programma di questo stesso server (127.0.0.1), che da dentro un
    contenitore non si raggiunge con quel nome: per i moduli e' come non averla."""
    p = imp.posta
    return p if p and p.get("sicurezza") in ("starttls", "ssl") else None


def voci_della_posta(imp: Impianto) -> Dict[str, str]:
    """Le impostazioni non segrete della posta per i file dei servizi e per i loro programmi (5/12/2026). Nome utente e
    chiave del fornitore restano tra i segreti: POSTA_UTENTE e POSTA_PASSWORD. Senza posta per i moduli: niente."""
    p = posta_per_i_moduli(imp)
    if not p:
        return {}
    return {"TAKIT_POSTA_SERVER": p["server"], "TAKIT_POSTA_PORTA": str(p["porta"]),
            "TAKIT_POSTA_SICUREZZA": p["sicurezza"], "TAKIT_POSTA_MITTENTE": p["mittente"],
            # per chi vuole due interruttori (Authentik): cifratura dopo il saluto (porta 587) o da subito (465)
            "TAKIT_POSTA_TLS": "true" if p["sicurezza"] == "starttls" else "false",
            "TAKIT_POSTA_SSL": "true" if p["sicurezza"] == "ssl" else "false"}


def ambiente_azione(imp: Impianto, mid: str, cartella: str, utente: str,
                    in_piu: Optional[Dict[str, str]] = None) -> Dict[str, str]:
    """Quello che un file lanciato sa del posto in cui gira. Niente altro passa dall'ambiente di chi lavora."""
    ambiente = {
        "PATH": "/usr/local/sbin:/usr/local/bin:/usr/sbin:/usr/bin:/sbin:/bin",
        "LANG": "C.UTF-8", "LC_ALL": "C.UTF-8", "HOME": os.environ.get("HOME") or "/root",
        "TAKIT_RADICE": imp.radice, "TAKIT_PROFILO": imp.profilo, "TAKIT_DOMINIO": imp.dominio,
        "TAKIT_ESTENSIONI": ":".join(imp.estensioni),
        "TAKIT_MODULO": mid, "TAKIT_CARTELLA_MODULO": cartella, "TAKIT_UTENTE": utente,
        "TAKIT_IMPIANTO": imp.file or "", "TAKIT_DATI": imp.dati, "TAKIT_SEGRETI": imp.segreti,
        "TAKIT_CERTIFICATI_PUBBLICI": cartella_dei_certificati_pubblici(imp), "TAKIT_DOCKER": imp.docker,
    }
    if pagina_del_modulo(imp, mid):
        ambiente["TAKIT_PAGINA"] = pagina_del_modulo(imp, mid)
    ambiente.update(voci_della_posta(imp))
    ambiente["TAKIT_SECONDO_FATTORE"] = "si" if imp.secondo_fattore else "no"
    ambiente.update(ambiente_delle_risposte(risposte_del_modulo(imp, mid)))
    ambiente.update(in_piu or {})
    return ambiente

def lancia_e_segui(comando: List[str], cartella: str, ambiente: Dict[str, str], file_vivo: Optional[str],
                   attesa: int = ATTESA_SCRIPT, ingresso: Optional[bytes] = None,
                   nascosti: Optional[Dict[str, str]] = None) -> Tuple[int, str]:
    """Lancia un comando e intanto tiene aggiornato un file con le ultime righe, per la pagina.

    "ingresso" e' quello che il comando legge da tastiera (poche righe: i campi scritti dall'amministratore).
    "nascosti" sono valori che non devono comparire nemmeno nelle righe mostrate mentre lavora."""
    try:
        p = subprocess.Popen(comando, cwd=cartella, env=ambiente,
                             stdin=subprocess.DEVNULL if ingresso is None else subprocess.PIPE,
                             stdout=subprocess.PIPE, stderr=subprocess.STDOUT, start_new_session=True)
    except OSError as e:
        return 127, f"ERRORE: impossibile avviarlo: {e.strerror}"
    if ingresso is not None:
        try:        # poche righe: stanno nel tubo senza aspettare che il comando le legga
            p.stdin.write(ingresso[:INGRESSO_MAX])
            p.stdin.close()
        except OSError:
            pass
    # Di un testo molto lungo si tengono l'inizio e la fine: la causa di un errore sta quasi sempre in fondo.
    pezzi: List[bytes] = []          # l'inizio
    fondo: List[bytes] = []          # le ultime righe, quando l'inizio e' pieno
    quanti = [0, 0.0, 0, 0]          # caratteri dell'inizio, ultimo aggiornamento, caratteri del fondo, righe saltate

    def leggi_uscita() -> None:
        for riga in iter(p.stdout.readline, b""):
            if quanti[0] < USCITA_INIZIO:
                pezzi.append(riga)
                quanti[0] += len(riga)
            else:
                fondo.append(riga)
                quanti[2] += len(riga)
                while quanti[2] > USCITA_MAX - USCITA_INIZIO and len(fondo) > 1:
                    quanti[2] -= len(fondo.pop(0))
                    quanti[3] += 1
            if file_vivo and time.time() - quanti[1] > 0.4:
                quanti[1] = time.time()
                try:
                    scrivi(file_vivo, nascondi_segreti(pulisci_uscita(b"".join((pezzi + fondo)[-12:])),
                                                       nascosti or {})[-3000:])
                except OSError:
                    pass

    lettore = threading.Thread(target=leggi_uscita, daemon=True)
    lettore.start()
    fermato = False
    try:
        codice = p.wait(timeout=attesa)
    except subprocess.TimeoutExpired:
        fermato = True
        try:
            os.killpg(p.pid, signal.SIGKILL)
        except OSError:
            pass
        p.wait()
        codice = 124
    lettore.join(timeout=5)
    try:
        p.stdout.close()
    except OSError:
        pass
    uscita = pulisci_uscita(b"".join(pezzi))
    if fondo:
        if quanti[3]:
            uscita += f"\n! Qui in mezzo sono state tolte {quanti[3]} righe: il testo era troppo lungo.\n"
        uscita += pulisci_uscita(b"".join(fondo))[-(USCITA_MAX - USCITA_INIZIO):]
    if fermato:
        uscita += f"\nERRORE: fermato dopo {attesa // 60} minuti senza finire."
    return codice, uscita
