"""Il collaudo del server (alfa.42): tutte le prove che non cambiano niente, in fila, con un risultato solo.

Dal formato 15 un pulsante dice di essere una prova del suo modulo ("collaudo": true); un file da scaricare puo' restare
anche quando il pulsante finisce con un errore ("consegna.sempre")."""
import json
import os
import shutil
import sys
import tempfile
import unittest

QUI = os.path.dirname(os.path.abspath(__file__))
RADICE = os.path.dirname(QUI)
sys.path.insert(0, os.path.join(RADICE, "strumenti"))
sys.path.insert(0, os.path.join(RADICE, "console"))
sys.path.insert(0, QUI)

import collaudo  # noqa: E402
import controlla  # noqa: E402
import finto  # noqa: E402
import impianto as lib  # noqa: E402
import salute  # noqa: E402
import takit_console as c  # noqa: E402
from prova_salute_copie import Banco, porta_chiusa, servizio_finto  # noqa: E402

INTERNO = {"progetto": "prova", "indirizzo": "", "licenza": "GPL-3.0", "uso": "interno"}


def azione(aid, nome, **altro):
    return dict({"id": aid, "nome": nome, "descrizione": "", "file": f"azioni/{aid}.sh", "argomenti": []}, **altro)


def pezzo(mid, nome, azioni, **altro):
    """Un pezzo dello stack (sempre in uso), al formato 15, con i suoi pulsanti."""
    return finto.modulo(mid, formato=15, nome=nome, stato="pronto", origine=INTERNO, azioni=azioni, **altro)


class Schede(unittest.TestCase):
    def errori(self, formato, a):
        stack = {"moduli": {"uno": finto.modulo("uno", formato=formato, stato="pronto", origine=INTERNO, azioni=[a])},
                 "profili": {"centrale": finto.profilo("centrale", ["uno"])}}
        return controlla.carica(finto.scrivi_repository(self, stack, grezzi={"moduli/uno/azioni/prova.sh": "exit 0\n"})).errori

    def test_il_formato_15_ha_le_prove_del_collaudo_e_il_file_che_resta(self):
        self.assertIn(15, controlla.FORMATI)
        self.assertEqual(self.errori(15, azione("prova", "Prova", collaudo=True)), [])
        self.assertIn("voce 'collaudo' non prevista in un'azione (c'e' dal formato 15)", self.errori(14, azione("prova", "Prova", collaudo=True))[0])
        self.assertIn("'collaudo' si scrive true", self.errori(15, azione("prova", "Prova", collaudo=False))[0])
        consegna = {"nome": "file.txt", "descrizione": "", "minuti": 5}
        # una prova del collaudo parte da sola in mezzo alle altre: non chiede, non conferma, non lascia file
        for in_piu in ({"conferma": "Sicuro?"}, {"consegna": consegna},
                       {"chiede": [{"id": "x", "nome": "X", "tipo": "testo", "descrizione": ""}]}):
            errori = self.errori(15, azione("prova", "Prova", collaudo=True, **in_piu))
            self.assertTrue(any("un'azione con 'collaudo' non puo'" in e for e in errori), (in_piu, errori))
        self.assertEqual(self.errori(15, azione("prova", "Prova", consegna=dict(consegna, sempre=True))), [])
        self.assertIn("voce 'sempre' non prevista in 'consegna' (c'e' dal formato 15)",
                      self.errori(14, azione("prova", "Prova", consegna=dict(consegna, sempre=True)))[0])
        self.assertIn("'consegna.sempre' si scrive true", self.errori(15, azione("prova", "Prova", consegna=dict(consegna, sempre=1)))[0])

    def test_le_schede_vere_dicono_quali_sono_le_loro_prove(self):
        s = controlla.carica(RADICE)
        self.assertEqual(s.errori, [])
        prove = {mid: [a["id"] for a in m.get("azioni", []) if a.get("collaudo")] for mid, m in s.moduli.items()}
        self.assertEqual({k: v for k, v in prove.items() if v},
                         {"sistema": ["controlla"], "sorveglianza": ["campanello-prova"], "posta": ["prova"], "hub-icaro": ["controlla"],
                          "copie": ["copia", "verifica"], "identita": ["controlla-elenco"], "nucleo-tak": ["scadenze", "database"],
                          "portale": ["controlla"], "flussi": ["controlla"], "federazione": ["elenco"],
                          "rete-radio": ["elenco"], "revisione": ["controlla"], "aprs": ["controlla"],
                      "assistente": ["controlla"], "voce": ["controlla"], "video": ["controlla"]})
        # nessuna prova cambia qualcosa di importante: mai un pulsante che riavvia, installa, toglie o rimette
        for mid, ids in prove.items():
            for aid in ids:
                self.assertNotRegex(aid, r"riavvia|riparti|installa|togli|rimetti|disattiva|spegni|aggiorna", (mid, aid))
        il_collaudo = next(a for a in s.moduli["sistema"]["azioni"] if a["id"] == "collaudo")
        self.assertEqual((il_collaudo["minuti_massimi"], il_collaudo["consegna"]["sempre"]), (60, True))
        self.assertNotIn("collaudo", [k for k in il_collaudo if k != "id"])          # il collaudo non preme se stesso
        self.assertTrue(os.access(os.path.join(RADICE, "moduli", "sistema", "azioni", "collaudo.sh"), os.X_OK))


