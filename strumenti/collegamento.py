#!/usr/bin/env python3
"""Come questa macchina e' collegata a internet, e se da internet la si raggiunge.

E' il modulo "Collegamento" (deciso il 2/12/2026: lo stesso stack deve potersi installare su un server
con un indirizzo pubblico e su una macchina che sta dietro un router o dietro la rete di un operatore; dove serve, si
accende un modulo che la rende raggiungibile). Fatto come il "Connectivity" di infra-TAK, studiato lo stesso giorno:

  misura   che rete c'e' intorno alla macchina (indirizzo visto da fuori con STUN, primi salti verso internet), in
           che caso siamo e che cosa conviene fare;
  chiave   la chiave pubblica con cui lo stack entra nel relay: si incolla dal fornitore quando si crea il relay;
  collega  entra nel relay via SSH, lo prepara (moduli/collegamento/relay/relay.sh), apre il tunnel da questa macchina;
  prova    le porte dello stack, una per una, raggiunte passando dall'indirizzo pubblico del relay: la strada dei
           telefoni;
  stato    il tunnel e' vivo? (per la sorveglianza)
  aggiorna ridice al relay le porte da girare, se sono cambiate (un modulo installato o tolto) o se e' cambiato lo
           script: lo lancia il motore dopo ogni installazione, e la console dopo un aggiornamento dello stack;
  scollega spegne il tunnel su questa macchina;
  guarda   la sintesi in poche righe, per la pagina Sistema e per installa.sh.

Adattato da infra-TAK (https://github.com/takwerx/infra-TAK), versione 10.4.8-alpha, file app.py, funzioni
_conn_classify, _conn_configure_box_tunnel, _run_connectivity_provision e _run_connectivity_verify, Copyright (C) 2026
Andreas Johansson, TAKWERX, licenza AGPL-3.0-or-later (la stessa di takit-stack). Modificato per takit-stack il
2/12/2026. Presi da li': le tre classi di rete e come si riconoscono dai salti, il tunnel con MTU 1280 e indirizzi
fissi, la prova delle porte con "qualcuno ascolta qui?" e "non verificabile" al posto di un rosso che non prova
niente. Diverso: STUN e salti con la sola libreria di Python, le porte lette dalle schede dei moduli, nessuna chiave
privata da caricare, lo script del relay mandato da qui e non scaricato da internet.

  python3 strumenti/collegamento.py misura --impianto /etc/takit-stack/impianto.json
"""
import argparse
import hashlib
import ipaddress
import json
import os
import re
import secrets
import shutil
import socket
import ssl
import struct
import subprocess
import sys
import time
import urllib.error
import urllib.request
from typing import Dict, List, Optional, Tuple

QUI = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, QUI)

from impianto import (Impianto, PORTE_DEL_TUNNEL, RE_UTENTE_DEL_RELAY, carica_stack, in_uso, leggi_impianto,  # noqa: E402
                      leggi_installati, leggi_json, moduli_in_uso, riscrivi)

OPERATORE = ipaddress.ip_network("100.64.0.0/10")     # lo spazio che gli operatori usano per le loro reti interne
# Chi dice "con che indirizzo ti vedo": due, di due gestori diversi; basta che ne risponda uno.
CHI_MI_VEDE = (("https://api.ipify.org", None), ("https://1.1.1.1/cdn-cgi/trace", r"^ip=(\S+)$"))
# Un elenco dei nomi di internet chiesto fuori dalla macchina (DNS su HTTPS): quello della macchina puo' essere stato
# istruito a rispondere "sono io" (file hosts, rete locale), e qui serve sapere che cosa vede il resto del mondo.
ELENCO_DEI_NOMI = "https://1.1.1.1/dns-query?name={nome}&type=A"
RETI_DI_DOCKER = ("docker", "br-", "veth", "lo")
ATTESA = 6
# STUN: il modo fatto apposta per chiedere "con che indirizzo esco", via UDP. Dice anche se l'UDP esce: al tunnel serve.
SERVER_STUN = (("stun.cloudflare.com", 3478), ("stun.l.google.com", 19302), ("stun.sipgate.net", 3478))
BISCOTTO_STUN = 0x2112A442
SALTI = 6                              # quanti salti verso internet si guardano
SCHEDA = "takitrelay"                  # il nome del tunnel, uguale ai due capi (vedi relay.sh)
TUNNEL_QUI, TUNNEL_RELAY = "172.31.99.2", "172.31.99.1"
TUNNEL_FERMO_DOPO = 180                # secondi senza scambi: il tunnel si saluta ogni 25
MAI_GIRATE = (22,)                     # la porta da cui si entra nel relay non si gira mai
RE_CHIAVE_WG = re.compile(r"^[A-Za-z0-9+/]{43}=$")


def tipo_di(indirizzo: str) -> str:
    """'pubblico' | 'privato' (reti di casa e d'ufficio) | 'operatore' (100.64/10) | 'altro' | '' se non e' un indirizzo."""
    try:
        ip = ipaddress.ip_address(indirizzo)
    except ValueError:
        return ""
    if ip in OPERATORE:
        return "operatore"
    if ip.is_private:
        return "privato"
    return "pubblico" if ip.is_global else "altro"


def _scarica(indirizzo: str, intestazioni=None) -> str:
    richiesta = urllib.request.Request(indirizzo, headers=dict({"User-Agent": "takit-stack"}, **(intestazioni or {})))
    with urllib.request.urlopen(richiesta, timeout=ATTESA) as r:
        return r.read(20000).decode("utf-8", "replace")


def indirizzi_della_macchina() -> Tuple[List[str], str]:
    """(indirizzi IPv4 delle sue schede di rete, senza quelle di Docker; indirizzo del router a cui manda tutto)."""
    indirizzi, router = [], ""
    try:
        voci = json.loads(subprocess.run(["ip", "-j", "-4", "addr"], capture_output=True, text=True, timeout=10).stdout or "[]")
        for scheda in voci:
            if str(scheda.get("ifname", "")).startswith(RETI_DI_DOCKER):
                continue
            indirizzi += [a["local"] for a in scheda.get("addr_info", []) if a.get("local")]
        strade = json.loads(subprocess.run(["ip", "-j", "-4", "route", "show", "default"], capture_output=True, text=True,
                                           timeout=10).stdout or "[]")
        router = next((s.get("gateway", "") for s in strade if s.get("gateway")), "")
    except (OSError, ValueError, subprocess.SubprocessError):
        pass
    return indirizzi, router


def indirizzo_visto_da_fuori() -> Tuple[str, bool]:
    """(indirizzo con cui si esce, l'UDP esce?). Prima STUN; se nessun server STUN risponde, due servizi via HTTPS."""
    for server, porta in SERVER_STUN:
        trovato = stun(server, porta)
        if tipo_di(trovato):
            return trovato, True
    return _visto_via_https(), False


