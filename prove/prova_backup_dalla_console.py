"""Prove di scaricare e caricare un backup dalla console (console 2.0.0-alfa.26, formato 11 delle schede).

Il formato 11 porta due cose che servono a tutti i pulsanti: un pulsante puo' ricevere un file dal computer di chi
amministra ("riceve", il file arriva al pulsante in TAKIT_FILE), e il file che un pulsante consegna puo' essere grande
(la console lo da' a pezzi, senza tenerlo in memoria) e avere una parte del nome scelta dal pulsante ("*").

Poi i due pulsanti della pagina Backup: "Scarica un backup" e "Carica un backup", con gpg vero, l'archivio S3 finto
delle altre prove e il ripristino vero, fino a rimettere su un server nuovo un backup caricato dalla pagina.
"""
import hashlib
import http.client
import http.server
import io
import json
import os
import shutil
import socket
import stat
import sys
import threading
import time
import unittest
from unittest import mock

QUI = os.path.dirname(os.path.abspath(__file__))
RADICE = os.path.dirname(QUI)
sys.path.insert(0, os.path.join(RADICE, "strumenti"))
sys.path.insert(0, os.path.join(RADICE, "console"))
sys.path.insert(0, QUI)

import controlla  # noqa: E402
import copie  # noqa: E402
import finto  # noqa: E402
import impianto as lib  # noqa: E402
import ripristino  # noqa: E402
import takit_console as c  # noqa: E402
from prova_archivio import CONTENITORE, ID, SEGRETO, VERO, ArchivioFinto  # noqa: E402
from prova_ripristino import CHIAVE, Banco, leggi, scrivi, zitto  # noqa: E402

LOGIN = {"X-Authentik-Username": "anna", "X-Takit-Console": "1"}
RICEVE = {"nome": "un pacco", "prefisso": "pacco-", "estensione": ".tar.gz.gpg", "massimo_mb": 2}
CONSEGNA = {"nome": "pezzo-*.bin", "descrizione": "Un pezzo.", "minuti": 10, "massimo_mb": 100}
QUALE = {"id": "quale", "nome": "Quale", "descrizione": "", "tipo": "riga", "esempio": "ultimo"}
# il pulsante che riceve: dice che cosa gli e' arrivato e, se gli si chiede, se lo tiene (lo sposta tra i suoi dati)
PRENDI = """#!/bin/bash
echo "== In breve"
echo "nome: $TAKIT_FILE_NOME"
echo "grandezza: $(stat -c %s "$TAKIT_FILE")"
echo "impronta: $(sha256sum "$TAKIT_FILE" | cut -d' ' -f1)"
echo "permessi: $(stat -c %a "$TAKIT_FILE")"
[ ! -e "$TAKIT_DATI/tienilo" ] || mv "$TAKIT_FILE" "$TAKIT_DATI/preso"
"""
# il pulsante che consegna: il file, e il suo nome nel file che la console gli dice (oppure quello scritto in "nome")
DAMMI = """#!/bin/bash
IFS= read -r quale
if [ -f "$TAKIT_DATI/grande" ]; then truncate -s "$(cat "$TAKIT_DATI/grande")" "$TAKIT_CONSEGNA"
else printf 'contenuto %s' "$quale" > "$TAKIT_CONSEGNA"; fi
if [ -f "$TAKIT_DATI/nome" ]; then cat "$TAKIT_DATI/nome" > "$TAKIT_CONSEGNA_NOME"
elif [ ! -e "$TAKIT_DATI/senza-nome" ]; then printf 'pezzo-%s.bin\\n' "$quale" > "$TAKIT_CONSEGNA_NOME"; fi
echo "== In breve"
echo "pronto"
"""


def azioni(formato=11):
    prendi = {"id": "prendi", "nome": "Prendi un pacco", "descrizione": "Lo prende.", "file": "azioni/prendi.sh",
              "argomenti": [], "riceve": dict(RICEVE)}
    dammi = {"id": "dammi", "nome": "Dammi un pezzo", "descrizione": "Lo prepara.", "file": "azioni/dammi.sh",
             "argomenti": [], "chiede": [dict(QUALE)], "consegna": dict(CONSEGNA)}
    semplice = {"id": "fai", "nome": "Fai", "descrizione": "", "file": "azioni/prendi.sh", "argomenti": []}
    return [prendi, dammi, semplice]


def stack(formato=11, lista=None):
    s = finto.stack_buono()
    s["moduli"]["copie"] = finto.modulo("copie", tipo="strumento", usa=["archivio-s3"], formato=formato,
                                        azioni=azioni(formato) if lista is None else lista)
    return s


def impianto(prova, s=None):
    radice = finto.scrivi_repository(prova, s or stack(), grezzi={"moduli/copie/azioni/prendi.sh": PRENDI,
                                                                   "moduli/copie/azioni/dammi.sh": DAMMI})
    base = finto.cartella_temporanea(prova)
    imp = c.Impianto("centrale", radice=radice, dominio="esempio.org", lavoro=os.path.join(base, "lavoro"),
                     dati=os.path.join(base, "dati"), segreti=os.path.join(base, "segreti.env"))
    for d in (c.LAVORI, c.TMP, c.ESITI):
        os.makedirs(imp.p(*d))
    os.makedirs(imp.dati)
    return imp


def tutti_i_file(cartella):
    trovati = []
    for dove, _, nomi in os.walk(cartella):
        trovati += [os.path.relpath(os.path.join(dove, n), cartella) for n in nomi]
    return sorted(trovati)