class Indirizzi(unittest.TestCase):
    def test_gli_indirizzi_di_posta_si_accorciano_e_il_resto_no(self):
        self.assertEqual(collaudo.senza_indirizzi("Arriva a: Anna.Bianchi+tak@posta.esempio.org, b@x.it."),
                         "Arriva a: A…@posta.esempio.org, b…@x.it.")
        for resta in ("https://utente@host/percorso", "root@127.0.0.1", "cn=adm_ldapservice,ou=users", "takit-20261126.tar.gz.gpg",
                      "takserver.lab.esempio.org:8089"):
            self.assertEqual(collaudo.senza_indirizzi(resta), resta)


class Verdetto(unittest.TestCase):
    def test_sotto_il_verdetto_ci_stanno_sei_righe_e_del_resto_si_dice_quanto_e(self):
        no, guarda = [f"✖ cosa {i}" for i in range(12)], [f"! nota {i}" for i in range(9)]
        self.assertEqual(collaudo.poche(no[:2], guarda[:3]), no[:2] + guarda[:3])
        self.assertEqual(collaudo.poche([], guarda[:6]), guarda[:6])
        self.assertEqual(collaudo.poche(no[:5], []), no[:5])
        self.assertEqual(collaudo.poche(no, guarda), no[:4] + ["✖ e altre 8 anomalie (nei dettagli e nel file)",
                                                              "! 9 punti da verificare (nei dettagli e nel file)"])
        self.assertEqual(collaudo.poche(no[:3], guarda), no[:3] + guarda[:2] + ["! e altri 7 punti da verificare (nei dettagli e nel file)"])
        self.assertEqual(collaudo.poche(no[:5], guarda[:1]), no[:5] + guarda[:1])
        self.assertEqual(collaudo.poche(no[:5], guarda[:2])[-1], "! 2 punti da verificare (nei dettagli e nel file)")
        self.assertEqual(collaudo.poche([], guarda[:7])[-1], "! e altri 2 punti da verificare (nei dettagli e nel file)")
        for quante_no in range(14):
            for quante_guarda in range(11):
                self.assertLessEqual(len(collaudo.poche(no[:quante_no], guarda[:quante_guarda])), 6, (quante_no, quante_guarda))

    def test_la_pagina_segna_come_errori_le_righe_con_la_croce(self):
        with open(os.path.join(RADICE, "console", "pagina.html"), encoding="utf-8") as f:
            pagina = f.read()
        self.assertIn(r"riga.match(/^\s*[✖✕✗]\s+(.*)$/))){ultimo={tipo:\"errore\"".replace('\\"', '"'), pagina)
        self.assertIn("return righe.slice(0,8);", pagina)        # il verdetto, sei righe, la durata


