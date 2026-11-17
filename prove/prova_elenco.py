#!/usr/bin/env python3
"""Prove dell'elenco di utenti e gruppi (LDAP): il pezzo del login che lo offre e il pezzo del TAK Server
che lo legge. Authentik e il TAK Server veri qui non ci sono: si prova quello che lo stack scrive e come
reagisce alle risposte possibili.

Si lanciano con:  python3 -m unittest discover -s prove -p "prova_*.py"
Usano solo la libreria standard di Python.
"""
import contextlib
import importlib.util
import io
import os
import re
import stat
import subprocess
import sys
import types
import unittest

QUI = os.path.dirname(os.path.abspath(__file__))
RADICE = os.path.dirname(QUI)
sys.path.insert(0, QUI)

import finto  # noqa: E402

LOGIN = os.path.join(RADICE, "moduli", "identita")
TAK = os.path.join(RADICE, "moduli", "nucleo-tak")
FILE_ELENCO = os.path.join(LOGIN, "servizi", "elenco", "takit-elenco.yaml")


def carica(percorso, nome):
    spec = importlib.util.spec_from_file_location(nome, percorso)
    modulo = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(modulo)
    return modulo


class FileDiAuthentik(unittest.TestCase):
    """Il file che Authentik applica da solo. Si controlla com'e' scritto: i nomi dei modelli e dei campi sono
    stati confrontati a mano con il sorgente e con lo schema di Authentik 2026.8.3."""

    def setUp(self):
        with open(FILE_ELENCO, encoding="utf-8") as f:
            self.testo = f.read()
        # le voci, una per modello, nell'ordine in cui sono scritte
        self.voci = re.split(r"\n  - model: ", self.testo)[1:]
        self.modelli = [v.split("\n")[0].strip() for v in self.voci]

    def voce(self, modello):
        trovate = [v for v in self.voci if v.startswith(modello)]
        self.assertEqual(len(trovate), 1, modello)
        return trovate[0]

    def test_le_voci_sono_nell_ordine_in_cui_una_serve_all_altra(self):
        self.assertEqual(self.modelli, ["authentik_blueprints.metaapplyblueprint", "authentik_blueprints.metaapplyblueprint",
                                        "authentik_core.user", "authentik_providers_ldap.ldapprovider",
                                        "authentik_core.application", "authentik_outposts.outpost", "authentik_core.token"])

    def test_nel_file_non_c_e_nessun_segreto(self):
        # password e chiave Authentik le legge dal suo ambiente
        self.assertIn("password: !Env TAKIT_ELENCO_PASSWORD", self.voce("authentik_core.user"))
        self.assertIn("key: !Env TAKIT_ELENCO_CHIAVE", self.voce("authentik_core.token"))
        with open(os.path.join(LOGIN, "servizi", "compose.yaml"), encoding="utf-8") as f:
            servizi = f.read()
        # ... dove le mette il file dei servizi, prendendole dai segreti del server: per chi applica il file e per l'avamposto
        self.assertEqual(servizi.count("TAKIT_ELENCO_PASSWORD: ${LDAP_SERVIZIO_PASSWORD:?}"), 2)
        self.assertEqual(servizi.count("TAKIT_ELENCO_CHIAVE: ${IDENTITA_TOKEN_LDAP:?}"), 2)
        self.assertIn("AUTHENTIK_TOKEN: ${IDENTITA_TOKEN_LDAP:?}", servizi)

    def test_l_elenco_e_quello_che_il_tak_server_si_aspetta(self):
        elenco = carica(os.path.join(TAK, "servizi", "elenco.py"), "elenco_tak").voluti("x")
        fornitore = self.voce("authentik_providers_ldap.ldapprovider")
        self.assertIn("base_dn: dc=takldap", fornitore)
        self.assertIn("[slug, default-authentication-flow]", fornitore)
        self.assertIn("[slug, default-invalidation-flow]", fornitore)
        # l'utente di servizio: stesso nome dai due lati, e il permesso di leggere tutto l'elenco
        # (il nome e' quello della configurazione che documenta TAK Portal; il segno lo nasconde tra le persone)
        self.assertIn("username: adm_ldapservice", self.voce("authentik_core.user"))
        self.assertIn('attributes:\n        tak_portal_hidden: "true"', self.voce("authentik_core.user"))
        self.assertEqual(elenco["serviceAccountDN"], "cn=adm_ldapservice,ou=users,dc=takldap")
        self.assertIn("- permission: authentik_providers_ldap.search_full_directory\n        user: !KeyOf servizio", fornitore)
        self.assertTrue(all(elenco[k].endswith(",dc=takldap") for k in ("userstring", "groupBaseRDN", "userBaseRDN")))

    def test_l_avamposto_non_lo_accende_authentik(self):
        avamposto = self.voce("authentik_outposts.outpost")
        self.assertIn("type: ldap", avamposto)
        self.assertNotIn("service_connection", avamposto)        # niente Docker in mano ad Authentik
        # la chiave e' dell'utente che Authentik crea per l'avamposto: il nome dell'uno dipende dal nome dell'altro
        self.assertIn("name: takit-elenco", avamposto)
        self.assertIn('[name, "Outpost takit-elenco Service-Account"]', self.voce("authentik_core.token"))
        self.assertIn("expiring: false", self.voce("authentik_core.token"))

    def test_il_contenitore_dell_elenco_non_apre_porte_sul_server(self):
        with open(os.path.join(LOGIN, "servizi", "compose.yaml"), encoding="utf-8") as f:
            pezzo = f.read().split("  identita-ldap:")[1]
        self.assertNotIn("ports:", pezzo)
        self.assertIn("- takit-elenco", pezzo)                    # il nome con cui lo cerca il TAK Server
        self.assertIn("ghcr.io/goauthentik/ldap:${IDENTITA_VERSIONE:-", pezzo)   # stessa versione del login


