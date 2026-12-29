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

FORMATO = 20               # il formato con cui nascono le schede nuove
FORMATI = (1, 2, 3, 4, 5, 6, 7, 8, 9, 10, 11, 12, 13, 14, 15, 16, 17, 18, 19, 20)  # i formati che si leggono: le schede dei formati vecchi restano valide
# dal formato 12 (21/11/2026) i servizi di un modulo possono dire in quali file scrivono i loro registri, oltre a quello
# che mostrano Docker o systemd ("servizi.registri": file dentro la cartella dei dati del modulo, anche con * e ?). Li
# legge "Mostra solo gli errori": il TAK Server scrive i suoi errori nei file, non nell'uscita del contenitore, e senza
# di loro quel pulsante direbbe "nessun errore" proprio quando non e' vero (come la parte web ferma del 20/11)
# dal formato 11 (20/11/2026, per scaricare e caricare i backup dalla console) un pulsante puo' ricevere un file dal
# computer di chi amministra ("riceve": il file arriva al file del pulsante in TAKIT_FILE), e il file che consegna puo'
# essere grande ("consegna.massimo_mb", fino a 20 GB: la console lo da' a pezzi) e avere una parte del nome scelta dal
# pulsante (un "*" in "consegna.nome": il pulsante scrive il nome intero nel file TAKIT_CONSEGNA_NOME)
# dal formato 9 (20/11/2026) un dato esportato puo' dire come si rimette ("rimetti": un file .sh del modulo, lanciato
# dal ripristino a modulo spento, con TAKIT_COPIA_CARTELLA = la cartella con quello che l'esportazione aveva lasciato),
# e un pulsante puo' durare piu' dei 15 minuti di tutti gli altri ("minuti_massimi", fino a 90: rimettere un backup)
# dal formato 8 un modulo puo' avere servizi di sistema invece che Docker: "servizi": {"sistema": [unita' di systemd],
# "prepara": file che li installa e li accende, "togli": file che li toglie}. Per i programmi che vivono sul server
# stesso, con un installatore loro (per esempio la parte server di mesh2tak)
# dal formato 6 il controllo di un modulo (tcp o http) puo' avere un controllo in piu' ("in_piu": un file .sh del
# modulo, che esce con 0 se va tutto bene e dice perche' nell'ultima riga) e un rimedio ("rimedio": il pulsante del
# modulo che lo stack preme da solo quando quel controllo in piu' non va)
TIPI = ("servizio", "strumento", "esterno")
STATI_MODULO = ("previsto", "in-lavorazione", "pronto")
STATI_PROFILO = ("bozza", "previsto", "in-lavorazione", "pronto")
USI = ("immagine-ufficiale", "pacchetto-ufficiale", "sorgente-ufficiale", "richiamato", "interno", "servizio-esterno",
       "da-scrivere")
# dal formato 5 una pagina dietro al login puo' lasciare aperti alcuni percorsi a chi non e' entrato ("aperti"):
# un percorso inizia con /, e puo' finire con * (tutto quello che inizia cosi')
RE_PERCORSO_APERTO = re.compile(r"^/[A-Za-z0-9._~/-]{0,80}\*?$")
MASSIMO_APERTI = 12
# dal formato 16 una pagina dietro al login puo' dire qual e' il suo percorso dove chi non ha un account lo chiede
# ("registrazione"): la pagina del login mostra il collegamento. Il percorso deve essere tra quelli aperti.
RE_PERCORSO_REGISTRAZIONE = re.compile(r"^/[A-Za-z0-9._~/-]{1,80}$")
MASSIMO_ALTRE_PAGINE = 4
# dal formato 20 (29/12/2026) una pagina con il suo login ("accesso": pubblico) puo' far servire alcuni percorsi da un
# altro modulo, se e' installato ("percorsi"): i video dei droni sotto l'indirizzo di ICARO. Prima di ogni richiesta
# l'ingresso chiede alla pagina, al percorso "permesso", se la persona puo'.
RE_PERCORSO_DI_ALTRI = re.compile(r"^(/[a-z0-9][a-z0-9-]{0,30}){1,4}/\*$")
MASSIMO_PERCORSI = 8
ACCESSI = ("pubblico", "login", "login-amministratori", "certificato", "chiave-ssh")
TIPI_INDIRIZZO = ("sottodominio", "porta")
TIPI_CONTROLLO = ("tcp", "http", "stato", "nessuno")
TIPI_DATI = ("database", "cartella", "file")
LICENZE_APERTE = ("da verificare", "da decidere")

RE_ID = re.compile(r"^[a-z][a-z0-9-]{1,30}$")
RE_SEGRETO = re.compile(r"^[A-Z][A-Z0-9_]{2,40}$")
RE_SOTTODOMINIO = re.compile(r"^[a-z][a-z0-9-]{0,30}$")
# dal formato 8: "sottodomini", un indirizzo per ogni voce di un elenco che il modulo installato tiene aggiornato (per
# esempio la pagina di ogni gateway della rete radio). "valore" e' il prefisso con un asterisco: "meshtastic-*"
RE_SOTTODOMINI = re.compile(r"^[a-z][a-z0-9-]{0,30}-\*$")
RE_FILE_ELENCO = re.compile(r"^[a-z0-9][a-z0-9_.-]{0,60}\.json$")
# le azioni: un file .sh dentro la cartella del modulo, con argomenti fissi della forma --parola
RE_FILE_AZIONE = re.compile(r"^[a-z0-9][a-z0-9_-]{0,40}(/[a-z0-9][a-z0-9._-]{0,60}){0,3}\.sh$")
RE_ARGOMENTO = re.compile(r"^--[a-z0-9][a-z0-9-]{0,40}(=[A-Za-z0-9:/._-]{0,200})?$")
RE_URL = re.compile(r"^https://[A-Za-z0-9.-]{1,120}(:[0-9]{1,5})?(/[A-Za-z0-9._~/?#&=%-]{0,200})?$")
AZIONI_MASSIME = 16       # erano 12 fino alla alfa.49: il TAK Server ne ha 13 con la conservazione dei dati

CHIAVI_MODULO = {
    "formato": int, "id": str, "nome": str, "descrizione": str, "tipo": str, "stato": str,
    "origine": dict, "richiede": list, "offre": list, "usa": list,
    "usa_se_presente": list, "indirizzi": list, "segreti": list, "dati": list, "controllo": dict,
}
# (10/12/2026) "oggi" diceva chi faceva quel lavoro sul server da cui lo stack e' nato: una nota di quel passaggio,
# che in un prodotto per tutti non ha senso. Le schede dello stack non ce l'hanno piu' e la console non la mostra.
# Una scheda scritta prima (un'estensione) puo' averla ancora: si accetta e non si guarda.
CHIAVI_MODULO_DI_PRIMA = ("oggi",)
CHIAVI_PROFILO = {
    "formato": int, "id": str, "nome": str, "descrizione": str, "stato": str,
    "moduli": list, "esterni": list,
}
# "aggiuntivi": i moduli del profilo che non servono al funzionamento del sistema. Si installano solo su richiesta
# e si possono togliere; tutti gli altri moduli del profilo sono necessari.
CHIAVI_PROFILO_FACOLTATIVE = ("estende", "domande_aperte", "aggiuntivi")
# I pezzi dello stack di cui si puo' fare a meno: un profilo li puo' mettere tra gli aggiuntivi. Non hanno
# servizi da installare: "in uso" vuol dire che nel file dell'impianto c'e' la loro voce (impianto.in_uso).
# Degli altri pezzi dello stack (la console, la sorveglianza) non si fa a meno.
SI_PUO_FARE_SENZA = ("posta", "copie", "federazione", "collegamento")
CHIAVI_MODULO_FORMATO_2 = ("azioni", "pagina", "icona")   # facoltative, dal formato 2
# i disegni che la console sa fare: la scheda ne sceglie uno per nome
ICONE = ("porta", "chiave", "server", "persone", "busta", "schermo", "archivio", "occhio", "antenna", "telefono",
         "flusso", "mappa", "video", "nodi", "nuvola", "cubo", "lucchetto")
CHIAVI_MODULO_FORMATO_3 = ("servizi", "segreti_forniti", "versione", "pacchetto")   # facoltative, dal formato 3
RE_PEZZO_DI_NOME = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._-]{0,60}$")
RE_DENTRO = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._-]{0,60}(/[A-Za-z0-9][A-Za-z0-9._-]{0,60}){0,4}/?$")
RE_VERSIONE = re.compile(r"^[0-9A-Za-z][0-9A-Za-z._-]{0,40}$")
RE_PROGETTO_GITHUB = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._-]{0,60}/[A-Za-z0-9][A-Za-z0-9._-]{0,80}$")
# (formato 18) un'immagine in un registro privato, al posto dei rilasci di un progetto su GitHub: "host/proprietario/nome"
# (per esempio ghcr.io/esempio/programma-api). Le versioni sono le sue etichette fatte di tre numeri.
RE_IMMAGINE_IN_REGISTRO = re.compile(r"^(?P<host>[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?(?:\.[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?)+)"
                         r"/(?P<immagine>[a-z0-9]+(?:[._-][a-z0-9]+)*(?:/[a-z0-9]+(?:[._-][a-z0-9]+)*){1,3})$")
