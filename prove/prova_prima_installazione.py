"""La prima installazione: i moduli necessari si installano da soli (4/12/2026).

Richiesta: "l'installazione va in automatico sui moduli necessari e rimane a decisione dell'utente sui moduli aggiuntivi".
Su un server nuovo installa.sh lascia un file; finche' c'e', chi lavora per la console, quando non ha altro da fare,
mette in coda l'installazione del prossimo modulo necessario. Si ferma dove serve chi amministra e dove non riesce.

Qui con le schede vere e un impianto in una cartella temporanea. Chi lavora e' finto: la prova guarda che cosa c'e' in
coda, lo toglie e scrive lei quello che un'installazione avrebbe lasciato."""
import base64
import contextlib
import hashlib
import io
import json
import os
import shutil
import subprocess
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
        self.scelta = c.file_della_scelta(self.imp)             # accanto ai segreti: qui, nella cartella temporanea

    def scegli(self, *scritte, da_file=""):
        """Lancia "scegli-password" come dal terminale: le password scritte, una per domanda."""
        date, testo = list(scritte), io.StringIO()
        with contextlib.redirect_stdout(testo):
            codice = c.cmd_scegli_password(self.imp, chiedi=(lambda _: date.pop(0)) if scritte else None, da_file=da_file)
        return codice, testo.getvalue()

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
        self.assertEqual(self.scegli("Una-frase-lunga-7", "Una-frase-lunga-7")[0], 0)   # installa.sh la chiede prima
        os.unlink(self.scelta)                                   # ...e l'installazione del login l'ha messa ad akadmin
        codice, detto = self.parte()
        self.assertEqual(codice, 0)
        self.assertIn("✔ i moduli necessari si installano automaticamente", detto)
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
        self.assertEqual(stato["serve"], ["il file da caricare (Pacchetto di TAK Server)", "i dati richiesti dall'installazione"])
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
        # finita (i moduli ci sono e la password di akadmin e' stata scelta): il file si toglie, e gli aggiuntivi
        # non li tocca nessuno
        self.assertEqual(c.avanti_con_la_prima_installazione(self.imp), "")
        self.assertFalse(os.path.exists(self.stato))
        self.assertIsNone(c.prima_installazione(self.imp))
        self.assertEqual(self.coda(), [])
        self.assertEqual(os.listdir(self.imp.p(*c.LAVORI)), [])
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


