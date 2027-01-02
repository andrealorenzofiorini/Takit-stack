#!/usr/bin/env python3
"""Il motore: prepara e accende su un server i moduli del profilo, leggendo le loro schede.

Per ogni modulo del profilo che ha la voce "servizi" (formato 3) prende il suo file Docker Compose; li
mette insieme in un solo progetto, nell'ordine in cui i moduli dipendono uno dall'altro. Dalle schede
ricava anche i segreti da creare, gli indirizzi da pubblicare (il Caddyfile dell'ingresso) e i servizi
di sistema di console, sorveglianza e copie.

Uso
  motore.py prepara --impianto FILE [--esce CARTELLA]   scrive tutto in una cartella; non accende nulla
  motore.py accendi --impianto FILE [--a-secco]         prepara e poi accende i servizi
  motore.py spegni  --impianto FILE [--a-secco]         spegne i servizi (i dati restano)
  motore.py stato   --impianto FILE                     chiede a Docker che cosa e' acceso

"prepara" si puo' lanciare su qualunque computer per vedere che cosa succederebbe: crea solo i segreti
che mancano (mai quelli che ci sono gia') e scrive nella cartella indicata.
Solo libreria standard di Python, piu' Docker con Compose sul server.
"""
import argparse
import datetime
import glob
import hashlib
import json
import os
import re
import secrets
import shutil
import signal
import subprocess
import sys
import time
from typing import Dict, List, Optional, Tuple

import aggiornamenti
import piano
from impianto import (RIMANDATA, Impianto, almeno, ambiente_delle_risposte, carica_stack, cartella_dei_certificati_pubblici,
                      da_contare_nei_servizi, impronte_dei_servizi,
                      di_sistema, domande_senza_risposta, e_installato, interfacce_pronte,
                      file_sicuro, ha_servizi, leggi_impianto, leggi_installati, leggi_json, leggi_segreti,
                      moduli_aggiuntivi, moduli_in_uso, nome_della_pagina, pagina_del_modulo, posta_per_i_moduli,
                      risposte_del_modulo, scrivi, scrivi_json, voci_della_posta)

PROGETTO = "takit"
# I moduli con servizi di sistema (formato 8) si comandano con systemd. Le prove mettono qui due programmi finti.
SYSTEMCTL, JOURNALCTL = "systemctl", "journalctl"
# Quello che il login dice di chi e' entrato, e che l'ingresso passa alla pagina. L'ultima (un gettone firmato
# che identifica l'accesso) serve a TAK Portal per riconoscere una stessa sessione.
INTESTAZIONI_LOGIN = ("X-Authentik-Username", "X-Authentik-Groups", "X-Authentik-Email", "X-Authentik-Name",
                      "X-Authentik-Uid", "X-Authentik-Jwt")
# Quello che l'ingresso toglie sempre a chi arriva, prima di tutto: le stesse, piu' i nomi di riserva con cui
# alcune pagine (TAK Portal) cercano l'identita' quando le prime mancano. Nessuno deve poterle scrivere da se'.
INTESTAZIONI_DA_TOGLIERE = INTESTAZIONI_LOGIN + ("X-Authentik-User-Id", "X-Authentik-Userid", "X-Authentik-User-Pk",
                                                 "X-Authentik-Display-Name")


def ordine_di_accensione(s, imp: Impianto) -> List[str]:
    return piano.ordine(moduli_in_uso(s, imp), s.moduli)


def con_servizi(s, mid: str) -> bool:
    m = s.moduli[mid]
    return almeno(m, 3) and isinstance(m.get("servizi"), dict)


def segreto_nuovo(nome: str) -> str:
    """Un segreto a caso per la voce con quel nome: 48 caratteri. Una chiave con cui un programma firma (il nome finisce
    per _CHIAVE_SEGRETA) ne ha 64: Authentik, che e' fatto con Django, a ogni avvio scrive nel suo registro un avviso
    di sicurezza se la sua ha meno di 50 caratteri ("security.W009 ... vulnerable to attack"). Con 48 a caso non era
    debole, ma chi legge quel registro non lo sa (visto nel rapporto del 10/12/2026). Vale per i segreti creati da
    adesso: una chiave che c'e' gia' non si cambia, perche' cambiarla butta fuori chi e' entrato."""
    return secrets.token_urlsafe(48 if nome.endswith("_CHIAVE_SEGRETA") else 36)


def prepara_segreti(s, imp: Impianto) -> Tuple[List[str], List[str]]:
    """Crea i segreti che mancano e che si possono creare da soli. Non tocca mai quelli che ci sono.

    Restituisce (nomi creati, nomi che deve dare l'amministratore e non ci sono ancora)."""
    presenti = leggi_segreti(imp)
    creati, da_dare = [], []
    for mid in moduli_in_uso(s, imp):
        m = s.moduli[mid]
        forniti = set(m.get("segreti_forniti", [])) if almeno(m, 3) else set()
        for nome in m["segreti"]:
            if presenti.get(nome):
                continue
            if nome in forniti:
                da_dare.append(nome)
            elif nome not in creati:
                creati.append(nome)
    if creati:
        vecchio = ""
        try:
            with open(imp.segreti, encoding="utf-8") as f:
                vecchio = f.read()
        except OSError:
            pass
        if vecchio and not vecchio.endswith("\n"):
            vecchio += "\n"
        scrivi(imp.segreti, vecchio + "".join(f"{n}={segreto_nuovo(n)}\n" for n in creati), 0o600)
    return creati, sorted(set(da_dare))


# Dal formato 8 un modulo installato puo' tenere un elenco di pagine sue, una per sottodominio (la rete radio: una per
# gateway, verso il tunnel del gateway). Il motore le pubblica dietro al login come le altre, ma con regole piu'
# strette: verso la pagina passa solo il nome di chi e' entrato, niente cookie e niente altro di Authentik, perche'
# dall'altra parte c'e' un apparato fuori dal server (un Raspberry), non un modulo dello stack.
RE_NOME_IN_ELENCO = re.compile(r"^[a-z0-9](?:[a-z0-9-]{0,18}[a-z0-9])?$")
ELENCO_MAX, ELENCO_BYTE_MAX = 50, 256 << 10
RE_SIGLA_ELENCATA = re.compile(r"^takit-[a-z][a-z0-9-]{1,30}-[a-z][a-z0-9-]{0,30}-[a-z0-9](?:[a-z0-9-]{0,18}[a-z0-9])?$")
FILE_PAGINE_ELENCATE = "pagine-elencate.json"     # nella cartella del login: le sigle pubblicate e quelle tolte
TOLTE_TENUTE = 50


def pagine_elencate(s, imp: Impianto, solo=None) -> List[dict]:
    """Le pagine scritte negli elenchi dei moduli (voce "sottodomini" dal formato 8), controllate una per una."""
    pagine = []
    for mid in ordine_di_accensione(s, imp):
        m = s.moduli[mid]
        if not almeno(m, 8) or (solo is not None and mid not in solo):
            continue
        for i in m["indirizzi"]:
            if i.get("tipo") != "sottodomini":
                continue
            prefisso = i["valore"][:-1]
            try:
                with open(os.path.join(imp.dati, mid, i["elenco"]), encoding="utf-8") as f:
                    d = json.loads(f.read(ELENCO_BYTE_MAX + 1)[:ELENCO_BYTE_MAX + 1])
            except (OSError, ValueError):
                continue
            voci = d.get("pagine") if isinstance(d, dict) and d.get("formato") == 1 else None
            visti = set()
            for v in (voci if isinstance(voci, list) else [])[:ELENCO_MAX]:
                if not (isinstance(v, dict) and isinstance(v.get("nome"), str) and RE_NOME_IN_ELENCO.match(v["nome"])
                        and isinstance(v.get("porta"), int) and not isinstance(v.get("porta"), bool)
                        and 1024 <= v["porta"] <= 65535) or v["nome"] in visti:
                    continue
                visti.add(v["nome"])
                etichetta = prefisso + v["nome"]
                pagine.append({"sigla": f"takit-{mid}-{etichetta}", "nome": f"{m['nome']}: {v['nome']}",
                               "indirizzo": f"https://{etichetta}.{imp.dominio}", "ospite": f"{etichetta}.{imp.dominio}",
                               "solo_amministratori": i["accesso"] == "login-amministratori", "porta": v["porta"],
                               "elencata": True})
    return pagine


# Quello che segue un percorso affidato a un altro modulo: due pezzi (il flusso) e poi un file, con al piu' un codice dopo.
UN_FLUSSO = "([A-Za-z0-9][A-Za-z0-9_-]*/[A-Za-z0-9][A-Za-z0-9_-]*)"
UN_FILE = "([A-Za-z0-9_][A-Za-z0-9_.-]*(?:/[A-Za-z0-9-]+)?)"


def percorsi_di_altri(s, imp: Impianto, m: dict, indirizzo: dict, porta: int, solo=None) -> List[str]:
    """I percorsi di una pagina serviti da un altro modulo (formato 20), solo se quel modulo e' installato.

    A ogni richiesta l'ingresso chiede prima alla pagina, con il cookie di chi arriva, se la persona puo': passa solo con
    una risposta 2xx, tutto il resto (non e' entrato, non puo', pagina spenta o che non conosce la domanda) torna a chi
    ha chiesto. All'altro modulo non arrivano ne' il cookie della pagina ne' credenziali.

    La domanda dice anche quale flusso: i primi due pezzi dopo il percorso (live/drone1). L'indirizzo per l'altro modulo si
    ricompone con gli stessi pezzi: non puo' riceverne uno diverso da quello per cui la pagina ha detto si' (per esempio
    con un ".." in mezzo). Un indirizzo scritto in un altro modo non passa."""
    if not almeno(m, 20):
        return []
    r: List[str] = []
    for p in indirizzo.get("percorsi", []):
        if p["modulo"] not in moduli_in_uso(s, imp) or (solo is not None and p["modulo"] not in solo):
            continue
        base = p["percorso"][:-2]                         # "/video/hls/*" -> "/video/hls"
        nome = base.strip("/").replace("/", "_").replace("-", "_")
        r += [f"\t# {s.moduli[p['modulo']]['nome']}: solo dopo il permesso di {m['nome']}",
              f"\thandle {base}/* {{",
              f"\t\t@{nome} path_regexp {nome} ^{base}/{UN_FLUSSO}/{UN_FILE}$",
              f"\t\thandle @{nome} {{",
              f"\t\t\trewrite * /{{re.{nome}.1}}/{{re.{nome}.2}}",
              f"\t\t\tforward_auth 127.0.0.1:{porta} {{",
              f"\t\t\t\turi {p['permesso']}?{p['argomento']}={{re.{nome}.1}}",
              "\t\t\t}",
              f"\t\t\treverse_proxy 127.0.0.1:{p['porta']} {{",
              "\t\t\t\theader_up -Cookie",
              "\t\t\t\theader_up -Authorization",
              f"\t\t\t\theader_down Location ^/ {base}/",
              "\t\t\t}",
              "\t\t}",
              "\t\thandle {",
              "\t\t\trespond 404",
              "\t\t}",
              "\t}"]
    return r


def caddyfile(s, imp: Impianto, solo=None, prova: str = "") -> Tuple[str, List[str]]:
    """Il file dell'ingresso: un blocco per ogni sottodominio che dice a quale porta locale mandare.

    Con "solo" si pubblicano soltanto gli indirizzi di quei moduli (quelli installati). Una pagina rinominata (voce
    "nomi" dell'impianto) risponde al nome scelto, e il suo nome di fabbrica porta li'. Con "prova" c'e' in piu' un nome
    che risponde soltanto una riga: serve a provare un nome nuovo (DNS e certificato) prima di darlo a una pagina.
    Restituisce (testo, cose da sapere)."""
    note: List[str] = []
    # un nome scritto due volte fermerebbe l'ingresso intero: il secondo si salta, e lo si dice
    usati = {imp.dominio}

    def libero(nome: str, di_chi: str) -> bool:
        if nome in usati:
            note.append(f"{nome} ({di_chi}): questo nome è già usato da un'altra pagina, non lo pubblico due volte")
            return False
        usati.add(nome)
        return True
    porta_login = next((s.moduli[m]["servizi"]["accesso_protetto"] for m in moduli_in_uso(s, imp)
                        if con_servizi(s, m) and "accesso_protetto" in s.moduli[m]["servizi"]
                        and (solo is None or m in solo)), None)
    r = ["# Scritto dal motore di takit-stack leggendo le schede dei moduli. Non modificare a mano:",
         "# alla prossima preparazione viene riscritto.", ""]
    if getattr(imp, "certificati", "pubblici") == "interni":
        # Solo per la prova automatica di installazione: il nome non esiste su internet, quindi nessuno puo' dare un
        # certificato pubblico. L'ingresso firma da se' (local_certs) e non tocca i certificati fidati della macchina.
        r += ["# Certificati interni: questa macchina e' una prova, il suo nome non esiste su internet.",
              "{", "\tlocal_certs", "\tskip_install_trust", "}", ""]
    r += [
         "# L'indirizzo di base dice solo che l'ingresso e' acceso: cosi' la porta 443 risponde anche",
         "# quando nessun modulo ha ancora una pagina sua, e si vede subito se nome e certificato funzionano.",
         f"{imp.dominio} {{", '\trespond "takit: ingresso acceso" 200', "}", ""]
    for mid in ordine_di_accensione(s, imp):
        m = s.moduli[mid]
        if solo is not None and mid not in solo:
            continue
        for i in m["indirizzi"]:
            if i["tipo"] != "sottodominio":
                continue
            nome = f"{nome_della_pagina(imp, mid, i['valore'])}.{imp.dominio}"
            di_fabbrica = f"{i['valore']}.{imp.dominio}"
            if i["accesso"] == "certificato" and almeno(m, 4) and i.get("certificato_pubblico") is True:
                # Il modulo risponde da solo sulle sue porte, ma gli serve un certificato pubblico per questo nome
                # (per esempio per l'arruolamento dei dispositivi): l'ingresso lo ottiene e lo rinnova.
                if not libero(nome, m["nome"]):
                    continue
                r += [f"# {m['nome']}: solo per ottenere il certificato pubblico di questo nome", f"{nome} {{",
                      f'\trespond "takit: questo nome serve a {mid}, che risponde sulle sue porte. Qui non c\'e\' una pagina." 200', "}", ""]
                continue
            porta = i.get("porta_locale") if almeno(m, 3) else None
            if not porta:
                note.append(f"{nome} ({m['nome']}): la scheda non dice ancora a quale porta mandare, non lo pubblico")
                continue
            if i["accesso"] == "certificato":
                note.append(f"{nome} ({m['nome']}): si entra con il certificato, non passa dall'ingresso")
                continue
            if i["accesso"] in ("login", "login-amministratori") and not porta_login:
                note.append(f"{nome} ({m['nome']}): chiede il login ma nessun modulo acceso lo offre, non lo pubblico")
                continue
            if not libero(nome, m["nome"]):
                continue
            r += [f"# {m['nome']}", f"{nome} {{"]
            if i["accesso"] in ("login", "login-amministratori"):
                # I percorsi che la scheda lascia aperti a chi non e' entrato (formato 5): arrivano al modulo senza
                # passare dal login, e senza nessuna delle intestazioni che dicono chi e' entrato.
                aperti = [p for p in i.get("aperti", []) if isinstance(p, str)] if almeno(m, 5) else []
                if aperti:
                    r.append("\t@aperti path " + " ".join(aperti))
                passano = ["\t\thandle @aperti {", f"\t\t\treverse_proxy 127.0.0.1:{porta}", "\t\t}"] if aperti else []
                # "route" tiene l'ordine scritto: prima si toglie quello che manda il browser, poi si chiede al login
                r += ["\troute {"] + [f"\t\trequest_header -{h}" for h in INTESTAZIONI_DA_TOGLIERE] + [
                    f"\t\treverse_proxy /outpost.goauthentik.io/* http://127.0.0.1:{porta_login}"] + passano + [
                    f"\t\tforward_auth http://127.0.0.1:{porta_login} {{",
                    "\t\t\turi /outpost.goauthentik.io/auth/caddy",
                    "\t\t\tcopy_headers " + " ".join(INTESTAZIONI_LOGIN),
                    "\t\t\ttrusted_proxies private_ranges",
                    "\t\t}",
                    f"\t\treverse_proxy 127.0.0.1:{porta}",
                    "\t}"]
            elif "accesso_protetto" in m.get("servizi", {}) and i["accesso"] == "pubblico" and marchio(imp):
                # La pagina del login pubblica anche i file del marchio, dalla cartella dello stack: solo figure,
                # senza elenco della cartella, e aperte da sole non possono eseguire niente. (12/12/2026) Anche i
                # caratteri (.woff2), che il foglio di stile del login prende da qui: stesso indirizzo, niente da fuori.
                r += [f"\thandle_path {PERCORSO_MARCA}/* {{",
                      f"\t\troot * {MARCA_NELL_INGRESSO}",
                      "\t\t@altro not path *.svg *.png *.woff2",
                      "\t\trespond @altro 404",
                      "\t\t@carattere path *.woff2",
                      "\t\theader @carattere Content-Type font/woff2",
                      '\t\theader Cache-Control "public, max-age=3600"',
                      "\t\theader X-Content-Type-Options nosniff",
                      "\t\theader Content-Security-Policy \"default-src 'none'; style-src 'unsafe-inline'; sandbox\"",
                      "\t\tfile_server",
                      "\t}",
                      "\thandle {",
                      f"\t\treverse_proxy 127.0.0.1:{porta}",
                      "\t}"]
            else:
                r += percorsi_di_altri(s, imp, m, i, porta, solo)
                r.append(f"\treverse_proxy 127.0.0.1:{porta}")
            r += ["}", ""]
            # rinominata: il nome di fabbrica resta e porta al nome scelto, con il resto dell'indirizzo (segnalibri,
            # collegamenti nelle email gia' mandate). 308: chi mandava dati li rimanda uguali al nome nuovo.
            if nome != di_fabbrica and libero(di_fabbrica, m["nome"]):
                r += [f"# {m['nome']}: il nome di fabbrica di questa pagina, che porta a quello scelto",
                      f"{di_fabbrica} {{", f"\tredir https://{nome}{{uri}} 308", "}", ""]
    for p in pagine_elencate(s, imp, solo):
        if not porta_login:
            note.append(f"{p['ospite']} ({p['nome']}): chiede il login ma nessun modulo acceso lo offre, non lo pubblico")
            continue
        if not libero(p["ospite"], p["nome"]):
            continue
        r += [f"# {p['nome']} (dall'elenco del modulo)", f"{p['ospite']} {{", "\troute {"] + [
            f"\t\trequest_header -{h}" for h in INTESTAZIONI_DA_TOGLIERE] + [
            f"\t\treverse_proxy /outpost.goauthentik.io/* http://127.0.0.1:{porta_login}",
            f"\t\tforward_auth http://127.0.0.1:{porta_login} {{",
            "\t\t\turi /outpost.goauthentik.io/auth/caddy",
            "\t\t\tcopy_headers X-Authentik-Username",
            "\t\t\ttrusted_proxies private_ranges",
            "\t\t}",
            # verso l'apparato: niente cookie della sessione (valgono per tutto il dominio) e niente credenziali
            f"\t\treverse_proxy https://127.0.0.1:{p['porta']} {{",
            "\t\t\theader_up -Cookie",
            "\t\t\theader_up -Authorization",
            "\t\t\ttransport http {",
            "\t\t\t\ttls_insecure_skip_verify",
            "\t\t\t\tdial_timeout 5s",
            "\t\t\t}",
            "\t\t}",
            "\t}",
            "\thandle_errors {",
            "\t\t@giu expression `{err.status_code} in [502, 503, 504]`",
            '\t\theader @giu Content-Type "text/plain; charset=utf-8"',
            f'\t\trespond @giu "{p["ospite"]} non risponde adesso: l\'apparato e\' spento, senza internet o il suo '
            'collegamento si sta rifacendo. Riprova tra un minuto." 502',
            "\t}",
            "}", ""]
    if prova and libero(prova, "nome in prova"):
        r += ["# Un nome nuovo in prova (\"Cambia il nome di una pagina\"): risponde solo questa riga, per vedere che il nome",
              "# arriva a questo server e che il suo certificato c'e'. Alla fine della prova sparisce.",
              f"{prova} {{", f'\trespond "{RIGA_DELLA_PROVA}" 200', "}", ""]
    return "\n".join(r), note


