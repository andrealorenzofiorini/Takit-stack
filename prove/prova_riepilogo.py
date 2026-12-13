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
        # prima il verdetto, poi (11/12/2026) la cordata, le cose da fare, il server e i moduli
        ordine = [r.index("if(giu.length||mancano.length||altri>0)v.append(conti);"), r.index('z.id="cordata"'), r.index('z.id="da-fare"'),
                  r.index('srv.id="server"'), r.index('gruppo("Sistema"')]
        self.assertEqual(ordine, sorted(ordine))
        # dalla piu' urgente: moduli fermi, versioni nuove, riavvio, pezzi non in uso, secondo accesso
        cose = [r.index(x) for x in ("for(const x of giu)cose.push(", "stato.stack.nuove>0){const a=delSistema", "stato.moduli.filter(x=>x.versione&&x.versione.nuova&&eInstallato(x))",
                                     "stato.server.riavvio){const a=delSistema", "filter(x=>x.senza)", "if(acc&&acc.aperto)cose.push(")]
        self.assertEqual(cose, sorted(cose))

    def test_i_riquadri_alti_di_prima_non_ci_sono_piu(self):
        for vecchio in ('Lì c\'è il pulsante \\"Aggiorna lo stack all\'ultima versione\\"', "si aggiorna dalla pagina di ogni modulo, quando vuoi",
                        'el("strong",null,"Il secondo accesso è aperto")', 'k=el("section","carta senza")', "È un modulo aggiuntivo: si mette in uso dalla sua pagina"):
            self.assertNotIn(vecchio, self.t)
        self.assertNotIn('el("div","cartello")', self.riepilogo, "nel Riepilogo gli avvisi sono righe, non cartelli")

    def test_una_versione_nuova_si_installa_dalla_riga_che_la_annuncia(self):
        r = self.riepilogo
        # lo stack: parte subito, come dalla pagina Sistema; se tocca il TAK Server si ferma il pulsante stesso, la prima volta
        self.assertIn('azione:a?{nome:"Aggiorna",classe:"deciso",fai:()=>lancia({modulo:"sistema",azione:a.id},null,a.nome)}:{nome:"Apri",vai:"sistema"}', r)
        # un modulo: chiede conferma li' sotto, poi lancia l'aggiornamento
        self.assertIn('fai:()=>lancia({modulo:m.id,azione:"sistema-aggiorna"},null,"Aggiorna alla "+ver.ultima)', r)
        self.assertIn('conferma:"Aggiornare "+m.nome+" alla "+ver.ultima+"? Si ferma per qualche minuto. Da eseguire quando nessuno lo sta usando."', r)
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
        self.assertIn('azione:stato.diretto?null:{nome:"Disattiva",si:"Sì, disattiva",', r)
        self.assertIn('fai:()=>lancia({},"/api/accesso","Disattiva l\'accesso diretto")', r)
        self.assertIn("per disattivarlo entrare dal login", r)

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
        self.assertIn('if(giu.length)conto(giu.length,"da verificare","errore");', r)        # niente zeri accanto a "tutto a posto"
        self.assertIn('if(altri>0)conto(altri,"non controllati","");', r)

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
        self.assertIn('titolo:"Riavvio del server necessario"', funzione(self.t, "pannelloRiepilogo"))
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
        for voce in ('"Indirizzo', 'v("Versione"', 'v("Famiglia"'):
            self.assertIn(voce, in_vista)
        # i dati scritti all'installazione si danno una volta: stanno tra i dettagli, e si cambiano dalla Manutenzione
        self.assertNotIn("v(d.nome,d.risposta)", in_vista.replace("vt(d.nome,d.risposta)", ""))
        for voce in ("vt(d.nome,d.risposta)", "vt(\"Che cos'è\"", 'vt("Provenienza"', 'vt("Dati nei backup"', 'vt("Segreti"', 'vt("Aggiunto da"'):
            self.assertIn(voce, m)
        # (10/12/2026) via la riga "Oggi": diceva chi faceva quel lavoro sul server da cui lo stack e' nato ("Oggi lo fa
        # infra-TAK."), e in un prodotto per tutti non ha senso
        self.assertNotIn('vt("Oggi"', m)
        self.assertNotIn("m.oggi", m)
        self.assertIn('dt.append(el("summary",null,"Dettagli tecnici"));', m)
        self.assertIn("dt.open=tecniciAperti;", m)                     # chiusi finche' qualcuno non li apre
        self.assertNotIn("Dati nelle copie", m)

    def test_non_in_uso_e_una_riga_non_un_riquadro(self):
        self.assertIn('if(fuori)cosaDaFare(k,{tipo:"avviso",titolo:"Non in uso su questo server",', self.m)

    def test_quello_che_vale_per_ogni_modulo_sta_sotto_manutenzione(self):
        """Riavvia, il registro e il rifare l'installazione ci sono per ogni modulo: in vista restano i pulsanti
        che sono suoi. Sul telefono la pagina del TAK Server era lunga tre schermi e mezzo."""
        m = self.m
        voce = 'const sm=el("summary",null,"Manutenzione");sm.prepend(glifo("attrezzi"));x.append(sm);'
        dentro = m.split(voce)[1].split("k.append(x);")[0]
        for nome in ('"Riavvia"', '"Mostra il registro"', '"Aggiorna l\'installazione"', '"Modifica i dati dell\'installazione"'):
            self.assertIn(nome, dentro)
        # chiusa finche' qualcuno non la apre; aperta da sola quando il modulo non risponde, perche' e' li' che si cerca
        self.assertIn('x.open=manutenzioneAperta||st.tipo==="errore";', m)
        self.assertIn('if(st.tipo!=="errore")manutenzioneAperta=x.open;', m)
        # un modulo spento ha "Riaccendi" in vista, fuori dalla voce chiusa
        fuori = m.split(voce)[0]
        self.assertIn('if(!sis.acceso){const z=el("div","gruppo");riga(z,"Riaccendi",', fuori)


