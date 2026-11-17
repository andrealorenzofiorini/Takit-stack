#!/usr/bin/env python3
"""Scrive sul connettore della porta 8446 di CoreConfig.xml il deposito del certificato pubblico.

Come nella guida ufficiale di TAK Server (Appendice E, "Quick Connect"):
    <connector port="8446" clientAuth="false" _name="cert_https" keystore="JKS"
               keystoreFile="certs/files/letsencrypt-server-cert.jks" keystorePass="..."/>

Uso: connettore.py CoreConfig.xml     (LE_NOME e PASS_CERT arrivano dall'ambiente)
Stampa "cambiata" se ha cambiato il file. Si puo' rilanciare: guarda i valori, non com'e' scritta la riga,
perche' il TAK Server ogni tanto riscrive il file a modo suo e un confronto alla lettera lo farebbe
sembrare cambiato (e ripartire) senza motivo. Solo libreria standard.
"""
import os
import re
import sys
from xml.dom import minidom
from xml.sax.saxutils import quoteattr, unescape

RE_ATTRIBUTO = re.compile(r"""([A-Za-z_][\w.:-]*)\s*=\s*(?:"([^"]*)"|'([^']*)')""")


def attributi(voce: str) -> dict:
    """I valori scritti in una voce, tra virgolette doppie o semplici."""
    return {nome: unescape(doppie or semplici, {"&quot;": '"', "&apos;": "'"})
            for nome, doppie, semplici in RE_ATTRIBUTO.findall(voce)}


def main() -> int:
    percorso, nome, password = sys.argv[1], os.environ["LE_NOME"], os.environ["PASS_CERT"]
    voluti = {"keystore": "JKS", "keystoreFile": f"certs/files/{nome}.jks", "keystorePass": password}
    with open(percorso, encoding="utf-8") as f:
        testo = f.read()
    commenti = [m.span() for m in re.finditer(r"<!--.*?-->", testo, re.S)]
    vivi = [m for m in re.finditer(r'<connector\b[^>]*\bport="8446"[^>]*>', testo)
            if not any(a <= m.start() < b for a, b in commenti)]
    if len(vivi) != 1:
        print("ERRORE: nella configurazione non trovo il connettore della porta 8446")
        return 1
    m = vivi[0]
    adesso = attributi(m.group(0))
    if all(adesso.get(k) == v for k, v in voluti.items()):
        return 0
    voce = re.sub(r'\s+keystore(File|Pass)?\s*=\s*"[^"]*"', "", m.group(0))
    dati = "".join(f" {k}={quoteattr(v)}" for k, v in voluti.items())
    voce = re.sub(r"\s*(/?>)$", lambda x: dati + x.group(1), voce, count=1)
    testo = testo[:m.start()] + voce + testo[m.end():]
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
