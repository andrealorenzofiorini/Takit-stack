# La console di infra-TAK: che cosa prendere

Studio del 18/11/2026, sull'archivio `infra-TAK-main.zip` caricato da Andrea (versione `10.4.1-alpha`).
infra-TAK è **AGPL-3.0**. Lo studio e le prime cose prese sono stati fatti senza copiare nulla. Lo stesso
giorno Andrea ha deciso che se ne può prendere anche codice e che tutto lo stack passa ad AGPL-3.0: i pezzi
presi sono elencati in `provenienza.md` ("Codice preso da altri").

## Com'è fatta

- Un solo programma (`app.py`, 119 mila righe, 511 indirizzi), Flask, porta 5001; 31 pagine in `templates/`;
  lo stato sta in file JSON, senza database. La pagina gira come utente senza privilegi e passa i comandi da
  amministratore a un "broker": la stessa divisione della nostra console (chi serve la pagina, chi lavora).
- La pagina principale mostra solo i moduli installati; quelli da installare stanno in un catalogo a parte.
- Ogni modulo ha la sua pagina: stato, comandi, collegamenti per aprirlo, registro dell'installazione.
- Una parte a sé, "Guard Dog", sorveglia e ripara da sola.
- È un prodotto molto più grande del nostro: più sistemi operativi, server separati per il database,
  macchine remote, aggiornamento del sistema operativo. La maggior parte del suo volume serve a quello.

## Le cose buone, una per una