class FraseECordata(unittest.TestCase):
    """(11/12/2026) Il Riepilogo comincia con una frase e con la cordata dei moduli necessari."""

    def setUp(self):
        self.t = pagina()
        self.telefono = self.t[self.t.index("@media (max-width:899px){"):]

    def test_il_verdetto_e_una_frase_in_grande_e_il_titolo_resta_per_chi_ascolta(self):
        t = self.t
        self.assertIn('else{p.append(el("h1","per-chi-ascolta","Riepilogo"));pannelloRiepilogo(p);}', t)
        self.assertIn("h1.per-chi-ascolta{position:absolute;width:1px;height:1px;", t)
        self.assertIn(".verdetto strong{display:block;font-size:clamp(2rem,5vw,3.5rem);", t)
        self.assertIn('.verdetto strong::after{content:"."}', t)
        # niente piu' riquadro con la barra colorata
        self.assertIn(".verdetto::before{content:none}", t)

    def test_un_solo_modulo_fermo_si_chiama_per_nome(self):
        t = self.t
        self.assertIn('else if(giu.length===1){const x=giu[0], come=x.st.testo;', t)
        self.assertIn('come==="Non risponde"?x.m.nome+" non risponde":come==="Da verificare"?x.m.nome+" è da verificare":', t)
        self.assertIn('else if(giu.length){d.append(el("strong",null,giu.length+" moduli da verificare"));', t)
        # e viene prima dei controlli del server, come prima
        self.assertLess(t.index("else if(giu.length===1){"), t.index("else if(gravi.length){"))

    def test_quando_va_tutto_bene_la_frase_dice_quanti_rispondono_e_i_conti_non_la_ripetono(self):
        t = self.t
        self.assertIn('(bene.length===1?"Un modulo risponde":bene.length+" moduli rispondono")+". Ultimo controllo "+quando(stato.generato)+"."', t)
        self.assertIn("if(giu.length||mancano.length||altri>0)v.append(conti);", t)

    def test_un_fatto_della_sorveglianza_si_segna_come_visto_e_non_resta_da_fare(self):
        # (13/12/2026) un riavvio non chiesto restava tra le cose da fare per 24 ore
        t = self.t
        self.assertIn('const daGuardare=()=>(stato.controlli||[]).filter(x=>(x.tipo==="errore"||x.tipo==="avviso")&&!x.visto);', t)
        self.assertIn('x.evento?{nome:"Segna come letto",fai:()=>segnaVisto(x)}:apri,', t)
        self.assertIn('altra:!a&&x.evento?apri:null});}', t)
        self.assertIn('await chiedi("/api/visto",{id:x.id,evento:x.evento});', funzione(t, "segnaVisto"))
        # il secondo pulsante, "Apri", accanto a "Ho visto"
        self.assertIn('if(c.altra&&c.altra.vai){', funzione(t, "cosaDaFare"))
        # nella pagina Sorveglianza resta, con chi l'ha visto
        self.assertIn('x.testo+(x.visto?" Letto"+(x.visto.da?" da "+x.visto.da:"")', funzione(t, "cartaControlli"))

    def test_la_cordata_mette_in_fila_i_moduli_necessari_e_si_spezza_dal_primo_che_non_risponde(self):
        t = self.t
        # (13/12/2026, Andrea: "l'intestazione «la cordata» deve essere cambiata con qualcosa di migliore")
        self.assertIn('const z=el("section");z.id="cordata";z.append(el("h2",null,"Servizi essenziali"));', t)
        self.assertNotIn('"La cordata"', t)
        self.assertIn('g.style.setProperty("--anelli",String(daAvere.length+1));', t)
        self.assertIn('for(const m of daAvere){const st=statoModulo(m), ver=m.versione;', t)
        self.assertIn('if(st.tipo!=="ok")rotta=true;', t)
        self.assertIn('const b=el(vai_a?"button":"div","anello"+(rotta?" rotta":""));', t)
        self.assertIn(".anello.rotta .filo i{height:0;background:none;border-top:3px dashed var(--spento)}", t)
        # ogni anello porta alla pagina del suo modulo, e dice lo stato a parole, non solo con il segno
        self.assertIn('b.addEventListener("click",()=>vai(vai_a,true));', t)
        self.assertIn('s.append(el("span","come "+tipo,come));', t)
        self.assertIn('f.setAttribute("aria-hidden","true")', t)
        # con le schede in errore la cordata non si disegna: restano le tessere
        self.assertIn("if(daAvere.length&&!stato.errori.length){", t)

    def test_in_fondo_alla_cordata_c_e_chi_si_collega(self):
        t = self.t
        self.assertIn('const tak=daAvere.find(m=>m.id==="nucleo-tak"), come=tak?statoModulo(tak).tipo:(rotta?"":"ok");', t)
        self.assertIn('"Telefoni e gateway",come==="ok"?"Operativi":come==="errore"?"Scollegati":"In attesa"', t)

    def test_i_segni_di_stato_sono_solo_pallini(self):
        # (12/12/2026) Andrea: "Lascia solo pallini, niente rombi o triangoli". Verde, giallo, rosso; dove accanto
        # non c'e' la parola (il menu) chi non sta bene ha il pallino piu' grande: si distingue anche senza colore
        t = self.t
        stile = t[:t.index("</style>")]
        self.assertNotIn("clip-path:polygon", stile)
        self.assertIsNone(re.search(r"\.(spia|nodo|segno)[^{}]*\{[^}]*(rotate|clip-path)", stile))
        self.assertIn(".spia{flex:none;width:9px;height:9px;border-radius:50%;background:var(--spento)}", t)
        self.assertIn(".nodo.errore{background:var(--male)}.nodo.avviso{background:var(--avviso)}", t)
        self.assertIn("#menu .spia.ok{width:7px;height:7px;margin:0 2px;box-shadow:none}", t)
        self.assertIn("#menu .spia.errore,#menu .spia.avviso{width:11px;height:11px}", t)
        # i colori restano le variabili del tema: il chiaro e la pagina della rete radio non cambiano
        nuovo = t[t.index("/* ---- (11/12/2026) Il Riepilogo comincia con una frase"):t.index("/* ---- telefono (e tavoletta in piedi)")]
        self.assertIsNone(re.search(r"#[0-9a-fA-F]{3,6}\b", nuovo), "un colore scritto a mano nel pezzo nuovo")

    def test_sul_telefono_la_cordata_sta_in_piedi(self):
        tel = self.telefono
        self.assertIn(".cordata{grid-template-columns:1fr}", tel)
        self.assertIn(".anello{display:flex;align-items:stretch;justify-content:flex-start;gap:12px;min-height:58px;padding:0}", tel)
        self.assertIn(".anello.rotta .filo i{width:0;border-top:0;border-left:3px dashed var(--spento)}", tel)
        # le regole del pezzo nuovo stanno prima di quelle del telefono, che restano le ultime a decidere
        self.assertLess(self.t.index(".cordata{display:grid;"), self.t.index("@media (max-width:899px){"))


