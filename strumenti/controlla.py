#!/usr/bin/env python3
"""Controlla le schede dei moduli e i profili di takit-stack.

Legge moduli/interfacce.json, moduli/<id>/modulo.json e profili/<id>.json e dice
se sono scritti bene e se stanno insieme: ogni modulo trova quello che richiede,
ogni interfaccia usata e' offerta da qualcuno, nessun indirizzo e' usato due volte.

Lo stack si allarga con le estensioni: cartelle fatte come questo repository
(moduli/, profili/) che vivono altrove e aggiungono moduli, interfacce e profili
senza che qui si tocchi nulla.

Uso:
    python3 strumenti/controlla.py                         controlla tutto
    python3 strumenti/controlla.py --estensione CARTELLA   controlla anche un'estensione (si puo' ripetere)
    python3 strumenti/controlla.py --quadro                stampa il quadro dei moduli
    python3 strumenti/controlla.py --scrivi-quadro         riscrive docs/quadro.md
    python3 strumenti/controlla.py --verifica-quadro       errore se docs/quadro.md non e' aggiornato

Solo libreria standard di Python. Non tocca nessun server.
"""
import argparse
import json
import os
import re
import sys
from typing import Dict, List, Optional, Tuple

FORMATO = 1
TIPI = ("servizio", "strumento", "esterno")
STATI_MODULO = ("previsto", "in-lavorazione", "pronto")
STATI_PROFILO = ("bozza", "previsto", "in-lavorazione", "pronto")
FORNITORI = ("infra-TAK", "takit", "esterno", "nessuno")
USI = ("immagine-ufficiale", "pacchetto-ufficiale", "richiamato", "servizio-esterno", "da-scrivere")
ACCESSI = ("pubblico", "login", "login-amministratori", "certificato", "chiave-ssh")
TIPI_INDIRIZZO = ("sottodominio", "porta")
TIPI_CONTROLLO = ("tcp", "http", "stato", "nessuno")
TIPI_DATI = ("database", "cartella", "file")
LICENZE_APERTE = ("da verificare", "da decidere")

RE_ID = re.compile(r"^[a-z][a-z0-9-]{1,30}$")
RE_SEGRETO = re.compile(r"^[A-Z][A-Z0-9_]{2,40}$")
RE_SOTTODOMINIO = re.compile(r"^[a-z][a-z0-9-]{0,30}$")

CHIAVI_MODULO = {
    "formato": int, "id": str, "nome": str, "descrizione": str, "tipo": str, "stato": str,
    "oggi": dict, "origine": dict, "richiede": list, "offre": list, "usa": list,
    "usa_se_presente": list, "indirizzi": list, "segreti": list, "dati": list, "controllo": dict,
}
CHIAVI_PROFILO = {
    "formato": int, "id": str, "nome": str, "descrizione": str, "stato": str,
    "moduli": list, "esterni": list,
}
CHIAVI_PROFILO_FACOLTATIVE = ("estende", "domande_aperte")
PREFISSO_LIBERO = "x-"  # le voci che iniziano cosi' sono del modulo: non vengono mai interpretate


class Stack:
    """Tutto quello che e' stato letto: il repository e le eventuali estensioni."""

    def __init__(self) -> None:
        self.interfacce: Dict[str, dict] = {}
        self.moduli: Dict[str, dict] = {}
        self.profili: Dict[str, dict] = {}
        self.errori: List[str] = []
        self.avvisi: List[str] = []
        # da dove viene ogni cosa: "" = questo repository, altrimenti il nome dell'estensione
        self.estensione_di: Dict[str, str] = {}
        self.estensione_del_profilo: Dict[str, str] = {}
        self.dove_modulo: Dict[str, str] = {}
        self.dove_profilo: Dict[str, str] = {}
        # per ogni profilo, i moduli e i servizi esterni contando anche quelli del profilo che estende
        self.effettivi: Dict[str, Tuple[List[str], List[str]]] = {}