# --------------------------------------------------------------------------
# Il login davanti alle pagine: quello che il modulo del login (Authentik) deve sapere
# --------------------------------------------------------------------------
# L'ingresso chiede al login se chi arriva e' entrato; il login deve sapere di quali pagine si tratta e chi
# le puo' aprire. Il motore lo scrive in un file che Authentik legge da solo (un "blueprint"), dalle stesse
# schede da cui nasce il file dell'ingresso: cosi' i due non possono dire cose diverse.
CARTELLA_LOGIN, FILE_LOGIN = "login", "takit-pagine-protette.yaml"
# Il collegamento "Hai bisogno di un account? Registrati." nella pagina del login sta in un file suo: se Authentik
# non riuscisse ad applicarlo, le pagine protette (l'altro file) restano com'erano.
FILE_REGISTRAZIONE, FLUSSO_REGISTRAZIONE = "takit-registrazione.yaml", "takit-registrazione"
# "Password dimenticata?" nella pagina del login (5/12/2026): c'e' solo se la posta dello stack e' impostata, perche'
# il login manda il collegamento per scegliere una password nuova con quella. Anche questo in un file suo.
FILE_RECUPERO, FLUSSO_RECUPERO = "takit-recupero.yaml", "takit-recupero"
# il modello dell'email, in italiano: sta nella cartella "email" del modulo del login, che Authentik vede in
# /templates/takit (vedi moduli/identita/servizi/compose.yaml)
MODELLO_RECUPERO = "takit/recupero-password.html"
GRUPPO_AMMINISTRATORI = "authentik Admins"
# Il codice dal telefono per chi amministra (secondo fattore, 7/12/2026) e il limite alle password sbagliate: due
# file suoi, per la stessa ragione degli altri. Vedi blueprint_del_codice e blueprint_dei_tentativi.
FILE_CODICE, PASSO_CODICE, REGOLA_CODICE = "takit-codice.yaml", "takit-codice", "takit-codice-chi-amministra"
FILE_TENTATIVI, PASSO_TENTATIVI = "takit-tentativi.yaml", "takit-troppi-tentativi"
# password sbagliate per lo stesso nome, prima che il login si fermi. Non puo' essere di piu': il conto di Authentik
# non scende sotto -5 (impostazioni di sistema, "reputation lower limit", di fabbrica -5; visto nel laboratorio
# automatico il 7/12/2026: con una soglia di -10 il login non si fermava mai)
TENTATIVI_SBAGLIATI = 5
MINUTI_DI_FERMO = 30           # quanto vale il conto (AUTHENTIK_REPUTATION__EXPIRY, nel file dei servizi del login)
# Il marchio (logo, iconcina, sfondo, icone delle applicazioni, colori): i file stanno nella cartella "marca" dello
# stack. L'ingresso li pubblica cosi' come sono sotto l'indirizzo del login, e un terzo file per Authentik gli dice
# di usarli (alfa.46). Authentik prende un indirizzo https cosi' com'e' (letto sul sorgente 2026.8.6:
# admin/files/backends/passthrough.py e validation.py), quindi non serve passare dal suo deposito dei file.
CARTELLA_MARCA, FILE_MARCA = "marca", "takit-marca.yaml"
PERCORSO_MARCA, MARCA_NELL_INGRESSO = "/takit-marca", "/srv/takit-marca"
FILE_DEL_MARCHIO = ("logo-dark.svg", "logo-light.svg", "favicon.png", "sfondo-accesso.svg", "authentik-custom.css")
NOME_DEL_MARCHIO = "takit"
# quale figura per la pagina di quale modulo, nella pagina iniziale del login (file in marca/icone/<nome>.svg)
ICONE_DELLE_PAGINE = {"sistema": "console", "portale": "tak-portal", "flussi": "node-red", "rete-radio": "rete-meshtastic",
                      "revisione": "revisione", "aprs": "aprs"}
RE_NOME_ICONA = re.compile(r"^[a-z0-9][a-z0-9-]{0,40}$")
CSS_MARCA_MAX = 20000
# La pagina della console: nel login conserva la sigla e il nome di quando il suo modulo si chiamava "console"
# (fino al 19/11/2026). Su un server gia' installato resta cosi' la stessa applicazione: con una sigla nuova
# Authentik ne creerebbe una seconda per lo stesso indirizzo. E per chi guarda l'elenco delle applicazioni nel
# login, quella pagina e' la console, non una sua sezione.
PAGINE_DI_PRIMA = {("sistema", "admin"): ("takit-console-admin", "Console takit")}


# quello che risponde un nome nuovo in prova (vedi caddyfile)
RIGA_DELLA_PROVA = "takit: nome nuovo in prova"


def _pagine_dei_moduli(s, imp: Impianto, quali) -> List[dict]:
    pagine = []
    for mid in ordine_di_accensione(s, imp):
        m = s.moduli[mid]
        if not quali(mid):
            continue
        for i in m["indirizzi"]:
            if (i["tipo"] == "sottodominio" and almeno(m, 3) and i.get("porta_locale")
                    and i["accesso"] in ("login", "login-amministratori")):
                sigla, nome = PAGINE_DI_PRIMA.get((mid, i["valore"]), (f"takit-{mid}-{i['valore']}", m["nome"]))
                # la sigla resta quella del nome di fabbrica: rinominata, nel login e' la stessa applicazione
                pagine.append({"sigla": sigla, "nome": nome, "modulo": mid,
                               "indirizzo": f"https://{nome_della_pagina(imp, mid, i['valore'])}.{imp.dominio}",
                               "solo_amministratori": i["accesso"] == "login-amministratori"})
    return pagine


def pagine_protette(s, imp: Impianto, solo=None) -> List[dict]:
    """Le pagine che l'ingresso pubblica dietro al login, una per sottodominio, comprese quelle degli elenchi."""
    return _pagine_dei_moduli(s, imp, lambda mid: solo is None or mid in solo) + pagine_elencate(s, imp, solo)


def pagine_tolte(s, imp: Impianto, solo=None) -> List[dict]:
    """Le pagine dei moduli aggiuntivi che su questo server non sono installati: se nel login ci sono ancora
    (il modulo e' stato disinstallato) vanno tolte, altrimenti l'applicazione resterebbe li' a puntare al vuoto."""
    if solo is None:
        return []
    in_piu = set(moduli_aggiuntivi(s, imp))
    return _pagine_dei_moduli(s, imp, lambda mid: mid in in_piu and mid not in solo)


def pagina_di_registrazione(s, imp: Impianto, solo=None) -> Optional[dict]:
    """La pagina, di un modulo installato, dove chi non ha un account lo chiede (voce "registrazione" di un
    indirizzo, formato 16): {"nome": del modulo, "indirizzo": intero}. None se nessun modulo installato ne ha una."""
    for mid in ordine_di_accensione(s, imp):
        m = s.moduli[mid]
        if (solo is not None and mid not in solo) or not almeno(m, 16):
            continue
        for i in m["indirizzi"]:
            if i["tipo"] == "sottodominio" and i.get("porta_locale") and i["accesso"] == "login" and i.get("registrazione"):
                return {"nome": m["nome"],
                        "indirizzo": f"https://{nome_della_pagina(imp, mid, i['valore'])}.{imp.dominio}{i['registrazione']}"}
    return None


def blueprint_della_registrazione(pagina: Optional[dict]) -> str:
    """Il file che mette (o toglie) nella pagina del login il collegamento per chi non ha un account.

    Authentik mostra "Hai bisogno di un account? Registrati." sotto il campo del nome quando il suo passo di
    identificazione ha un flusso di iscrizione (`enrollment_flow`; letto sul sorgente 2026.8.3:
    stages/identification/stage.py e IdentificationStage.ts). Qui il flusso ha un passo solo, un rimando
    (`authentik_stages_redirect`, modo `static`) alla pagina del modulo che raccoglie le richieste: gli utenti
    non nascono nel login, nascono li'. Senza una pagina cosi' il flusso si toglie, e con lui il collegamento
    (il campo torna vuoto da solo: `on_delete=SET_DEFAULT`)."""
    testo = json.dumps
    r = ["# Scritto dal motore di takit-stack leggendo le schede dei moduli. Non modificare a mano:",
         "# alla prossima preparazione viene riscritto. Authentik lo legge e lo applica da solo.",
         "version: 1",
         "metadata:",
         "  name: takit - richiesta di un account dalla pagina del login",
         "  labels:",
         '    blueprints.goauthentik.io/description: "Il collegamento per chi non ha un account. Lo scrive il motore."',
         "entries:"]
    if not pagina:
        return "\n".join(r + [
            "  # nessun modulo installato raccoglie le richieste di un account: nel login il collegamento non c'e'",
            "  - model: authentik_flows.flow",
            "    state: absent",
            "    identifiers:",
            f"      slug: {FLUSSO_REGISTRAZIONE}",
            "  - model: authentik_stages_redirect.redirectstage",
            "    state: absent",
            "    identifiers:",
            f"      name: {FLUSSO_REGISTRAZIONE}-rimando"]) + "\n"
    return "\n".join(r + [
        "  # prima serve il flusso di accesso che Authentik crea da solo: e' il suo passo che riceve il collegamento",
        "  - model: authentik_blueprints.metaapplyblueprint",
        "    attrs:",
        "      identifiers:",
        "        path: default/flow-default-authentication-flow.yaml",
        "      required: false",
        f"  # chi non ha un account lo chiede a {pagina['nome']}",
        "  - model: authentik_flows.flow",
        "    id: registrazione",
        "    identifiers:",
        f"      slug: {FLUSSO_REGISTRAZIONE}",
        "    attrs:",
        '      name: "Richiesta di un account"',
        '      title: "Richiesta di un account"',
        "      designation: enrollment",
        "      authentication: none",
        "  - model: authentik_stages_redirect.redirectstage",
        "    id: rimando",
        "    identifiers:",
        f"      name: {FLUSSO_REGISTRAZIONE}-rimando",
        "    attrs:",
        "      mode: static",
        f"      target_static: {testo(pagina['indirizzo'])}",
        "      keep_context: false",
        "  - model: authentik_flows.flowstagebinding",
        "    identifiers:",
        "      target: !KeyOf registrazione",
        "      stage: !KeyOf rimando",
        "      order: 10",
        "  # Su un oggetto che c'e' gia' Authentik cambia solo le voci scritte qui. \"user_fields\" va scritto lo stesso:",
        "  # il controllo di Authentik su questo passo (stages/identification/api.py, validate) guarda solo le voci",
        "  # ricevute e, senza campi e senza sorgenti, rifiuta tutto il file (errore della alfa.43). I valori sono",
        "  # quelli che il file predefinito di Authentik da' a questo stesso passo.",
        "  - model: authentik_stages_identification.identificationstage",
        "    identifiers:",
        "      name: default-authentication-identification",
        "    attrs:",
        "      user_fields:",
        "        - email",
        "        - username",
        "      enrollment_flow: !KeyOf registrazione"]) + "\n"


