"""strumenti/aggiorna_tutto.py: il pulsante "Aggiorna tutto" (4/12/2026).

Richiesta: "tutto il sistema degli aggiornamenti e' un po' macchinoso". Un pulsante solo mette in coda, uno alla volta, i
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
        self.assertIn("✔ Aggiornamento completo avviato", testo)
        self.assertEqual(self.nomi_in_coda(), ["copie/copia", "sistema/aggiorna-tutto"])
        self.assertTrue(all(x["utente"] == tutto.UTENTE for x in self.in_coda()))
        self.assertEqual(leggi_json(self.stato)["fase"], "backup")
        # 2. il backup e' riuscito: tocca allo stack
        self.assertEqual(self.esegui(breve="Copia fatta: 54,7 MB"), ["copie/copia"])
        codice, testo = self.continua()
        self.assertEqual(codice, 0, testo)
        self.assertIn("✔ Backup eseguito. Ora l'aggiornamento dello stack.", testo)
        self.assertEqual(self.nomi_in_coda(), ["sistema/aggiorna-stack", "sistema/aggiorna-tutto"])
        # 3. lo stack si e' aggiornato e la console, ripartita, rifa' da sola due installazioni: il giro le lascia passare
        self.esegui(breve="Stack aggiornato dalla versione aaaaaaa alla bbbbbbb.")
        for mid in ("ingresso", "identita"):
            c.metti_in_coda(self.imp, {"tipo": "azione", "id": os.urandom(8).hex(), "utente": c.UTENTE_DOPO_L_AGGIORNAMENTO,
                                       "modulo": mid, "azione": "sistema-installa"})
        codice, testo = self.continua()
        self.assertEqual(codice, 0, testo)
        self.assertIn("✔ Attesa del termine di 2 operazioni in coda, poi si prosegue con l'aggiornamento dello stack.", testo)
        self.assertEqual(self.nomi_in_coda(), ["ingresso/sistema-installa", "identita/sistema-installa", "sistema/aggiorna-tutto"])
        self.assertEqual(leggi_json(self.stato)["fase"], "stack")
        self.esegui(breve="è installato e acceso.")
        codice, testo = self.continua()
        self.assertEqual(codice, 0, testo)
        self.assertIn("✔ Stack aggiornato. Ora il controllo delle nuove versioni dei moduli.", testo)
        self.assertEqual(self.nomi_in_coda(), ["sistema/aggiornamenti", "sistema/aggiorna-tutto"])
        # 4. il controllo ha trovato due versioni nuove: una compatibile, una no
        self.esegui(breve="2 moduli hanno una versione nuova")
        self.versioni_nuove(ingresso=("9.9.9", "compatibile", "Caddy 9.9.9 legge il file dell'ingresso"),
                            identita=("2099.2.1", "non-compatibile", "si salta la 2099.1"))
        codice, testo = self.continua()
        self.assertEqual(codice, 0, testo)
        self.assertIn("✔ 1 modulo ha una nuova versione compatibile: Ingresso (Caddy) 9.9.9. Poi il collaudo.", testo)
        self.assertEqual(self.nomi_in_coda(), ["ingresso/sistema-aggiorna", "sistema/collaudo", "sistema/aggiorna-tutto"])
        self.assertEqual(leggi_json(self.stato)["fase"], "fine")
        # 5. il riepilogo: una riga per ogni cosa fatta, comprese le installazioni rifatte da sole
        self.esegui(breve="a posto")
        codice, testo = self.continua()
        self.assertEqual(codice, 0, testo)
        for riga in ("  ✔ Backup preliminare: Copia fatta: 54,7 MB",
                     "  ✔ Aggiornamento dello stack: Stack aggiornato dalla versione aaaaaaa alla bbbbbbb.",
                     "  ✔ Controllo delle versioni nuove dei moduli: 2 moduli hanno una versione nuova",
                     "  ✔ Ingresso (Caddy) alla 9.9.9: a posto",
                     "  ✔ Collaudo del server: a posto",
                     "  ✔ ingresso: sistema-installa (ripetuta automaticamente dopo l'aggiornamento dello stack): è installato e acceso.",
                     "  ! Login unico (Authentik): la 2099.2.1 non è stata installata (si salta la 2099.1)"):
            self.assertIn(riga, testo)
        self.assertIn("\n== In breve\n! Aggiornamento completo terminato in un minuto, con un'anomalia da verificare (nell'elenco).", testo)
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
        self.assertIn("ERRORE: backup preliminare non riuscito, nessun aggiornamento eseguito (la cartella dei backup non si scrive).", testo)
        self.assertEqual(self.in_coda(), [])
        self.assertFalse(os.path.exists(self.stato))
        # e nemmeno se il suo risultato non si trova piu'
        self.premi()
        for nome in os.listdir(self.imp.p(*c.LAVORI)):
            os.unlink(self.imp.p(*c.LAVORI, nome))
        codice, testo = self.continua()
        self.assertEqual(codice, 1)
        self.assertIn("ERRORE: backup preliminare non riuscito, nessun aggiornamento eseguito.", testo)

    def test_lo_stack_che_avvisa_per_il_tak_server_si_preme_una_seconda_volta_sola(self):
        self.premi()
        self.esegui()
        self.continua()
        avviso = ("== In breve\n! Non ho ancora aggiornato: questa versione cambia l'installazione del TAK Server.\n"
                  "  Quando nessuno lo sta usando, premi di nuovo")
        self.esegui(codice=1, uscita=avviso)
        codice, testo = self.continua()
        self.assertEqual(codice, 0, testo)
        self.assertIn("ripete l'installazione del TAK Server: si procede, come indicato nella conferma", testo)
        self.assertEqual(self.nomi_in_coda(), ["sistema/aggiorna-stack", "sistema/aggiorna-tutto"])
        stato = leggi_json(self.stato)
        self.assertEqual([p["nome"] for p in stato["passi"]], ["Backup preliminare", "Aggiornamento dello stack"])
        self.assertEqual(len(stato["avvisi"]), 1)
        # se avvisa ancora non si insiste: lo stack non si e' aggiornato, e si va avanti con i moduli
        self.esegui(codice=1, uscita=avviso)
        codice, testo = self.continua()
        self.assertIn("! Lo stack non si è aggiornato (il resoconto finale indica il motivo). Si prosegue con i moduli.", testo)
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
        self.assertIn("ERRORE: l'aggiornamento completo è terminato, ma 1 passo non è riuscito", testo)
        self.assertFalse(os.path.exists(self.stato))

    def test_mentre_un_giro_e_in_corso_il_pulsante_non_ne_fa_partire_un_altro(self):
        self.premi()
        codice, testo = self.premi("bruno")
        self.assertEqual(codice, 1)
        self.assertIn("! Un aggiornamento completo è già in corso: fase attuale: il backup.", testo)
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
        self.assertIn("Nessun aggiornamento completo da proseguire", testo)


class UnaVoceSola(Banco):
    """(4/12/2026) Tra le ultime operazioni il giro lasciava cinque o sei voci "Aggiorna tutto" uguali."""

    def test_i_passaggi_del_giro_non_stanno_tra_le_ultime_operazioni_il_riepilogo_si(self):
        self.installati("ingresso")
        for scritto in ("== In breve\n✔ Backup fatto. Adesso aggiorno lo stack.",                     # un passaggio
                        "== Che cosa è stato fatto\n  ✔ Backup\n\n== In breve\n✔ Tutto aggiornato e collaudato, in un minuto."):
            c.salva_esito(self.imp, {"id": os.urandom(8).hex(), "tipo": "azione", "modulo": "sistema", "azione": "aggiorna-tutto",
                                     "nome": "Sistema: Aggiorna tutto", "utente": tutto.UTENTE, "inizio": 1, "fine": int(time.time()),
                                     "codice": 0, "uscita": scritto})
            time.sleep(0.01)
        # un passaggio andato male si vede; e anche l'avvio, che ha premuto una persona
        c.salva_esito(self.imp, {"id": os.urandom(8).hex(), "tipo": "azione", "modulo": "sistema", "azione": "aggiorna-tutto",
                                 "nome": "Sistema: Aggiorna tutto", "utente": tutto.UTENTE, "inizio": 1, "fine": 2, "codice": 1,
                                 "uscita": "== In breve\nERRORE: il backup non è riuscito"})
        c.salva_esito(self.imp, {"id": os.urandom(8).hex(), "tipo": "azione", "modulo": "sistema", "azione": "aggiorna-tutto",
                                 "nome": "Sistema: Aggiorna tutto", "utente": "anna", "inizio": 1, "fine": 2, "codice": 0,
                                 "uscita": "== In breve\n✔ Giro di aggiornamento avviato"})
        visti = c.elenco_esiti(self.imp)
        self.assertEqual(sorted((e["utente"], e["codice"]) for e in visti), [("anna", 0), (tutto.UTENTE, 0), (tutto.UTENTE, 1)])
        self.assertTrue(all("uscita" not in e for e in visti))
        # il programma del giro li legge tutti lo stesso: gli servono
        self.assertEqual(len(tutto.esiti(self.imp)), 4)
        self.assertTrue(c.passaggio_del_giro({"utente": tutto.UTENTE, "azione": "aggiorna-tutto", "codice": 0, "uscita": "x"}))
        self.assertFalse(c.passaggio_del_giro({"utente": tutto.UTENTE, "azione": "copia", "codice": 0, "uscita": "x"}))

    def test_il_riepilogo_della_pagina_sa_a_che_punto_e_il_giro(self):
        self.assertIsNone(c.giro_in_corso(self.imp))
        self.premi()
        self.assertEqual(c.giro_in_corso(self.imp)["sta_facendo"], "il backup")
        self.esegui()
        self.continua()
        giro = c.giro_in_corso(self.imp)
        self.assertEqual((giro["fase"], giro["sta_facendo"]), ("stack", "l'aggiornamento dello stack"))
        self.assertEqual(c.genera_stato(self.imp)["giro"]["fase"], "stack")
        # un giro rimasto a meta' da ieri non resta scritto nel Riepilogo per sempre
        fermo = leggi_json(self.stato)
        scrivi_json(self.stato, dict(fermo, inizio=int(time.time()) - 7 * 3600))
        self.assertIsNone(c.giro_in_corso(self.imp))
        for rotto in ({"fase": "boh", "inizio": int(time.time())}, {"fase": "stack", "inizio": "ieri"}, [1]):
            scrivi_json(self.stato, rotto)
            self.assertIsNone(c.giro_in_corso(self.imp))
        with open(os.path.join(RADICE, "console", "pagina.html"), encoding="utf-8") as f:
            pagina = f.read()
        self.assertIn('if(stato.giro&&!sezioneGiro())cose.push({tipo:"neutro",titolo:"Aggiornamento in corso",', pagina)
        self.assertIn('u==="takit-aggiorna-tutto"?"l\'aggiornamento completo":u', pagina)
        self.assertEqual((tutto.UTENTE, tutto.FILE), (c.UTENTE_AGGIORNA_TUTTO, c.GIRO_DI_AGGIORNAMENTO))


class Rifiniture(unittest.TestCase):
    def test_le_righe_di_avanzamento_di_docker_si_riconoscono_e_il_resto_no(self):
        import motore
        for riga in (" Container takit-portale-db-1  Running", " Container takit-portale-web-1  Recreate",
                     " Container takit-portale-web-1  Recreated\n", " Container takit-portale-db-1  Waiting",
                     " Container takit-portale-db-1  Healthy", " Container takit-portale-lavoratore-1  Starting",
                     " Container takit-portale-lavoratore-1  Started", " Network takit_default  Created",
                     " Volume takit_nucleo-tak-db  Created", "Container x Stopped", " Container x  Removed"):
            self.assertTrue(motore.RE_AVANZAMENTO_DI_DOCKER.match(riga), riga)
        for riga in ("Error response from daemon: pull access denied", ' WARN[0000] The "X" variable is not set.',
                     " identita-server Pulling", "  ✔ il portale risponde", "ERRORE: non riesco a lanciare Docker",
                     " Container takit-x-1  Error", "dependency failed to start: container takit-db-1 is unhealthy"):
            self.assertFalse(motore.RE_AVANZAMENTO_DI_DOCKER.match(riga), riga)

    def test_il_pulsante_delle_schede_non_elenca_le_note_per_chi_sviluppa(self):
        import subprocess
        base = [sys.executable, os.path.join(RADICE, "strumenti", "controlla.py"), "--radice", RADICE]
        per_chi_sviluppa = subprocess.run(base, capture_output=True, text=True)
        per_chi_amministra = subprocess.run(base + ["--senza-note"], capture_output=True, text=True)
        self.assertEqual((per_chi_sviluppa.returncode, per_chi_amministra.returncode), (0, 0))
        self.assertIn("Da guardare (", per_chi_sviluppa.stdout)
        self.assertNotIn("Da guardare", per_chi_amministra.stdout)
        self.assertNotIn("  ! ", per_chi_amministra.stdout)
        self.assertRegex(per_chi_amministra.stdout, r"\((\d+ note|una nota) per chi sviluppa i moduli: non riguardano questo server\)")
        self.assertIn("Schede a posto:", per_chi_amministra.stdout)
        with open(os.path.join(RADICE, "moduli", "sistema", "azioni", "controlla.sh"), encoding="utf-8") as f:
            self.assertIn("controlla.py\" --senza-note ", f.read())


class LeTappe(Banco):
    """(12/12/2026) Richiesta: "procedi con l'aggiornamento a tappe". La console legge a ogni richiesta a che tappa e'
    il giro: i passi gia' in coda dal file del giro, com'e' andato ognuno dai risultati, chi lavora adesso dal lavoro
    in corso, e quello che viene dopo dalla fase."""

    def tappe(self, corso=None, pulsanti=None):
        giro = c.giro_dal_vivo(self.imp, sorted(os.listdir(self.imp.p(*c.LAVORI))), corso, pulsanti)
        return [(x["nome"], x["stato"]) for x in giro["tappe"]] if giro else None

    def test_senza_un_giro_non_ci_sono_tappe(self):
        self.assertIsNone(self.tappe())
        self.assertIsNone(c.Servizio(self.imp).stato("anna")["giro"])

    def test_le_tappe_seguono_il_giro_un_passo_alla_volta(self):
        self.installati("ingresso")
        self.premi()
        dopo = [("Aggiornamento dello stack", "da_fare"), ("Controllo delle versioni nuove dei moduli", "da_fare"),
                ("Moduli con una nuova versione", "da_fare"), ("Collaudo del server", "da_fare"), ("Riepilogo", "da_fare")]
        # il backup e' in coda, poi e' quello che sta lavorando
        self.assertEqual(self.tappe(), [("Backup preliminare", "in_coda")] + dopo)
        backup = leggi_json(self.stato)["passi"][0]["id"]
        self.assertEqual(self.tappe({"id": backup, "nome": "Backup: Esegui un backup ora", "utente": tutto.UTENTE})[0],
                         ("Backup preliminare", "in_corso"))
        # fatto: con quello che ha detto in breve; lo stack e' il prossimo
        self.esegui(breve="Copia fatta: 54,7 MB")
        self.continua()
        giro = c.giro_dal_vivo(self.imp, sorted(os.listdir(self.imp.p(*c.LAVORI))), None)
        self.assertEqual(giro["tappe"][0], {"nome": "Backup preliminare", "stato": "fatta", "detto": "Copia fatta: 54,7 MB"})
        self.assertEqual((giro["fase"], giro["sta_facendo"]), ("stack", "l'aggiornamento dello stack"))
        self.assertEqual(self.tappe()[1:], [("Aggiornamento dello stack", "in_coda")] + dopo[1:])
        # lo stack e' aggiornato e la console rifa' da sola un'installazione: si vede sotto lo stack, mentre lavora e dopo
        self.esegui(breve="Stack aggiornato.")
        rifatta = os.urandom(8).hex()
        c.metti_in_coda(self.imp, {"tipo": "azione", "id": rifatta, "utente": c.UTENTE_DOPO_L_AGGIORNAMENTO,
                                   "modulo": "ingresso", "azione": "sistema-installa"})
        self.continua()
        corso = {"id": rifatta, "nome": "Ingresso (Caddy): Installa", "utente": c.UTENTE_DOPO_L_AGGIORNAMENTO}
        self.assertEqual(self.tappe(corso)[1:3], [("Aggiornamento dello stack", "fatta"),
                                                  ("Ingresso (Caddy): Installa (ripetuta automaticamente dopo l'aggiornamento dello stack)", "in_corso")])
        self.esegui(breve="è installato e acceso.")
        self.assertEqual(self.tappe()[1:3], [("Aggiornamento dello stack", "fatta"),
                                             ("ingresso: sistema-installa (ripetuta automaticamente dopo l'aggiornamento dello stack)", "fatta")])
        # il controllo, poi i moduli che ha trovato e il collaudo: adesso si sa quali
        self.continua()
        self.assertEqual(self.tappe()[3:], [("Controllo delle versioni nuove dei moduli", "in_coda"), ("Moduli con una nuova versione", "da_fare"),
                                            ("Collaudo del server", "da_fare"), ("Riepilogo", "da_fare")])
        self.esegui(breve="1 modulo ha una versione nuova")
        self.versioni_nuove(ingresso=("9.9.9", "compatibile", "Caddy 9.9.9 legge il file dell'ingresso"))
        self.continua()
        self.assertEqual(self.tappe()[3:], [("Controllo delle versioni nuove dei moduli", "fatta"), ("Ingresso (Caddy) alla 9.9.9", "in_coda"),
                                            ("Collaudo del server", "in_coda"), ("Riepilogo", "da_fare")])
        # un passo non riuscito si vede, con il suo perche'
        self.esegui(quanti=1, codice=1, breve="la versione nuova non parte")
        giro = c.giro_dal_vivo(self.imp, sorted(os.listdir(self.imp.p(*c.LAVORI))), None)
        self.assertEqual(giro["tappe"][4], {"nome": "Ingresso (Caddy) alla 9.9.9", "stato": "male", "detto": "la versione nuova non parte"})
        # la pagina le riceve con lo stato, lette in quel momento
        self.assertEqual(c.Servizio(self.imp).stato("anna")["giro"]["tappe"], giro["tappe"])
        # finito il giro, niente piu' tappe
        self.esegui()
        self.continua()
        self.assertIsNone(self.tappe())

    def test_una_tappa_senza_pulsante_su_questo_server_non_si_promette(self):
        self.premi()
        nomi = [n for n, _ in self.tappe(pulsanti={"aggiorna-stack", "aggiorna-tutto"})]
        self.assertEqual(nomi, ["Backup preliminare", "Aggiornamento dello stack", "Moduli con una nuova versione", "Riepilogo"])

    def test_un_risultato_che_non_c_e_piu_non_resta_in_attesa_per_sempre(self):
        self.premi()
        self.esegui()
        self.continua()
        self.esegui()
        # il risultato del backup e' sparito (la console ne tiene quaranta): lo stack dopo di lui pero' c'e'
        backup = leggi_json(self.stato)["passi"][0]["id"]
        for n in os.listdir(self.imp.p(*c.ESITI)):
            if n.endswith(f"-{backup}.json"):
                os.unlink(self.imp.p(*c.ESITI, n))
        self.assertEqual(self.tappe()[:2], [("Backup preliminare", "persa"), ("Aggiornamento dello stack", "fatta")])

    def test_un_file_del_giro_scritto_male_non_rompe_la_pagina(self):
        self.premi()
        giro = leggi_json(self.stato)
        scrivi_json(self.stato, dict(giro, passi=[{"nome": "x" * 500, "id": "../../etc/passwd"}, "boh", {"nome": 3, "id": "0" * 16},
                                                  {"nome": "<b>Backup</b>", "id": "ab" * 8}]))
        tappe = c.giro_dal_vivo(self.imp, [], None)["tappe"]
        self.assertEqual((tappe[0]["nome"], tappe[0]["stato"]), ("Backup preliminare", "saltata"))
        self.assertEqual(tappe[1], {"nome": "<b>Backup</b>", "stato": "in_coda", "detto": ""})    # la pagina lo scrive come testo
        scrivi_json(self.stato, dict(giro, passi="tanti"))
        self.assertEqual(c.giro_dal_vivo(self.imp, [], None)["tappe"][0]["stato"], "saltata")

    def test_la_pagina_disegna_il_percorso_mentre_va_e_alla_fine(self):
        with open(os.path.join(RADICE, "console", "pagina.html"), encoding="utf-8") as f:
            pagina = f.read()
        # nel Riepilogo, prima di tutto il resto, e nella pagina Sistema, sopra i pulsanti
        self.assertIn("const giro=sezioneGiro()||sezioneGiroFinito();if(giro)p.append(giro);", pagina)
        self.assertIn('if(m.id==="sistema"){const giro=sezioneGiro();if(giro)p.append(giro);}', pagina)
        # ogni stato che la console manda ha la sua parola: il colore non e' l'unico segno
        parole = pagina[pagina.index("const COME_VA_LA_TAPPA={"):pagina.index("};", pagina.index("const COME_VA_LA_TAPPA={"))]
        for stato in ("fatta", "male", "in_corso", "in_coda", "da_fare", "saltata", "persa", "guardare"):
            self.assertIn(stato + ':"', parole)
        # nomi e testi finiscono nella pagina come testo (el), mai come pezzi di pagina
        disegno = pagina[pagina.index("function percorso(tappe){"):pagina.index("function sezioneGiro(){")]
        self.assertNotIn("innerHTML", disegno)
        self.assertIn('if(stato==="in_corso")li.setAttribute("aria-current","step");', disegno)
        # il riepilogo alla fine ha la stessa forma, in vista e non tra i dettagli
        self.assertIn('const eIlPercorso=(e,s)=>e.azione==="aggiorna-tutto"&&/^che cosa è stato fatto$/i.test(s.titolo);', pagina)
        self.assertIn("const altre=sez.filter(s=>!eBreve(s)&&!(tappe.length&&s===fatto));", pagina)
        # chi ha chiesto meno movimento non vede girare l'anello
        self.assertIn("@media (prefers-reduced-motion:reduce){.percorso li.in_corso .punto{animation:none;", pagina)


class DaSoloNelPercorso(Banco):
    """(12/12/2026) Nel percorso, sotto lo stack, quello che lo stack fa da solo dopo l'aggiornamento: le installazioni
    rifatte e gli indirizzi riletti. Non il suo controllo degli aggiornamenti: il giro lo rifa' subito dopo."""

    def test_installazioni_e_indirizzi_si_vedono_il_controllo_no(self):
        self.premi()
        self.esegui(breve="Copia fatta")
        self.continua()
        self.esegui(breve="Stack aggiornato.")
        rilegge, controlla = os.urandom(8).hex(), os.urandom(8).hex()
        for ident, azione in ((rilegge, "rileggi-indirizzi"), (controlla, "aggiornamenti")):
            c.metti_in_coda(self.imp, {"tipo": "azione", "id": ident, "utente": c.UTENTE_DOPO_L_AGGIORNAMENTO,
                                       "modulo": "sistema", "azione": azione})
        self.continua()

        def tappe(corso=None):
            giro = c.giro_dal_vivo(self.imp, sorted(os.listdir(self.imp.p(*c.LAVORI))), corso)
            return [(x["nome"], x["stato"]) for x in giro["tappe"]]
        dopo = c.UTENTE_DOPO_L_AGGIORNAMENTO
        corso = {"id": rilegge, "nome": "Sistema: Aggiorna gli indirizzi dei moduli", "utente": dopo, "azione": "rileggi-indirizzi"}
        self.assertIn(("Sistema: Aggiorna gli indirizzi dei moduli (automaticamente, dopo l'aggiornamento dello stack)", "in_corso"),
                      tappe(corso))
        corso = {"id": controlla, "nome": "Sistema: Controlla gli aggiornamenti", "utente": dopo, "azione": "aggiornamenti"}
        self.assertFalse([n for n, _ in tappe(corso) if "Controlla gli aggiornamenti" in n])
        self.esegui(breve="Indirizzi riletti.")
        nomi = [n for n, _ in tappe()]
        self.assertIn("sistema: rileggi-indirizzi (automaticamente, dopo l'aggiornamento dello stack)", nomi)
        self.assertFalse([n for n in nomi if "aggiornamenti (" in n])
        # e nel riepilogo alla fine del giro, con la riga che la pagina sa dividere
        self.continua()
        self.esegui()
        self.continua()
        self.esegui()
        codice, testo = self.continua()
        self.assertIn("  ✔ sistema: rileggi-indirizzi (automaticamente, dopo l'aggiornamento dello stack): Indirizzi riletti.", testo)
        self.assertNotIn("aggiornamenti (da solo", testo)


