#!/usr/bin/env python3
"""Prove del Riepilogo della console: una riga che dice come va, le cose da fare con il loro pulsante, il server
in una striscia.

    python3 -m unittest discover -s prove -p "prova_*.py" -v

Il 19/11/2026 Andrea ha chiesto una console piu' facile: "avvisi troppo grandi", e "un installa direttamente
sulla notifica che e' presente un aggiornamento". Con cinque avvisi insieme i moduli cominciavano a 1250 punti
dall'alto, piu' di uno schermo sotto; ora a 750. Qui si controlla che la pagina resti fatta cosi'; che i pulsanti
facciano la domanda giusta alla console lo si prova con un browser vero (docs/laboratorio.md).
"""
import json
import os
import re
import sys
import unittest

QUI = os.path.dirname(os.path.abspath(__file__))
RADICE = os.path.dirname(QUI)
sys.path.insert(0, os.path.join(RADICE, "console"))
sys.path.insert(0, os.path.join(RADICE, "strumenti"))

import takit_console as c  # noqa: E402


def pagina():
    with open(os.path.join(RADICE, "console", "pagina.html"), encoding="utf-8") as f:
        return f.read()


def funzione(testo, nome):
    """Il corpo di una funzione della pagina, fino alla funzione dopo."""
    return testo.split(f"function {nome}(")[1].split("\nfunction ")[0]


def scheda(mid):
    with open(os.path.join(RADICE, "moduli", mid, "modulo.json"), encoding="utf-8") as f:
        return json.load(f)


