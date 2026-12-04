"""La prima installazione: i moduli necessari si installano da soli (4/12/2026).

Andrea: "l'installazione va in automatico sui moduli necessari e rimane a decisione dell'utente sui moduli aggiuntivi".
Su un server nuovo installa.sh lascia un file; finche' c'e', chi lavora per la console, quando non ha altro da fare,
mette in coda l'installazione del prossimo modulo necessario. Si ferma dove serve chi amministra e dove non riesce.

Qui con le schede vere e un impianto in una cartella temporanea. Chi lavora e' finto: la prova guarda che cosa c'e' in
coda, lo toglie e scrive lei quello che un'installazione avrebbe lasciato."""
import contextlib
import io
import json
import os
import shutil
import sys
import tempfile
import time
import unittest

QUI = os.path.dirname(os.path.abspath(__file__))
RADICE = os.path.dirname(QUI)
sys.path.insert(0, os.path.join(RADICE, "strumenti"))
sys.path.insert(0, os.path.join(RADICE, "console"))
sys.path.insert(0, QUI)

import finto  # noqa: E402,F401
import takit_console as c  # noqa: E402
from impianto import classe_del_modulo, domande_di, ha_servizi, leggi_impianto, leggi_json, scrivi_json  # noqa: E402


class Banco(unittest.TestCase):
    def setUp(self):
        self.t = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.t, True)
        self.file = os.path.join(self.t, "impianto.json")
        with open(self.file, "w", encoding="utf-8") as f:
            json.dump({"formato": 1, "profilo": "centrale", "dominio": "esempio.it", "estensioni": [], "radice": RADICE,
                       "lavoro": os.path.join(self.t, "lavoro"), "segreti": os.path.join(self.t, "segreti.env"),
                       "dati": os.path.join(self.t, "dati"), "docker": "/bin/true", "github": "http://127.0.0.1:19"}, f)
        self.imp = leggi_impianto(self.file)
        for cartella in (c.LAVORI, c.TMP, c.ESITI):
            os.makedirs(self.imp.p(*cartella), exist_ok=True)
        self.s = c.carica_stack(self.imp)
        self.assertEqual(self.s.errori, [])
        self.stato = self.imp.p(*c.PRIMA_INSTALLAZIONE)

    def parte(self):
        testo = io.StringIO()
        with contextlib.redirect_stdout(testo):
            codice = c.cmd_prima_installazione(self.imp)
        return codice, testo.getvalue()

    def coda(self, togli=True):
        """I lavori in coda, in ordine, senza quelli di servizio; di solito li toglie, come farebbe chi lavora."""
        trovati = []
        for nome in sorted(os.listdir(self.imp.p(*c.LAVORI))):
            lavoro = c.leggi_lavoro(self.imp.p(*c.LAVORI, nome))
            if togli:
                os.unlink(self.imp.p(*c.LAVORI, nome))
            if lavoro and lavoro.get("tipo") == "azione":
                trovati.append(lavoro)
        return trovati

    def installato(self, *moduli):
        ci_sono = leggi_json(self.imp.p("installati.json")) or {}
        ci_sono.update({m: {"quando": int(time.time()), "acceso": True} for m in moduli})
        scrivi_json(self.imp.p("installati.json"), ci_sono)

    def esito(self, modulo, codice, utente=c.UTENTE_PRIMA_INSTALLAZIONE):
        time.sleep(0.002)
        c.salva_esito(self.imp, {"id": os.urandom(4).hex(), "tipo": "azione", "modulo": modulo, "azione": "sistema-installa",
                                 "utente": utente, "inizio": 1, "fine": 2, "codice": codice, "uscita": "== In breve\n"})

    def risposte_e_pacchetto(self, modulo="nucleo-tak"):
        m = self.s.moduli[modulo]
        scrivi_json(self.imp.p("risposte.json"), {modulo: {d["id"]: "x" for d in domande_di(m)}})
        scrivi_json(self.imp.p(*c.PACCHETTI), {modulo: {"nome": "takserver-docker-hardened-5.6.zip", "quando": 1}})


