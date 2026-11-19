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
                                        se i backup automatici sono spenti non fa nulla e non si lamenta)
  copie.py verifica  --impianto FILE    riapre l'ultima copia e controlla che ci sia tutto quello che le schede dichiarano
  copie.py stato     --impianto FILE    dice quando e' stata fatta l'ultima copia riuscita
  copie.py attiva    --impianto FILE    accende i backup automatici di ogni notte
  copie.py disattiva --impianto FILE    li spegne: le copie gia' fatte e le impostazioni restano

Nella console il modulo si chiama "Backup" (dal 19/11/2026; prima "Copie di sicurezza"). Dove il profilo lo mette
tra i moduli aggiuntivi si puo' spegnere: nel file dell'impianto la voce "copie" prende "attive": false.

La chiave che cifra le copie e' il segreto COPIE_CHIAVE_CIFRATURA: senza, una copia non si riapre.
Va conservata anche fuori dal server.
Solo libreria standard di Python, piu' gpg e tar.
"""
import argparse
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

import archivio_s3
import posta
from impianto import (Impianto, almeno, ambiente_azione, carica_stack, copie_attive, file_sicuro, lancia_e_segui,
                      leggi_impianto, leggi_json, leggi_segreti, moduli_in_uso, nascondi_segreti, riscrivi, scrivi,
                      scrivi_json, togli)

FILE = ("copie.json",)
RE_NOME_COPIA = re.compile(r"^takit-\d{8}-\d{6}\.tar\.gz\.gpg$")
VECCHIA_ORE = 36
ATTESA_ESPORTA = 30 * 60


def cartella_del_dato(nome: str) -> str:
    return re.sub(r"[^A-Za-z0-9._-]+", "-", nome).strip("-") or "dato"


def dati_dichiarati(s, imp: Impianto) -> List[dict]:
    """Tutti i dati che le schede dei moduli del profilo dichiarano, uno per riga."""
    voci = []
    for mid in moduli_in_uso(s, imp):
        m = s.moduli[mid]
        for d in m["dati"]:
            macchina = almeno(m, 3)
            voci.append({"modulo": mid, "nome": d["nome"], "tipo": d["tipo"], "posto": f"{mid}/{cartella_del_dato(d['nome'])}",
                         "percorso": d.get("percorso") if macchina else None,
                         "esporta": d.get("esporta") if macchina else None})
    return voci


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
                    shutil.copytree(sorgente, destinazione, symlinks=True)
                else:
                    os.makedirs(destinazione)
                    shutil.copy2(sorgente, destinazione)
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
    os.makedirs(os.path.join(lavoro, "impianto"), exist_ok=True)
    for sorgente, nome in ((imp.file, "impianto.json"), (imp.segreti, "segreti.env")):
        if sorgente and os.path.isfile(sorgente):
            shutil.copy2(sorgente, os.path.join(lavoro, "impianto", nome))
    return inventario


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


def grandezza(n: int) -> str:
    for unita in ("byte", "KB", "MB", "GB"):
        if n < 1024 or unita == "GB":
            return f"{n:.0f} {unita}" if unita == "byte" else f"{n:.1f} {unita}"
        n /= 1024
    return ""


def fai_copia(imp: Impianto, da_solo: bool = False) -> int:
    print("== Copia di sicurezza")
    if da_solo and not copie_attive(imp):
        # il giro di ogni notte: dove i backup automatici sono spenti (o mai impostati) non e' un guasto
        print("I backup automatici sono spenti su questo server: questa notte non si fa la copia.")
        return 0
    if not imp.copie:
        print("ERRORE: nel file dell'impianto manca la voce 'copie': non so dove mettere le copie.")
        return 2
    segreti = leggi_segreti(imp)
    chiave = segreti.get("COPIE_CHIAVE_CIFRATURA", "")
    if len(chiave) < 20:
        print("ERRORE: tra i segreti manca COPIE_CHIAVE_CIFRATURA (almeno 20 caratteri): senza, la copia non si cifra.")
        return 2
    s = carica_stack(imp)
    if s.errori:
        print("ERRORE: le schede hanno errori, quindi non so che cosa copiare: " + s.errori[0])
        return 2
    adesso = int(time.time())
    nome = time.strftime("takit-%Y%m%d-%H%M%S.tar.gz.gpg", time.localtime(adesso))
    os.makedirs(imp.copie["cartella"], mode=0o700, exist_ok=True)
    errore, caricata = None, ""
    with tempfile.TemporaryDirectory(dir=imp.copie["cartella"], prefix=".lavoro-") as lavoro:
        pacco = os.path.join(lavoro, "pacco")
        os.makedirs(pacco)
        inventario = raccogli(s, imp, pacco)
        mancanti = [v for v in inventario if v["stato"] == "mancante"]
        with open(os.path.join(pacco, "inventario.json"), "w", encoding="utf-8") as f:
            json.dump({"formato": 1, "quando": adesso, "profilo": imp.profilo, "dominio": imp.dominio,
                       "completa": not mancanti, "voci": inventario}, f, ensure_ascii=False, indent=1)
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
        print(f"ERRORE: non sono riuscito a cifrare la copia: {errore}")
        esito = {"quando": adesso, "riuscita": False, "completa": False, "file": "", "mancanti": [], "perche": "cifratura"}
    else:
        peso = os.path.getsize(finale)
        for vecchia in copie_presenti(imp)[:-imp.copie["tieni"]]:
            os.unlink(os.path.join(imp.copie["cartella"], vecchia))
        archivio = imp.copie.get("archivio")
        if archivio:
            try:
                archivio_s3.Archivio(dict(archivio, chiave_id=segreti.get("COPIE_ARCHIVIO_ID", ""),
                                          segreto=segreti.get("COPIE_ARCHIVIO_SEGRETO", ""))).manda(
                    archivio_s3.PREFISSO + nome, finale)
                caricata = "mandata anche fuori dal server"
            except (archivio_s3.Errore, OSError) as e:
                caricata = f"NON mandata fuori dal server: {str(e)[:200]}"
        esito = {"quando": adesso, "riuscita": True, "completa": not mancanti, "file": nome, "byte": peso,
                 "mancanti": [f"{v['modulo']}: {v['nome']} ({v['perche']})" for v in mancanti], "fuori": caricata}
    scrivi_json(imp.p(*FILE), esito, 0o644)
    print("\n== In breve")
    problemi = []
    if errore:
        problemi.append("la copia non è stata fatta (cifratura non riuscita)")
    else:
        print(f"✔ Copia {nome} fatta: {grandezza(peso)}, cifrata, in {imp.copie['cartella']}.")
        if mancanti:
            problemi.append(f"la copia è INCOMPLETA, mancano {len(mancanti)} dati: "
                            + "; ".join(f"{v['modulo']}: {v['nome']}" for v in mancanti))
        if caricata.startswith("NON"):
            problemi.append(caricata)
        elif caricata:
            print(f"✔ Copia {caricata}.")
        else:
            print("! La copia resta solo su questo server: nel file dell'impianto non c'è un archivio esterno.")
    for p in problemi:
        print(f"ERRORE: {p}")
    if problemi and imp.posta:
        dettagli = "\n".join("- " + x for x in esito.get("mancanti", []))
        riuscito, come = posta.manda(imp, f"takit {imp.dominio or ''}: copia di sicurezza da guardare".replace("  ", " "),
                                     "\n".join(problemi) + ("\n\n" + dettagli if dettagli else "") + "\n", segreti)
        print(("✔ avviso mandato: " if riuscito else "! avviso non mandato: ") + come)
    return 1 if problemi else 0


def verifica(imp: Impianto) -> int:
    """La prova del nove: riapre l'ultima copia e controlla che ci sia ogni dato che le schede dichiarano."""
    print("== Verifica dell'ultima copia")
    presenti = copie_presenti(imp) if imp.copie else []
    if not presenti:
        print("ERRORE: non c'è nessuna copia da verificare.")
        return 1
    chiave = leggi_segreti(imp).get("COPIE_CHIAVE_CIFRATURA", "")
    s = carica_stack(imp)
    if s.errori:
        print("ERRORE: le schede hanno errori: " + s.errori[0])
        return 2
    ultima = presenti[-1]
    problemi = []
    with tempfile.TemporaryDirectory(dir=imp.copie["cartella"], prefix=".verifica-") as lavoro:
        tar = os.path.join(lavoro, "pacco.tar.gz")
        errore = apri(os.path.join(imp.copie["cartella"], ultima), tar, chiave)
        if errore:
            print(f"ERRORE: la copia {ultima} non si riapre con la chiave di questo server: {errore[-160:]}")
            return 1
        dentro = os.path.join(lavoro, "dentro")
        with tarfile.open(tar, "r:gz") as t:
            try:
                t.extractall(dentro, filter="data")
            except TypeError:      # Python piu' vecchio di 3.12
                t.extractall(dentro)
        inventario = leggi_json(os.path.join(dentro, "inventario.json")) or {}
        voci = {v.get("posto"): v for v in inventario.get("voci", []) if isinstance(v, dict)}
        for v in dati_dichiarati(s, imp):
            posto = os.path.join(dentro, v["posto"])
            scritta = voci.get(v["posto"], {})
            quanti, byte = _peso(posto) if os.path.exists(posto) else (0, 0)
            if not os.path.exists(posto) or quanti == 0:
                problemi.append(f"{v['modulo']}: {v['nome']}")
                print(f"  ! {v['modulo']}: {v['nome']} NON c'è nella copia" + (f" ({scritta['perche']})" if scritta.get("perche") else ""))
            elif (quanti, byte) != (scritta.get("file"), scritta.get("byte")):
                problemi.append(f"{v['modulo']}: {v['nome']} (diverso dall'inventario)")
                print(f"  ! {v['modulo']}: {v['nome']} non corrisponde all'inventario")
            else:
                print(f"  ✔ {v['modulo']}: {v['nome']} ({quanti} file, {grandezza(byte)})")
        for nome in ("impianto/impianto.json", "impianto/segreti.env"):
            if not os.path.isfile(os.path.join(dentro, nome)):
                print(f"  ! {nome} non c'è nella copia")
    print("\n== In breve")
    if problemi:
        print(f"ERRORE: nella copia {ultima} mancano {len(problemi)} dati dichiarati dalle schede: " + "; ".join(problemi))
        return 1
    print(f"✔ La copia {ultima} si riapre e contiene tutti i dati che le schede dichiarano.")
    return 0