class VesteDiTutteLePagine(unittest.TestCase):
    """(11/12/2026) La veste nuova sul resto della console: solo stile, e il carattere dentro lo stack."""

    def setUp(self):
        self.t = pagina()

    def test_l_arancio_resta_ai_pulsanti_che_fanno_partire_qualcosa(self):
        t = self.t
        self.assertIn("#menu button[aria-current=page]{box-shadow:none;font-weight:700}", t)
        self.assertIn(".icona,.glifo{color:var(--testo2)}", t)
        self.assertIn(".glifo{background:none;border-color:transparent}", t)
        # il pacchetto del TAK Server: arancione solo se manca e il modulo e' ancora da installare
        self.assertIn('pk.caricato||eInstallato(m)?"":"primo"', t)
        # il pulsante deciso e' ancora l'unico pieno di arancio
        self.assertIn("button.deciso{background:var(--accento);color:var(--accento-t);border-color:var(--accento);font-weight:650}", t)

    def test_nel_menu_chi_sta_bene_ha_un_punto_piccolo(self):
        self.assertIn("#menu .spia.ok{width:7px;height:7px;margin:0 2px;box-shadow:none}", self.t)

    def test_nella_pagina_di_un_modulo_le_due_colonne_non_sono_riquadri(self):
        t = self.t
        self.assertIn(".due>section.carta{background:none;border:0;border-radius:0;box-shadow:none;padding:0}", t)
        self.assertIn(".testata h1{font-size:clamp(1.9rem,4.2vw,2.9rem);", t)
        # le pillole sotto il nome di un'azione sono scritte; quelle degli indirizzi restano come sono
        self.assertIn(".fila .etichetta{padding:0;border:0;border-radius:0;", t)
        # lo stesso in Aiuto e per la premessa del Catalogo
        self.assertIn(".aiuto>section.carta,#pannello>section.carta.premessa{background:none;border:0;border-radius:0;box-shadow:none;padding:0}", t)
        self.assertIn('const k=el("section","carta premessa");', t)
        self.assertIn("#pannello>h1:not(.per-chi-ascolta){font-size:clamp(1.9rem,4.2vw,2.9rem);", t)
        # quello che chiede attenzione resta un riquadro: le cose da fare e il lavoro in corso
        self.assertIn(".carta{background:var(--carta);border:1px solid var(--bordo);border-radius:var(--raggio);padding:18px 20px}", t)
        self.assertIn("\n#lavoro .carta{border-color:var(--testo2)}\n", t)
        self.assertIn("\n.giro{border-top-color:var(--testo)}\n", t)
        self.assertIn("#lavoro .carta.breve{padding:10px 16px}", t)

    def test_la_veste_nuova_non_scrive_colori_a_mano_e_viene_prima_delle_regole_del_telefono(self):
        t = self.t
        pezzo = t[t.index("/* ---- (11/12/2026) La veste nuova sul resto della console"):t.index("/* ---- telefono (e tavoletta in piedi)")]
        self.assertIsNone(re.search(r"#[0-9a-fA-F]{3,6}\b", re.sub(r"#menu|#lavoro|#pannello", "", pezzo)))

    def test_il_carattere_sta_nello_stack_e_la_pagina_non_carica_niente_da_fuori(self):
        t = self.t
        for nome in c.CARATTERI:
            self.assertIn(f'src:url("/caratteri/{nome}") format("woff2")', t)
            with open(os.path.join(RADICE, "marca", "caratteri", nome), "rb") as f:
                self.assertEqual(f.read(4), b"wOF2", nome)
        self.assertEqual(sorted(c.leggi_caratteri()), sorted(c.CARATTERI))
        self.assertIn('font:15px/1.5 "Atkinson Hyperlegible Next",system-ui,', t)
        self.assertIn('--mono:"Atkinson Hyperlegible Mono",ui-monospace,', t)
        self.assertIsNone(re.search(r"https?://[^\s\"')]*\.(woff2?|ttf|otf|css)", t), "un carattere o uno stile preso da fuori")
        self.assertNotIn("fonts.googleapis", t)
        # la licenza sta accanto ai file (la OFL lo chiede)
        for licenza in ("OFL-AtkinsonHyperlegibleNext.txt", "OFL-AtkinsonHyperlegibleMono.txt"):
            with open(os.path.join(RADICE, "marca", "caratteri", licenza), encoding="utf-8") as f:
                self.assertIn("SIL Open Font License, Version 1.1", f.read())

    def test_nell_anteprima_i_caratteri_stanno_dentro_il_file(self):
        with open(os.path.join(RADICE, "console", "takit_console.py"), encoding="utf-8") as f:
            programma = f.read()
        self.assertIn('pagina = pagina.replace(f"/caratteri/{nome}", "data:font/woff2;base64," + base64.b64encode(dati).decode("ascii"))', programma)
        # dalla console: solo i file dell'elenco, anche prima del login (come l'icona), e il browser li tiene
        self.assertIn('carattere = caratteri.get(u.path[len("/caratteri/"):])', programma)
        self.assertIn('return self._manda(200, carattere, "font/woff2", tieni=GIORNI_DEI_CARATTERI * 86400)', programma)
        self.assertLess(programma.index('if u.path.startswith("/caratteri/"):'), programma.index("utente = self._utente()\n            if not utente:\n                if diretto is not None and u.path in"))
        self.assertIn('self.send_header("Cache-Control", f"public, max-age={tieni}" if tieni else "no-store")', programma)