class PreparazioneDelLogin(unittest.TestCase):
    def setUp(self):
        self.motore = finto.cartella_temporanea(self)
        self.a = os.path.join(self.motore, "login", "takit-elenco.yaml")

    def prepara(self):
        return subprocess.run(["bash", os.path.join(LOGIN, "servizi", "prepara.sh")], capture_output=True, text=True,
                              env={"PATH": os.environ["PATH"], "TAKIT_MOTORE": self.motore})

    def test_il_file_va_dove_authentik_lo_legge_e_viene_scritto_sul_posto(self):
        r = self.prepara()
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        with open(FILE_ELENCO, "rb") as f, open(self.a, "rb") as g:
            self.assertEqual(f.read(), g.read())
        self.assertEqual(stat.S_IMODE(os.stat(self.a).st_mode), 0o644)
        prima = os.stat(self.a)
        r = self.prepara()                                        # gia' a posto: non lo tocca
        self.assertIn("gia' a posto", r.stdout)
        self.assertEqual(os.stat(self.a).st_mtime_ns, prima.st_mtime_ns)
        with open(self.a, "a") as f:                              # cambiato a mano: torna com'era, nello stesso file
            f.write("# a mano\n")
        r = self.prepara()
        self.assertEqual(os.stat(self.a).st_ino, prima.st_ino)    # scritto sul posto: Authentik se ne accorge
        with open(FILE_ELENCO, "rb") as f, open(self.a, "rb") as g:
            self.assertEqual(f.read(), g.read())


class LaProva(unittest.TestCase):
    """prova.py gira dentro il contenitore di Authentik: qui la libreria LDAP e' finta."""

    def lancia(self, accetta=True, utenti=("akadmin", "takit-elenco", "mario"), gruppi=("authentik Admins", "tak_Varese", "TAK_Soccorso"),
               errore=None):
        chiamate = []

        class Voce:
            def __init__(self, cn):
                self.cn = cn

        class Collegamento:
            def __init__(self, server, user=None, password=None, receive_timeout=None):
                chiamate.append(("collegamento", server, user, password))
                self.entries, self.result = [], {"description": "invalidCredentials"}

            def bind(self):
                if errore:
                    raise errore
                return accetta

            def search(self, base, filtro, attributes=None):
                chiamate.append(("cerca", base, filtro))
                self.entries = [Voce(x) for x in (utenti if base.startswith("ou=users") else gruppi)]

            def unbind(self):
                chiamate.append(("chiude",))

        finta = types.ModuleType("ldap3")
        finta.Connection = Collegamento
        finta.Server = lambda nome, port=None, connect_timeout=None: f"{nome}:{port}"
        vecchia, sys.modules["ldap3"] = sys.modules.get("ldap3"), finta
        os.environ["P"] = "segreto-dell-elenco"
        try:
            modulo = carica(os.path.join(LOGIN, "servizi", "elenco", "prova.py"), "prova_elenco_login")
            with contextlib.redirect_stdout(io.StringIO()) as detto:
                codice = modulo.main()
        finally:
            del os.environ["P"]
            if vecchia is None:
                del sys.modules["ldap3"]
            else:
                sys.modules["ldap3"] = vecchia
        return codice, detto.getvalue().strip(), chiamate

    def test_fa_le_domande_del_tak_server_con_il_suo_utente(self):
        codice, detto, chiamate = self.lancia()
        self.assertEqual((codice, detto), (0, "PRONTO 3 TAK_Soccorso, tak_Varese"))
        self.assertEqual(chiamate[0], ("collegamento", "takit-elenco:3389", "cn=adm_ldapservice,ou=users,dc=takldap", "segreto-dell-elenco"))
        self.assertIn(("cerca", "ou=users,dc=takldap", "(objectClass=user)"), chiamate)
        self.assertIn(("cerca", "ou=groups,dc=takldap", "(objectClass=group)"), chiamate)
        self.assertEqual(chiamate[-1], ("chiude",))

    def test_dice_che_cosa_non_va(self):
        self.assertEqual(self.lancia(accetta=False)[:2], (5, "RIFIUTATO invalidCredentials"))
        self.assertEqual(self.lancia(errore=OSError("rifiutata"))[:2], (4, "NON-RISPONDE OSError"))
        # chi non puo' leggere l'elenco intero vede solo se' stesso
        self.assertEqual(self.lancia(utenti=("takit-elenco",))[:2], (6, "SOLO-SE-STESSO"))
        self.assertEqual(self.lancia(gruppi=("authentik Admins",))[:2], (0, "PRONTO 3"))