RE_RELATIVO = re.compile(r"^[A-Za-z0-9_][A-Za-z0-9_.-]{0,60}(/[A-Za-z0-9_][A-Za-z0-9_.-]{0,60}){0,5}$")
RE_FILE_SERVIZI = re.compile(r"^[a-z0-9][a-z0-9_-]{0,40}(/[a-z0-9][a-z0-9._-]{0,60}){0,3}\.ya?ml$")
RE_UNITA_DI_SISTEMA = re.compile(r"^[a-z0-9][a-z0-9_.-]{0,60}\.(service|path|timer|socket)$")
MASSIMO_UNITA = 6
RE_PERCORSO_WEB = re.compile(r"^/[A-Za-z0-9._~/?&=%-]{0,200}$")
CHIAVI_AZIONE = ("id", "nome", "descrizione", "file", "argomenti", "evidenza", "conferma")
# dal formato 4 un'azione puo' chiedere qualcosa all'amministratore prima di partire ("chiede")
# e lasciargli un file da scaricare una volta sola ("consegna")
CHIAVI_AZIONE_FORMATO_4 = ("chiede", "consegna", "ogni_notte")
CHIAVI_AZIONE_FORMATO_9 = ("minuti_massimi",)
CHIAVI_AZIONE_FORMATO_11 = ("riceve",)
# dal formato 15 un pulsante puo' dire di essere una prova del modulo ("collaudo": true): non chiede niente e non cambia
# niente di importante. Il collaudo del server (pagina Sistema) li preme tutti in fila e ne fa un risultato solo.
CHIAVI_AZIONE_FORMATO_15 = ("collaudo",)
# dal formato 19 (15/12/2026) un pulsante puo' avere una scorciatoia: un nome corto e una riga sotto ("Nuovo
# certificato", "per un programma"). Sul telefono la pagina del modulo mette in cima, in quattro tessere, i pulsanti
# che ne hanno una: quelli che si usano di piu'. Al massimo quattro per modulo.
CHIAVI_AZIONE_FORMATO_19 = ("scorciatoia",)
CHIAVI_SCORCIATOIA = ("nome", "sotto")
SCORCIATOIE_MASSIME = 4
SCORCIATOIA_NOME_MASSIMO, SCORCIATOIA_SOTTO_MASSIMO = 22, 24
CHIAVI_RICEVE = ("nome", "prefisso", "estensione", "massimo_mb")
RE_ESTENSIONE = re.compile(r"^(\.[a-z0-9]{1,8}){1,3}$")
MB_MASSIMI = 20480       # un file che si carica o si scarica dalla console: al massimo 20 GB (un backup grande)
MINUTI_MASSIMI = 90      # un pulsante lungo non dura piu' di un'installazione (ATTESA_SISTEMA della console)
# I tipi di campo. "password-nuova": una password scelta in quel momento, scritta due volte, mai conservata.
# "testo": una riga semplice (lettere senza accento, cifre, spazi, punto, trattino). "nome": un nome senza spazi.
# "paese": la sigla di due lettere di un paese.
TIPI_CAMPO = ("password-nuova", "testo", "nome", "paese")
# Dal formato 7 un pulsante puo' chiedere anche cose che esistono gia'. "password": la password di qualcuno,
# com'e' (scritta una volta sola, senza regole, mai conservata e mai mostrata). "utente": un nome utente come li
# fa il login (da 4 a 64 caratteri: lettere senza accento, cifre, punto, trattino, trattino basso). "email": un
# indirizzo email. "indirizzi": da uno a dieci indirizzi email, separati da una virgola. "riga": una riga senza
# spazi di caratteri della tastiera (un nome utente dato da un altro servizio, un codice).
TIPI_CAMPO_FORMATO_7 = ("password", "utente", "email", "indirizzi", "riga")
# Dal formato 10 (20/11/2026, per la federazione) due tipi in piu', solo nei pulsanti. "certificato": uno o piu'
# certificati pubblici (l'autorita' di un altro server), incollati o presi da un file; la pagina li riduce ai loro
# base64 separati da una virgola, che arrivano al file del pulsante su una riga. "canali": da 1 a 10 canali del TAK
# Server, separati da una virgola, scritti come nel TAK Server (con gli spazi).
TIPI_CAMPO_FORMATO_10 = ("certificato", "canali")
# Dal formato 17 (9/12/2026) un campo "canali" di un pulsante puo' dire "ricorda": true. La console mette da parte
# l'ultima risposta andata a buon fine e la ripropone gia' segnata: serve ai pulsanti che dicono in quali canali
# sta UNA cosa (un certificato), dove ripremere vuol dire cambiarli. Non a quelli che ogni volta parlano di una cosa
# diversa (un altro server federato): li' la risposta di prima sarebbe quella di un altro.
# (I canali che esistono la pagina li fa scegliere da un elenco in ogni campo "canali", di qualunque formato.)
TIPI_CAMPO_DA_CONSERVARE = ("testo", "nome", "paese")     # quelli che si possono chiedere all'installazione
# (13/12/2026) dal formato 18 anche "email": un indirizzo che il modulo mostra o usa (l'Hub di ICARO: il contatto della
# pagina sulla privacy). "testo" non lo accetta: niente chiocciola, perche' finisce anche nei certificati.
TIPI_CAMPO_DA_CONSERVARE_FORMATO_18 = ("email",)


def tipi_da_conservare(m: dict) -> Tuple[str, ...]:
    return TIPI_CAMPO_DA_CONSERVARE + (TIPI_CAMPO_DA_CONSERVARE_FORMATO_18 if almeno(m, 18) else ())


CAMPI_MASSIMI = 8
CHIAVI_CAMPO = ("id", "nome", "descrizione", "tipo", "esempio")
CHIAVI_CONSEGNA = ("nome", "descrizione", "minuti")
CHIAVI_CONSEGNA_FORMATO_11 = ("massimo_mb",)
# dal formato 15 "sempre": true lascia scaricare il file anche quando il pulsante finisce con un errore (il collaudo che
# trova qualcosa che non va: il file con i dettagli serve proprio allora). Senza, un file c'e' solo se il pulsante riesce.
CHIAVI_CONSEGNA_FORMATO_15 = ("sempre",)
RE_NOME_CONSEGNA = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._-]{0,80}$")
MINUTI_CONSEGNA = 60                 # un file da scaricare non resta in attesa piu' di cosi'
CONSEGNA_MB = 64                     # senza "massimo_mb", un file da scaricare non e' piu' grande di cosi'
RE_PARTE_SCELTA = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._-]{0,63}$")   # quello che il pulsante mette al posto di "*"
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
        self.cartella_di: Dict[str, str] = {}  # la cartella sul disco di ogni modulo
        # per ogni profilo, i moduli e i servizi esterni contando anche quelli del profilo che estende
        self.effettivi: Dict[str, Tuple[List[str], List[str]]] = {}
        # per ogni profilo, quali dei suoi moduli sono aggiuntivi (contando il profilo che estende)
        self.aggiuntivi: Dict[str, List[str]] = {}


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
    formato = dati.get("formato")
    return [f"{dove}: voce '{k}' non prevista dal formato {formato}, ignorata"
            for k in sorted(dati) if k not in note and not k.startswith(PREFISSO_LIBERO)]


def voci_note_del_modulo(m: dict) -> Tuple[str, ...]:
    formato = m.get("formato") if isinstance(m.get("formato"), int) else 1
    return (tuple(CHIAVI_MODULO) + CHIAVI_MODULO_DI_PRIMA + (CHIAVI_MODULO_FORMATO_2 if formato >= 2 else ())
            + (CHIAVI_MODULO_FORMATO_3 if formato >= 3 else ()))


def _controlla_sottodomini(qui: str, m: dict, ind: dict) -> List[str]:
    """Formato 8: un sottodominio per ogni voce di un elenco scritto dal modulo installato, nella sua cartella dei dati
    ({"formato": 1, "pagine": [{"nome": ..., "porta": ...}]}). Ognuno porta, dietro al login, alla pagina in https
    che il modulo tiene su quella porta del server (per esempio il tunnel di un gateway). Niente pagine aperte a tutti."""
    if not almeno(m, 8):
        return [f"{qui}: 'sottodomini' c'e' dal formato 8"]
    errori = []
    note = {"tipo", "valore", "accesso", "elenco"}
    if set(ind) - note:
        errori.append(f"{qui}: 'sottodomini' ha solo 'valore', 'accesso' ed 'elenco' (trovato: {', '.join(sorted(set(ind) - note))})")
    if not isinstance(ind.get("valore"), str) or not RE_SOTTODOMINI.match(ind["valore"]):
        errori.append(f"{qui}: 'valore' e' il prefisso dei sottodomini con un asterisco, per esempio \"meshtastic-*\"")
    if ind.get("accesso") not in ("login", "login-amministratori"):
        errori.append(f"{qui}: i sottodomini di un elenco stanno dietro al login: 'accesso' e' login o login-amministratori")
    if not isinstance(ind.get("elenco"), str) or not RE_FILE_ELENCO.match(ind["elenco"]):
        errori.append(f"{qui}: 'elenco' e' il nome del file .json che il modulo scrive nella sua cartella dei dati")
    if not isinstance(m.get("servizi"), dict):
        errori.append(f"{qui}: un elenco di sottodomini lo scrive un modulo installato: servono i suoi 'servizi'")
    return errori