class Formato11(unittest.TestCase):
    def errori(self, formato=11, **cambi):
        a = dict(azioni()[0])
        a.update(cambi)
        b = dict(azioni()[1])
        return controlla.controlla_modulo("copie", finto.modulo("copie", tipo="strumento", formato=formato, azioni=[a, b]),
                                          {}, cartella_sul_disco=None)

    def errori_consegna(self, formato=11, **cambi):
        b = dict(azioni()[1], consegna=dict(CONSEGNA, **cambi))
        return controlla.controlla_modulo("copie", finto.modulo("copie", tipo="strumento", formato=formato, azioni=[b]),
                                          {}, cartella_sul_disco=None)

    def test_un_pulsante_puo_ricevere_un_file_e_consegnarne_uno_grande_con_il_nome_scelto(self):
        self.assertEqual(self.errori(), [])
        self.assertEqual((controlla.FORMATO, controlla.FORMATI[-1]), (19, 19))

    def test_prima_del_formato_11_non_si_puo(self):
        errori = self.errori(formato=10)
        self.assertTrue(any("'riceve'" in e and "formato 11" in e for e in errori), errori)
        self.assertTrue(any("'massimo_mb'" in e and "formato 11" in e for e in errori), errori)
        self.assertTrue(any("consegna.nome" in e and "formato 11" in e for e in errori), errori)

    def test_il_file_da_ricevere_scritto_male_si_rifiuta(self):
        for storto in ({}, dict(RICEVE, altro=1), {k: v for k, v in RICEVE.items() if k != "nome"}, dict(RICEVE, nome=""),
                       dict(RICEVE, prefisso="../x"), dict(RICEVE, prefisso=""), dict(RICEVE, estensione="gpg"),
                       dict(RICEVE, estensione=".TAR"), dict(RICEVE, estensione=".a.b.c.d"), dict(RICEVE, massimo_mb=0),
                       dict(RICEVE, massimo_mb=20481), dict(RICEVE, massimo_mb=True), dict(RICEVE, massimo_mb="2"), "file"):
            with self.subTest(storto=storto):
                self.assertTrue(any("'riceve'" in e for e in self.errori(riceve=storto)))

    def test_chi_riceve_un_file_non_chiede_altro_e_non_lo_preme_lo_stack(self):
        for in_piu in ({"chiede": [dict(QUALE)]}, {"consegna": dict(CONSEGNA)}, {"conferma": "Sicuro?"}, {"ogni_notte": True}):
            with self.subTest(in_piu=in_piu):
                self.assertTrue(any("riceve un file non puo'" in e for e in self.errori(**in_piu)))
        m = finto.modulo("copie", tipo="strumento", formato=11, azioni=azioni()[:1],
                         controllo={"tipo": "tcp", "bersaglio": "x", "porta": 1, "in_piu": "c/x.sh", "rimedio": "prendi"})
        self.assertTrue(any("rimedio non puo'" in e for e in controlla.controlla_modulo("copie", m, {}, cartella_sul_disco=None)))

    def test_il_nome_con_la_parte_scelta_e_il_massimo(self):
        self.assertEqual(self.errori_consegna(massimo_mb=20480), [])
        self.assertEqual(self.errori_consegna(nome="{dominio}-*.pem"), [])
        for nome in ("*.bin", "a-**.bin", "a-*-*.bin", "a/*.bin"):
            with self.subTest(nome=nome):
                self.assertTrue(any("consegna.nome" in e for e in self.errori_consegna(nome=nome)))
        for massimo in (0, 20481, True, "64", 1.5):
            with self.subTest(massimo=massimo):
                self.assertTrue(any("consegna.massimo_mb" in e for e in self.errori_consegna(massimo_mb=massimo)))

    def test_le_schede_vere(self):
        s = controlla.carica(RADICE, [])
        self.assertEqual(s.errori, [])
        backup = {a["id"]: a for a in s.moduli["copie"]["azioni"]}
        self.assertEqual(s.moduli["copie"]["formato"], 19)   # (15/12/2026) le scorciatoie del telefono
        self.assertEqual(backup["scarica"]["consegna"], {"nome": "takit-*.tar.gz.gpg", "descrizione": backup["scarica"]["consegna"]["descrizione"],
                                                         "minuti": 60, "massimo_mb": 20480})
        self.assertEqual([x["id"] for x in backup["scarica"]["chiede"]], ["quale"])
        self.assertEqual(backup["carica"]["riceve"], {"nome": "un backup", "prefisso": "takit-", "estensione": ".tar.gz.gpg",
                                                      "massimo_mb": 20480})
        self.assertNotIn("conferma", backup["scarica"])
        self.assertEqual(c.nome_scelto(backup["scarica"]["consegna"]["nome"], "takit-20261120-031500.tar.gz.gpg"),
                         "takit-20261120-031500.tar.gz.gpg")


class NomeScelto(unittest.TestCase):
    def test_il_nome_scritto_dal_pulsante_deve_stare_nel_modello(self):
        self.assertEqual(c.nome_scelto("pezzo-*.bin", "pezzo-1.bin"), "pezzo-1.bin")
        self.assertEqual(c.nome_scelto("lab.esempio.org-*.pem", "lab.esempio.org-ca.pem"), "lab.esempio.org-ca.pem")
        for storto in ("pezzo-.bin", "altro-1.bin", "pezzo-1.exe", "pezzo-../x.bin", "pezzo-a b.bin", "pezzo-.x.bin",
                       "pezzo-" + "x" * 65 + ".bin", "", "pezzo-1.bin\nseconda"):
            with self.subTest(storto=storto):
                self.assertEqual(c.nome_scelto("pezzo-*.bin", storto), "")


