#!/usr/bin/env python3
"""Il collaudo del server: tutte le prove che non cambiano niente, in fila, con un risultato solo.

24/11/2026, risposta alla proposta di Claude ("Oggi le prove le fai tu, una pagina alla volta, e mi riporti i
risultati"): "Procedi". Ogni modulo ha gia' i suoi pulsanti di prova (i collegamenti del portale, l'elenco di utenti e
gruppi, l'email di prova, la verifica del backup...): dal formato 15 delle schede quelli che non chiedono niente e non
cambiano niente di importante si dichiarano con "collaudo": true, e questo programma li preme uno dopo l'altro, sui
moduli in uso, nell'ordine in cui i moduli si accendono. Prima guarda se i moduli rispondono e che cosa ha detto
l'ultimo giro di sorveglianza sul server. Alla fine dice in poche righe che cosa non va, e lascia un file con tutto,
da mandare a chi cura lo stack.

Non ripara niente, e una prova che non passa non ferma le altre. Quello che non puo' provare da solo (rimettere un
backup, un telefono vero) lo elenca.

    python3 strumenti/collaudo.py --impianto /etc/takit-stack/impianto.json
"""
import argparse
import os
import re
import sys
import time
from typing import List, Optional, Tuple

QUI = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, QUI)

import controlla  # noqa: E402
import copie  # noqa: E402
import misure as macchina  # noqa: E402
import piano  # noqa: E402
import salute  # noqa: E402
from impianto import (ATTESA_SCRIPT, Impianto, ambiente_azione, carica_stack, file_sicuro, in_uso,  # noqa: E402
                      interfacce_pronte, lancia_e_segui, leggi_impianto, leggi_installati, leggi_json, leggi_segreti,
                      moduli_in_uso, nascondi_segreti)

TEMPO_IN_TUTTO = 55 * 60        # il pulsante del collaudo ha 60 minuti: le prove ne usano al massimo 55
RIGHE_PER_PROVA = 6             # di ogni prova, nel risultato della console, le prime righe del suo "In breve"
RIGHE_DEL_VERDETTO = 6          # la console mostra subito otto righe: il verdetto, queste sei, la durata
UTENTE = "takit-collaudo"       # se il programma e' lanciato a mano, senza la console
# i due pezzi dello stack di cui un server puo' fare a meno, ma che a un server in uso servono: senza posta gli avvisi
# non arrivano a nessuno, senza backup un disco rotto vuol dire ricominciare da capo
SERVONO = ("posta", "copie")


def prove_del_collaudo(s, imp: Impianto) -> List[Tuple[str, dict, dict]]:
    """(modulo, scheda, pulsante) delle prove da fare: i pulsanti con "collaudo" dei moduli in uso, nell'ordine in cui i
    moduli si accendono."""
    installati = leggi_installati(imp)
    fuori = []
    for mid in piano.ordine(moduli_in_uso(s, imp), s.moduli):
        m = s.moduli[mid]
        if not controlla.almeno(m, 15) or not in_uso(s, imp, mid, installati):
            continue
        fuori += [(mid, m, a) for a in m.get("azioni", []) if a.get("collaudo") is True]
    return fuori


def in_breve(uscita: str) -> List[str]:
    """Le righe "In breve" di un risultato; se non ci sono, le ultime scritte."""
    tutte = [r.rstrip() for r in uscita.split("\n")]
    if "== In breve" in tutte:
        dopo = tutte[tutte.index("== In breve") + 1:]
        fine = next((i for i, r in enumerate(dopo) if r.startswith("== ")), len(dopo))
        return [r for r in dopo[:fine] if r.strip()]
    return [r for r in tutte if r.strip() and not r.startswith("== ")][-RIGHE_PER_PROVA:]


def perche_no(righe: List[str], codice: int) -> str:
    """La riga che dice perche' una prova non e' passata."""
    for r in righe:
        if r.lstrip().startswith(("ERRORE", "✖")):
            return r.strip()[:240]
    for r in righe:
        if r.lstrip().startswith("!"):
            return r.strip()[:240]
    return (righe[-1].strip()[:240] if righe else "") or f"è finita con il codice {codice}, senza dire perché"


def poche(non_va: List[str], da_guardare: List[str], spazio: int = RIGHE_DEL_VERDETTO) -> List[str]:
    """Le righe da mostrare subito sotto il verdetto: prima quello che non va, poi quello che e' da guardare; di quello
    che non ci sta si dice quanto e', e sta per intero nei dettagli e nel file."""
    righe = list(non_va)
    if len(non_va) > spazio - 1:
        righe = non_va[:spazio - 2] + [f"✖ e altre {len(non_va) - (spazio - 2)} anomalie (nei dettagli e nel file)"]
    resta = spazio - len(righe)
    if len(da_guardare) <= resta:
        return righe + list(da_guardare)
    mostrate = da_guardare[:resta - 1]
    quante = len(da_guardare) - len(mostrate)
    if mostrate:
        resto = "! e altri " + str(quante) + " punti" if quante > 1 else "! e un altro punto"
    else:
        resto = f"! {quante} punti" if quante > 1 else "! un punto"
    return righe + mostrate + [resto + " da verificare (nei dettagli e nel file)"]