def _controlla_servizi_di_sistema(dove: str, m: dict, cartella_sul_disco) -> List[str]:
    """Formato 8: i servizi del modulo sono unita' di systemd, che il suo file "prepara" installa e accende e il suo
    file "togli" toglie. Niente Docker: lo stack le accende, le spegne, le riavvia e ne legge il registro con systemd."""
    servizi, errori = m["servizi"], []
    note = {"sistema", "prepara", "togli", "dopo"} | ({"chiede"} if almeno(m, 4) else set()) | ({"registri"} if almeno(m, 12) else set())
    if set(servizi) - note:
        altre = ", ".join(sorted(set(servizi) - note))
        errori.append(f"{dove}: 'servizi' con 'sistema' non ha ne' 'file' ne' 'accesso_protetto' ({altre}): i servizi "
                      "sono quelli del server, non di Docker")
    unita = servizi.get("sistema")
    if (not isinstance(unita, list) or not 1 <= len(unita) <= MASSIMO_UNITA or len(set(map(str, unita))) != len(unita)
            or not all(isinstance(u, str) and RE_UNITA_DI_SISTEMA.match(u) for u in unita)):
        errori.append(f"{dove}: 'servizi.sistema' e' l'elenco delle unita' di systemd del modulo (da 1 a {MASSIMO_UNITA}, "
                      "per esempio \"programma.service\"), senza doppioni")
    for gancio in ("prepara", "togli"):
        if gancio not in servizi:
            errori.append(f"{dove}: con 'servizi.sistema' servono 'servizi.prepara' (installa e accende) e "
                          "'servizi.togli' (toglie tutto quando il modulo si disinstalla)")
            break
    for gancio in ("prepara", "togli", "dopo"):
        if gancio in servizi:
            errori += _file_del_modulo(dove, f"'servizi.{gancio}'", servizi[gancio], RE_FILE_AZIONE, cartella_sul_disco)
    if "chiede" in servizi and almeno(m, 4):
        errori += _controlla_chiede(f"{dove}: 'servizi'", servizi["chiede"], tipi_da_conservare(m))
    if "registri" in servizi and almeno(m, 12):
        errori += _controlla_registri(dove, servizi)
    return errori


RE_REGISTRO = re.compile(r"^[A-Za-z0-9*?][A-Za-z0-9._*?-]{0,60}(/[A-Za-z0-9*?][A-Za-z0-9._*?-]{0,60}){0,5}$")
MASSIMO_REGISTRI = 10


def _controlla_registri(dove: str, servizi: dict) -> List[str]:
    r = servizi["registri"]
    if (not isinstance(r, list) or not 1 <= len(r) <= MASSIMO_REGISTRI or len(set(map(str, r))) != len(r)
            or not all(isinstance(x, str) and RE_REGISTRO.match(x) for x in r)):
        return [f"{dove}: 'servizi.registri' (dal formato 12) e' l'elenco, da 1 a {MASSIMO_REGISTRI}, dei file di registro "
                "dentro la cartella dei dati del modulo, anche con * e ? (per esempio \"programma/logs/*.log\"), senza doppioni"]
    return []


def almeno(m: dict, formato: int) -> bool:
    """La scheda e' scritta in questo formato o in uno piu' nuovo? Quello che un formato aggiunge resta nei successivi."""
    f = m.get("formato")
    return isinstance(f, int) and not isinstance(f, bool) and f in FORMATI and f >= formato


def _controlla_chiede(qui: str, chiede, tipi: Tuple[str, ...] = TIPI_CAMPO, ricorda: bool = False) -> List[str]:
    """Quello che la console chiede all'amministratore prima di lanciare un'azione o un'installazione (formato 4)."""
    if not isinstance(chiede, list) or not 1 <= len(chiede) <= CAMPI_MASSIMI:
        return [f"{qui}: 'chiede' deve essere un elenco da 1 a {CAMPI_MASSIMI} campi"]
    errori: List[str] = []
    visti = set()
    for i, c in enumerate(chiede):
        campo = f"{qui}: campo {i + 1}"
        if not isinstance(c, dict):
            errori.append(f"{campo}: deve essere un oggetto")
            continue
        for k in sorted(c):
            if k == "ricorda":
                if not ricorda or c["ricorda"] is not True or c.get("tipo") != "canali":
                    errori.append(f"{campo}: 'ricorda' (dal formato 17, solo nei pulsanti) si scrive solo come true, e "
                                  "solo in un campo 'canali'")
            elif k not in CHIAVI_CAMPO:
                errori.append(f"{campo}: voce '{k}' non prevista in un campo")
        cid = c.get("id")
        if not isinstance(cid, str) or not RE_ID.match(cid):
            errori.append(f"{campo}: 'id' non e' un nome valido")
        elif cid in visti:
            errori.append(f"{campo}: il campo '{cid}' e' scritto due volte")
        else:
            visti.add(cid)
        if not isinstance(c.get("nome"), str) or not c["nome"].strip() or len(c["nome"]) > 60:
            errori.append(f"{campo}: serve un 'nome' (al massimo 60 caratteri)")
        if not isinstance(c.get("descrizione"), str) or len(c["descrizione"]) > 300:
            errori.append(f"{campo}: serve una 'descrizione' (anche vuota, al massimo 300 caratteri)")
        if c.get("tipo") not in tipi:
            dal = (" ('email' tra i dati dell'installazione c'e' dal formato 18)" if c.get("tipo") == "email" and "testo" in tipi else
                   f" ('{c.get('tipo')}' c'e' dal formato 7, e solo nei pulsanti)" if c.get("tipo") in TIPI_CAMPO_FORMATO_7 else
                   f" ('{c.get('tipo')}' c'e' dal formato 10, e solo nei pulsanti)" if c.get("tipo") in TIPI_CAMPO_FORMATO_10 else "")
            errori.append(f"{campo}: 'tipo' deve essere uno tra {', '.join(tipi)}{dal}")
        if "esempio" in c and (not isinstance(c["esempio"], str) or not c["esempio"].strip() or len(c["esempio"]) > 64):
            errori.append(f"{campo}: 'esempio' deve essere un breve testo di esempio (al massimo 64 caratteri)")
    # un certificato e' lungo: uno per pulsante, cosi' una richiesta resta piccola
    if sum(1 for c in chiede if isinstance(c, dict) and c.get("tipo") == "certificato") > 1:
        errori.append(f"{qui}: un pulsante puo' chiedere un solo campo 'certificato'")
    return errori


def _controlla_consegna(qui: str, consegna, con_dominio: bool = False, dal_11: bool = False,
                        dal_15: bool = False) -> List[str]:
    """Il file che un'azione lascia da scaricare, una volta sola (formato 4). Dal formato 10 il nome puo' contenere
    una volta {dominio}: la console ci scrive il dominio del server (per esempio federazione-lab.esempio.org.pem), cosi'
    due file presi da due server non si confondono. Dal formato 11 il nome puo' contenere una volta "*", la parte che
    sceglie il pulsante (per esempio takit-*.tar.gz.gpg: il nome del backup), e "massimo_mb" dice quanto puo' essere
    grande il file (senza, 64 MB)."""
    if not isinstance(consegna, dict):
        return [f"{qui}: 'consegna' deve essere un oggetto"]
    permesse = CHIAVI_CONSEGNA + (CHIAVI_CONSEGNA_FORMATO_11 if dal_11 else ()) + (CHIAVI_CONSEGNA_FORMATO_15 if dal_15 else ())
    errori = [f"{qui}: voce '{k}' non prevista in 'consegna'" + (" (c'e' dal formato 11)" if k in CHIAVI_CONSEGNA_FORMATO_11 else
                                                                 " (c'e' dal formato 15)" if k in CHIAVI_CONSEGNA_FORMATO_15 else "")
              for k in sorted(consegna) if k not in permesse]
    if dal_15 and "sempre" in consegna and consegna["sempre"] is not True:
        errori.append(f"{qui}: 'consegna.sempre' si scrive true, oppure non si scrive")
    nome = consegna.get("nome")
    if isinstance(nome, str) and con_dominio and nome.count("{dominio}") == 1:
        nome = nome.replace("{dominio}", "dominio")
    if isinstance(nome, str) and dal_11 and nome.count("*") == 1 and not nome.startswith("*"):
        nome = nome.replace("*", "x")
    if not isinstance(nome, str) or not RE_NOME_CONSEGNA.match(nome):
        dal_10 = " ({dominio} nel nome c'e' dal formato 10)" if isinstance(nome, str) and "{dominio}" in nome and not con_dominio else ""
        dal_11_ = " (* nel nome c'e' dal formato 11, una volta e non all'inizio)" if isinstance(nome, str) and "*" in nome else ""
        errori.append(f"{qui}: 'consegna.nome' deve essere il nome del file da scaricare (per esempio certificato.p12){dal_10}{dal_11_}")
    if not isinstance(consegna.get("descrizione"), str) or len(consegna["descrizione"]) > 300:
        errori.append(f"{qui}: 'consegna.descrizione' deve essere una frase (anche vuota, al massimo 300 caratteri)")
    minuti = consegna.get("minuti")
    if not isinstance(minuti, int) or isinstance(minuti, bool) or not 1 <= minuti <= MINUTI_CONSEGNA:
        errori.append(f"{qui}: 'consegna.minuti' deve essere un numero da 1 a {MINUTI_CONSEGNA}: per quanto il file resta da scaricare")
    if dal_11 and "massimo_mb" in consegna and not _megabyte(consegna["massimo_mb"]):
        errori.append(f"{qui}: 'consegna.massimo_mb' deve essere un numero da 1 a {MB_MASSIMI}: quanti MB puo' avere il file al massimo")
    return errori