class ControlloDellElenco(unittest.TestCase):
    """Il pulsante e il passo dopo l'accensione, con un Docker finto che risponde quello che gli si dice."""

    def setUp(self):
        base = finto.cartella_temporanea(self)
        self.segreti, self.registro, self.risposta = (os.path.join(base, x) for x in ("segreti.env", "docker.txt", "risposta"))
        with open(self.segreti, "w") as f:
            f.write("ALTRO=x\nLDAP_SERVIZIO_PASSWORD=segreto-dell-elenco\n")
        self.docker = os.path.join(base, "docker")
        with open(self.docker, "w") as f:
            f.write(f"""#!/bin/bash
echo "$*" | head -n 1 >> {self.registro}
case "$1" in
  exec) cat > {base}/programma; echo "ambiente: P=${{P:+c-e}}" >> {self.registro}; cat {self.risposta} 2>/dev/null ;;
  inspect) echo true ;;
  logs) echo "riga del registro dell'avamposto" ;;
esac
""")
        os.chmod(self.docker, 0o755)
        self.base = base

    def risponde(self, riga):
        with open(self.risposta, "w") as f:
            f.write(riga + "\n")

    def lancia(self, *file, **in_piu):
        ambiente = {"PATH": os.environ["PATH"], "TAKIT_SEGRETI": self.segreti, "TAKIT_DOCKER": self.docker,
                    "TAKIT_ATTESA_ELENCO": "2", "TAKIT_PAUSA_ELENCO": "0"}
        ambiente.update(in_piu)
        return subprocess.run(["bash", os.path.join(LOGIN, *file)], capture_output=True, text=True, env=ambiente)

    def pulsante(self):
        return self.lancia("azioni", "controlla-elenco.sh")

    def chiamate(self):
        with open(self.registro) as f:
            return f.read()

    def test_quando_l_elenco_risponde_dice_quanti_utenti_e_quali_canali(self):
        self.risponde("PRONTO 12 tak_Soccorso, tak_Varese")
        r = self.pulsante()
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertIn("✔ L'elenco di utenti e gruppi risponde: 12 utenti.", r.stdout)
        self.assertIn("canali: tak_Soccorso, tak_Varese", r.stdout)
        # la domanda parte dal contenitore di Authentik; la password passa dall'ambiente, il programma dall'ingresso
        self.assertIn("exec -i -e P takit-identita-server-1 sh -c", self.chiamate())
        self.assertIn("ambiente: P=c-e", self.chiamate())
        self.assertNotIn("segreto-dell-elenco", self.chiamate() + r.stdout + r.stderr)
        with open(os.path.join(self.base, "programma"), "rb") as f, open(os.path.join(LOGIN, "servizi", "elenco", "prova.py"), "rb") as g:
            self.assertEqual(f.read(), g.read())

    def test_senza_canali_lo_dice_ma_non_e_un_errore(self):
        self.risponde("PRONTO 2 ")
        r = self.pulsante()
        self.assertEqual(r.returncode, 0)
        self.assertIn("2 utenti", r.stdout)
        self.assertIn("nessun gruppo che inizi con tak_", r.stdout)

    def test_ogni_guasto_ha_la_sua_spiegazione(self):
        casi = (("RIFIUTATO invalidCredentials", "non accetta l'utente di servizio (invalidCredentials)"),
                ("SOLO-SE-STESSO", "non puo' leggerlo tutto"),
                ("NON-RISPONDE LDAPSocketOpenError", "non risponde (LDAPSocketOpenError)"),
                ("", "il contenitore di Authentik non e' acceso"))
        for riga, spiegazione in casi:
            with self.subTest(riga=riga):
                self.risponde(riga) if riga else os.path.exists(self.risposta) and os.unlink(self.risposta)
                r = self.pulsante()
                self.assertEqual(r.returncode, 1)
                self.assertIn("ERRORE:", r.stdout)
                self.assertIn(spiegazione, r.stdout)
        self.assertIn("riga del registro dell'avamposto", r.stdout)       # quando non risponde, fa vedere il perche'

    def test_senza_il_segreto_non_parte_nemmeno(self):
        with open(self.segreti, "w") as f:
            f.write("ALTRO=x\n")
        r = self.pulsante()
        self.assertEqual(r.returncode, 1)
        self.assertIn("manca il segreto LDAP_SERVIZIO_PASSWORD", r.stdout)
        self.assertFalse(os.path.exists(self.registro))

    def test_dopo_l_installazione_aspetta_l_elenco_ma_non_fa_fallire_il_login(self):
        self.risponde("PRONTO 3 tak_Varese")
        r = self.lancia("servizi", "dopo.sh")
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertIn("L'elenco di utenti e gruppi risponde: 3 utenti", r.stdout)
        # al primo avvio Authentik non ha ancora applicato il file: e' un avviso, con che cosa fare
        self.risponde("RIFIUTATO invalidCredentials")
        r = self.lancia("servizi", "dopo.sh")
        self.assertEqual(r.returncode, 0)
        self.assertIn("! L'elenco non risponde ancora", r.stdout)
        self.assertIn("Controlla l'elenco di utenti e gruppi", r.stdout)
        self.assertEqual(self.chiamate().count("exec -i"), 3)      # una volta la prima, due tentativi la seconda