class IlGiroFinito(Banco):
    """(12/12/2026) Finito il giro, il suo riepilogo resta in cima al Riepilogo: la console lo da' alla pagina."""

    def salva(self, codice, testo, utente=tutto.UTENTE):
        """Quello che fa la console quando il programma del giro finisce: ne salva il risultato."""
        adesso = int(time.time())
        c.salva_esito(self.imp, {"id": os.urandom(8).hex(), "tipo": "azione", "modulo": "sistema", "azione": "aggiorna-tutto",
                                 "nome": "Sistema: Aggiorna tutto", "utente": utente, "inizio": adesso, "fine": adesso,
                                 "codice": codice, "uscita": testo})

    def giro_intero(self, breve="a posto"):
        self.installati("ingresso")
        self.salva(*self.premi(), utente="anna")
        for _ in range(3):
            self.esegui(breve=breve)
            self.salva(*self.continua())
        self.esegui(breve=breve)
        codice, testo = self.continua()
        self.salva(codice, testo)
        return codice, testo

    def test_dopo_il_giro_la_pagina_ha_il_riepilogo_con_le_tappe(self):
        self.assertIsNone(c.giro_finito(self.imp))
        codice, testo = self.giro_intero()
        self.assertEqual(codice, 0, testo)
        f = c.giro_finito(self.imp)
        self.assertEqual(f["tipo"], "ok")
        self.assertTrue(f["breve"].startswith("Tutto aggiornato e collaudato, in "), f["breve"])
        self.assertEqual([(x["nome"], x["stato"]) for x in f["tappe"]],
                         [("Backup preliminare", "fatta"), ("Aggiornamento dello stack", "fatta"),
                          ("Controllo delle versioni nuove dei moduli", "fatta"), ("Collaudo del server", "fatta")])
        self.assertEqual(f["tappe"][0]["detto"], "A posto")
        self.assertRegex(f["id"], r"^[0-9a-f]{16}$")
        self.assertEqual(c.genera_stato(self.imp)["giro_finito"], f)
        # "un giro e' gia' in corso" non e' un giro nuovo; una persona che ne fa partire un altro si'
        self.salva(1, "== In breve\n! Un giro di aggiornamento è già in corso", utente="anna")
        self.assertEqual(c.giro_finito(self.imp), f)
        self.salva(*self.premi(), utente="anna")
        self.assertIsNone(c.giro_finito(self.imp))

    def test_un_giro_finito_male_lo_dice(self):
        self.installati("ingresso")
        self.salva(*self.premi(), utente="anna")
        self.esegui(codice=1, breve="il disco delle copie e' pieno")
        codice, testo = self.continua()
        self.assertEqual(codice, 1, testo)
        self.salva(codice, testo)
        f = c.giro_finito(self.imp)
        self.assertEqual((f["tipo"], f["tappe"]), ("errore", []))
        self.assertTrue(f["breve"].startswith("Backup preliminare non riuscito, nessun aggiornamento eseguito"), f["breve"])

    def test_un_giro_a_meta_o_vecchio_non_e_finito(self):
        self.installati("ingresso")
        self.salva(*self.premi(), utente="anna")
        self.esegui()
        self.salva(*self.continua())                       # un passaggio del giro: e' a meta'
        self.assertIsNone(c.giro_finito(self.imp))
        for n in os.listdir(self.imp.p(*c.ESITI)):
            os.remove(self.imp.p(*c.ESITI, n))
        self.giro_intero()
        for n in os.listdir(self.imp.p(*c.ESITI)):
            e = leggi_json(self.imp.p(*c.ESITI, n))
            scrivi_json(self.imp.p(*c.ESITI, n), dict(e, fine=int(time.time()) - 8 * 86400))
        self.assertIsNone(c.giro_finito(self.imp))         # piu' di una settimana fa

    def test_le_righe_del_riepilogo_si_dividono_anche_con_i_due_punti_nel_nome(self):
        uscita = ("== Che cosa è stato fatto\n  ✔ Backup preliminare: Backup fatto: 54,8 MB\n"
                  "  ✔ Ingresso (Caddy): Aggiorna l'installazione (rifatta da sola dopo l'aggiornamento dello stack): è acceso.\n"
                  "  ✖ Collaudo del server\n  ! i backup non sono attivi\n\n== In breve\n! Giro di aggiornamento finito in 6 minuti, "
                  "con una cosa da guardare (nell'elenco).\n")
        tappe, breve, tipo = c.riepilogo_del_giro(uscita)
        self.assertEqual(tappe, [
            {"nome": "Backup preliminare", "stato": "fatta", "detto": "Backup fatto: 54,8 MB"},
            {"nome": "Ingresso (Caddy): Aggiorna l'installazione (rifatta da sola dopo l'aggiornamento dello stack)",
             "stato": "fatta", "detto": "È acceso."},
            {"nome": "Collaudo del server", "stato": "male", "detto": ""},
            {"nome": "", "stato": "guardare", "detto": "I backup non sono attivi"}])
        self.assertEqual((breve, tipo), ("Giro di aggiornamento finito in 6 minuti, con una cosa da guardare (nell'elenco).", "avviso"))
        # la pagina divide le righe allo stesso modo, quando le legge dalla storia
        with open(os.path.join(RADICE, "console", "pagina.html"), encoding="utf-8") as f:
            pagina = f.read()
        self.assertIn("const DOPO_L_AGGIORNAMENTO=\" dopo l'aggiornamento dello stack)\";", pagina)
        self.assertEqual(c.DOPO_L_AGGIORNAMENTO, " dopo l'aggiornamento dello stack)")

    def test_la_pagina_lo_mette_in_cima_finche_non_lo_si_toglie(self):
        with open(os.path.join(RADICE, "console", "pagina.html"), encoding="utf-8") as f:
            pagina = f.read()
        self.assertIn("const giro=sezioneGiro()||sezioneGiroFinito();if(giro)p.append(giro);", pagina)
        f = pagina[pagina.index("function sezioneGiroFinito(){"):pagina.index("}", pagina.index("z.append(b);return z;"))]
        self.assertIn('const f=stato.giro_finito;if(!f||stato.giro)return null;', f)
        self.assertIn('try{if(localStorage.getItem("takit-giro-visto")===f.id)return null;}catch(e){}', f)
        self.assertIn('localStorage.setItem("takit-giro-visto",f.id)', f)
        self.assertNotIn("innerHTML", f)
        # durante il giro il riquadro del lavoro e' una riga: le tappe dicono il resto
        lavoro = pagina[pagina.index("function disegnaLavoro(){"):pagina.index("function schedaDi(e)")]
        self.assertIn('if(stato.giro&&Array.isArray(stato.giro.tappe)&&stato.giro.tappe.length){k.classList.add("breve");', lavoro)
        self.assertIn('if(scheda==="stato"||scheda==="sistema"){c.replaceChildren();return;}', lavoro)


class LeTappeSenzaBackup(Banco):
    con_i_backup = False

    def test_senza_i_backup_la_prima_tappa_e_saltata_e_dice_perche(self):
        self.premi()
        primo = c.giro_dal_vivo(self.imp, sorted(os.listdir(self.imp.p(*c.LAVORI))), None)["tappe"][0]
        self.assertEqual((primo["nome"], primo["stato"]), ("Backup preliminare", "saltata"))
        self.assertIn("I backup non sono attivi", primo["detto"])


class SenzaBackup(Banco):
    con_i_backup = False

    def test_senza_i_backup_attivi_lo_dice_e_va_avanti(self):
        codice, testo = self.premi()
        self.assertEqual(codice, 0, testo)
        self.assertIn("! i backup non sono attivi: si procede senza backup", testo)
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
        self.assertIn("  ! i backup non sono attivi: aggiornamento eseguito senza backup preliminare", testo)
        self.assertIn("con un'anomalia da verificare", testo)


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