def _megabyte(n) -> bool:
    return isinstance(n, int) and not isinstance(n, bool) and 1 <= n <= MB_MASSIMI


def _controlla_riceve(qui: str, riceve) -> List[str]:
    """Il file che un pulsante riceve dal computer di chi amministra (formato 11): come si chiama e quanto e' grande.
    La console lo controlla prima di accettarlo; che cosa contiene lo controlla il file del pulsante."""
    buono = (isinstance(riceve, dict) and set(riceve) == set(CHIAVI_RICEVE)
             and isinstance(riceve.get("nome"), str) and 0 < len(riceve["nome"].strip()) <= 80
             and isinstance(riceve.get("prefisso"), str) and RE_PEZZO_DI_NOME.match(riceve["prefisso"])
             and isinstance(riceve.get("estensione"), str) and RE_ESTENSIONE.match(riceve["estensione"])
             and _megabyte(riceve.get("massimo_mb")))
    if buono:
        return []
    return [f"{qui}: 'riceve' descrive il file che il pulsante riceve: nome (che cos'e', per esempio \"un backup\"), "
            f"prefisso e estensione del nome del file (per esempio takit- e .tar.gz.gpg), massimo_mb (da 1 a {MB_MASSIMI})"]


def controlla_azioni(dove: str, m: dict, cartella_sul_disco: Optional[str]) -> List[str]:
    """Le azioni di un modulo (formato 2): i pulsanti che la console puo' lanciare.

    Regole strette, perche' un'azione gira come amministratore: solo un file .sh dentro la cartella
    del modulo, solo argomenti fissi, nessuna voce che il formato non conosce."""
    errori: List[str] = []
    azioni = m.get("azioni", [])
    if not isinstance(azioni, list):
        return [f"{dove}: 'azioni' deve essere un elenco"]
    if len(azioni) > AZIONI_MASSIME:
        errori.append(f"{dove}: troppe azioni (al massimo {AZIONI_MASSIME})")
    permesse = (CHIAVI_AZIONE + (CHIAVI_AZIONE_FORMATO_4 if almeno(m, 4) else ())
                + (CHIAVI_AZIONE_FORMATO_9 if almeno(m, 9) else ()) + (CHIAVI_AZIONE_FORMATO_11 if almeno(m, 11) else ())
                + (CHIAVI_AZIONE_FORMATO_15 if almeno(m, 15) else ()) + (CHIAVI_AZIONE_FORMATO_19 if almeno(m, 19) else ()))
    visti = set()
    if sum(1 for a in azioni if isinstance(a, dict) and "scorciatoia" in a) > SCORCIATOIE_MASSIME:
        errori.append(f"{dove}: al massimo {SCORCIATOIE_MASSIME} azioni con 'scorciatoia' (sul telefono sono le tessere in cima)")
    for i, a in enumerate(azioni):
        qui = f"{dove}: azione {i + 1}"
        if not isinstance(a, dict):
            errori.append(f"{qui}: deve essere un oggetto")
            continue
        aid = a.get("id")
        if not isinstance(aid, str) or not RE_ID.match(aid):
            errori.append(f"{qui}: 'id' non e' un nome valido")
        elif aid.startswith("sistema-"):
            errori.append(f"{qui}: i nomi che iniziano con 'sistema-' sono riservati alla console")
        elif aid in visti:
            errori.append(f"{qui}: l'azione '{aid}' e' scritta due volte")
        else:
            visti.add(aid)
            qui = f"{dove}: azione '{aid}'"
        for k in sorted(a):
            if k not in permesse and not k.startswith(PREFISSO_LIBERO):
                dal = (" (c'e' dal formato 4)" if k in CHIAVI_AZIONE_FORMATO_4 else
                       " (c'e' dal formato 9)" if k in CHIAVI_AZIONE_FORMATO_9 else
                       " (c'e' dal formato 11)" if k in CHIAVI_AZIONE_FORMATO_11 else
                       " (c'e' dal formato 15)" if k in CHIAVI_AZIONE_FORMATO_15 else
                       " (c'e' dal formato 19)" if k in CHIAVI_AZIONE_FORMATO_19 else "")
                errori.append(f"{qui}: voce '{k}' non prevista in un'azione{dal}")
        if "minuti_massimi" in a and "minuti_massimi" in permesse:
            minuti = a["minuti_massimi"]
            if not isinstance(minuti, int) or isinstance(minuti, bool) or not 16 <= minuti <= MINUTI_MASSIMI:
                errori.append(f"{qui}: 'minuti_massimi' e' un numero da 16 a {MINUTI_MASSIMI}: per quanti minuti il pulsante "
                              "puo' lavorare (senza, 15 come tutti)")
        if "chiede" in a and "chiede" in permesse:
            tipi = TIPI_CAMPO + (TIPI_CAMPO_FORMATO_7 if almeno(m, 7) else ()) + (TIPI_CAMPO_FORMATO_10 if almeno(m, 10) else ())
            errori += _controlla_chiede(qui, a["chiede"], tipi, ricorda=almeno(m, 17))
        if "consegna" in a and "consegna" in permesse:
            errori += _controlla_consegna(qui, a["consegna"], almeno(m, 10), almeno(m, 11), almeno(m, 15))
        if "riceve" in a and "riceve" in permesse:
            errori += _controlla_riceve(qui, a["riceve"])
            # il file arriva con il pulsante: niente campi da scrivere, niente file da dare indietro, nessuna conferma
            # (si e' appena scelto il file), e lo stack da solo non lo preme
            if any(k in a for k in ("chiede", "consegna", "conferma", "ogni_notte")):
                errori.append(f"{qui}: un pulsante che riceve un file non puo' anche chiedere qualcosa, consegnare un file, "
                              "volere una conferma o partire ogni notte")
        if "collaudo" in a and "collaudo" in permesse:
            # una prova che il collaudo lancia da solo, in mezzo alle altre: nessuno risponde e non si scarica niente
            if a["collaudo"] is not True:
                errori.append(f"{qui}: 'collaudo' si scrive true, oppure non si scrive")
            elif any(k in a for k in ("chiede", "consegna", "conferma", "riceve")):
                errori.append(f"{qui}: un'azione con 'collaudo' non puo' chiedere nulla, consegnare o ricevere un file, "
                              "o volere una conferma")
        if "scorciatoia" in a and "scorciatoia" in permesse:
            s = a["scorciatoia"]
            if (not isinstance(s, dict) or sorted(s) != sorted(CHIAVI_SCORCIATOIA)
                    or not all(isinstance(s[k], str) and s[k].strip() == s[k] and s[k] for k in CHIAVI_SCORCIATOIA)
                    or len(s["nome"]) > SCORCIATOIA_NOME_MASSIMO or len(s["sotto"]) > SCORCIATOIA_SOTTO_MASSIMO):
                errori.append(f"{qui}: 'scorciatoia' e' un oggetto con 'nome' (al massimo {SCORCIATOIA_NOME_MASSIMO} caratteri, "
                              f"per esempio \"Nuovo certificato\") e 'sotto' (al massimo {SCORCIATOIA_SOTTO_MASSIMO}, per esempio "
                              "\"per un programma\")")
        if "ogni_notte" in a and "ogni_notte" in permesse:
            # un pulsante che lo stack preme anche da solo: di notte non c'e' nessuno a rispondere
            if a["ogni_notte"] is not True:
                errori.append(f"{qui}: 'ogni_notte' si scrive true, oppure non si scrive")
            elif any(k in a for k in ("chiede", "consegna", "conferma")):
                errori.append(f"{qui}: un'azione con 'ogni_notte' non puo' chiedere nulla, consegnare un file o volere una conferma")
        if not isinstance(a.get("nome"), str) or not a["nome"].strip() or len(a["nome"]) > 80:
            errori.append(f"{qui}: serve un 'nome' (al massimo 80 caratteri)")
        if not isinstance(a.get("descrizione"), str) or len(a["descrizione"]) > 300:
            errori.append(f"{qui}: serve una 'descrizione' (anche vuota, al massimo 300 caratteri)")
        if "evidenza" in a and not isinstance(a["evidenza"], bool):
            errori.append(f"{qui}: 'evidenza' deve essere true o false")
        if "conferma" in a and (not isinstance(a["conferma"], str) or not a["conferma"].strip()
                                or len(a["conferma"]) > 300):
            errori.append(f"{qui}: 'conferma' deve essere una frase (al massimo 300 caratteri)")
        argomenti = a.get("argomenti")
        if (not isinstance(argomenti, list) or len(argomenti) > 8
                or not all(isinstance(x, str) and RE_ARGOMENTO.match(x) for x in argomenti)):
            errori.append(f"{qui}: 'argomenti' deve essere un elenco di al massimo 8 voci della forma --parola")
        file = a.get("file")
        if not isinstance(file, str) or not RE_FILE_AZIONE.match(file) or ".." in file:
            errori.append(f"{qui}: 'file' deve essere un file .sh dentro la cartella del modulo (per esempio azioni/controlla.sh)")
        elif cartella_sul_disco is not None:
            percorso = os.path.join(cartella_sul_disco, file)
            dentro = os.path.realpath(percorso).startswith(os.path.realpath(cartella_sul_disco) + os.sep)
            if os.path.islink(percorso) or not dentro:
                errori.append(f"{qui}: il file {file} deve stare davvero dentro la cartella del modulo (niente collegamenti)")
            elif not os.path.isfile(percorso):
                errori.append(f"{qui}: manca il file {file}")
    return errori


