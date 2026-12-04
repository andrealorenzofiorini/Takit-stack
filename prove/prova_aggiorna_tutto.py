"""strumenti/aggiorna_tutto.py: il pulsante "Aggiorna tutto" (4/12/2026).

Andrea: "tutto il sistema degli aggiornamenti e' un po' macchinoso". Un pulsante solo mette in coda, uno alla volta, i
pulsanti che si premerebbero a mano: backup, stack, controllo delle versioni, moduli, collaudo, e alla fine riepiloga.

Qui con le schede vere e un impianto in una cartella temporanea. Chi lavora per la console e' finto: dopo ogni passo
la prova guarda che cosa c'e' in coda, lo toglie e scrive il risultato che vuole lei."""
import contextlib
import io
import json
import os
import shutil
import sys
import tempfile
import time
import unittest
from unittest import mock

QUI = os.path.dirname(os.path.abspath(__file__))
RADICE = os.path.dirname(QUI)
sys.path.insert(0, os.path.join(RADICE, "strumenti"))
sys.path.insert(0, os.path.join(RADICE, "console"))
sys.path.insert(0, QUI)

import aggiorna_tutto as tutto  # noqa: E402
import aggiornamenti  # noqa: E402
import controlla  # noqa: E402
import takit_console as c  # noqa: E402
from impianto import impronte_dei_servizi, leggi_impianto, leggi_json, scrivi_json  # noqa: E402


class Banco(unittest.TestCase):
    con_i_backup = True

    def setUp(self):
        self.t = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.t, True)
        self.file = os.path.join(self.t, "impianto.json")
        d = {"formato": 1, "profilo": "centrale", "dominio": "esempio.it", "estensioni": [], "radice": RADICE,
             "lavoro": os.path.join(self.t, "lavoro"), "segreti": os.path.join(self.t, "segreti.env"),
             "dati": os.path.join(self.t, "dati"), "docker": "/bin/true", "github": "http://127.0.0.1:19"}
        if self.con_i_backup:
            d["copie"] = {"cartella": os.path.join(self.t, "copie")}
        with open(self.file, "w", encoding="utf-8") as f:
            json.dump(d, f)
        self.imp = leggi_impianto(self.file)
        for cartella in (c.LAVORI, c.TMP, c.ESITI):
            os.makedirs(self.imp.p(*cartella), exist_ok=True)
        self.s = c.carica_stack(self.imp)
        self.assertEqual(self.s.errori, [])
        self.stato = self.imp.p(*tutto.FILE)

    # ---- chi lavora per la console, finto
    def premi(self, utente="anna"):
        """Lancia il programma come lo lancerebbe il pulsante. Restituisce (codice, quello che ha scritto)."""
        testo = io.StringIO()
        with mock.patch.dict(os.environ, {"TAKIT_UTENTE": utente}), contextlib.redirect_stdout(testo):
            codice = tutto.main(["--impianto", self.file])
        return codice, testo.getvalue()

    def continua(self):
        return self.premi(tutto.UTENTE)

    def in_coda(self):
        return [c.leggi_lavoro(self.imp.p(*c.LAVORI, n)) for n in sorted(os.listdir(self.imp.p(*c.LAVORI)))]

    def nomi_in_coda(self):
        return [f"{x['modulo']}/{x['azione']}" for x in self.in_coda()]

    def esegui(self, quanti=None, codice=0, breve="fatto", uscita=None, tieni_il_giro=True):
        """Toglie dalla coda i primi lavori (tutti, meno la continuazione del giro) e ne scrive il risultato."""
        fatti = []
        for nome in sorted(os.listdir(self.imp.p(*c.LAVORI))):
            lavoro = c.leggi_lavoro(self.imp.p(*c.LAVORI, nome))
            if tieni_il_giro and lavoro["azione"] == "aggiorna-tutto":
                os.unlink(self.imp.p(*c.LAVORI, nome))                   # la continuazione la lancia la prova, a mano
                continue
            if quanti is not None and len(fatti) >= quanti:
                continue
            os.unlink(self.imp.p(*c.LAVORI, nome))
            adesso = int(time.time())
            c.salva_esito(self.imp, {"id": lavoro["id"], "tipo": "azione", "modulo": lavoro["modulo"], "azione": lavoro["azione"],
                                     "nome": f"{lavoro['modulo']}: {lavoro['azione']}", "utente": lavoro["utente"],
                                     "inizio": adesso, "fine": adesso, "codice": codice,
                                     "uscita": uscita if uscita is not None else
                                     f"== righe\n  una\n== In breve\n{'✔' if codice == 0 else 'ERRORE:'} {breve}"})
            fatti.append(f"{lavoro['modulo']}/{lavoro['azione']}")
        return fatti

    def installati(self, *moduli):
        scrivi_json(self.imp.p("installati.json"),
                    {mid: {"quando": 1795000000, "acceso": True, "servizi": impronte_dei_servizi(self.s.cartella_di[mid])}
                     for mid in moduli})

    def versioni_nuove(self, **voci):
        """{modulo: (versione, esito, perche)}: quello che "Controlla gli aggiornamenti" avrebbe trovato."""
        scrivi_json(self.imp.p(*aggiornamenti.FILE), {"moduli": {mid: {"ultima": v[0]} for mid, v in voci.items()}})
        for mid, (versione, esito, perche) in voci.items():
            aggiornamenti.scrivi_la_prova(self.imp, mid, versione, esito, perche, self.s.cartella_di[mid])