def leggi_json(percorso: str) -> Tuple[Optional[object], Optional[str]]:
    try:
        with open(percorso, encoding="utf-8") as f:
            return json.load(f), None
    except FileNotFoundError:
        return None, "manca"
    except (OSError, ValueError) as e:
        return None, f"non si legge: {e}"


def _dove(etichetta: str, percorso: str) -> str:
    return f"[{etichetta}] {percorso}" if etichetta else percorso


def _tipi_giusti(dove: str, dati: dict, attese: dict) -> List[str]:
    errori = []
    for chiave, tipo in attese.items():
        if chiave not in dati:
            errori.append(f"{dove}: manca '{chiave}'")
        elif not isinstance(dati[chiave], tipo) or isinstance(dati[chiave], bool):
            errori.append(f"{dove}: '{chiave}' deve essere {tipo.__name__}")
    return errori


def _elenco_di_id(dove: str, nome: str, valore) -> List[str]:
    errori = []
    if not isinstance(valore, list):
        return errori  # gia' segnalato dal controllo dei tipi
    visti = set()
    for v in valore:
        if not isinstance(v, str) or not RE_ID.match(v):
            errori.append(f"{dove}: in '{nome}' la voce {v!r} non e' un nome valido")
        elif v in visti:
            errori.append(f"{dove}: in '{nome}' la voce '{v}' e' ripetuta")
        visti.add(v)
    return errori


def _voci_sconosciute(dove: str, dati: dict, note: Tuple[str, ...]) -> List[str]:
    """Le voci che il formato non conosce: non sono errori, ma un errore di battitura si vede cosi'."""
    return [f"{dove}: voce '{k}' non prevista dal formato {FORMATO}, ignorata"
            for k in sorted(dati) if k not in note and not k.startswith(PREFISSO_LIBERO)]


def controlla_interfacce(dati, dove: str = "moduli/interfacce.json") -> Tuple[Dict[str, dict], List[str]]:
    if not isinstance(dati, dict) or not isinstance(dati.get("interfacce"), list):
        return {}, [f"{dove}: deve contenere un elenco 'interfacce'"]
    errori: List[str] = []
    if dati.get("formato") != FORMATO:
        errori.append(f"{dove}: 'formato' deve essere {FORMATO}")
    trovate: Dict[str, dict] = {}
    for voce in dati["interfacce"]:
        if not isinstance(voce, dict) or not isinstance(voce.get("id"), str) or not RE_ID.match(voce["id"]):
            errori.append(f"{dove}: una voce non ha un 'id' valido")
            continue
        iid = voce["id"]
        if iid in trovate:
            errori.append(f"{dove}: l'interfaccia '{iid}' e' scritta due volte")
        for chiave in ("nome", "descrizione"):
            if not isinstance(voce.get(chiave), str) or not voce[chiave].strip():
                errori.append(f"{dove}: all'interfaccia '{iid}' manca '{chiave}'")
        if "esterna" in voce and not isinstance(voce["esterna"], bool):
            errori.append(f"{dove}: nell'interfaccia '{iid}' 'esterna' deve essere true o false")
        trovate[iid] = voce
    return trovate, errori