class IlCollaudo(Banco):
    def stack(self, porta_web):
        moduli = {
            "base": pezzo("base", "Base", [azione("bene", "Controlla la base", collaudo=True),
                                           azione("altro", "Una cosa che non è una prova")]),
            "posta-finta": pezzo("posta-finta", "Posta finta", [azione("male", "Manda una prova", collaudo=True),
                                                                azione("nota", "Guarda le scadenze", collaudo=True)],
                                 richiede=["base"]),
            "web": pezzo("web", "Pagina", [], controllo={"tipo": "http", "bersaglio": "pagina", "porta": porta_web}),
            # un modulo con i suoi servizi, non installato su questo server: le sue prove non si fanno
            "assente": finto.modulo("assente", formato=15, nome="Assente", stato="pronto", servizi={"file": "servizi/compose.yaml"},
                                    azioni=[azione("mai", "Non deve partire", collaudo=True)]),
            # una scheda di un formato di prima: "collaudo" li' non esiste, e un pulsante con quel nome non conta
            "vecchio": finto.modulo("vecchio", formato=7, nome="Vecchio", stato="pronto", origine=INTERNO,
                                    azioni=[azione("collaudo", "Si chiama come il collaudo")]),
        }
        grezzi = {
            "moduli/base/azioni/bene.sh": 'echo "utente $TAKIT_UTENTE, collaudo $TAKIT_COLLAUDO"\necho "== In breve"\necho "✔ La base risponde."\n',
            "moduli/base/azioni/altro.sh": "touch \"$TAKIT_DATI/NON-DOVEVA-PARTIRE\"\n",
            "moduli/posta-finta/azioni/male.sh": ('echo "provo con la chiave un-segreto-da-non-mostrare"\n'
                                                  'echo "  - Arriva a: mario.rossi@esempio.it"\necho "== In breve"\n'
                                                  'echo "ERRORE: il fornitore rifiuta il nome utente."\necho "  Controlla la chiave."\nexit 1\n'),
            "moduli/posta-finta/azioni/nota.sh": 'echo "== In breve"\necho "! Il certificato scade tra 40 giorni."\necho "✔ Gli altri sono a posto."\n',
            "moduli/assente/azioni/mai.sh": "touch \"$TAKIT_DATI/NON-DOVEVA-PARTIRE\"\n",
            "moduli/assente/servizi/compose.yaml": "services: {}\n",
            "moduli/vecchio/azioni/collaudo.sh": "touch \"$TAKIT_DATI/NON-DOVEVA-PARTIRE\"\n",
        }
        return moduli, grezzi

    def collauda(self, imp, consegna=None):
        return self.zitto(collaudo.collauda, imp, consegna)

    def test_preme_in_fila_le_prove_dei_moduli_in_uso_e_dice_che_cosa_non_va(self):
        acceso = servizio_finto(self)
        moduli, grezzi = self.stack(acceso.server_address[1])
        imp = self.prepara(moduli, grezzi)
        s = lib.carica_stack(imp)
        self.assertEqual(s.errori, [])
        self.assertEqual([(mid, a["id"]) for mid, _, a in collaudo.prove_del_collaudo(s, imp)],
                         [("base", "bene"), ("posta-finta", "male"), ("posta-finta", "nota")])   # nell'ordine di accensione
        file = os.path.join(self.dati, "collaudo.txt")
        codice, testo = self.collauda(imp, file)
        self.assertEqual(codice, 1, testo)
        self.assertFalse(os.path.exists(os.path.join(self.dati, "NON-DOVEVA-PARTIRE")))
        # il verdetto, in poche righe
        breve = testo[testo.index("== In breve"):]
        self.assertIn("ERRORE: collaudo NON superato: 1 anomalia (2 prove superate su 3).", breve)
        self.assertIn("✖ Posta finta: Manda una prova: ERRORE: il fornitore rifiuta il nome utente.", breve)
        self.assertIn("! Posta finta: Guarda le scadenze: Il certificato scade tra 40 giorni.", breve)
        self.assertIn("Il file con tutti i dettagli si scarica qui sotto", breve)
        # una prova che non passa non ferma le altre, e di ognuna si vede com'e' andata
        self.assertIn("-- Base: Controlla la base\n✔ passata", testo)
        self.assertIn("-- Posta finta: Manda una prova\n✖ NON passata", testo)
        self.assertIn("-- Posta finta: Guarda le scadenze\n✔ passata", testo)
        self.assertIn("✔ Pagina", testo[testo.index("== I moduli rispondono?"):testo.index("== Il server")])
        self.assertIn("La sorveglianza non ha ancora eseguito alcun controllo", testo)
        self.assertIn("Ripristinare un backup", testo[testo.index("== Prove manuali, fuori dal collaudo"):])
        # il file ha tutto quello che le prove hanno scritto, senza i segreti; il risultato della console solo il riassunto
        with open(file, encoding="utf-8") as f:
            intero = f.read()
        self.assertIn("   | utente takit-collaudo, collaudo 1", intero)
        self.assertNotIn("utente takit-collaudo", testo)
        self.assertIn("   | provo con la chiave", intero)
        self.assertNotIn("un-segreto-da-non-mostrare", intero + testo)
        # il file si manda a chi cura lo stack: gli indirizzi di posta delle persone ci stanno accorciati
        self.assertIn("   |   - Arriva a: m…@esempio.it", intero)
        self.assertNotIn("mario.rossi", intero + testo)
        self.assertEqual(os.stat(file).st_mode & 0o777, 0o600)

    def test_passa_quando_tutto_risponde(self):
        acceso = servizio_finto(self)
        moduli, grezzi = self.stack(acceso.server_address[1])
        grezzi["moduli/posta-finta/azioni/male.sh"] = 'echo "== In breve"\necho "✔ Email di prova consegnata."\n'
        imp = self.prepara(moduli, grezzi)
        # il server com'e' stato visto dall'ultimo giro di sorveglianza
        lib.scrivi_json(imp.p(*salute.FILE), {"quando": 1, "moduli": {}, "server": [
            {"id": "disco", "nome": "Spazio sul disco", "tipo": "ok", "testo": "usato il 30%"},
            {"id": "accesso", "nome": "Ingresso nel server dal terminale", "tipo": "avviso", "testo": "si entra con una password"}]})
        codice, testo = self.collauda(imp)
        self.assertEqual(codice, 0, testo)
        breve = testo[testo.index("== In breve"):]
        self.assertIn("✔ Collaudo superato: un modulo risponde, 3 prove superate su 3.", breve)
        self.assertIn("! Ingresso nel server dal terminale: si entra con una password", breve)
        self.assertNotIn("si scarica qui sotto", breve)                  # lanciato a mano, senza la console: nessun file
        self.assertIn("✔ 1 controlli superati su 2", testo)

    def test_un_modulo_che_non_risponde_e_un_controllo_del_server_in_errore_non_passano(self):
        moduli, grezzi = self.stack(porta_chiusa())
        grezzi["moduli/posta-finta/azioni/male.sh"] = 'echo "== In breve"\necho "✔ Va."\n'
        imp = self.prepara(moduli, grezzi)
        lib.scrivi_json(imp.p(*salute.FILE), {"quando": 1, "moduli": {}, "server": [
            {"id": "disco", "nome": "Spazio sul disco", "tipo": "errore", "testo": "usato il 96%"}]})
        codice, testo = self.collauda(imp)
        self.assertEqual(codice, 1, testo)
        breve = testo[testo.index("== In breve"):]
        self.assertIn("collaudo NON superato: 2 anomalie (3 prove superate su 3)", breve)
        self.assertIn("✖ Pagina: ", breve)
        self.assertIn("✖ Spazio sul disco: usato il 96%", breve)

    def test_con_le_schede_rotte_non_parte(self):
        moduli, grezzi = self.stack(porta_chiusa())
        moduli["base"]["azioni"][0]["voce-inventata"] = 1
        imp = self.prepara(moduli, grezzi)
        codice, testo = self.collauda(imp)
        self.assertEqual(codice, 2)
        self.assertIn("le schede dei moduli hanno errori", testo)