class ConfigurazioneDelTakServer(unittest.TestCase):
    """I due programmi che cambiano CoreConfig.xml guardano i valori, non com'e' scritta la riga: il TAK
    Server ogni tanto riscrive il file a modo suo, e un confronto alla lettera lo farebbe ripartire per niente."""

    ESEMPIO = """<Configuration>
    <network>
        <connector port="8443" _name="https"/>
        <connector port="8446" clientAuth="false" _name="cert_https"/>
    </network>
    <auth>
        <!-- <ldap url="ldap://hostname.bbn.com/" userstring="uid={username},ou=People" style="DS"/> -->
        <File location="UserAuthenticationFile.xml"/>
    </auth>
</Configuration>
"""

    def setUp(self):
        self.file = os.path.join(finto.cartella_temporanea(self), "CoreConfig.xml")
        self.scrivi(self.ESEMPIO)

    def scrivi(self, testo):
        with open(self.file, "w", encoding="utf-8") as f:
            f.write(testo)

    def leggi(self):
        with open(self.file, encoding="utf-8") as f:
            return f.read()

    def lancia(self, programma, **ambiente):
        r = subprocess.run([sys.executable, os.path.join(TAK, "servizi", programma), self.file], capture_output=True, text=True,
                           env=dict({"PATH": os.environ["PATH"]}, **ambiente))
        return r.returncode, r.stdout.strip()

    def elenco(self, password="segreto-dell-elenco"):
        return self.lancia("elenco.py", PASS_ELENCO=password)

    def connettore(self, password="segreto-dei-certificati"):
        return self.lancia("connettore.py", LE_NOME="letsencrypt-server-cert", PASS_CERT=password)

    def test_l_elenco_si_scrive_una_volta_e_poi_si_lascia_stare(self):
        self.assertEqual(self.elenco(), (0, "cambiata"))
        scritta = self.leggi()
        # le due voci come nella configurazione che documenta TAK Portal (docs/authentik-tak-server.md)
        self.assertIn('<auth default="ldap" x509groups="true" x509addAnonymous="false" x509useGroupCache="true" '
                      'x509useGroupCacheDefaultActive="true" x509checkRevocation="true">', scritta)
        for pezzo in ('userstring="cn={username},ou=users,dc=takldap"', 'updateinterval="60"', 'groupprefix="cn=tak_"',
                      'groupNameExtractorRegex="cn=tak_(.*?)(?:,|$)"', 'serviceAccountDN="cn=adm_ldapservice,ou=users,dc=takldap"',
                      'groupBaseRDN="ou=groups,dc=takldap"', 'userBaseRDN="ou=users,dc=takldap"', 'dnAttributeName="DN"', 'nameAttr="CN"'):
            self.assertIn(pezzo, scritta)
        self.assertEqual(self.elenco(), (0, ""))
        self.assertEqual(self.leggi(), scritta)
        # cambia la password dell'utente di servizio: cambia solo quella
        self.assertEqual(self.elenco("un-altra"), (0, "cambiata"))
        self.assertEqual(self.leggi(), scritta.replace("segreto-dell-elenco", "un-altra"))

    def test_riscritto_dal_server_a_modo_suo_non_risulta_cambiato(self):
        self.elenco()
        self.connettore()
        testo = self.leggi()
        voce = re.search(r"<ldap [^>]*/>", testo).group(0)
        coppie = re.findall(r'(\S+?)="([^"]*)"', voce)
        girata = "<ldap\n            " + "\n            ".join(f"{k} = '{v}'" for k, v in reversed(coppie)) + " />"
        connettore = re.search(r'<connector port="8446"[^>]*/>', testo).group(0)
        girato = ('<connector keystorePass="segreto-dei-certificati" keystoreFile="certs/files/letsencrypt-server-cert.jks" '
                  'keystore="JKS" _name="cert_https" clientAuth="false" port="8446" />')
        nuovo = testo.replace(voce, girata).replace(connettore, girato).replace('<auth default="ldap" x509groups="true"', "<auth x509groups='true'  default = \"ldap\"")
        self.assertNotEqual(nuovo, testo)
        self.scrivi(nuovo)
        self.assertEqual(self.elenco(), (0, ""))
        self.assertEqual(self.connettore(), (0, ""))
        self.assertEqual(self.leggi(), nuovo)

    def test_la_voce_auth_tiene_quello_che_aveva_di_suo_e_prende_quello_che_serve(self):
        self.scrivi(self.ESEMPIO.replace("<auth>", '<auth x509groups="false" default="file" x509tokenAuth="true">'))
        self.assertEqual(self.elenco(), (0, "cambiata"))
        from xml.dom import minidom
        voce = minidom.parse(self.file).getElementsByTagName("auth")[0]
        self.assertEqual({k: voce.getAttribute(k) for k in ("default", "x509groups", "x509addAnonymous", "x509useGroupCache",
                                                             "x509useGroupCacheDefaultActive", "x509checkRevocation", "x509tokenAuth")},
                         {"default": "ldap", "x509groups": "true", "x509addAnonymous": "false", "x509useGroupCache": "true",
                          "x509useGroupCacheDefaultActive": "true", "x509checkRevocation": "true", "x509tokenAuth": "true"})
        self.assertEqual(self.elenco(), (0, ""))

    def test_una_password_con_segni_strani_resta_un_file_valido(self):
        strana = 'con "virgolette" & <segni> \'vari\''
        self.assertEqual(self.elenco(strana), (0, "cambiata"))
        self.assertEqual(self.elenco(strana), (0, ""))
        from xml.dom import minidom
        voce = minidom.parse(self.file).getElementsByTagName("ldap")[0]
        self.assertEqual(voce.getAttribute("serviceAccountCredential"), strana)

    def test_una_voce_dell_elenco_scritta_a_mano_non_si_tocca(self):
        a_mano = self.ESEMPIO.replace("<File ", '<ldap url="ldap://altro"><filtergroup>x</filtergroup></ldap>\n        <File ')
        self.scrivi(a_mano)
        codice, detto = self.elenco()
        self.assertEqual(codice, 1)
        self.assertIn("non la tocco", detto)
        self.assertEqual(self.leggi(), a_mano)

    def test_senza_la_voce_auth_non_scrive_nulla(self):
        self.scrivi("<Configuration><network/></Configuration>")
        self.assertEqual(self.elenco()[0], 1)
        self.assertEqual(self.leggi(), "<Configuration><network/></Configuration>")
        self.assertEqual(self.elenco("")[0], 1)                   # e nemmeno senza la password


if __name__ == "__main__":
    unittest.main()