def controlla_modulo(cartella: str, m, interfacce: Dict[str, dict], dove: Optional[str] = None) -> List[str]:
    """Controlla una scheda da sola: forma, valori ammessi, interfacce note."""
    dove = dove or f"moduli/{cartella}/modulo.json"
    if not isinstance(m, dict):
        return [f"{dove}: deve essere un oggetto JSON"]
    errori = _tipi_giusti(dove, m, CHIAVI_MODULO)
    if errori:
        return errori
    if m["formato"] != FORMATO:
        errori.append(f"{dove}: 'formato' deve essere {FORMATO}")
    if m["id"] != cartella:
        errori.append(f"{dove}: 'id' ({m['id']}) deve essere uguale al nome della cartella")
    if not RE_ID.match(cartella):
        errori.append(f"{dove}: il nome della cartella non e' un nome valido")
    for chiave in ("nome", "descrizione"):
        if not m[chiave].strip():
            errori.append(f"{dove}: '{chiave}' e' vuoto")
    if m["tipo"] not in TIPI:
        errori.append(f"{dove}: 'tipo' deve essere uno tra {', '.join(TIPI)}")
    if m["stato"] not in STATI_MODULO:
        errori.append(f"{dove}: 'stato' deve essere uno tra {', '.join(STATI_MODULO)}")

    oggi = m["oggi"]
    if oggi.get("fornitore") not in FORNITORI:
        errori.append(f"{dove}: 'oggi.fornitore' deve essere uno tra {', '.join(FORNITORI)}")
    if not isinstance(oggi.get("nota"), str) or not oggi["nota"].strip():
        errori.append(f"{dove}: 'oggi.nota' deve dire com'e' la situazione di oggi")

    origine = m["origine"]
    for chiave in ("progetto", "indirizzo", "licenza", "uso"):
        if not isinstance(origine.get(chiave), str):
            errori.append(f"{dove}: 'origine.{chiave}' deve essere un testo")
    if origine.get("uso") not in USI:
        errori.append(f"{dove}: 'origine.uso' deve essere uno tra {', '.join(USI)}")
    indirizzo = origine.get("indirizzo")
    if isinstance(indirizzo, str) and indirizzo and not indirizzo.startswith("https://"):
        errori.append(f"{dove}: 'origine.indirizzo' deve iniziare con https:// oppure essere vuoto")

    for nome in ("richiede", "offre", "usa", "usa_se_presente"):
        errori += _elenco_di_id(dove, nome, m[nome])
    for nome in ("offre", "usa", "usa_se_presente"):
        for iid in m[nome]:
            if isinstance(iid, str) and RE_ID.match(iid) and iid not in interfacce:
                errori.append(f"{dove}: l'interfaccia '{iid}' in '{nome}' non e' in moduli/interfacce.json")
    for iid in m["offre"]:
        if isinstance(iid, str) and interfacce.get(iid, {}).get("esterna"):
            errori.append(f"{dove}: '{iid}' e' un'interfaccia esterna, un modulo non puo' offrirla")
    doppie = set(m["usa"]) & set(m["usa_se_presente"]) if all(
        isinstance(x, str) for x in m["usa"] + m["usa_se_presente"]) else set()
    for iid in sorted(doppie):
        errori.append(f"{dove}: '{iid}' sta sia in 'usa' sia in 'usa_se_presente'")
    if cartella in m["richiede"]:
        errori.append(f"{dove}: il modulo richiede se stesso")

    for i, ind in enumerate(m["indirizzi"]):
        qui = f"{dove}: indirizzo {i + 1}"
        if not isinstance(ind, dict):
            errori.append(f"{qui}: deve essere un oggetto")
            continue
        if ind.get("tipo") not in TIPI_INDIRIZZO:
            errori.append(f"{qui}: 'tipo' deve essere uno tra {', '.join(TIPI_INDIRIZZO)}")
        elif ind["tipo"] == "porta":
            v = ind.get("valore")
            if not isinstance(v, int) or isinstance(v, bool) or not 1 <= v <= 65535:
                errori.append(f"{qui}: una porta deve essere un numero tra 1 e 65535")
        elif not isinstance(ind.get("valore"), str) or not RE_SOTTODOMINIO.match(ind["valore"]):
            errori.append(f"{qui}: un sottodominio deve essere fatto di lettere minuscole, cifre e trattini")
        if ind.get("accesso") not in ACCESSI:
            errori.append(f"{qui}: 'accesso' deve essere uno tra {', '.join(ACCESSI)}")

    for s in m["segreti"]:
        if not isinstance(s, str) or not RE_SEGRETO.match(s):
            errori.append(f"{dove}: in 'segreti' va solo il NOME del segreto in maiuscolo (trovato {s!r}); "
                          "il valore non va mai scritto nel repository")

    for i, d in enumerate(m["dati"]):
        qui = f"{dove}: dato {i + 1}"
        if not isinstance(d, dict):
            errori.append(f"{qui}: deve essere un oggetto")
            continue
        if not isinstance(d.get("nome"), str) or not d["nome"].strip():
            errori.append(f"{qui}: manca 'nome'")
        if d.get("tipo") not in TIPI_DATI:
            errori.append(f"{qui}: 'tipo' deve essere uno tra {', '.join(TIPI_DATI)}")
        if not isinstance(d.get("nota"), str) or not d["nota"].strip():
            errori.append(f"{qui}: 'nota' deve dire cosa si perde senza questo dato")

    controllo = m["controllo"]
    if controllo.get("tipo") not in TIPI_CONTROLLO:
        errori.append(f"{dove}: 'controllo.tipo' deve essere uno tra {', '.join(TIPI_CONTROLLO)}")
    elif controllo["tipo"] != "nessuno" and (
            not isinstance(controllo.get("bersaglio"), str) or not controllo["bersaglio"].strip()):
        errori.append(f"{dove}: 'controllo.bersaglio' deve dire che cosa si controlla")
    return errori