def controlla_pagina(dove: str, m: dict) -> List[str]:
    """La pagina propria di un modulo (formato 2): il pulsante 'Apri' nella console."""
    pagina = m.get("pagina")
    if not isinstance(pagina, dict):
        return [f"{dove}: 'pagina' deve essere un oggetto"]
    errori: List[str] = []
    if not isinstance(pagina.get("nome"), str) or not pagina["nome"].strip() or len(pagina["nome"]) > 40:
        errori.append(f"{dove}: 'pagina.nome' deve essere il testo del pulsante (al massimo 40 caratteri)")
    ha_sottodominio, ha_indirizzo = "sottodominio" in pagina, "indirizzo" in pagina
    if ha_sottodominio == ha_indirizzo:
        errori.append(f"{dove}: 'pagina' deve avere 'sottodominio' oppure 'indirizzo', uno solo dei due")
    elif ha_sottodominio:
        suoi = [i.get("valore") for i in m["indirizzi"] if isinstance(i, dict) and i.get("tipo") == "sottodominio"]
        if pagina["sottodominio"] not in suoi:
            errori.append(f"{dove}: 'pagina.sottodominio' deve essere uno dei sottodomini scritti in 'indirizzi'")
    elif not isinstance(pagina["indirizzo"], str) or not RE_URL.match(pagina["indirizzo"]):
        errori.append(f"{dove}: 'pagina.indirizzo' deve essere un indirizzo https://")
    # dal formato 18 la pagina di un modulo puo' avere altri pulsanti "Apri", ognuno verso un percorso dello stesso
    # sottodominio ("altre": per esempio la pagina di gestione di un programma che ne ha una)
    if "altre" in pagina:
        altre = pagina["altre"]
        if not almeno(m, 18):
            errori.append(f"{dove}: voce 'altre' non prevista in 'pagina' (c'e' dal formato 18)")
        elif not ha_sottodominio or ha_indirizzo:
            errori.append(f"{dove}: 'pagina.altre' vale solo per una pagina con 'sottodominio'")
        elif not isinstance(altre, list) or not 1 <= len(altre) <= MASSIMO_ALTRE_PAGINE:
            errori.append(f"{dove}: 'pagina.altre' deve essere un elenco, da 1 a {MASSIMO_ALTRE_PAGINE} voci")
        else:
            visti = set()
            for n, a in enumerate(altre):
                qui = f"{dove}: 'pagina.altre' voce {n + 1}"
                if not isinstance(a, dict) or sorted(a) != ["nome", "percorso"]:
                    errori.append(f"{qui}: deve avere 'nome' e 'percorso', e nient'altro")
                    continue
                if not isinstance(a["nome"], str) or not a["nome"].strip() or len(a["nome"]) > 40:
                    errori.append(f"{qui}: 'nome' deve essere il testo del pulsante (al massimo 40 caratteri)")
                if (not isinstance(a["percorso"], str) or not RE_PERCORSO_WEB.match(a["percorso"]) or a["percorso"] == "/"
                        or a["percorso"].startswith("//") or ".." in a["percorso"]):
                    errori.append(f"{qui}: 'percorso' deve essere un percorso della pagina, come /gestione.html")
                elif a["percorso"] in visti:
                    errori.append(f"{qui}: il percorso {a['percorso']} e' scritto due volte")
                visti.add(a.get("percorso"))
    for k in sorted(pagina):
        if k not in ("nome", "sottodominio", "indirizzo", "altre") and not k.startswith(PREFISSO_LIBERO):
            errori.append(f"{dove}: voce '{k}' non prevista in 'pagina'")
    return errori


def controlla_interfacce(dati, dove: str = "moduli/interfacce.json") -> Tuple[Dict[str, dict], List[str]]:
    if not isinstance(dati, dict) or not isinstance(dati.get("interfacce"), list):
        return {}, [f"{dove}: deve contenere un elenco 'interfacce'"]
    errori: List[str] = []
    if dati.get("formato") not in FORMATI:
        errori.append(f"{dove}: 'formato' deve essere uno tra {', '.join(map(str, FORMATI))}")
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
        # (21/11/2026) usata da programmi fuori dallo stack: i telefoni che si arruolano, gli altri server federati
        if "usata_da_fuori" in voce and not isinstance(voce["usata_da_fuori"], bool):
            errori.append(f"{dove}: nell'interfaccia '{iid}' 'usata_da_fuori' deve essere true o false")
        trovate[iid] = voce
    return trovate, errori


def controlla_modulo(cartella: str, m, interfacce: Dict[str, dict], dove: Optional[str] = None,
                     cartella_sul_disco: Optional[str] = None) -> List[str]:
    """Controlla una scheda da sola: forma, valori ammessi, interfacce note.

    Se si dice dov'e' la cartella del modulo sul disco, controlla anche che i file delle azioni ci siano."""
    dove = dove or f"moduli/{cartella}/modulo.json"
    if not isinstance(m, dict):
        return [f"{dove}: deve essere un oggetto JSON"]
    errori = _tipi_giusti(dove, m, CHIAVI_MODULO)
    if errori:
        return errori
    if m["formato"] not in FORMATI:
        errori.append(f"{dove}: 'formato' deve essere uno tra {', '.join(map(str, FORMATI))}")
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
        if ind.get("tipo") == "sottodomini":
            errori += _controlla_sottodomini(qui, m, ind)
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

    formato = m["formato"] if m["formato"] in FORMATI else 1
    if formato >= 2:
        if "azioni" in m:
            errori += controlla_azioni(dove, m, cartella_sul_disco)
        if "pagina" in m:
            errori += controlla_pagina(dove, m)
        if "icona" in m and m["icona"] not in ICONE:
            errori.append(f"{dove}: 'icona' deve essere uno di questi nomi: {', '.join(ICONE)}")
    if formato >= 3:
        errori += controlla_formato_3(dove, m, cartella_sul_disco)
    return errori


def _file_del_modulo(dove: str, che_cosa: str, file, regola, cartella_sul_disco: Optional[str]) -> List[str]:
    """Un file che la scheda nomina: deve stare davvero dentro la cartella del modulo."""
    if not isinstance(file, str) or not regola.match(file) or ".." in file:
        return [f"{dove}: {che_cosa} deve essere un file dentro la cartella del modulo"]
    if cartella_sul_disco is None:
        return []
    percorso = os.path.join(cartella_sul_disco, file)
    if os.path.islink(percorso) or not os.path.realpath(percorso).startswith(os.path.realpath(cartella_sul_disco) + os.sep):
        return [f"{dove}: {che_cosa}: il file {file} deve stare davvero dentro la cartella del modulo (niente collegamenti)"]
    return [] if os.path.isfile(percorso) else [f"{dove}: {che_cosa}: manca il file {file}"]