def _visto_via_https() -> str:
    for dove, come in CHI_MI_VEDE:
        try:
            testo = _scarica(dove)
        except (OSError, urllib.error.URLError, ValueError):
            continue
        trovato = re.search(come, testo, re.M).group(1) if come and re.search(come, testo, re.M) else testo.strip()
        if tipo_di(trovato):
            return trovato
    return ""


def stun(server: str, porta: int, attesa: float = 3.0) -> str:
    """L'indirizzo con cui questa macchina esce su internet secondo un server STUN; "" se non risponde."""
    numero = secrets.token_bytes(12)
    biscotto = struct.pack("!I", BISCOTTO_STUN)
    try:
        with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as presa:
            presa.settimeout(attesa)
            presa.sendto(struct.pack("!HH", 0x0001, 0) + biscotto + numero, (server, porta))
            dati, _ = presa.recvfrom(2048)
    except (OSError, ValueError):
        return ""
    if len(dati) < 20 or dati[4:8] != biscotto or dati[8:20] != numero or struct.unpack("!H", dati[:2])[0] != 0x0101:
        return ""
    semplice, i, fine = "", 20, min(len(dati), 20 + struct.unpack("!H", dati[2:4])[0])
    while i + 4 <= fine:
        tipo, lunga = struct.unpack("!HH", dati[i:i + 4])
        valore = dati[i + 4:i + 4 + lunga]
        if lunga >= 8 and valore[1] == 0x01:
            if tipo == 0x0020:                                          # l'indirizzo, mascherato con il biscotto
                return socket.inet_ntoa(bytes(a ^ b for a, b in zip(valore[4:8], biscotto)))
            if tipo == 0x0001:
                semplice = socket.inet_ntoa(valore[4:8])
        i += 4 + lunga + (-lunga % 4)
    return semplice


def salti_verso_internet(verso: str = "1.1.1.1", attesa: float = 1.5):
    """Gli indirizzi dei primi salti verso internet ("" per un salto che non risponde); None se non si puo' guardare.

    Come traceroute: un pacchetto con vita 1, 2, 3... e si ascolta chi dice "e' morto qui". Serve l'amministratore."""
    try:
        ascolto = socket.socket(socket.AF_INET, socket.SOCK_RAW, socket.IPPROTO_ICMP)
    except (OSError, AttributeError):
        return None
    trovati: List[str] = []
    try:
        for vita in range(1, SALTI + 1):
            porta, chi, arrivato = 33434 + vita, "", False
            with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as invio:
                invio.setsockopt(socket.IPPROTO_IP, socket.IP_TTL, vita)
                try:
                    invio.sendto(b"takit", (verso, porta))
                except OSError:
                    return trovati or None
            scade = time.time() + attesa
            while not chi and time.time() < scade:
                ascolto.settimeout(max(0.05, scade - time.time()))
                try:
                    pacchetto, da = ascolto.recvfrom(1024)
                except OSError:
                    break
                testa = (pacchetto[0] & 0x0F) * 4
                if len(pacchetto) < testa + 8 + 28 or pacchetto[testa] not in (3, 11):
                    continue
                dentro = pacchetto[testa + 8:]                           # il pacchetto nostro, rimandato indietro
                sua_testa = (dentro[0] & 0x0F) * 4
                if len(dentro) >= sua_testa + 4 and struct.unpack("!H", dentro[sua_testa + 2:sua_testa + 4])[0] == porta:
                    chi, arrivato = da[0], pacchetto[testa] == 3
            trovati.append(chi)
            if arrivato:
                break
    finally:
        ascolto.close()
    return trovati


def classe_della_rete(fuori: str, salti) -> Dict[str, object]:
    """La classe della rete dai salti: {'classe': 'A' | 'B' | 'C' | '', 'operatore', 'doppio_router', 'muta', 'perche'}.

    A: l'indirizzo con cui si esce e' pubblico e in mezzo c'e' un router solo (le porte si possono aprire).
    B: due router privati di fila prima di internet (va messo "in bridge" quello a monte).
    C: in mezzo c'e' la rete di un operatore, spazio 100.64/10 (non si apre niente: serve il relay).
    'muta': i salti tra il router e internet tacciono tutti. Le reti cellulari danno spesso un indirizzo che pare
    pubblico e chiudono tutto in entrata: la classe A e' da prendere con riserva."""
    salti = list(salti or [])
    privati, salto_operatore = [], ""
    for ip in salti:
        tipo = tipo_di(ip) if ip else ""
        if tipo == "pubblico":
            break
        if tipo == "privato":
            privati.append(ip)
        elif tipo == "operatore" and not salto_operatore:
            salto_operatore = ip
    operatore = bool(salto_operatore) or tipo_di(fuori) == "operatore"
    doppio = not operatore and len(set(privati)) >= 2
    muti = risposti = 0
    visto_pubblico = False
    for ip in salti[1:]:
        if ip and tipo_di(ip) == "pubblico":
            visto_pubblico = True
            break
        if ip:
            risposti += 1
        else:
            muti += 1
    muta = visto_pubblico and muti >= 2 and risposti == 0
    if operatore:
        classe, perche = "C", (f"il salto {salto_operatore} è nella rete di un operatore" if salto_operatore
                               else "l'indirizzo con cui esce è nella rete di un operatore")
    elif doppio:
        classe, perche = "B", "prima di internet ci sono due router: " + " → ".join(dict.fromkeys(privati))
    elif tipo_di(fuori) == "pubblico":
        classe, perche = "A", "esce con un indirizzo pubblico e in mezzo c'è un router solo"
    else:
        classe, perche = "", "non si capisce con che indirizzo esce"
    return {"classe": classe, "operatore": operatore, "doppio_router": doppio, "muta": muta, "perche": perche}


def dove_porta(nome: str):
    """Gli indirizzi a cui il nome porta per chi sta su internet; None se non si e' potuto chiedere."""
    try:
        risposta = json.loads(_scarica(ELENCO_DEI_NOMI.format(nome=nome), {"Accept": "application/dns-json"}))
    except (OSError, urllib.error.URLError, ValueError):
        return None
    return sorted({r["data"] for r in risposta.get("Answer") or [] if r.get("type") == 1 and tipo_di(str(r.get("data")))})


# I nomi che servono alla prima installazione: la pagina di partenza, la console, il login, il portale, il TAK Server
NOMI_NECESSARI = ("", "admin.", "authentik.", "takportal.", "takserver.")