class GiroIntero(Banco):
    def test_il_giro_intero_un_passo_alla_volta(self):
        self.installati("ingresso", "identita")
        # 1. una persona preme: parte il backup, e il giro si rimette in coda dopo di lui
        codice, testo = self.premi()
        self.assertEqual(codice, 0, testo)
        self.assertIn("✔ Giro di aggiornamento avviato", testo)
        self.assertEqual(self.nomi_in_coda(), ["copie/copia", "sistema/aggiorna-tutto"])
        self.assertTrue(all(x["utente"] == tutto.UTENTE for x in self.in_coda()))
        self.assertEqual(leggi_json(self.stato)["fase"], "backup")
        # 2. il backup e' riuscito: tocca allo stack
        self.assertEqual(self.esegui(breve="Copia fatta: 54,7 MB"), ["copie/copia"])
        codice, testo = self.continua()
        self.assertEqual(codice, 0, testo)
        self.assertIn("✔ Backup fatto. Adesso aggiorno lo stack.", testo)
        self.assertEqual(self.nomi_in_coda(), ["sistema/aggiorna-stack", "sistema/aggiorna-tutto"])
        # 3. lo stack si e' aggiornato e la console, ripartita, rifa' da sola due installazioni: il giro le lascia passare
        self.esegui(breve="Stack aggiornato dalla versione aaaaaaa alla bbbbbbb.")
        for mid in ("ingresso", "identita"):
            c.metti_in_coda(self.imp, {"tipo": "azione", "id": os.urandom(8).hex(), "utente": c.UTENTE_DOPO_L_AGGIORNAMENTO,
                                       "modulo": mid, "azione": "sistema-installa"})
        codice, testo = self.continua()
        self.assertEqual(codice, 0, testo)
        self.assertIn("✔ Aspetto che finiscano 2 lavori in coda, poi continuo con l'aggiornamento dello stack.", testo)
        self.assertEqual(self.nomi_in_coda(), ["ingresso/sistema-installa", "identita/sistema-installa", "sistema/aggiorna-tutto"])
        self.assertEqual(leggi_json(self.stato)["fase"], "stack")
        self.esegui(breve="è installato e acceso.")
        codice, testo = self.continua()
        self.assertEqual(codice, 0, testo)
        self.assertIn("✔ Stack a posto. Adesso guardo le versioni nuove dei moduli.", testo)
        self.assertEqual(self.nomi_in_coda(), ["sistema/aggiornamenti", "sistema/aggiorna-tutto"])
        # 4. il controllo ha trovato due versioni nuove: una compatibile, una no
        self.esegui(breve="2 moduli hanno una versione nuova")
        self.versioni_nuove(ingresso=("9.9.9", "compatibile", "Caddy 9.9.9 legge il file dell'ingresso"),
                            identita=("2099.2.1", "non-compatibile", "si salta la 2099.1"))
        codice, testo = self.continua()
        self.assertEqual(codice, 0, testo)
        self.assertIn("✔ 1 modulo ha una versione nuova compatibile: Ingresso (Caddy) 9.9.9. Poi il collaudo.", testo)
        self.assertEqual(self.nomi_in_coda(), ["ingresso/sistema-aggiorna", "sistema/collaudo", "sistema/aggiorna-tutto"])
        self.assertEqual(leggi_json(self.stato)["fase"], "fine")
        # 5. il riepilogo: una riga per ogni cosa fatta, comprese le installazioni rifatte da sole
        self.esegui(breve="a posto")
        codice, testo = self.continua()
        self.assertEqual(codice, 0, testo)
        for riga in ("  ✔ Backup prima di cominciare: Copia fatta: 54,7 MB",
                     "  ✔ Aggiornamento dello stack: Stack aggiornato dalla versione aaaaaaa alla bbbbbbb.",
                     "  ✔ Controllo delle versioni nuove dei moduli: 2 moduli hanno una versione nuova",
                     "  ✔ Ingresso (Caddy) alla 9.9.9: a posto",
                     "  ✔ Collaudo del server: a posto",
                     "  ✔ ingresso: sistema-installa (rifatta da sola dopo l'aggiornamento dello stack): è installato e acceso.",
                     "  ! Login unico (Authentik): la 2099.2.1 non l'ho installata (si salta la 2099.1)"):
            self.assertIn(riga, testo)
        self.assertIn("\n== In breve\n! Giro di aggiornamento finito in un minuto, con una cosa da guardare (qui sopra).", testo)
        self.assertFalse(os.path.exists(self.stato))
        self.assertEqual(self.in_coda(), [])

    def test_niente_di_nuovo_finisce_con_tutto_a_posto(self):
        self.installati("ingresso")
        self.premi()
        self.esegui()
        self.continua()
        self.esegui(breve="Lo stack era gia' all'ultima versione (bbbbbbb).")
        self.continua()
        self.esegui()
        codice, testo = self.continua()
        self.assertIn("✔ Nessun modulo ha una versione nuova da installare. Poi il collaudo.", testo)
        self.assertEqual(self.nomi_in_coda(), ["sistema/collaudo", "sistema/aggiorna-tutto"])
        self.esegui()
        codice, testo = self.continua()
        self.assertEqual(codice, 0, testo)
        self.assertIn("\n== In breve\n✔ Tutto aggiornato e collaudato, in un minuto.", testo)

    def test_se_il_backup_non_riesce_non_si_aggiorna_niente(self):
        self.premi()
        self.esegui(codice=1, breve="la cartella dei backup non si scrive")
        codice, testo = self.continua()
        self.assertEqual(codice, 1)
        self.assertIn("ERRORE: il backup non è riuscito, quindi non ho aggiornato niente: la cartella dei backup non si scrive", testo)
        self.assertEqual(self.in_coda(), [])
        self.assertFalse(os.path.exists(self.stato))
        # e nemmeno se il suo risultato non si trova piu'
        self.premi()
        for nome in os.listdir(self.imp.p(*c.LAVORI)):
            os.unlink(self.imp.p(*c.LAVORI, nome))
        codice, testo = self.continua()
        self.assertEqual(codice, 1)
        self.assertIn("ERRORE: il backup non è riuscito, quindi non ho aggiornato niente.", testo)

    def test_lo_stack_che_avvisa_per_il_tak_server_si_preme_una_seconda_volta_sola(self):
        self.premi()
        self.esegui()
        self.continua()
        avviso = ("== In breve\n! Non ho ancora aggiornato: questa versione cambia l'installazione del TAK Server.\n"
                  "  Quando nessuno lo sta usando, premi di nuovo")
        self.esegui(codice=1, uscita=avviso)
        codice, testo = self.continua()
        self.assertEqual(codice, 0, testo)
        self.assertIn("rifà l'installazione del TAK Server: procedo, come detto nella conferma", testo)
        self.assertEqual(self.nomi_in_coda(), ["sistema/aggiorna-stack", "sistema/aggiorna-tutto"])
        stato = leggi_json(self.stato)
        self.assertEqual([p["nome"] for p in stato["passi"]], ["Backup prima di cominciare", "Aggiornamento dello stack"])
        self.assertEqual(len(stato["avvisi"]), 1)
        # se avvisa ancora non si insiste: lo stack non si e' aggiornato, e si va avanti con i moduli
        self.esegui(codice=1, uscita=avviso)
        codice, testo = self.continua()
        self.assertIn("! Lo stack non si è aggiornato (lo dice il riepilogo alla fine). Vado avanti con i moduli.", testo)
        self.assertEqual(self.nomi_in_coda(), ["sistema/aggiornamenti", "sistema/aggiorna-tutto"])

    def test_un_modulo_che_non_si_aggiorna_fa_finire_il_giro_con_un_errore(self):
        self.installati("ingresso")
        self.premi()
        self.esegui()
        self.continua()
        self.esegui()
        self.continua()
        self.esegui()
        self.versioni_nuove(ingresso=("9.9.9", "compatibile", "va"))
        self.continua()
        self.assertEqual(self.esegui(quanti=1, codice=1, breve="l'immagine non si scarica"), ["ingresso/sistema-aggiorna"])
        self.esegui(breve="12 prove passate su 12")
        codice, testo = self.continua()
        self.assertEqual(codice, 1)
        self.assertIn("  ✖ Ingresso (Caddy) alla 9.9.9: l'immagine non si scarica", testo)
        self.assertIn("  ✔ Collaudo del server: 12 prove passate su 12", testo)
        self.assertIn("ERRORE: il giro di aggiornamento è finito, ma 1 passo non è riuscito", testo)
        self.assertFalse(os.path.exists(self.stato))

    def test_mentre_un_giro_e_in_corso_il_pulsante_non_ne_fa_partire_un_altro(self):
        self.premi()
        codice, testo = self.premi("bruno")
        self.assertEqual(codice, 1)
        self.assertIn("! Un giro di aggiornamento è già in corso: sta facendo il backup.", testo)
        self.assertEqual(self.nomi_in_coda(), ["copie/copia", "sistema/aggiorna-tutto"])
        # un giro rimasto a meta' (la coda e' vuota: chi lavora si e' fermato) non blocca il pulsante per sempre
        for nome in os.listdir(self.imp.p(*c.LAVORI)):
            os.unlink(self.imp.p(*c.LAVORI, nome))
        codice, testo = self.premi("bruno")
        self.assertEqual(codice, 0, testo)
        self.assertEqual(self.nomi_in_coda(), ["copie/copia", "sistema/aggiorna-tutto"])

    def test_una_continuazione_senza_giro_non_fa_niente(self):
        codice, testo = self.continua()
        self.assertEqual((codice, self.in_coda()), (0, []), testo)
        self.assertIn("Nessun giro di aggiornamento da continuare", testo)