def _controlla_percorsi(qui: str, m: dict, x: dict) -> List[str]:
    """Formato 20: i percorsi di una pagina serviti da un altro modulo, dopo aver chiesto alla pagina il permesso."""
    v = x["percorsi"]
    if (not almeno(m, 20) or x.get("tipo") != "sottodominio" or x.get("accesso") != "pubblico" or "porta_locale" not in x
            or not isinstance(v, list) or not 1 <= len(v) <= MASSIMO_PERCORSI):
        return [f"{qui}: 'percorsi' (dal formato 20) e' un elenco, da 1 a {MASSIMO_PERCORSI}, su un sottodominio 'pubblico' "
                "con la sua 'porta_locale'"]
    errori, visti = [], []
    for p in v:
        if not isinstance(p, dict) or set(p) != {"percorso", "modulo", "porta", "permesso", "argomento"}:
            errori.append(f"{qui}: ogni voce di 'percorsi' ha 'percorso', 'modulo', 'porta', 'permesso' e 'argomento', e nient'altro")
            continue
        if not isinstance(p["percorso"], str) or not RE_PERCORSO_DI_ALTRI.match(p["percorso"]):
            errori.append(f"{qui}: 'percorsi': un percorso e' come /video/*: inizia con / e finisce con /*, mai l'intera pagina")
        elif any(p["percorso"].startswith(a[:-1]) or a.startswith(p["percorso"][:-1]) for a in visti):
            errori.append(f"{qui}: 'percorsi': {p['percorso']} coincide in parte con un altro")
        else:
            visti.append(p["percorso"])
        if not isinstance(p["modulo"], str) or not RE_ID.match(p["modulo"]) or p["modulo"] == m["id"]:
            errori.append(f"{qui}: 'percorsi': 'modulo' e' il nome di un altro modulo")
        if not isinstance(p["porta"], int) or isinstance(p["porta"], bool) or not 1024 <= p["porta"] <= 65535:
            errori.append(f"{qui}: 'percorsi': 'porta' e' la porta, su questo server, dell'altro modulo")
        if (not isinstance(p["permesso"], str) or not RE_PERCORSO_WEB.match(p["permesso"]) or p["permesso"] == "/"
                or p["permesso"].startswith("//") or ".." in p["permesso"] or "?" in p["permesso"]):
            errori.append(f"{qui}: 'percorsi': 'permesso' e' il percorso della pagina a cui si chiede se la persona puo', senza '?'")
        if not isinstance(p["argomento"], str) or not re.match(r"^[a-z]{1,20}$", p["argomento"]):
            errori.append(f"{qui}: 'percorsi': 'argomento' e' il nome con cui si dice alla pagina quale flusso, in lettere minuscole")
    return errori


