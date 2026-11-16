#!/usr/bin/env python3
"""Crea la scheda di un modulo nuovo, gia' scritta nel modo giusto.

Uso:
    python3 strumenti/nuovo_modulo.py meteo --nome "Meteo"
    python3 strumenti/nuovo_modulo.py meteo --nome "Meteo" --in ../mia-estensione

Senza --in il modulo nasce in questo repository. Con --in nasce in un'estensione:
una cartella a parte, fatta come questo repository, che puo' vivere dove si vuole.
La scheda creata passa gia' il controllo: poi va completata a mano.

Solo libreria standard di Python. Non tocca nessun server.
"""
import argparse
import json
import os
import sys
from typing import List, Optional

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import controlla  # noqa: E402


def scheda_nuova(mid: str, nome: str, tipo: str) -> dict:
    return {
        "formato": controlla.FORMATO,
        "id": mid,
        "nome": nome,
        "descrizione": "Da scrivere: che cosa fa questo modulo, in una o due frasi semplici.",
        "tipo": tipo,
        "stato": "previsto",
        "oggi": {"fornitore": "nessuno", "nota": "Modulo nuovo: oggi non esiste."},
        "origine": {"progetto": nome, "indirizzo": "", "licenza": "da decidere", "uso": "da-scrivere"},
        "richiede": [],
        "offre": [],
        "usa": [],
        "usa_se_presente": [],
        "indirizzi": [],
        "segreti": [],
        "dati": [],
        "controllo": {"tipo": "nessuno"},
    }


def crea(mid: str, nome: str, tipo: str, cartella: str) -> str:
    """Scrive la scheda e restituisce il percorso. Solleva ValueError se non si puo'."""
    if not controlla.RE_ID.match(mid):
        raise ValueError(f"'{mid}' non e' un nome valido: servono lettere minuscole, cifre e trattini, "
                         "da 2 a 31 caratteri, e deve iniziare con una lettera")
    if tipo not in controlla.TIPI:
        raise ValueError(f"il tipo deve essere uno tra {', '.join(controlla.TIPI)}")
    if not nome.strip():
        raise ValueError("serve un nome da mostrare, con --nome")
    dove = os.path.join(cartella, "moduli", mid)
    percorso = os.path.join(dove, "modulo.json")
    if os.path.exists(dove):
        raise ValueError(f"{dove} esiste gia': scegli un altro nome")
    scheda = scheda_nuova(mid, nome.strip(), tipo)
    errori = controlla.controlla_modulo(mid, scheda, {})
    if errori:  # non succede: e' una rete di sicurezza se il formato cambia e questo file no
        raise ValueError("la scheda nuova non passa il controllo: " + "; ".join(errori))
    os.makedirs(dove)
    with open(percorso, "w", encoding="utf-8") as f:
        json.dump(scheda, f, ensure_ascii=False, indent=2)
        f.write("\n")
    return percorso


def main(argomenti: Optional[List[str]] = None) -> int:
    qui = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    ap = argparse.ArgumentParser(description="Crea la scheda di un modulo nuovo.")
    ap.add_argument("id", help="il nome del modulo: lettere minuscole, cifre, trattini")
    ap.add_argument("--nome", required=True, help="il nome che si legge nella console")
    ap.add_argument("--tipo", default="servizio", choices=controlla.TIPI)
    ap.add_argument("--in", dest="cartella", default=qui, metavar="CARTELLA",
                    help="dove crearlo: questo repository (se non scrivi nulla) o la cartella di un'estensione")
    a = ap.parse_args(argomenti)

    try:
        percorso = crea(a.id, a.nome, a.tipo, a.cartella)
    except ValueError as e:
        print(f"ERRORE: {e}")
        return 1

    in_estensione = os.path.abspath(a.cartella) != os.path.abspath(qui)
    controllo = "python3 strumenti/controlla.py" + (f" --estensione {a.cartella}" if in_estensione else "")
    print(f"✔ Creato {percorso}")
    print("")
    print("Adesso:")
    print("  1. apri la scheda e scrivi la descrizione, che cosa offre, che cosa usa, che cosa va salvato")
    print("  2. se il modulo offre qualcosa di nuovo, aggiungi l'interfaccia in moduli/interfacce.json"
          + (" dell'estensione" if in_estensione else ""))
    print("  3. aggiungi il modulo a un profilo, oppure crea un profilo che ne estende uno")
    print(f"  4. controlla: {controllo}")
    if not in_estensione:
        print("  5. riscrivi il quadro: python3 strumenti/controlla.py --scrivi-quadro")
    print("")
    print("La guida completa e' in docs/aggiungere-un-modulo.md")
    return 0


if __name__ == "__main__":
    sys.exit(main())