class SenzaBackup(Banco):
    con_i_backup = False

    def test_senza_i_backup_attivi_lo_dice_e_va_avanti(self):
        codice, testo = self.premi()
        self.assertEqual(codice, 0, testo)
        self.assertIn("! i backup non sono attivi: vado avanti senza una copia", testo)
        self.assertEqual(self.nomi_in_coda(), ["sistema/aggiorna-tutto"])
        self.esegui()
        codice, testo = self.continua()
        self.assertEqual(self.nomi_in_coda(), ["sistema/aggiorna-stack", "sistema/aggiorna-tutto"])
        self.assertNotIn("Backup fatto", testo)
        self.esegui()
        self.continua()
        self.esegui()
        self.continua()
        self.esegui()
        codice, testo = self.continua()
        self.assertEqual(codice, 0, testo)
        self.assertIn("  ! i backup non sono attivi: ho aggiornato senza una copia fatta prima", testo)
        self.assertIn("con una cosa da guardare", testo)


class LaScheda(unittest.TestCase):
    def test_il_pulsante_e_nella_pagina_sistema_con_la_sua_conferma(self):
        with open(os.path.join(RADICE, "moduli", "sistema", "modulo.json"), encoding="utf-8") as f:
            scheda = json.load(f)
        azione = scheda["azioni"][0]
        self.assertEqual((azione["id"], azione["nome"], azione["file"]), ("aggiorna-tutto", "Aggiorna tutto", "azioni/aggiorna-tutto.sh"))
        self.assertIn("i telefoni si scollegano", azione["conferma"])
        self.assertTrue(os.access(os.path.join(RADICE, "moduli", "sistema", azione["file"]), os.X_OK))
        # chi continua il giro e' un utente che la console accetta, e i suoi passi sono richieste che la pagina manderebbe
        self.assertTrue(c.RE_UTENTE.match(tutto.UTENTE))
        for modulo, pulsante in (("sistema", "aggiorna-tutto"), ("copie", "copia"), ("sistema", "aggiorna-stack"),
                                 ("sistema", "aggiornamenti"), ("sistema", "collaudo"), ("ingresso", "sistema-aggiorna")):
            self.assertTrue(c.lavoro_valido({"tipo": "azione", "id": "ab" * 8, "utente": tutto.UTENTE, "modulo": modulo,
                                             "azione": pulsante}), (modulo, pulsante))
        self.assertTrue(controlla.RE_ID.match("aggiorna-tutto"))


if __name__ == "__main__":
    unittest.main()
