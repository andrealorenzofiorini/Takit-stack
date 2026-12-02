#!/usr/bin/env python3
"""Come questa macchina e' collegata a internet, e se da internet la si raggiunge.

E' la parte che guarda soltanto del modulo "Collegamento" (deciso con Andrea il 2/12/2026: lo stesso stack deve
potersi installare su un server con un indirizzo pubblico e su una macchina che sta dietro un router o dietro la rete
di un operatore; dove serve, si accende un modulo che la rende raggiungibile). Non cambia niente: dice che cosa vede.

Le idee su che cosa guardare vengono dal "Connectivity" di infra-TAK (riconoscere l'indirizzo pubblico vero, il
router, la rete dell'operatore); il codice e' scritto qui, con la sola libreria di Python.

Che cosa NON puo' dire: se le porte del TAK Server si raggiungono da fuori. Da dentro la macchina non si puo' provare;
lo prova un telefono in rete cellulare. L'unica prova da fuori che lo stack ha gia' in mano e' il certificato
pubblico: chi lo rilascia lo da' solo dopo aver raggiunto la macchina da internet.

  python3 strumenti/collegamento.py guarda --impianto /etc/takit-stack/impianto.json
"""
import argparse
import ipaddress
import json
import os
import re
import socket
import ssl
import subprocess
import sys
import time
import urllib.error
import urllib.request
from typing import Dict, List, Tuple

QUI = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, QUI)

from impianto import Impianto, carica_stack, leggi_impianto, leggi_installati, moduli_in_uso  # noqa: E402

OPERATORE = ipaddress.ip_network("100.64.0.0/10")     # lo spazio che gli operatori usano per le loro reti interne
# Chi dice "con che indirizzo ti vedo": due, di due gestori diversi; basta che ne risponda uno.
CHI_MI_VEDE = (("https://api.ipify.org", None), ("https://1.1.1.1/cdn-cgi/trace", r"^ip=(\S+)$"))
# Un elenco dei nomi di internet chiesto fuori dalla macchina (DNS su HTTPS): quello della macchina puo' essere stato
# istruito a rispondere "sono io" (file hosts, rete locale), e qui serve sapere che cosa vede il resto del mondo.
ELENCO_DEI_NOMI = "https://1.1.1.1/dns-query?name={nome}&type=A"
RETI_DI_DOCKER = ("docker", "br-", "veth", "lo")
ATTESA = 6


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


def indirizzo_visto_da_fuori() -> str:
    for dove, come in CHI_MI_VEDE:
        try:
            testo = _scarica(dove)
        except (OSError, urllib.error.URLError, ValueError):
            continue
        trovato = re.search(come, testo, re.M).group(1) if come and re.search(come, testo, re.M) else testo.strip()
        if tipo_di(trovato):
            return trovato
    return ""


def dove_porta(nome: str):
    """Gli indirizzi a cui il nome porta per chi sta su internet; None se non si e' potuto chiedere."""
    try:
        risposta = json.loads(_scarica(ELENCO_DEI_NOMI.format(nome=nome), {"Accept": "application/dns-json"}))
    except (OSError, urllib.error.URLError, ValueError):
        return None
    return sorted({r["data"] for r in risposta.get("Answer") or [] if r.get("type") == 1 and tipo_di(str(r.get("data")))})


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


def nomi_e_porte(imp: Impianto) -> Tuple[List[str], List[int]]:
    """I nomi delle pagine e le porte che lo stack di questa macchina espone: dei moduli installati, o di tutti."""
    import motore
    s = carica_stack(imp)
    accesi = {mid for mid, voce in leggi_installati(imp).items() if (voce or {}).get("acceso")}
    quali = (accesi | {"ingresso"}) if accesi else set(moduli_in_uso(s, imp))
    testo, _ = motore.caddyfile(s, imp, quali)
    nomi = sorted(set(re.findall(r"^([a-z0-9.-]+) \{$", testo, re.M)))
    porte = sorted({int(i["valore"]) for mid in quali if mid in s.moduli for i in s.moduli[mid].get("indirizzi") or []
                    if i.get("tipo") == "porta" and str(i.get("valore")).isdigit()})
    return nomi, porte