class PasswordDiAkadmin(Banco):
    """(4/12/2026: "il terminale deve chiedere la password da dare ad akadmin") Sul server resta solo
    l'impronta, nel formato di Django, finche' il login non l'ha presa."""
    BUONA = "Monte-Rosa-4634-metri"

    def test_l_impronta_e_quella_che_django_sa_controllare(self):
        impronta = c.impronta_django(self.BUONA)
        self.assertRegex(impronta, c.RE_IMPRONTA_DJANGO)
        nome, giri, sale, valore = impronta.split("$")
        self.assertEqual((nome, giri), ("pbkdf2_sha256", "600000"))
        # il conto rifatto come lo fa Django (PBKDF2PasswordHasher): stessa password, stesso sale, stessi giri
        rifatta = base64.b64encode(hashlib.pbkdf2_hmac("sha256", self.BUONA.encode(), sale.encode(), int(giri))).decode()
        self.assertEqual(valore, rifatta)
        self.assertNotEqual(c.impronta_django(self.BUONA), impronta)              # il sale cambia ogni volta
        # che Authentik la accetti davvero lo prova il laboratorio automatico, entrando con quella password

    def test_scritta_due_volte_lascia_solo_l_impronta(self):
        codice, detto = self.scegli(self.BUONA, self.BUONA)
        self.assertEqual(codice, 0, detto)
        self.assertIn("== Primo amministratore del login", detto)
        self.assertIn("✔ password impostata: akadmin la riceve all'installazione del login", detto)
        with open(self.scelta) as f:
            scritto = f.read()
        self.assertRegex(scritto.strip(), c.RE_IMPRONTA_DJANGO)
        self.assertEqual(os.stat(self.scelta).st_mode & 0o777, 0o600)
        self.assertEqual(os.path.dirname(self.scelta), os.path.dirname(self.imp.segreti))
        # la password in chiaro non e' in nessun file di questo server finto, ne' in quello che il comando ha detto
        self.assertNotIn(self.BUONA, detto)
        for cartella, _, nomi in os.walk(self.t):
            for n in nomi:
                with open(os.path.join(cartella, n), "rb") as f:
                    self.assertNotIn(self.BUONA.encode(), f.read(), n)
        self.assertEqual(self.coda(), [])                                         # il login non c'e' ancora: niente da fare adesso
        self.assertIsInstance(leggi_json(self.imp.p(*c.PASSWORD_SCELTA)), dict)

    def test_una_password_che_non_va_si_richiede_tre_volte_e_poi_si_lascia(self):
        codice, detto = self.scegli("corta", "password-lunga-ma-ovvia", "Monte-Rosa-4634-metrì")
        self.assertEqual(codice, 1)
        self.assertEqual(detto.count("! Password non valida"), 3)
        self.assertIn("ERRORE: password non impostata. Si può impostare in seguito, rilanciando:", detto)
        self.assertIn("scegli-password --impianto " + self.file, detto)
        self.assertFalse(os.path.exists(self.scelta))
        self.assertIsNone(leggi_json(self.imp.p(*c.PASSWORD_SCELTA)))
        # due scritture diverse, poi giuste
        codice, detto = self.scegli(self.BUONA, self.BUONA + "x", self.BUONA, self.BUONA)
        self.assertEqual(codice, 0)
        self.assertIn("! Le due password non coincidono.", detto)

    def test_dal_file_per_le_prove_automatiche(self):
        dove = os.path.join(self.t, "pw")
        with open(dove, "w") as f:
            f.write(self.BUONA + "\n")
        self.assertEqual(self.scegli(da_file=dove)[0], 0)
        self.assertTrue(os.path.exists(self.scelta))
        with open(dove, "w") as f:
            f.write("corta\n")
        codice, detto = self.scegli(da_file=dove)
        self.assertEqual(codice, 1)
        self.assertIn("ERRORE: la password nel file non è valida", detto)

    def test_scelta_a_login_gia_installato_si_applica_subito_con_un_lavoro_senza_dati(self):
        self.installato("ingresso", "identita")
        codice, detto = self.scegli(self.BUONA, self.BUONA)
        self.assertEqual(codice, 0)
        self.assertIn("il login è già installato, viene assegnata ad akadmin ora", detto)
        lavori = [c.leggi_lavoro(self.imp.p(*c.LAVORI, n)) for n in sorted(os.listdir(self.imp.p(*c.LAVORI)))]
        self.assertEqual([(x["tipo"], x["utente"]) for x in lavori], [("primo-amministratore", "takit-prima-installazione")])
        self.assertEqual(set(lavori[0]), {"tipo", "id", "utente"})                # nessun dato: l'impronta sta nel suo file
        self.assertTrue(c.lavoro_valido(lavori[0]))
        self.assertFalse(c.lavoro_valido(dict(lavori[0], impronta=c.impronta_django(self.BUONA))))
        self.assertFalse(c.lavoro_valido(dict(lavori[0], password=self.BUONA)))

    def applica_finto(self, codice, uscita="== In breve\n✔ fatto"):
        """Chi lavora esegue il lavoro, con il programma del login finto: restituisce il risultato e il comando lanciato."""
        lanciati = []

        def finto_lancio(comando, cartella, ambiente, vivo, attesa=0, **_):
            lanciati.append((comando, ambiente))
            return codice, uscita

        vero = c.lancia_e_segui
        c.lancia_e_segui = finto_lancio
        try:
            esito = c.esegui_lavoro(self.imp, {"tipo": "primo-amministratore", "id": "0123456789abcdef", "utente": "takit-prima-installazione"})
        finally:
            c.lancia_e_segui = vero
        return esito, lanciati

    def test_chi_lavora_la_fa_mettere_dal_modulo_del_login(self):
        self.installato("ingresso", "identita")
        self.scegli(self.BUONA, self.BUONA)
        self.coda()
        esito, lanciati = self.applica_finto(0)
        self.assertEqual((esito["codice"], esito["modulo"], esito["nome"]),
                         (0, "identita", "Login unico: Imposta la password del primo amministratore"))
        comando, ambiente = lanciati[0]
        self.assertEqual(comando, ["/bin/bash", os.path.join(RADICE, "moduli", "identita", "servizi", "applica-password.sh")])
        self.assertEqual(ambiente["TAKIT_SEGRETI"], self.imp.segreti)
        self.assertNotIn(self.BUONA, json.dumps(ambiente))
        self.assertIsInstance(leggi_json(self.imp.p(*c.PASSWORD_SCELTA)), dict)
        # il login non e' pronto (codice 3): non e' un errore, e la scelta resta; rifiutata (1): la scelta non vale piu'
        esito, _ = self.applica_finto(3, "== In breve\n! Il login non è ancora pronto")
        self.assertEqual(esito["codice"], 0)
        self.assertIsInstance(leggi_json(self.imp.p(*c.PASSWORD_SCELTA)), dict)
        esito, _ = self.applica_finto(1, "== In breve\n! akadmin ha già una password sua")
        self.assertEqual(esito["codice"], 1)
        self.assertIsNone(leggi_json(self.imp.p(*c.PASSWORD_SCELTA)))
        # senza login installato, o senza niente in attesa, non lancia niente
        os.unlink(self.scelta)
        esito, lanciati = self.applica_finto(0)
        self.assertEqual(lanciati, [])
        self.assertIn("Nessuna password in attesa di essere applicata", esito["uscita"])

    def test_la_guida_non_finisce_finche_la_password_non_e_scelta_e_messa(self):
        self.parte()
        self.coda()
        self.installato("ingresso", "identita", "nucleo-tak", "portale")
        # i moduli ci sono tutti, la password no: la guida resta e lo dice
        self.assertEqual(c.avanti_con_la_prima_installazione(self.imp), "")
        self.assertEqual(c.prima_installazione(self.imp), {"manca_password": True})
        self.assertTrue(os.path.exists(self.stato))
        # scelta dal terminale: il comando mette in coda il lavoro; se il login non era pronto, chi lavora riprova
        # da solo, al massimo tre volte
        self.scegli(self.BUONA, self.BUONA)
        self.assertEqual([x for x in self.coda()], [])            # (coda() mostra solo i pulsanti: il lavoro e' di un altro tipo)
        for giro in range(3):
            self.assertEqual(c.avanti_con_la_prima_installazione(self.imp), "identita", giro)
            nomi = os.listdir(self.imp.p(*c.LAVORI))
            self.assertEqual(len(nomi), 1)
            self.assertEqual(c.leggi_lavoro(self.imp.p(*c.LAVORI, nomi[0]))["tipo"], "primo-amministratore")
            self.coda()
        self.assertEqual(c.avanti_con_la_prima_installazione(self.imp), "")
        self.assertTrue(os.path.exists(self.stato))
        # il login l'ha presa (il file dell'impronta non c'e' piu'): finita
        os.unlink(self.scelta)
        self.assertEqual(c.avanti_con_la_prima_installazione(self.imp), "")
        self.assertFalse(os.path.exists(self.stato))