class IntestazioneFerma(unittest.TestCase):
    """(12/12/2026) Andrea: "l'intestazione con logo e nome takit nella vista da pc non devono sparire con lo
    scrolling". La colonna di sinistra era gia' ferma mentre scorreva la pagina, ma scorreva tutta quando l'elenco
    dei moduli era piu' alto dello schermo (su un portatile da 760 punti: 1036 di colonna, marchio fuori vista)."""

    def setUp(self):
        self.t = pagina()
        inizio = self.t.index("@media (min-width:900px){\n #lato{overflow:hidden}")
        self.computer = self.t[inizio:self.t.index("\n}\n", inizio)]

    def test_sul_computer_scorre_solo_l_elenco_tra_marchio_e_piede(self):
        c = self.computer
        self.assertIn("#lato{overflow:hidden}", c)
        self.assertIn("#lato .marca,#lato .piede{flex:none}", c)
        self.assertIn("#menu{flex:1 1 auto;min-height:0;overflow-y:auto;overscroll-behavior:contain;align-content:start;", c)
        self.assertIn("#lato .marca{padding-bottom:16px;margin-bottom:10px;border-bottom:1px solid var(--bordo)}", c)
        # la colonna resta ferma mentre scorre la pagina, come prima
        self.assertIn("#lato{position:sticky;top:0;height:100vh;", self.t)
        # e viene prima delle regole del telefono, che restano le ultime: li' il menu sale da sotto e scorre tutto
        self.assertLess(self.t.index(self.computer), self.t.index("/* ---- telefono (e tavoletta in piedi)"))

    def test_il_piede_e_in_tre_righe_corte(self):
        # (12/12/2026) Andrea: "vorrei che il piede seppur fermo occupasse meno spazio possibile" (da cinque righe,
        # 158 punti, a due); poi "il tema chiaro e scuro mettilo su una terza linea, sulla prima linea aggiungi
        # un'indicazione migliore per la versione": chi e' entrato e "versione X.Y.Z"; sorgente e licenza; il tema
        t = self.t
        self.assertIn('<div class="piede"><div id="chi"></div><div id="licenza"></div>'
                      '<button type="button" class="piccolo" data-tema>Tema chiaro</button></div></aside>', t)
        self.assertIn(".piede{grid-template-columns:minmax(0,1fr);gap:3px;padding:10px 8px 0;font-size:.78rem;line-height:1.35}", t)
        # il pulsante e' largo quanto la scritta, non quanto la riga
        self.assertIn(".piede button[data-tema]{justify-self:start}", t)
        self.assertNotIn("grid-column:1/-1}", t[t.index(".piede{grid-template-columns"):t.index(".solo-voce{")])
        d = funzione(t, "disegna")
        # la versione si legge come tale; chi legge con la voce sente ancora "Collegato come"
        self.assertIn('const v=el("span","versione","versione "+stato.console);', d)
        self.assertIn('u.append(el("span","solo-voce","Collegato come "));u.append(stato.utente);', d)
        self.assertIn('v.title="Versione dello stack "+stato.console+', d)
        self.assertIn('const lic=document.getElementById("licenza");lic.replaceChildren();', d)
        # sul telefono "Tema chiaro" resta grande da toccare: il pulsante piccolo vale solo sul computer
        self.assertIn(" .piede button[data-tema]{min-height:0;font-size:inherit;line-height:inherit}", self.computer)
        self.assertNotIn(".piede button[data-tema]{min-height:0", t.replace(self.computer, ""))
        # il profilo del server e il codice esatto della versione stanno nella pagina Sistema
        self.assertIn('if(m.id==="sistema")d.append(el("p","tenue",stato.profilo.nome+" · versione dello stack "+stato.console+',
                      funzione(t, "pannelloModulo"))

    def test_la_voce_della_pagina_aperta_si_porta_dove_si_vede(self):
        vai = funzione(self.t, "vai")
        self.assertIn('const voce=document.querySelector(\'#menu [aria-current="page"]\');'
                      'if(voce&&window.matchMedia("(min-width:900px)").matches)voce.scrollIntoView({block:"nearest"});', vai)
        self.assertLess(vai.index("disegna(true);"), vai.index("scrollIntoView"))


