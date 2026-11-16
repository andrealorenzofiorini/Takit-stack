"""Un piccolo repository finto per le prove: schede, profili ed estensioni in cartelle temporanee."""
import json
import os
import tempfile

INTERFACCE = {
    "formato": 1,
    "interfacce": [
        {"id": "https", "nome": "HTTPS", "descrizione": "Pubblica una pagina."},
        {"id": "ldap", "nome": "LDAP", "descrizione": "Elenco utenti."},
        {"id": "posta", "nome": "Posta", "descrizione": "Email."},
        {"id": "archivio-s3", "nome": "Archivio", "descrizione": "Fuori dal server.", "esterna": True},
    ],
}


def modulo(mid, **cambi):
    base = {
        "formato": 1, "id": mid, "nome": mid.capitalize(), "descrizione": "Fa una cosa.",
        "tipo": "servizio", "stato": "previsto",
        "oggi": {"fornitore": "nessuno", "nota": "Non c'e'."},
        "origine": {"progetto": "prova", "indirizzo": "", "licenza": "GPL-3.0", "uso": "da-scrivere"},
        "richiede": [], "offre": [], "usa": [], "usa_se_presente": [],
        "indirizzi": [], "segreti": [], "dati": [],
        "controllo": {"tipo": "nessuno"},
    }
    base.update(cambi)
    return base


def profilo(pid, moduli, **cambi):
    base = {"formato": 1, "id": pid, "nome": pid, "descrizione": "Un profilo.", "stato": "bozza",
            "moduli": moduli, "esterni": []}
    base.update(cambi)
    return base


def stack_buono():
    """Tre moduli e un profilo che stanno insieme senza errori."""
    return {
        "moduli": {
            "ingresso": modulo("ingresso", offre=["https"],
                               indirizzi=[{"tipo": "porta", "valore": 443, "accesso": "pubblico"}]),
            "identita": modulo("identita", richiede=["ingresso"], offre=["ldap"], usa=["https"],
                               usa_se_presente=["posta"]),
            "copie": modulo("copie", tipo="strumento", usa=["archivio-s3"]),
        },
        "profili": {"centrale": profilo("centrale", ["ingresso", "identita", "copie"], esterni=["archivio-s3"])},
    }


def scrivi_cartella(radice, stack, interfacce=None, grezzi=None):
    """Scrive moduli, profili e (se date) interfacce dentro una cartella che esiste gia'."""
    os.makedirs(os.path.join(radice, "moduli"), exist_ok=True)
    os.makedirs(os.path.join(radice, "profili"), exist_ok=True)
    if interfacce is not None:
        with open(os.path.join(radice, "moduli", "interfacce.json"), "w", encoding="utf-8") as f:
            json.dump(interfacce, f)
    for mid, dati in stack.get("moduli", {}).items():
        os.makedirs(os.path.join(radice, "moduli", mid))
        with open(os.path.join(radice, "moduli", mid, "modulo.json"), "w", encoding="utf-8") as f:
            json.dump(dati, f)
    for pid, dati in stack.get("profili", {}).items():
        with open(os.path.join(radice, "profili", pid + ".json"), "w", encoding="utf-8") as f:
            json.dump(dati, f)
    for percorso, testo in (grezzi or {}).items():
        pieno = os.path.join(radice, percorso)
        os.makedirs(os.path.dirname(pieno), exist_ok=True)
        with open(pieno, "w", encoding="utf-8") as f:
            f.write(testo)
    return radice


def cartella_temporanea(prova):
    cartella = tempfile.TemporaryDirectory()
    prova.addCleanup(cartella.cleanup)
    return cartella.name


def scrivi_repository(prova, stack, interfacce=None, grezzi=None):
    """Un repository finto completo, cancellato a fine prova."""
    return scrivi_cartella(cartella_temporanea(prova), stack,
                           interfacce if interfacce is not None else INTERFACCE, grezzi)


def scrivi_estensione(prova, nome, stack, interfacce=None):
    """Un'estensione finta in una cartella con quel nome, cancellata a fine prova."""
    radice = os.path.join(cartella_temporanea(prova), nome)
    os.makedirs(radice)
    return scrivi_cartella(radice, stack, interfacce)
