"""L'archivio dei backup fuori dal server: impostarlo dalla console (provandolo prima), mandarci le copie e tenerne
le ultime, riscaricarle nella verifica, e la chiave dei backup da conservare altrove.

Il client dell'archivio (strumenti/archivio_s3.py) qui parla davvero, in HTTP, con un archivio S3 finto: firma,
invio, ricontrollo, elenco, scaricamento e cancellazione passano tutti dal codice vero."""
import hashlib
import http.server
import json
import os
import stat
import sys
import threading
import unittest
import urllib.parse
from unittest import mock
from xml.sax.saxutils import escape

QUI = os.path.dirname(os.path.abspath(__file__))
RADICE = os.path.dirname(QUI)
sys.path.insert(0, os.path.join(RADICE, "strumenti"))
sys.path.insert(0, os.path.join(RADICE, "console"))
sys.path.insert(0, QUI)

import archivio_s3  # noqa: E402
import copie  # noqa: E402
import impianto as lib  # noqa: E402
import takit_console as c  # noqa: E402
from prova_salute_copie import CHIAVE, Banco, modulo3  # noqa: E402

VERO = archivio_s3.Archivio
ID, SEGRETO, CONTENITORE = "CHIAVE-ID-PROVA", "segreto-di-prova/123+abc", "takit-lab-backup"
RIGHE = ["https://conto.r2.cloudflarestorage.com", CONTENITORE, ID, SEGRETO]


class ArchivioFinto(http.server.ThreadingHTTPServer):
    """Un archivio S3 con un solo contenitore. "rifiuta": i metodi a cui rispondere AccessDenied."""

    def __init__(self):
        self.oggetti, self.richieste, self.rifiuta = {}, [], set()
        super().__init__(("127.0.0.1", 0), Gestore)


class Gestore(http.server.BaseHTTPRequestHandler):
    def log_message(self, *argomenti):
        pass

    def _rispondi(self, codice, corpo=b"", intestazioni=None):
        self.send_response(codice)
        intestazioni = dict(intestazioni or {})
        intestazioni.setdefault("Content-Length", str(len(corpo)))      # a HEAD si dice la lunghezza dell'oggetto, senza mandarlo
        for k, v in intestazioni.items():
            self.send_header(k, v)
        self.end_headers()
        if self.command != "HEAD":
            self.wfile.write(corpo)

    def _errore(self, codice, nome):
        self._rispondi(codice, f"<Error><Code>{nome}</Code><Message>{nome}</Message></Error>".encode())

    def _entra(self):
        u = urllib.parse.urlsplit(self.path)
        pezzi = urllib.parse.unquote(u.path).lstrip("/").split("/", 1)
        self.server.richieste.append((self.command, pezzi[1] if len(pezzi) > 1 else ""))
        if self.command == "PUT":
            self.corpo = self.rfile.read(int(self.headers.get("Content-Length") or 0))
        if f"Credential={self.server_id()}/" not in (self.headers.get("Authorization") or ""):
            self._errore(403, "InvalidAccessKeyId")
            return None
        if pezzi[0] != CONTENITORE:
            self._errore(404, "NoSuchBucket")
            return None
        if self.command in self.server.rifiuta:
            self._errore(403, "AccessDenied")
            return None
        return pezzi[1] if len(pezzi) > 1 else "", urllib.parse.parse_qs(u.query)

    def server_id(self):
        return getattr(self.server, "chiave_id", ID)

    def do_PUT(self):  # noqa: N802
        dove = self._entra()
        if dove is not None:
            self.server.oggetti[dove[0]] = self.corpo
            self._rispondi(200, b"", {"ETag": '"' + hashlib.md5(self.corpo).hexdigest() + '"'})

    def do_HEAD(self):  # noqa: N802
        dove = self._entra()
        if dove is not None:
            o = self.server.oggetti.get(dove[0])
            if o is None:
                self._rispondi(404)
            else:
                self._rispondi(200, b"", {"Content-Length": str(len(o)), "ETag": '"' + hashlib.md5(o).hexdigest() + '"'})

    def do_GET(self):  # noqa: N802
        dove = self._entra()
        if dove is None:
            return
        nome, q = dove
        if not nome and "list-type" in q:
            prefisso = (q.get("prefix") or [""])[0]
            dentro = "".join(f"<Contents><Key>{escape(k)}</Key><Size>{len(v)}</Size></Contents>"
                             for k, v in sorted(self.server.oggetti.items()) if k.startswith(prefisso))
            self._rispondi(200, ('<?xml version="1.0" encoding="UTF-8"?><ListBucketResult xmlns="http://s3.amazonaws.com/doc/2006-03-01/">'
                                 f"<Name>{CONTENITORE}</Name><IsTruncated>false</IsTruncated>{dentro}</ListBucketResult>").encode())
        elif nome in self.server.oggetti:
            self._rispondi(200, self.server.oggetti[nome])
        else:
            self._errore(404, "NoSuchKey")

    def do_DELETE(self):  # noqa: N802
        dove = self._entra()
        if dove is not None:
            self.server.oggetti.pop(dove[0], None)
            self._rispondi(204)