def controlla_formato_3(dove: str, m: dict, cartella_sul_disco: Optional[str]) -> List[str]:
    """Le voci che servono a una macchina: come si misura il modulo, dove stanno i suoi dati, i suoi servizi."""
    errori: List[str] = []
    c = m["controllo"]
    porta_buona = lambda x: isinstance(x, int) and not isinstance(x, bool) and 1 <= x <= 65535  # noqa: E731
    if "porta" in c and (c.get("tipo") not in ("tcp", "http") or not porta_buona(c["porta"])):
        errori.append(f"{dove}: 'controllo.porta' vale solo per i controlli tcp e http, ed e' un numero di porta")
    if "percorso" in c and (c.get("tipo") != "http" or not isinstance(c["percorso"], str)
                            or not RE_PERCORSO_WEB.match(c["percorso"])):
        errori.append(f"{dove}: 'controllo.percorso' vale solo per i controlli http, e inizia con /")
    if "file" in c:
        if c.get("tipo") != "stato":
            errori.append(f"{dove}: 'controllo.file' vale solo per i controlli di tipo stato")
        else:
            errori += _file_del_modulo(dove, "'controllo.file'", c["file"], RE_FILE_AZIONE, cartella_sul_disco)
    for chiave in ("in_piu", "rimedio"):
        if chiave in c and not almeno(m, 6):
            errori.append(f"{dove}: 'controllo.{chiave}' c'e' dal formato 6")
    if almeno(m, 6) and "in_piu" in c:
        if c.get("tipo") not in ("tcp", "http"):
            errori.append(f"{dove}: 'controllo.in_piu' si aggiunge a un controllo tcp o http")
        else:
            errori += _file_del_modulo(dove, "'controllo.in_piu'", c["in_piu"], RE_FILE_AZIONE, cartella_sul_disco)
    if almeno(m, 6) and "rimedio" in c:
        pulsanti = {a.get("id"): a for a in m.get("azioni", []) if isinstance(a, dict)}
        pulsante = pulsanti.get(c["rimedio"]) if isinstance(c["rimedio"], str) else None
        if "in_piu" not in c:
            errori.append(f"{dove}: 'controllo.rimedio' vale solo insieme a 'controllo.in_piu'")
        elif pulsante is None:
            errori.append(f"{dove}: 'controllo.rimedio' deve essere l'id di un pulsante di questo modulo")
        elif any(k in pulsante for k in ("chiede", "consegna", "conferma", "riceve")):
            errori.append(f"{dove}: il pulsante del rimedio non puo' chiedere nulla, ricevere o consegnare un file o volere "
                          "una conferma: lo preme lo stack, da solo")
    for i, d in enumerate(m["dati"]):
        if not isinstance(d, dict):
            continue
        qui = f"{dove}: dati {i + 1}"
        if "percorso" in d and "esporta" in d:
            errori.append(f"{qui}: 'percorso' oppure 'esporta', non tutti e due")
        if "percorso" in d and (not isinstance(d["percorso"], str) or not RE_RELATIVO.match(d["percorso"])
                                or ".." in d["percorso"]):
            errori.append(f"{qui}: 'percorso' e' una cartella o un file dentro i dati del modulo, senza / all'inizio")
        if "esporta" in d:
            errori += _file_del_modulo(qui, "'esporta'", d["esporta"], RE_FILE_AZIONE, cartella_sul_disco)
        if "rimetti" in d:
            if not almeno(m, 9):
                errori.append(f"{qui}: 'rimetti' c'e' dal formato 9")
            elif "esporta" not in d:
                errori.append(f"{qui}: 'rimetti' va insieme a 'esporta': un dato con 'percorso' lo rimette lo stack")
            else:
                errori += _file_del_modulo(qui, "'rimetti'", d["rimetti"], RE_FILE_AZIONE, cartella_sul_disco)
    for i, x in enumerate(m["indirizzi"]):
        if isinstance(x, dict) and "porta_locale" in x and (x.get("tipo") != "sottodominio"
                                                             or not porta_buona(x["porta_locale"])):
            errori.append(f"{dove}: indirizzo {i + 1}: 'porta_locale' vale solo per un sottodominio, ed e' un numero di porta")
        if isinstance(x, dict) and "aperti" in x:
            a = x["aperti"]
            if (not almeno(m, 5) or x.get("tipo") != "sottodominio" or x.get("accesso") not in ("login", "login-amministratori")
                    or not isinstance(a, list) or not 1 <= len(a) <= MASSIMO_APERTI or len(set(map(str, a))) != len(a)
                    or not all(isinstance(p, str) and RE_PERCORSO_APERTO.match(p) and p not in ("/", "/*") for p in a)):
                errori.append(f"{dove}: indirizzo {i + 1}: 'aperti' (dal formato 5) e' un elenco di percorsi, da 1 a "
                              f"{MASSIMO_APERTI}, che un sottodominio dietro al login lascia aperti a chi non e' entrato: "
                              "ognuno inizia con / e puo' finire con *; non l'intera pagina")
        if isinstance(x, dict) and "registrazione" in x:
            r, a = x["registrazione"], x.get("aperti")
            if (not almeno(m, 16) or x.get("tipo") != "sottodominio" or x.get("accesso") != "login"
                    or not isinstance(r, str) or not RE_PERCORSO_REGISTRAZIONE.match(r) or not isinstance(a, list)
                    or not any(isinstance(p, str) and (p == r or (p.endswith("*") and r.startswith(p[:-1]))) for p in a)):
                errori.append(f"{dove}: indirizzo {i + 1}: 'registrazione' (dal formato 16) e' il percorso, su un sottodominio "
                              "dietro al login, dove chi non ha un account lo chiede: inizia con / e deve essere tra gli 'aperti'")
        if isinstance(x, dict) and "percorsi" in x:
            errori += _controlla_percorsi(f"{dove}: indirizzo {i + 1}", m, x)
        if isinstance(x, dict) and "certificato_pubblico" in x and (
                not almeno(m, 4) or x["certificato_pubblico"] is not True
                or x.get("tipo") != "sottodominio" or x.get("accesso") != "certificato"):
            errori.append(f"{dove}: indirizzo {i + 1}: 'certificato_pubblico' (dal formato 4) si scrive true, e solo su un "
                          "sottodominio a cui si entra con il certificato: chiede all'ingresso un certificato pubblico per quel nome")
    if "servizi" in m and isinstance(m["servizi"], dict) and "sistema" in m["servizi"] and almeno(m, 8):
        errori += _controlla_servizi_di_sistema(dove, m, cartella_sul_disco)
    elif "servizi" in m:
        servizi = m["servizi"]
        # (formato 18) anche un modulo con Docker puo' avere "togli": il file che toglie, quando il modulo si disinstalla,
        # quello che il modulo ha messo fuori dai suoi contenitori (per esempio il suo collegamento al login)
        note = ({"file", "accesso_protetto", "prepara", "dopo"} | ({"chiede"} if almeno(m, 4) else set())
                | ({"registri"} if almeno(m, 12) else set()) | ({"togli"} if almeno(m, 18) else set()))
        if not isinstance(servizi, dict) or set(servizi) - note:
            dal_8 = isinstance(servizi, dict) and bool({"sistema", "togli"} & set(servizi))
            errori.append(f"{dove}: 'servizi' deve avere la voce 'file' e niente altro di sconosciuto"
                          + (" ('chiede' c'e' dal formato 4)" if isinstance(servizi, dict) and "chiede" in servizi else "")
                          + (" ('registri' c'e' dal formato 12)" if isinstance(servizi, dict) and "registri" in servizi else "")
                          + (" ('sistema' e 'togli' ci sono dal formato 8, e vanno insieme; 'togli' con 'file' dal formato 18)"
                             if dal_8 else ""))
        else:
            if "chiede" in servizi:     # le domande fatte all'installazione: le risposte restano, quindi niente password
                errori += _controlla_chiede(f"{dove}: 'servizi'", servizi["chiede"], tipi_da_conservare(m))
            errori += _file_del_modulo(dove, "'servizi.file'", servizi.get("file"), RE_FILE_SERVIZI, cartella_sul_disco)
            for gancio in ("prepara", "dopo", "togli"):      # file lanciati dal motore prima e dopo l'accensione, e alla fine
                if gancio in servizi:
                    errori += _file_del_modulo(dove, f"'servizi.{gancio}'", servizi[gancio], RE_FILE_AZIONE, cartella_sul_disco)
            if "registri" in servizi:
                errori += _controlla_registri(dove, servizi)
            if "accesso_protetto" in servizi and not porta_buona(servizi["accesso_protetto"]):
                errori.append(f"{dove}: 'servizi.accesso_protetto' e' la porta locale a cui l'ingresso chiede se uno e' entrato")
    if "pacchetto" in m:
        p = m["pacchetto"]
        buono = (isinstance(p, dict) and set(p) <= {"nome", "descrizione", "prefisso", "estensione", "massimo_mb", "dentro"}
                 and isinstance(p.get("nome"), str) and 0 < len(p["nome"].strip()) <= 80
                 and isinstance(p.get("descrizione"), str) and len(p["descrizione"]) <= 400
                 and isinstance(p.get("prefisso"), str) and RE_PEZZO_DI_NOME.match(p["prefisso"])
                 and p.get("estensione") in (".zip",)
                 and isinstance(p.get("massimo_mb"), int) and not isinstance(p["massimo_mb"], bool) and 1 <= p["massimo_mb"] <= 8192
                 and isinstance(p.get("dentro", []), list) and len(p.get("dentro", [])) <= 10
                 and all(isinstance(x, str) and RE_DENTRO.match(x) and ".." not in x for x in p.get("dentro", [])))
        if not buono:
            errori.append(f"{dove}: 'pacchetto' descrive un file da caricare nella console: nome, descrizione, prefisso, "
                          "estensione (.zip), massimo_mb e, se serve, che cosa deve esserci dentro")
    if "versione" in m:
        v = m["versione"]
        novita = v.get("novita", {}) if isinstance(v, dict) else None
        segreti = m.get("segreti") if isinstance(m.get("segreti"), list) else []
        chiavi_novita = ({"github", "togli"} | ({"passo"} if almeno(m, 14) else set())
                         | ({"registro", "accesso"} if almeno(m, 18) else set()))
        buona = (isinstance(v, dict) and set(v) <= {"variabile", "provata", "novita"} | ({"prova"} if almeno(m, 13) else set())
                 and isinstance(v.get("variabile"), str) and RE_SEGRETO.match(v["variabile"])
                 and isinstance(v.get("provata"), str) and RE_VERSIONE.match(v["provata"])
                 and isinstance(novita, dict) and set(novita) <= chiavi_novita
                 and ("github" not in novita or (isinstance(novita["github"], str) and RE_PROGETTO_GITHUB.match(novita["github"])))
                 and isinstance(novita.get("togli", ""), str) and len(novita.get("togli", "")) <= 30
                 # (formato 14) "passo": quanti numeri fanno la versione principale di un programma che si aggiorna una
                 # principale alla volta (Authentik: 2, "2026.8"). Lo stack propone la principale subito dopo quella in uso
                 and ("passo" not in novita or (isinstance(novita["passo"], int) and not isinstance(novita["passo"], bool)
                                                and 1 <= novita["passo"] <= 3 and "github" in novita))
                 # (formato 18) "registro": le versioni sono le etichette di un'immagine in un registro privato, al posto
                 # dei rilasci su GitHub; "accesso" nomina i due segreti del modulo con nome utente e token di sola lettura
                 and ("registro" not in novita or (isinstance(novita["registro"], str) and RE_IMMAGINE_IN_REGISTRO.match(novita["registro"])
                                                   and "github" not in novita and "togli" not in novita
                                                   and isinstance(novita.get("accesso"), list) and len(novita["accesso"]) == 2
                                                   and len(set(map(str, novita["accesso"]))) == 2
                                                   and all(isinstance(x, str) and x in segreti for x in novita["accesso"])))
                 and ("accesso" not in novita or "registro" in novita))
        if not buona:
            errori.append(f"{dove}: 'versione' deve avere 'variabile' e 'provata'; 'novita' dice dove guardare se ne esce una nuova"
                          + (" ('prova' c'e' dal formato 13)" if isinstance(v, dict) and "prova" in v else "")
                          + (" ('passo', da 1 a 3, c'e' dal formato 14 e vuole 'github')"
                             if isinstance(novita, dict) and "passo" in novita else "")
                          + (" ('registro', un'immagine come host/proprietario/nome, c'e' dal formato 18, sta al posto di "
                             "'github' e vuole 'accesso': i nomi di due segreti del modulo, utente e token)"
                             if isinstance(novita, dict) and ("registro" in novita or "accesso" in novita) else ""))
        elif "prova" in v:
            # (formato 13) il controllo di compatibilita' di una versione nuova con lo stack: leggero, senza accendere
            # nulla (file, minuti); se il modulo la sa fare, anche la prova su una copia, solo a mano (a_fondo)
            p = v["prova"]
            numero = lambda x, da, a: isinstance(x, int) and not isinstance(x, bool) and da <= x <= a  # noqa: E731
            fondo = p.get("a_fondo", {}) if isinstance(p, dict) else None
            if not (isinstance(p, dict) and set(p) <= {"file", "minuti", "a_fondo"} and "file" in p
                    and numero(p.get("minuti", 10), 1, 30)
                    and isinstance(fondo, dict) and set(fondo) <= {"memoria_mb", "minuti", "di_notte"}
                    and numero(fondo.get("memoria_mb", 0), 0, 16384) and numero(fondo.get("minuti", 30), 1, 120)
                    and fondo.get("di_notte", False) in (True, False)):
                errori.append(f"{dove}: 'versione.prova' dice il file che controlla se una versione nuova e' compatibile "
                              "('file') e per quanto puo' lavorare ('minuti', da 1 a 30); 'a_fondo', se c'e', dice che lo "
                              "stesso file sa provarla anche su una copia del modulo, con quanta memoria libera "
                              "('memoria_mb', fino a 16384), per quanto ('minuti', da 1 a 120) e se il server la fa da "
                              "solo di notte ('di_notte': true o false)")
            else:
                errori += _file_del_modulo(dove, "'versione.prova.file'", p["file"], RE_FILE_AZIONE, cartella_sul_disco)
    if "segreti_forniti" in m:
        forniti = m["segreti_forniti"]
        if not isinstance(forniti, list) or not set(x for x in forniti if isinstance(x, str)) <= set(m["segreti"]) \
                or not all(isinstance(x, str) for x in forniti):
            errori.append(f"{dove}: 'segreti_forniti' elenca, tra i segreti del modulo, quelli che deve dare l'amministratore")
    return errori


def azioni_di(m: dict) -> List[dict]:
    """Le azioni di una scheda gia' controllata. Una scheda di formato 1 non ne ha, qualunque cosa ci sia scritto."""
    return list(m.get("azioni", [])) if almeno(m, 2) else []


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
    if p["formato"] not in FORMATI:
        errori.append(f"{dove}: 'formato' deve essere uno tra {', '.join(map(str, FORMATI))}")
    if p["id"] + ".json" != nome_file:
        errori.append(f"{dove}: 'id' ({p['id']}) deve essere uguale al nome del file")
    if p["stato"] not in STATI_PROFILO:
        errori.append(f"{dove}: 'stato' deve essere uno tra {', '.join(STATI_PROFILO)}")
    errori += _elenco_di_id(dove, "moduli", p["moduli"])
    errori += _elenco_di_id(dove, "esterni", p["esterni"])
    if "aggiuntivi" in p:
        if not isinstance(p["aggiuntivi"], list):
            errori.append(f"{dove}: 'aggiuntivi' deve essere un elenco di moduli")
        errori += _elenco_di_id(dove, "aggiuntivi", p["aggiuntivi"])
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