def _giri(nodi: Dict[str, List[str]]) -> List[List[str]]:
    """I giri in un grafo (A porta a B che porta ad A), ognuno una volta sola."""
    trovati: List[List[str]] = []
    visti = set()
    stato: Dict[str, int] = {}  # 1 = in corso, 2 = finito

    def visita(nodo: str, percorso: List[str]) -> None:
        stato[nodo] = 1
        percorso.append(nodo)
        for prossimo in nodi[nodo]:
            if prossimo not in nodi:
                continue
            if stato.get(prossimo) == 1:
                giro = percorso[percorso.index(prossimo):]
                chiave = frozenset(giro)
                if chiave not in visti:
                    visti.add(chiave)
                    trovati.append(giro + [prossimo])
            elif prossimo not in stato:
                visita(prossimo, percorso)
        percorso.pop()
        stato[nodo] = 2

    for nodo in sorted(nodi):
        if nodo not in stato:
            visita(nodo, [])
    return trovati


def controlla_insieme(moduli: Dict[str, dict], interfacce: Dict[str, dict],
                      dove_modulo: Optional[Dict[str, str]] = None) -> List[str]:
    """Controlla che i moduli stiano insieme, senza guardare i profili."""
    errori: List[str] = []
    dove_modulo = dove_modulo or {}
    offerte = {iid for m in moduli.values() for iid in m["offre"]}
    for mid in sorted(moduli):
        m = moduli[mid]
        dove = dove_modulo.get(mid, f"moduli/{mid}/modulo.json")
        for dip in m["richiede"]:
            if dip not in moduli:
                errori.append(f"{dove}: richiede '{dip}', che non esiste")
        for iid in m["usa"]:
            if iid in interfacce and not interfacce[iid].get("esterna") and iid not in offerte:
                errori.append(f"{dove}: usa '{iid}', che nessun modulo offre")
    for giro in _giri({mid: list(m["richiede"]) for mid, m in moduli.items()}):
        errori.append("dipendenze in giro: " + " -> ".join(giro))
    return errori