def stato(imp: Impianto) -> int:
    """Il controllo del modulo copie: l'ultima copia e' riuscita, completa e recente?"""
    ultimo = leggi_json(imp.p(*FILE))
    if not isinstance(ultimo, dict) or not ultimo.get("quando"):
        print("nessuna copia fatta finora")
        return 1
    ore = (int(time.time()) - int(ultimo["quando"])) // 3600
    if not ultimo.get("riuscita"):
        print("l'ultima copia non è riuscita")
        return 1
    if not ultimo.get("completa"):
        print(f"l'ultima copia è incompleta: mancano {len(ultimo.get('mancanti', []))} dati")
        return 1
    if str(ultimo.get("fuori", "")).startswith("NON"):
        print("l'ultima copia non è arrivata fuori dal server")
        return 1
    print(f"ultima copia completa {ore} ore fa")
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
            print("✔ I backup automatici erano già spenti: non c'era niente da cambiare.")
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
        print(f"ERRORE: non sono riuscito a cambiare il file dell'impianto: {str(e)[:200]}. Non ho cambiato niente.")
        return 1
    if accese:
        print("✔ I backup automatici " + ("erano già accesi." if erano_accese else "sono accesi.")
              + f" Ogni notte lo stack copia i dati dei moduli, cifrati, in {voce['cartella']}.")
        if not voce.get("archivio"):
            print("! Le copie restano solo su questo server: se si rompe il disco si perdono anche loro. "
                  "L'archivio fuori dal server non è ancora impostato.")
        if not erano_accese:
            print("  Per avere subito il primo, premi \"Fai un backup adesso\".")
    else:
        print("✔ I backup automatici " + ("sono spenti: da questa notte lo stack non copia più i dati dei moduli."
                                           if erano_accese else "erano già spenti."))
        print(f"  Le copie già fatte restano in {voce['cartella']}. \"Fai un backup adesso\" funziona ancora, a mano.")
        print("! Senza backup, se il disco di questo server si rompe si perdono utenti, certificati e dati dei moduli: "
              "tutti i telefoni andrebbero arruolati da capo.")
    return 0


def main(argomenti=None) -> int:
    ap = argparse.ArgumentParser(description="Copie di sicurezza dello stack.")
    ap.add_argument("comando", choices=("copia", "verifica", "stato", "attiva", "disattiva"))
    ap.add_argument("--impianto", required=True)
    ap.add_argument("--da-solo", action="store_true",
                    help="e' il giro di ogni notte: se i backup automatici sono spenti non fa nulla")
    a = ap.parse_args(argomenti)
    try:
        imp = leggi_impianto(a.impianto)
    except ValueError as e:
        print(f"ERRORE: {e}")
        return 2
    if a.comando in ("attiva", "disattiva"):
        return accendi_o_spegni(a.impianto, imp, a.comando == "attiva")
    if a.comando == "copia":
        return fai_copia(imp, a.da_solo)
    return {"verifica": verifica, "stato": stato}[a.comando](imp)


if __name__ == "__main__":
    sys.exit(main())