class CoseDaFare(unittest.TestCase):
    def setUp(self):
        self.t = pagina()
        self.riepilogo = funzione(self.t, "pannelloRiepilogo")

    def test_le_cose_da_fare_stanno_in_un_elenco_solo_sotto_il_verdetto(self):
        r = self.riepilogo
        self.assertIn('z.id="da-fare";z.append(el("h2",null,"Da fare"));', r)
        self.assertIn("for(const c of cose)cosaDaFare(k,c);", r)
        # prima il verdetto, poi le cose da fare, poi il server e i moduli
        ordine = [r.index("v.append(conti);p.append(v);"), r.index('z.id="da-fare"'), r.index('srv.id="server"'), r.index('gruppo("Sistema"')]
        self.assertEqual(ordine, sorted(ordine))
        # dalla piu' urgente: moduli fermi, versioni nuove, riavvio, pezzi non in uso, secondo accesso
        cose = [r.index(x) for x in ("for(const x of giu)cose.push(", "stato.stack.nuove>0){const a=delSistema", "x.versione.nuova&&eInstallato(x)",
                                     "stato.server.riavvio){const a=delSistema", "filter(x=>x.senza)", "if(acc&&acc.aperto)cose.push(")]
        self.assertEqual(cose, sorted(cose))

    def test_i_riquadri_alti_di_prima_non_ci_sono_piu(self):
        for vecchio in ('Lì c\'è il pulsante \\"Aggiorna lo stack all\'ultima versione\\"', "si aggiorna dalla pagina di ogni modulo, quando vuoi",
                        'el("strong",null,"Il secondo accesso è aperto")', 'k=el("section","carta senza")', "È un modulo aggiuntivo: si mette in uso dalla sua pagina"):
            self.assertNotIn(vecchio, self.t)
        self.assertNotIn('el("div","cartello")', self.riepilogo, "nel Riepilogo gli avvisi sono righe, non cartelli")

    def test_una_versione_nuova_si_installa_dalla_riga_che_la_annuncia(self):
        r = self.riepilogo
        # lo stack: parte subito, come dalla pagina Sistema
        self.assertIn('azione:a?{nome:"Aggiorna",classe:"deciso",fai:()=>lancia({modulo:"sistema",azione:a.id},null,a.nome)}:{nome:"Apri",vai:"sistema"}', r)
        # un modulo: chiede conferma li' sotto, poi lancia l'aggiornamento
        self.assertIn('fai:()=>lancia({modulo:m.id,azione:"sistema-aggiorna"},null,"Aggiorna alla "+ver.ultima)', r)
        self.assertIn('conferma:"Aggiornare "+m.nome+" alla "+ver.ultima+"? Si ferma per qualche minuto. Fallo quando nessuno lo sta usando."', r)
        self.assertIn("sistema-aggiorna", c.AZIONI_DI_SISTEMA)
        # e nella pagina del modulo il pulsante e' in cima, nella stessa forma
        modulo = funzione(self.t, "pannelloModulo")
        self.assertIn('azione:{nome:"Aggiorna alla "+ver.ultima,classe:"deciso",si:"Sì, aggiorna",', modulo)
        self.assertLess(modulo.index('nome:"Aggiorna alla "+ver.ultima'), modulo.index("for(const a of principali){"))

    def test_i_pulsanti_delle_righe_trovano_nelle_schede_quello_che_lanciano(self):
        """La riga lancia il pulsante della scheda: se la scheda cambia, la riga deve cambiare con lei."""
        sistema = {a["id"]: a for a in scheda("sistema")["azioni"]}
        self.assertFalse(sistema["aggiorna-stack"].get("conferma") or sistema["aggiorna-stack"].get("chiede"), "parte subito dalla riga")
        self.assertTrue(sistema["riavvia-server"].get("conferma"), "la riga chiede conferma con le parole della scheda")
        self.assertIn('conferma:a.conferma||"Riavviare il server?",fai:()=>lancia({modulo:"sistema",azione:a.id},null,a.nome)', self.riepilogo)
        backup = {a["id"]: a for a in scheda("copie")["azioni"]}
        self.assertFalse(backup["attiva"].get("conferma") or backup["attiva"].get("chiede"), "\"Attiva i backup\" parte dalla riga")
        # la posta chiede sei dati: la riga porta alla sua pagina
        self.assertNotIn("attiva", [a["id"] for a in scheda("posta")["azioni"]])
        self.assertIn('azione:a?{nome:a.nome,fai:()=>lancia({modulo:m.id,azione:a.id},null,a.nome)}:{nome:"Apri "+m.nome,vai:m.id}', self.riepilogo)

    def test_il_secondo_accesso_si_chiude_dalla_riga_ma_non_da_chi_e_entrato_da_li(self):
        r = self.riepilogo
        self.assertIn('azione:stato.diretto?null:{nome:"Chiudi",si:"Sì, chiudi",', r)
        self.assertIn('fai:()=>lancia({},"/api/accesso","Chiudi il secondo accesso")', r)
        self.assertIn("per chiuderlo entra dal login", r)

    def test_una_riga_chiede_conferma_sotto_di_se_e_i_pulsanti_si_fermano_con_gli_altri(self):
        f = funzione(self.t, "cosaDaFare")
        self.assertIn("if(!a.conferma){a.fai();return;}", f)
        self.assertIn('g.append(pulsante(a.si||"Sì, procedi","pericolo",()=>{zona.hidden=true;a.fai();}));', f)
        self.assertIn('g.append(pulsante("Annulla","",()=>{zona.hidden=true;b.focus();}));', f)
        # chi lancia passa da "pulsante", che si spegne mentre si lavora; chi porta a una pagina no
        self.assertIn('const b=pulsante(a.nome,"piccolo"+(a.classe?" "+a.classe:""),', f)
        self.assertIn('if(a&&a.vai){const b=el("button","piccolo",a.nome);b.type="button";b.addEventListener("click",()=>vai(a.vai,true));', f)

    def test_il_nome_dello_stile_non_tocca_la_storia_delle_operazioni(self):
        """La prima stesura usava la classe "cosa", che c'era gia' nelle righe delle ultime operazioni, e le rompeva."""
        t = self.t
        self.assertIn('el("div","faccenda")', t)
        self.assertIn("details.riga-storia>summary .cosa{", t)
        self.assertIn('su.append(el("span","cosa",e.nome||e.tipo));', t)
        self.assertFalse(re.search(r"(^|[}\n])\.cosa[ {.]", t), "nessuna regola che cominci dalla classe cosa")