def controlla_forma_profilo(nome_file: str, p, interfacce: Dict[str, dict], dove: Optional[str] = None) -> List[str]:
    """Controlla un profilo da solo: forma e valori ammessi."""
    dove = dove or f"profili/{nome_file}"
    if not isinstance(p, dict):
        return [f"{dove}: deve essere un oggetto JSON"]
    errori = _tipi_giusti(dove, p, CHIAVI_PROFILO)
    if errori:
        return errori
    if p["formato"] != FORMATO:
        errori.append(f"{dove}: 'formato' deve essere {FORMATO}")
    if p["id"] + ".json" != nome_file:
        errori.append(f"{dove}: 'id' ({p['id']}) deve essere uguale al nome del file")
    if p["stato"] not in STATI_PROFILO:
        errori.append(f"{dove}: 'stato' deve essere uno tra {', '.join(STATI_PROFILO)}")
    errori += _elenco_di_id(dove, "moduli", p["moduli"])
    errori += _elenco_di_id(dove, "esterni", p["esterni"])
    aperte = p.get("domande_aperte", [])
    if not isinstance(aperte, list) or not all(isinstance(x, str) and x.strip() for x in aperte):
        errori.append(f"{dove}: 'domande_aperte' deve essere un elenco di frasi")
    if "estende" in p:
        if not isinstance(p["estende"], str) or not RE_ID.match(p["estende"]):
            errori.append(f"{dove}: 'estende' deve essere il nome di un profilo")
        elif p["estende"] == p["id"]:
            errori.append(f"{dove}: il profilo estende se stesso")
    if errori:
        return errori
    for iid in p["esterni"]:
        if iid not in interfacce:
            errori.append(f"{dove}: l'esterno '{iid}' non e' in moduli/interfacce.json")
        elif not interfacce[iid].get("esterna"):
            errori.append(f"{dove}: '{iid}' non e' un'interfaccia esterna")
    return errori


def _senza_doppioni(voci: List[str]) -> List[str]:
    viste = set()
    return [v for v in voci if not (v in viste or viste.add(v))]


def risolvi_profili(profili: Dict[str, dict], dove_profilo: Dict[str, str]
                    ) -> Tuple[Dict[str, Tuple[List[str], List[str]]], List[str]]:
    """Per ogni profilo, moduli e servizi esterni contando quelli del profilo che estende."""
    errori: List[str] = []
    rotti = set()
    for pid in sorted(profili):
        padre = profili[pid].get("estende")
        if padre and padre not in profili:
            errori.append(f"{dove_profilo[pid]}: estende '{padre}', che non esiste")
            rotti.add(pid)
    for giro in _giri({pid: [p["estende"]] if p.get("estende") else [] for pid, p in profili.items()}):
        errori.append("profili che si estendono in giro: " + " -> ".join(giro))
        rotti.update(giro)

    effettivi: Dict[str, Tuple[List[str], List[str]]] = {}

    def risolvi(pid: str) -> Optional[Tuple[List[str], List[str]]]:
        if pid in effettivi:
            return effettivi[pid]
        if pid in rotti:
            return None
        p = profili[pid]
        moduli: List[str] = []
        esterni: List[str] = []
        if p.get("estende"):
            base = risolvi(p["estende"])
            if base is None:
                rotti.add(pid)
                return None
            moduli, esterni = list(base[0]), list(base[1])
        effettivi[pid] = (_senza_doppioni(moduli + p["moduli"]), _senza_doppioni(esterni + p["esterni"]))
        return effettivi[pid]

    for pid in sorted(profili):
        risolvi(pid)
    return effettivi, errori


def controlla_chiusura(dove: str, nel_profilo: List[str], esterni: List[str],
                       moduli: Dict[str, dict], interfacce: Dict[str, dict]) -> List[str]:
    """Controlla che un profilo sia chiuso: ogni modulo trova quello che gli serve."""
    errori: List[str] = []
    presenti = [mid for mid in nel_profilo if mid in moduli]
    for mid in nel_profilo:
        if mid not in moduli:
            errori.append(f"{dove}: il modulo '{mid}' non esiste")
    offerte = {iid for mid in presenti for iid in moduli[mid]["offre"]}
    for mid in presenti:
        m = moduli[mid]
        for dip in m["richiede"]:
            if dip not in nel_profilo:
                errori.append(f"{dove}: '{mid}' richiede '{dip}', che non e' nel profilo")
        for iid in m["usa"]:
            if iid not in interfacce:
                continue
            if interfacce[iid].get("esterna"):
                if iid not in esterni:
                    errori.append(f"{dove}: '{mid}' usa il servizio esterno '{iid}', che il profilo non prevede")
            elif iid not in offerte:
                errori.append(f"{dove}: '{mid}' usa '{iid}', che nessun modulo del profilo offre")

    usati: Dict[Tuple[str, object], str] = {}
    for mid in presenti:
        for ind in moduli[mid]["indirizzi"]:
            if not isinstance(ind, dict):
                continue
            chiave = (ind.get("tipo"), ind.get("valore"))
            if chiave in usati:
                errori.append(f"{dove}: {chiave[0]} '{chiave[1]}' e' usato sia da '{usati[chiave]}' sia da '{mid}'")
            else:
                usati[chiave] = mid
    return errori