def blueprint_del_recupero(attivo: bool) -> str:
    """Il file che mette (o toglie) nella pagina del login "Password dimenticata?".

    (5/12/2026: in infra-TAK c'e' l'opzione che passa la posta ad Authentik "so recovery emails ... use the same
    relay") Il flusso e' quello d'esempio di Authentik (blueprints/example/flows-recovery-email-verification.yaml,
    uguale nella 2026.8.7 e nella 2026.11.0), con quattro differenze volute:
      1. activate_user_on_success: false. Nell'esempio e' true: chi riceve l'email ed e' stato disattivato (TAK Portal
         disattiva un utente con is_active=false) si riattiverebbe da solo, cliccando il collegamento. Letto sul
         sorgente 2026.11.0: l'identificazione trova anche gli utenti disattivati (stages/identification/stage.py,
         get_user) e nessun passo del flusso lo controlla. Cosi' un utente disattivato puo' al massimo cambiare la
         password di un account che resta spento.
      2. finisce con l'uscita, non con l'ingresso: si entra poi con la password nuova. Un ingresso alla fine riprende
         la pagina da cui si era partiti, e arrivando dal collegamento dell'email (che il fornitore fa passare dal suo
         contatore dei clic) il browser non manda il biscotto dell'avamposto: risposta 400. Lo documenta infra-TAK,
         che lo ha visto sui suoi server con Brevo (agosto 2026).
      3. la password nuova segue le stesse regole che TAK Portal usa di partenza: almeno 12 caratteri, una maiuscola,
         una minuscola, un numero, un simbolo.
      4. testi e email in italiano (il modello dell'email sta in moduli/identita/servizi/email).
    L'identificazione "finge che l'utente esista" (pretend_user_exists, il valore di Authentik): a chi scrive un nome
    che non c'e' risponde come agli altri, e non parte nessuna email. Authentik limita le email a 5 ogni 5 minuti per
    utente. Senza posta il flusso si toglie, e con lui il collegamento (il campo torna vuoto da solo:
    on_delete=SET_DEFAULT, come per la registrazione)."""
    testa = ["# Scritto dal motore di takit-stack. Non modificare a mano: alla prossima preparazione viene riscritto.",
             "# Authentik lo legge e lo applica da solo.",
             "version: 1",
             "metadata:",
             "  name: takit - password dimenticata",
             "  labels:",
             '    blueprints.goauthentik.io/description: "Password dimenticata? nella pagina del login. Lo scrive il motore."',
             "entries:"]
    passi = [("authentik_stages_identification.identificationstage", "identificazione"),
             ("authentik_stages_email.emailstage", "email"),
             ("authentik_stages_prompt.promptstage", "nuova-password"),
             ("authentik_stages_user_write.userwritestage", "scrivi"),
             ("authentik_stages_user_logout.userlogoutstage", "esci")]
    if not attivo:
        r = testa + ["  # la posta dello stack non e' impostata: il login non potrebbe mandare l'email, quindi il collegamento",
                     "  # non c'e'. Prima il flusso (con lui vanno via i suoi legami), poi i suoi pezzi.",
                     "  - model: authentik_flows.flow",
                     "    state: absent",
                     "    identifiers:",
                     f"      slug: {FLUSSO_RECUPERO}"]
        for modello, nome in passi:
            r += [f"  - model: {modello}", "    state: absent", "    identifiers:", f"      name: {FLUSSO_RECUPERO}-{nome}"]
        for modello, nome in (("authentik_stages_prompt.prompt", "password"), ("authentik_stages_prompt.prompt", "ripeti"),
                              ("authentik_policies_password.passwordpolicy", "regole"),
                              ("authentik_policies_expression.expressionpolicy", "gia-identificato")):
            r += [f"  - model: {modello}", "    state: absent", "    identifiers:", f"      name: {FLUSSO_RECUPERO}-{nome}"]
        return "\n".join(r) + "\n"

    def legame(passo: str, ordine: int, rivaluta: bool, ident: str = "") -> List[str]:
        return ["  - model: authentik_flows.flowstagebinding"] + ([f"    id: {ident}"] if ident else []) + [
            "    identifiers:",
            "      target: !KeyOf recupero",
            f"      stage: !KeyOf {passo}",
            f"      order: {ordine}",
            "    attrs:",
            "      evaluate_on_plan: true",
            f"      re_evaluate_policies: {'true' if rivaluta else 'false'}",
            "      policy_engine_mode: any",
            "      invalid_response_action: retry"]
    r = testa + [
        "  # prima serve il flusso di accesso che Authentik crea da solo: e' il suo passo che riceve il collegamento",
        "  - model: authentik_blueprints.metaapplyblueprint",
        "    attrs:",
        "      identifiers:",
        "        path: default/flow-default-authentication-flow.yaml",
        "      required: false",
        "  - model: authentik_flows.flow",
        "    id: recupero",
        "    identifiers:",
        f"      slug: {FLUSSO_RECUPERO}",
        "    attrs:",
        '      name: "Password dimenticata"',
        '      title: "Scegli una nuova password"',
        "      designation: recovery",
        "      authentication: require_unauthenticated",
        "  # chi sei: il nome utente o l'indirizzo email, scritti come si vuole (maiuscole o no)",
        "  - model: authentik_stages_identification.identificationstage",
        "    id: identificazione",
        "    identifiers:",
        f"      name: {FLUSSO_RECUPERO}-identificazione",
        "    attrs:",
        "      user_fields:",
        "        - email",
        "        - username",
        "      case_insensitive_matching: true",
        "      pretend_user_exists: true",
        "      show_matched_user: false",
        "  # l'email con il collegamento: con le impostazioni della posta dello stack (quelle \"globali\" di Authentik)",
        "  - model: authentik_stages_email.emailstage",
        "    id: email",
        "    identifiers:",
        f"      name: {FLUSSO_RECUPERO}-email",
        "    attrs:",
        "      use_global_settings: true",
        '      subject: "Scegli una nuova password"',
        f"      template: {MODELLO_RECUPERO}",
        "      token_expiry: minutes=30",
        "      activate_user_on_success: false",
        "      recovery_max_attempts: 5",
        "      recovery_cache_timeout: minutes=5",
        "  - model: authentik_stages_prompt.prompt",
        "    id: campo-password",
        "    identifiers:",
        f"      name: {FLUSSO_RECUPERO}-password",
        "    attrs:",
        "      field_key: password",
        '      label: "Nuova password"',
        "      type: password",
        "      required: true",
        '      placeholder: "Nuova password"',
        "      placeholder_expression: false",
        "      order: 0",
        "  - model: authentik_stages_prompt.prompt",
        "    id: campo-ripeti",
        "    identifiers:",
        f"      name: {FLUSSO_RECUPERO}-ripeti",
        "    attrs:",
        "      field_key: password_repeat",
        '      label: "Ripeti la password"',
        "      type: password",
        "      required: true",
        '      placeholder: "Ripeti la password"',
        "      placeholder_expression: false",
        "      order: 1",
        "  - model: authentik_policies_password.passwordpolicy",
        "    id: regole",
        "    identifiers:",
        f"      name: {FLUSSO_RECUPERO}-regole",
        "    attrs:",
        "      password_field: password",
        "      check_static_rules: true",
        "      length_min: 12",
        "      amount_uppercase: 1",
        "      amount_lowercase: 1",
        "      amount_digits: 1",
        "      amount_symbols: 1",
        '      error_message: "Almeno 12 caratteri, con una lettera maiuscola, una minuscola, un numero e un simbolo."',
        "  - model: authentik_stages_prompt.promptstage",
        "    id: nuova-password",
        "    identifiers:",
        f"      name: {FLUSSO_RECUPERO}-nuova-password",
        "    attrs:",
        "      fields:",
        "        - !KeyOf campo-password",
        "        - !KeyOf campo-ripeti",
        "      validation_policies:",
        "        - !KeyOf regole",
        "  - model: authentik_stages_user_write.userwritestage",
        "    id: scrivi",
        "    identifiers:",
        f"      name: {FLUSSO_RECUPERO}-scrivi",
        "    attrs:",
        "      user_creation_mode: never_create",
        "  - model: authentik_stages_user_logout.userlogoutstage",
        "    id: esci",
        "    identifiers:",
        f"      name: {FLUSSO_RECUPERO}-esci",
        "  # Dall'esempio di Authentik, tale e quale. In pratica lascia passare sempre: tornando dal collegamento dell'email",
        "  # il giro riprende dal punto in cui era, dopo l'identificazione.",
        "  - model: authentik_policies_expression.expressionpolicy",
        "    id: gia-identificato",
        "    identifiers:",
        f"      name: {FLUSSO_RECUPERO}-gia-identificato",
        "    attrs:",
        "      expression: |",
        "        return bool(request.context.get('is_restored', True))"]
    r += legame("identificazione", 10, True, "legame-identificazione")
    r += legame("email", 20, True)
    r += legame("nuova-password", 30, False)
    r += legame("scrivi", 40, False)
    r += legame("esci", 100, False)
    r += ["  - model: authentik_policies.policybinding",
          "    identifiers:",
          "      policy: !KeyOf gia-identificato",
          "      target: !KeyOf legame-identificazione",
          "      order: 0",
          "    attrs:",
          "      negate: false",
          "      enabled: true",
          "      timeout: 30",
          "  # Il collegamento nella pagina del login. \"user_fields\" si riscrive per il motivo detto nel file della",
          "  # registrazione (il controllo di Authentik guarda solo le voci ricevute); i valori sono gli stessi.",
          "  - model: authentik_stages_identification.identificationstage",
          "    identifiers:",
          "      name: default-authentication-identification",
          "    attrs:",
          "      user_fields:",
          "        - email",
          "        - username",
          "      recovery_flow: !KeyOf recupero"]
    return "\n".join(r) + "\n"


def blueprint_del_codice(acceso: bool) -> str:
    """Il file che chiede a chi amministra il codice dal telefono, oltre alla password (secondo fattore).

    (7/12/2026, scegliendo che cosa prendere da infra-TAK: "Si', per chi amministra"; infra-TAK lo ha nella
    sua impostazione "Hardened") Letto sul sorgente di Authentik 2026.8.7 e 2026.11.0, uguali in questo:
      - il flusso di accesso di fabbrica ha gia' un passo del secondo fattore (default-authentication-mfa-validation,
        ordine 30): chiede il codice a chi ne ha configurato uno, e salta chi non ce l'ha. Resta com'e', per tutti;
      - qui si aggiunge, all'ordine 31, un passo che a chi amministra (gruppo "authentik Admins") e non ha ancora un
        secondo fattore lo fa configurare (not_configured_action: configure), con il passo di fabbrica del codice a
        tempo (default-authenticator-totp-setup: un'app sul telefono, sei cifre). Una regola scritta decide quando:
        ak_is_group_member e ak_user_has_authenticator, funzioni di Authentik (lib/expression/evaluator.py);
      - la regola si valuta quando il passo arriva (evaluate_on_plan falso, re_evaluate_policies vero): solo allora si
        sa chi sta entrando. Un passo aggiunto per tutti avrebbe chiesto il codice due volte a chi ce l'ha (il passo di
        fabbrica non salta il secondo: il "ricordati di me" del secondo fattore vale per un passo solo).
    Non tocca: gli utenti che non amministrano (portale, Registrati), l'elenco del TAK Server (ha un flusso suo,
    takit-elenco), "Password dimenticata?" (finisce con l'uscita: poi si entra da qui, con il codice).
    Spento (pulsante "Disattiva il codice per gli amministratori", per un guasto): si toglie il passo, e con lui il suo
    legame. Il passo di fabbrica resta: chi ha gia' un codice lo da' comunque, finche' non gli si toglie
    ("Rimuovi il codice di un utente")."""
    testa = ["# Scritto dal motore di takit-stack. Non modificare a mano: alla prossima preparazione viene riscritto.",
             "# Authentik lo legge e lo applica da solo.",
             "version: 1",
             "metadata:",
             "  name: takit - codice per chi amministra",
             "  labels:",
             '    blueprints.goauthentik.io/description: "Il secondo fattore per chi amministra. Lo scrive il motore."',
             "entries:"]
    if not acceso:
        return "\n".join(testa + [
            "  # spento dalla console: via il passo (con lui va via il suo legame al flusso) e la sua regola",
            "  - model: authentik_stages_authenticator_validate.authenticatorvalidatestage",
            "    state: absent",
            "    identifiers:",
            f"      name: {PASSO_CODICE}",
            "  - model: authentik_policies_expression.expressionpolicy",
            "    state: absent",
            "    identifiers:",
            f"      name: {REGOLA_CODICE}"]) + "\n"
    testo = json.dumps
    return "\n".join(testa + [
        "  # prima i pezzi di fabbrica: il flusso di accesso e il passo che fa configurare il codice a tempo",
        "  - model: authentik_blueprints.metaapplyblueprint",
        "    attrs:",
        "      identifiers:",
        "        path: default/flow-default-authentication-flow.yaml",
        "      required: false",
        "  - model: authentik_blueprints.metaapplyblueprint",
        "    attrs:",
        "      identifiers:",
        "        path: default/flow-default-authenticator-totp-setup.yaml",
        "      required: false",
        "  - model: authentik_policies_expression.expressionpolicy",
        "    id: regola",
        "    identifiers:",
        f"      name: {REGOLA_CODICE}",
        "    attrs:",
        "      expression: |",
        "        # chi amministra e non ha ancora un secondo fattore: questo passo glielo fa configurare",
        f"        return ak_is_group_member(request.user, name={testo(GRUPPO_AMMINISTRATORI)}) and "
        "not ak_user_has_authenticator(request.user)",
        "  - model: authentik_stages_authenticator_validate.authenticatorvalidatestage",
        "    id: passo",
        "    identifiers:",
        f"      name: {PASSO_CODICE}",
        "    attrs:",
        "      not_configured_action: configure",
        "      configuration_stages:",
        "        - !Find [authentik_stages_authenticator_totp.authenticatortotpstage, [name, default-authenticator-totp-setup]]",
        "  - model: authentik_flows.flowstagebinding",
        "    id: legame",
        "    identifiers:",
        "      target: !Find [authentik_flows.flow, [slug, default-authentication-flow]]",
        "      stage: !KeyOf passo",
        "      order: 31",
        "    attrs:",
        "      evaluate_on_plan: false",
        "      re_evaluate_policies: true",
        "      policy_engine_mode: any",
        "      invalid_response_action: retry",
        "  - model: authentik_policies.policybinding",
        "    identifiers:",
        "      order: 0",
        "      target: !KeyOf legame",
        "      policy: !KeyOf regola",
        "    attrs:",
        "      enabled: true",
        "      timeout: 30"]) + "\n"


def blueprint_dei_tentativi() -> str:
    """Il file che ferma il login dopo troppe password sbagliate per lo stesso nome (7/12/2026, preso da infra-TAK
    come idea: li' lo fa fail2ban, per indirizzo).

    Con il "conto" che Authentik tiene gia' (policies/reputation, uguale nella 2026.8.7 e nella 2026.11.0): ogni
    password sbagliata toglie un punto al nome usato (e all'indirizzo), fino a -5 e non oltre (impostazioni di sistema);
    la regola "passa" quando il conto e' sceso fino alla soglia, e allora un passo di rifiuto, prima della password, dice
    di riprovare piu' tardi. Il conto vale MINUTI_DI_FERMO minuti dal primo errore, non dall'ultimo (AUTHENTIK_REPUTATION__EXPIRY; di fabbrica e' un giorno).
    Scelte, e perche':
      - per nome e non per indirizzo: con il relay (modulo Collegamento) chi entra arriva tutto dallo stesso
        indirizzo (il ritorno e' mascherato, moduli/collegamento/relay/relay.sh). Un conto per indirizzo fermerebbe
        tutti per gli errori di uno;
      - non per chi amministra: lo protegge il codice dal telefono, e cosi' nessuno lo puo' chiudere fuori sbagliando
        apposta la password con il suo nome. Il blocco ha due regole che devono passare tutte e due: il conto, e "non
        e' nel gruppo di chi amministra";
      - solo nel flusso delle pagine: l'elenco del TAK Server ha un flusso suo, e i telefoni entrano con il loro
        certificato."""
    testo = json.dumps
    return "\n".join([
        "# Scritto dal motore di takit-stack. Non modificare a mano: alla prossima preparazione viene riscritto.",
        "# Authentik lo legge e lo applica da solo.",
        "version: 1",
        "metadata:",
        "  name: takit - troppe password sbagliate",
        "  labels:",
        '    blueprints.goauthentik.io/description: "Ferma il login dopo troppe password sbagliate. Lo scrive il motore."',
        "entries:",
        "  - model: authentik_blueprints.metaapplyblueprint",
        "    attrs:",
        "      identifiers:",
        "        path: default/flow-default-authentication-flow.yaml",
        "      required: false",
        "  - model: authentik_policies_reputation.reputationpolicy",
        "    id: conto",
        "    identifiers:",
        f"      name: {PASSO_TENTATIVI}",
        "    attrs:",
        "      check_ip: false",
        "      check_username: true",
        f"      threshold: -{TENTATIVI_SBAGLIATI}",
        "  - model: authentik_stages_deny.denystage",
        "    id: fermo",
        "    identifiers:",
        f"      name: {PASSO_TENTATIVI}",
        "    attrs:",
        # "al massimo": il conto vale MINUTI_DI_FERMO minuti dal primo errore, non dall'ultimo (9/12/2026)
        "      deny_message: " + testo("Troppe password sbagliate per questo nome utente. Riprova tra poco: il blocco dura "
                                       f"al massimo {MINUTI_DI_FERMO} minuti."),
        "  - model: authentik_flows.flowstagebinding",
        "    id: legame",
        "    identifiers:",
        "      target: !Find [authentik_flows.flow, [slug, default-authentication-flow]]",
        "      stage: !KeyOf fermo",
        "      order: 15",
        "    attrs:",
        "      evaluate_on_plan: false",
        "      re_evaluate_policies: true",
        "      policy_engine_mode: all",
        "  - model: authentik_policies.policybinding",
        "    identifiers:",
        "      order: 0",
        "      target: !KeyOf legame",
        "      policy: !KeyOf conto",
        "    attrs:",
        "      enabled: true",
        "      timeout: 30",
        "  - model: authentik_policies.policybinding",
        "    identifiers:",
        "      order: 1",
        "      target: !KeyOf legame",
        f"      group: !Find [authentik_core.group, [name, {testo(GRUPPO_AMMINISTRATORI)}]]",
        "    attrs:",
        "      negate: true",
        "      enabled: true"]) + "\n"


def marchio(imp: Impianto) -> Optional[dict]:
    """I file del marchio che lo stack ha con se': {"cartella", "css", "icone": {nome: file}}. None se la cartella
    "marca" non c'e' o le manca un pezzo: allora ingresso e login restano come li fa Authentik."""
    cartella = os.path.join(imp.radice, CARTELLA_MARCA)
    if not all(os.path.isfile(os.path.join(cartella, x)) for x in FILE_DEL_MARCHIO):
        return None
    try:
        with open(os.path.join(cartella, "authentik-custom.css"), encoding="utf-8") as f:
            css = f.read(CSS_MARCA_MAX + 1)
    except (OSError, ValueError):
        return None
    if len(css) > CSS_MARCA_MAX:
        return None
    icone = {}
    try:
        for x in sorted(os.listdir(os.path.join(cartella, "icone"))):
            if x.endswith(".svg") and RE_NOME_ICONA.match(x[:-4]):
                icone[x[:-4]] = x
    except OSError:
        pass
    return {"cartella": cartella, "css": css, "icone": icone}