def cmd_nomi(dominio: str, chiedi=dove_porta, esce=None) -> int:
    """(2.10.0) Prima di installare: i nomi del dominio portano a questo server? Lo lancia installa.sh, quando il file
    dell'impianto non c'e' ancora. 0: si'; 1: no, e dice che cosa correggere; 3: non si e' potuto sapere."""
    print("== Nomi del dominio (DNS)", flush=True)
    fuori = (esce or indirizzo_visto_da_fuori)()[0]
    if not fuori:
        print("  ! Impossibile stabilire l'indirizzo pubblico di questo server: verificare che raggiunga internet.")
        return 3
    print(f"  indirizzo pubblico di questo server: {fuori}")
    sbagliati = ignoti = 0
    for nome in (p + dominio for p in NOMI_NECESSARI):
        dove = chiedi(nome)
        if dove is None:
            ignoti += 1
            print(f"  ! {nome}: non verificabile in questo momento")
        elif fuori in dove:
            print(f"  ✔ {nome}")
        else:
            sbagliati += 1
            print(f"  ✖ {nome}: " + ("porta a " + ", ".join(dove) if dove else "non esiste"))
    if sbagliati:
        print("  Dove si gestisce il dominio servono due record di tipo A, entrambi verso " + fuori + ":")
        print(f"      {dominio}")
        print(f"      *.{dominio}")
        print("  Su Cloudflare la nuvola deve essere grigia (\"solo DNS\"). Una modifica può richiedere alcuni minuti.")
        print("  Se il server è dietro un relay, i nomi devono portare al relay: in quel caso scrivere salta.")
        return 1
    return 3 if ignoti else 0


def in_un_centro_dati() -> bool:
    """Le macchine in affitto hanno tutte, a questo indirizzo, un servizio del fornitore; a casa non c'e' niente."""
    try:
        urllib.request.urlopen("http://169.254.169.254/", timeout=1.5)
        return True
    except urllib.error.HTTPError:
        return True
    except (OSError, urllib.error.URLError, ValueError):
        return False


def certificato_di(nome: str) -> Dict[str, object]:
    """Il certificato che l'ingresso di questa macchina presenta per quel nome: {'c_e', 'riconosciuto', 'scade'}."""
    esito: Dict[str, object] = {"c_e": False, "riconosciuto": False, "scade": 0}
    try:
        with socket.create_connection(("127.0.0.1", 443), timeout=ATTESA) as presa:
            with ssl.create_default_context().wrap_socket(presa, server_hostname=nome) as sicura:
                esito.update(c_e=True, riconosciuto=True,
                             scade=int(ssl.cert_time_to_seconds(sicura.getpeercert()["notAfter"])))
    except ssl.SSLError:
        esito["c_e"] = True              # risponde, ma con un certificato che questa macchina non riconosce
    except (OSError, ValueError, KeyError):
        pass
    return esito


def porte_dello_stack(imp: Impianto) -> Dict[int, str]:
    """Le porte TCP che lo stack di questa macchina espone, con il nome del modulo che le dichiara nella sua scheda.
    Sono quelle che il relay gira e che "prova" controlla: un modulo nuovo con una porta nuova ci entra da solo."""
    s = carica_stack(imp)
    installati = leggi_installati(imp)
    porte: Dict[int, str] = {}
    for mid in moduli_in_uso(s, imp):
        if mid not in s.moduli or not in_uso(s, imp, mid, installati):
            continue
        for i in s.moduli[mid].get("indirizzi") or []:
            if i.get("tipo") == "porta" and str(i.get("valore")).isdigit() and int(i["valore"]) not in MAI_GIRATE:
                porte.setdefault(int(i["valore"]), s.moduli[mid]["nome"])
    for porta in (80, 443):                  # l'ingresso c'e' sempre, anche prima di essere installato
        porte.setdefault(porta, s.moduli["ingresso"]["nome"] if "ingresso" in s.moduli else "Ingresso")
    return dict(sorted(porte.items()))


def nomi_delle_pagine(imp: Impianto) -> List[str]:
    """I nomi delle pagine dello stack di questa macchina: dei moduli installati, o di tutti se non c'e' ancora niente."""
    import motore
    s = carica_stack(imp)
    accesi = {mid for mid, voce in leggi_installati(imp).items() if (voce or {}).get("acceso")}
    quali = (accesi | {"ingresso"}) if accesi else set(moduli_in_uso(s, imp))
    testo, _ = motore.caddyfile(s, imp, quali)
    return sorted(set(re.findall(r"^([a-z0-9.-]+) \{$", testo, re.M)))


def raccogli(imp: Impianto, con_i_salti: bool = True) -> Dict[str, object]:
    """Tutto quello che si puo' sapere guardando, in un solo oggetto: e' quello che giudica() legge."""
    prova = os.environ.get("TAKIT_FATTI_DI_PROVA")
    if prova:                            # per le prove: i fatti arrivano da un file, senza toccare la rete
        with open(prova, encoding="utf-8") as f:
            return json.load(f)
    indirizzi, router = indirizzi_della_macchina()
    nomi = nomi_delle_pagine(imp)
    fuori, udp = indirizzo_visto_da_fuori()
    relay = dict(imp.collegamento or {})
    return {"indirizzi": [i for i in indirizzi if i != TUNNEL_QUI], "router": router, "fuori": fuori, "udp_esce": udp,
            "centro_dati": in_un_centro_dati(), "salti": salti_verso_internet() if con_i_salti and fuori else None,
            "nomi": {n: (dove_porta(n) if fuori else None) for n in nomi}, "porte": list(porte_dello_stack(imp)),
            "certificati": imp.certificati, "certificato": certificato_di(imp.dominio), "dominio": imp.dominio,
            "relay": relay.get("relay", ""), "tunnel": stato_del_tunnel() if relay else None,
            "adesso": int(time.time())}