class PerUnRipristino(Banco):
    """(2.9.1) Un server nuovo su cui va ripristinato un backup: niente si installa prima, da solo o a mano."""

    def parte_per_un_ripristino(self):
        testo = io.StringIO()
        with contextlib.redirect_stdout(testo):
            codice = c.main(["prima-installazione", "--ripristino", "--impianto", self.file])
        return codice, testo.getvalue()

    def test_non_si_installa_niente_da_solo_e_la_guida_lo_dice(self):
        codice, detto = self.parte_per_un_ripristino()
        self.assertEqual(codice, 0, detto)
        self.assertIn("nessun modulo viene installato", detto)
        for _ in range(3):
            self.assertEqual(c.avanti_con_la_prima_installazione(self.imp), "")
        self.assertEqual(self.coda(), [])
        self.assertEqual(c.genera_stato(self.imp)["prima_installazione"], {"ripristino": True})
        self.assertTrue(c.guida_dal_vivo(self.imp, [], None, {})["ripristino"])

    def test_installa_premuto_a_mano_viene_rifiutato(self):
        self.parte_per_un_ripristino()
        self.coda()
        c.scrivi_stato(self.imp)
        codice, risposta = c.Servizio(self.imp).azione({"modulo": "ingresso", "azione": "sistema-installa"}, "anna")
        self.assertEqual(codice, 409)
        self.assertIn("attende il ripristino di un backup", risposta["errore"])
        self.assertEqual(self.coda(), [])

    def test_si_puo_tornare_all_installazione_da_zero(self):
        self.parte_per_un_ripristino()
        self.parte()
        self.coda()
        self.assertFalse(c.in_attesa_del_ripristino(self.imp))
        self.assertEqual(c.avanti_con_la_prima_installazione(self.imp), "ingresso")

    def test_con_i_moduli_al_loro_posto_il_segno_si_toglie(self):
        self.parte_per_un_ripristino()
        self.installato("ingresso", "identita", "nucleo-tak", "portale")
        self.assertEqual(c.avanti_con_la_prima_installazione(self.imp), "")
        self.assertFalse(os.path.exists(self.stato))