class DallaConsole(unittest.TestCase):
    """Il pulsante vero della pagina Sistema, sulle schede vere, come lo preme la console."""

    def setUp(self):
        base = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, base, True)
        self.file = os.path.join(base, "impianto.json")
        with open(self.file, "w", encoding="utf-8") as f:
            json.dump({"formato": 1, "profilo": "centrale", "dominio": "esempio.it", "estensioni": [], "radice": RADICE,
                       "lavoro": os.path.join(base, "lavoro"), "segreti": os.path.join(base, "segreti.env"),
                       "dati": os.path.join(base, "dati"), "docker": "/bin/true", "github": "http://127.0.0.1:19",
                       "copie": {"cartella": os.path.join(base, "copie"), "attive": False}}, f)
        self.imp = lib.leggi_impianto(self.file)
        for d in (c.LAVORI, c.TMP, c.ESITI):
            os.makedirs(self.imp.p(*d), exist_ok=True)
        os.makedirs(os.path.dirname(self.imp.p(*c.STATO)), exist_ok=True)

    def test_il_file_resta_da_scaricare_anche_se_il_collaudo_non_passa(self):
        lavoro = {"tipo": "azione", "id": "0123456789abcdef", "utente": "mario", "modulo": "sistema", "azione": "collaudo"}
        self.assertTrue(c.lavoro_valido(lavoro))
        esito = c.esegui_lavoro(self.imp, lavoro)
        testo = esito["uscita"]
        # su un server appena nato: le schede stanno insieme, posta e backup non sono in uso
        self.assertEqual(esito["codice"], 1, testo)
        self.assertIn("-- Sistema: Controlla le schede\n✔ passata", testo)
        # la console non e' accesa: la sua pagina non risponde, e il collaudo non passa
        self.assertIn("✖ Sistema: ", testo[testo.index("== In breve"):])
        # un allarme da fuori mai impostato e' una cosa da fare, non una cosa rotta: non fa fallire il collaudo
        self.assertIn("-- Sorveglianza: Prova l'allarme esterno\n✔ passata", testo)
        self.assertIn("   ! Allarme esterno non configurato", testo)
        self.assertIn("! e altri 2 punti da verificare (nei dettagli e nel file)", testo[testo.index("== In breve"):])
        self.assertIn("! Posta di servizio non è in uso su questo server.", testo)
        self.assertIn("! Backup non è in uso su questo server.", testo)
        self.assertNotIn("ICARO", testo)                   # un aggiuntivo che qui non si usa non e' una cosa da dire
        self.assertNotIn("TAK Server", testo[testo.index("== Le prove dei moduli"):testo.index("== Prove manuali, fuori dal collaudo")])
        # con "consegna.sempre" il file c'e' anche se il pulsante e' finito con un errore
        self.assertEqual(esito["consegna"]["nome"], "takit-collaudo.txt")
        self.assertIn("✔ takit-collaudo.txt è pronto: si scarica una volta sola, entro 30 minuti.", testo)
        self.assertEqual(c.elenco_esiti(self.imp)[0]["codice"], 1)

    def test_senza_sempre_un_pulsante_che_fallisce_non_lascia_file(self):
        s = c.carica_stack(self.imp)
        m = s.moduli["sistema"]
        rapporto = next(a for a in m["azioni"] if a["id"] == "rapporto")
        self.assertNotIn("sempre", c.consegna_di(m, rapporto, "esempio.it"))
        il_collaudo = next(a for a in m["azioni"] if a["id"] == "collaudo")
        self.assertTrue(c.consegna_di(m, il_collaudo, "esempio.it")["sempre"])
        # in una scheda di prima "sempre" non vale, anche se qualcuno ce lo scrive
        self.assertNotIn("sempre", c.consegna_di(dict(m, formato=14), il_collaudo, "esempio.it"))


if __name__ == "__main__":
    unittest.main()