def giudica(f: Dict[str, object]) -> Dict[str, object]:
    """Dai fatti al giudizio: {'rete', 'classe', 'raggiungibile', 'consiglio', 'righe' (i dettagli), 'breve'}.

    'rete': 'pubblica' (l'indirizzo pubblico e' suo), 'fornitore' (centro dati che glielo gira), 'router' (dietro un
    router: le porte si potrebbero aprire), 'doppio' (due router di fila), 'operatore' (dietro la rete di un operatore:
    non si aprono), 'niente' (senza internet in questo momento).
    'consiglio': 'niente' (e' gia' raggiungibile), 'nomi', 'certificato', 'porte-o-relay', 'bridge-o-relay', 'relay',
    'riprova'. Con un relay collegato i nomi devono portare al relay, e il giudizio guarda quello."""
    indirizzi = [str(i) for i in f.get("indirizzi") or []]
    fuori = str(f.get("fuori") or "")
    router = str(f.get("router") or "")
    relay = str(f.get("relay") or "")
    tunnel = f.get("tunnel") if isinstance(f.get("tunnel"), dict) else None
    nomi: Dict[str, object] = dict(f.get("nomi") or {})
    salti = f.get("salti")
    righe: List[str] = []
    righe.append("  indirizzi di questa macchina: " + (", ".join(indirizzi) or "nessuno"))
    righe.append("  instrada tutto verso: " + (router or "nessuno (nessun percorso verso internet)"))
    righe.append("  indirizzo di uscita su internet: " + (fuori or "nessuno: nessuno dei servizi interrogati ha risposto"))
    if fuori and f.get("udp_esce") is False:
        righe.append("  ! i server STUN non rispondono: da questa rete l'UDP forse non esce. A un tunnel serve: nel caso, "
                     "porta 443.")
    if isinstance(salti, list) and salti:
        righe.append("  primi salti verso internet: " + " → ".join(
            (f"{ip} ({tipo_di(ip)})" if ip else "muto") for ip in salti))
    elif fuori and "salti" in f:
        righe.append("  primi salti verso internet: non verificabili")
    classe = classe_della_rete(fuori, salti if isinstance(salti, list) else [])
    locale_operatore = any(tipo_di(i) == "operatore" for i in indirizzi + [router])
    if not fuori:
        rete = "niente"
    elif fuori in indirizzi:
        rete = "pubblica"
    elif locale_operatore or classe["classe"] == "C":
        rete = "operatore"
    elif f.get("centro_dati"):
        rete = "fornitore"
    elif classe["classe"] == "B":
        rete = "doppio"
    else:
        rete = "router"
    deve = relay or fuori                # dove devono portare i nomi: al relay, se c'e'
    altrove = {n: v for n, v in nomi.items() if isinstance(v, list) and v and deve not in v}
    assenti = sorted(n for n, v in nomi.items() if isinstance(v, list) and not v)
    non_chiesti = sorted(n for n, v in nomi.items() if v is None)
    giusti = sorted(n for n, v in nomi.items() if isinstance(v, list) and deve and deve in v)
    if nomi and fuori:
        righe.append(f"  nomi che portano {'al relay' if relay else 'qui'}: {len(giusti)} su {len(nomi)}"
                     + (f"; non esistono su internet: {', '.join(assenti)}" if assenti else "")
                     + ("; portano altrove: " + ", ".join(f"{n} → {', '.join(v)}" for n, v in sorted(altrove.items()))
                        if altrove else "")
                     + (f"; non verificati: {', '.join(non_chiesti)}" if non_chiesti else ""))
    cert = dict(f.get("certificato") or {})
    interni = f.get("certificati") == "interni"
    pubblico_valido = bool(cert.get("riconosciuto")) and not interni and int(cert.get("scade") or 0) > int(f.get("adesso") or 0)
    if interni:
        righe.append("  certificati: interni (firmati da questa macchina: telefoni e browser non li considerano affidabili)")
    elif pubblico_valido:
        righe.append("  certificato pubblico: c'è, vale fino al " + time.strftime("%d/%m/%Y", time.gmtime(int(cert["scade"]))))
    elif cert.get("c_e"):
        righe.append("  certificato pubblico: l'ingresso risponde, ma con un certificato che non è riconosciuto")
    else:
        righe.append("  certificato pubblico: non si vede (l'ingresso non è installato, o non risponde)")
    if relay:
        vivo = bool(tunnel and tunnel.get("vivo"))
        righe.append(f"  relay: {relay}, tunnel " + ("attivo" if vivo else "fermo" + (
            f" ({tunnel.get('perche')})" if tunnel and tunnel.get("perche") else "")))
    porte = ", ".join(str(p) for p in f.get("porte") or [])

    breve: List[str] = []
    raggiungibile, consiglio = False, "riprova"
    come_esce = f"su internet esce come {fuori}, ma i suoi indirizzi sono {', '.join(indirizzi) or 'altri'}"
    guasti = ([f"{len(assenti)} non esistono su internet"] if assenti else []) + \
             ([f"{len(altrove)} portano a un altro indirizzo"] if altrove else [])
    if relay:
        if not (tunnel and tunnel.get("vivo")):
            consiglio = "relay"
            breve.append(f"ERRORE: questa macchina è collegata al relay {relay}, ma il tunnel è fermo: dall'esterno non è "
                         "raggiungibile. Premere di nuovo \"Collega il relay\"; se non basta, verificare che il relay sia acceso.")
        elif guasti:
            consiglio = "nomi"
            breve.append(f"! Il tunnel verso il relay {relay} è vivo, ma dei {len(nomi)} nomi di questa macchina "
                         f"{' e '.join(guasti)}: devono portare tutti al relay ({relay}). Vanno sistemati dove si gestisce "
                         "il dominio: il nome e il nome preceduto dall'asterisco.")
        elif not pubblico_valido:
            consiglio = "certificato"
            breve.append(f"! Il tunnel verso il relay {relay} è vivo e i nomi portano lì, ma il certificato pubblico non "
                         "è ancora presente. Se l'ingresso è appena stato installato, riprovare tra qualche minuto; poi premere "
                         "\"Prova le porte dall'esterno\".")
        else:
            raggiungibile, consiglio = True, "niente"
            breve.append(f"✔ Questa macchina è raggiungibile da internet attraverso il relay {relay}: il tunnel è attivo, i "
                         f"suoi {len(nomi)} nomi portano al relay e il certificato pubblico è presente.")
    elif rete == "niente":
        breve.append("! In questo momento questa macchina non raggiunge internet: impossibile stabilire se è raggiungibile "
                     "dall'esterno. Chi è sulla sua stessa rete può comunque usarla.")
    elif rete in ("pubblica", "fornitore"):
        di_chi = ("ha un indirizzo pubblico proprio" if rete == "pubblica"
                  else "è in un centro dati, che le inoltra un indirizzo pubblico") + f" ({fuori})"
        if guasti:
            consiglio = "nomi"
            breve.append(f"! Questa macchina {di_chi}, ma dei suoi {len(nomi)} nomi {' e '.join(guasti)}: chi usa "
                         "quei nomi non arriva qui. Vanno corretti dove si gestisce il dominio.")
        elif not pubblico_valido:
            consiglio = "certificato"
            breve.append(f"! Questa macchina {di_chi} e i suoi nomi portano lì, ma il certificato pubblico non è "
                         "ancora presente: è la prova che internet la raggiunge. Se l'ingresso è appena stato installato, "
                         "riprovare tra qualche minuto; se la situazione non cambia, le porte 80 e 443 sono chiuse (dal firewall del "
                         "fornitore o da quello della macchina).")
        else:
            raggiungibile, consiglio = True, "niente"
            breve.append(f"✔ Questa macchina è raggiungibile da internet: {di_chi}, i suoi {len(nomi)} nomi portano lì e "
                         "il certificato pubblico è presente. Il relay non serve.")
    elif rete == "operatore":
        consiglio = "relay"
        breve.append(f"! Questa macchina è dietro la rete di un operatore ({come_esce}): non è raggiungibile dall'esterno "
                     "e non è possibile aprire le porte. Serve un relay: \"Prepara la chiave per il relay\", poi "
                     "\"Collega il relay\". Nel frattempo è utilizzabile da chi è sulla sua stessa rete.")
    elif rete == "doppio":
        consiglio = "bridge-o-relay"
        breve.append(f"! Questa macchina è dietro due router in cascata ({classe['perche'].split(': ')[-1]}): non è raggiungibile "
                     "dall'esterno. Se resta sempre qui: impostare \"in bridge\" il router a monte e aprire le porte "
                     "sull'altro. Se si sposta, o se i router non sono gestiti direttamente: un relay.")
    else:
        consiglio = "porte-o-relay"
        riserva = (" Attenzione: nessun passaggio verso internet risponde, come sulle reti cellulari che assegnano un indirizzo "
                   "pubblico ma bloccano tutto in entrata: qui aprire le porte potrebbe non bastare.") if classe["muta"] else ""
        breve.append(f"! Questa macchina è dietro un router ({come_esce}): non è raggiungibile dall'esterno. "
                     "Se resta sempre nello stesso posto si possono aprire le porte sul router; se si sposta serve un "
                     "relay, che funziona da qualunque rete: \"Prepara la chiave per il relay\", poi \"Collega il relay\"."
                     + riserva)
    if porte and rete != "niente" and not relay:
        breve.append(f"  Senza un relay le porte ({porte}) non si possono provare da questa macchina: la prova è un telefono in "
                     "rete cellulare che si collega.")
    return {"rete": rete, "classe": classe["classe"], "raggiungibile": raggiungibile, "consiglio": consiglio,
            "righe": righe, "breve": breve}