class LaGuida(Banco):
    """La guida nel Riepilogo: i passi si danno anche mentre un modulo si installa, e lo stato si legge dal vivo."""

    def servizio(self):
        c.scrivi_stato(self.imp)
        return c.Servizio(self.imp)

    CAMPI = {"organizzazione": "Soccorso Prova", "unita": "Stazione", "citta": "Varese", "regione": "Lombardia", "paese": "IT",
             "radice": "prova-radice", "intermedia": "prova-intermedia"}

    def test_senza_prima_installazione_non_c_e_e_i_pulsanti_aspettano_come_sempre(self):
        s = self.servizio()
        self.assertIsNone(s.stato("anna")["guida"])
        c.scrivi_json(self.imp.p(*c.IN_CORSO), {"id": "x", "nome": "x", "utente": "x", "inizio": int(time.time())})
        campi = dict(self.CAMPI)
        codice, risposta = s.azione({"modulo": "nucleo-tak", "azione": "sistema-risposte", "campi": campi}, "anna")
        self.assertEqual((codice, risposta["errore"]), (409, "un'altra operazione è in corso: attendere il termine"))

    def test_i_dati_si_danno_anche_mentre_un_modulo_si_installa(self):
        self.parte()
        s = self.servizio()
        guida = s.stato("anna")["guida"]
        self.assertEqual((guida["passi"], guida["installati"], guida["aspetta"]), ({"password": ""}, [], ""))
        # l'ingresso si sta installando: i dati del TAK Server si possono mandare lo stesso
        c.scrivi_json(self.imp.p(*c.IN_CORSO), {"id": "f" * 16, "nome": "Ingresso: Installa", "utente": "takit-prima-installazione",
                                               "inizio": int(time.time())})
        campi = dict(self.CAMPI)
        self.assertEqual(sorted(campi), sorted(d["id"] for d in domande_di(self.s.moduli["nucleo-tak"])))
        codice, risposta = s.azione({"modulo": "nucleo-tak", "azione": "sistema-risposte", "campi": campi}, "anna")
        self.assertEqual(codice, 200, risposta)
        guida = s.stato("anna")["guida"]
        self.assertEqual(guida["passi"]["risposte:nucleo-tak"], "in_coda")
        self.assertEqual(guida["mandati"], {"risposte:nucleo-tak": risposta["id"]})
        # un altro pulsante, intanto, aspetta come sempre
        codice, _ = s.azione({"modulo": "sistema", "azione": "collaudo"}, "anna")
        self.assertEqual(codice, 409)
        # chi lavora ci arriva: i dati sono salvati, il passo e' fatto
        os.unlink(self.imp.p(*c.IN_CORSO))
        for nome in sorted(os.listdir(self.imp.p(*c.LAVORI))):
            lavoro = c.leggi_lavoro(self.imp.p(*c.LAVORI, nome))
            os.unlink(self.imp.p(*c.LAVORI, nome))
            if lavoro and lavoro.get("tipo") == "azione":
                self.assertEqual(c.esegui_lavoro(self.imp, lavoro)["codice"], 0)
        guida = s.stato("anna")["guida"]
        self.assertEqual(guida["passi"]["risposte:nucleo-tak"], "fatta")
        self.assertEqual(leggi_json(self.imp.p("risposte.json"))["nucleo-tak"]["citta"], "Varese")
        # con il pacchetto caricato e la password scelta nel terminale, la guida li da' per fatti
        scrivi_json(self.imp.p(*c.PACCHETTI), {"nucleo-tak": {"nome": "takserver-docker-hardened-5.8.zip", "quando": 1}})
        self.scegli("Monte-Rosa-4634-metri", "Monte-Rosa-4634-metri")
        self.installato("ingresso")
        guida = s.stato("anna")["guida"]
        self.assertEqual(guida["passi"], {"password": "fatta", "risposte:nucleo-tak": "fatta", "pacchetto:nucleo-tak": "fatta"})
        self.assertEqual(guida["installati"], ["ingresso"])

    def test_il_servizio_web_non_riceve_mai_la_password_di_akadmin(self):
        with open(os.path.join(RADICE, "console", "takit_console.py"), encoding="utf-8") as f:
            console = f.read()
        self.assertNotIn("/api/primo-amministratore", console)
        with open(os.path.join(RADICE, "console", "pagina.html"), encoding="utf-8") as f:
            self.assertNotIn("/api/primo-amministratore", f.read())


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