class Archivio(Banco):
    def setUp(self):
        self.s3 = ArchivioFinto()
        threading.Thread(target=self.s3.serve_forever, daemon=True).start()
        self.addCleanup(self.s3.server_close)
        self.addCleanup(self.s3.shutdown)
        porta = self.s3.server_address[1]
        # l'indirizzo salvato resta https://...; le domande vanno all'archivio finto
        finto = mock.patch.object(copie.archivio_s3, "Archivio", lambda conf: VERO(dict(conf, indirizzo=f"http://127.0.0.1:{porta}")))
        finto.start()
        self.addCleanup(finto.stop)

    def con_dati(self):
        moduli = {"carte": modulo3("carte", dati=[{"nome": "certificati", "tipo": "cartella", "nota": "Serve.", "percorso": "certs"}])}
        imp = self.prepara(moduli, con_posta=False)
        os.makedirs(os.path.join(self.dati, "carte", "certs"))
        with open(os.path.join(self.dati, "carte", "certs", "ca.pem"), "w") as f:
            f.write("certificato")
        return imp

    def leggi(self, percorso):
        with open(percorso, "rb") as f:
            return f.read()

    def imposta(self, imp, righe=RIGHE):
        codice, testo = self.zitto(copie.imposta_archivio, self.file_impianto, imp, list(righe))
        return codice, testo, lib.leggi_impianto(self.file_impianto)

    def test_impostato_dopo_averlo_provato_davvero(self):
        imp = self.con_dati()
        codice, testo, imp = self.imposta(imp)
        self.assertEqual(codice, 0, testo)
        self.assertIn("✔ Archivio configurato e provato: contenitore takit-lab-backup su conto.r2.cloudflarestorage.com", testo)
        self.assertEqual(imp.copie["archivio"], {"indirizzo": "https://conto.r2.cloudflarestorage.com", "contenitore": CONTENITORE})
        self.assertEqual((imp.copie["cartella"], imp.copie["tieni"]), (self.arrivo, 2))          # il resto delle copie resta com'era
        segreti = lib.leggi_segreti(imp)
        self.assertEqual((segreti["COPIE_ARCHIVIO_ID"], segreti["COPIE_ARCHIVIO_SEGRETO"], segreti["COPIE_CHIAVE_CIFRATURA"]), (ID, SEGRETO, CHIAVE))
        # mandato, riscaricato e cancellato: nell'archivio non resta niente
        self.assertEqual([m for m, n in self.s3.richieste if n == copie.PROVA_ARCHIVIO], ["PUT", "HEAD", "GET", "DELETE"])
        self.assertEqual(self.s3.oggetti, {})
        self.assertNotIn(SEGRETO, testo)

    def test_se_la_prova_non_riesce_non_cambia_niente(self):
        imp = self.con_dati()
        prima = (self.leggi(self.file_impianto), self.leggi(imp.segreti))
        self.s3.rifiuta = {"PUT"}
        codice, testo, _ = self.imposta(imp)
        self.assertEqual(codice, 1)
        self.assertIn("il token non ha il permesso", testo)
        self.assertIn("Nessuna modifica: i backup restano solo su questo server.", testo)
        self.s3.rifiuta, self.s3.chiave_id = set(), "UN-ALTRO-ID"
        codice, testo, _ = self.imposta(imp)
        self.assertEqual(codice, 1)
        self.assertIn("l'Access Key ID non e' riconosciuto", testo)
        self.assertEqual((self.leggi(self.file_impianto), self.leggi(imp.segreti)), prima)

    def test_i_dati_sbagliati_si_fermano_prima_di_chiedere_qualcosa(self):
        imp = self.con_dati()
        for sbagliate, frase in (([RIGHE[0] + "/takit-lab-backup"] + RIGHE[1:], "senza altro dopo"),
                                 ([RIGHE[0], "Takit Backup"] + RIGHE[2:], "Nome del contenitore"),
                                 (RIGHE[:3] + ["con'apice"], "Chiave segreta"),
                                 (RIGHE[:2], "dati mancanti")):
            codice, testo, _ = self.imposta(imp, sbagliate)
            self.assertNotEqual(codice, 0, sbagliate)
            self.assertIn(frase, testo)
        self.assertEqual(self.s3.richieste, [])
        # l'indirizzo scritto senza https:// va bene lo stesso
        codice, testo, imp = self.imposta(imp, ["conto.r2.cloudflarestorage.com/"] + RIGHE[1:])
        self.assertEqual(codice, 0, testo)
        self.assertEqual(imp.copie["archivio"]["indirizzo"], "https://conto.r2.cloudflarestorage.com")

    def test_senza_permesso_di_cancellare_salva_e_lo_dice(self):
        imp = self.con_dati()
        self.s3.rifiuta = {"DELETE"}
        codice, testo, imp = self.imposta(imp)
        self.assertEqual(codice, 0, testo)
        self.assertIn("può scrivere ma non eliminare", testo)
        self.assertIn(copie.PROVA_ARCHIVIO, self.s3.oggetti)

    def test_ogni_server_nella_sua_cartella_e_ne_restano_le_ultime_trenta(self):
        imp = self.con_dati()
        imp = self.imposta(imp)[2]
        vecchie = [f"copie/esempio.org/takit-202601{g:02d}-034000.tar.gz.gpg" for g in range(1, 32)]
        altre = ["copie/altro.org/takit-20260101-034000.tar.gz.gpg", "copie/esempio.org/appunti.txt", "foto/vacanze.jpg"]
        for n in vecchie + altre:
            self.s3.oggetti[n] = b"vecchia"
        codice, testo = self.zitto(copie.fai_copia, imp)
        self.assertEqual(codice, 0, testo)
        self.assertIn("✔ Backup inviato anche all'archivio esterno.", testo)
        nostre = sorted(n for n in self.s3.oggetti if n.startswith("copie/esempio.org/takit-"))
        self.assertEqual(len(nostre), copie.TIENI_FUORI)
        self.assertEqual(nostre[-1], "copie/esempio.org/" + copie.copie_presenti(imp)[-1])           # la nuova c'e'
        self.assertNotIn(vecchie[0], self.s3.oggetti)
        for n in altre:                                       # quello che non e' una copia di questo server non si tocca
            self.assertIn(n, self.s3.oggetti)
        self.assertEqual(lib.leggi_json(imp.p(*copie.FILE))["fuori"], "inviato anche all'archivio esterno")

    def test_la_verifica_riscarica_la_copia_fuori_e_la_riapre(self):
        imp = self.con_dati()
        imp = self.imposta(imp)[2]
        self.assertEqual(self.zitto(copie.fai_copia, imp)[0], 0)
        codice, testo = self.zitto(copie.verifica, imp)
        self.assertEqual(codice, 0, testo)
        self.assertIn("✔ Anche il backup più recente dell'archivio esterno", testo)
        self.assertIn("è stato scaricato, si apre ed è completo", testo)
        fuori = next(n for n in self.s3.oggetti if n.startswith("copie/esempio.org/"))
        self.s3.oggetti[fuori] = b"rovinata"                  # quella fuori non si riapre: e' un errore, anche se qui va tutto bene
        codice, testo = self.zitto(copie.verifica, imp)
        self.assertEqual(codice, 1)
        self.assertIn("✔ Il backup takit-", testo)
        self.assertIn("ERRORE: backup nell'archivio esterno takit-", testo)
        del self.s3.oggetti[fuori]
        codice, testo = self.zitto(copie.verifica, imp)
        self.assertEqual(codice, 1)
        self.assertIn("nell'archivio non c'è alcun backup di questo server", testo)

    def test_senza_archivio_la_verifica_lo_ricorda(self):
        imp = self.con_dati()
        self.assertEqual(self.zitto(copie.fai_copia, imp)[0], 0)
        codice, testo = self.zitto(copie.verifica, imp)
        self.assertEqual(codice, 0, testo)
        self.assertIn("! Nessun archivio esterno", testo)

    def test_la_chiave_si_scarica_e_poi_non_si_ricorda_piu(self):
        imp = self.con_dati()
        self.assertTrue(copie.chiave_da_conservare(imp))
        dove = os.path.join(imp.lavoro, "consegna.txt")
        with mock.patch.dict(os.environ, {"TAKIT_CONSEGNA": dove}):
            codice, testo = self.zitto(copie.consegna_chiave, imp)
        self.assertEqual(codice, 0, testo)
        self.assertNotIn(CHIAVE, testo)                       # nel risultato della console non compare
        self.assertIn(f"COPIE_CHIAVE_CIFRATURA={CHIAVE}", self.leggi(dove).decode())
        self.assertIn("gpg --decrypt", self.leggi(dove).decode())
        self.assertEqual(stat.S_IMODE(os.stat(dove).st_mode), 0o600)
        self.assertFalse(copie.chiave_da_conservare(imp))
        self.assertNotIn(CHIAVE, self.leggi(imp.p(*copie.CHIAVE_CONSEGNATA)).decode())
        lib.cambia_segreti(imp, {"COPIE_CHIAVE_CIFRATURA": "una-chiave-nuova-lunga-abbastanza-987"})
        self.assertTrue(copie.chiave_da_conservare(imp))     # cambiata la chiave, va conservata quella nuova
        with mock.patch.dict(os.environ, {}, clear=False):
            os.environ.pop("TAKIT_CONSEGNA", None)
            self.assertEqual(self.zitto(copie.consegna_chiave, imp)[0], 2)

    def test_la_console_ricorda_archivio_e_chiave(self):
        imp = self.con_dati()
        s = c.genera_stato(imp)
        self.assertEqual((s["backup_solo_qui"], s["chiave_backup"]), (True, True))
        imp = self.imposta(imp)[2]
        with mock.patch.dict(os.environ, {"TAKIT_CONSEGNA": os.path.join(imp.lavoro, "k.txt")}):
            self.zitto(copie.consegna_chiave, imp)
        s = c.genera_stato(imp)
        self.assertEqual((s["backup_solo_qui"], s["chiave_backup"]), (False, False))
        self.zitto(copie.accendi_o_spegni, self.file_impianto, imp, False)     # backup spenti: lo dice gia' un'altra riga
        s = c.genera_stato(lib.leggi_impianto(self.file_impianto))
        self.assertEqual((s["backup_solo_qui"], s["chiave_backup"]), (False, False))