def blueprint_del_marchio(login: str, pagine: List[dict], m: dict) -> str:
    """Il file che da' alla pagina del login nome, logo, iconcina, sfondo e colori dello stack, e alle applicazioni
    della pagina iniziale la loro figura.

    Letto sul sorgente di Authentik 2026.8.6. Il marchio di fabbrica ("brand") ha dominio "authentik-default" e nasce
    dal file default/default-brand.yaml; su un oggetto che c'e' gia' l'importatore cambia solo le voci scritte
    (blueprints/v1/importer.py: partial=True), e l'unico controllo del marchio (brands/api.py, validate) guarda la voce
    "default", che qui non si scrive. Logo, iconcina, sfondo e figura di un'applicazione sono un "FileField": un
    indirizzo che comincia con https:// passa cosi' com'e', e "%(theme)s" diventa "light" o "dark". Il tema di
    partenza e' quello scuro (attributi del marchio: settings.theme.base); ogni utente puo' avere il suo.
    Le voci hanno una condizione: se il marchio o un'applicazione non ci sono, la voce si salta invece di crearli
    a meta'. Sta in un file suo: se Authentik non lo applicasse, le pagine protette restano com'erano."""
    testo = json.dumps
    base = login + PERCORSO_MARCA
    r = ["# Scritto dal motore di takit-stack dalla cartella \"marca\". Non modificare a mano:",
         "# alla prossima preparazione viene riscritto. Authentik lo legge e lo applica da solo.",
         "version: 1",
         "metadata:",
         "  name: takit - marchio e colori del login",
         "  labels:",
         '    blueprints.goauthentik.io/description: "Logo, colori e icone dello stack takit. Lo scrive il motore."',
         "entries:",
         "  # prima serve il marchio che Authentik crea da solo",
         "  - model: authentik_blueprints.metaapplyblueprint",
         "    attrs:",
         "      identifiers:",
         "        path: default/default-brand.yaml",
         "      required: false",
         "  - model: authentik_brands.brand",
         "    conditions:",
         "      - !Find [authentik_brands.brand, [domain, authentik-default]]",
         "    identifiers:",
         "      domain: authentik-default",
         "    attrs:",
         f"      branding_title: {testo(NOME_DEL_MARCHIO)}",
         f"      branding_logo: {testo(base + '/logo-%(theme)s.svg')}",
         f"      branding_favicon: {testo(base + '/favicon.png')}",
         f"      branding_default_flow_background: {testo(base + '/sfondo-accesso.svg')}",
         f"      branding_custom_css: {testo(m['css'])}",
         "      attributes:",
         "        settings:",
         "          theme:",
         "            base: dark"]
    con_icona = [(p, m["icone"][ICONE_DELLE_PAGINE[p["modulo"]]]) for p in pagine
                 if not p.get("elencata") and ICONE_DELLE_PAGINE.get(p.get("modulo")) in m["icone"]]
    if con_icona:
        r += ["  # le applicazioni le crea l'altro file dello stack: prima quello, poi le figure",
              "  - model: authentik_blueprints.metaapplyblueprint",
              "    attrs:",
              "      identifiers:",
              f"        path: takit/{FILE_LOGIN}",
              "      required: false"]
    for p, figura in con_icona:
        r += [f"  # {p['nome']}",
              "  - model: authentik_core.application",
              "    conditions:",
              f"      - !Find [authentik_core.application, [slug, {testo(p['sigla'])}]]",
              "    identifiers:",
              f"      slug: {testo(p['sigla'])}",
              "    attrs:",
              f"      meta_icon: {testo(base + '/icone/' + figura)}"]
    return "\n".join(r) + "\n"


def scrivi_sul_posto(percorso: str, testo: str) -> None:
    """Scrive un file per Authentik solo se e' cambiato, e sul posto: Authentik tiene d'occhio la cartella e si
    accorge solo dei file creati o modificati, non di uno messo al posto di un altro."""
    try:
        with open(percorso, encoding="utf-8") as f:
            if f.read() == testo:
                return
    except OSError:
        pass
    with open(percorso, "w", encoding="utf-8") as f:
        f.write(testo)
    os.chmod(percorso, 0o644)


def indirizzo_del_login(s, imp: Impianto, solo=None) -> str:
    """L'indirizzo pubblico del modulo che fa il login, oppure "" se non e' acceso."""
    for mid in moduli_in_uso(s, imp):
        m = s.moduli[mid]
        if con_servizi(s, mid) and "accesso_protetto" in m["servizi"] and (solo is None or mid in solo):
            for i in m["indirizzi"]:
                if i["tipo"] == "sottodominio" and i["accesso"] == "pubblico":
                    return f"https://{i['valore']}.{imp.dominio}"
    return ""


def blueprint_del_login(pagine: List[dict], login: str, tolte: List[dict] = ()) -> str:
    """Il file che Authentik legge: per ogni pagina protetta un fornitore, un'applicazione e, se la pagina e'
    solo per gli amministratori, il legame con il loro gruppo; in fondo l'elenco per l'avamposto incorporato.

    I nomi dei modelli e dei campi sono quelli di Authentik 2026.8 (controllati sul suo sorgente)."""
    testo = json.dumps      # una stringa tra virgolette, valida anche in YAML
    r = ["# Scritto dal motore di takit-stack leggendo le schede dei moduli. Non modificare a mano:",
         "# alla prossima preparazione viene riscritto. Authentik lo legge e lo applica da solo.",
         "version: 1",
         "metadata:",
         "  name: takit - pagine protette dal login",
         "  labels:",
         '    blueprints.goauthentik.io/description: "Le pagine dello stack takit che passano dal login. Lo scrive il motore."',
         "entries:",
         "  # prima servono i flussi e il gruppo degli amministratori che Authentik crea da solo"]
    for dipendenza in ("default/flow-default-provider-authorization-implicit-consent.yaml",
                       "default/flow-default-provider-invalidation.yaml", "system/bootstrap.yaml"):
        r += ["  - model: authentik_blueprints.metaapplyblueprint", "    attrs:", "      identifiers:",
              f"        path: {dipendenza}", "      required: false"]
    for p in pagine:
        r += [f"  # {p['nome']}: {p['indirizzo']}",
              "  - model: authentik_providers_proxy.proxyprovider",
              f"    id: fornitore-{p['sigla']}",
              "    identifiers:",
              f"      name: {testo(p['sigla'])}",
              "    attrs:",
              "      mode: forward_single",
              f"      external_host: {testo(p['indirizzo'])}",
              "      authorization_flow: !Find [authentik_flows.flow, [slug, default-provider-authorization-implicit-consent]]",
              "      invalidation_flow: !Find [authentik_flows.flow, [slug, default-provider-invalidation-flow]]",
              "  - model: authentik_core.application",
              f"    id: applicazione-{p['sigla']}",
              "    identifiers:",
              f"      slug: {testo(p['sigla'])}",
              "    attrs:",
              f"      name: {testo(p['nome'])}",
              f"      provider: !KeyOf fornitore-{p['sigla']}",
              # le pagine degli elenchi (un gateway) si aprono dalla pagina del loro modulo: nella pagina iniziale no
              f"      meta_launch_url: {testo('blank://blank' if p.get('elencata') else p['indirizzo'] + '/')}",
              "      policy_engine_mode: any"]
        if p["solo_amministratori"]:
            r += ["  - model: authentik_policies.policybinding",
                  "    identifiers:",
                  "      order: 0",
                  f"      target: !KeyOf applicazione-{p['sigla']}",
                  f"      group: !Find [authentik_core.group, [name, {testo(GRUPPO_AMMINISTRATORI)}]]",
                  "    attrs:",
                  "      enabled: true"]
    presenti = {p["sigla"] for p in pagine}
    for p in tolte:
        if p["sigla"] in presenti:
            continue
        # "state: absent": se l'oggetto c'e' Authentik lo toglie, se non c'e' passa oltre (letto sul suo sorgente,
        # authentik/blueprints/v1/importer.py). Prima l'applicazione, poi il fornitore a cui e' legata.
        r += [f"  # {p['nome']} non c'e' piu' su questo server: se nel login c'e' ancora la sua pagina, si toglie",
              "  - model: authentik_core.application",
              "    state: absent",
              "    identifiers:",
              f"      slug: {testo(p['sigla'])}",
              "  - model: authentik_providers_proxy.proxyprovider",
              "    state: absent",
              "    identifiers:",
              f"      name: {testo(p['sigla'])}"]
    r += ["  # l'avamposto dentro Authentik, quello a cui l'ingresso fa la domanda: queste sono le sue pagine",
          "  - model: authentik_outposts.outpost",
          "    identifiers:",
          '      name: "authentik Embedded Outpost"',
          "    attrs:",
          "      type: proxy",
          "      providers:" + ("" if pagine else " []")]
    r += [f"        - !KeyOf fornitore-{p['sigla']}" for p in pagine]
    r += ["      config:", f"        authentik_host: {testo(login + '/')}"]
    return "\n".join(r) + "\n"


def scrivi_il_login(s, imp: Impianto, esce: str, solo=None) -> int:
    """Scrive il file per il login, se c'e' un login acceso. Restituisce quante pagine protegge."""
    login = indirizzo_del_login(s, imp, solo)
    cartella = os.path.join(esce, CARTELLA_LOGIN)
    os.makedirs(cartella, mode=0o755, exist_ok=True)
    os.chmod(cartella, 0o755)
    if not login:
        return 0
    pagine, percorso = pagine_protette(s, imp, solo), os.path.join(cartella, FILE_LOGIN)
    registrazione = os.path.join(cartella, FILE_REGISTRAZIONE)
    testo_registrazione = blueprint_della_registrazione(pagina_di_registrazione(s, imp, solo))
    try:
        with open(registrazione, encoding="utf-8") as f:
            uguale = f.read() == testo_registrazione
    except OSError:
        uguale = False
    if not uguale:              # scritto sul posto, come l'altro (vedi sotto)
        with open(registrazione, "w", encoding="utf-8") as f:
            f.write(testo_registrazione)
        os.chmod(registrazione, 0o644)
    # "Password dimenticata?": solo se il login puo' mandare l'email (5/12/2026)
    scrivi_sul_posto(os.path.join(cartella, FILE_RECUPERO), blueprint_del_recupero(bool(posta_per_i_moduli(imp))))
    # il codice dal telefono per chi amministra e il limite alle password sbagliate (7/12/2026)
    scrivi_sul_posto(os.path.join(cartella, FILE_CODICE), blueprint_del_codice(imp.secondo_fattore))
    scrivi_sul_posto(os.path.join(cartella, FILE_TENTATIVI), blueprint_dei_tentativi())
    # Le pagine di un elenco che non ci sono piu' (un gateway tolto, il modulo disinstallato) escono dal login. Restano
    # tra le "tolte" anche dopo (le ultime 50): se Authentik era fermo quando sono uscite, le toglie alla prima lettura
    # (una voce da togliere che non trova, Authentik la salta).
    registro = os.path.join(cartella, FILE_PAGINE_ELENCATE)
    prima = leggi_json(registro)
    prima = prima if isinstance(prima, dict) and prima.get("formato") == 1 else {}

    def sigle(voce: str) -> List[str]:
        v = prima.get(voce)
        return [x for x in (v if isinstance(v, list) else []) if isinstance(x, str) and RE_SIGLA_ELENCATA.match(x)]
    adesso = [p["sigla"] for p in pagine if p.get("elencata")]
    via = []
    for x in sigle("tolte") + sigle("pubblicate"):
        if x not in adesso and x not in via:
            via.append(x)
    via = via[-TOLTE_TENUTE:]
    tolte = pagine_tolte(s, imp, solo) + [{"sigla": x, "nome": x} for x in via]
    testo = blueprint_del_login(pagine, login, tolte)
    try:
        with open(percorso, encoding="utf-8") as f:
            uguale = f.read() == testo
    except OSError:
        uguale = False
    if not uguale:
        # Scritto sul posto, non sostituito: Authentik tiene d'occhio la cartella e si accorge solo dei file
        # creati o modificati. Un file messo al posto di un altro non lo vedrebbe fino al giro successivo.
        with open(percorso, "w", encoding="utf-8") as f:
            f.write(testo)
        os.chmod(percorso, 0o644)
    m = marchio(imp)
    if m:
        scrivi_sul_posto(os.path.join(cartella, FILE_MARCA), blueprint_del_marchio(login, pagine, m))
    nuovo = {"formato": 1, "pubblicate": adesso, "tolte": via}
    if nuovo != prima:
        scrivi(registro, json.dumps(nuovo, indent=1) + "\n", 0o644)
    return len(pagine)


def comando_compose(s, imp: Impianto, esce: str) -> Tuple[List[str], List[str], List[str]]:
    """Il comando Docker Compose di tutto il progetto. Restituisce (comando, moduli dentro, moduli senza servizi)."""
    # i moduli con servizi di sistema (formato 8) non stanno nel progetto di Docker: li accende systemd
    dentro = [m for m in ordine_di_accensione(s, imp) if con_servizi(s, m) and not di_sistema(s.moduli[m])]
    # i moduli scritti qui dentro (console) girano come servizi di sistema, non in Docker
    fuori = [m for m in ordine_di_accensione(s, imp) if not con_servizi(s, m) and s.moduli[m]["tipo"] == "servizio"
             and s.moduli[m]["origine"]["uso"] != "interno"]
    comando = [imp.docker, "compose", "--project-name", PROGETTO, "--project-directory", esce,
               "--env-file", imp.segreti, "--env-file", os.path.join(esce, "ambiente.env")]
    for mid in dentro:
        comando += ["-f", os.path.join(s.cartella_di[mid], s.moduli[mid]["servizi"]["file"])]
    return comando, dentro, fuori


def ambiente(imp: Impianto, esce: str, s=None) -> str:
    """Le cose non segrete che i file dei servizi possono usare, comprese le versioni dei moduli."""
    voci = {"TAKIT_DOMINIO": imp.dominio, "TAKIT_DATI": imp.dati, "TAKIT_RADICE": imp.radice, "TAKIT_MOTORE": esce}
    for mid in (moduli_in_uso(s, imp) if s is not None else []):
        if aggiornamenti.con_versione(s.moduli[mid]):
            voci[s.moduli[mid]["versione"]["variabile"]] = aggiornamenti.installata(imp, mid, s.moduli[mid])
    voci.update(voci_della_posta(imp))
    return "".join(f"{k}={v}\n" for k, v in voci.items())


def unita_di_sistema(imp: Impianto) -> Dict[str, str]:
    """I servizi di sistema di console, sorveglianza e copie: girano sul server, non in Docker."""
    py, file = "/usr/bin/python3", imp.file
    console = f"{py} {imp.radice}/console/takit_console.py"
    testa = "# Scritto dal motore di takit-stack. Non modificare a mano.\n"
    return {
        "takit-console.service": testa + f"""[Unit]
Description=Console takit (pagina web, senza privilegi)
After=network.target

[Service]
User=takit-console
Group=takit-console
ExecStart={console} servi --impianto {file}
Restart=on-failure
NoNewPrivileges=yes
ProtectSystem=strict
ProtectHome=yes
PrivateTmp=yes
ReadWritePaths={imp.lavoro}/servizio

[Install]
WantedBy=multi-user.target
""",
        "takit-console-lavori.path": testa + f"""[Unit]
Description=Console takit: c'e' una richiesta in coda

[Path]
PathExistsGlob={imp.lavoro}/servizio/lavori/*.json
Unit=takit-console-lavori.service

[Install]
WantedBy=multi-user.target
""",
        "takit-console-lavori.service": testa + f"""[Unit]
Description=Console takit: esegue le richieste in coda

[Service]
Type=oneshot
ExecStart={console} lavora --impianto {file}
""",
        "takit-salute.service": testa + f"""[Unit]
Description=takit: giro di sorveglianza dei moduli

[Service]
Type=oneshot
ExecStart={py} {imp.radice}/strumenti/salute.py giro --impianto {file}
SuccessExitStatus=1
# dopo ogni giro, la guardia: se un modulo ha un rimedio per quello che non va, lo mette in coda
ExecStartPost=-{console} guardia --impianto {file}
""",
        "takit-salute.timer": testa + """[Unit]
Description=takit: sorveglianza ogni cinque minuti

[Timer]
OnBootSec=3min
OnUnitActiveSec=5min

[Install]
WantedBy=timers.target
""",
        "takit-aggiornamenti.service": testa + f"""[Unit]
Description=takit: controllo degli aggiornamenti dei moduli (non installa nulla)

[Service]
Type=oneshot
ExecStart={py} {imp.radice}/strumenti/aggiornamenti.py controlla --impianto {file}
""",
        "takit-aggiornamenti.timer": testa + """[Unit]
Description=takit: controllo degli aggiornamenti ogni giorno

[Timer]
OnCalendar=*-*-* 06:20:00
RandomizedDelaySec=20min
Persistent=true

[Install]
WantedBy=timers.target
""",
        "takit-copie.service": testa + f"""[Unit]
Description=takit: copia di sicurezza

[Service]
Type=oneshot
ExecStart={py} {imp.radice}/strumenti/copie.py copia --da-solo --impianto {file}
SuccessExitStatus=1
""",
        "takit-copie.timer": testa + """[Unit]
Description=takit: copia di sicurezza ogni notte

[Timer]
OnCalendar=*-*-* 03:40:00
Persistent=true

[Install]
WantedBy=timers.target
""",
        "takit-notte.service": testa + f"""[Unit]
Description=takit: il giro di ogni notte (i pulsanti che i moduli chiedono di premere da soli)

[Service]
Type=oneshot
ExecStart={console} notte --impianto {file}
""",
        # Dopo la copia di sicurezza. Senza "Persistent": se a quell'ora il server era spento si salta alla
        # notte dopo, perche' un riavvio di un modulo a meta' giornata non lo vuole nessuno.
        "takit-notte.timer": testa + """[Unit]
Description=takit: il giro di ogni notte

[Timer]
OnCalendar=*-*-* 04:30:00
RandomizedDelaySec=5min

[Install]
WantedBy=timers.target
""",
    }