class LaGuidaFinale(Banco):
    """(2.10.0) Dopo i moduli necessari la guida continua con i passi che restano, fino al collaudo superato."""

    def finita_la_prima(self):
        self.scegli("Una-frase-lunga-7", "Una-frase-lunga-7")
        os.unlink(self.scelta)
        self.parte()
        self.coda()
        self.installato("ingresso", "identita", "nucleo-tak", "portale")
        self.assertEqual(c.avanti_con_la_prima_installazione(self.imp), "")

    def lo_stato(self, **cose):
        da = leggi_json(self.imp.p(*c.COMPLETAMENTO))["da"]
        base = {"generato": 1, "controlli": [], "esiti": [], "controllati": da + 60, "backup_attivi": False, "chiave_backup": False,
                "backup_solo_qui": False, "posta_impostata": False, "campanello": {"impostato": False},
                "accesso_diretto": {"aperto": True}}
        return dict(base, **cose), da

    def test_su_un_server_gia_in_uso_non_compare(self):
        self.assertIsNone(c.guida_finale(self.imp, {"generato": 1}))
        c.scrivi_stato(self.imp)
        self.assertIsNone(c.Servizio(self.imp).stato("anna")["finale"])

    def test_parte_quando_la_prima_installazione_finisce(self):
        self.finita_la_prima()
        stato, _ = self.lo_stato()
        self.assertEqual(set(c.guida_finale(self.imp, stato)["passi"].values()), {""})
        c.scrivi_stato(self.imp)
        visto = c.Servizio(self.imp).stato("anna")
        self.assertIsNone(visto["guida"])
        self.assertEqual(visto["finale"]["passi"]["collaudo"], "")

    def test_il_codice_controllato_prima_che_ci_fosse_il_login_non_vale(self):
        self.finita_la_prima()
        ok = [{"id": "codice", "tipo": "ok"}]
        stato, da = self.lo_stato(controlli=ok)
        self.assertIn("codice", c.passi_riusciti(stato, da))
        self.assertNotIn("codice", c.passi_riusciti(dict(stato, controllati=da - 60), da))

    def test_un_collaudo_non_superato_non_basta(self):
        self.finita_la_prima()
        for codice, voluto in ((1, False), (0, True)):
            stato, da = self.lo_stato(esiti=[{"modulo": "sistema", "azione": "collaudo", "codice": codice, "fine": 2 ** 40}])
            self.assertEqual("collaudo" in c.passi_riusciti(stato, da), voluto)

    def test_si_saltano_solo_i_facoltativi_e_alla_fine_la_carta_sparisce(self):
        self.finita_la_prima()
        s = c.Servizio(self.imp)
        for passo, si_salta in c.PASSI_DA_COMPLETARE:
            self.assertEqual(s.passo({"passo": passo, "come": "saltata"}, "anna")[0], 200 if si_salta else 409, passo)
        for sbagliata in ({}, [], {"passo": "x", "come": "fatta"}, {"passo": "posta", "come": "boh"}, {"passo": ["posta"], "come": ""}):
            self.assertEqual(s.passo(sbagliata, "anna")[0], 400, sbagliata)
        stato, _ = self.lo_stato()
        self.assertEqual([p for p, v in s.finale(stato)["passi"].items() if not v], ["codice", "collaudo", "accesso"])
        fatto, _ = self.lo_stato(controlli=[{"id": "codice", "tipo": "ok"}], accesso_diretto={"aperto": False},
                              esiti=[{"modulo": "sistema", "azione": "collaudo", "codice": 0, "fine": 2 ** 40}])
        self.assertIsNone(s.finale(fatto))
        self.assertIsNone(s.finale(stato), "un passo riuscito resta fatto: la carta non torna")

    def test_senza_backup_non_si_chiedono_chiave_e_archivio(self):
        self.finita_la_prima()
        s = c.Servizio(self.imp)
        s.passo({"passo": "backup", "come": "saltata"}, "anna")
        passi = s.finale(self.lo_stato()[0])["passi"]
        self.assertEqual((passi["chiave"], passi["archivio"]), ("saltata", "saltata"))
        s.passo({"passo": "backup", "come": ""}, "anna")
        self.assertEqual(s.finale(self.lo_stato()[0])["passi"]["chiave"], "")