class Pulsanti(unittest.TestCase):
    """Chi lavora: il file ricevuto arriva al pulsante e poi sparisce; il file consegnato prende il nome scelto."""

    def setUp(self):
        self.imp = impianto(self)
        self.servizio = c.Servizio(self.imp)
        c.scrivi_stato(self.imp)

    def carica(self, corpo=b"dentro il pacco", nome="pacco-1.tar.gz.gpg", azione="prendi"):
        return self.servizio.ricevi_file("copie", azione, nome, len(corpo), io.BytesIO(corpo), "anna")

    def lavora(self, risposta):
        self.assertEqual(risposta[0], 200, risposta)
        c.cmd_lavora(self.imp)
        return self.servizio.esito(risposta[1]["id"])[1]

    def test_lo_stato_dice_che_cosa_riceve_il_pulsante(self):
        a = {x["id"]: x for x in c.genera_stato(self.imp)["moduli"][2]["azioni"]}
        self.assertEqual(a["prendi"]["riceve"], RICEVE)
        self.assertEqual((a["dammi"]["riceve"], a["dammi"]["consegna"]["massimo_mb"]), (None, 100))

    def test_il_file_arriva_al_pulsante_e_poi_non_resta_niente(self):
        corpo = b"dentro il pacco"
        esito = self.lavora(self.carica(corpo))
        self.assertEqual(esito["codice"], 0, esito["uscita"])
        self.assertEqual(esito["nome"], "Copie: Prendi un pacco")
        for riga in ("nome: pacco-1.tar.gz.gpg", f"grandezza: {len(corpo)}", "impronta: " + hashlib.sha256(corpo).hexdigest(),
                     "permessi: 600"):
            self.assertIn(riga, esito["uscita"])
        self.assertEqual(os.listdir(self.imp.p(*c.CARICATI)), [])
        self.assertEqual(os.listdir(self.imp.p(*c.PREPARAZIONE)), [])
        self.assertEqual(stat.S_IMODE(os.stat(self.imp.p(*c.PREPARAZIONE)).st_mode), 0o700)

    def test_quello_che_il_pulsante_si_tiene_resta_suo(self):
        scrivi(os.path.join(self.imp.dati, "tienilo"), "")
        self.assertEqual(self.lavora(self.carica(b"da tenere"))["codice"], 0)
        self.assertEqual(leggi(os.path.join(self.imp.dati, "preso")), "da tenere")
        self.assertEqual(os.listdir(self.imp.p(*c.PREPARAZIONE)), [])

    def test_alla_porta_si_fermano_i_file_che_non_c_entrano(self):
        self.assertEqual(self.carica(nome="altro-1.tar.gz.gpg")[0], 400)
        self.assertEqual(self.carica(nome="pacco-1.zip")[0], 400)
        self.assertEqual(self.carica(nome="pacco-a b.tar.gz.gpg")[0], 400)
        self.assertEqual(self.carica(corpo=b"x" * (2 * 1024 * 1024 + 1))[0], 413)
        self.assertEqual(self.carica(corpo=b"")[0], 413)
        self.assertEqual(self.carica(azione="dammi")[0], 404)           # un pulsante che non riceve file
        self.assertEqual(self.carica(azione="inventato")[0], 404)
        self.assertEqual(self.servizio.ricevi_file("altro", "prendi", "pacco-1.tar.gz.gpg", 3, io.BytesIO(b"abc"), "anna")[0], 404)
        avanzi = os.listdir(self.imp.p(*c.CARICATI)) if os.path.isdir(self.imp.p(*c.CARICATI)) else []
        self.assertEqual((avanzi, self.servizio.coda()), ([], []))

    def test_premuto_senza_file_non_parte(self):
        self.assertEqual(self.servizio.azione({"modulo": "copie", "azione": "prendi"}, "anna")[0], 400)
        esito = c.esegui_lavoro(self.imp, {"tipo": "azione", "id": "00000000000000a1", "utente": "anna", "modulo": "copie",
                                           "azione": "prendi"})
        self.assertEqual(esito["codice"], 2)
        self.assertIn("sceglierlo dalla pagina", esito["uscita"])

    def test_chi_lavora_non_si_fida_di_quello_che_dice_la_richiesta(self):
        def lavoro(**cambi):
            os.makedirs(self.imp.p(*c.CARICATI), exist_ok=True)
            scrivi(self.imp.p(*c.CARICATI, "0123456789abcdef.dato"), "dentro il pacco")
            base = {"tipo": "azione", "id": "00000000000000b1", "utente": "anna", "modulo": "copie", "azione": "prendi",
                    "file": "0123456789abcdef.dato", "nome": "pacco-1.tar.gz.gpg", "byte": 15,
                    "sha256": hashlib.sha256(b"dentro il pacco").hexdigest()}
            base.update(cambi)
            return base
        for cambi, perche in (({"sha256": "0" * 64}, "non corrisponde a quello inviato dalla pagina"),
                              ({"byte": 14}, "non corrisponde a quello inviato dalla pagina"),
                              ({"nome": "pacco-1.zip"}, "deve iniziare con pacco- e finire con .tar.gz.gpg"),
                              ({"azione": "fai"}, "non prevede file"),
                              ({"byte": 3 << 20}, "più grande di 2 MB")):
            with self.subTest(cambi=cambi):
                esito = c.esegui_lavoro(self.imp, lavoro(**cambi))
                self.assertEqual(esito["codice"], 2, esito["uscita"])
                self.assertIn(perche, esito["uscita"])
                self.assertEqual(os.listdir(self.imp.p(*c.CARICATI)), [], "il file caricato si toglie comunque")
        self.assertTrue(c.lavoro_valido(lavoro()))
        for storto in ({"file": "../x.dato"}, {"sha256": "x"}, {"byte": 0}, {"byte": True}, {"nome": "a b"}):
            with self.subTest(storto=storto):
                self.assertFalse(c.lavoro_valido(lavoro(**storto)))

    def test_un_collegamento_al_posto_del_file_caricato_non_viene_seguito(self):
        segreto = os.path.join(finto.cartella_temporanea(self), "segreto")
        scrivi(segreto, "dentro il pacco")
        os.makedirs(self.imp.p(*c.CARICATI))
        os.symlink(segreto, self.imp.p(*c.CARICATI, "0123456789abcdef.dato"))
        esito = c.esegui_lavoro(self.imp, {"tipo": "azione", "id": "00000000000000c1", "utente": "anna", "modulo": "copie",
                                           "azione": "prendi", "file": "0123456789abcdef.dato", "nome": "pacco-1.tar.gz.gpg",
                                           "byte": 15, "sha256": hashlib.sha256(b"dentro il pacco").hexdigest()})
        self.assertEqual(esito["codice"], 2)
        self.assertIn("impossibile leggere il file caricato", esito["uscita"])

    def test_se_nel_frattempo_parte_un_altro_lavoro_il_file_non_si_butta(self):
        self.servizio.accoda({"tipo": "azione", "id": "00000000000000d1", "utente": "anna", "modulo": "copie", "azione": "fai"})
        codice, risposta = self.carica()
        self.assertEqual(codice, 200, risposta)
        c.cmd_lavora(self.imp)
        self.assertEqual(self.servizio.esito(risposta["id"])[1]["codice"], 0)

    def test_il_file_da_scaricare_prende_il_nome_scelto_dal_pulsante(self):
        esito = c.esegui_lavoro(self.imp, {"tipo": "azione", "id": "00000000000000e1", "utente": "anna", "modulo": "copie",
                                           "azione": "dammi", "campi": {"quale": "uno"}})
        self.assertEqual(esito["codice"], 0, esito["uscita"])
        self.assertEqual((esito["consegna"]["nome"], esito["consegna"]["byte"]), ("pezzo-uno.bin", len("contenuto uno")))
        self.assertEqual(os.listdir(self.imp.p(*c.PREPARAZIONE)), [])

    def test_un_nome_fuori_dal_modello_o_nessun_nome_non_si_consegna(self):
        for come, perche in (("nome", "non ha indicato il nome"), ("senza-nome", "non ha indicato il nome")):
            with self.subTest(come=come):
                scrivi(os.path.join(self.imp.dati, come), "altro-uno.bin" if come == "nome" else "")
                esito = c.esegui_lavoro(self.imp, {"tipo": "azione", "id": "00000000000000f1", "utente": "anna",
                                                   "modulo": "copie", "azione": "dammi", "campi": {"quale": "uno"}})
                os.unlink(os.path.join(self.imp.dati, come))
                self.assertEqual(esito["codice"], 1, esito["uscita"])
                self.assertIn(perche, esito["uscita"])
                self.assertNotIn("consegna", esito)
                self.assertEqual(os.listdir(self.imp.p(*c.PREPARAZIONE)), [])

    def test_quanto_puo_essere_grande_lo_dice_la_scheda(self):
        scrivi(os.path.join(self.imp.dati, "grande"), str(65 << 20))       # un file vuoto di 65 MB, che non pesa sul disco
        lavoro = {"tipo": "azione", "id": "0000000000000a01", "utente": "anna", "modulo": "copie", "azione": "dammi",
                  "campi": {"quale": "uno"}}
        esito = c.esegui_lavoro(self.imp, lavoro)
        self.assertEqual((esito["codice"], esito["consegna"]["byte"]), (0, 65 << 20), esito["uscita"])
        # senza "massimo_mb" (e prima del formato 11) il massimo resta 64 MB
        lista = azioni()
        lista[1]["consegna"] = {k: v for k, v in CONSEGNA.items() if k != "massimo_mb"}
        imp = impianto(self, stack(lista=lista))
        scrivi(os.path.join(imp.dati, "grande"), str(65 << 20))
        esito = c.esegui_lavoro(imp, dict(lavoro, id="0000000000000a02"))
        self.assertEqual(esito["codice"], 1)
        self.assertIn("supera 64 MB", esito["uscita"])