# quelle da tenere accese: le altre partono da queste
DA_ACCENDERE = ("takit-console.service", "takit-console-lavori.path", "takit-salute.timer", "takit-copie.timer",
                "takit-aggiornamenti.timer", "takit-notte.timer")
FILE_DA_ACCENDERE = "da-accendere.txt"


def scrivi_le_unita(imp: Impianto, esce: str) -> List[str]:
    """Scrive i servizi di sistema in <esce>/systemd, con l'elenco di quelli da tenere accesi."""
    unita = unita_di_sistema(imp)
    for nome, testo in unita.items():
        scrivi(os.path.join(esce, "systemd", nome), testo, 0o644)
    scrivi(os.path.join(esce, "systemd", FILE_DA_ACCENDERE), "".join(n + "\n" for n in DA_ACCENDERE), 0o644)
    return sorted(unita)


def solo_il_sistema(imp: Impianto, esce: str) -> int:
    """Scrive i servizi di sistema. Serve a chi installa o aggiorna lo stack su un server: non tocca il file
    dell'ingresso. I file per il login li riscrive, per i soli moduli installati e solo se c'e' un login installato:
    Authentik li rilegge da solo e non riparte niente, cosi' una novita' dello stack nel login (il collegamento per
    chi non ha un account, dalla alfa.43) arriva con l'aggiornamento."""
    s = carica_stack(imp)
    if s.errori:
        print("ERRORE: le schede hanno errori: nessun file scritto: " + s.errori[0])
        return 2
    print("== Servizi di sistema")
    for nome in scrivi_le_unita(imp, esce):
        print(f"  {nome}")
    print(f"  cartella: {os.path.join(esce, 'systemd')}")
    # un server installato quando lo stack non annotava le versioni: lo si fa adesso, una volta
    for mid, versione in aggiornamenti.annota_le_versioni(s, imp, leggi_installati(imp)).items():
        print(f"  versione annotata: {s.moduli[mid]['nome']} {versione}")
    # e quando non annotava i file con cui ogni modulo e' stato installato (dalla alfa.29): ricostruiti con git
    for mid, quanti in annota_le_impronte(s, imp).items():
        print(f"  file dei servizi annotati: {s.moduli[mid]['nome']} ({quanti})")
    installati = leggi_installati(imp)
    solo = set(installati) | {x for x in moduli_in_uso(s, imp) if s.moduli[x]["origine"]["uso"] == "interno"}
    try:
        if imp.dominio and indirizzo_del_login(s, imp, solo):
            print(f"  file per il login riscritti: {scrivi_il_login(s, imp, esce, solo)} pagine dietro al login")
    except OSError as e:
        # un aggiornamento dello stack non si ferma per questo: i file li riscrive anche "Aggiorna gli indirizzi dei moduli"
        print(f"  ! file per il login non riscritti: {e.strerror or e}")
    return 0


def prepara(imp: Impianto, esce: str, zitto: bool = False, solo=None, prova: str = "") -> Tuple[int, List[str]]:
    """Scrive in una cartella tutto quello che serve per accendere. Restituisce (codice, comando compose)."""
    dici = (lambda *a: None) if zitto else print
    dici("== Preparazione")
    s = carica_stack(imp)
    if s.errori:
        dici("ERRORE: le schede hanno errori: nessuna preparazione eseguita: " + s.errori[0])
        return 2, []
    if imp.profilo not in s.effettivi:
        dici(f"ERRORE: il profilo {imp.profilo} non esiste.")
        return 2, []
    if not imp.dominio:
        dici("ERRORE: nel file dell'impianto manca il dominio: senza, non si sa quali indirizzi pubblicare.")
        return 2, []
    creati, da_dare = prepara_segreti(s, imp)
    comando, dentro, fuori = comando_compose(s, imp, esce)
    testo_ingresso, note = caddyfile(s, imp, solo, prova)
    scrivi(os.path.join(esce, "Caddyfile"), testo_ingresso, 0o644)
    scrivi_il_login(s, imp, esce, solo)
    scrivi(os.path.join(esce, "ambiente.env"), ambiente(imp, esce, s), 0o644)
    scrivi(os.path.join(esce, "comando.json"), json.dumps(comando, indent=1), 0o644)
    scrivi_le_unita(imp, esce)
    for mid in dentro:
        os.makedirs(os.path.join(imp.dati, mid), mode=0o750, exist_ok=True)
    dici(f"  cartella: {esce}")
    dici(f"  profilo: {imp.profilo}")
    dici("  si accendono, in ordine: " + (", ".join(s.moduli[m]["nome"] for m in dentro) or "nessuno"))
    for mid in fuori:
        dici(f"  ! {s.moduli[mid]['nome']}: la scheda non ha ancora i suoi servizi, resta spento")
    for n in note:
        dici(f"  ! {n}")
    dici(f"  ✔ segreti creati adesso: {len(creati)}" + (" (" + ", ".join(creati) + ")" if creati else ""))
    for nome in da_dare:
        dici(f"  ! segreto da scrivere a mano in {imp.segreti}: {nome}")
    dici("\n== In breve")
    dici(f"✔ Pronto: {len(dentro)} moduli da accendere, {len(fuori)} ancora senza servizi.")
    if da_dare:
        dici(f"! Mancano {len(da_dare)} segreti che deve dare l'amministratore: finché mancano, le parti che li usano non vanno.")
    return 0, comando


def lancia(comando: List[str], a_secco: bool) -> int:
    if a_secco:
        print("  (a secco) " + " ".join(comando))
        return 0
    try:
        return subprocess.run(comando).returncode
    except OSError as e:
        print(f"ERRORE: impossibile avviare Docker: {e.strerror}")
        return 127


COSE_SU_UN_MODULO = ("installa", "spegni", "riavvia", "registro", "aggiorna", "disinstalla", "errori", "cancella-dati",
                     "prova-versione", "prova-a-fondo")

# ---- "Mostra solo gli errori" (alfa.33): le righe di errore delle ultime 24 ore, da tutto quello che il modulo scrive
ORE_DEGLI_ERRORI = 24
ERRORI_MOSTRATI = 40
CODA_DEI_FILE = 8 << 20           # di un file di registro si leggono gli ultimi 8 MB: bastano per un giorno
ATTESA_DEI_REGISTRI = 120
RE_ERRORE = re.compile(r"\b(?:error|errore|errori|fatal|panic|critical|severe|emerg)\b|exception\b|traceback|\[error\]|"
                       r"\"level\":\s*\"(?:error|fatal|critical|panic)\"|\blevel=(?:error|fatal|crit)", re.I)
# quello che dice "nessun errore" ("error": null, error=None) e le righe di una pila di chiamate di Java, che
# ripetono il nome dell'eccezione gia' detta nella riga sopra
RE_NON_ERRORE = re.compile(r"(?i)\"?\berror\"?\s*[:=]\s*(?:null|none|\"\"|0|false|nil)\b|^\s*(?:at |\.\.\. \d+ more)")
RE_ORA = re.compile(r"(\d{4})-(\d{2})-(\d{2})[T -](\d{2}):(\d{2}):(\d{2})(?:[.,]\d+)?\s?(Z|[+-]\d{2}:?\d{2})?")
RE_PREFISSO_DOCKER = re.compile(r"^(\S+)\s+\|\s?")


def ora_della_riga(riga: str) -> Optional[float]:
    """L'ora scritta all'inizio di una riga di registro, in secondi. Senza fuso orario vale UTC: e' quello dei
    contenitori (il TAK Server scrive 2026-11-20-22:05:51.520, come il 20/11 in laboratorio)."""
    m = RE_ORA.search(riga[:140])
    if not m:
        return None
    try:
        quando = datetime.datetime(*map(int, m.groups()[:6]), tzinfo=datetime.timezone.utc)
    except ValueError:
        return None
    fuso = m.group(7)
    if fuso and fuso != "Z":
        segno = 1 if fuso[0] == "+" else -1
        quando -= segno * datetime.timedelta(hours=int(fuso[1:3]), minutes=int(fuso[-2:]))
    return quando.timestamp()


def righe_di_errore(fonte: str, righe, da: float, trovati: dict) -> int:
    """Mette in "trovati" le righe di errore scritte dopo "da": una voce per errore, con quante volte si e' ripetuto
    (stesso testo, a parte numeri e ore). Una riga senza ora prende quella della riga prima. Restituisce quante."""
    ora, quante = None, 0
    for riga in righe:
        riga = riga.rstrip("\n")
        chi, testo = fonte, riga
        p = RE_PREFISSO_DOCKER.match(riga)
        if p:                                    # docker compose logs: "contenitore  | riga"
            chi, testo = p.group(1), riga[p.end():]
        letta = ora_della_riga(testo)
        if letta is not None:
            ora = letta
        if ora is None or ora < da or not RE_ERRORE.search(testo) or RE_NON_ERRORE.search(testo):
            continue
        quante += 1
        chiave = (chi, re.sub(r"\d+", "#", RE_ORA.sub("", testo)).strip()[:240])
        voce = trovati.setdefault(chiave, {"chi": chi, "volte": 0, "ora": ora, "testo": ""})
        voce["volte"] += 1
        if ora >= voce["ora"]:
            voce["ora"], voce["testo"] = ora, RE_ORA.sub("", testo, count=1).strip()
    return quante


def mostra_gli_errori(imp: Impianto, m: dict, mid: str, sistema: bool, unita: List[str], base: List[str],
                      ambiente_di_docker: Dict[str, str]) -> int:
    """Le righe di errore delle ultime ORE_DEGLI_ERRORI ore: dall'uscita dei contenitori (o dal registro di systemd)
    e dai file di registro che la scheda nomina (formato 12, "servizi.registri"). Non cambia nulla."""
    adesso = time.time()
    da, trovati, quante, letti, saltati = adesso - ORE_DEGLI_ERRORI * 3600, {}, 0, [], []
    print(f"== Errori di {m['nome']} nelle ultime {ORE_DEGLI_ERRORI} ore", flush=True)
    if sistema:
        comando = [JOURNALCTL, "--no-pager", "-q", "-o", "short-iso", "--since",
                   time.strftime("%Y-%m-%d %H:%M:%S", time.localtime(da))] + [x for u in unita for x in ("-u", u)]
        ambiente, fonte = None, "registro di sistema"
    else:
        comando = base + ["logs", "--since", f"{ORE_DEGLI_ERRORI}h", "--no-color", "--timestamps"]
        ambiente, fonte = ambiente_di_docker, "uscita dei contenitori"
    try:
        p = subprocess.Popen(comando, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, errors="replace",
                             env=ambiente)
        try:
            quante += righe_di_errore(fonte, p.stdout, da, trovati)
        finally:
            try:
                p.wait(timeout=ATTESA_DEI_REGISTRI)
            except subprocess.TimeoutExpired:
                p.kill()
                p.wait()
            p.stdout.close()
        letti.append(fonte)
    except OSError as e:
        saltati.append(f"{fonte} ({e.strerror})")
    cartella = os.path.realpath(os.path.join(imp.dati, mid))
    for modello in (m["servizi"].get("registri") or []) if almeno(m, 12) else []:
        for percorso in sorted(glob.glob(os.path.join(cartella, modello))):
            vero = os.path.realpath(percorso)
            if not vero.startswith(cartella + os.sep) or not os.path.isfile(vero):
                continue                    # un collegamento che porta fuori dai dati del modulo non si legge
            try:
                with open(vero, "rb") as f:
                    f.seek(max(0, os.path.getsize(vero) - CODA_DEI_FILE))
                    righe = f.read().decode("utf-8", "replace").splitlines()
            except OSError as e:
                saltati.append(f"{os.path.basename(percorso)} ({e.strerror})")
                continue
            quante += righe_di_errore(os.path.basename(percorso), righe, da, trovati)
            letti.append(os.path.basename(percorso))
    print("  Letti: " + (", ".join(letti) or "nessuno") + "." + (" Non letti: " + ", ".join(saltati) + "." if saltati else ""))
    voci = sorted(trovati.values(), key=lambda v: v["ora"])[-ERRORI_MOSTRATI:]
    for v in voci:
        volte = f" (×{v['volte']})" if v["volte"] > 1 else ""
        print(f"  {time.strftime('%d/%m %H:%M', time.localtime(v['ora']))}  {v['chi']}{volte}: {v['testo'][:300]}")
    print("\n== In breve")
    if not letti:
        print("ERRORE: impossibile leggere i registri di " + m["nome"] + ".")
        return 1
    if not trovati:
        print(f"✔ Nessun errore nelle ultime {ORE_DEGLI_ERRORI} ore.")
        return 0
    altri = len(trovati) - len(voci)
    print(f"{quante} righe di errore in {ORE_DEGLI_ERRORI} ore, {len(trovati)} diverse" +
          (f" (qui le {len(voci)} più recenti)" if altri > 0 else "") + ". Le più recenti sono in fondo.")
    return 0


def misura_cartella(cartella: str, massimo: int = 50000) -> Tuple[int, int]:
    """(byte, file) di una cartella, senza seguire i collegamenti. Si ferma dopo "massimo" file."""
    byte, quanti = 0, 0
    for dentro, cartelle, file in os.walk(cartella):
        for f in file:
            try:
                byte += os.lstat(os.path.join(dentro, f)).st_size
            except OSError:
                pass
            quanti += 1
            if quanti >= massimo:
                return byte, quanti
    return byte, quanti


def megabyte(byte: int) -> str:
    return f"{byte / (1 << 20):.1f} MB" if byte >= 1 << 20 else f"{max(1, byte // 1024)} KB" if byte else "0 KB"


def cancella_i_dati(imp: Impianto, s, m: dict, mid: str, installati: dict, base: List[str],
                    ambiente_di_docker: Dict[str, str], sistema: bool) -> int:
    """Toglie dal server la cartella dei dati di un modulo aggiuntivo gia' disinstallato (<dati>/<modulo>).
    "Disinstalla" la lascia apposta: se lo si reinstalla ritrova tutto. Questa non si disfa."""
    print(f"== Dati rimasti di {m['nome']}", flush=True)
    if mid not in moduli_aggiuntivi(s, imp):
        print(f"ERRORE: {m['nome']} è un modulo necessario: i suoi dati non si cancellano.")
        return 2
    if mid in installati:
        print(f"ERRORE: {m['nome']} è installato: prima va disinstallato.")
        return 2
    cartella, radice = os.path.join(imp.dati, mid), os.path.realpath(imp.dati)
    if os.path.islink(cartella) or not os.path.realpath(cartella).startswith(radice + os.sep):
        print(f"ERRORE: {cartella} non è una cartella dei dati dello stack: non la tocco.")
        return 2
    if not os.path.isdir(cartella):
        print("\n== In breve\n✔ Nulla da eliminare: non sono rimasti dati.")
        return 0
    if not sistema:
        try:
            r = subprocess.run(base + ["ps", "-a", "-q"], capture_output=True, text=True, env=ambiente_di_docker, timeout=60)
        except (OSError, subprocess.TimeoutExpired) as e:
            print(f"ERRORE: impossibile verificare con Docker se i suoi contenitori sono ancora presenti ({e}).")
            return 1
        if r.returncode != 0 or r.stdout.strip():
            print(f"ERRORE: i contenitori di {m['nome']} ci sono ancora (o Docker non risponde): prima va disinstallato.")
            return 1
    byte, quanti = misura_cartella(cartella)
    rimasti: List[str] = []

    def segna(funzione, percorso, errore) -> None:
        rimasti.append(str(percorso))
    if sys.version_info >= (3, 12):
        shutil.rmtree(cartella, onexc=segna)       # "onerror" dalla 3.12 e' deprecato
    else:
        shutil.rmtree(cartella, onerror=segna)
    if rimasti or os.path.exists(cartella):
        print(f"ERRORE: eliminazione incompleta: restano {len(rimasti)} file, per esempio {rimasti[:1]}.")
        return 1
    print(f"  ✔ cancellata {cartella}: {quanti} file, {megabyte(byte)}")
    print("\n== In breve")
    print(f"✔ Dati di {m['nome']} cancellati ({megabyte(byte)}). Restano i suoi segreti e i dati scritti all'installazione: "
          "se lo reinstalli li riusa, e parte da vuoto.")
    return 0


