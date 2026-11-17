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
import json
import os
import secrets
import subprocess
import sys
import time
from typing import Dict, List, Tuple

import aggiornamenti
import piano
from impianto import (Impianto, almeno, ambiente_delle_risposte, carica_stack, domande_senza_risposta, e_installato,
                      file_sicuro, ha_servizi, leggi_impianto, leggi_installati, leggi_json, leggi_segreti,
                      moduli_in_uso, risposte_del_modulo, scrivi, scrivi_json)

PROGETTO = "takit"
INTESTAZIONI_LOGIN = ("X-Authentik-Username", "X-Authentik-Groups", "X-Authentik-Email", "X-Authentik-Name",
                      "X-Authentik-Uid")


def ordine_di_accensione(s, imp: Impianto) -> List[str]:
    return piano.ordine(moduli_in_uso(s, imp), s.moduli)


def con_servizi(s, mid: str) -> bool:
    m = s.moduli[mid]
    return almeno(m, 3) and isinstance(m.get("servizi"), dict)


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
        scrivi(imp.segreti, vecchio + "".join(f"{n}={secrets.token_urlsafe(36)}\n" for n in creati), 0o600)
    return creati, sorted(set(da_dare))


def caddyfile(s, imp: Impianto, solo=None) -> Tuple[str, List[str]]:
    """Il file dell'ingresso: un blocco per ogni sottodominio che dice a quale porta locale mandare.

    Con "solo" si pubblicano soltanto gli indirizzi di quei moduli (quelli installati).
    Restituisce (testo, cose da sapere)."""
    note: List[str] = []
    porta_login = next((s.moduli[m]["servizi"]["accesso_protetto"] for m in moduli_in_uso(s, imp)
                        if con_servizi(s, m) and "accesso_protetto" in s.moduli[m]["servizi"]
                        and (solo is None or m in solo)), None)
    r = ["# Scritto dal motore di takit-stack leggendo le schede dei moduli. Non modificare a mano:",
         "# alla prossima preparazione viene riscritto.", "",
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
            nome = f"{i['valore']}.{imp.dominio}"
            porta = i.get("porta_locale") if almeno(m, 3) else None
            if not porta:
                note.append(f"{nome} ({m['nome']}): la scheda non dice ancora a quale porta mandare, non lo pubblico")
                continue
            if i["accesso"] == "certificato":
                note.append(f"{nome} ({m['nome']}): si entra con il certificato, non passa dall'ingresso")
                continue
            r += [f"# {m['nome']}", f"{nome} {{"]
            if i["accesso"] in ("login", "login-amministratori"):
                if not porta_login:
                    note.append(f"{nome} ({m['nome']}): chiede il login ma nessun modulo acceso lo offre, non lo pubblico")
                    r = r[:-2]
                    continue
                # "route" tiene l'ordine scritto: prima si toglie quello che manda il browser, poi si chiede al login
                r += ["\troute {"] + [f"\t\trequest_header -{h}" for h in INTESTAZIONI_LOGIN] + [
                    f"\t\treverse_proxy /outpost.goauthentik.io/* http://127.0.0.1:{porta_login}",
                    f"\t\tforward_auth http://127.0.0.1:{porta_login} {{",
                    "\t\t\turi /outpost.goauthentik.io/auth/caddy",
                    "\t\t\tcopy_headers " + " ".join(INTESTAZIONI_LOGIN),
                    "\t\t\ttrusted_proxies private_ranges",
                    "\t\t}",
                    f"\t\treverse_proxy 127.0.0.1:{porta}",
                    "\t}"]
                if i["accesso"] == "login-amministratori":
                    note.append(f"{nome} ({m['nome']}): che entrino solo gli amministratori va impostato nel login (Authentik)")
            else:
                r.append(f"\treverse_proxy 127.0.0.1:{porta}")
            r += ["}", ""]
    return "\n".join(r), note


def comando_compose(s, imp: Impianto, esce: str) -> Tuple[List[str], List[str], List[str]]:
    """Il comando Docker Compose di tutto il progetto. Restituisce (comando, moduli dentro, moduli senza servizi)."""
    dentro = [m for m in ordine_di_accensione(s, imp) if con_servizi(s, m)]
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
    if imp.posta:
        voci.update(TAKIT_POSTA_SERVER=imp.posta["server"], TAKIT_POSTA_PORTA=str(imp.posta["porta"]),
                    TAKIT_POSTA_MITTENTE=imp.posta["mittente"])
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
ExecStart={py} {imp.radice}/strumenti/copie.py copia --impianto {file}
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
    }


