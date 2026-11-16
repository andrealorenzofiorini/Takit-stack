# Decisioni

Le decisioni prese, con la data e chi le ha prese. Le più recenti in alto. Una decisione superata non si
cancella: si aggiunge quella nuova e si segna la vecchia come superata.

## 16/11/2026

**Il sistema deve essere espandibile con altri moduli in futuro.** (Andrea)
Tradotto in regole: un modulo è una cartella con una scheda, scoperta da sola; può vivere in un'estensione fuori
da questo repository; un'estensione aggiunge e non ridefinisce; un profilo può estenderne un altro; a ogni tappa
il modulo di esempio deve entrare senza modificare lo stack. Vedi
[aggiungere-un-modulo.md](aggiungere-un-modulo.md).

**La licenza è GPL-3.0.** (Andrea, creando il repository)
Come `Takit-admin` e `mesh2tak`.

**Si parte con lo sviluppo di uno stack modulare, in un repository nuovo.** (Andrea)
Motivo: la console di infra-TAK è comoda ma non accetta moduli di terzi.

**Il repository si chiama `takit-stack` ed è privato.** (Andrea)

**`Takit-admin` e `mesh2tak` restano nei loro repository; qui sono richiamati come moduli.** (Andrea)
Motivo: il server takit e i gateway si aggiornano da lì. Si spostano solo quando lo stack nuovo prende il posto
di quello attuale.

**La prima prova si farà più avanti, su un server temporaneo Hetzner.** (Andrea)

**Il server takit in funzione non si tocca.** (Andrea)
Lo stack nuovo nasce e si prova altrove. Il passaggio del server centrale è una decisione separata (tappa 5).

**L'app client per i volontari sarà solo l'app ICARO.** (Andrea)
Condizioni consigliate da Claude, da confermare:
1. il server resta TAK standard, così enti esterni con ATAK o WinTAK possono collegarsi e ICARO resta sostituibile;
2. ATAK e TAK Aware restano la riserva finché ICARO non supera le prove di accettazione e un'esercitazione.

**`identita` e `portale` restano Authentik e TAK Portal.** (proposta di Claude, non contestata)
Motivo: ICARO dipende dal login unico e dagli attributi che TAK Portal scrive sugli utenti. Sono progetti
indipendenti da infra-TAK.

**CalTopo e AryaOS sono accantonati.** (Andrea)

## Ancora da decidere

- Le domande aperte dei profili (vedi [quadro.md](quadro.md)).
- Se CloudTAK resta, ora che ICARO ha la versione Web.