# ---- la prova di compatibilita' di una versione nuova (23/11/2026) -----------------------------------------------------
# Richiesta: "le nuove versioni che vengono pubblicate passino attraverso un controllo di compatibilita' con lo stack e se sono
# compatibili si puo' procedere all'installazione. Se non sono compatibili compare un messaggio di avviso".
# La prova la fa un file del modulo (voce "versione.prova" della scheda, formato 13) su una copia separata da quello in
# uso; qui si decide se farla (memoria, disco), la si ferma se non finisce, si toglie la copia e si annota l'esito.
MEMINFO = "/proc/meminfo"
LOADAVG = "/proc/loadavg"
# (23/11/2026: "Il server deve essere autonomo") la prova su una copia di una versione "da verificare" il server
# la fa da solo di notte, ma solo se e' libero: memoria libera senza contare quella di scambio (un TAK Server che finisce
# nello scambio rallenta per tutti) piu' un margine, e carico basso. Altrimenti si rimanda alla notte dopo.
MARGINE_DI_NOTTE_MB = 1024
CARICO_PER_LA_COPIA = 0.7          # carico medio degli ultimi 5 minuti, per processore
NOTTI_PRIMA_DI_AVVISARE = 14
TENTATIVI_PRIMA_DI_AVVISARE = 3      # controlli di compatibilita' non riusciti di fila, prima di scriverlo per posta
SPAZIO_PER_LA_PROVA_MB = 2048
SECONDI_PER_MINUTO = 60         # le prove automatiche lo abbassano, per non aspettare minuti veri


def memoria_libera_mb(con_lo_scambio: bool = True) -> int:
    """La memoria che si puo' ancora usare (disponibile, piu' quella di scambio libera se si conta), in MB; -1 se non si
    sa."""
    valori = {}
    try:
        with open(os.environ.get("TAKIT_PROVA_MEMINFO") or MEMINFO, encoding="utf-8") as f:
            for riga in f:
                chiave, _, resto = riga.partition(":")
                if chiave in ("MemAvailable", "SwapFree"):
                    valori[chiave] = int(resto.split()[0])
    except (OSError, ValueError, IndexError):
        return -1
    if "MemAvailable" not in valori:
        return -1
    return (valori["MemAvailable"] + (valori.get("SwapFree", 0) if con_lo_scambio else 0)) // 1024


def carico_per_processore() -> float:
    """Il carico medio degli ultimi 5 minuti diviso per i processori; -1 se non si sa."""
    try:
        with open(os.environ.get("TAKIT_PROVA_LOADAVG") or LOADAVG, encoding="utf-8") as f:
            carico = float(f.read().split()[1])
    except (OSError, ValueError, IndexError):
        return -1.0
    return carico / max(1, os.cpu_count() or 1)


def togli_la_copia(imp: Impianto, progetto: str) -> None:
    """Spegne e toglie contenitori, reti e volumi del progetto Docker della copia di prova, comunque sia andata."""
    for elenca, togli in ((["ps", "-aq"], ["rm", "-f"]), (["network", "ls", "-q"], ["network", "rm"]),
                          (["volume", "ls", "-q"], ["volume", "rm", "-f"])):
        try:
            r = subprocess.run([imp.docker, *elenca, "--filter", f"label=com.docker.compose.project={progetto}"],
                               capture_output=True, text=True, timeout=120)
            quali = r.stdout.split()
            if quali:
                subprocess.run([imp.docker, *togli, *quali], capture_output=True, timeout=300)
        except (OSError, subprocess.TimeoutExpired):
            pass


def prova_sulla_copia(imp: Impianto, m: dict, mid: str, versione: str, gancio, a_fondo: bool = False) -> Tuple[str, str]:
    """Lancia il file di controllo del modulo con una cartella solo sua (e, per la prova a fondo, un progetto Docker solo
    suo per la copia). Restituisce (esito, perche)."""
    prova = m["versione"]["prova"]
    cartella, progetto = os.path.join(imp.dati, ".prova-versione", mid), f"takit-prova-{mid}"
    togli_la_copia(imp, progetto)                      # i resti di una prova interrotta, se ci sono
    shutil.rmtree(cartella, ignore_errors=True)
    os.makedirs(cartella, mode=0o700)
    minuti = int((prova.get("a_fondo") or {}).get("minuti", 30)) if a_fondo else int(prova.get("minuti", 10))
    in_piu = {"TAKIT_VERSIONE_DA_PROVARE": versione, "TAKIT_PROVA": cartella,
              "TAKIT_VERSIONE_IN_USO": aggiornamenti.installata(imp, mid, m),
              "TAKIT_VERSIONE_PROVATA": str(m["versione"].get("provata") or ""),
              "TAKIT_GITHUB": imp.github,
              "TAKIT_PROVA_PROGETTO": progetto, m["versione"]["variabile"]: versione}
    if a_fondo:
        in_piu["TAKIT_PROVA_A_FONDO"] = "1"
    detto = ""
    try:
        codice = gancio("prova", file=prova["file"], limite=minuti * SECONDI_PER_MINUTO, in_piu=in_piu)
        try:
            with open(os.path.join(cartella, "esito.txt"), encoding="utf-8", errors="replace") as f:
                detto = (f.read(2000).strip().splitlines() or [""])[0].strip()[:300]
        except OSError:
            pass
        try:
            # (2.12.0) le novita' della versione, se il controllo del modulo le ha trovate dove il suo programma le
            # pubblica: la console le fa leggere prima dell'aggiornamento
            with open(os.path.join(cartella, "novita.txt"), encoding="utf-8", errors="replace") as f:
                aggiornamenti.scrivi_le_novita(imp, mid, versione, f.read(20000))
        except OSError:
            pass
    finally:
        if a_fondo:
            print("  rimozione della copia di prova...", flush=True)
        togli_la_copia(imp, progetto)
        shutil.rmtree(cartella, ignore_errors=True)
    if codice == 0:
        return "compatibile", detto or "il controllo è passato"
    if codice == 1:
        return "non-compatibile", detto or "il controllo non è passato"
    if codice == 4:
        return "da-verificare", detto or "il controllo leggero non è sufficiente a stabilirlo"
    if codice == 124:
        return "da-provare", "non ha finito in tempo"
    return "da-provare", detto or f"si è fermato (codice {codice})"


# Le righe con cui Docker Compose dice a che punto e' ogni contenitore, rete, volume o immagine, una per passaggio.
RE_AVANZAMENTO_DI_DOCKER = re.compile(
    r"^\s*(Container|Network|Volume|Image)\s+\S+\s+(Creating|Created|Starting|Started|Running|Recreate|Recreated|"
    r"Waiting|Healthy|Stopping|Stopped|Removing|Removed|Restarting|Exited|Pulling|Pulled|Building|Built)\s*$")


def versione_per_una_installazione_nuova(imp: Impianto, s, m: dict, mid: str, gancio) -> Tuple[str, str]:
    """Da quale versione parte un modulo che si installa adesso: (versione, come dirlo dopo il numero).

    L'ultima pubblicata rimasta senza correzioni per tre giorni, se passa il controllo di compatibilita' del modulo
    (quello leggero: non accende niente). Altrimenti quella di riserva scritta nella scheda, dicendo perche'. Con
    TAKIT_SENZA_ULTIME=1 (le prove, o un server che non deve chiedere niente fuori) vale subito quella di riserva."""
    riserva = str(m["versione"]["provata"])
    if os.environ.get("TAKIT_SENZA_ULTIME") == "1":
        return riserva, ""
    candidate, perche = aggiornamenti.per_una_installazione_nuova(imp.github, m)
    if not candidate:
        return riserva, f" (quella di riserva: {perche})" if perche else ""
    if not m["versione"].get("prova"):
        return riserva, f" (quella di riserva: è uscita la {candidate[0]}, ma per questo modulo il controllo di compatibilità non c'è)"
    giorni = aggiornamenti.GIORNI_SENZA_CORREZIONI
    for versione in candidate:
        print(f"  disponibile la {versione}: verifica della compatibilità con lo stack...", flush=True)
        esito, perche = prova_sulla_copia(imp, m, mid, versione, gancio)
        aggiornamenti.scrivi_la_prova(imp, mid, versione, esito, perche, s.cartella_di[mid])
        if esito == "compatibile":
            return versione, f" (l'ultima pubblicata rimasta senza correzioni per {giorni} giorni: il controllo di compatibilità è passato)"
    return riserva, (f" (quella di riserva: la {candidate[-1]} non ha passato il controllo di compatibilità, "
                     f"{' '.join(perche.split())[:200] or 'senza dire perché'})")


def prova_la_versione(imp: Impianto, s, m: dict, mid: str, gancio, a_fondo: bool = False) -> int:
    """"Controlla la compatibilita' della versione nuova" (leggero: parte da solo dopo il controllo degli aggiornamenti)
    e "Prova la versione nuova su una copia" (a_fondo: solo a mano, per quello che il controllo leggero non sa dire)."""
    if not aggiornamenti.con_versione(m):
        print(f"ERRORE: {m['nome']} non ha una versione da controllare.")
        return 2
    attuale = aggiornamenti.installata(imp, mid, m)
    versione = str(((leggi_json(imp.p(*aggiornamenti.FILE)) or {}).get("moduli", {}).get(mid) or {}).get("ultima") or "")
    if not (versione and aggiornamenti.RE_VERSIONE.match(versione) and aggiornamenti.piu_nuova(versione, attuale)):
        print(f"ERRORE: per {m['nome']} non risulta una nuova versione da verificare. Eseguire prima il controllo degli aggiornamenti.")
        return 2
    prova, cartella_modulo = m["versione"].get("prova"), s.cartella_di[mid]
    if a_fondo and not (prova or {}).get("a_fondo"):
        print(f"ERRORE: per {m['nome']} la prova su una copia non è prevista.")
        return 2
    print(f"== {'Prova su una copia' if a_fondo else 'Controllo di compatibilità'}: {m['nome']} {versione} "
          f"(in uso la {attuale})", flush=True)
    di_notte = os.environ.get("TAKIT_DI_NOTTE") == "1"

    def rimandata(motivo: str, come: str) -> int:
        """Di notte la prova su una copia non e' partita, o non e' arrivata in fondo: si conta e si riprova la notte
        dopo. Un'email sola, quando le notti diventano troppe."""
        volte = aggiornamenti.rimanda_la_prova(imp, mid, versione, motivo)
        print(f"\n== In breve\n! {m['nome']} {versione}: la prova su una copia {come} ({motivo}).")
        if volte == NOTTI_PRIMA_DI_AVVISARE:
            aggiornamenti.annuncia(imp, f"{m['nome']} {versione}: la prova su una copia non trova una notte libera",
                                   f"{m['nome']} {versione}: da {volte} notti la prova su una copia viene rimandata "
                                   f"(l'ultima volta: {motivo}). Si può avviare manualmente dalla pagina del modulo, "
                                   "\"Prova su una copia\", in un momento di basso utilizzo")
        return RIMANDATA

    gia = aggiornamenti.compatibilita(imp, mid, m, versione, cartella_modulo)
    if gia["esito"] == "compatibile" and not gia["quando"]:
        esito, perche = "compatibile", gia["perche"]            # provata da chi cura lo stack: non serve altro
    elif not prova:
        esito, perche = "da-provare", "per questo modulo il controllo automatico non c'è"
    else:
        esito = ""
        if a_fondo:                                             # la copia usa memoria e disco del server
            serve, libera = int(prova["a_fondo"].get("memoria_mb", 0)), memoria_libera_mb()
            try:
                spazio = shutil.disk_usage(imp.dati).free // (1 << 20)
            except OSError:
                spazio = 0
            if di_notte:
                # da sola, di notte: solo con il server libero, altrimenti la notte dopo
                libera, carico, motivo = memoria_libera_mb(con_lo_scambio=False), carico_per_processore(), ""
                if serve and 0 <= libera < serve + MARGINE_DI_NOTTE_MB:
                    motivo = (f"memoria libera {libera} MB, ne servono {serve + MARGINE_DI_NOTTE_MB} senza toccare "
                              "quella di scambio")
                elif carico > CARICO_PER_LA_COPIA:
                    motivo = f"server occupato, carico {carico:.1f} per processore".replace(".", ",")
                elif spazio < SPAZIO_PER_LA_PROVA_MB:
                    motivo = f"spazio libero sul disco {spazio} MB, ne servono {SPAZIO_PER_LA_PROVA_MB}"
                if motivo:
                    return rimandata(motivo, "rimandata alla notte successiva")
            elif serve and 0 <= libera < serve:
                print(f"ERRORE: memoria libera {libera} MB, ne servono {serve}: la copia non viene avviata. "
                      "Riprovare quando il server è meno occupato.")
                return 2
            if spazio < SPAZIO_PER_LA_PROVA_MB:
                print(f"ERRORE: spazio libero sul disco {spazio} MB, ne servono {SPAZIO_PER_LA_PROVA_MB}: la copia non viene avviata. "
                      "Prima \"Libera spazio sul disco\" nella pagina Sistema.")
                return 2
        esito, perche = prova_sulla_copia(imp, m, mid, versione, gancio, a_fondo)
        if a_fondo and esito == "da-provare":
            # una prova a fondo che non si e' potuta fare non cancella quello che aveva detto il controllo leggero
            if di_notte:
                return rimandata(perche, "non eseguita, nuovo tentativo la notte successiva")
            print(f"\n== In breve\n! {m['nome']} {versione}: la prova su una copia non è stata possibile ({perche}).")
            return 1
    prima = aggiornamenti.scrivi_la_prova(imp, mid, versione, esito, perche, cartella_modulo)
    riga = aggiornamenti.come_si_dice(m["nome"], versione, {"esito": esito, "perche": perche}, bool(prova))
    if (esito in ("compatibile", "non-compatibile", "da-verificare") and os.environ.get("TAKIT_PROVA_SENZA_POSTA") != "1"
            and (prima.get("versione"), prima.get("esito")) != (versione, esito)):
        aggiornamenti.annuncia(imp, f"{m['nome']} {versione} " + {"compatibile": "compatibile", "non-compatibile": "non compatibile",
                                                                   "da-verificare": "da verificare"}[esito], riga)
    print("\n== In breve")
    if esito == "compatibile":
        print(f"✔ {riga}.")
    elif esito in ("non-compatibile", "da-verificare"):
        print(f"! {riga}. Resta la {attuale}.")
    else:
        print(f"! {m['nome']} {versione}: il controllo di compatibilità non è stato possibile ({perche}): nuovo tentativo stanotte.")
        # un guasto passeggero non si scrive a nessuno; al terzo tentativo di fila si', una volta sola
        tentativi = aggiornamenti.compatibilita(imp, mid, m, versione, cartella_modulo).get("tentativi", 0)
        if prova and tentativi == TENTATIVI_PRIMA_DI_AVVISARE:
            aggiornamenti.annuncia(imp, f"{m['nome']} {versione}: il controllo di compatibilità non riesce",
                                   f"{m['nome']} {versione}: il controllo di compatibilità con lo stack non è riuscito "
                                   f"{tentativi} volte di fila (l'ultima volta: {perche}). Il server riprova ogni notte; "
                                   f"resta la {attuale}")
        if di_notte:
            return RIMANDATA
    return 0


ATTESA_DOPO_IL_RIAVVIO = 300      # secondi: il TAK Server ci mette uno o due minuti (TAKIT_ATTESA_RISPOSTA per le prove)


def aspetta_che_risponda(s, imp: Impianto, mid: str) -> Tuple[int, str]:
    """Dopo un riavvio: aspetta che il modulo risponda. Restituisce (secondi passati, perche' no oppure "").

    Un modulo senza controllo nella scheda ("ignoto") passa subito: non c'e' niente da misurare."""
    import salute       # qui e non in cima: al resto del motore non serve
    try:
        attesa = float(os.environ.get("TAKIT_ATTESA_RISPOSTA", ATTESA_DOPO_IL_RIAVVIO))
    except ValueError:
        attesa = ATTESA_DOPO_IL_RIAVVIO
    inizio = time.time()
    detto = False
    while True:
        try:
            esito = salute.misura(s, imp, mid)
        except Exception as e:      # una misura che si rompe e' un esito sconosciuto, detto come errore: meglio di un esito positivo a caso
            esito = {"tipo": "errore", "testo": f"la misura non è riuscita: {str(e)[:120]}"}
        passati = int(time.time() - inizio)
        if esito.get("tipo") != "errore":
            return passati, ""
        if time.time() - inizio >= attesa:
            return passati, " ".join((esito.get("testo") or "non risponde").split()).rstrip(".")[:240]
        if not detto:
            print("  attesa della risposta...", flush=True)
            detto = True
        time.sleep(min(5.0, max(0.2, attesa - (time.time() - inizio))))