class Telefono(unittest.TestCase):
    """Sul telefono la console ha una colonna sola e, dal 12/12/2026, una barra in basso con quattro voci; "Moduli"
    apre il menu intero: le stesse voci del computer, nello stesso ordine. Fino alla alfa.13 c'era una fila di
    linguette da far scorrere di lato; fino all'11/12 un cassetto aperto da un pulsante in alto."""

    def setUp(self):
        self.t = pagina()
        self.telefono = self.t.split("@media (max-width:899px){")[1].split("\n}\n")[0]

    def test_le_linguette_non_ci_sono_piu(self):
        for vecchio in ('id="schede"', "#schede", '"scheda-"+', 'role="tablist"', '"role","tab"'):
            self.assertNotIn(vecchio, self.t)
        self.assertEqual(self.t.count("@media (max-width:899px){"), 1)

    def test_il_menu_si_apre_da_un_pulsante_e_dice_in_che_stato_e(self):
        self.assertIn('<button type="button" id="apri-menu" aria-label="Moduli: apri il menu" aria-controls="lato" aria-expanded="false">', self.t)
        self.assertIn('<div id="velo" hidden></div>', self.t)
        a = funzione(self.t, "apriMenu")
        self.assertIn('document.body.classList.toggle("menu-aperto",aperto);document.getElementById("velo").hidden=!aperto;', a)
        self.assertIn('b.setAttribute("aria-expanded",aperto?"true":"false");b.setAttribute("aria-label",aperto?"Moduli: chiudi il menu":"Moduli: apri il menu");', a)
        # sul computer la colonna c'e' sempre: il cassetto non si apre
        self.assertIn("aperto=aperto&&stretto.matches;", a)
        self.assertIn('const stretto=matchMedia("(max-width:899px)");', self.t)

    def test_chiuso_il_menu_non_si_raggiunge_nemmeno_con_la_tastiera(self):
        a = funzione(self.t, "apriMenu")
        self.assertIn("lato.inert=stretto.matches&&!aperto;", a)
        self.assertIn("transform:translateY(104%);visibility:hidden;", self.telefono)
        self.assertIn("body.menu-aperto #lato{transform:none;visibility:visible;", self.telefono)
        # all'apertura il fuoco va sulla voce della pagina in cui si e'; alla chiusura torna sul pulsante
        self.assertIn("""const qui=lato.querySelector('[aria-current="page"]')||lato.querySelector("button");if(qui)qui.focus();""", a)
        self.assertIn("else if(fuoco)b.focus();", a)

    def test_in_basso_c_e_una_barra_con_le_quattro_pagine_che_servono_di_piu(self):
        # (12/12/2026) Andrea: "procedi con ... il menu in basso per i cellulari"
        t = self.t
        barra = t[t.index('<nav id="barra" aria-label="Pagine principali">'):t.index("</nav>", t.index('<nav id="barra"'))]
        self.assertEqual(re.findall(r"<span>([^<]+)</span>", barra), ["Riepilogo", "Moduli", "Sistema", "Aiuto"])
        self.assertEqual(re.findall(r'data-va="([a-z]+)"', barra), ["stato", "sistema", "aiuto"])
        # il nome che legge il lettore di schermo comincia con la scritta che si vede
        self.assertIn('id="apri-menu" aria-label="Moduli: apri il menu"', barra)
        # sul computer non c'e'; sul telefono sta in basso, sopra il velo, e tiene conto del bordo dello schermo
        self.assertIn("\n#barra{display:none}\n", t)
        self.assertIn("#barra{display:flex;position:fixed;left:0;right:0;bottom:0;z-index:21;padding-bottom:env(safe-area-inset-bottom);", self.telefono)
        self.assertIn("#velo{position:fixed;inset:0;z-index:19;", t)
        # il menu sale da sotto e si ferma sopra la barra: "Moduli" resta li' per chiuderlo
        self.assertIn("#lato{position:fixed;top:auto;left:0;right:0;bottom:calc(62px + env(safe-area-inset-bottom));z-index:20;", self.telefono)
        # la pagina non finisce sotto la barra, e nemmeno l'avviso in basso
        self.assertIn("main{padding:14px 14px calc(110px + env(safe-area-inset-bottom));", self.telefono)
        self.assertIn("#avviso-basso{bottom:calc(74px + env(safe-area-inset-bottom))}", self.telefono)

    def test_la_barra_porta_alle_pagine_e_dice_dove_si_e(self):
        t = self.t
        self.assertIn('for(const b of document.querySelectorAll("#barra [data-va]"))b.addEventListener("click",()=>vai(b.dataset.va,true));', t)
        s = funzione(t, "disegnaSchede")
        self.assertIn('if(id===scheda)b.setAttribute("aria-current","page");else b.removeAttribute("aria-current");', s)
        # una voce che su questo server non ha la sua pagina non si vede
        self.assertIn("b.hidden=!PAGINE_FISSE.includes(id)&&!stato.moduli.some(m=>m.id===id);if(!b.hidden)inBarra.push(id);", s)
        # "Moduli" vale per tutte le altre pagine
        self.assertIn('document.getElementById("apri-menu").classList.toggle("qui",!inBarra.includes(scheda));', s)
        self.assertIn("#barra button[aria-current=page],#barra button.qui,#barra button[aria-expanded=true]{color:var(--testo);font-weight:700}", self.telefono)
        # scegliere una voce della barra chiude il menu, se era aperto
        self.assertIn("const dalMenu=menuAperto();apriMenu(false,false);disegna(true);", funzione(t, "vai"))

    def test_il_menu_si_chiude_scegliendo_toccando_fuori_e_con_esc(self):
        self.assertIn('document.getElementById("velo").addEventListener("click",()=>apriMenu(false,true));', self.t)
        self.assertIn('document.addEventListener("keydown",e=>{if(e.key==="Escape"&&menuAperto())apriMenu(false,true);});', self.t)
        v = funzione(self.t, "vai")
        self.assertIn("const dalMenu=menuAperto();apriMenu(false,false);disegna(true);", v)
        # chi sceglie una pagina riparte dal suo inizio, anche con la tastiera
        self.assertIn('if(fuoco||dalMenu){const p=document.getElementById("pannello");if(p)p.focus({preventScroll:true});}', v)
        self.assertRegex(self.t, r'<div id="pannello"[^>]*tabindex="-1"')
        # girando il telefono, o allargando la finestra, non resta un cassetto aperto a meta'
        self.assertIn('stretto.addEventListener("change",()=>apriMenu(false,false));', self.t)

    def test_se_la_pagina_si_ridisegna_il_posto_nel_menu_non_si_perde(self):
        """La pagina si ridisegna da sola quando lo stato cambia: con il menu aperto il fuoco finiva nel nulla."""
        s = funzione(self.t, "disegnaSchede")
        self.assertIn('aFuoco=menu.contains(document.activeElement)?document.activeElement.id:"";menu.replaceChildren();', s)
        self.assertIn("if(aFuoco){const b=document.getElementById(aFuoco);if(b)b.focus({preventScroll:true});}", s)

    def test_la_spia_in_alto_dice_come_va_tutto(self):
        self.assertIn('<span class="spia" id="spia-cima"></span>', self.t)
        s = funzione(self.t, "disegnaSchede")
        self.assertIn('const come=stato.fermo||tipi.includes("errore")||daGuardare().some(x=>x.tipo==="errore")?"errore":tipi.includes("ok")?"ok":"";', s)
        # il colore non basta: lo dice anche a parole, a chi non vede
        self.assertIn('spia.setAttribute("aria-label",come==="errore"?"Anomalie da verificare":come==="ok"?"Tutti i servizi funzionano":"Nessun modulo controllato");', s)

    def test_quello_che_si_tocca_e_alto_almeno_44_punti(self):
        self.assertIn("button.piccolo{min-height:44px;", self.telefono)
        self.assertIn("#menu button{min-height:44px;", self.telefono)
        self.assertIn("#barra button{flex:1 1 0;min-width:0;min-height:62px;", self.telefono)
        self.assertIn("details>summary{padding:12px 0}", self.telefono)
        # i campi: sotto i 16 punti di carattere il telefono ingrandisce la pagina a ogni tocco
        self.assertIn("body{font-size:16px}", self.telefono)
        self.assertIn(".campi input[type=password],.campi input[type=text]{width:100%;box-sizing:border-box;font:inherit;padding:10px 12px;min-height:44px;", self.t)

    def test_i_moduli_sono_righe_e_la_scheda_e_in_colonna(self):
        self.assertIn(".griglia{grid-template-columns:1fr;gap:8px}", self.telefono)
        self.assertIn(".tessera{display:flex;flex-wrap:wrap;align-items:center;gap:4px 12px;padding:12px 14px;min-height:52px}", self.telefono)
        self.assertIn(".el.voce2{grid-template-columns:1fr;gap:1px}", self.telefono)
        # il nome di un'operazione resta di fianco al suo segno: prima il segno restava solo sulla sua riga
        self.assertIn("details.riga-storia>summary .cosa{flex:1 1 0}", self.telefono)
        # i nomi lunghi nel menu vanno a capo invece di essere tagliati
        self.assertIn("#menu button span.nome{white-space:normal;overflow:visible}", self.telefono)

    def test_la_pagina_tiene_conto_dei_bordi_dello_schermo(self):
        self.assertIn('<meta name="viewport" content="width=device-width, initial-scale=1, viewport-fit=cover">', self.t)
        self.assertIn("padding-top:max(8px,env(safe-area-inset-top));", self.t)
        self.assertIn("main{padding:14px 14px calc(110px + env(safe-area-inset-bottom));", self.telefono)
        self.assertIn('<meta name="theme-color" content="#1e242b">', self.t)
        self.assertIn("""const colore=document.querySelector('meta[name="theme-color"]');if(colore)colore.content=nome==="chiaro"?"#ffffff":"#1e242b";""", self.t)
        # chi ha chiesto meno movimento non vede scorrere il cassetto
        self.assertIn("@media (prefers-reduced-motion:reduce){#lato{transition:none!important}}", self.t)

    def test_anche_la_pagina_del_secondo_accesso_sta_nello_schermo(self):
        self.assertIn('<meta name="viewport" content="width=device-width, initial-scale=1">', c.PAGINA_ACCESSO)
        self.assertIn("min-height:100vh;min-height:100dvh;", c.PAGINA_ACCESSO)
        self.assertIn("main{width:min(92vw,400px);", c.PAGINA_ACCESSO)
        self.assertIn("font:16px/1.5 ", c.PAGINA_ACCESSO)


if __name__ == "__main__":
    unittest.main()