# --------------------------------------------------------------------------
# Il relay
# --------------------------------------------------------------------------


def cartella_del_relay(imp: Impianto) -> str:
    """Dove stanno la chiave con cui lo stack entra nel relay e l'elenco dei relay gia' visti: accanto all'impianto,
    leggibile solo dall'amministratore."""
    return os.path.join(os.path.dirname(imp.file), "collegamento")


def _lancia(comando: List[str], dati: Optional[str] = None, attesa: int = 60) -> Tuple[int, str]:
    try:
        r = subprocess.run(comando, input=dati, capture_output=True, text=True, timeout=attesa)
    except subprocess.TimeoutExpired:
        return 124, f"dopo {attesa} secondi non aveva finito"
    except OSError as e:
        return 127, str(e)
    return r.returncode, (r.stdout + r.stderr).strip()


def chiave_pubblica(imp: Impianto) -> str:
    """La chiave pubblica con cui lo stack entra nel relay. La coppia nasce qui la prima volta; la privata non esce."""
    cartella = cartella_del_relay(imp)
    file = os.path.join(cartella, "chiave")
    if not os.path.exists(file + ".pub"):
        os.makedirs(cartella, mode=0o700, exist_ok=True)
        os.chmod(cartella, 0o700)
        codice, testo = _lancia([os.environ.get("TAKIT_SSH_KEYGEN", "ssh-keygen"), "-q", "-t", "ed25519", "-N", "",
                                 "-C", f"takit-stack {imp.dominio}", "-f", file])
        if codice != 0:
            raise RuntimeError(f"impossibile creare la chiave: {testo[:200]}")
    with open(file + ".pub", encoding="utf-8") as f:
        return f.read().strip()


def _ssh(imp: Impianto, relay: str, utente: str, comando: str, dati: Optional[str] = None, attesa: int = 240):
    """Un comando sul relay. I valori dentro `comando` sono sempre controllati prima: porte, chiavi, mai testo libero."""
    cartella = cartella_del_relay(imp)
    return _lancia([os.environ.get("TAKIT_SSH", "ssh"), "-i", os.path.join(cartella, "chiave"),
                    "-o", "BatchMode=yes", "-o", "IdentitiesOnly=yes", "-o", "ConnectTimeout=15",
                    "-o", "StrictHostKeyChecking=accept-new",
                    "-o", "UserKnownHostsFile=" + os.path.join(cartella, "relay-visti"),
                    "-p", os.environ.get("TAKIT_PORTA_SSH_DEL_RELAY", "22"), f"{utente}@{relay}", comando], dati, attesa)


def _da_amministratore(utente: str, comando: str) -> str:
    return comando if utente == "root" else "sudo -n " + comando


def script_del_relay(imp: Impianto) -> str:
    with open(os.path.join(imp.radice, "moduli", "collegamento", "relay", "relay.sh"), encoding="utf-8") as f:
        return f.read()


def prepara_il_relay(imp: Impianto, relay: str, utente: str, porta: int) -> Tuple[str, str]:
    """Manda relay.sh al relay e lo lancia. Restituisce (chiave pubblica del tunnel del relay, "") o ("", perche' no)."""
    script = script_del_relay(imp)
    tcp = " ".join(str(p) for p in porte_dello_stack(imp))
    codice, testo = _ssh(imp, relay, utente, _da_amministratore(
        utente, f"env RELAY_PORTA={int(porta)} RELAY_TCP='{tcp}' bash -s -- prepara"), script)
    trovata = re.search(r"^CHIAVE_DEL_RELAY=(\S+)$", testo, re.M)
    if codice != 0 or not trovata or not RE_CHIAVE_WG.match(trovata.group(1)):
        return "", (testo.splitlines() or ["nessuna risposta"])[-1][:300]
    return trovata.group(1), ""


def impronta_dello_script(imp: Impianto) -> str:
    with open(os.path.join(imp.radice, "moduli", "collegamento", "relay", "relay.sh"), "rb") as f:
        return hashlib.sha256(f.read()).hexdigest()[:16]


def com_e_il_relay(imp: Impianto) -> Dict[str, object]:
    """Quello che il relay deve avere adesso: le porte dello stack e lo script di questa versione."""
    return {"porte": list(porte_dello_stack(imp)), "script": impronta_dello_script(imp)}