def prepara(imp: Impianto, esce: str, zitto: bool = False, solo=None) -> Tuple[int, List[str]]:
    """Scrive in una cartella tutto quello che serve per accendere. Restituisce (codice, comando compose)."""
    dici = (lambda *a: None) if zitto else print
    dici("== Preparazione")
    s = carica_stack(imp)
    if s.errori:
        dici("ERRORE: le schede hanno errori, quindi non preparo nulla: " + s.errori[0])
        return 2, []
    if imp.profilo not in s.effettivi:
        dici(f"ERRORE: il profilo {imp.profilo} non esiste.")
        return 2, []
    if not imp.dominio:
        dici("ERRORE: nel file dell'impianto manca il dominio: senza, non so che indirizzi pubblicare.")
        return 2, []
    creati, da_dare = prepara_segreti(s, imp)
    comando, dentro, fuori = comando_compose(s, imp, esce)
    testo_ingresso, note = caddyfile(s, imp, solo)
    scrivi(os.path.join(esce, "Caddyfile"), testo_ingresso, 0o644)
    scrivi(os.path.join(esce, "ambiente.env"), ambiente(imp, esce, s), 0o644)
    scrivi(os.path.join(esce, "comando.json"), json.dumps(comando, indent=1), 0o644)
    for nome, testo in unita_di_sistema(imp).items():
        scrivi(os.path.join(esce, "systemd", nome), testo, 0o644)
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
        print(f"ERRORE: non riesco a lanciare Docker: {e.strerror}")
        return 127


COSE_SU_UN_MODULO = ("installa", "spegni", "riavvia", "registro", "aggiorna")