class DalServizioWeb(unittest.TestCase):
    """Il servizio web vero: il file si da' a pezzi; se il collegamento cade si puo' riprovare; il caricamento passa
    da /api/carica."""

    def setUp(self):
        self.imp = impianto(self)
        c.cmd_lavora(self.imp)
        self.servizio = c.Servizio(self.imp)
        self.server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), c.gestore_per(self.servizio))
        threading.Thread(target=self.server.serve_forever, daemon=True).start()
        self.addCleanup(self.server.server_close)
        self.addCleanup(self.server.shutdown)
        self.porta = self.server.server_address[1]

    def prepara(self, grande=None):
        if grande:
            scrivi(os.path.join(self.imp.dati, "grande"), str(grande))
        esito = c.esegui_lavoro(self.imp, {"tipo": "azione", "id": "0000000000000b01", "utente": "anna", "modulo": "copie",
                                           "azione": "dammi", "campi": {"quale": "uno"}})
        self.assertEqual(esito["codice"], 0, esito["uscita"])
        return esito["consegna"]

    def test_un_file_grande_arriva_intero_a_pezzi_con_le_regole_di_sicurezza(self):
        consegna = self.prepara(grande=5 * 1024 * 1024 + 123)
        k = http.client.HTTPConnection("127.0.0.1", self.porta, timeout=10)
        self.addCleanup(k.close)
        k.request("GET", "/api/consegna?id=" + consegna["gettone"], headers=LOGIN)
        r = k.getresponse()
        corpo = r.read()
        self.assertEqual((r.status, len(corpo), corpo.count(b"\0")), (200, 5 * 1024 * 1024 + 123, 5 * 1024 * 1024 + 123))
        self.assertEqual(r.getheader("Content-Length"), str(len(corpo)))
        self.assertEqual(r.getheader("Content-Disposition"), 'attachment; filename="pezzo-uno.bin"')
        self.assertEqual((r.getheader("Cache-Control"), r.getheader("X-Frame-Options")), ("no-store", "DENY"))
        self.assertIn("default-src 'self'", r.getheader("Content-Security-Policy"))
        # dato tutto: la seconda volta non c'e' piu', e chi lavora lo toglie
        k2 = http.client.HTTPConnection("127.0.0.1", self.porta, timeout=10)
        self.addCleanup(k2.close)
        k2.request("GET", "/api/consegna?id=" + consegna["gettone"], headers=LOGIN)
        self.assertEqual(k2.getresponse().status, 410)
        c.cmd_lavora(self.imp)
        self.assertEqual(os.listdir(self.imp.p(*c.CONSEGNE)), [])

    def test_se_il_collegamento_cade_a_meta_si_puo_scaricare_di_nuovo(self):
        consegna = self.prepara(grande=24 * 1024 * 1024)
        with socket.create_connection(("127.0.0.1", self.porta), timeout=10) as s:
            s.setsockopt(socket.SOL_SOCKET, socket.SO_RCVBUF, 4096)
            s.sendall((f"GET /api/consegna?id={consegna['gettone']} HTTP/1.1\r\nHost: x\r\nX-Authentik-Username: anna\r\n"
                       "X-Takit-Console: 1\r\n\r\n").encode())
            self.assertIn(b" 200 ", s.recv(1024))
            s.setsockopt(socket.SOL_SOCKET, socket.SO_LINGER, b"\1\0\0\0\0\0\0\0")     # chiude di colpo, come una rete che cade
        fine = time.time() + 10
        while time.time() < fine and os.path.exists(self.imp.p(*c.RITIRATE, consegna["gettone"])):
            time.sleep(0.05)
        self.assertFalse(os.path.exists(self.imp.p(*c.RITIRATE, consegna["gettone"])), "il segno di consegnato va tolto")
        self.assertFalse(any(c.e_lavoro_vero(n) or "consegna" in n for n in self.servizio.coda()))
        codice, dati, file = self.servizio.apri_consegna(consegna["gettone"])
        self.assertEqual((codice, dati["byte"]), (200, 24 * 1024 * 1024))
        file.close()

    def test_caricare_dalla_pagina(self):
        corpo = b"un pacco che arriva dalla pagina"
        k = http.client.HTTPConnection("127.0.0.1", self.porta, timeout=10)
        self.addCleanup(k.close)
        k.request("PUT", "/api/carica?modulo=copie&azione=prendi&nome=pacco-7.tar.gz.gpg", body=corpo, headers=LOGIN)
        r = k.getresponse()
        risposta = json.loads(r.read())
        self.assertEqual(r.status, 200, risposta)
        c.cmd_lavora(self.imp)
        esito = self.servizio.esito(risposta["id"])[1]
        self.assertEqual(esito["codice"], 0, esito["uscita"])
        self.assertIn("impronta: " + hashlib.sha256(corpo).hexdigest(), esito["uscita"])

    def test_chi_non_e_entrato_non_carica_nulla(self):
        for intestazioni in ({}, {"X-Authentik-Username": "anna"}, {"X-Takit-Console": "1"}, dict(LOGIN, Origin="https://altro.esempio.org")):
            with self.subTest(intestazioni=intestazioni):
                k = http.client.HTTPConnection("127.0.0.1", self.porta, timeout=10)
                self.addCleanup(k.close)
                try:
                    k.request("PUT", "/api/carica?modulo=copie&azione=prendi&nome=pacco-7.tar.gz.gpg", body=b"x", headers=intestazioni)
                    self.assertEqual(k.getresponse().status, 403)
                except (BrokenPipeError, ConnectionResetError):
                    pass
        self.assertEqual(self.servizio.coda(), [])