RE_INDIRIZZO_DI_POSTA = re.compile(r"\b([A-Za-z0-9])[A-Za-z0-9._%+-]*@((?:[A-Za-z0-9-]+\.)+[A-Za-z]{2,})\b")


def senza_indirizzi(testo: str) -> str:
    """Il file del collaudo si manda a chi cura lo stack: gli indirizzi di posta delle persone ci stanno accorciati
    (a…@esempio.it). Chi amministra li vede per intero nel risultato del pulsante "Invia un'email di prova"."""
    return RE_INDIRIZZO_DI_POSTA.sub(lambda m: f"{m.group(1)}…@{m.group(2)}", testo)


def tante(n: int, di: int) -> str:
    return f"{n} prova superata su {di}" if n == 1 else f"{n} prove superate su {di}"


def quanto(secondi: float) -> str:
    return f"{int(secondi)} s" if secondi < 90 else f"{int(secondi // 60)} min"


def collauda(imp: Impianto, consegna: Optional[str] = None) -> int:
    s = carica_stack(imp)
    if s.errori:
        print("== In breve\nERRORE: le schede dei moduli hanno errori: il collaudo non parte. Li dice \"Controlla le schede\".")
        return 2
    segreti = leggi_segreti(imp)
    utente = os.environ.get("TAKIT_UTENTE") or UTENTE
    inizio = time.time()
    intero: List[str] = []                 # tutto, per il file da scaricare
    non_va: List[str] = []                 # le righe del verdetto
    da_guardare: List[str] = []

    def dici(riga: str = "", solo_nel_file: bool = False) -> None:
        intero.append(riga)
        if not solo_nel_file:
            print(riga, flush=True)

    dici(f"== Collaudo del server {imp.dominio}")
    numero, codice_dello_stack = copie.versione_della_console(imp.radice), macchina.versione_dello_stack(imp.radice)
    dici(f"  stack {(numero + (f' ({codice_dello_stack})' if codice_dello_stack else '')) if numero else (codice_dello_stack or 'senza versione')}, "
         f"{time.strftime('%d/%m/%Y alle %H:%M', time.localtime(inizio))}")

    # 1. i moduli rispondono?
    dici("\n== I moduli rispondono?")
    salute_adesso = salute.misura_tutti(s, imp)
    rispondono = 0
    for mid in piano.ordine(moduli_in_uso(s, imp), s.moduli):
        v, nome = salute_adesso.get(mid) or {}, s.moduli[mid]["nome"]
        if v.get("tipo") == "ok":
            rispondono += 1
            dici(f"✔ {nome}" + (f": {v['testo']}" if v.get("testo") else ""))
        elif v.get("tipo") == "errore":
            dici(f"✖ {nome}: {v.get('testo') or 'non risponde'}")
            non_va.append(f"✖ {nome}: {str(v.get('testo') or 'non risponde')[:200]}")
        elif v.get("tipo") == "avviso":
            dici(f"! {nome}: {v.get('testo') or 'da verificare'}")
            da_guardare.append(f"! {nome}: {str(v.get('testo') or 'da verificare')[:200]}")
    # i due pezzi di cui si puo' fare a meno, ma non per un server in uso
    for mid in SERVONO:
        if mid in s.moduli and mid in moduli_in_uso(s, imp) and not in_uso(s, imp, mid):
            dici(f"! {s.moduli[mid]['nome']}: non è in uso su questo server.")
            da_guardare.append(f"! {s.moduli[mid]['nome']} non è in uso su questo server.")

    # 2. il server, come l'ha visto l'ultimo giro di sorveglianza (ogni cinque minuti)
    visto = leggi_json(imp.p(*salute.FILE))
    visto = visto if isinstance(visto, dict) else {}
    controlli = [x for x in (visto.get("server") or []) if isinstance(x, dict) and x.get("id")]
    if controlli:
        fa = max(0, int((inizio - int(visto.get("quando") or 0)) // 60))
        dici(f"\n== Il server (dall'ultimo controllo della sorveglianza, {fa} minuti fa)")
        dici(f"✔ {sum(1 for x in controlli if x.get('tipo') == 'ok')} controlli superati su {len(controlli)}")
        for x in controlli:
            if x.get("tipo") in ("errore", "avviso"):
                riga = f"{x.get('nome') or x['id']}: {str(x.get('testo') or '')[:200]}"
                dici(("✖ " if x["tipo"] == "errore" else "! ") + riga)
                (non_va if x["tipo"] == "errore" else da_guardare).append(("✖ " if x["tipo"] == "errore" else "! ") + riga)
    else:
        dici("\n== Il server\n! La sorveglianza non ha ancora eseguito alcun controllo: i controlli del server non sono disponibili.")
        da_guardare.append("! La sorveglianza non ha ancora eseguito alcun controllo.")

    # 3. le prove dei moduli, una dopo l'altra
    prove = prove_del_collaudo(s, imp)
    dici(f"\n== Le prove dei moduli ({len(prove)})")
    pronte = " ".join(interfacce_pronte(s, imp))
    passate = 0
    for mid, m, a in prove:
        titolo = f"{m['nome']}: {a['nome']}"
        dici(f"\n-- {titolo}")
        resta = TEMPO_IN_TUTTO - (time.time() - inizio)
        if resta < 60:
            dici("✖ non provata: il tempo del collaudo è finito")
            non_va.append(f"✖ {titolo}: non provata, il tempo del collaudo è finito")
            continue
        cartella = s.cartella_di[mid]
        percorso, difetto = file_sicuro(cartella, a["file"])
        if not percorso:
            dici(f"✖ non provata: {difetto}")
            non_va.append(f"✖ {titolo}: {difetto}")
            continue
        attesa = a["minuti_massimi"] * 60 if isinstance(a.get("minuti_massimi"), int) else ATTESA_SCRIPT
        partita = time.time()
        codice, uscita = lancia_e_segui(["/bin/bash", percorso] + list(a.get("argomenti") or []), cartella,
                                        ambiente_azione(imp, mid, cartella, utente,
                                                        {"TAKIT_INTERFACCE_PRONTE": pronte, "TAKIT_COLLAUDO": "1"}),
                                        None, attesa=int(min(attesa, resta)), nascosti=segreti)
        uscita = senza_indirizzi(nascondi_segreti(uscita, segreti))
        righe = in_breve(uscita)
        if codice == 0:
            passate += 1
            dici(f"✔ passata ({quanto(time.time() - partita)})")
            da_guardare += [f"! {titolo}: {r.strip().lstrip('! ')[:200]}" for r in righe if r.lstrip().startswith("!")][:2]
        else:
            dici(f"✖ NON passata ({quanto(time.time() - partita)})")
            non_va.append(f"✖ {titolo}: {perche_no(righe, codice)}")
        for r in righe[:RIGHE_PER_PROVA]:
            dici("   " + r[:300])
        if len(righe) > RIGHE_PER_PROVA:
            dici(f"   (altre {len(righe) - RIGHE_PER_PROVA} righe nel file)")
        dici("   ---- tutto quello che ha scritto:", solo_nel_file=True)
        for r in uscita.rstrip("\n").split("\n")[-400:]:
            dici("   | " + r[:400], solo_nel_file=True)

    # 4. quello che resta da provare a mano
    dici("\n== Prove manuali, fuori dal collaudo")
    a_mano = ["Ripristinare un backup (pagina Backup, \"Ripristina un backup\"): è l'unica prova che i backup funzionino davvero. "
              "Modifica i dati, quindi si esegue manualmente e quando il server non è in uso."]
    if "nucleo-tak" in s.moduli and in_uso(s, imp, "nucleo-tak"):
        a_mano.append("L'arruolamento di un utente (pagina TAK Server, \"Prova l'arruolamento di un utente\"): chiede il "
                      "nome e la password di un utente.")
        a_mano.append("Un telefono vero che si arruola e resta collegato.")
    if imp.campanello:
        a_mano.append("L'allarme esterno fino in fondo: spegnere il server e verificare che arrivi l'avviso del servizio esterno.")
    for riga in a_mano:
        dici("  - " + riga)

    # il verdetto
    tutte = len(prove)
    dici("\n== In breve")
    if non_va:
        dici(f"ERRORE: collaudo NON superato: {len(non_va)} " + ("anomalia" if len(non_va) == 1 else "anomalie")
             + f" ({tante(passate, tutte)}).")
    else:
        dici("✔ Collaudo superato: " + ("un modulo risponde" if rispondono == 1 else f"{rispondono} moduli rispondono")
             + f", {tante(passate, tutte)}.")
    for r in poche(non_va, da_guardare):
        dici(r)
    dici(f"  Durata: {quanto(time.time() - inizio)}." + (" Il file con tutti i dettagli si scarica qui sotto: è quello da "
                                                         "inviare ai manutentori dello stack." if consegna else ""))
    if non_va or da_guardare:              # nel file, l'elenco per intero
        dici("\n== Anomalie e punti da verificare", solo_nel_file=True)
        for r in non_va + da_guardare:
            dici(r, solo_nel_file=True)
    if consegna:
        try:
            with open(os.open(consegna, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600), "w", encoding="utf-8") as f:
                f.write(nascondi_segreti("\n".join(intero) + "\n", segreti))
        except OSError as e:
            print(f"! Impossibile scrivere il file dei dettagli: {e.strerror}.")
    return 1 if non_va else 0


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description="Il collaudo del server: tutte le prove che non modificano nulla, in sequenza.")
    ap.add_argument("--impianto", required=True)
    a = ap.parse_args(argv)
    try:
        imp = leggi_impianto(a.impianto)
    except (OSError, ValueError) as e:
        print(f"ERRORE: {e}", file=sys.stderr)
        return 2
    return collauda(imp, os.environ.get("TAKIT_CONSEGNA") or None)


if __name__ == "__main__":
    sys.exit(main())
