#!/usr/bin/env python3
"""Scrive in CoreConfig.xml da dove il TAK Server legge utenti e gruppi: l'elenco (LDAP) del login.

La guida ufficiale (9.6 "Group Assignment using Client Certificates", 9.7.2 "Active Directory (AD) / LDAP")
dice che cosa serve: indirizzo, come si scrive il nome di un utente, e un utente di servizio per trovare i
gruppi di chi si presenta con il certificato. I valori per l'elenco di Authentik non stanno nella guida:
sono quelli che documenta TAK Portal, il programma che poi gestisce utenti e gruppi
(docs/authentik-tak-server.md del suo repository). Qui si scrivono uguali, perche' TAK Portal ci conta:
  - voce <auth>: nome e password si controllano sull'elenco (default="ldap"); i gruppi di chi entra con il
    certificato si leggono dall'elenco e si tengono in memoria (x509groups, x509useGroupCache, con i gruppi
    attivi in partenza), che e' quello che permette a TAK Portal di accendere e spegnere i canali; chi non ha
    gruppi non finisce nel gruppo di tutti (x509addAnonymous="false"); un certificato revocato non entra
    (x509checkRevocation), che e' quello che rende vera la revoca fatta da TAK Portal;
  - voce <ldap>: solo i gruppi che iniziano con tak_ diventano canali, e il canale prende il nome senza
    "tak_"; utente di servizio adm_ldapservice; dove stanno utenti e gruppi e con quale attributo si chiamano.
L'unica differenza e' l'indirizzo, che qui e' il nome del contenitore dell'elenco dentro lo stack. Lo stile
"DS" (un elenco che non e' Active Directory) e' quello dell'esempio "OpenLDAP" del file ufficiale.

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
        "serviceAccountDN": "cn=adm_ldapservice,ou=users," + BASE,
        "serviceAccountCredential": password,
        "groupBaseRDN": "ou=groups," + BASE,
        "userBaseRDN": "ou=users," + BASE,
        "dnAttributeName": "DN",
        "nameAttr": "CN",
    }


# quello che deve dire la voce <auth>; gli altri suoi valori, se ci sono, restano
AUTH = {
    "default": "ldap",
    "x509groups": "true",
    "x509addAnonymous": "false",
    "x509useGroupCache": "true",
    "x509useGroupCacheDefaultActive": "true",
    "x509checkRevocation": "true",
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
    adesso = attributi(apre.group(0))
    if any(adesso.get(k) != v for k, v in AUTH.items()):
        voce = apre.group(0)
        for k, v in AUTH.items():
            if adesso.get(k) == v:
                continue
            if k in adesso:
                voce = re.sub(r'(\s' + k + r"""\s*=\s*)(?:"[^"]*"|'[^']*')""", lambda x: f'{x.group(1)}"{v}"', voce, count=1)
            else:
                voce = voce[:-1].rstrip() + f' {k}="{v}">'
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