def aggiuntivi_dei_profili(profili: Dict[str, dict], effettivi: Dict[str, Tuple[List[str], List[str]]]
                           ) -> Dict[str, List[str]]:
    """Per ogni profilo, i moduli aggiuntivi: i suoi e quelli del profilo che estende."""
    def di(pid: str, visti: Tuple[str, ...] = ()) -> List[str]:
        p = profili[pid]
        padre = p.get("estende")
        base = di(padre, visti + (pid,)) if padre in effettivi and padre not in visti else []
        return _senza_doppioni(base + [x for x in p.get("aggiuntivi", []) if isinstance(x, str)])
    return {pid: di(pid) for pid in effettivi}


def controlla_registrazione(dove: str, nel_profilo: List[str], moduli: dict) -> List[str]:
    """In un profilo una sola pagina puo' essere quella dove si chiede un account: il login ha un collegamento solo."""
    chi = [mid for mid in nel_profilo if mid in moduli and any(
        isinstance(x, dict) and "registrazione" in x for x in moduli[mid].get("indirizzi", []))]
    return [f"{dove}: 'registrazione' la possono avere una pagina sola, e qui ce l'hanno {', '.join(sorted(chi))}"] if len(chi) > 1 else []


def controlla_aggiuntivi(dove: str, nel_profilo: List[str], aggiuntivi: List[str],
                         moduli: Dict[str, dict], interfacce: Dict[str, dict]) -> List[str]:
    """I moduli necessari devono bastare a se stessi: un modulo aggiuntivo su un server puo' non esserci."""
    errori: List[str] = []
    for mid in aggiuntivi:
        if mid not in nel_profilo:
            errori.append(f"{dove}: '{mid}' e' tra gli aggiuntivi ma non tra i moduli del profilo")
        elif (mid in moduli and moduli[mid]["origine"]["uso"] == "interno" and not isinstance(moduli[mid].get("servizi"), dict)
              and mid not in SI_PUO_FARE_SENZA):
            errori.append(f"{dove}: '{mid}' fa parte dello stack e non se ne fa a meno: non puo' essere aggiuntivo")
    necessari = [mid for mid in nel_profilo if mid in moduli and mid not in aggiuntivi]
    offerte = {iid for mid in necessari for iid in moduli[mid]["offre"]}
    in_piu = {iid for mid in aggiuntivi if mid in moduli for iid in moduli[mid]["offre"]}
    for mid in necessari:
        for dip in moduli[mid]["richiede"]:
            if dip in aggiuntivi:
                errori.append(f"{dove}: '{mid}' e' necessario ma richiede '{dip}', che e' aggiuntivo")
        for iid in moduli[mid]["usa"]:
            if iid in interfacce and not interfacce[iid].get("esterna") and iid not in offerte and iid in in_piu:
                errori.append(f"{dove}: '{mid}' e' necessario ma usa '{iid}', che offre solo un modulo aggiuntivo")
    return errori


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
    for mid in presenti:                  # formato 20: chi serve un percorso di una pagina deve esistere
        for ind in moduli[mid]["indirizzi"]:
            for p in (ind.get("percorsi") or [] if isinstance(ind, dict) and isinstance(ind.get("percorsi"), list) else []):
                if isinstance(p, dict) and p.get("modulo") not in moduli:
                    errori.append(f"{dove}: '{mid}' affida un percorso a '{p.get('modulo')}', che non esiste")
    # formato 8: i sottodomini di un elenco ("meshtastic-*") non devono poter coincidere con un sottodominio fisso di un
    # altro modulo, ne' con quelli di un altro elenco
    prefissi = {v[:-1]: chi for (t, v), chi in usati.items() if t == "sottodomini" and isinstance(v, str) and v.endswith("*")}
    for (t, v), chi in usati.items():
        if not isinstance(v, str):
            continue
        for prefisso, suo in prefissi.items():
            if t == "sottodominio" and v.startswith(prefisso):
                errori.append(f"{dove}: il sottodominio '{v}' di '{chi}' potrebbe coincidere con uno di quelli di "
                              f"'{suo}' ('{prefisso}*')")
            elif t == "sottodomini" and v[:-1] != prefisso and v[:-1].startswith(prefisso):
                errori.append(f"{dove}: i sottodomini '{v}' di '{chi}' potrebbero coincidere con quelli di '{suo}' "
                              f"('{prefisso}*')")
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
            sul_disco = os.path.join(cartella, "moduli", nome)
            errori = controlla_modulo(nome, dati, s.interfacce, dove, sul_disco)
            if not errori and nome in s.moduli:
                errori = [f"{dove}: il modulo '{nome}' esiste gia' ({s.dove_modulo[nome]})"]
            s.errori += errori
            if not errori:
                s.moduli[nome] = dati
                s.estensione_di[nome] = etichetta
                s.dove_modulo[nome] = dove
                s.cartella_di[nome] = sul_disco
                s.avvisi += _voci_sconosciute(dove, dati, voci_note_del_modulo(dati))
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
    s.aggiuntivi = aggiuntivi_dei_profili(s.profili, s.effettivi)
    for pid in sorted(s.effettivi):
        s.errori += controlla_aggiuntivi(s.dove_profilo[pid], s.effettivi[pid][0], s.aggiuntivi[pid], s.moduli, s.interfacce)
        s.errori += controlla_registrazione(s.dove_profilo[pid], s.effettivi[pid][0], s.moduli)

    in_profilo = {mid for nel_profilo, _ in s.effettivi.values() for mid in nel_profilo}
    for mid in sorted(s.moduli):
        m = s.moduli[mid]
        if m["origine"]["licenza"] in LICENZE_APERTE:
            s.avvisi.append(f"{mid}: licenza {m['origine']['licenza']}")
        if mid not in in_profilo:
            s.avvisi.append(f"{mid}: non e' in nessun profilo")
    usate = {iid for m in s.moduli.values() for iid in m["usa"] + m["usa_se_presente"]}
    for iid in sorted(s.interfacce):
        if iid not in usate and not s.interfacce[iid].get("usata_da_fuori"):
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
        "| Modulo | Cosa fa | Viene da | Stato nello stack |",
        "|---|---|---|---|",
    ]
    for mid in sorted(s.moduli):
        m = s.moduli[mid]
        estensione = f" — estensione {s.estensione_di[mid]}" if s.estensione_di.get(mid) else ""
        righe.append("| {nome} (`{mid}`){est} | {cosa} | {origine} | {stato} |".format(
            nome=_cella(m["nome"]), mid=mid, est=estensione, cosa=_cella(m["descrizione"]),
            origine=_cella(m["origine"]["progetto"]), stato=m["stato"]))
    righe += ["", "## Chi offre e chi usa ogni interfaccia", "",
              "| Interfaccia | A cosa serve | La offre | La usa |", "|---|---|---|---|"]
    for iid in sorted(s.interfacce):
        voce = s.interfacce[iid]
        offre = sorted(mid for mid, m in s.moduli.items() if iid in m["offre"])
        usa = sorted(mid for mid, m in s.moduli.items() if iid in m["usa"])
        forse = sorted(mid for mid, m in s.moduli.items() if iid in m["usa_se_presente"])
        chi_offre = "servizio esterno" if voce.get("esterna") else (", ".join(offre) or "nessuno")
        da_fuori = ["fuori dallo stack"] if voce.get("usata_da_fuori") else []
        chi_usa = ", ".join(usa + [f"{mid} (se c'è)" for mid in forse] + da_fuori) or "nessuno"
        righe.append(f"| {_cella(voce['nome'])} (`{iid}`) | {_cella(voce['descrizione'])} | {chi_offre} | {chi_usa} |")
    righe += ["", "## Profili", ""]
    for pid in sorted(s.profili):
        p = s.profili[pid]
        nel_profilo, esterni = s.effettivi.get(pid, (p["moduli"], p["esterni"]))
        righe += [f"### {p['nome']} (`{pid}`, {p['stato']})", "", p["descrizione"], ""]
        if p.get("estende"):
            righe += [f"Estende `{p['estende']}` e aggiunge: " + (", ".join(p["moduli"]) or "niente") + ".", ""]
        in_piu = [mid for mid in s.aggiuntivi.get(pid, []) if mid in nel_profilo]
        if in_piu:
            righe += ["Moduli necessari: " + ", ".join(mid for mid in nel_profilo if mid not in in_piu) + ".", "",
                      "Moduli aggiuntivi (si installano su richiesta e si possono togliere): " + ", ".join(in_piu) + ".", ""]
        else:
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
    ap.add_argument("--senza-note", action="store_true",
                    help="non elenca le note per chi sviluppa (lo usa il pulsante della console): solo quante sono")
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
    if s.avvisi and a.senza_note:
        # (4/12/2026) "video: non e' in nessun profilo" e simili sono appunti per chi scrive i moduli: nel collaudo e
        # nel pulsante di chi amministra facevano pensare a qualcosa da sistemare sul server
        quante = len(s.avvisi)
        print(f"  ({'una nota' if quante == 1 else str(quante) + ' note'} per chi sviluppa i moduli: non riguardano questo server)")
    elif s.avvisi:
        print(f"Da guardare ({len(s.avvisi)}):")
        for avviso in s.avvisi:
            print(f"  ! {avviso}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