def _cartelle(percorso: str) -> List[str]:
    if not os.path.isdir(percorso):
        return []
    return sorted(n for n in os.listdir(percorso) if os.path.isdir(os.path.join(percorso, n)))


def _file_json(percorso: str) -> List[str]:
    if not os.path.isdir(percorso):
        return []
    return sorted(n for n in os.listdir(percorso) if n.endswith(".json"))


def carica(radice: str, estensioni: Optional[List[str]] = None) -> Stack:
    """Legge il repository e le estensioni, e riempie errori e avvisi."""
    s = Stack()
    sorgenti: List[Tuple[str, str]] = [("", radice)]
    for cartella in estensioni or []:
        etichetta = os.path.basename(os.path.normpath(cartella)) or cartella
        if not os.path.isdir(cartella):
            s.errori.append(f"estensione '{cartella}': la cartella non esiste")
        elif etichetta in [e for e, _ in sorgenti]:
            s.errori.append(f"estensione '{cartella}': un'altra estensione ha lo stesso nome ({etichetta})")
        elif not (_cartelle(os.path.join(cartella, "moduli")) or _file_json(os.path.join(cartella, "profili"))):
            s.errori.append(f"estensione '{cartella}': non contiene moduli ne' profili")
        else:
            sorgenti.append((etichetta, cartella))

    for etichetta, cartella in sorgenti:
        dove = _dove(etichetta, "moduli/interfacce.json")
        dati, errore = leggi_json(os.path.join(cartella, "moduli", "interfacce.json"))
        if errore == "manca" and etichetta:
            continue  # un'estensione puo' non aggiungere interfacce
        if errore:
            s.errori.append(f"{dove}: {errore}")
            continue
        nuove, errori = controlla_interfacce(dati, dove)
        s.errori += errori
        for iid, voce in nuove.items():
            if iid in s.interfacce:
                s.errori.append(f"{dove}: l'interfaccia '{iid}' esiste gia': un'estensione non puo' ridefinirla")
            else:
                s.interfacce[iid] = voce

    for etichetta, cartella in sorgenti:
        for nome in _cartelle(os.path.join(cartella, "moduli")):
            dove = _dove(etichetta, f"moduli/{nome}/modulo.json")
            dati, errore = leggi_json(os.path.join(cartella, "moduli", nome, "modulo.json"))
            if errore:
                s.errori.append(f"{dove}: {errore}")
                continue
            errori = controlla_modulo(nome, dati, s.interfacce, dove)
            if not errori and nome in s.moduli:
                errori = [f"{dove}: il modulo '{nome}' esiste gia' ({s.dove_modulo[nome]})"]
            s.errori += errori
            if not errori:
                s.moduli[nome] = dati
                s.estensione_di[nome] = etichetta
                s.dove_modulo[nome] = dove
                s.avvisi += _voci_sconosciute(dove, dati, tuple(CHIAVI_MODULO))
    if not s.moduli and not s.errori:
        s.errori.append("moduli/: nessun modulo trovato")
    s.errori += controlla_insieme(s.moduli, s.interfacce, s.dove_modulo)

    for etichetta, cartella in sorgenti:
        for nome in _file_json(os.path.join(cartella, "profili")):
            dove = _dove(etichetta, f"profili/{nome}")
            dati, errore = leggi_json(os.path.join(cartella, "profili", nome))
            if errore:
                s.errori.append(f"{dove}: {errore}")
                continue
            errori = controlla_forma_profilo(nome, dati, s.interfacce, dove)
            if not errori and dati["id"] in s.profili:
                errori = [f"{dove}: il profilo '{dati['id']}' esiste gia' ({s.dove_profilo[dati['id']]})"]
            s.errori += errori
            if not errori:
                s.profili[dati["id"]] = dati
                s.estensione_del_profilo[dati["id"]] = etichetta
                s.dove_profilo[dati["id"]] = dove
                s.avvisi += _voci_sconosciute(dove, dati, tuple(CHIAVI_PROFILO) + CHIAVI_PROFILO_FACOLTATIVE)

    s.effettivi, errori = risolvi_profili(s.profili, s.dove_profilo)
    s.errori += errori
    for pid in sorted(s.effettivi):
        nel_profilo, esterni = s.effettivi[pid]
        s.errori += controlla_chiusura(s.dove_profilo[pid], nel_profilo, esterni, s.moduli, s.interfacce)

    in_profilo = {mid for nel_profilo, _ in s.effettivi.values() for mid in nel_profilo}
    for mid in sorted(s.moduli):
        m = s.moduli[mid]
        if m["origine"]["licenza"] in LICENZE_APERTE:
            s.avvisi.append(f"{mid}: licenza {m['origine']['licenza']}")
        if mid not in in_profilo:
            s.avvisi.append(f"{mid}: non e' in nessun profilo")
    usate = {iid for m in s.moduli.values() for iid in m["usa"] + m["usa_se_presente"]}
    for iid in sorted(s.interfacce):
        if iid not in usate:
            s.avvisi.append(f"interfaccia '{iid}': nessun modulo la usa ancora")
    return s