def da_aggiornare(imp: Impianto) -> str:
    """Perche' il relay va aggiornato, oppure "". Confronta quello che gli e' stato dato l'ultima volta (scritto nella
    voce dell'impianto) con quello che serve adesso."""
    voce = imp.collegamento or {}
    if not voce:
        return ""
    serve = com_e_il_relay(imp)
    aveva = [int(p) for p in voce.get("porte") or [] if str(p).isdigit()]
    nuove = [p for p in serve["porte"] if p not in aveva]
    tolte = [p for p in aveva if p not in serve["porte"]]
    perche = []
    if nuove:
        perche.append("porte nuove da girare: " + ", ".join(str(p) for p in nuove))
    if tolte:
        perche.append("porte che non servono più: " + ", ".join(str(p) for p in tolte))
    if voce.get("script") != serve["script"]:
        perche.append("lo script del relay è cambiato con questa versione dello stack")
    return "; ".join(perche)


def testo_del_tunnel(chiave_privata: str, chiave_del_relay: str, relay: str, porta: int) -> str:
    """Il file del tunnel su questa macchina. MTU 1280: sulle reti cellulari i pacchetti piu' grandi si perdono senza
    dirlo (trovato sul campo da infra-TAK). Il tunnel porta solo all'altro capo: il resto del traffico non lo tocca."""
    return ("[Interface]\n"
            f"Address = {TUNNEL_QUI}/24\n"
            "MTU = 1280\n"
            f"PrivateKey = {chiave_privata}\n\n"
            "[Peer]\n"
            f"PublicKey = {chiave_del_relay}\n"
            f"Endpoint = {relay}:{porta}\n"
            f"AllowedIPs = {TUNNEL_RELAY}/32\n"
            "PersistentKeepalive = 25\n")


def stato_del_tunnel() -> Dict[str, object]:
    """{'vivo': bool, 'eta': secondi dall'ultimo scambio o None, 'perche': ""}."""
    codice, testo = _lancia([os.environ.get("TAKIT_WG", "wg"), "show", SCHEDA, "latest-handshakes"], attesa=10)
    if codice != 0:
        return {"vivo": False, "eta": None, "perche": "il tunnel non è acceso su questa macchina"}
    quando = [int(p.split()[-1]) for p in testo.splitlines() if p.split() and p.split()[-1].isdigit()]
    if not quando or max(quando) == 0:
        return {"vivo": False, "eta": None, "perche": "il relay non ha mai risposto"}
    eta = max(0, int(time.time()) - max(quando))
    return {"vivo": eta <= TUNNEL_FERMO_DOPO, "eta": eta,
            "perche": "" if eta <= TUNNEL_FERMO_DOPO else f"nessuno scambio con il relay da {eta} secondi"}


def scrivi_la_voce(imp: Impianto, nuova: Optional[dict]) -> None:
    """La voce "collegamento" del file dell'impianto: scritta quando il relay e' collegato, tolta quando si scollega."""
    dati = leggi_json(imp.file)
    if nuova is None:
        dati.pop("collegamento", None)
    else:
        dati["collegamento"] = nuova
    riscrivi(imp.file, json.dumps(dati, ensure_ascii=False, indent=2) + "\n")
    leggi_impianto(imp.file)             # se non si rilegge, meglio saperlo subito


def _accendi_il_tunnel() -> Tuple[int, str]:
    systemctl = os.environ.get("TAKIT_SYSTEMCTL", "systemctl")
    _lancia([systemctl, "enable", f"wg-quick@{SCHEDA}"])
    return _lancia([systemctl, "restart", f"wg-quick@{SCHEDA}"])


def _aspetta_il_tunnel(secondi: int) -> Dict[str, object]:
    """Aspetta che il relay risponda dentro il tunnel: un colpetto al secondo, perche' il tunnel si sveglia col traffico."""
    stato: Dict[str, object] = {"vivo": False, "perche": ""}
    try:
        secondi = int(os.environ.get("TAKIT_ATTESA_TUNNEL", secondi))
    except ValueError:
        pass
    for _ in range(max(1, secondi)):
        risponde = _lancia([os.environ.get("TAKIT_PING", "ping"), "-c", "1", "-W", "1", TUNNEL_RELAY], attesa=5)[0] == 0
        stato = stato_del_tunnel()
        if stato["vivo"] and risponde:
            break
        stato = dict(stato, vivo=False, perche=stato["perche"] or "il relay non risponde dentro il tunnel")
        time.sleep(1)
    return stato


def cmd_misura(imp: Impianto) -> int:
    print("== La rete intorno a questa macchina", flush=True)
    giudizio = giudica(raccogli(imp))
    print("\n".join(giudizio["righe"]))
    print("\n== In breve")
    print("\n".join(giudizio["breve"]))
    return 0


def cmd_guarda(imp: Impianto) -> int:
    print("== Collegamento a internet", flush=True)
    giudizio = giudica(raccogli(imp, con_i_salti=False))
    print("\n".join(giudizio["righe"]))
    print("\n== In breve")
    print("\n".join(giudizio["breve"]))
    return 0


def cmd_chiave(imp: Impianto) -> int:
    print("== Chiave per il relay", flush=True)
    try:
        chiave = chiave_pubblica(imp)
    except (OSError, RuntimeError) as e:
        print(f"\n== In breve\nERRORE: {e}")
        return 1
    print("  Alla creazione della macchina del relay, il fornitore chiede una \"chiave SSH\" (SSH key): incollare questa")
    print("  riga per intero, così com'è. È una chiave pubblica: si può mostrare. Quella privata resta su questa macchina.\n")
    print(chiave)
    print("\n== In breve")
    print("✔ La chiave qui sopra va incollata dal fornitore nel campo \"chiave SSH\" quando si crea il relay. Poi: "
          "\"Collega il relay\", con il suo indirizzo.")
    return 0