def raccogli(imp: Impianto) -> Dict[str, object]:
    """Tutto quello che si puo' sapere guardando, in un solo oggetto: e' quello che giudica() legge."""
    prova = os.environ.get("TAKIT_FATTI_DI_PROVA")
    if prova:                            # per le prove: i fatti arrivano da un file, senza toccare la rete
        with open(prova, encoding="utf-8") as f:
            return json.load(f)
    indirizzi, router = indirizzi_della_macchina()
    nomi, porte = nomi_e_porte(imp)
    fuori = indirizzo_visto_da_fuori()
    return {"indirizzi": indirizzi, "router": router, "fuori": fuori, "centro_dati": in_un_centro_dati(),
            "nomi": {n: (dove_porta(n) if fuori else None) for n in nomi}, "porte": porte,
            "certificati": imp.certificati, "certificato": certificato_di(imp.dominio), "dominio": imp.dominio,
            "adesso": int(time.time())}


def giudica(f: Dict[str, object]) -> Dict[str, object]:
    """Dai fatti al giudizio: {'rete', 'raggiungibile', 'righe' (i dettagli), 'breve' (le righe di "In breve")}.

    'rete': 'pubblica' (l'indirizzo pubblico e' suo), 'fornitore' (centro dati che glielo gira), 'router' (dietro un
    router: le porte si potrebbero aprire), 'operatore' (dietro la rete di un operatore: non si aprono), 'niente'
    (senza internet in questo momento)."""
    indirizzi = [str(i) for i in f.get("indirizzi") or []]
    fuori = str(f.get("fuori") or "")
    router = str(f.get("router") or "")
    nomi: Dict[str, object] = dict(f.get("nomi") or {})
    righe: List[str] = []
    righe.append("  indirizzi di questa macchina: " + (", ".join(indirizzi) or "nessuno"))
    righe.append("  manda tutto a: " + (router or "nessuno (non ha una strada verso internet)"))
    righe.append("  su internet esce come: " + (fuori or "non esce: nessuno dei due servizi interrogati ha risposto"))
    if not fuori:
        rete = "niente"
    elif fuori in indirizzi:
        rete = "pubblica"
    elif any(tipo_di(i) == "operatore" for i in indirizzi + [router]):
        rete = "operatore"
    elif f.get("centro_dati"):
        rete = "fornitore"
    else:
        rete = "router"
    altrove = {n: v for n, v in nomi.items() if isinstance(v, list) and v and fuori not in v}
    assenti = sorted(n for n, v in nomi.items() if isinstance(v, list) and not v)
    non_chiesti = sorted(n for n, v in nomi.items() if v is None)
    giusti = sorted(n for n, v in nomi.items() if isinstance(v, list) and fuori and fuori in v)
    if nomi and fuori:
        righe.append(f"  nomi che portano qui: {len(giusti)} su {len(nomi)}"
                     + (f"; non esistono su internet: {', '.join(assenti)}" if assenti else "")
                     + ("; portano altrove: " + ", ".join(f"{n} → {', '.join(v)}" for n, v in sorted(altrove.items()))
                        if altrove else "")
                     + (f"; non ho potuto chiedere: {', '.join(non_chiesti)}" if non_chiesti else ""))
    cert = dict(f.get("certificato") or {})
    interni = f.get("certificati") == "interni"
    pubblico_valido = bool(cert.get("riconosciuto")) and not interni and int(cert.get("scade") or 0) > int(f.get("adesso") or 0)
    if interni:
        righe.append("  certificati: interni (questa macchina se li firma da sola: telefoni e browser non si fidano)")
    elif pubblico_valido:
        righe.append("  certificato pubblico: c'è, vale fino al " + time.strftime("%d/%m/%Y", time.gmtime(int(cert["scade"]))))
    elif cert.get("c_e"):
        righe.append("  certificato pubblico: l'ingresso risponde, ma con un certificato che non è riconosciuto")
    else:
        righe.append("  certificato pubblico: non si vede (l'ingresso non è installato, o non risponde)")
    porte = ", ".join(str(p) for p in f.get("porte") or [])

    breve: List[str] = []
    raggiungibile = False
    come_esce = f"su internet esce come {fuori}, ma i suoi indirizzi sono {', '.join(indirizzi) or 'altri'}"
    if rete == "niente":
        breve.append("! In questo momento questa macchina non esce su internet: non posso dire se da fuori la si "
                     "raggiunge. Chi è sulla sua stessa rete la usa lo stesso.")
    elif rete in ("pubblica", "fornitore"):
        di_chi = ("ha un indirizzo pubblico suo" if rete == "pubblica"
                  else "è in un centro dati, che le gira un indirizzo pubblico") + f" ({fuori})"
        if assenti or altrove:
            guasti = ([f"{len(assenti)} non esistono su internet"] if assenti else []) + \
                     ([f"{len(altrove)} portano a un altro indirizzo"] if altrove else [])
            breve.append(f"! Questa macchina {di_chi}, ma dei suoi {len(nomi)} nomi {' e '.join(guasti)}: chi scrive "
                         "quei nomi non arriva qui. Vanno sistemati dove si gestisce il dominio.")
        elif not pubblico_valido:
            breve.append(f"! Questa macchina {di_chi} e i suoi nomi portano lì, ma il certificato pubblico non c'è "
                         "ancora: è la prova che internet la raggiunge. Se l'ingresso è appena stato installato, "
                         "riprova tra qualche minuto; se resta così, sono chiuse le porte 80 e 443 (il muro del "
                         "fornitore, o quello della macchina).")
        else:
            raggiungibile = True
            breve.append(f"✔ Questa macchina è raggiungibile da internet: {di_chi}, i suoi {len(nomi)} nomi portano lì e "
                         "il certificato pubblico c'è. Il modulo Collegamento non serve.")
    elif rete == "operatore":
        breve.append(f"! Questa macchina sta dietro la rete di un operatore ({come_esce}): da fuori non la raggiunge "
                     "nessuno, e aprire le porte non si può. Per farsi raggiungere serve il ponte del modulo "
                     "Collegamento (non ancora disponibile); intanto la usa chi è sulla sua stessa rete.")
    else:
        breve.append(f"! Questa macchina sta dietro un router ({come_esce}): da fuori non la raggiunge nessuno. "
                     "Se sta sempre nello stesso posto si possono aprire le porte sul router; se si sposta serve il "
                     "ponte del modulo Collegamento (non ancora disponibile). Intanto la usa chi è sulla sua stessa rete.")
    if porte and rete != "niente":
        breve.append(f"  Le porte del TAK Server e dei moduli ({porte}) da qui dentro non si possono provare: la prova è "
                     "un telefono in rete cellulare che si collega.")
    return {"rete": rete, "raggiungibile": raggiungibile, "righe": righe, "breve": breve}


def cmd_guarda(imp: Impianto) -> int:
    print("== Collegamento a internet", flush=True)
    giudizio = giudica(raccogli(imp))
    print("\n".join(giudizio["righe"]))
    print("\n== In breve")
    print("\n".join(giudizio["breve"]))
    return 0


def main(argomenti=None) -> int:
    ap = argparse.ArgumentParser(description="Come questa macchina e' collegata a internet.")
    ap.add_argument("comando", choices=("guarda",))
    ap.add_argument("--impianto", required=True)
    a = ap.parse_args(argomenti)
    try:
        imp = leggi_impianto(a.impianto)
    except (ValueError, OSError) as e:
        print(f"\n== In breve\nERRORE: {e}")
        return 2
    return cmd_guarda(imp)


if __name__ == "__main__":
    sys.exit(main())