def _cella(testo: str) -> str:
    return testo.replace("|", "/").replace("\n", " ").strip()


def quadro(s: Stack) -> str:
    """Il quadro dei moduli in Markdown, ricavato dalle schede."""
    righe = [
        "# Quadro dei moduli",
        "",
        "Questo file è scritto da `strumenti/controlla.py --scrivi-quadro` a partire dalle schede in `moduli/` "
        "e dai profili in `profili/`. Non va modificato a mano.",
        "",
        "## Moduli",
        "",
        "| Modulo | Cosa fa | Oggi lo fornisce | Viene da | Stato nello stack |",
        "|---|---|---|---|---|",
    ]
    for mid in sorted(s.moduli):
        m = s.moduli[mid]
        estensione = f" — estensione {s.estensione_di[mid]}" if s.estensione_di.get(mid) else ""
        righe.append("| {nome} (`{mid}`){est} | {cosa} | {oggi} | {origine} | {stato} |".format(
            nome=_cella(m["nome"]), mid=mid, est=estensione, cosa=_cella(m["descrizione"]),
            oggi=m["oggi"]["fornitore"], origine=_cella(m["origine"]["progetto"]), stato=m["stato"]))
    righe += ["", "## Chi offre e chi usa ogni interfaccia", "",
              "| Interfaccia | A cosa serve | La offre | La usa |", "|---|---|---|---|"]
    for iid in sorted(s.interfacce):
        voce = s.interfacce[iid]
        offre = sorted(mid for mid, m in s.moduli.items() if iid in m["offre"])
        usa = sorted(mid for mid, m in s.moduli.items() if iid in m["usa"])
        forse = sorted(mid for mid, m in s.moduli.items() if iid in m["usa_se_presente"])
        chi_offre = "servizio esterno" if voce.get("esterna") else (", ".join(offre) or "nessuno")
        chi_usa = ", ".join(usa + [f"{mid} (se c'è)" for mid in forse]) or "nessuno"
        righe.append(f"| {_cella(voce['nome'])} (`{iid}`) | {_cella(voce['descrizione'])} | {chi_offre} | {chi_usa} |")
    righe += ["", "## Profili", ""]
    for pid in sorted(s.profili):
        p = s.profili[pid]
        nel_profilo, esterni = s.effettivi.get(pid, (p["moduli"], p["esterni"]))
        righe += [f"### {p['nome']} (`{pid}`, {p['stato']})", "", p["descrizione"], ""]
        if p.get("estende"):
            righe += [f"Estende `{p['estende']}` e aggiunge: " + (", ".join(p["moduli"]) or "niente") + ".", ""]
        righe += ["Moduli: " + ", ".join(nel_profilo) + ".", ""]
        if esterni:
            righe += ["Servizi esterni: " + ", ".join(esterni) + ".", ""]
        aperte = p.get("domande_aperte", [])
        if aperte:
            righe += ["Domande aperte:", ""] + [f"- {d}" for d in aperte] + [""]
    righe += ["## Da guardare", ""]
    righe += [f"- {a}" for a in s.avvisi] or ["Niente."]
    return "\n".join(righe).rstrip() + "\n"