def cmd_collega(imp: Impianto) -> int:
    righe = [r.strip() for r in sys.stdin.read().splitlines()]
    relay, utente, porta = (righe + ["", "", ""])[:3]
    utente, porta = utente or "ubuntu", porta or str(PORTE_DEL_TUNNEL[0])
    print("== Collegamento al relay", flush=True)

    def errore(testo: str) -> int:
        print(f"\n== In breve\nERRORE: {testo}")
        return 1
    if tipo_di(relay) == "" or ":" in relay:
        return errore("l'indirizzo del relay va scritto come quattro numeri, per esempio 203.0.113.7.")
    if not RE_UTENTE_DEL_RELAY.match(utente):
        return errore("l'utente del relay è una sola parola in minuscolo, per esempio ubuntu o root.")
    if not porta.isdigit() or int(porta) not in PORTE_DEL_TUNNEL:
        return errore("la porta del tunnel può essere 51820 (la più sicura sulle reti cellulari) o 443 (per le reti "
                      "che lasciano passare solo quella).")
    porta_n = int(porta)
    if tipo_di(relay) != "pubblico":
        print(f"  ! {relay} non è un indirizzo pubblico: adatto solo a una prova, non è raggiungibile da internet")
    try:
        chiave_pubblica(imp)
    except (OSError, RuntimeError) as e:
        return errore(str(e))
    # un relay rifatto dal fornitore ha un'identita' nuova: chi preme "Collega" ha appena scritto l'indirizzo, e si fida
    _lancia([os.environ.get("TAKIT_SSH_KEYGEN", "ssh-keygen"), "-R", relay, "-f",
             os.path.join(cartella_del_relay(imp), "relay-visti")])
    codice, testo = _ssh(imp, relay, utente, "true", attesa=40)
    if codice != 0:
        return errore(f"impossibile accedere al relay {relay} come {utente}: {(testo.splitlines() or ['nessuna risposta'])[-1][:200]}. "
                      "La chiave di \"Prepara la chiave per il relay\" è stata inserita presso il fornitore alla creazione "
                      "della macchina? L'utente è corretto (di solito ubuntu, oppure root)?")
    print(f"  ✔ accesso al relay {relay} come {utente}", flush=True)
    chiave_del_relay, perche = prepara_il_relay(imp, relay, utente, porta_n)
    if not chiave_del_relay:
        return errore(f"il relay non si è lasciato preparare: {perche}")
    print("  ✔ relay preparato: tunnel e porte inoltrate (" + ", ".join(str(p) for p in porte_dello_stack(imp)) + ")", flush=True)
    wg = os.environ.get("TAKIT_WG", "wg")
    if not shutil.which(wg):
        print("  installazione di WireGuard su questa macchina...", flush=True)
        _lancia(["apt-get", "install", "-y", "-qq", "wireguard-tools"], attesa=300)
        if not shutil.which(wg):
            return errore("impossibile installare WireGuard su questa macchina (pacchetto wireguard-tools).")
    codice, privata = _lancia([wg, "genkey"])
    codice2, pubblica = _lancia([wg, "pubkey"], privata + "\n")
    if codice != 0 or codice2 != 0 or not RE_CHIAVE_WG.match(privata) or not RE_CHIAVE_WG.match(pubblica):
        return errore("impossibile creare le chiavi del tunnel su questa macchina.")
    file = os.path.join(os.environ.get("TAKIT_CARTELLA_WG", "/etc/wireguard"), SCHEDA + ".conf")
    os.makedirs(os.path.dirname(file), mode=0o700, exist_ok=True)
    with open(os.open(file + ".nuovo", os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600), "w", encoding="utf-8") as f:
        f.write(testo_del_tunnel(privata, chiave_del_relay, relay, porta_n))
    os.replace(file + ".nuovo", file)
    codice, testo = _ssh(imp, relay, utente, _da_amministratore(utente, f"bash -s -- macchina {pubblica}"),
                         script_del_relay(imp))
    if codice != 0 or "MACCHINA_AUTORIZZATA=" not in testo:
        return errore(f"il relay non ha accettato questa macchina: {(testo.splitlines() or ['nessuna risposta'])[-1][:200]}")
    codice, testo = _accendi_il_tunnel()
    if codice != 0:
        return errore(f"il tunnel su questa macchina non si avvia: {testo[:200]}")
    scrivi_la_voce(imp, dict({"relay": relay, "utente": utente, "porta": porta_n, "dal": int(time.time())},
                             **com_e_il_relay(imp)))
    stato = _aspetta_il_tunnel(15)
    if not stato["vivo"]:
        altra = PORTE_DEL_TUNNEL[1] if porta_n == PORTE_DEL_TUNNEL[0] else PORTE_DEL_TUNNEL[0]
        return errore(f"relay preparato e tunnel acceso, ma il relay non risponde sulla porta {porta_n} ({stato['perche']}). "
                      f"Di solito la causa è il firewall del fornitore del relay: vanno aperte in entrata le porte UDP {porta_n} e {altra}. "
                      f"Oppure questa rete blocca quella porta: riprovare con la {altra}.")
    print("  ✔ tunnel attivo: il relay risponde", flush=True)
    print("\n== In breve")
    print(f"✔ Questa macchina è collegata al relay {relay}: tutto quello che arriva al relay sulle porte dello stack passa "
          "da qui, da qualunque rete.")
    print(f"  Ora: 1) dove si gestisce il dominio, far puntare a {relay} il nome {imp.dominio} e il nome *.{imp.dominio}; "
          "2) presso il fornitore del relay aprire in entrata le porte TCP " + ", ".join(str(p) for p in porte_dello_stack(imp))
          + "; 3) premere \"Prova le porte dall'esterno\".")
    return 0


def cmd_aggiorna(imp: Impianto) -> int:
    """Ridice al relay le porte da girare. Non tocca le chiavi e non spegne il tunnel: riscrive le regole."""
    print("== Relay", flush=True)
    voce = dict(imp.collegamento or {})
    if not voce:
        print("\n== In breve\n✔ Nessun relay collegato: nulla da aggiornare.")
        return 0
    perche = da_aggiornare(imp)
    if not perche and os.environ.get("TAKIT_RELAY_COMUNQUE") != "1":
        print("\n== In breve")
        print(f"✔ Il relay {voce['relay']} è già aggiornato: inoltra le porte " + ", ".join(str(p) for p in porte_dello_stack(imp)) + ".")
        return 0
    print(f"  {perche or 'riscrittura delle regole del relay'}", flush=True)
    chiave, errore = prepara_il_relay(imp, voce["relay"], voce["utente"], int(voce["porta"]))
    if not chiave:
        print("\n== In breve")
        print(f"ERRORE: aggiornamento del relay {voce['relay']} non riuscito ({errore}): per ora inoltra ancora le porte "
              "precedenti. Riprovare con \"Aggiorna il relay\"; se l'accesso non riesce più, \"Collega il relay\".")
        return 1
    scrivi_la_voce(imp, dict(voce, **com_e_il_relay(imp)))
    stato = _aspetta_il_tunnel(10)
    if not stato["vivo"]:
        print("\n== In breve")
        print(f"ERRORE: il relay {voce['relay']} ha ricevuto le nuove regole, ma il tunnel non risponde ({stato['perche']}). "
              "Attendere un minuto e premere \"Prova le porte dall'esterno\"; se resta fermo, \"Collega il relay\".")
        return 1
    print("\n== In breve")
    print(f"✔ Relay {voce['relay']} aggiornato: ora inoltra le porte " + ", ".join(str(p) for p in porte_dello_stack(imp))
          + ". Aprirle anche presso il fornitore del relay, in entrata (TCP).")
    return 0