class FirmaS3(unittest.TestCase):
    """La firma delle richieste (AWS Signature Version 4) contro i tre esempi della documentazione di Amazon S3
    ("Signature Calculations for the Authorization Header: Transferring Payload in a Single Chunk"). L'archivio finto
    qui sopra non controlla le firme: lo fa questa prova."""
    ID, SEGRETO, VUOTO = "AKIAIOSFODNN7EXAMPLE", "wJalrXUtnFEMI/K7MDENG/bPxRfiCYEXAMPLEKEY", archivio_s3.VUOTO_SHA256

    def firma(self, metodo, percorso, query, intestazioni, sha):
        return archivio_s3.firma_v4(metodo, "examplebucket.s3.amazonaws.com", percorso, query, intestazioni, sha,
                                    self.ID, self.SEGRETO, "us-east-1", "s3", "20130524T000000Z").rsplit("Signature=", 1)[1]

    def test_gli_esempi_della_documentazione(self):
        data = {"x-amz-date": "20130524T000000Z"}
        self.assertEqual(self.firma("GET", "/test.txt", {}, dict(data, range="bytes=0-9", **{"x-amz-content-sha256": self.VUOTO}), self.VUOTO),
                         "f0e8bdb87c964420e857bd35b5d6ed310bd44f0170aba48dd91039c6036bdb41")
        self.assertEqual(self.firma("GET", "/", {"max-keys": "2", "prefix": "J"}, dict(data, **{"x-amz-content-sha256": self.VUOTO}), self.VUOTO),
                         "34b48302e7b5fa45bde8084f4b7868a86f0a534bc59db6670ed5711ef69dc6f7")
        sha = hashlib.sha256(b"Welcome to Amazon S3.").hexdigest()
        self.assertEqual(self.firma("PUT", "/test$file.text", {}, dict(data, date="Fri, 24 May 2013 00:00:00 GMT",
                                    **{"x-amz-storage-class": "REDUCED_REDUNDANCY", "x-amz-content-sha256": sha}), sha),
                         "98ad721746da40c64f1a55b78f14c238d841ea1380cd77a1b5971af0ece108bd")