class FormatoDelBackup(Banco):
    def test_un_backup_vero_va_bene_il_resto_no(self):
        file, imp = self.server()
        self.installa_e_riempi(file, imp)
        nome = self.backup(imp)
        vero = os.path.join(imp.copie["cartella"], nome)
        self.assertEqual(copie.difetto_del_backup(vero), "")
        lavoro = finto.cartella_temporanea(self)

        def con(contenuto, nome_file="x.gpg"):
            p = os.path.join(lavoro, nome_file)
            with open(p, "wb") as f:
                f.write(contenuto)
            return copie.difetto_del_backup(p)
        with open(vero, "rb") as f:
            grezzo = f.read()
        self.assertIn("non è un file cifrato con una password", con(b"PK\3\4" + b"\0" * 100))
        self.assertIn("non è un file cifrato con una password", con(b"\x01" + os.urandom(2000)))
        self.assertIn("scritto come testo", con(b"-----BEGIN PGP MESSAGE-----\n\nabc\n"))
        self.assertIn("non è arrivato per intero", con(grezzo[:len(grezzo) // 2]))
        self.assertIn("non sono protetti", con(grezzo[:15] + b"\xc9\x05abcde" + b"\0" * 100))   # dati cifrati senza protezione
        self.assertIn("illeggibile", copie.difetto_del_backup(os.path.join(lavoro, "non-c-e")))
        # anche l'intestazione nuova, e i dati a pezzi (gpg li scrive cosi' quando non sa quanto e' grande)
        self.assertEqual(con(b"\xc3\x0d" + grezzo[2:15] + b"\xd2\xe0" + b"\1" * 200), "")


class BackupCaricati(Banco):
    """"Carica un backup": il file arriva da solo tra i backup di questo server, le copie di ogni notte non lo toccano,
    il ripristino lo trova."""

    def carica(self, imp, sorgente, nome=None):
        """Come lo lancia la console: il file in una cartella sua, con il nome che aveva."""
        cartella = finto.cartella_temporanea(self)
        dentro = os.path.join(cartella, "arrivato")
        shutil.copyfile(sorgente, dentro)
        with mock.patch.dict(os.environ, {"TAKIT_FILE": dentro, "TAKIT_FILE_NOME": nome or os.path.basename(sorgente)}):
            codice, testo = zitto(ripristino.carica, imp)
        return codice, testo, os.path.exists(dentro)

    def fuori_dal_server(self, imp, nome):
        """Il backup scaricato sul computer di chi amministra."""
        computer = os.path.join(finto.cartella_temporanea(self), nome)
        shutil.copyfile(os.path.join(imp.copie["cartella"], nome), computer)
        return computer

    def test_su_un_server_nuovo_si_carica_e_si_rimette(self):
        file, imp = self.server()
        self.installa_e_riempi(file, imp)
        nome = self.backup(imp)
        computer = self.fuori_dal_server(imp, nome)
        # il server di prima e' perso; su quello nuovo, senza archivio fuori dal server, il backup arriva dalla pagina
        file2, imp2 = self.server("nuovo", chiave="chiave-del-server-nuovo-lunga-abbastanza")
        codice, testo, resta = self.carica(imp2, computer)
        self.assertEqual(codice, 0, testo)
        self.assertFalse(resta, "il file e' stato spostato tra i backup")
        self.assertIn(f"✔ Backup {ripristino.nome_corto(nome)}", testo)
        caricato = os.path.join(imp2.copie["cartella"], copie.CARICATI, nome)
        with open(caricato, "rb") as f, open(computer, "rb") as g:
            self.assertEqual(f.read(), g.read())
        self.assertEqual(stat.S_IMODE(os.stat(caricato).st_mode), 0o600)
        self.assertEqual(stat.S_IMODE(os.stat(os.path.dirname(caricato)).st_mode), 0o700)
        codice, testo = zitto(ripristino.elenca, imp2)
        self.assertIn("== Backup caricato dalla console", testo)
        self.assertIn("1 caricato dalla console", testo)
        codice, testo = self.rimetti(file2, ripristino.nome_corto(nome))
        self.assertEqual(codice, 0, testo)
        self.assertIn("(caricato dalla console)", testo)
        self.assertEqual(leggi(os.path.join(imp2.dati, "identita", "db-finto.txt")), "utenti: anna\n")

    def test_le_copie_di_ogni_notte_non_lo_toccano(self):
        file, imp = self.server()
        self.installa_e_riempi(file, imp)
        vecchio = self.backup(imp)
        computer = self.fuori_dal_server(imp, vecchio)
        os.unlink(os.path.join(imp.copie["cartella"], vecchio))
        self.assertEqual(self.carica(imp, computer)[0], 0)
        for _ in range(6):                       # "tieni": 5, piu' una: il backup caricato e' il piu' vecchio di tutti
            self.backup(imp)
        self.assertEqual(copie.copie_caricate(imp), [vecchio])
        self.assertEqual(len(copie.copie_presenti(imp)), 5)
        dove, nome, errore, _ = ripristino.scegli(imp, ripristino.nome_corto(vecchio))
        self.assertEqual((dove, nome, errore), ("caricato", vecchio, ""))
        self.assertEqual(ripristino.scegli(imp, "ultimo")[0], "qui", "l'ultimo e' il piu' recente, dovunque stia")

    def test_ne_resta_uno_solo_e_uno_che_c_e_gia_non_si_tiene_due_volte(self):
        file, imp = self.server()
        self.installa_e_riempi(file, imp)
        primo = self.backup(imp)
        secondo = self.backup(imp)
        computer1, computer2 = self.fuori_dal_server(imp, primo), self.fuori_dal_server(imp, secondo)
        file2, imp2 = self.server("nuovo")
        self.assertEqual(self.carica(imp2, computer1)[0], 0)
        codice, testo, _ = self.carica(imp2, computer2)
        self.assertEqual(codice, 0, testo)
        self.assertEqual(copie.copie_caricate(imp2), [secondo])
        self.assertIn("Ha preso il posto di quello caricato prima", testo)
        # sul server di prima il backup c'e' gia': non si tiene una seconda copia
        codice, testo, resta = self.carica(imp, computer2)
        self.assertEqual(codice, 0, testo)
        self.assertIn("è già presente su questo server", testo)
        self.assertEqual(copie.copie_caricate(imp), [])

    def test_un_file_che_non_e_un_backup_non_si_tiene(self):
        file, imp = self.server()
        rotto = os.path.join(finto.cartella_temporanea(self), "takit-20261120-031500.tar.gz.gpg")
        scrivi(rotto, "non sono un backup, solo un testo con il nome giusto")
        codice, testo, _ = self.carica(imp, rotto)
        self.assertEqual(codice, 2, testo)
        self.assertIn("non sembra un backup dello stack", testo)
        self.assertEqual(copie.copie_caricate(imp), [])
        for nome in ("takit-20261120-031500 (1).tar.gz.gpg", "takit-ieri.tar.gz.gpg", "backup.tar.gz.gpg"):
            with self.subTest(nome=nome):
                codice, testo, _ = self.carica(imp, rotto, nome)
                self.assertEqual(codice, 2)
                self.assertIn("ridagli il suo nome", testo)

    def test_lanciato_a_mano_senza_il_file_non_fa_nulla(self):
        file, imp = self.server()
        with mock.patch.dict(os.environ, {"TAKIT_FILE": "", "TAKIT_FILE_NOME": ""}):
            self.assertEqual(zitto(ripristino.carica, imp)[0], 2)


class BackupDaScaricare(Banco):
    """"Scarica un backup": l'ultimo o per nome, da questo server, da quello caricato o dall'archivio fuori."""

    def setUp(self):
        super().setUp()
        self.s3 = ArchivioFinto()
        threading.Thread(target=self.s3.serve_forever, daemon=True).start()
        self.addCleanup(self.s3.server_close)
        self.addCleanup(self.s3.shutdown)
        porta = self.s3.server_address[1]
        finto_ = mock.patch.object(copie.archivio_s3, "Archivio", lambda conf: VERO(dict(conf, indirizzo=f"http://127.0.0.1:{porta}")))
        finto_.start()
        self.addCleanup(finto_.stop)

    def scarica(self, imp, quale="ultimo"):
        cartella = finto.cartella_temporanea(self)
        dove, nome = os.path.join(cartella, "dato"), os.path.join(cartella, "nome")
        with mock.patch.dict(os.environ, {"TAKIT_CONSEGNA": dove, "TAKIT_CONSEGNA_NOME": nome}):
            codice, testo = zitto(ripristino.scarica, imp, [quale])
        letto = leggi(nome).strip() if os.path.exists(nome) else ""
        with open(dove, "rb") if os.path.exists(dove) else io.BytesIO(b"") as f:
            return codice, testo, letto, f.read()

    def grezzo(self, percorso):
        with open(percorso, "rb") as f:
            return f.read()

    def test_l_ultimo_e_uno_per_nome(self):
        file, imp = self.server()
        self.installa_e_riempi(file, imp)
        primo, secondo = self.backup(imp), self.backup(imp)
        codice, testo, nome, dato = self.scarica(imp)
        self.assertEqual(codice, 0, testo)
        self.assertEqual((nome, dato), (secondo, self.grezzo(os.path.join(imp.copie["cartella"], secondo))))
        self.assertIn(f"✔ Il backup {ripristino.nome_corto(secondo)}", testo)
        codice, testo, nome, dato = self.scarica(imp, primo)           # anche con la fine del nome incollata
        self.assertEqual((codice, nome), (0, primo), testo)
        self.assertEqual(self.scarica(imp, "takit-20200101-000000")[0], 2)
        self.assertEqual(self.scarica(imp, "il penultimo")[0], 2)

    def test_quello_caricato_e_quello_fuori_dal_server(self):
        file, imp = self.server()
        self.installa_e_riempi(file, imp)
        nome = self.backup(imp)
        grezzo = self.grezzo(os.path.join(imp.copie["cartella"], nome))
        # un server nuovo con l'archivio di quello di prima: il backup sta solo fuori
        file2, imp2 = self.server("nuovo")
        d = json.loads(leggi(file2))
        d["copie"]["archivio"] = {"indirizzo": "https://conto.r2.cloudflarestorage.com", "contenitore": CONTENITORE}
        scrivi(file2, json.dumps(d))
        with open(imp2.segreti, "a") as f:
            f.write(f"COPIE_ARCHIVIO_ID={ID}\nCOPIE_ARCHIVIO_SEGRETO={SEGRETO}\n")
        imp2 = lib.leggi_impianto(file2)
        self.s3.oggetti[copie.cartella_fuori(imp2) + nome] = grezzo
        codice, testo, scelto, dato = self.scarica(imp2)
        self.assertEqual((codice, scelto, dato), (0, nome, grezzo), testo)
        self.assertIn("(fuori dal server)", testo)
        self.assertNotIn(SEGRETO, testo)
        # caricato dalla console
        os.makedirs(copie.cartella_caricati(imp2))
        shutil.copyfile(os.path.join(imp.copie["cartella"], nome), os.path.join(copie.cartella_caricati(imp2), nome))
        codice, testo, scelto, dato = self.scarica(imp2)
        self.assertEqual((codice, scelto, dato), (0, nome, grezzo), testo)
        self.assertIn("(caricato dalla console)", testo)

    def test_senza_spazio_sul_disco_non_lo_prepara(self):
        file, imp = self.server()
        self.installa_e_riempi(file, imp)
        self.backup(imp)
        uso = shutil.disk_usage("/")._replace(free=1024)
        with mock.patch.object(ripristino.shutil, "disk_usage", return_value=uso):
            codice, testo, nome, dato = self.scarica(imp)
        self.assertEqual((codice, nome, dato), (1, "", b""), testo)
        self.assertIn("spazio su disco insufficiente", testo)

    def test_senza_backup_o_lanciato_a_mano(self):
        file, imp = self.server()
        codice, testo, _, _ = self.scarica(imp)
        self.assertEqual(codice, 2)
        self.assertIn("Non c'è nessun backup", testo)
        with mock.patch.dict(os.environ, {"TAKIT_CONSEGNA": "", "TAKIT_CONSEGNA_NOME": ""}):
            self.assertEqual(zitto(ripristino.scarica, imp, ["ultimo"])[0], 2)


class DallaConsoleVera(unittest.TestCase):
    """I pulsanti veri della pagina Backup, premuti dalla console vera: uno scarica dal primo server, l'altro carica sul
    secondo (nuovo, senza archivio fuori), e "Mostra i backup" lo vede."""

    def server(self, nome):
        base = os.path.join(finto.cartella_temporanea(self), nome)
        file = os.path.join(base, "impianto.json")
        d = {"formato": 1, "profilo": "centrale", "dominio": "lab.esempio.org", "radice": RADICE,
             "lavoro": os.path.join(base, "lavoro"), "segreti": os.path.join(base, "segreti.env"),
             "dati": os.path.join(base, "dati"), "copie": {"cartella": os.path.join(base, "copie")}}
        scrivi(file, json.dumps(d))
        scrivi(d["segreti"], f"COPIE_CHIAVE_CIFRATURA={CHIAVE}\n")
        os.makedirs(d["dati"])
        imp = lib.leggi_impianto(file)
        for x in (c.LAVORI, c.TMP, c.ESITI):
            os.makedirs(imp.p(*x))
        return imp

    def test_scaricato_da_un_server_e_caricato_su_un_altro(self):
        primo = self.server("primo")
        self.assertEqual(zitto(copie.fai_copia, primo)[0], 0)
        (nome,) = copie.copie_presenti(primo)
        esito = c.esegui_lavoro(primo, {"tipo": "azione", "id": "0000000000000c01", "utente": "anna", "modulo": "copie",
                                        "azione": "scarica", "campi": {"quale": "ultimo"}})
        self.assertEqual(esito["codice"], 0, esito["uscita"])
        self.assertEqual(esito["consegna"]["nome"], nome)
        self.assertIn(f"✔ {nome} è pronto", esito["uscita"])
        codice, dati, file = c.Servizio(primo).apri_consegna(esito["consegna"]["gettone"])
        with file:
            scaricato = file.read()
        with open(os.path.join(primo.copie["cartella"], nome), "rb") as f:
            self.assertEqual((codice, dati["nome"], scaricato), (200, nome, f.read()))
        # sul secondo server: dalla pagina, poi chi lavora
        secondo = self.server("secondo")
        c.scrivi_stato(secondo)
        servizio = c.Servizio(secondo)
        codice, risposta = servizio.ricevi_file("copie", "carica", nome, len(scaricato), io.BytesIO(scaricato), "anna")
        self.assertEqual(codice, 200, risposta)
        c.cmd_lavora(secondo)
        esito = servizio.esito(risposta["id"])[1]
        self.assertEqual(esito["codice"], 0, esito["uscita"])
        self.assertEqual(copie.copie_caricate(secondo), [nome])
        self.assertEqual(os.listdir(secondo.p(*c.CARICATI)), [])
        self.assertEqual(os.listdir(secondo.p(*c.PREPARAZIONE)), [])
        elenco = c.esegui_lavoro(secondo, {"tipo": "azione", "id": "0000000000000c02", "utente": "anna", "modulo": "copie",
                                           "azione": "elenco"})
        self.assertIn("Backup caricato dalla console", elenco["uscita"])
        self.assertIn(ripristino.nome_corto(nome), elenco["uscita"])
        # un file qualsiasi con il nome giusto non passa
        storto = b"x" * 500
        codice, risposta = servizio.ricevi_file("copie", "carica", "takit-20261120-000000.tar.gz.gpg", len(storto),
                                                io.BytesIO(storto), "anna")
        self.assertEqual(codice, 200)
        c.cmd_lavora(secondo)
        esito = servizio.esito(risposta["id"])[1]
        self.assertEqual(esito["codice"], 2, esito["uscita"])
        self.assertIn("non sembra un backup dello stack", esito["uscita"])
        self.assertEqual(copie.copie_caricate(secondo), [nome])


class Pagina(unittest.TestCase):
    """Quello che la pagina deve fare con un file grande; che lo faccia davvero lo si prova con un browser vero."""

    def setUp(self):
        with open(os.path.join(RADICE, "console", "pagina.html"), encoding="utf-8") as f:
            self.t = f.read()

    def test_scarica_a_pezzi_e_dice_a_che_punto_e(self):
        self.assertIn("const [uno,due]=r.body.tee(),pronto=new Response(uno).blob()", self.t)
        self.assertIn('headers:{"X-Takit-Console":"1"}', self.t)
        self.assertIn("Download interrotto prima del termine", self.t)
        self.assertIn("function trasferendo(){return !!((carico&&carico.fatto>=0)||scaricando);}", self.t)
        self.assertIn("stato.console!==VERSIONE_PAGINA&&!occupato()&&!trasferendo()", self.t)      # non si ricarica a meta'
        self.assertNotIn("||trasferendo();}", self.t)          # scaricare non ferma i pulsanti: al server non serve niente

    def test_un_pulsante_che_riceve_un_file_sta_in_una_riga_e_manda_a_api_carica(self):
        self.assertIn("const chiede=a=>!!(a.chiede&&a.chiede.length)||!!a.riceve;", self.t)
        self.assertIn('"/api/carica?modulo="+encodeURIComponent(m.id)+"&azione="+encodeURIComponent(a.id)', self.t)
        self.assertIn('scelta.accept="."+r.estensione.split(".").pop();', self.t)
        self.assertIn("if(a.riceve){zonaFile(zona,m,a,b,true);return;}", self.t)

    def test_la_console_e_la_pagina_hanno_la_stessa_versione(self):
        # (4/12/2026) Fuori dalla beta: tre numeri e basta, che salgono (docs/decisioni.md, "Numerazione delle versioni").
        # Qui non c'e' piu' scritto il numero di adesso: chi pubblica una versione cambia una riga sola, VERSIONE.
        self.assertRegex(c.VERSIONE, r"^\d+\.\d+\.\d+$")
        self.assertGreaterEqual(tuple(int(x) for x in c.VERSIONE.split(".")), (2, 0, 0))
        import copie
        import ripristino
        self.assertEqual(copie.versione_della_console(os.path.dirname(os.path.dirname(os.path.abspath(c.__file__)))), c.VERSIONE)
        # un backup fatto con l'ultima beta si rimette su questa versione, e non il contrario
        self.assertGreater(ripristino.chiave_della_versione(c.VERSIONE), ripristino.chiave_della_versione("2.0.0-beta.2"))


if __name__ == "__main__":
    unittest.main()