def avvisa_il_relay(imp: Impianto) -> None:
    """Dopo che un modulo e' stato installato o tolto le porte dello stack possono essere cambiate: se questa macchina
    passa da un relay (modulo Collegamento), gli si dicono quelle di adesso. Una riga sola, e mai un errore
    dell'installazione: se il relay non risponde lo dice, e resta il pulsante "Aggiorna il relay"."""
    try:
        if not leggi_impianto(imp.file).collegamento:
            return
        r = subprocess.run([sys.executable, os.path.join(os.path.dirname(os.path.abspath(__file__)), "collegamento.py"), "aggiorna", "--impianto", imp.file],
                           capture_output=True, text=True, timeout=300)
    except (OSError, ValueError, AttributeError, subprocess.SubprocessError) as e:
        print(f"  ! aggiornamento del relay non riuscito ({str(e)[:120]}): premere \"Aggiorna il relay\" nel modulo Collegamento")
        return
    ultima = (r.stdout.split("== In breve")[-1].strip().splitlines() or [""])[0]
    if r.returncode == 0:
        print("  " + ultima.replace("✔ ", "✔ relay: ", 1))
    else:
        print("  ! " + ultima.replace("ERRORE: ", "", 1))


def su_un_modulo(imp: Impianto, esce: str, mid: str, fai: str) -> int:
    """Installa, spegne, riavvia, disinstalla un solo modulo, o ne mostra il registro. Gli altri moduli non
    vengono toccati."""
    s = carica_stack(imp)
    if s.errori:
        print("ERRORE: le schede hanno errori, quindi non tocco nulla: " + s.errori[0])
        return 2
    if mid not in moduli_in_uso(s, imp):
        print(f"ERRORE: il modulo {mid} non fa parte del profilo {imp.profilo}.")
        return 2
    m = s.moduli[mid]
    if not ha_servizi(m):
        print(f"ERRORE: {m['nome']} non ha ancora i suoi servizi: non c'è nulla da installare.")
        return 2
    installati = leggi_installati(imp)
    # ogni modulo installato ha la sua versione annotata: quello che si fa qui sotto non la cambia per sbaglio
    aggiornamenti.annota_le_versioni(s, imp, installati)
    # dal formato 8 i servizi possono essere del server (unita' di systemd) invece che di Docker
    sistema = di_sistema(m)
    unita = list(m["servizi"]["sistema"]) if sistema else []
    comune = [imp.docker, "compose", "--project-name", PROGETTO, "--project-directory", esce,
              "--env-file", imp.segreti, "--env-file", os.path.join(esce, "ambiente.env")]
    # per un modulo fatto di servizi del server non c'e' un file di Docker: "base" resta senza "-f" e non si usa
    base = comune if sistema else comune + ["-f", os.path.join(s.cartella_di[mid], m["servizi"]["file"])]

    # Ogni modulo ha il suo file dei servizi dentro lo stesso progetto: per Docker Compose i contenitori degli
    # altri moduli sarebbero "orfani", e lo scriverebbe a ogni comando consigliando di toglierli. Non lo sono.
    ambiente_di_docker = dict(os.environ, COMPOSE_IGNORE_ORPHANS="true")

    def docker(*coda: str, senza_avanzamento: bool = False) -> int:
        if sistema:
            # senza il file di un modulo, Docker Compose lavorerebbe su tutti i contenitori dello stack: mai
            print("ERRORE: questo modulo non ha contenitori: nessuna richiesta a Docker.")
            return 2
        try:
            if not senza_avanzamento:
                return subprocess.run(base + list(coda), env=ambiente_di_docker).returncode
            # (4/12/2026) "Container takit-portale-db-1  Recreate", "... Waiting", "... Healthy": a chi amministra non
            # dicono niente e riempivano il risultato. Si tengono da parte e si mostrano solo se Docker non riesce;
            # tutto il resto che Docker scrive (un avviso, un'immagine che si scarica) esce subito, come prima.
            sys.stdout.flush()
            p = subprocess.Popen(base + list(coda), env=ambiente_di_docker, stdout=subprocess.PIPE,
                                 stderr=subprocess.STDOUT, text=True, errors="replace")
            messe_da_parte: List[str] = []
            for riga in p.stdout:
                if RE_AVANZAMENTO_DI_DOCKER.match(riga):
                    messe_da_parte.append(riga.rstrip("\n"))
                else:
                    print(riga, end="", flush=True)
            p.stdout.close()
            codice = p.wait()
            if codice != 0 and messe_da_parte:
                print("  ---- che cosa stava facendo Docker:", flush=True)
                for riga in messe_da_parte[-60:]:
                    print("  " + riga.strip(), flush=True)
            return codice
        except OSError as e:
            print(f"ERRORE: impossibile avviare Docker: {e.strerror}")
            return 127

    def systemctl(*coda: str) -> int:
        try:
            return subprocess.run([SYSTEMCTL, *coda]).returncode
        except OSError as e:
            print(f"ERRORE: impossibile avviare systemctl: {e.strerror}")
            return 127

    def accendi() -> int:
        """Dopo la preparazione: i servizi del modulo accesi, e accesi anche dopo un riavvio del server."""
        if not sistema:
            return docker("up", "-d", senza_avanzamento=True)
        codice = systemctl("enable", "--now", *unita)
        if codice:
            return codice
        spente = []
        for u in unita:
            try:
                if subprocess.run([SYSTEMCTL, "is-active", "--quiet", u]).returncode != 0:
                    spente.append(u)
            except OSError:
                spente.append(u)
        if spente:
            print("ERRORE: non si avviano: " + ", ".join(spente) + ". Il motivo e' nel registro del modulo.")
            return 1
        return 0

    def gancio(quale: str, file: Optional[str] = None, in_piu: Optional[Dict[str, str]] = None, limite: int = 0) -> int:
        """Lancia, se la scheda lo prevede, il file del modulo da eseguire prima ("prepara") o dopo ("dopo")
        l'accensione: e' li' che un modulo fa quello che Docker Compose da solo non sa fare. Con "file" lancia quel file
        (la prova di compatibilita'), con "in_piu" gli da' qualcosa in piu' nell'ambiente, con "limite" (secondi) lo
        ferma, con tutto quello che ha lanciato, se non finisce in tempo."""
        file = file or m["servizi"].get(quale)
        if not file:
            return 0
        percorso, perche = file_sicuro(s.cartella_di[mid], file)
        if perche:
            print(f"ERRORE: {perche}.")
            return 2
        ambiente = {"PATH": "/usr/local/sbin:/usr/local/bin:/usr/sbin:/usr/bin:/sbin:/bin", "LANG": "C.UTF-8",
                    "LC_ALL": "C.UTF-8", "HOME": os.environ.get("HOME") or "/root", "TAKIT_RADICE": imp.radice,
                    "TAKIT_IMPIANTO": imp.file,
                    "TAKIT_DATI": imp.dati, "TAKIT_SEGRETI": imp.segreti, "TAKIT_DOMINIO": imp.dominio,
                    "TAKIT_MOTORE": esce, "TAKIT_MODULO": mid, "TAKIT_DOCKER": imp.docker,
                    "TAKIT_CERTIFICATI_PUBBLICI": cartella_dei_certificati_pubblici(imp),
                    "TAKIT_INTERFACCE_PRONTE": " ".join(interfacce_pronte(s, imp))}
        if pagina_del_modulo(imp, mid):
            ambiente["TAKIT_PAGINA"] = pagina_del_modulo(imp, mid)
        ambiente.update(voci_della_posta(imp))
        ambiente["TAKIT_SECONDO_FATTORE"] = "si" if imp.secondo_fattore else "no"
        ambiente.update(ambiente_delle_risposte(risposte_del_modulo(imp, mid)))
        if aggiornamenti.con_versione(m):
            # la versione da installare: quella scelta con un aggiornamento, altrimenti quella provata con lo stack
            ambiente[m["versione"]["variabile"]] = aggiornamenti.installata(imp, mid, m)
        caricato = (leggi_json(imp.p("pacchetti.json")) or {}).get(mid)
        if isinstance(caricato, dict) and isinstance(caricato.get("nome"), str):
            ambiente["TAKIT_PACCHETTO"] = os.path.join(imp.dati, mid, "pacchetto", caricato["nome"])
        ambiente.update(in_piu or {})
        sys.stdout.flush()
        try:
            if not limite:
                return subprocess.run(["/bin/bash", percorso], cwd=s.cartella_di[mid], env=ambiente).returncode
            # un gruppo di processi suo: allo scadere si ferma anche quello che ha lanciato (Docker compreso)
            p = subprocess.Popen(["/bin/bash", percorso], cwd=s.cartella_di[mid], env=ambiente, start_new_session=True)
            try:
                return p.wait(timeout=limite)
            except subprocess.TimeoutExpired:
                for segnale in (signal.SIGTERM, signal.SIGKILL):
                    try:
                        os.killpg(p.pid, segnale)
                        p.wait(timeout=10)
                        break
                    except (OSError, subprocess.TimeoutExpired):
                        continue
                print(f"ERRORE: {file} non ha terminato in tempo ed è stato fermato.")
                return 124
        except OSError as e:
            print(f"ERRORE: impossibile avviare {file}: {e.strerror}")
            return 127

    def ricarica_ingresso() -> None:
        """L'ingresso rilegge il suo file: cosi' gli indirizzi seguono i moduli installati."""
        ingresso = next((x for x in installati if x != mid and "https" in s.moduli.get(x, {}).get("offre", [])), None)
        if ingresso and ha_servizi(s.moduli[ingresso]):
            file = os.path.join(s.cartella_di[ingresso], s.moduli[ingresso]["servizi"]["file"])
            # Sempre con "-f" e il file dell'ingresso. Fino alla 2.0.0-alfa.51 qui c'era base[:-1] + [file, "restart"]:
            # per un modulo di servizi del server (la rete radio) "base" non finisce con un file, e il comando diventava
            # "docker compose -p takit ... --env-file <file dell'ingresso> restart", senza "-f". Docker Compose, senza
            # un file, prende il progetto dai contenitori accesi: li riavviava TUTTI, in silenzio.
            subprocess.run(comune + ["-f", file, "restart"], capture_output=True, env=ambiente_di_docker)

    if fai == "errori":
        return mostra_gli_errori(imp, m, mid, sistema, unita, base, ambiente_di_docker)
    if fai == "cancella-dati":
        return cancella_i_dati(imp, s, m, mid, installati, base, ambiente_di_docker, sistema)
    if fai == "registro":
        print(f"== Registro di {m['nome']}", flush=True)
        if sistema:
            comando = [JOURNALCTL, "--no-pager", "-n", "80", "-o", "short-iso"]
            for u in unita:
                comando += ["-u", u]
            try:
                return subprocess.run(comando).returncode
            except OSError as e:
                print(f"ERRORE: impossibile avviare journalctl: {e.strerror}")
                return 127
        return docker("logs", "--tail", "80", "--no-color")
    if fai != "installa" and mid not in installati:
        print(f"ERRORE: {m['nome']} non è installato.")
        return 2
    if fai in ("prova-versione", "prova-a-fondo"):
        return prova_la_versione(imp, s, m, mid, gancio, a_fondo=fai == "prova-a-fondo")
    if fai == "disinstalla":
        # Solo i moduli aggiuntivi: senza uno necessario il sistema non funziona, quindi quelli si spengono e basta.
        if mid not in moduli_aggiuntivi(s, imp):
            print(f"ERRORE: {m['nome']} è un modulo necessario: si può spegnere, non disinstallare.")
            return 2
        servono_a = [s.moduli[x]["nome"] for x in installati
                     if x != mid and x in s.moduli and mid in s.moduli[x]["richiede"]]
        if servono_a:
            print(f"ERRORE: {m['nome']} serve a: " + ", ".join(servono_a) + ". Prima vanno disinstallati quelli.")
            return 2
        print(f"== Disinstallazione di {m['nome']}", flush=True)
        if sistema:
            # i servizi del server li toglie il file del modulo: sa lui che cosa ha messo (utenti, file, unita')
            codice = gancio("togli")
            if codice:
                print(f"ERRORE: il file che toglie {m['nome']} non è riuscito (codice {codice}). Il modulo risulta "
                      "ancora installato: si può riprovare.")
                return 1
        else:
            # (formato 18) prima quello che il modulo ha messo fuori dai suoi contenitori, se la scheda ha "togli" (l'Hub di
            # ICARO: il suo collegamento al login). Se non riesce non si toglie niente: si puo' riprovare.
            if m["servizi"].get("togli"):
                codice = gancio("togli")
                if codice:
                    print(f"ERRORE: il file che toglie {m['nome']} non è riuscito (codice {codice}). Il modulo risulta "
                          "ancora installato e acceso: si può riprovare.")
                    return 1
            # "rm --stop --force" ferma e toglie i soli contenitori di questo modulo. Non "down": toglierebbe anche
            # la rete del progetto, che e' di tutti i moduli. I dati stanno in cartelle del server e non vengono toccati.
            codice = docker("rm", "--stop", "--force", senza_avanzamento=True)
            if codice:
                print(f"ERRORE: Docker non è riuscito a togliere i servizi di {m['nome']} (codice {codice}). "
                      "Il modulo risulta ancora installato: non è stato cambiato altro.")
                return 1
        del installati[mid]
        scrivi_json(imp.p("installati.json"), installati, 0o644)
        # ingresso e login rileggono i loro file: l'indirizzo del modulo smette di rispondere e la sua pagina
        # esce dal login
        codice, _ = prepara(imp, esce, zitto=True, solo=set(installati) | {x for x in moduli_in_uso(s, imp)
                                                                            if s.moduli[x]["origine"]["uso"] == "interno"})
        ricarica_ingresso()
        avvisa_il_relay(imp)
        print("\n== In breve")
        print(f"✔ {m['nome']} è disinstallato: i suoi servizi sono stati rimossi.")
        if codice:
            print("! Impossibile riscrivere i file dell'ingresso e del login: il suo indirizzo può ancora rispondere "
                  "con un errore. Premere \"Aggiorna l'installazione\" nella pagina dell'ingresso.")
        elif any(i["tipo"] == "sottodominio" for i in m["indirizzi"]):
            print("  Il suo indirizzo non risponde più.")
        if sistema:
            print("  Che cosa resta sul server lo dice, qui sopra, il file del modulo che l'ha tolto.")
        else:
            print(f"  I suoi dati restano sul server, in {os.path.join(imp.dati, mid)}: se lo reinstalli li ritrova.")
        return 1 if codice else 0
    if fai == "aggiorna":
        # passa alla versione nuova trovata dall'ultimo controllo; se Docker non riesce, si torna a quella di prima
        trovata = ((leggi_json(imp.p(*aggiornamenti.FILE)) or {}).get("moduli", {}).get(mid) or {})
        nuova, vecchia = trovata.get("ultima", ""), aggiornamenti.installata(imp, mid, m) if aggiornamenti.con_versione(m) else ""
        if not (vecchia and nuova and aggiornamenti.RE_VERSIONE.match(nuova) and aggiornamenti.piu_nuova(nuova, vecchia)):
            print(f"ERRORE: per {m['nome']} non risulta una nuova versione. Eseguire prima il controllo degli aggiornamenti.")
            return 2
        # (23/11/2026) si installa solo una versione compatibile: provata con lo stack, o passato il controllo di
        # compatibilita' (o la prova su una copia)
        c = aggiornamenti.compatibilita(imp, mid, m, nuova, s.cartella_di[mid])
        if c["esito"] != "compatibile":
            print(f"ERRORE: la {nuova} di {m['nome']} "
                  + {"non-compatibile": f"non è compatibile con lo stack ({c['perche']})",
                     "da-verificare": f"è da verificare prima di installarla ({c['perche']})"}.get(
                         c["esito"], "non ha ancora passato il controllo di compatibilità con lo stack")
                  + f": non viene installata. Resta la {vecchia}.")
            return 2
        print(f"== Aggiornamento di {m['nome']}: dalla {vecchia} alla {nuova}", flush=True)
        scelte = leggi_json(imp.p(*aggiornamenti.VERSIONI))
        scelte = scelte if isinstance(scelte, dict) else {}
        scrivi_json(imp.p(*aggiornamenti.VERSIONI), dict(scelte, **{mid: nuova}), 0o644)
        codice, _ = prepara(imp, esce, zitto=True, solo=set(installati) | {x for x in moduli_in_uso(s, imp)
                                                                            if s.moduli[x]["origine"]["uso"] == "interno"})
        # Come in una installazione: prima il file del modulo che prepara (per un modulo costruito sul server e'
        # li' che si scarica e si costruisce la versione nuova), poi l'accensione.
        non_preparato = codice or gancio("prepara")
        codice = non_preparato or accendi()
        if codice:
            scrivi_json(imp.p(*aggiornamenti.VERSIONI), dict(scelte, **{mid: vecchia}), 0o644)
            prepara(imp, esce, zitto=True, solo=set(installati))
            if sistema:
                # niente contenitori vecchi che restano accesi: si rimette la versione di prima con il suo installatore
                print(f"== Ripristino della versione {vecchia}", flush=True)
                if gancio("prepara") or accendi():
                    print(f"ERRORE: l'aggiornamento non è riuscito, e nemmeno il ripristino della versione {vecchia}: "
                          "premere \"Aggiorna l'installazione\". Il motivo è indicato qui sopra.")
                    return 1
                print(f"ERRORE: l'aggiornamento alla {nuova} non è riuscito: è stata ripristinata la versione {vecchia}, che "
                      "è in funzione. Il motivo è indicato qui sopra.")
                return 1
            if non_preparato:
                print(f"ERRORE: la preparazione della versione {nuova} non è riuscita. Nessuna modifica: "
                      f"è stata ripristinata la versione {vecchia}, che resta in funzione.")
            else:
                print(f"ERRORE: l'aggiornamento non è riuscito. È stata ripristinata la versione {vecchia}: premere \"Aggiorna l'installazione\" per riavviarla.")
            return 1
        trovata.update(installata=nuova, nuova=False)
        tutto = leggi_json(imp.p(*aggiornamenti.FILE))
        tutto["moduli"][mid] = trovata
        scrivi_json(imp.p(*aggiornamenti.FILE), tutto, 0o644)
        installati[mid] = dict(installati[mid], acceso=True)
        scrivi_json(imp.p("installati.json"), installati, 0o644)
        if gancio("dopo"):
            print(f"ERRORE: {m['nome']} è passato alla versione {nuova} ed è acceso, ma l'ultima parte dell'aggiornamento non è riuscita.")
            return 1
        annota_i_servizi(imp, s, mid)
        print("\n== In breve")
        print(f"✔ {m['nome']} è aggiornato alla versione {nuova}.")
        return 0
    if fai == "installa":
        print(f"== Installazione di {m['nome']}", flush=True)
        mancano = [s.moduli[x]["nome"] for x in m["richiede"]
                   if x in s.moduli and not e_installato(s.moduli[x], x, installati)]
        if mancano:
            print("ERRORE: prima vanno installati: " + ", ".join(mancano) + ".")
            return 2
        solo = set(installati) | {mid} | {x for x in moduli_in_uso(s, imp) if s.moduli[x]["origine"]["uso"] == "interno"}
        if mid not in installati and aggiornamenti.con_versione(m):
            # (4/12/2026) una installazione nuova parte dall'ultima versione pubblicata e assestata, se va d'accordo
            # con lo stack, altrimenti da quella di riserva scritta nella scheda (versione_per_una_installazione_nuova);
            # un modulo gia' installato resta alla sua. Per un ripristino (TAKIT_DAL_BACKUP)
            # vale la versione annotata dal backup: i dati che ci vanno dentro sono di quella.
            annotate = leggi_json(imp.p(*aggiornamenti.VERSIONI))
            dal_backup = (os.environ.get("TAKIT_DAL_BACKUP") == "1" and isinstance(annotate, dict)
                          and isinstance(annotate.get(mid), str) and aggiornamenti.RE_VERSIONE.match(annotate[mid]))
            if dal_backup:
                print(f"  versione: {annotate[mid]} (quella del backup)", flush=True)
            else:
                if os.environ.get("TAKIT_SENZA_ULTIME") != "1":
                    # i controlli di compatibilita' leggono i file che lo stack scrive per questo server (l'ingresso fa
                    # leggere il suo a Caddy): si scrivono prima di scegliere, con la versione di riserva; dopo la
                    # scelta la preparazione qui sotto li riscrive con quella giusta
                    prepara(imp, esce, zitto=True, solo=solo)
                    # la cartella dei dati del modulo nasce qui con i permessi di sempre: alcuni controlli ci annotano
                    # il codice della versione vista, e la creerebbero piu' stretta
                    os.makedirs(os.path.join(imp.dati, mid), mode=0o750, exist_ok=True)
                scelta, come = versione_per_una_installazione_nuova(imp, s, m, mid, gancio)
                print(f"  versione: {aggiornamenti.annota_una_nuova_installazione(imp, mid, m, scelta)}{come}", flush=True)
        codice, _ = prepara(imp, esce, zitto=True, solo=solo)
        if codice:
            print("ERRORE: la preparazione non è riuscita (dominio o profilo mancante).")
            return codice
        if isinstance(m.get("pacchetto"), dict) and not (leggi_json(imp.p("pacchetti.json")) or {}).get(mid):
            print(f"ERRORE: prima va caricato dalla console il file che serve: {m['pacchetto']['nome']}.")
            return 2
        presenti = leggi_segreti(imp)
        da_dare = [n for n in m.get("segreti_forniti", []) if not presenti.get(n)]
        if da_dare:
            print(f"ERRORE: prima vanno scritti in {imp.segreti} questi segreti: " + ", ".join(da_dare) + ".")
            return 2
        senza = domande_senza_risposta(imp, mid, m)
        if senza:
            print("ERRORE: prima di installare vanno dati dalla console: " + ", ".join(senza) + ".")
            return 2
        os.makedirs(os.path.join(imp.dati, mid), mode=0o750, exist_ok=True)
        print("  ✔ segreti e indirizzi pronti", flush=True)
        if gancio("prepara"):
            print(f"ERRORE: la preparazione di {m['nome']} non è riuscita: non è stato acceso nulla.")
            return 1
        sys.stdout.flush()
        codice = accendi()
        if codice:
            print(f"ERRORE: {'systemd' if sistema else 'Docker'} non è riuscito ad accendere {m['nome']} (codice {codice}).")
            return 1
        installati[mid] = {"quando": int(time.time()), "acceso": True}
        scrivi_json(imp.p("installati.json"), installati, 0o644)
        ricarica_ingresso()
        if gancio("dopo"):
            print(f"ERRORE: {m['nome']} è acceso, ma l'ultima parte dell'installazione non è riuscita.")
            return 1
        annota_i_servizi(imp, s, mid)
        avvisa_il_relay(imp)
        print("\n== In breve")
        print(f"✔ {m['nome']} è installato e acceso.")
        return 0
    if sistema:
        # spento apposta resta spento anche dopo un riavvio del server, come i contenitori fermati
        codice = systemctl("disable", "--now", *unita) if fai == "spegni" else systemctl("restart", *unita)
    else:
        codice = docker("stop" if fai == "spegni" else "restart", senza_avanzamento=True)
    if codice:
        print(f"ERRORE: {'systemd' if sistema else 'Docker'} non è riuscito (codice {codice}).")
        return 1
    installati[mid] = dict(installati[mid], acceso=fai != "spegni")
    scrivi_json(imp.p("installati.json"), installati, 0o644)
    if fai == "riavvia":
        # "Riavviato" deve voler dire "riavviato e risponde". Laboratorio, 27/11/2026: "✔ TAK Server è stato riavviato"
        # in 11 secondi, con il suo database che non era ripartito. La misura e' quella della sorveglianza.
        secondi, perche = aspetta_che_risponda(s, imp, mid)
        print("\n== In breve")
        if perche:
            print(f"ERRORE: {m['nome']} è stato riavviato, ma dopo {secondi} secondi non risponde: {perche}.")
            print("  Controllare di nuovo la sua pagina tra qualche minuto: se la situazione non cambia, preparare un rapporto per "
                  "l'assistenza (pagina Sistema) e inviarlo ai manutentori dello stack.")
            return 1
        print(f"✔ {m['nome']} è stato riavviato e risponde" + (f" (dopo circa {secondi} secondi)." if secondi >= 5 else "."))
        return 0
    print("\n== In breve")
    print(f"✔ {m['nome']} è stato spento. I suoi dati restano dove sono.")
    return 0