class DaSola(Banco):
    def test_su_un_server_gia_in_uso_non_fa_niente(self):
        self.assertEqual(c.avanti_con_la_prima_installazione(self.imp), "")
        self.assertEqual(self.coda(), [])
        self.assertIsNone(c.prima_installazione(self.imp))
        self.assertIsNone(c.genera_stato(self.imp)["prima_installazione"])
        # e il comando di installa.sh, rilanciato dove qualcosa e' gia' installato, non la fa partire
        self.installato("ingresso")
        codice, detto = self.parte()
        self.assertEqual(codice, 0)
        self.assertIn("! su questo server ci sono già moduli installati", detto)
        self.assertFalse(os.path.exists(self.stato))

    def test_i_necessari_sono_quelli_del_profilo_nell_ordine_giusto(self):
        self.assertEqual(c.necessari_da_installare(self.imp), ["ingresso", "identita", "nucleo-tak", "portale"])
        for mid in c.necessari_da_installare(self.imp):
            self.assertEqual(classe_del_modulo(self.s, self.imp, mid), "necessario")
            self.assertTrue(ha_servizi(self.s.moduli[mid]))
        self.installato("ingresso", "portale")
        self.assertEqual(c.necessari_da_installare(self.imp), ["identita", "nucleo-tak"])

    def test_il_giro_intero_si_ferma_solo_al_tak_server(self):
        codice, detto = self.parte()
        self.assertEqual(codice, 0)
        self.assertIn("✔ i moduli necessari si installano da soli", detto)
        self.assertEqual(self.coda(), [])                         # solo la sveglia per chi lavora (un lavoro di servizio)
        self.assertEqual(c.prima_installazione(self.imp), {})
        # ingresso, poi il login: uno alla volta, a nome della prima installazione, senza risposte
        self.assertEqual(c.avanti_con_la_prima_installazione(self.imp), "ingresso")
        lavori = self.coda()
        self.assertEqual([(x["modulo"], x["azione"], x["utente"]) for x in lavori],
                         [("ingresso", "sistema-installa", "takit-prima-installazione")])
        self.assertTrue(c.lavoro_valido(lavori[0]))
        self.installato("ingresso")
        self.esito("ingresso", 0)
        self.assertEqual(c.avanti_con_la_prima_installazione(self.imp), "identita")
        self.assertEqual([x["modulo"] for x in self.coda()], ["identita"])
        self.installato("identita")
        self.esito("identita", 0)
        # il TAK Server aspetta chi amministra: niente in coda, e lo stato dice che cosa serve
        self.assertEqual(c.avanti_con_la_prima_installazione(self.imp), "")
        self.assertEqual(self.coda(), [])
        stato = c.genera_stato(self.imp)["prima_installazione"]
        self.assertEqual(stato["aspetta"], "nucleo-tak")
        self.assertEqual(stato["serve"], ["carica il file " + self.s.moduli["nucleo-tak"]["pacchetto"]["nome"],
                                          "premi Installa e rispondi alle domande"])
        self.assertNotIn("fermo", stato)
        # chiamata di nuovo non cambia niente (chi lavora la chiama ogni volta che la coda e' vuota)
        prima = os.stat(self.stato).st_mtime_ns
        self.assertEqual(c.avanti_con_la_prima_installazione(self.imp), "")
        self.assertEqual(os.stat(self.stato).st_mtime_ns, prima)
        # chi amministra installa il TAK Server dalla sua pagina: il portale parte da solo
        self.risposte_e_pacchetto()
        self.installato("nucleo-tak")
        self.esito("nucleo-tak", 0, utente="anna")
        self.assertEqual(c.avanti_con_la_prima_installazione(self.imp), "portale")
        self.assertEqual([x["modulo"] for x in self.coda()], ["portale"])
        self.installato("portale")
        # finita: il file si toglie, e gli aggiuntivi non li tocca nessuno
        self.assertEqual(c.avanti_con_la_prima_installazione(self.imp), "")
        self.assertFalse(os.path.exists(self.stato))
        self.assertIsNone(c.prima_installazione(self.imp))
        self.assertEqual(self.coda(), [])
        self.assertEqual(sorted(leggi_json(self.imp.p("installati.json"))), ["identita", "ingresso", "nucleo-tak", "portale"])

    def test_con_risposte_e_pacchetto_gia_dati_anche_il_tak_server_parte_da_solo(self):
        self.parte()
        self.coda()
        self.installato("ingresso", "identita")
        self.risposte_e_pacchetto()
        self.assertEqual(c.avanti_con_la_prima_installazione(self.imp), "nucleo-tak")

    def test_dove_non_riesce_si_ferma_e_non_riprova(self):
        self.parte()
        self.coda()
        self.assertEqual(c.avanti_con_la_prima_installazione(self.imp), "ingresso")
        self.coda()
        self.esito("ingresso", 1)
        for _ in range(3):                                         # la coda si svuota piu' volte: non riparte mai
            self.assertEqual(c.avanti_con_la_prima_installazione(self.imp), "")
            self.assertEqual(self.coda(), [])
        self.assertEqual(c.prima_installazione(self.imp), {"fermo": "ingresso"})
        # anche se il risultato non c'e' piu' (il server si e' spento a meta'): l'ha gia' provata, non riprova
        shutil.rmtree(self.imp.p(*c.ESITI))
        os.makedirs(self.imp.p(*c.ESITI))
        self.assertEqual(c.avanti_con_la_prima_installazione(self.imp), "")
        self.assertEqual(c.prima_installazione(self.imp), {"fermo": "ingresso"})
        # chi amministra preme Installa e riesce: da li' riparte da sola con il modulo dopo
        self.installato("ingresso")
        self.esito("ingresso", 0, utente="anna")
        self.assertEqual(c.avanti_con_la_prima_installazione(self.imp), "identita")
        self.assertEqual(c.prima_installazione(self.imp), {})

    def test_un_installazione_a_mano_non_riuscita_non_viene_riprovata_da_sola(self):
        """Il TAK Server: chi amministra ha dato tutto e ha premuto Installa, e non e' riuscita. Rifarla da soli, con i
        telefoni che aspettano e senza che nessuno abbia letto l'errore, non serve a niente."""
        self.parte()
        self.coda()
        self.installato("ingresso", "identita")
        self.assertEqual(c.avanti_con_la_prima_installazione(self.imp), "")
        self.assertEqual(c.prima_installazione(self.imp)["aspetta"], "nucleo-tak")
        self.risposte_e_pacchetto()
        self.esito("nucleo-tak", 1, utente="anna")
        self.assertEqual(c.avanti_con_la_prima_installazione(self.imp), "")
        self.assertEqual(self.coda(), [])
        self.assertEqual(c.prima_installazione(self.imp), {"fermo": "nucleo-tak"})