class SchedaEPagina(unittest.TestCase):
    def test_la_scheda_del_backup(self):
        with open(os.path.join(RADICE, "moduli", "copie", "modulo.json"), encoding="utf-8") as f:
            m = json.load(f)
        a = {x["id"]: x for x in m["azioni"]}
        self.assertEqual([(k["id"], k["tipo"]) for k in a["archivio"]["chiede"]],
                         [("indirizzo", "riga"), ("contenitore", "riga"), ("chiave", "riga"), ("segreto", "password")])
        self.assertTrue(a["chiave"]["conferma"])
        self.assertEqual(a["chiave"]["consegna"]["nome"], "chiave-backup-takit.txt")
        self.assertLessEqual(a["chiave"]["consegna"]["minuti"], 15)

    def test_il_riepilogo_ricorda_archivio_e_chiave(self):
        with open(os.path.join(RADICE, "console", "pagina.html"), encoding="utf-8") as f:
            t = f.read()
        self.assertIn('if(stato.backup_solo_qui)cose.push({passo:"archivio",tipo:"avviso",titolo:"Backup presenti solo su questo server",', t)
        self.assertIn('if(stato.chiave_backup)cose.push({passo:"chiave",tipo:"avviso",titolo:"Chiave dei backup senza copia esterna",', t)
        self.assertIn('fai:()=>lancia({modulo:"copie",azione:"chiave"},null,"Scarica la chiave dei backup")}});', t)


if __name__ == "__main__":
    unittest.main()