def annota_i_servizi(imp: Impianto, s, mid: str) -> None:
    """Installazione (o aggiornamento) riuscita fino in fondo: le impronte dei file di servizi/ con cui e' stato fatto.
    La console le confronta con quelle di adesso: se un aggiornamento dello stack li cambia, in "Da fare" c'e' "va
    aggiornata l'installazione" finche' non la si rifa'. Un'installazione che non arriva in fondo non le annota."""
    installati = leggi_installati(imp)
    if mid in installati:
        installati[mid] = dict(installati[mid], servizi=impronte_dei_servizi(s.cartella_di[mid]))
        scrivi_json(imp.p("installati.json"), installati, 0o644)


GIT = "git"


def impronte_di_allora(radice: str, relativa: str, quando: int) -> Optional[Dict[str, str]]:
    """Le impronte dei file di servizi/ di un modulo come erano quando e' stato installato l'ultima volta, per i server
    installati prima che si annotassero. Il commit su cui era lo stack a quell'ora si legge nel registro dei movimenti
    di git (reflog: ogni "git pull" ci scrive dove e' arrivato e quando); se il registro non c'e', l'ultimo commit fatto
    prima di quell'ora. I file si leggono da git. None se non si sa (allora non si dice niente: meglio un avviso in
    meno che uno sbagliato)."""
    def git(*argomenti: str) -> Optional[bytes]:
        try:
            r = subprocess.run([GIT, "-C", radice, "-c", f"safe.directory={radice}", *argomenti],
                               stdin=subprocess.DEVNULL, capture_output=True, timeout=60)
        except (OSError, subprocess.TimeoutExpired):
            return None
        return r.stdout if r.returncode == 0 else None
    commit = ""
    registro = git("log", "-g", "--date=unix", "--format=%H %gd", "HEAD")
    # dal movimento piu' recente al piu' vecchio: il primo fatto entro quell'ora e' dove stava HEAD
    for riga in (registro or b"").decode("utf-8", "replace").splitlines():
        trovato = re.match(r"^([0-9a-f]{40}) HEAD@\{(\d+)\}$", riga.strip())
        if trovato and int(trovato.group(2)) <= quando:
            commit = trovato.group(1)
            break
    if not commit:
        commit = (git("rev-list", "-1", f"--before={quando}", "HEAD") or b"").decode("utf-8", "replace").strip()
    if not re.match(r"^[0-9a-f]{40}$", commit):
        return None
    prefisso = f"{relativa}/servizi/"
    elenco = git("ls-tree", "-r", "-z", commit, "--", prefisso)
    if elenco is None:
        return None
    impronte: Dict[str, str] = {}
    for voce in elenco.split(b"\0"):
        testa, _, percorso = voce.partition(b"\t")
        pezzi = testa.split()
        if len(pezzi) != 3 or pezzi[1] != b"blob":
            continue
        relativo = percorso.decode("utf-8", "surrogateescape")
        if not relativo.startswith(prefisso):
            continue
        relativo = relativo[len(prefisso):]
        if not da_contare_nei_servizi(relativo):
            continue
        contenuto = git("cat-file", "blob", pezzi[2].decode())
        if contenuto is None:
            return None
        impronte[relativo] = ("link:" if pezzi[0] == b"120000" else "") + hashlib.sha256(contenuto).hexdigest()
    return impronte or None


def annota_le_impronte(s, imp: Impianto) -> Dict[str, int]:
    """Per i moduli installati quando lo stack non annotava i file dei servizi: le impronte di allora, ricostruite con
    git, una volta. L'ora e' quella dell'ultima installazione o, se dopo c'e' stato un aggiornamento di versione
    riuscito (rifa' anche lui l'installazione), quella dell'aggiornamento. Restituisce {modulo: quanti file}."""
    installati = leggi_installati(imp)
    dopo = ultimi_aggiornamenti(imp)
    fatte: Dict[str, int] = {}
    for mid, voce in installati.items():
        if mid not in s.moduli or "servizi" in voce or not ha_servizi(s.moduli[mid]):
            continue
        relativa = os.path.relpath(s.cartella_di[mid], imp.radice)
        if relativa.startswith(".."):
            continue                  # un modulo di un'estensione, fuori dal repository: git non lo conosce
        quando = max(int(voce.get("quando") or 0), dopo.get(mid, 0))
        impronte = impronte_di_allora(imp.radice, relativa.replace(os.sep, "/"), quando) if quando else None
        if impronte is not None:
            installati[mid] = dict(voce, servizi=impronte)
            fatte[mid] = len(impronte)
    if fatte:
        scrivi_json(imp.p("installati.json"), installati, 0o644)
    return fatte


def ultimi_aggiornamenti(imp: Impianto) -> Dict[str, int]:
    """Quando e' finito l'ultimo aggiornamento di versione riuscito di ogni modulo, dai risultati della console."""
    cartella, fine = imp.p("pubblico", "esiti"), {}
    try:
        nomi = os.listdir(cartella)
    except OSError:
        return fine
    for nome in nomi:
        e = leggi_json(os.path.join(cartella, nome))
        if (isinstance(e, dict) and e.get("azione") == "sistema-aggiorna" and e.get("codice") == 0
                and isinstance(e.get("modulo"), str) and isinstance(e.get("fine"), (int, float))):
            fine[e["modulo"]] = max(fine.get(e["modulo"], 0), int(e["fine"]))
    return fine


def rileggi_gli_indirizzi(imp: Impianto, esce: str, prova: str = "") -> int:
    """Riscrive i file dell'ingresso e del login per i moduli installati e fa ripartire l'ingresso: serve quando cambia
    l'elenco delle pagine di un modulo (un gateway aggiunto o tolto) o il nome di una pagina. Pochi secondi senza pagine.
    Con "prova" l'ingresso risponde anche a quel nome (vedi caddyfile)."""
    print("== Indirizzi dei moduli", flush=True)
    s = carica_stack(imp)
    if s.errori:
        print("ERRORE: le schede hanno errori, quindi non tocco nulla: " + s.errori[0])
        return 2
    installati = leggi_installati(imp)
    solo = set(installati) | {x for x in moduli_in_uso(s, imp) if s.moduli[x]["origine"]["uso"] == "interno"}
    codice, _ = prepara(imp, esce, zitto=True, solo=solo, prova=prova)
    if codice:
        print("ERRORE: impossibile riscrivere i file dell'ingresso e del login.")
        return codice
    if prova:
        print(f"  ✔ l'ingresso risponde anche a {prova}, in prova")
    elencate = pagine_elencate(s, imp, solo)
    print(f"  ✔ ingresso e login riscritti: {len(pagine_protette(s, imp, solo))} pagine dietro al login, di cui "
          f"{len(elencate)} dagli elenchi dei moduli")
    for p in elencate:
        print(f"    {p['ospite']}")
    ingresso = next((x for x in installati if x in s.moduli and "https" in s.moduli[x].get("offre", [])
                     and ha_servizi(s.moduli[x]) and not di_sistema(s.moduli[x])), None)
    if not ingresso:
        print("! L'ingresso non è installato: i file sono pronti, li legge quando si installa.")
        return 0
    comando = [imp.docker, "compose", "--project-name", PROGETTO, "--project-directory", esce, "--env-file", imp.segreti,
               "--env-file", os.path.join(esce, "ambiente.env"), "-f",
               os.path.join(s.cartella_di[ingresso], s.moduli[ingresso]["servizi"]["file"]), "restart"]
    try:
        r = subprocess.run(comando, capture_output=True, text=True, env=dict(os.environ, COMPOSE_IGNORE_ORPHANS="true"))
    except OSError as e:
        print(f"ERRORE: impossibile avviare Docker: {e.strerror}")
        return 127
    if r.returncode:
        print(f"ERRORE: l'ingresso non è ripartito (codice {r.returncode}). " + (r.stderr or "").strip()[-300:])
        return 1
    print("  ✔ l'ingresso è ripartito e legge gli indirizzi nuovi")
    print("\n== In breve")
    print(f"✔ Indirizzi riletti: {len(elencate)} pagine dagli elenchi dei moduli.")
    return 0


def main(argomenti=None) -> int:
    ap = argparse.ArgumentParser(description="Il motore di takit-stack.")
    ap.add_argument("comando", choices=("prepara", "accendi", "spegni", "stato", "modulo", "sistema", "indirizzi"))
    ap.add_argument("--impianto", required=True)
    ap.add_argument("--modulo", help="per 'modulo': quale modulo")
    ap.add_argument("--fai", choices=COSE_SU_UN_MODULO, help="per 'modulo': che cosa fare")
    ap.add_argument("--esce", default=None, help="la cartella in cui scrivere (se manca, quella dell'impianto)")
    ap.add_argument("--a-secco", action="store_true", help="dice che cosa farebbe, senza farlo")
    ap.add_argument("--prova", default="", help="per 'indirizzi': un nome nuovo, intero, a cui l'ingresso risponde una riga")
    a = ap.parse_args(argomenti)
    try:
        imp = leggi_impianto(a.impianto)
    except ValueError as e:
        print(f"ERRORE: {e}")
        return 2
    esce = os.path.abspath(a.esce or imp.motore)
    if a.comando == "sistema":
        return solo_il_sistema(imp, esce)
    if a.comando == "indirizzi":
        if a.prova and not (a.prova.endswith("." + imp.dominio) and
                            re.match(r"^[a-z][a-z0-9-]{0,38}[a-z0-9]$", a.prova[:-len(imp.dominio) - 1])):
            print(f"ERRORE: --prova richiede un nome completo che termina con .{imp.dominio}")
            return 2
        return rileggi_gli_indirizzi(imp, esce, a.prova)
    if a.comando == "modulo":
        if not a.modulo or not a.fai:
            print("ERRORE: servono --modulo e --fai.")
            return 2
        return su_un_modulo(imp, esce, a.modulo, a.fai)
    codice, comando = prepara(imp, esce, zitto=a.comando != "prepara" and not a.a_secco)
    if codice or a.comando == "prepara":
        return codice
    coda = {"accendi": ["up", "-d", "--remove-orphans"], "spegni": ["down"], "stato": ["ps"]}[a.comando]
    print(f"== {a.comando.capitalize()}")
    return lancia(comando + coda, a.a_secco)


if __name__ == "__main__":
    sys.exit(main())
