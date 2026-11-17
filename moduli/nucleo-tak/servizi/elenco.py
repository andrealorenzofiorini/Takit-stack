#!/usr/bin/env python3
"""Scrive in CoreConfig.xml da dove il TAK Server legge utenti e gruppi: l'elenco (LDAP) del login.

Segue la guida ufficiale (9.6 "Group Assignment using Client Certificates", 9.7.2 "Active Directory (AD) /
LDAP") e l'esempio "OpenLDAP" del file di configurazione ufficiale: indirizzo, come si scrive il nome di un
utente, ogni quanto rileggere, stile "DS" (un elenco che non e' Active Directory), e l'utente di servizio che
la guida chiede per trovare i gruppi di chi si presenta con il certificato. In piu', per questo elenco:
  - solo i gruppi che iniziano con tak_ diventano canali, e il canale prende il nome senza "tak_";
  - dove stanno utenti e gruppi, per le pagine del TAK Server che li elencano.
Nella voce <auth> cambia una cosa sola: default="ldap", cioe' nome e password si controllano sull'elenco.

Uso: elenco.py CoreConfig.xml     (PASS_ELENCO arriva dall'ambiente)
Stampa "cambiata" se ha cambiato il file. Guarda i valori, non com'e' scritta la riga: il TAK Server ogni
tanto riscrive il file a modo suo. Solo libreria standard.
"""
import os
import re
import sys
from xml.dom import minidom
from xml.sax.saxutils import quoteattr, unescape

BASE = "dc=takldap"
RE_ATTRIBUTO = re.compile(r"""([A-Za-z_][\w.:-]*)\s*=\s*(?:"([^"]*)"|'([^']*)')""")


def attributi(voce: str) -> dict:
    """I valori scritti in una voce, tra virgolette doppie o semplici."""
    return {nome: unescape(doppie or semplici, {"&quot;": '"', "&apos;": "'"})
            for nome, doppie, semplici in RE_ATTRIBUTO.findall(voce)}


def voluti(password: str) -> dict:
    return {
        "url": "ldap://takit-elenco:3389",
        "userstring": "cn={username},ou=users," + BASE,
        "updateinterval": "60",
        "style": "DS",
        "groupprefix": "cn=tak_",
        "groupNameExtractorRegex": "cn=tak_(.*?)(?:,|$)",
        "serviceAccountDN": "cn=takit-elenco,ou=users," + BASE,
        "serviceAccountCredential": password,
        "groupBaseRDN": "ou=groups," + BASE,
        "userBaseRDN": "ou=users," + BASE,
    }


def main() -> int:
    percorso, password = sys.argv[1], os.environ["PASS_ELENCO"]
    if not password:
        print("ERRORE: manca la password dell'utente di servizio dell'elenco")
        return 1
    with open(percorso, encoding="utf-8") as f:
        testo = prima = f.read()
    commenti = [m.span() for m in re.finditer(r"<!--.*?-->", testo, re.S)]

    def vivi(regola, da=0, fino=None):
        fino = len(testo) if fino is None else fino
        return [m for m in re.finditer(regola, testo, re.S)
                if da <= m.start() < fino and not any(a <= m.start() < b for a, b in commenti)]

    aperture = vivi(r"<auth\b[^>]*>")
    if len(aperture) != 1 or aperture[0].group(0).endswith("/>"):
        print("ERRORE: nella configurazione non trovo la voce <auth> fatta come nell'esempio ufficiale")
        return 1
    apre = aperture[0]
    chiude = testo.find("</auth>", apre.end())
    if chiude < 0:
        print("ERRORE: nella configurazione la voce <auth> non si chiude")
        return 1
    elenchi = vivi(r"<ldap\b[^>]*>", apre.end(), chiude)
    if len(elenchi) > 1 or (elenchi and not elenchi[0].group(0).endswith("/>")):
        # scritta a mano, con dentro altre voci: non e' quella dello stack
        print("ERRORE: nella configurazione c'è già una voce <ldap> fatta in un altro modo: non la tocco")
        return 1
    vuole = voluti(password)
    nuova = "<ldap" + "".join(f" {k}={quoteattr(v)}" for k, v in vuole.items()) + "/>"
    # dal fondo verso l'inizio, cosi' le posizioni trovate restano giuste
    if elenchi:
        if attributi(elenchi[0].group(0)) != vuole:
            m = elenchi[0]
            testo = testo[:m.start()] + nuova + testo[m.end():]
    else:
        # per lo schema del file l'elenco viene prima della voce <File>: subito dopo l'apertura di <auth>
        testo = testo[:apre.end()] + "\n        " + nuova + testo[apre.end():]
    if attributi(apre.group(0)).get("default") != "ldap":
        voce = apre.group(0)
        if re.search(r'\sdefault\s*=\s*"[^"]*"', voce):
            voce = re.sub(r'(\sdefault\s*=\s*)"[^"]*"', r'\1"ldap"', voce, count=1)
        else:
            voce = voce[:-1] + ' default="ldap">'
        testo = testo[:apre.start()] + voce + testo[apre.end():]
    if testo == prima:
        return 0
    try:
        minidom.parseString(testo.encode("utf-8"))
    except Exception as e:      # meglio non scrivere niente che scrivere un file che il server non legge
        print(f"ERRORE: la configurazione cambiata non sarebbe più un file valido ({e}): non la scrivo")
        return 1
    with open(percorso + ".nuovo", "w", encoding="utf-8") as f:
        f.write(testo)
    os.replace(percorso + ".nuovo", percorso)
    print("cambiata")
    return 0


if __name__ == "__main__":
    sys.exit(main())