class Intorno(unittest.TestCase):
    def test_installa_sh_controlla_i_nomi_prima_di_scrivere_l_impianto(self):
        testo = self.leggi("installa.sh")
        nomi = testo.index('collegamento.py" nomi --dominio "$dominio"')
        self.assertLess(nomi, testo.index('cat > "$IMPIANTO" <<JSON'))
        # interrotto prima della prima installazione, la volta dopo riprende: il segno si toglie solo alla fine
        self.assertLess(testo.index('> "$DA_FINIRE"'), testo.index('" scegli-password --impianto'))
        self.assertLess(testo.index('" prima-installazione --impianto'), testo.index('rm -f "$DA_FINIRE"'))

    def test_installa_sh_si_ferma_sui_nomi_sbagliati(self):
        """Il pezzo vero di installa.sh, con un controllo finto che va bene al terzo tentativo e un dominio corretto."""
        testo = self.leggi("installa.sh")
        pezzo = testo[testo.index("  chiedi_dominio() {"):testo.index("  until [ -f \"$QUI/profili/$profilo.json\" ]")]
        with tempfile.TemporaryDirectory() as t:
            prologo = ("set -euo pipefail\nQUI=.\nSENZA_DOMANDE=\ndominio=\ndici() { echo \"$*\"; }\n"
                       "python3() { echo \"$4\" >> " + t + "/chiesti; [ \"$(wc -l < " + t + "/chiesti)\" -ge 3 ]; }\n")
            r = subprocess.run(["bash", "-c", prologo + pezzo + '\necho "esito:$dominio"'], capture_output=True, text=True,
                               input="non valido\nsbagliato.it\n\ncambia\ngiusto.it\n\n")
            self.assertEqual(r.returncode, 0, r.stderr)
            self.assertEqual(r.stdout.strip().split("\n")[-1], "esito:giusto.it")
            with open(os.path.join(t, "chiesti")) as f:
                self.assertEqual(f.read().split(), ["sbagliato.it", "sbagliato.it", "giusto.it"])
            r = subprocess.run(["bash", "-c", "set -euo pipefail\nQUI=.\nSENZA_DOMANDE=\ndominio=\ndici() { echo \"$*\"; }\n"
                                "python3() { return 1; }\n" + pezzo + '\necho "esito:$dominio"'], capture_output=True, text=True,
                               input="a.it\nsalta\n\n")
            self.assertEqual((r.returncode, r.stdout.strip().split("\n")[-1]), (0, "esito:a.it"), r.stderr)

    def leggi(self, *percorso):
        with open(os.path.join(RADICE, *percorso), encoding="utf-8") as f:
            return f.read()

    def test_installa_sh_la_fa_partire_solo_su_un_server_nuovo(self):
        testo = self.leggi("installa.sh")
        nuovo, comando = testo.index("\n  NUOVO=1\n"), testo.index('takit_console.py" prima-installazione --impianto')
        # (4/12/2026) la password di akadmin la chiede il terminale, prima che l'installazione automatica parta
        scelta = testo.index('takit_console.py" scegli-password --impianto "$IMPIANTO" \\\n')
        self.assertLess(testo.index("systemctl enable --now $(cat"), scelta)
        self.assertLess(scelta, comando)
        self.assertIn('--da-file "$TAKIT_PASSWORD_AKADMIN_FILE"', testo)
        self.assertIn("Nel login e nella console si accede come akadmin, con la password impostata qui sopra.", testo)
        # NUOVO=1 sta nel ramo che scrive il file dell'impianto; il comando viene dopo che i servizi sono accesi
        self.assertLess(testo.index('if [ -f "$IMPIANTO" ]; then'), nuovo)
        self.assertLess(nuovo, testo.index('cat > "$IMPIANTO" <<JSON'))
        self.assertLess(testo.index("systemctl enable --now $(cat"), comando)
        self.assertIn('  dici "== Prima installazione"\n  python3 "$QUI/console/takit_console.py" prima-installazione', testo)
        self.assertIn("Ingresso e Login si stanno già installando automaticamente", testo)

    def test_installa_sh_chiede_se_c_e_un_backup_da_ripristinare(self):
        """La domanda viene prima di installare qualunque modulo, e con il ripristino la password di akadmin non si chiede."""
        testo = self.leggi("installa.sh")
        pezzo = testo[testo.index('  if [ -z "$SENZA_DOMANDE" ]; then\n    risposta=""'):testo.index("\n  NUOVO=1\n")]
        for scritte, voluto in (("\n", ""), ("no\n", ""), ("sì\n", "1"), ("SI\n", "1"), ("forse\ns\n", "1")):
            r = subprocess.run(["bash", "-c", "set -euo pipefail\ndici() { echo \"$*\"; }\nSENZA_DOMANDE=\nRIPRISTINO=\n"
                                + pezzo + '\necho "esito:$RIPRISTINO"'], input=scritte, capture_output=True, text=True)
            self.assertEqual((r.returncode, r.stdout.strip().split("\n")[-1]), (0, "esito:" + voluto), (scritte, r.stderr))
        ripristino = testo.index("prima-installazione --ripristino --impianto")
        self.assertLess(ripristino, testo.index('elif [ -n "$NUOVO" ]; then\n  if [ -z "$SENZA_DOMANDE" ]; then'))
        self.assertLess(testo.index('[ -n "$NUOVO" ] && [ -n "$RIPRISTINO" ]'), ripristino)
        self.assertLess(ripristino, testo.index('" scegli-password --impianto'))

    def test_la_pagina_dice_a_che_punto_e_e_da_chi(self):
        pagina = self.leggi("console", "pagina.html")
        for atteso in ('u==="takit-prima-installazione"?"la prima installazione"', "function cartaGuida(daAvere){",
                       "if(stato.guida&&!stato.errori.length)p.append(stato.guida.ripristino?cartaRipristino(daAvere):cartaGuida(daAvere));",
                       "All'amministratore servono solo i dati qui sotto: si possono inserire subito, uno dopo l'altro, anche mentre l'installazione procede.",
                       "Impostata nel terminale durante l'installazione.", "/console/takit_console.py scegli-password --impianto ",
                       "Richiesta registrata: verrà applicata al termine dell'installazione in corso.",
                       'manda:c=>chiedi("/api/azione",{modulo:m.id,azione:"sistema-risposte",campi:c})',
                       "caricaFile(m,scelta.files[0],null,true)", "Installazione automatica in corso: nessuna azione richiesta.",
                       "Installazione non riuscita, senza nuovi tentativi automatici", ": si avvia automaticamente.",
                       "Quello che fa la console"):
            self.assertIn(atteso, pagina)
        # la guida viene prima delle cose da fare, e i suoi pulsanti non aspettano che la console sia libera
        self.assertLess(pagina.index(":cartaGuida(daAvere));"), pagina.index('z.id="da-fare"'))
        guida = pagina[pagina.index("function cartaGuida(daAvere){"):pagina.index("function cartaRipristino(daAvere){")]
        self.assertNotIn("fermi()", guida)
        self.assertNotIn("pulsante(", guida)


if __name__ == "__main__":
    unittest.main()