def su_un_modulo(imp: Impianto, esce: str, mid: str, fai: str) -> int:
    """Installa, spegne, riavvia un solo modulo, o ne mostra il registro. Gli altri moduli non vengono toccati."""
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
    base = [imp.docker, "compose", "--project-name", PROGETTO, "--project-directory", esce,
            "--env-file", imp.segreti, "--env-file", os.path.join(esce, "ambiente.env"),
            "-f", os.path.join(s.cartella_di[mid], m["servizi"]["file"])]

    def docker(*coda: str) -> int:
        try:
            return subprocess.run(base + list(coda)).returncode
        except OSError as e:
            print(f"ERRORE: non riesco a lanciare Docker: {e.strerror}")
            return 127

    def gancio(quale: str) -> int:
        """Lancia, se la scheda lo prevede, il file del modulo da eseguire prima ("prepara") o dopo ("dopo")
        l'accensione: e' li' che un modulo fa quello che Docker Compose da solo non sa fare."""
        file = m["servizi"].get(quale)
        if not file:
            return 0
        percorso, perche = file_sicuro(s.cartella_di[mid], file)
        if perche:
            print(f"ERRORE: {perche}.")
            return 2
        ambiente = {"PATH": "/usr/local/sbin:/usr/local/bin:/usr/sbin:/usr/bin:/sbin:/bin", "LANG": "C.UTF-8",
                    "LC_ALL": "C.UTF-8", "HOME": os.environ.get("HOME") or "/root", "TAKIT_RADICE": imp.radice,
                    "TAKIT_DATI": imp.dati, "TAKIT_SEGRETI": imp.segreti, "TAKIT_DOMINIO": imp.dominio,
                    "TAKIT_MOTORE": esce, "TAKIT_MODULO": mid, "TAKIT_DOCKER": imp.docker}
        ambiente.update(ambiente_delle_risposte(risposte_del_modulo(imp, mid)))
        caricato = (leggi_json(imp.p("pacchetti.json")) or {}).get(mid)
        if isinstance(caricato, dict) and isinstance(caricato.get("nome"), str):
            ambiente["TAKIT_PACCHETTO"] = os.path.join(imp.dati, mid, "pacchetto", caricato["nome"])
        sys.stdout.flush()
        try:
            return subprocess.run(["/bin/bash", percorso], cwd=s.cartella_di[mid], env=ambiente).returncode
        except OSError as e:
            print(f"ERRORE: non riesco a lanciare {file}: {e.strerror}")
            return 127

    def ricarica_ingresso() -> None:
        """L'ingresso rilegge il suo file: cosi' gli indirizzi seguono i moduli installati."""
        ingresso = next((x for x in installati if x != mid and "https" in s.moduli.get(x, {}).get("offre", [])), None)
        if ingresso and ha_servizi(s.moduli[ingresso]):
            file = os.path.join(s.cartella_di[ingresso], s.moduli[ingresso]["servizi"]["file"])
            subprocess.run(base[:-1] + [file, "restart"], capture_output=True)

    if fai == "registro":
        print(f"== Registro di {m['nome']}", flush=True)
        return docker("logs", "--tail", "80", "--no-color")
    if fai != "installa" and mid not in installati:
        print(f"ERRORE: {m['nome']} non è installato.")
        return 2
    if fai == "aggiorna":
        # passa alla versione nuova trovata dall'ultimo controllo; se Docker non riesce, si torna a quella di prima
        trovata = ((leggi_json(imp.p(*aggiornamenti.FILE)) or {}).get("moduli", {}).get(mid) or {})
        nuova, vecchia = trovata.get("ultima", ""), aggiornamenti.installata(imp, mid, m) if aggiornamenti.con_versione(m) else ""
        if not (vecchia and nuova and aggiornamenti.RE_VERSIONE.match(nuova) and aggiornamenti.piu_nuova(nuova, vecchia)):
            print(f"ERRORE: per {m['nome']} non risulta una versione nuova. Lancia prima il controllo degli aggiornamenti.")
            return 2
        print(f"== Aggiornamento di {m['nome']}: dalla {vecchia} alla {nuova}", flush=True)
        scelte = leggi_json(imp.p(*aggiornamenti.VERSIONI))
        scelte = scelte if isinstance(scelte, dict) else {}
        scrivi_json(imp.p(*aggiornamenti.VERSIONI), dict(scelte, **{mid: nuova}), 0o644)
        codice, _ = prepara(imp, esce, zitto=True, solo=set(installati) | {x for x in moduli_in_uso(s, imp)
                                                                            if s.moduli[x]["origine"]["uso"] == "interno"})
        codice = codice or docker("up", "-d")
        if codice:
            scrivi_json(imp.p(*aggiornamenti.VERSIONI), dict(scelte, **{mid: vecchia}), 0o644)
            prepara(imp, esce, zitto=True, solo=set(installati))
            print(f"ERRORE: l'aggiornamento non è riuscito. È stata rimessa la versione {vecchia}: premi \"Aggiorna l'installazione\" per riaccenderla.")
            return 1
        trovata.update(installata=nuova, nuova=False)
        tutto = leggi_json(imp.p(*aggiornamenti.FILE))
        tutto["moduli"][mid] = trovata
        scrivi_json(imp.p(*aggiornamenti.FILE), tutto, 0o644)
        installati[mid] = dict(installati[mid], acceso=True)
        scrivi_json(imp.p("installati.json"), installati, 0o644)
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
        codice = docker("up", "-d")
        if codice:
            print(f"ERRORE: Docker non è riuscito ad accendere {m['nome']} (codice {codice}).")
            return 1
        installati[mid] = {"quando": int(time.time()), "acceso": True}
        scrivi_json(imp.p("installati.json"), installati, 0o644)
        ricarica_ingresso()
        if gancio("dopo"):
            print(f"ERRORE: {m['nome']} è acceso, ma l'ultima parte dell'installazione non è riuscita.")
            return 1
        print("\n== In breve")
        print(f"✔ {m['nome']} è installato e acceso.")
        return 0
    codice = docker("stop" if fai == "spegni" else "restart")
    if codice:
        print(f"ERRORE: Docker non è riuscito (codice {codice}).")
        return 1
    installati[mid] = dict(installati[mid], acceso=fai != "spegni")
    scrivi_json(imp.p("installati.json"), installati, 0o644)
    print("\n== In breve")
    print(f"✔ {m['nome']} è stato " + ("spento. I suoi dati restano dove sono." if fai == "spegni" else "riavviato."))
    return 0


def main(argomenti=None) -> int:
    ap = argparse.ArgumentParser(description="Il motore di takit-stack.")
    ap.add_argument("comando", choices=("prepara", "accendi", "spegni", "stato", "modulo"))
    ap.add_argument("--impianto", required=True)
    ap.add_argument("--modulo", help="per 'modulo': quale modulo")
    ap.add_argument("--fai", choices=COSE_SU_UN_MODULO, help="per 'modulo': che cosa fare")
    ap.add_argument("--esce", default=None, help="la cartella in cui scrivere (se manca, quella dell'impianto)")
    ap.add_argument("--a-secco", action="store_true", help="dice che cosa farebbe, senza farlo")
    a = ap.parse_args(argomenti)
    try:
        imp = leggi_impianto(a.impianto)
    except ValueError as e:
        print(f"ERRORE: {e}")
        return 2
    esce = os.path.abspath(a.esce or imp.motore)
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