def cmd_scollega(imp: Impianto) -> int:
    print("== Scollego il relay", flush=True)
    systemctl = os.environ.get("TAKIT_SYSTEMCTL", "systemctl")
    _lancia([systemctl, "disable", "--now", f"wg-quick@{SCHEDA}"])
    file = os.path.join(os.environ.get("TAKIT_CARTELLA_WG", "/etc/wireguard"), SCHEDA + ".conf")
    try:
        os.remove(file)
    except OSError:
        pass
    era = (imp.collegamento or {}).get("relay", "")
    scrivi_la_voce(imp, None)
    print("\n== In breve")
    print(f"✔ Tunnel spento: questa macchina non passa più dal relay{(' ' + era) if era else ''}. Il relay resta com'è: "
          "se non serve più, si cancella dal fornitore. I nomi del dominio portano ancora lì: vanno cambiati.")
    return 0


def cmd_stato(imp: Impianto) -> int:
    """Per la sorveglianza: esce con 0 se il tunnel e' vivo, e dice perche' nell'ultima riga."""
    if not imp.collegamento:
        print("nessun relay collegato")
        return 0
    stato = stato_del_tunnel()
    if stato["vivo"]:
        resta = da_aggiornare(imp)
        print(f"tunnel attivo verso il relay {imp.collegamento['relay']} (ultimo scambio {stato['eta']} secondi fa)"
              + (f"; da aggiornare ({resta}): premere \"Aggiorna il relay\"" if resta else ""))
        return 0
    print(f"il tunnel verso il relay {imp.collegamento['relay']} è fermo: {stato['perche']}. Dall'esterno questa macchina non è raggiungibile")
    return 1


def _si_collega(dove: str, porta: int, attesa: float = 5.0) -> Tuple[bool, int]:
    inizio = time.time()
    try:
        with socket.create_connection((dove, porta), timeout=attesa):
            return True, int((time.time() - inizio) * 1000)
    except OSError:
        return False, 0


def prova_le_porte(porte: Dict[int, str], relay: str, dominio: str, prova=_si_collega, ascolta=None) -> Dict[str, object]:
    """Una riga per porta. Con un relay ci si collega al suo indirizzo pubblico: e' la strada dei telefoni (internet,
    muro del fornitore, relay, tunnel, questa macchina), quindi un rosso e' vero. Senza relay la macchina proverebbe se
    stessa: un collegamento fallito non prova niente, e si dice "non verificabile" invece di rosso."""
    if ascolta is None:
        import salute
        def ascolta(porta: int) -> bool:
            return salute.porta_con_qualcuno(porta) == ""
    righe, rossi, verdi, incerte, vuote = [], [], [], [], []
    for porta, modulo in porte.items():
        qui = ascolta(porta)
        if not qui:
            vuote.append(porta)
            righe.append(f"  · {porta:<5} {modulo}: su questa macchina nessuno ascolta (il modulo non è installato, o è spento)")
            continue
        arriva, ms = prova(relay or dominio, porta)
        if arriva:
            verdi.append(porta)
            righe.append(f"  ✔ {porta:<5} {modulo}: raggiunta " + (f"passando dal relay ({ms} ms)" if relay else "al suo nome pubblico"))
        elif relay:
            rossi.append(porta)
            righe.append(f"  ✖ {porta:<5} {modulo}: in ascolto qui, ma non raggiungibile attraverso il relay")
        else:
            incerte.append(porta)
            righe.append(f"  ? {porta:<5} {modulo}: in ascolto qui; da questa macchina non si può stabilire se è raggiungibile dall'esterno")
    return {"righe": righe, "rossi": rossi, "verdi": verdi, "incerte": incerte, "vuote": vuote}


def cmd_prova(imp: Impianto) -> int:
    relay = (imp.collegamento or {}).get("relay", "")
    print("== Le porte dello stack, dall'esterno" + (f" (passando dal relay {relay})" if relay else ""), flush=True)
    if relay and not stato_del_tunnel()["vivo"]:
        print("\n== In breve")
        print(f"ERRORE: il tunnel verso il relay {relay} è fermo: {stato_del_tunnel()['perche']}. Prima di provare le porte "
              "va ripristinato: \"Collega il relay\".")
        return 1
    esito = prova_le_porte(porte_dello_stack(imp), relay, imp.dominio)
    print("\n".join(esito["righe"]))
    print("\n== In breve")
    elenco = lambda porte: ", ".join(str(p) for p in porte)       # noqa: E731
    if esito["rossi"]:
        print(f"ERRORE: attraverso il relay non si raggiungono le porte {elenco(esito['rossi'])}, in ascolto su questa "
              "macchina. Il blocco è a monte: presso il fornitore del relay vanno aperte in entrata (TCP). Se sono "
              "appena state aperte, premere di nuovo \"Collega il relay\": riscrive anche le regole sul relay.")
        return 1
    if relay:
        print(f"✔ Attraverso il relay si raggiungono tutte le porte in ascolto su questa macchina: {elenco(esito['verdi']) or 'nessuna'}."
              + (f" Non provate, perché qui nessun servizio è in ascolto: {elenco(esito['vuote'])}." if esito["vuote"] else ""))
        return 0
    if esito["incerte"]:
        print(f"! Senza un relay le porte {elenco(esito['incerte'])} non si possono provare da questa macchina: proverebbe "
              "se stessa. La prova vera è un telefono in rete cellulare. Raggiunte al nome pubblico: "
              f"{elenco(esito['verdi']) or 'nessuna'}.")
        return 0
    print(f"✔ Al nome pubblico di questa macchina rispondono le porte {elenco(esito['verdi']) or 'nessuna'}."
          + (f" Qui non ascolta nessuno su: {elenco(esito['vuote'])}." if esito["vuote"] else ""))
    return 0


COMANDI = {"misura": cmd_misura, "guarda": cmd_guarda, "chiave": cmd_chiave, "collega": cmd_collega,
           "aggiorna": cmd_aggiorna, "scollega": cmd_scollega, "stato": cmd_stato, "prova": cmd_prova}


def main(argomenti=None) -> int:
    ap = argparse.ArgumentParser(description="Il modulo Collegamento: rete, relay, prova delle porte.")
    ap.add_argument("comando", choices=sorted(list(COMANDI) + ["nomi"]))
    ap.add_argument("--impianto")
    ap.add_argument("--dominio", help="per il comando nomi: il dominio da verificare")
    a = ap.parse_args(argomenti)
    if a.comando == "nomi":
        if not a.dominio:
            ap.error("il comando nomi richiede --dominio")
        return cmd_nomi(a.dominio)
    if not a.impianto:
        ap.error("serve --impianto")
    try:
        imp = leggi_impianto(a.impianto)
    except (ValueError, OSError) as e:
        print(f"\n== In breve\nERRORE: {e}")
        return 2
    return COMANDI[a.comando](imp)


if __name__ == "__main__":
    sys.exit(main())