def stampa_errori(s: Stack) -> None:
    print(f"ERRORE: {len(s.errori)} cose da correggere")
    for e in s.errori:
        print(f"  - {e}")


def main(argomenti: Optional[List[str]] = None) -> int:
    qui = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    ap = argparse.ArgumentParser(description="Controlla le schede dei moduli e i profili di takit-stack.")
    ap.add_argument("--radice", default=qui, help="cartella del repository (di solito non serve)")
    ap.add_argument("--estensione", action="append", default=[], metavar="CARTELLA",
                    help="una cartella con moduli e profili in piu' (si puo' ripetere)")
    gruppo = ap.add_mutually_exclusive_group()
    gruppo.add_argument("--quadro", action="store_true", help="stampa il quadro dei moduli")
    gruppo.add_argument("--scrivi-quadro", action="store_true", help="riscrive docs/quadro.md")
    gruppo.add_argument("--verifica-quadro", action="store_true", help="errore se docs/quadro.md non e' aggiornato")
    a = ap.parse_args(argomenti)

    if a.estensione and (a.scrivi_quadro or a.verifica_quadro):
        print("ERRORE: docs/quadro.md descrive solo questo repository: non si scrive insieme a un'estensione. "
              "Per vedere il quadro con l'estensione usa --quadro.")
        return 1

    s = carica(a.radice, a.estensione)
    if s.errori:
        stampa_errori(s)
        return 1

    percorso_quadro = os.path.join(a.radice, "docs", "quadro.md")
    if a.quadro:
        print(quadro(s), end="")
        return 0
    if a.scrivi_quadro:
        os.makedirs(os.path.dirname(percorso_quadro), exist_ok=True)
        with open(percorso_quadro, "w", encoding="utf-8") as f:
            f.write(quadro(s))
        print(f"Scritto {os.path.relpath(percorso_quadro, a.radice)}")
        return 0
    if a.verifica_quadro:
        try:
            with open(percorso_quadro, encoding="utf-8") as f:
                attuale = f.read()
        except OSError:
            attuale = ""
        if attuale != quadro(s):
            print("ERRORE: docs/quadro.md non e' aggiornato. Lancia: python3 strumenti/controlla.py --scrivi-quadro")
            return 1
        print("docs/quadro.md e' aggiornato.")
        return 0

    quante = len(a.estensione)
    con = f", {quante} {'estensione' if quante == 1 else 'estensioni'}" if quante else ""
    print(f"Schede a posto: {len(s.moduli)} moduli, {len(s.interfacce)} interfacce, {len(s.profili)} profili{con}.")
    if s.avvisi:
        print(f"Da guardare ({len(s.avvisi)}):")
        for avviso in s.avvisi:
            print(f"  ! {avviso}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