class ChiLavora(Banco):
    def test_chi_lavora_la_manda_avanti_quando_la_coda_e_vuota(self):
        """Con chi lavora vero e un'installazione finta: parte dalla sveglia di installa.sh e arriva fino al TAK Server."""
        fatte = []

        def finta(imp, lavoro):
            if lavoro.get("tipo") != "azione":
                return vera(imp, lavoro)                # la sveglia: un lavoro di servizio, lo fa quello vero
            fatte.append((lavoro.get("modulo"), lavoro.get("azione"), lavoro.get("utente")))
            self.installato(lavoro["modulo"])
            esito = {"id": lavoro["id"], "tipo": "azione", "modulo": lavoro["modulo"], "azione": lavoro["azione"],
                     "nome": "x", "utente": lavoro["utente"], "inizio": 1, "fine": 2, "codice": 0, "uscita": "== In breve\n✔ fatto"}
            c.salva_esito(imp, esito)
            return esito

        self.parte()
        vera = c.esegui_lavoro
        c.esegui_lavoro = finta
        self.addCleanup(setattr, c, "esegui_lavoro", vera)
        self.assertEqual(c.cmd_lavora(self.imp), 0)
        self.assertEqual(fatte, [("ingresso", "sistema-installa", "takit-prima-installazione"),
                                 ("identita", "sistema-installa", "takit-prima-installazione")])
        self.assertEqual(os.listdir(self.imp.p(*c.LAVORI)), [])
        stato = leggi_json(self.imp.p(*c.STATO))               # lo stato che la pagina legge, scritto da chi lavora
        self.assertEqual(stato["prima_installazione"]["aspetta"], "nucleo-tak")

    def test_un_guasto_nella_prima_installazione_non_ferma_chi_lavora(self):
        self.parte()
        with open(self.stato, "w") as f:
            f.write("{non e' json")
        self.assertEqual(c.cmd_lavora(self.imp), 0)
        self.assertEqual(os.listdir(self.imp.p(*c.LAVORI)), [])


class Intorno(unittest.TestCase):
    def leggi(self, *percorso):
        with open(os.path.join(RADICE, *percorso), encoding="utf-8") as f:
            return f.read()

    def test_installa_sh_la_fa_partire_solo_su_un_server_nuovo(self):
        testo = self.leggi("installa.sh")
        nuovo, comando = testo.index("  NUOVO=1\n"), testo.index('takit_console.py" prima-installazione --impianto')
        # NUOVO=1 sta nel ramo che scrive il file dell'impianto; il comando viene dopo che i servizi sono accesi
        self.assertLess(testo.index('if [ -f "$IMPIANTO" ]; then'), nuovo)
        self.assertLess(nuovo, testo.index('cat > "$IMPIANTO" <<JSON'))
        self.assertLess(testo.index("systemctl enable --now $(cat"), comando)
        self.assertIn('if [ -n "$NUOVO" ]; then\n  dici "== Prima installazione"', testo)
        self.assertIn("Ingresso e Login si stanno già installando da soli", testo)

    def test_la_pagina_dice_a_che_punto_e_e_da_chi(self):
        pagina = self.leggi("console", "pagina.html")
        for atteso in ('u==="takit-prima-installazione"?"la prima installazione"', "const daSola=stato.prima_installazione",
                       "La console li installa da sola, uno alla volta, in quest'ordine.",
                       "Aspetta te: apri la sua pagina, ", "Si sta installando da solo: non serve fare niente",
                       "L'installazione non è riuscita e non riprova da sola", ": parte da solo"):
            self.assertIn(atteso, pagina)


if __name__ == "__main__":
    unittest.main()