| Che cosa fa infra-TAK | Da noi, prima | Che cosa si è fatto |
|---|---|---|
| Barra del server in cima: processore, memoria, disco, da quanto è acceso; "chi sta usando processore e memoria" | Mancava (il 18/11 il sovraccarico del login si è capito solo dal rapporto) | **Presa (18/11)**: nel Riepilogo, con avviso quando il server è sotto sforzo e l'elenco dei contenitori che lo usano |
| Nella pagina principale solo i moduli installati | Tutti i moduli insieme, anche quelli che non esistono ancora | **Presa**: "In uso su questo server", "Da installare", e in fondo, chiusi, "Non ancora disponibili" |
| Versione e "c'è un aggiornamento" sulla tessera del modulo | Solo dentro la pagina del modulo | **Presa** |
| "Update Now": la console si aggiorna con un pulsante; controlla lo spazio sul disco, un aggiornamento alla volta, si può tornare alla versione di prima | Un comando nel terminale | **Presa**: pulsante "Aggiorna lo stack all'ultima versione" e avviso nel Riepilogo. Senza il ritorno alla versione di prima |
| Avviso "serve un riavvio" dopo gli aggiornamenti di sicurezza; riavvio e spegnimento dalla console, con conferma | Mancava | **Presa**: l'avviso e il riavvio. Lo spegnimento no: un server spento da remoto non si riaccende dalla console |
| Pagina di aiuto: ordine di installazione, ingresso di riserva, comandi di emergenza, diagnostica | Mancava | **Presa**: pagina "Aiuto" |
| Limite ai registri dei contenitori (nomina proprio l'elenco LDAP di Authentik tra quelli che riempiono il disco) | Mancava | **Presa**: 3 parti da 20 MB per contenitore, nei file dei servizi |
| Diagnostica da mandare all'assistenza, con password tolte | C'è dal 18/11 (rapporto) | Idee per dopo: "che cosa è cambiato su questo server", prova dei nomi e delle porte visti da fuori, invio per email |
| Registro dell'operazione in corso che si riaggancia se si ricarica; "solo errori"; "copia" | C'è il testo dell'operazione in corso e la copia | Dopo: "solo errori" |
| L'ultima operazione fallita resta sulla pagina del modulo finché una riesce | C'è | Niente da fare |
| Sorveglianza che ripara: controlli a intervalli, riavvio dopo più fallimenti di fila, protezioni contro i riavvii a catena (attesa dopo l'avvio, pausa dopo ogni riavvio, al massimo 3 al giorno), avvisi solo dopo più fallimenti, pausa degli avvisi durante i lavori, nome del server negli avvisi | Un giro ogni 5 minuti che misura e avvisa per email (da provare); non ripara | **Presa (18/11)**: una scheda può nominare un controllo in più e il suo rimedio; la guardia lo preme da sola, con le stesse protezioni. Il primo è l'elenco del login. Restano: pausa degli avvisi, nome del server negli avvisi |
| Scadenza delle autorità di certificazione con avvisi a scalare (90, 75, 60, 45, 30 giorni, poi ogni giorno) | Mancava | **Presa (18/11), con il suo codice adattato**: pulsante "Controlla le scadenze dei certificati" del TAK Server, premuto anche ogni notte |
| Controllo del disco con soglie, pulizia della cache di Docker quando il disco si riempie | Ora il disco si vede nel Riepilogo; nessuna pulizia | Da fare con la sorveglianza |
| Memoria di scambio da 4 GB | Non c'era; il laboratorio ne era senza | **Presa (18/11, decisione di Andrea)**: la crea `installa.sh` sui server nuovi; sugli altri, il pulsante "Crea la memoria di scambio" |
| Avvio a scaglioni dopo un riavvio (prima il TAK Server, poi gli altri uno alla volta) | Non c'è | Da valutare dopo aver visto un riavvio del laboratorio con tutti i moduli |
| Copie complete dalla console, con ripristino e conferma scritta | Copie verso R2; ripristino da provare | Dopo |
| TAK Server: memoria Java, manutenzione del database, certificati (nuova intermedia, revoca, certificato per un programma con il suo pacchetto), plugin, registro, aggiornamento caricando il pacchetto nuovo | Pacchetto, autorità, certificato dell'amministratore, certificato pubblico | Dopo, cominciando dai certificati (richiesta di Andrea del 16/11) e dall'aggiornamento del pacchetto |
| Striscia con nome e logo dell'ente | Non c'è | Piccola, dopo |

Non prese, perché fuori misura per noi: più sistemi operativi, server separati, aggiornamento del sistema
operativo dalla console, SMS, grafici del disco e della rete, canale "sviluppo", simulatori.

## Quello che infra-TAK sa del login e del TAK Server

Nei commenti del programma c'è l'esperienza di molti server. Riguarda da vicino il guasto del 18/11.

- **Elenco LDAP "cached" con un flusso suo**: è la stessa configurazione della nostra correzione.
- **Durata dei controlli tenuti in memoria**: infra-TAK è partita da 120 secondi ed è passata a un'ora perché
  rifare i controlli caricava Authentik. In più tiene un controllo ogni 5 minuti che prova l'utente di
  servizio e, se non entra, rifà l'avamposto. È la conferma dal campo di quello che si legge nel programma
  dell'avamposto: con una durata, ogni tanto l'utente di servizio resta rifiutato finché l'avamposto non
  riparte. Noi: senza durata, ripartenza verificata a ogni "Aggiorna l'installazione" del login e, dal 18/11,
  il controllo ogni 5 minuti che lo fa ripartire da solo.
- **Passi del flusso**: con `evaluate_on_plan` e `re_evaluate_policies` tutti e due veri, il database di
  Authentik va al massimo anche a riposo. Da noi valgono già i valori giusti; dal 18/11 sono scritti nel file.
- **Un utente nuovo non arriva subito all'elenco**: Authentik non avvisa l'avamposto quando cambia un utente
  o un gruppo; l'avamposto rilegge ogni 5 minuti. Un telefono arruolato subito dopo la creazione dell'utente
  può collegarsi quando l'elenco non lo conosce ancora, e restare senza canali. Da noi l'avamposto rilegge
  ogni minuto e il TAK Server ricontrolla ogni collegamento ogni 60 secondi: al più un paio di minuti.
- **`updateinterval` del TAK Server**: infra-TAK lo considera in millisecondi, come lascia intendere l'esempio
  della guida (`60000`). Il sorgente pubblico 5.7 lo tratta in **secondi** (`X509AuthCodec`: valore per mille;
  `AbstractAuthenticator`: secondi). Anche quello che infra-TAK osserva, cioè che con `30000` il TAK Server
  "non ricontrolla più" un collegamento, torna con i secondi. Il nostro `60` vuol dire 60 secondi. Da
  verificare sul 5.8 quando ci sarà un telefono: nel registro dell'elenco, una domanda al minuto per telefono.
- **Riavviare l'avamposto svuota la sua memoria** e fa rifare tutti i controlli insieme: infra-TAK non lo
  riavvia mai senza motivo. Da noi lo fa solo "Aggiorna l'installazione" del login.
- **Authentik**: tenere gli eventi 30 giorni e i compiti finiti 3 giorni alleggerisce il suo database. Da
  valutare.
- **Docker** non riaccende da solo un contenitore fermato apposta (`unless-stopped`): dopo un aggiornamento
  va controllato che tutto sia acceso.

## Il "Guard Dog", controllo per controllo (19/11/2026)

Richiesta di Andrea: "nella parte di sorveglianza implementa tutti i controlli di guard dog che ha infra-tak e
migliorali se puoi". Letti tutti i file di `scripts/guarddog/` della 10.4.1-alpha. Da noi tutto gira in
contenitori e su un server solo: alcuni controlli cambiano forma, altri non hanno niente da guardare.

| Controllo di infra-TAK | Da noi |
|---|---|
| Porta 8089 (5 fallimenti, poi riavvio) | **C'era** (controllo del TAK Server). **Aggiunto**: riavvio dopo tre giri |
| I programmi Java del TAK Server | **Preso**: controllo in più del TAK Server (config, messaging, api) |
| OutOfMemoryError nei registri | **Preso e cambiato**: si guardano solo le righe nuove, così un errore vecchio non fa ripartire due volte (infra-TAK sposta il registro) |
| PostgreSQL acceso | **Preso**: nel controllo in più del TAK Server, e nel controllo dei contenitori |
| Grandezza del database (25 / 40 GB) | **Preso**: pulsante di ogni notte |
| Pulizia automatica (VACUUM ANALYZE sopra un milione di righe morte) | **Preso**: stesso pulsante |
| Rete (ping, poi TCP) | **Preso**, solo TCP: il ping su molti fornitori è chiuso |
| Disco 80 / 90% | **Preso**. **In più**: posti per i file, previsione dei giorni al pieno |
| Pulizia degli avanzi di Docker e del diario | **Preso e ristretto**: non toglie mai un'immagine con un nome |
| Memoria di scambio piena | **Preso** l'avviso. **Non preso** lo svuotamento automatico (`swapoff`): con poca memoria può fermare il server |
| Lentezza del disco | **Preso**, più leggero: 48 scritture da 4 KB a ogni giro invece di 10 MB ogni quarto d'ora |
| Riavvio non chiesto, classificato dal diario | **Preso**, con tre esiti (chiesto, da fuori, non ordinato) |
| Authentik: pagina e LDAP, riavvio, attesa se il server è sotto sforzo | **C'era** (pagina, LDAP con rimedio). **Aggiunto**: riavvio dopo tre giri, mai sotto sforzo |
| TAK Portal: tutti i servizi del progetto | **Preso**: controllo dei contenitori (il lavoratore fermo dietro la pagina che risponde) |
| Certificato pubblico, autorità di certificazione | **C'erano** (pulsanti di ogni notte) |
| Aggiornamenti disponibili | **C'era** (controllo di ogni mattina) |
| Pausa degli avvisi durante i lavori | **Presa**: due ore, al massimo quattro; alla fine una email sola |
| Indirizzo `/health` per chi sorveglia da fuori | **C'è l'equivalente**: il campanello (lo stack chiama fuori quando va tutto bene), senza pagine pubbliche |
| Memoria finita letta nei registri di Java | **In più da noi**: i processi fermati dal sistema, letti dal suo contatore; i contenitori che ripartono di continuo; l'orologio |

Non presi, e perché:

- **Cancellazione a pezzi dei dati scaduti** (`tak-retention-guard.sh`) e **compattazione con pg_repack**:
  cancellano righe e installano un'estensione nel database ufficiale. Senza un database vero su cui provarli
  non si scrivono. Il database del laboratorio è di pochi MB.
- **Sessioni senza gruppi e tempeste di collegamenti** (`tak-session-watch.sh`): è il controllo più utile che
  resta (telefoni collegati ma senza canali, che è proprio il guasto di un elenco LDAP fermo). Chiede al TAK
  Server l'elenco di chi è collegato: va scritto e provato con dei telefoni collegati. **Da fare con l'app di
  ICARO.**
- **Porta 8089 chiusa durante l'avvio** (`tak-client-gate.sh`): mette mano al firewall e, se sbaglia, chiude
  fuori tutti i telefoni. Serve a impianti con centinaia di radio.
- **Avvio a scaglioni**: il riavvio del laboratorio è tornato su da solo in un minuto.
- **Versione di Java**: il nostro TAK Server usa il Java della sua immagine ufficiale, che il server non può
  cambiare.
- **Pulizia del registro dei compiti di Authentik**: cancella righe dal database di Authentik. Da valutare
  guardando quanto cresce.
- Database su un secondo server, MediaMTX, CloudTAK, Node-RED, federazione, ripetitori, SMS, grafici: moduli e
  impianti che qui non ci sono. Quando arriveranno i moduli (flussi, mappa nel browser), il riavvio dopo tre
  giri e il controllo dei contenitori valgono per loro senza scrivere altro.

## In che ordine il resto

Fatti il 18/11: il rimedio automatico per l'elenco del login e gli avvisi di scadenza dei certificati.

1. *(fatto il 19/11)* Soglie del disco negli avvisi; un'email quando la guardia preme un rimedio o una notte dà un avviso.
2. *(19/11: fatto il certificato per un programma; restano nuova intermedia e revoca, che non si disfano e
   aspettano una prova in laboratorio)* Certificati del TAK Server dalla console (nuova intermedia, revoca, certificato per un programma): è il
   pezzo dove conviene di più partire dal codice di infra-TAK, perché la procedura è delicata.
3. Aggiornamento del pacchetto di TAK Server.
4. "Solo errori" nei registri; "che cosa è cambiato" nel rapporto.