class Misura(unittest.TestCase):
    """Le dimensioni: e' la richiesta. Si controllano i numeri che fanno l'ingombro."""

    def setUp(self):
        self.t = pagina()

    def test_il_verdetto_e_una_riga(self):
        self.assertIn(".verdetto{display:flex;flex-wrap:wrap;gap:6px 22px;align-items:center;padding:11px 18px;", self.t)
        self.assertIn(".verdetto strong{font-size:1.12rem;", self.t)
        self.assertNotIn("font-size:1.4rem", self.t)
        r = funzione(self.t, "pannelloRiepilogo")
        self.assertIn('if(giu.length)conto(giu.length,"da guardare","errore");', r)        # niente zeri accanto a "tutto a posto"
        self.assertIn('if(altri>0)conto(altri,"non misurati","");', r)

    def test_una_cosa_da_fare_e_una_riga_con_un_pulsante_piccolo(self):
        self.assertIn(".faccenda{display:flex;align-items:center;gap:12px;padding:9px 0;border-top:1px solid var(--bordo);min-height:52px}", self.t)
        self.assertIn("button.piccolo{min-height:34px;", self.t)
        # sul telefono il pulsante va a capo sotto il testo, allineato a lui
        self.assertIn(".faccenda{flex-wrap:wrap;gap:8px 12px}.faccenda .testo{flex-basis:calc(100% - 34px)}.faccenda button{margin-left:34px}", self.t)

    def test_il_server_e_una_striscia_e_il_riavvio_e_una_cosa_da_fare(self):
        s = funzione(self.t, "disegnaServer")
        self.assertIn("#server{background:var(--carta);border:1px solid var(--bordo);border-radius:var(--raggio);padding:0}", self.t)
        self.assertNotIn('el("div","nota"', s)
        self.assertNotIn("aspetta un riavvio", s)
        self.assertIn('titolo:"Il server va riavviato"', funzione(self.t, "pannelloRiepilogo"))
        # il riavvio in sospeso entra nella firma: quando cambia, la pagina si ridisegna
        self.assertIn("riavvio:!!(stato.server&&stato.server.riavvio)", funzione(self.t, "disegna"))

    def test_aggiungi_o_togli_e_una_tessera_tra_le_altre(self):
        r = funzione(self.t, "pannelloRiepilogo")
        self.assertIn('const b=el("button","tessera altra");', r)
        self.assertIn('b.addEventListener("click",()=>vai("aggiuntivi",true));g.append(b);', r)
        self.assertIn(".tessera.altra{border-style:dashed;background:transparent}", self.t)

    def test_una_tessera_non_esce_dai_suoi_bordi(self):
        """Sul telefono "2.0.36 → 2.0.37" usciva dalla tessera del portale."""
        self.assertIn(".tessera{min-width:0}", self.t)
        self.assertIn(".tessera .stato{grid-column:1/-1;display:flex;flex-wrap:wrap;", self.t)


class PaginaDiUnModulo(unittest.TestCase):
    def setUp(self):
        self.m = funzione(pagina(), "pannelloModulo")

    def test_in_vista_c_e_quello_che_serve_a_chi_amministra(self):
        m = self.m
        in_vista = m.split("const v=voce(l), vt=voce(tecnici);")[1].split('vt("Che cos')[0]
        for voce in ('"Indirizzo', 'v("Versione"', "v(d.nome,d.risposta)", 'v("Famiglia"'):
            self.assertIn(voce, in_vista)
        for voce in ("vt(\"Che cos'è\"", 'vt("Oggi"', 'vt("Da dove viene"', 'vt("Dati nei backup"', 'vt("Segreti"', 'vt("Aggiunto da"'):
            self.assertIn(voce, m)
        self.assertIn('dt.append(el("summary",null,"Dettagli tecnici"));', m)
        self.assertIn("dt.open=tecniciAperti;", m)                     # chiusi finche' qualcuno non li apre
        self.assertNotIn("Dati nelle copie", m)

    def test_non_in_uso_e_una_riga_non_un_riquadro(self):
        self.assertIn('if(fuori)cosaDaFare(k,{tipo:"avviso",titolo:"Non è in uso su questo server.",', self.m)


if __name__ == "__main__":
    unittest.main()
