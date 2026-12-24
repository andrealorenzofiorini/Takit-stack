# Decisioni

Le decisioni prese, con la data e chi le ha prese. Le più recenti in alto. Una decisione superata non si
cancella: si aggiunge quella nuova e si segna la vecchia come superata.

## 16/11/2026

**Il sistema deve essere espandibile con altri moduli in futuro.** (Andrea)
Tradotto in regole: un modulo è una cartella con una scheda, scoperta da sola; può vivere in un'estensione fuori
da questo repository; un'estensione aggiunge e non ridefinisce; un profilo può estenderne un altro; a ogni tappa
il modulo di esempio deve entrare senza modificare lo stack. Vedi
[aggiungere-un-modulo.md](aggiungere-un-modulo.md).

**La licenza è GPL-3.0.** (Andrea, creando il repository) **Superata il 18/11/2026: tutto lo stack è AGPL-3.0, vedi più sotto.**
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

**La console nuova si scrive qui, partendo da quella di `Takit-admin`.** (Claude, tappa 2)
Motivo: quella di `Takit-admin` è in servizio sul server di oggi e non si tocca. Questa legge le schede dei
moduli invece di un elenco fisso. Stesso autore e stessa licenza, quindi il codice si può riusare.

**Il formato 2 delle schede aggiunge i pulsanti (`azioni`) e la pagina propria (`pagina`).** (Claude)
Le schede di formato 1 restano valide e non vanno riscritte. I servizi (`servizi`) arriveranno con il formato 3.

**Un pulsante è solo un file `.sh` nella cartella del suo modulo, con argomenti fissi.** (Claude)
Motivo: gira come amministratore. Dalla pagina non arriva mai testo libero; con le schede sbagliate la console
si ferma del tutto invece di lanciare qualcosa su una mappa incoerente.

**Installare un'estensione vuol dire fidarsi di chi l'ha scritta.** (Claude, da tenere presente)
I suoi pulsanti girano come amministratore. I controlli proteggono dagli errori e dalla pagina, non da
un'estensione in malafede.

**Quali estensioni carica un server lo dice il file dell'impianto.** (Claude, provvisoria)
Insieme al profilo e al dominio. Da confermare quando arriva il motore (tappa 1), che dovrà leggere lo stesso file.

**L'ingresso usa la rete del server e ogni modulo apre le sue pagine solo su 127.0.0.1.** (Claude, tappa 1)
Motivo: così l'ingresso, la sorveglianza e la console (che non sta in Docker) raggiungono tutti i moduli allo
stesso modo, e nessuna pagina è raggiungibile da fuori senza passare dall'ingresso.

**Un modulo è dato per caduto dopo due giri di sorveglianza falliti di fila.** (Claude)
Motivo: un singolo intoppo non deve mandare un'email. L'avviso parte quando cade e quando torna, non a ogni giro.

**Una copia a cui manca anche un solo dato dichiarato è "incompleta" e lo dice con un'email.** (Claude)
Viene tenuta lo stesso. Un dato che la scheda dichiara senza dire dove sta conta come mancante.

**I segreti stanno in un file a parte, mai nelle schede né nel file dell'impianto.** (Claude)
Quelli che si possono inventare li crea il motore, una volta sola; quelli che vengono da fuori (posta, archivio
delle copie) li scrive l'amministratore. La chiave che cifra le copie va conservata anche fuori dal server.

**I servizi di TAK Server e del portale non si scrivono alla cieca.** (Claude)
Motivo: dipendono dal pacchetto ufficiale e da collegamenti che vanno visti funzionare. Si scrivono in laboratorio.

**Ogni modulo si installa, si spegne e si riavvia da solo, dalla console.** (Andrea, 16/11/2026)
La console rispetta l'ordine delle dipendenze scritto nelle schede. Chieste anche, e ancora da fare: il
controllo automatico degli aggiornamenti di ogni modulo, il caricamento del pacchetto di tak.gov dalla console,
l'installazione di tutto a partire dalla console.

**Il primo giorno si entra nella console da un secondo accesso con password, che non si chiude da solo.** (Andrea)
Resta aperto finché l'amministratore non lo chiude dalla console. Aggiunta di Claude: si chiude solo entrando
dal login, così chi lo chiude non resta fuori; finché è aperto il Riepilogo lo ricorda.

**La password del secondo accesso la sceglie l'amministratore, al primo lancio del comando di installazione.** (Andrea)
Scritta due volte nel terminale, mai mostrata. Aggiunta di Claude: almeno 12 caratteri e niente di ovvio, perché
una password scelta è più debole di una casuale.

**Un solo comando nel terminale, `installa.sh`; tutto il resto dalla console.** (Andrea, con la precisazione di Claude)
La console non può installare se stessa: quel comando mette Docker e la console sul server e apre il secondo
accesso. Da lì in poi si lavora dal browser.

**Gli aggiornamenti non si installano da soli.** (Andrea)
La console controlla e avvisa; installa l'amministratore, con un pulsante. Motivo: un aggiornamento che parte
da solo durante un intervento può lasciare senza server.

## 17/11/2026

**I dati dell'autorità radice e dell'intermedia si chiedono durante l'installazione, e si segue la guida di TAK.** (Andrea)
"Installa TAK Server" chiede prima paese, regione, città, organizzazione, unità, nome della radice e nome
dell'intermedia. Autorità e certificati si creano con i comandi della guida ufficiale (TAK Server Configuration
Guide, Appendici B e C) e con gli script del pacchetto così come sono: `makeRootCa.sh`, `makeCert.sh ca <nome>`,
`makeCert.sh server takserver`, `makeCert.sh client admin`.

Dove la guida non è esplicita, le scelte fatte (Claude):
- alla domanda di `makeCert.sh ca` "le prossime firme le fa questa autorità?" si risponde sì: server,
  amministratore e dispositivi sono firmati dall'intermedia, come sul server takit di oggi;
- il server si fida del deposito dell'intermedia (`truststore-<nome>.jks`); la firma all'arruolamento usa
  `<nome>-signing.jks`, come dice l'Appendice C;
- i certificati chiesti dai dispositivi valgono 730 giorni, come quelli fatti da `makeCert.sh` (l'esempio della
  guida dice 30, che è un valore di esempio);
- non si crea il certificato di prova `user`: con l'arruolamento ogni dispositivo chiede il suo;
- la durata dell'intermedia resta quella dello script ufficiale, 2 anni (vedi sotto).

**L'autorità intermedia dura 2 anni, come da script ufficiale.** (Andrea, 17/11/2026)
Claude aveva proposto di allungarla, perché alla scadenza tutti i dispositivi rifanno l'arruolamento; farlo
voleva dire modificare lo script del pacchetto. Andrea ha scelto di restare sulla guida. Conseguenza da
gestire: la scadenza dell'intermedia va sorvegliata e il rinnovo preparato per tempo. La console non avvisa
ancora: è da fare.

**Le pagine protette dal login si dichiarano ad Authentik con un file scritto dal motore.** (Claude)
Niente passi a mano nella pagina di amministrazione di Authentik: il motore scrive un "blueprint" dalle stesse
schede da cui scrive il file dell'ingresso, e Authentik lo applica da solo. Le pagine `login-amministratori`
sono legate al gruppo `authentik Admins`. Nomi dei modelli e dei campi controllati sul sorgente e sullo schema
ufficiale di Authentik 2026.8.3; Authentik in questa sessione non si può accendere, quindi la prima prova vera
è in laboratorio.

**Il certificato dell'amministratore del TAK Server si consegna dalla console, con una password scelta lì.** (Claude, proposta ad Andrea senza obiezioni)
Il certificato vero resta sul server, protetto da un segreto che non esce. Il pulsante ne prepara una copia
protetta dalla password che l'amministratore sceglie in quel momento, scaricabile una volta sola entro 15
minuti. L'alternativa scartata era una password creata dalla console e mostrata una volta: meno da scrivere, ma
da copiare dallo schermo. La scelta è coerente con quella fatta per il secondo accesso.

**La copia consegnata usa la cifratura 3DES, non quella più recente di openssl.** (Claude)
È quella che importano tutti i sistemi e tutti i browser. Quella più recente viene rifiutata da alcuni con
"password sbagliata" anche quando è giusta, e un amministratore non ha modo di capire perché.

**Il controllo di salute del database del TAK Server è ridotto alla sola risposta del database.** (Claude)
Quello ufficiale verifica anche una lista di file, e nell'immagine costruita dal pacchetto 5.8-RELEASE-103 uno
di quei file non esiste: il contenitore risultava "non sano" anche se lavorava. Il controllo del server resta
quello ufficiale, e passa. Da rivedere a ogni pacchetto nuovo.

**Le immagini del TAK Server si costruiscono solo con BuildKit.** (Claude)
I file di costruzione del pacchetto sono scritti per quello. Con il costruttore vecchio di Docker il database
non nasce. `installa.sh` mette `docker-buildx`.

**Let's Encrypt ovunque arrivi un browser o un telefono per la prima volta; mai dove ci si riconosce con i certificati.** (Andrea ha chiesto Let's Encrypt per tutti; i limiti li mette la guida ufficiale, Appendice E)
Console, login e ogni pagina che passa dall'ingresso hanno già il certificato pubblico. Il TAK Server lo riceve
sulla porta dell'arruolamento (8446), e solo lì: è il "Quick Connect" della guida, con cui un telefono si
arruola senza ricevere prima nessun file. Sulle porte 8089 (dispositivi) e 8443 (amministrazione con il
certificato) resta l'autorità privata creata all'installazione: la guida dice che un certificato pubblico lì
non va mai messo, perché toglierebbe la garanzia che dall'altra parte ci sia proprio questo server. Quindi il
browser dell'amministratore, sulla 8443, continuerà a mostrare l'avviso finché non gli si dà la radice.

**Il certificato pubblico lo ottiene l'ingresso; il TAK Server ne riceve una copia.** (Claude)
Caddy lo chiede e lo rinnova già per tutti i nomi: un secondo programma che parla con Let's Encrypt sarebbe un
doppione e si contenderebbe la porta 80. Una scheda dichiara `certificato_pubblico` su un suo nome, il motore
aggiunge il nome al file dell'ingresso, e il modulo trova il certificato in una cartella. Il modulo del TAK
Server lo converte nel deposito che vuole la guida (`letsencrypt-server-cert.jks`) con lo strumento di Java
preso da una delle sue immagini, e lo scrive sul connettore 8446. Il TAK Server riparte solo quando il
certificato è cambiato davvero.

**Il certificato del server porta il nome vero, `takserver.<dominio>`, non il nome d'esempio della guida.** (Claude)
Il comando è quello della guida, `./makeCert.sh server <nome>`; la guida come nome scrive `takserver`. Con il
nome vero il certificato va bene sia ai programmi che controllano che nome e indirizzo coincidano, sia a
quelli che non lo controllano; con `takserver` solo ai secondi. Non ho trovato scritto da nessuna parte quali
versioni di ATAK e iTAK lo controllino sulla porta 8089: è una prudenza, non un obbligo dimostrato. Costo: sul
server di prova, installato prima, i certificati vanno rifatti una volta.

**In attesa degli utenti presi dal login, un utente di prova si crea con il comando della guida.** (Claude)
`UserManager.jar usermod -p`, da un pulsante della console che chiede nome e password. Serve a provare
l'arruolamento di un telefono prima di aver collegato il TAK Server ad Authentik. Quando gli utenti arriveranno
dal login il pulsante andrà tolto o tenuto solo per i casi d'emergenza: da decidere allora.

**Dopo un rinnovo del certificato pubblico il TAK Server riparte da solo, di notte.** (Andrea, 17/11, su consiglio di Claude)
L'ingresso rinnova il certificato da solo, ma il TAK Server lo rilegge solo ripartendo: due o tre minuti in cui
i dispositivi si scollegano e poi rientrano. L'alternativa era un avviso e un pulsante da premere a mano. Con il
riavvio automatico un certificato scaduto non può bloccare l'arruolamento dei telefoni nuovi proprio quando
servono; il prezzo è un riavvio di notte, circa ogni due mesi, anche se in quel momento c'è un intervento.

**Quello che lo stack fa da solo di notte è un pulsante della scheda, non un meccanismo a parte.** (Claude)
Un'azione con `ogni_notte: true` è un pulsante normale, che l'amministratore può premere quando vuole, e che
in più lo stack preme da solo ogni notte alle 4:30, dopo la copia di sicurezza. Passa dalla stessa coda e
dagli stessi controlli di ogni altro pulsante. Di notte, se non c'era niente da fare, non lascia traccia:
nella console restano solo le notti in cui è successo qualcosa o qualcosa è andato storto. Il primo a usarlo
è "Aggiorna il certificato pubblico dell'arruolamento" del TAK Server, che di notte fa rumore anche quando il
certificato sta per scadere e l'ingresso non l'ha rinnovato.

**Per aggiornare lo stack su un server c'è un comando solo, `aggiorna.sh`.** (Claude)
Prima erano due comandi scritti a mano, che non rimettevano a posto i servizi di sistema: un servizio nuovo
(come il giro di notte) non sarebbe mai partito. `aggiorna.sh` scarica la versione nuova, installa i servizi
di sistema, riavvia la console. Non tocca moduli, dati, segreti, password. Con l'occasione `installa.sh` non
riscrive più il file dell'ingresso e quello del login: rilanciato su un server già in uso avrebbe pubblicato
gli indirizzi di moduli non installati.

**La prova dei telefoni si fa quando tutta la parte della console è finita.** (Andrea, 17/11)
Prima si completano utenti dal login e portale, poi si arruola un telefono una volta sola, con il percorso
vero. Fino ad allora il certificato pubblico sulla porta 8446 è confermato solo dal browser (lucchetto senza
avvisi), non da un telefono.

**Gli utenti del TAK Server sono quelli del login: il TAK Server li legge da un elenco (LDAP).** (Claude, seguendo la guida ufficiale, 9.6 e 9.7.2)
È il modo che la guida prevede per avere utenti e gruppi in un posto solo. Authentik offre l'elenco con il
suo "avamposto LDAP"; il TAK Server lo legge con un utente di servizio, come chiede la guida. I gruppi di
Authentik il cui nome inizia con `tak_` diventano canali (senza il `tak_`).

**La configurazione dell'elenco nel TAK Server è quella che documenta TAK Portal, uguale.** (Claude, 17/11, dopo lo studio chiesto da Andrea)
La guida ufficiale dice che cosa serve ma non dà i valori per Authentik. TAK Portal li documenta e ci conta
per due cose: leggere e cambiare i canali accesi di chi è collegato (memoria dei gruppi) e far valere la
revoca di un certificato (controllo dei revocati). Il server takit di oggi, installato da infra-TAK, non è
stato letto: lo si confronterà quando serve, senza toccarlo. Quindi si scrivono
quelli, compreso il nome dell'utente di servizio (`adm_ldapservice`), e non una variante nostra. L'unica
differenza è l'indirizzo dell'elenco, che dentro lo stack è il nome di un contenitore. Resta fuori il gruppo
degli amministratori del TAK Server (`adminGroup`): la configurazione di TAK Portal non lo prevede e
l'amministratore entra con il certificato.

**L'avamposto LDAP lo accende lo stack, non Authentik.** (Claude)
Authentik lo accenderebbe da solo, ma solo ricevendo in mano Docker, cioè il controllo di tutto il server, e
Authentik è il programma più esposto a Internet dello stack. La sua documentazione prevede anche l'altro
modo: il contenitore lo accende chi gestisce il server e ad Authentik si dà la chiave con cui riconoscerlo.
Il file dell'elenco (un "blueprint") crea fornitore, applicazione, utente di servizio, avamposto e chiave; le
due cose segrete Authentik le legge dal suo ambiente. L'avamposto non apre porte sul server: lo raggiungono
solo gli altri contenitori dello stack.

**Utenti e gruppi li gestisce TAK Portal, e solo lui.** (Andrea, 17/11)
È il modulo deputato: crea gli utenti con l'agenzia e gli attributi che ICARO legge, e i gruppi con il loro
modello. Un secondo modo di creare utenti produrrebbe utenti a metà. Per questo il pulsante "Crea o cambia un
utente" scritto il 17/11 nella pagina del login è stato tolto prima di arrivare su un server. Nella pagina
del login resta solo il controllo dell'elenco. Chi non sa usare le pagine di Authentik non deve averne
bisogno: quello che serve si fa dal portale o dalla console.

**Dove c'è il login, il pulsante dell'utente di prova non crea più utenti.** (Claude)
Con `default="ldap"` nome e password si controllano sull'elenco: un utente scritto nel file del TAK Server non
entrerebbe. Il pulsante resta per i server senza login, e dove il login c'è dice che utenti e gruppi li
gestisce il portale.

## 18/11/2026

**TAK Portal si installa fermo su una versione; le versioni nuove si controllano da sole e si installano solo quando lo autorizza l'amministratore.** (Andrea)
TAK Portal pubblica versioni nuove più volte a settimana. Lo stack guarda ogni giorno se ne è uscita una e lo
mostra nella console; non installa nulla. Si passa alla versione nuova solo con il pulsante "Aggiorna alla
versione nuova". È la regola che vale già per tutti i moduli, applicata a un modulo che non si scarica pronto
ma si costruisce sul server.

**Una versione nuova che si accende in un altro modo non si installa, nemmeno se autorizzata.** (Claude)
Il file dei servizi del modulo ricalca quello ufficiale di TAK Portal. Se una versione nuova porta un file
ufficiale diverso (un servizio in più, un comando cambiato), accenderla alla vecchia maniera può lasciare il
portale a metà. Lo stack se ne accorge confrontando un'impronta, si ferma prima di toccare qualunque cosa e
dice di aggiornare prima lo stack. Chi autorizza non deve sapere leggere un file dei servizi.

**Prima di cambiare versione si mettono da parte database e impostazioni del portale.** (Claude)
Una versione nuova può cambiare la forma del database: senza la copia non si torna a quella di prima. Se la
copia non riesce, la versione non cambia. Tornare indietro, oggi, si fa a mano.

**Sotto il numero di una versione deve esserci sempre lo stesso codice.** (Claude)
Su GitHub il nome di una versione si può spostare su un altro codice. Per la versione provata con lo stack il
codice atteso è scritto nel modulo; per una versione autorizzata dopo, viene annotato la prima volta. Se
cambia, non si installa.

**Il portale parla con il TAK Server con un certificato suo, non con quello dell'amministratore.** (Claude)
`takit-servizi`: stesso script ufficiale, stessa registrazione come amministratore, ma un nome suo (nel
registro del TAK Server si distingue chi ha fatto che cosa, e se ne può revocare uno senza toccare l'altro) e
una password sua (il portale non riceve quella dei certificati del TAK Server).

**La chiave del portale verso il login è una chiave di amministratore.** (Claude, detto ad Andrea)
TAK Portal crea utenti, gruppi, password e chiavi personali di altri utenti: la sua documentazione chiede una
chiave di amministratore di Authentik, e restringerla a mano vorrebbe dire rincorrere ogni sua versione.
Conseguenza da sapere: chi compromette il portale ha in mano gli utenti di tutto. La chiave appartiene a un
utente di servizio che non può entrare da nessuna pagina.

**Chi amministra il portale: il gruppo `authentik Admins`. Niente accesso SSH del portale al server.** (Claude, proposte dette ad Andrea il 17/11 e non contestate)
Il gruppo è una voce delle impostazioni di TAK Portal: lo stack la scrive solo se è vuota, poi resta di chi
amministra il portale. Vuota non la lascia mai, perché per TAK Portal un gruppo vuoto vuol dire "tutti quelli
che sono entrati".

**L'elenco di utenti e gruppi risponde dalla memoria; i controlli di nome e password restano buoni finché l'elenco non riparte.** (Claude, dopo il sovraccarico del 18/11)
Il TAK Server interroga l'elenco a ogni domanda che riceve con un certificato. Se l'elenco chiede ad
Authentik ogni volta, con il portale acceso Authentik non regge: è successo in laboratorio. Dalla memoria
regge, e il TAK Server non dipende più da Authentik a ogni domanda. Il prezzo: utenti e gruppi
cambiati arrivano al TAK Server entro un minuto (non subito); una password cambiata, o una chiave di
arruolamento scaduta ma già usata una volta, per l'elenco restano buone finché l'elenco non riparte. Una
scadenza breve sarebbe più stretta, ma nell'avamposto di Authentik di oggi rischia di lasciare rifiutato
l'utente di servizio, cioè tutto il TAK Server, a ogni guasto momentaneo di Authentik: tra le due, questa.
L'elenco riparte a ogni "Aggiorna l'installazione" del login, a ogni riavvio del login e del server.

**Dalla console di infra-TAK si prendono le idee che servono, scritte da capo.** (Andrea ha chiesto di
studiarla, 18/11; le scelte sono di Claude)
Prese subito: il server nel Riepilogo (processori, memoria, disco, chi lo usa), i moduli in uso separati da
quelli da installare, la versione sulle tessere, il pulsante che aggiorna lo stack senza terminale, il
riavvio del server dalla console, la pagina di aiuto, il limite ai registri dei contenitori. Non preso lo
spegnimento del server: da remoto non lo si riaccende. Il resto, in ordine, è in `studio-infra-tak.md`.

**Da infra-TAK si può prendere anche del codice, dichiarando da dove viene.** (Andrea, 18/11)
Il progetto sarà pubblicato, quindi la licenza AGPL-3.0 di infra-TAK non è un ostacolo. Vero, con una
precisazione di Claude: dichiarare la provenienza non basta, valgono le condizioni della licenza (il pezzo
resta AGPL-3.0, va segnato nel file e in `provenienza.md`, e la console deve offrire il sorgente a chi la
usa). La regola scritta prima, "copiare obbligherebbe a cambiare licenza", era più severa del necessario: le
due licenze possono convivere. Si copia dove un pezzo è delicato e già provato sul campo (per esempio la
rotazione delle autorità di certificazione); dove è piccolo si continua a scrivere da capo, perché il
programma di infra-TAK è costruito attorno a un impianto diverso dal nostro e quasi nulla si incolla così
com'è.

**Tutto lo stack passa ad AGPL-3.0.** (Andrea, 18/11)
Una licenza sola, la stessa di infra-TAK e di TAK Portal: si può riusarne il codice senza tenere il conto
file per file. Chi modifica lo stack e lo fa usare ad altri deve offrire loro il sorgente della sua versione;
per questo la console porta in ogni pagina il collegamento "Sorgente". Fino al 18/11 la licenza era GPL-3.0
(prima decisione di questo file). `Takit-admin` e `mesh2tak` restano GPL-3.0 nei loro repository.

**La sorveglianza può anche riparare, con un freno.** (Claude, sull'esempio del "Guard Dog" di infra-TAK)
Una scheda può dire quale pulsante è il rimedio a un suo controllo (formato 6). Lo stack lo preme da solo
dopo due giri andati male, e mai: a server appena acceso, a meno di un quarto d'ora dal rimedio precedente,
più di tre volte in un giorno, o mentre la console sta lavorando. Oltre, serve una persona: un rimedio che
non rimedia non va ripetuto all'infinito. Il primo è l'elenco di utenti e gruppi del login.

**Le scadenze dei certificati del TAK Server si guardano ogni notte.** (Claude; la regola degli avvisi è
presa da infra-TAK)
Avviso a 90, 75, 60 e 45 giorni, poi ogni giorno sotto i 30, quando diventa un errore e resta in rosso nella
console. Vale per le due autorità, il certificato del server, quello dell'amministratore e quello dei moduli.

**Il server ha una memoria di scambio da 4 GB.** (Andrea, 18/11, su consiglio di Claude)
Su un server da 8 GB con TAK Server, login e portale è la rete di sicurezza contro i picchi: senza, quando
la memoria finisce il sistema ferma di colpo un programma. La crea `installa.sh` su un server nuovo e, su uno
già in uso, il pulsante "Crea la memoria di scambio" della pagina Sistema (allora "Console takit"). Il sistema la usa solo
quando serve davvero (`vm.swappiness=10`): con la regola di fabbrica sposterebbe sul disco anche pezzi del
TAK Server che stanno solo aspettando.

**I registri dei contenitori hanno un limite: tre parti da 20 MB ciascuno.** (Claude)
Senza limite Docker li tiene per sempre, e l'elenco del login scrive una riga per ogni domanda del TAK
Server. Costa che i contenitori vengono ricreati al primo "Aggiorna l'installazione" di ogni modulo.

**L'elenco controlla nome e password con un flusso suo, che un browser non può usare.** (Claude)
Non ha il secondo fattore e non deve averlo (il TAK Server non saprebbe rispondere): per questo è riservato
agli avamposti di Authentik, e quello che si aggiungerà al flusso delle pagine non lo tocca.

**Il portale non si accende se l'elenco lavora nel modo lento.** (Claude)
È la condizione che ha fermato il laboratorio. Meglio un portale che dice perché non parte.

**La prova con un telefono aspetta l'app di ICARO.** (Andrea, 18/11 sera)
L'app scelta per i volontari è quella che sta sviluppando il gestore di ICARO: provare adesso con iTAK o ATAK
vorrebbe dire provare un'app che non sarà quella usata. Intanto si va avanti con lo sviluppo.

**L'arruolamento si prova dal server, senza telefono.** (Claude, 18/11 sera; detto ad Andrea)
Aspettare l'app lasciava senza prova l'ultimo anello: il TAK Server che accetta nome e password di un utente
del portale, gli firma il certificato e gli dà i suoi canali. Quelle sono tre domande precise, e le può fare
la console al posto del telefono (pulsante "Prova l'arruolamento di un utente"). Quando l'app di ICARO
arriverà, se qualcosa non va si saprà subito se è il server o l'app. Non sostituisce la prova con l'app: non
dice niente della mappa, della posizione, di come l'app tiene il collegamento.

**Il certificato di prova si toglie, non si revoca.** (Claude)
Revocare un certificato fa girare uno script del TAK Server che cambia i file dell'autorità. Per una prova non
si toccano: la chiave del certificato di prova viene cancellata appena finito, e un certificato senza chiave
non può essere usato da nessuno.

## 19/11/2026

**La posta si imposta dalla console, e prima di salvare si prova.** (Claude)
Fin qui server, mittente e destinatari stavano nel file dell'impianto e nome utente e chiave nel file dei
segreti: due file da scrivere a mano sul server. Ora c'è un pulsante. Manda un'email di prova con i dati nuovi
e salva solo se parte: un errore di battitura non deve togliere una posta che funzionava, perché da quel
momento gli avvisi non arriverebbero più e nessuno lo saprebbe.

**Lo stack scrive per posta quando fa una cosa da solo.** (Claude; "procedi" di Andrea il 18/11 notte)
Un rimedio premuto dalla guardia, un pulsante del giro di notte che ha qualcosa da dire, la guardia che si
ferma perché il rimedio non basta. Prima si vedevano solo aprendo la console. Un'email per fatto, con le
righe "In breve" del risultato: niente riassunti di giornata, che arrivano quando il fatto è vecchio.

**Un segreto scritto da una persona può contenere solo caratteri innocui.** (Claude)
Il file dei segreti è lo stesso che Docker legge per tutti i moduli. Una chiave con una virgoletta o un
dollaro, scritta lì dentro, fermerebbe l'accensione di tutto. Le chiavi dei fornitori di posta sono fatte di
lettere, cifre e trattini; a chi ne ha una diversa la console dice di farsene dare una fatta apposta.

**La sezione "Console takit" si chiama "Sistema".** (Andrea, 19/11 mattina)
"Non ha senso il modulo chiamato console perché già tutto l'insieme di quello che stiamo creando è una
console di gestione." La sezione resta per quello che non riguarda i singoli moduli: il server e lo stack
interi. Nel repository il modulo passa da `console` a `sistema`. Nel login la sua pagina conserva sigla e
nome di prima (`takit-console-admin`, "Console takit"): con una sigla nuova Authentik creerebbe una seconda
applicazione per lo stesso indirizzo, e per chi guarda l'elenco delle applicazioni quella pagina è la console.

**Moduli necessari e moduli aggiuntivi.** (Andrea, 19/11 mattina)
I moduli necessari al funzionamento si installano con la prima installazione; gli altri sono "moduli
aggiuntivi", installati solo su richiesta di chi amministra e disinstallabili. Scelte di Claude, dette ad
Andrea: chi è aggiuntivo lo dice il profilo e non la scheda del modulo (lo stesso modulo può essere necessario
su un nodo da campo e aggiuntivo sul server centrale); oggi sul server centrale sono aggiuntivi rete radio,
ICARO, flussi e mappa nel browser, necessari ingresso, login, TAK Server e portale; posta, copie e
sorveglianza fanno parte dello stack e non si installano né si tolgono; **disinstallare non cancella i
dati**, che restano sul server (cancellarli sarà un'azione a parte, non ancora scritta).

**Posta e backup sono moduli aggiuntivi; le "copie" si chiamano "Backup".** (Andrea, 19/11 alle 10:57)
"Io considererei la posta come un modulo aggiuntivo che non inficia la possibilità di usare il sistema, come
anche le copie, a cui darei un altro nome." Il nome nuovo l'ha proposto Claude ("Backup": è la parola che usa
chiunque), in attesa che Andrea lo confermi o ne dia un altro; dentro al repository il modulo resta `copie`.
Osservazioni di Claude, dette ad Andrea:
- non si installano e non si disinstallano, perché sono programmi dello stack: si mettono in uso e si tolgono;
- "il sistema si usa anche senza" è vero finché non si rompe qualcosa. Senza posta nessuno viene avvisato se il
  TAK Server si ferma; senza backup un disco rotto vuol dire arruolare da capo tutti i telefoni. Per questo
  **su un server nuovo i backup partono accesi** (non chiedono niente a nessuno) e, quando uno dei due non è in
  uso, il Riepilogo lo dice con un avviso. Spegnerli resta una scelta di chi amministra.

**Risposte di Andrea del 19/11 alle 13:37.** "Backup" come nome va bene. Nella pagina Sistema "va bene quello
che c'è dentro": non si sposta niente. Per la pagina unica della prima installazione: "aspetta".

**Un server nuovo parte dalle versioni più recenti dei componenti.** (Andrea, 19/11 alle 13:37)
Fatto così: la versione provata scritta nella scheda di un modulo è quella da cui parte un server nuovo, e la
si tiene all'ultima uscita (Authentik 2026.8.5, TAK Portal 2.0.37; dal 23/11 Authentik 2026.8.6, TAK Portal
2.0.40, Caddy 2.11.9). Perché questo non cambi di nascosto i
server già installati, ogni server annota la versione che ha installato. Osservazione di Claude, detta ad
Andrea: **non** "l'ultima che c'è su GitHub nel momento in cui si preme Installa". Una versione uscita ieri può
rompere l'installazione proprio quando si mette in piedi un server; quella della scheda è stata almeno letta.
Quello che esce dopo arriva come proposta nel Riepilogo e si installa con un pulsante. Authentik 2026.8.5 è
stata letta sul sorgente (correzioni; niente che tocchi quello che lo stack scrive) ma **non è ancora stata
accesa su un server**: la prima prova è l'aggiornamento del login sul laboratorio.

**La console deve essere più facile da usare.** (Andrea, 19/11 alle 13:37)
"Avvisi troppo grandi, aggiungere un installa direttamente sulla notifica che è presente un aggiornamento,
eccetera. Tutta la console deve essere più user friendly." Primo passo, console `2.0.0-alfa.13`: il verdetto è
una riga; gli avvisi sono diventati un elenco "Da fare" con un pulsante per riga; il server è una striscia;
"Aggiungi o togli" è una tessera; nella pagina di un modulo i dettagli tecnici sono chiusi. Misura: con cinque
avvisi insieme i moduli cominciavano a 1253 punti dall'alto della pagina, ora a 750; senza avvisi da 434 a 361.
Regola da tenere: **una cosa che chiede di agire porta con sé il pulsante per farlo**, e chiede conferma lì
sotto quando serve. Come proseguire lo decide Andrea guardando la pagina.

**Sul telefono la console è la stessa pagina, con il menu in un cassetto.** (Andrea ha chiesto il 19/11 alle 15:00 "una visualizzazione ottimizzata per lo smartphone"; il come è di Claude)
Non un'app e non una seconda pagina: due pagine vorrebbero dire due cose da tenere uguali, e la seconda
resterebbe indietro. Sotto i 900 punti di larghezza la stessa pagina cambia disposizione. Il menu è la colonna
del computer, con le stesse voci nello stesso ordine, dentro un cassetto: una cosa sola da imparare. Scartate
le linguette che c'erano (con otto sezioni si scorrono di lato senza sapere dove si è) e la barra di icone in
basso delle app (ha posto per quattro o cinque voci, e i moduli sono fatti per crescere). Regola da tenere:
**sul telefono tutto quello che si tocca è alto almeno 44 punti.** Insieme, per tutti gli schermi: nella
pagina di un modulo quello che vale per ogni modulo va sotto "Manutenzione", chiusa, così in vista restano i
pulsanti del modulo. Console `2.0.0-alfa.14`. Misura sul telefono (390 punti): la pagina del TAK Server è
passata da 2946 a 1996 punti di altezza, il Riepilogo con cinque cose da fare da 2495 a 2393 (lì l'altezza la
fanno i testi di "Da fare", che dicono i rischi e restano interi).

**La sorveglianza fa tutti i controlli del Guard Dog di infra-TAK che qui hanno qualcosa da guardare, e ripara.** (Andrea, 19/11 alle 16:10: "implementa tutti i controlli di guard dog che ha infra-tak e migliorali se puoi"; che cosa prendere e come è di Claude)
L'elenco, controllo per controllo, è in `studio-infra-tak.md`. Scelte di Claude da dire ad Andrea: **(1)** un
modulo che non risponde da un quarto d'ora viene **riavviato da solo**, al massimo tre volte in un giorno: è
quello che fa infra-TAK ed è la prima cosa che farebbe una persona; non lo fa se il server è sotto sforzo,
perché il 18/11 un riavvio avrebbe peggiorato il sovraccarico del login. **(2)** Niente che cancelli dati: la
pulizia del disco toglie solo quello che si può rifare, e i due pezzi di infra-TAK che cancellano righe dal
database del TAK Server non sono stati presi. **(3)** Il controllo dei telefoni collegati senza canali resta
da fare, con dei telefoni veri. **Niente di tutto questo è stato visto su un server**: è provato con un server
finto e con un Docker finto.

**I backup si portano fuori dal server dalla console, e la loro chiave si consegna.** (Andrea, 19/11 alle 18:02: "procedi con tutti i punti che puoi già portare avanti per arrivare a completare il sistema"; il come è di Claude)
Era il punto 8 di "Cosa manca": l'archivio si poteva impostare solo scrivendo a mano nel file dell'impianto.
Ora si imposta come la posta, provandolo prima di salvare. In più, due scelte di Claude: **(1)** la chiave che
cifra i backup si scarica dalla console, una volta, e il Riepilogo la chiede finché non è stato fatto: senza,
perso il server, i backup nell'archivio non si riaprono; **(2)** nell'archivio ogni server ha la sua cartella e
ci restano le ultime 30 copie: prima non se ne toglieva nessuna, e due server sullo stesso archivio si
sarebbero mescolati. Non è ancora un ripristino: rimettere i dati su un server nuovo resta da scrivere e da
provare con un secondo server.

**La guardia deve essere il più sicura possibile.** (Andrea, 19/11 alle 16:52: "per la parte di sicurezza e guard dog, implementa un sistema il più sicuro possibile")
Letto in due sensi, tutti e due fatti con la `2.0.0-alfa.16`. **Sicura quando sbaglia**: un rimedio parte solo
se il suo controllo è già riuscito su questo server; non si riavvia un modulo quando il guaio è del server;
c'è un interruttore che ferma tutti i rimedi automatici. **Sicurezza del server**: quattro controlli (password
al posto della chiave, aggiornamenti di sicurezza, permessi dei file con i segreti, porte aperte che nessuno
ha previsto). Scelta di Claude, detta ad Andrea: i controlli di sicurezza **avvisano e non correggono**.
Chiudere l'ingresso con la password, o una porta, da un programma che non sa chi sta usando che cosa, può
lasciare l'amministratore fuori dal suo server senza modo di rientrare dalla console.

**Le descrizioni dei pulsanti stanno sotto una tendina "info".** (Andrea, 19/11 alle 16:52; Claude alle 16:10 le aveva lasciate in vista)
Claude le aveva tenute perché un pulsante senza conferma parte subito e la descrizione dice che cosa ferma.
Andrea le vuole raccolte: la pagina è meno piena. Fatto. Quello che resta vero: prima di premere un pulsante
che non si conosce, si apre "info".

**Quello che non serve a prima vista sta in un elenco chiuso con il conto.** (Andrea, 19/11 alle 16:10)
Come "Note sulle schede". Regola di Claude per decidere che cosa: resta in vista quello che chiede di fare
qualcosa o che si usa spesso; va nell'elenco chiuso quello che lo stack fa già da solo, quello che è già
stato fatto (il pacchetto caricato), la storia. Non sono state accorciate le descrizioni dei pulsanti: un
pulsante senza conferma parte subito, e la descrizione è l'unico posto dove c'è scritto che cosa ferma.

**La prima installazione resta un modulo alla volta, guidata.** (Claude; Andrea il 19/11: "aspetta")
Andrea ha chiesto che dei moduli necessari sia "fatto il deploy durante la prima installazione". Non può
farlo il comando del terminale da solo: servono tre cose che ha solo chi amministra (il file di tak.gov, i
dati delle autorità di certificazione, la password dell'amministratore del login), e per decisioni già prese
si danno dalla console. Per ora il Riepilogo mostra i moduli necessari nell'ordine giusto e dice qual è il
prossimo. Proposta fatta ad Andrea: una sola pagina che chiede tutto all'inizio e poi installa i quattro
moduli in fila.

**Una pagina spenta deve dire perché.** (Claude, dopo la segnalazione di Andrea)
Il 19/11, per due minuti dopo un aggiornamento, Andrea ha visto "tutti i pallini non colorati e le scritte
attenuate", senza messaggi: era nella pagina di un modulo, e il motivo ("le schede hanno errori") era scritto
solo nel Riepilogo. Ora ogni pagina con i pulsanti fermi lo dice in cima, e dice che i moduli accesi
continuano a funzionare.

**La versione di Caddy è scritta, come quelle degli altri componenti.** (Claude, 19/11 alle 18:07)
Prima l'ingresso usava `caddy:2`, cioè l'ultima uscita il giorno in cui l'immagine si scarica: due server
installati in giorni diversi potevano avere versioni diverse, e un'immagine scaricata di nuovo poteva cambiare
versione senza che nessuno l'avesse scelta. Ora segue la regola degli altri moduli: la versione provata nella
scheda (2.11.7, l'ultima uscita, la stessa che il laboratorio ha già), il controllo di ogni mattina, e
l'aggiornamento solo con il pulsante.

**La pagina dice al browser che cosa può fare.** (Claude, 19/11 alle 18:07)
Regole di sicurezza su ogni risposta (vedi `docs/console.md`, "Come si difende la pagina"). Restano permessi il
programma e lo stile scritti dentro la pagina: toglierli vorrebbe dire dividere la pagina in più file per un
guadagno piccolo, perché nessun testo che arriva dal server diventa HTML (una prova lo controlla).

**Il controllo delle porte conta anche quelle legate all'indirizzo pubblico.** (Claude, 19/11 alle 18:07)
Prima contava solo i programmi in ascolto "su tutti gli indirizzi": uno legato apposta all'indirizzo pubblico
del server (per esempio un database con `2.29.153.231:5432`) si raggiunge da internet allo stesso modo, e non
sarebbe stato visto. Non contano le porte sul server stesso e quelle sugli indirizzi privati (le reti dei
contenitori, una rete privata tra server): da internet non si raggiungono.

**La rete radio entra nello stack chiamando mesh2tak, che resta nel suo repository.** (Andrea, 19/11 alle 19:13:
"procedi con mesh2tak"; il come è di Claude)
mesh2tak 1.21.0 sa stare dentro lo stack (`installa --takit-stack`) oltre che accanto a infra-TAK, e il modulo
`rete-radio` lo installa scaricandolo dalla sua release, con tre controlli (impronta della release, impronta provata
con lo stack, versione scritta dentro). Quattro scelte di Claude:
**(1)** indirizzo e login della pagina li fa lo stack dalla scheda, come per gli altri moduli, e il servizio di
mesh2tak fa da pagina intera (file, registrazioni dei Raspberry, domande ai gateway attraverso i tunnel), con le
regole che prima metteva il suo Caddy: così mesh2tak non scrive nella configurazione dell'ingresso né nel login;
**(2)** niente indirizzo per gateway (`meshtastic-NOME`): avrebbe voluto pagine create e tolte da un modulo mentre lo
stack gira, cioè un pezzo nuovo nell'ingresso e nel login. "Gestisci la radio" resta dalla rete di casa del gateway e
dall'app Meshtastic; se servirà da fuori, si aggiunge dopo;
**(3)** gli avvisi partono con la posta dello stack: li manda root (`posta.py manda`), perché il servizio della
pagina, senza privilegi, non deve leggere i segreti della posta; vale anche la pausa degli avvisi;
**(4)** il server si aggiorna dalla console, come gli altri moduli; i gateway dalla pagina della rete, come prima.
Per farlo lo stack ha imparato i moduli con servizi del server invece che di Docker (formato 8 delle schede: unità di
systemd, un file che installa e uno che toglie).

**Disinstallare la rete radio non cancella senza copia.** (Claude, 19/11)
mesh2tak, quando si toglie, toglie tutto (utenti dei gateway, regole di sshd, registro): lasciare utenti e regole
di un modulo disinstallato vorrebbe dire lasciare una porta aperta. Prima il modulo ne mette da parte una copia,
che legge solo l'amministratore; se la copia non riesce, non toglie niente.

**Un backup non conta i moduli che si installano e qui non sono installati.** (Claude, 19/11)
Prima un aggiuntivo non scelto (il portale non installato, la rete radio) faceva risultare il backup incompleto,
perché i suoi dati "mancavano". Non c'è niente da salvare: ora non entra nel conto.

**Node-RED generale, senza flussi già fatti; CloudTAK non si usa.** (Andrea, 20/11, mattina)
Claude aveva proposto come punto successivo Node-RED con il flusso degli elicotteri (l'unica funzione in uso
sul server takit che nello stack mancava del tutto). Andrea: "Fai solo node red generale senza il flusso degli
elicotteri, cloud tak lascia stare perché non useremo quell'interfaccia". Quindi:
- modulo Flussi con Node-RED 5.0.10 (l'ultima uscita, come deciso il 19/11 per le installazioni nuove), senza
  flussi; l'editor solo dietro al login dello stack, senza un login di Node-RED (scelta di Claude: un secondo
  login per la stessa persona non aggiunge sicurezza verso chi viene da fuori, e la porta resta sul server);
- un pulsante che dà a Node-RED il certificato di un programma nei file che Node-RED sa leggere, perché senza
  servirebbe il terminale (sul server takit erano tre comandi `openssl`); scelta di Claude, detta ad Andrea;
- CloudTAK (`mappa-web`) esce dal profilo del server centrale; la scheda resta nel repository, non si sviluppa
  (tolta anche la scheda il 24/11/2026: Andrea, "Togli pure cloudtak").
  Chiude la domanda aperta del profilo ("CloudTAK resta, ora che ICARO ha la sua versione Web?").

**Rimettere un backup, dalla console.** (Andrea, 20/11, "Il prossimo punto?"; scelte di Claude)
Andrea ha chiesto il punto successivo; Claude ha scelto il ripristino (era il prossimo dell'ordine detto ad Andrea il
19/11, dopo CloudTAK, che Andrea ha tolto). Un backup mai rimesso non è provato, e il passaggio del server takit allo
stack ne ha bisogno. Scelte di Claude, dette ad Andrea:
- **un pulsante solo per due casi**: lo stesso server (un dato perso, un aggiornamento andato male) e un server nuovo
  con lo stesso dominio, dove il ripristino installa anche i moduli;
- **la chiave dei backup si scrive sempre**, anche sullo stesso server: è la prova che quella conservata è giusta;
- **prima si controlla tutto, poi si tocca**: un backup di un altro dominio, incompleto, fatto da uno stack più nuovo
  o prima della `alfa.23`, con moduli che lo stack non conosce o con un dato che la scheda non sa rimettere si rifiuta
  senza cambiare niente; così anche un modulo già installato con segreti diversi da quelli del backup (dopo non
  ripartirebbe: su un server nuovo si rimette prima di installare i moduli);
- **prima di cambiare, un backup di com'è adesso**: è la strada per tornare indietro;
- **un database si scambia solo a caricamento riuscito** (`strumenti/rimetti-database.sh`); se non si carica, i file
  di quel modulo non si toccano;
- **le impostazioni scritte a mano restano quelle di questo server** (posta, archivio, campanello), se ci sono;
- **un modulo installato dopo il backup resta com'è**: toglierlo sarebbe una scelta di chi amministra;
- i backup dalla `alfa.23` portano con sé versione dello stack, moduli installati con le loro versioni, pacchetto
  caricato, lo stato della console e i proprietari dei file; la copia di notte non si fa su un server senza moduli.
Provato nella sessione con il motore vero e un Docker finto (stesso server, server nuovo, rifiuti, guasti) e, per i
database, con un PostgreSQL 16 vero. **Mai provato su un server.**

**Le parti che mancano: prima ICARO; federazione da fare; passaggio del server takit e video aspettano.**
(Andrea, 20/11, 12:44 e 12:52)
Andrea: "farò tutte le prove domani, ora concentriamoci sulla costruzione delle parti mancanti". Claude ha proposto
l'ordine: ICARO, scaricare e caricare un backup, aggiornare il pacchetto del TAK Server, chiave SSH dalla console,
piccole cose della console; nuova autorità intermedia e revoca dopo le prove. Alle tre domande Andrea ha risposto: il
passaggio del server takit (autorità di oggi o nuova) aspetta; il video per i droni aspetta; "sicuramente dobbiamo
implementare la federazione".
ICARO, scelte di Claude, dette ad Andrea: il modulo è un pezzo dello stack di cui si fa a meno, come posta e backup
(in uso quando l'impianto ha la voce `icaro`), perché l'Hub sta altrove e qui non c'è niente da installare; il
collegamento si fa con le API del login, le stesse di `collega-icaro.sh` provate sul server takit, e non con un
"blueprint" mai provato; il segreto resta solo nel login e i codici per l'Hub si scaricano una volta sola; il
certificato dell'Hub si dà dal TAK Server, che ora sa fare anche un programma che legge soltanto.

**La federazione: dalla console, con l'API del TAK Server, versione 2, canali per autorità.** (Andrea, 20/11, 12:52;
scelte di Claude)
Lette sul sorgente pubblico del TAK Server (5.7) e sulla guida (capitolo 12) prima di scrivere. Scelte, dette ad
Andrea:
- **tutto dall'API del TAK Server** (`/Marti/api/federatecertificates`, `federatecagroups`, `federategroups`,
  `outgoingconnections`, `activeconnections`, `federates`), con il certificato dei moduli: è quello che fa la sua
  pagina di amministrazione, e il TAK Server salva da solo configurazione e deposito delle autorità. **Solo accendere e
  spegnere toccano `CoreConfig.xml`, a TAK Server fermo**: il TAK Server riscrive quel file da quello che ha in memoria
  (`JAXBUtils.saveJAXifiedObject`), quindi un cambiamento fatto a server acceso sparirebbe al suo primo salvataggio, e
  la guida dice di riavviare dopo aver cambiato la configurazione della federazione. Se dopo il cambio non riparte, lo
  stack rimette il file di prima;
- **versione 2 sola, porta 9001** (la versione 1 resta spenta, come nel file di esempio);
- **canali per autorità** (voce `federateCA`): il TAK Server li dà al primo collegamento di un certificato firmato da
  quell'autorità (`FederationServer`, `TakFigClient`: l'autorità è il secondo certificato della catena presentata),
  quindi un server aggiunto funziona senza un secondo passaggio. Lo stack li scrive per ogni autorità del file
  ricevuto (intermedia e radice: quale sia la seconda della catena dipende dall'altro server). Il TAK Server dà quei
  canali una volta sola: per cambiarli dopo, lo stack cambia anche quelli del collegamento già registrato;
- **il prezzo**: chi ha un certificato firmato da un'autorità aggiunta (anche un telefono di quel server) può
  presentarsi sulla 9001 come server federato e ricevere i canali scelti. È il modo di fidarsi del TAK Server; si
  federa solo con server di cui ci si fida, e "Server federati" dice se si sono presentati certificati diversi;
- **le autorità di questo stesso server escono dalla federazione** quando la si accende: `makeRootCa.sh` copia la radice
  in `fed-truststore.jks`, e con lei qualunque dispositivo arruolato qui potrebbe presentarsi come server federato;
- **il nome dell'indirizzo è quello del certificato**: il TAK Server, quando si collega, controlla il nome come un
  browser (`FigProtocolNegotiator`, `setEndpointIdentificationAlgorithm("HTTPS")`). Il certificato del server dello
  stack porta `takserver.<dominio>` (scelta del 17/11): ci si collega con quel nome. Lo stack lo controlla prima di
  scrivere il collegamento, insieme all'autorità che lo firma;
- **la porta 9001 è sempre pubblicata dal TAK Server**: un file dei servizi che cambia porte secondo una scelta della
  console vorrebbe ricreare il contenitore a ogni accensione; a federazione spenta dentro non ascolta nessuno. In più il
  modulo TAK Server scrive nella federazione il deposito del server con il nome vero (il file di esempio dice
  `takserver.jks`, che nello stack non c'è): senza, accesa la federazione, la sua parte non partirebbe. Dalla stessa
  versione, ogni volta che "Aggiorna l'installazione" cambia `CoreConfig.xml` a TAK Server acceso, il TAK Server riparte
  una volta (prima succedeva solo per l'elenco del login): letto a server acceso, il cambiamento non varrebbe, e il
  TAK Server potrebbe riscrivere il file con quello che ha in memoria;
- **nell'impianto solo i nomi e le scelte** (voce `federazione`): quello che il TAK Server fa davvero sta nella sua
  configurazione e nei backup del TAK Server; un ripristino che rimette il TAK Server rimette anche la voce;
- **due tipi di campo nuovi (formato 10)**: `certificato` (si incolla o si sceglie il file; la pagina rifiuta una
  chiave privata e manda solo i certificati) e `canali`. E `{dominio}` nel nome di un file da scaricare, perché i
  file presi da due server non si confondano.
Non fatto: la federazione con un "Federation Hub", i gettoni al posto dei certificati (la guida li dice meno sicuri),
la mappatura dei gruppi tra server (`federatedGroupMapping`). Il profilo `campo` (nodo da campo) ha la federazione tra
i moduli necessari: da rivedere quando si fa il nodo da campo. Provato contro un TAK Server finto che risponde come il
sorgente pubblico; **mai provato con un TAK Server vero**.

**Scaricare e caricare un backup dalla console: due pulsanti della pagina Backup, e il formato 11 per tutti.**
(Andrea, 20/11, 17:21, "Procedi"; scelte di Claude)
Scelte, dette ad Andrea:
- **due pulsanti della scheda Backup**, "Scarica un backup" (l'ultimo o per nome, da questo server, caricato o
  dall'archivio fuori) e "Carica un backup", invece di una pagina scritta apposta nella console: la console legge le
  schede, e quello che serviva (un file grande da dare, un file da ricevere) serve anche ad altri moduli. Per questo
  il **formato 11**: `riceve` (un pulsante riceve un file in `TAKIT_FILE`; che cosa contiene lo controlla il
  pulsante), `consegna.massimo_mb` (fino a 20 GB) e un `*` nel nome del file consegnato (il nome vero del backup,
  scritto dal pulsante e accettato solo se rispetta il modello). Il "pacchetto" (formato 3) non è stato riusato: è il
  file da cui si installa un modulo, entra nei backup e il ripristino lo confronta;
- **il file si dà a pezzi, leggendolo dal disco**: prima la console lo leggeva tutto in memoria (massimo 64 MB). La
  pagina lo chiede ancora con la sua intestazione (un collegamento non lo consuma), e ne fa due copie del flusso: una
  la conta, per dire a che punto è, l'altra la mette da parte il browser, che per un file grande usa il disco. Uno
  scaricamento nativo del browser avrebbe avuto la sua barra, ma senza l'intestazione: si sarebbe dovuto allentare il
  controllo che impedisce a un collegamento di consumare il file;
- **se il collegamento cade a metà il file resta**: il servizio web se ne accorge (la scrittura fallisce) e toglie il
  segno di "consegnato"; entro i suoi minuti si riprova. Con un backup di qualche GB, ricominciare da capo sarebbe
  peggio. Se invece al server risulta arrivato tutto, il file è consumato come prima;
- **un backup caricato sta in una cartella sua** (`caricati`, dentro quella delle copie), **uno solo**: tra le copie
  di ogni notte sarebbe il più vecchio, e la regola "tieni le ultime" lo cancellerebbe, anche con la copia che il
  ripristino fa prima di cominciare. Il ripristino e l'elenco lo trovano come gli altri; a parità di nome vale il più
  vicino (questo server, poi caricato, poi fuori);
- **al caricamento si controlla com'è fatto, non che cosa contiene**: nome, grandezza, impronta, e che sia un file
  `gpg` cifrato con una password con i dati protetti da modifiche, intero (si leggono le intestazioni OpenPGP, senza
  chiave). Il contenuto lo controlla "Rimetti un backup" con la chiave scritta: su un server nuovo la chiave di
  questo server non è quella del backup;
- **un file caricato non si butta perché nel frattempo è partito un altro lavoro**: il suo lavoro va in coda (vale
  anche per il pacchetto del TAK Server). Mentre si carica, i pulsanti della pagina aspettano e il caricamento si può
  interrompere; mentre si scarica no, perché al server non serve niente.
Provato nella sessione con gpg vero, l'archivio S3 finto delle altre prove, il ripristino vero fino a rimettere su un
server nuovo un backup caricato dalla pagina, e con un browser vero (un backup di 40 MB scaricato e caricato a rete
rallentata). **Mai provato su un server.**

**Aggiornare il TAK Server a un pacchetto nuovo: dalla console, come infra-TAK, ma tornando indietro da soli.**
(Andrea, 20/11, 18:36, "prendi come riferimento quello che fa infratak e se puoi miglioralo"; scelte di Claude)
Il riferimento è l'aggiornamento dei contenitori di infra-TAK 10.4.1-alpha, che segue la guida: pacchetto nuovo
accanto al vecchio, certificati, `CoreConfig.xml` e `UserAuthenticationFile.xml` portati, immagini rifatte,
contenitori riaccesi sullo stesso volume del database, lo schema aggiornato dal TAK Server partendo. Scelte, dette ad
Andrea:
- **due pulsanti della pagina del TAK Server**, "Aggiorna il TAK Server al pacchetto caricato" e "Torna al pacchetto
  di prima". Caricare un pacchetto nuovo non cambia niente da solo: fino alla `alfa.26` "Aggiorna l'installazione" con un altro
  pacchetto caricato si fermava; ora resta con quello in uso e indica il pulsante;
- **si costruisce mentre il TAK Server lavora**: infra-TAK ferma tutto prima di costruire; qui il TAK Server è fermo
  solo per la copia del database e lo scambio delle cartelle;
- **si torna indietro, anche da soli**: a TAK Server fermo si copiano i dati del database e la cartella di prima si
  mette da parte (infra-TAK la cancella prima di costruire, e del database non tiene copia). Se la versione nuova non
  risponde entro il suo tempo, lo stack rimette tutto com'era. Pacchetto e database di prima restano fino
  all'aggiornamento dopo: si tiene un solo punto di ritorno, perché un database vecchio di mesi non serve a nessuno;
- **"è partito" vuol dire che risponde con la versione nuova**: lo si chiede al TAK Server con il certificato dei
  moduli, e si prova la porta 8089. infra-TAK aspetta una riga del registro e, se non la vede, avvisa soltanto. Per
  questo si parte solo da un TAK Server che risponde: altrimenti dopo non si saprebbe di chi è la colpa;
- **prima i controlli che si fanno senza toccare niente**: la versione scritta nel pacchetto (più vecchia: no, un
  database aggiornato non torna indietro; uguale: si rifanno le immagini, con gli aggiornamenti di sicurezza),
  la stessa versione principale di PostgreSQL (diversa: non si fa, serve un'esportazione), lo spazio, nessun backup in
  corso. Poi un backup dello stack;
- **i due rimedi di infra-TAK per la costruzione** (`microdnf update --nobest`; gli archivi di PostgreSQL sulla
  versione principale di RHEL) sono presi con la loro licenza (`servizi/pacchetto_tak.py`, vedi `provenienza.md`), ma si
  usano solo quando una costruzione si ferma proprio su quel guaio, riprovando una volta: i file del pacchetto
  restano come li pubblica tak.gov. Vale anche per la prima installazione;
- **si porta anche quello che l'amministratore cambia dalle pagine del TAK Server** (le regole di retention) e quello
  che il TAK Server crea lavorando; non i registri, che restano con il pacchetto di prima, e non `TAKIgniteConfig.xml`,
  che la versione nuova rifà dal suo esempio;
- **"Torna al pacchetto di prima" tiene certificati e utenti di adesso**, e rimette la configurazione e il database di
  quel momento: la configurazione della versione nuova potrebbe avere voci che la vecchia non conosce;
- **il tempo del pulsante** (90 minuti): se a immagini pronte non resta il tempo per accendere e, se serve, tornare
  indietro, il TAK Server non si ferma. Un lavoro interrotto comunque (server spento) tiene un diario, e lo sistema il
  pulsante premuto dopo.
Non fatto: il passaggio a un'altra versione principale di PostgreSQL (infra-TAK lo fa per la 5.8; qui il laboratorio è
già sulla 5.8) e il trasloco da un TAK Server installato come pacchetto di sistema. Provato con un Docker e un TAK
Server finti e con la domanda della versione a un server cifrato vero. **Mai provato con un pacchetto vero.**

**Nello stack la rete radio fa tutto quello che fa accanto a infra-TAK, e ogni release va bene su tutti e due.**
(Andrea, 19/11, sera)
Andrea: una release che peggiora l'uso su un altro sistema è sbagliata; deve poter aggiornare il server ufficiale
dopo ogni release; e nello stack devono esserci tutte le funzioni del programma originale. La 1.21.0 lasciava fuori
"Gestisci la radio" da internet, "Aggiorna il server" dalla pagina e le figure delle icone. Con mesh2tak 1.22.0 e
lo stack alfa.21:
- ogni gateway ha di nuovo il suo indirizzo `meshtastic-NOME`. Lo pubblica lo stack, non mesh2tak: nuova voce
  `sottodomini` delle schede (formato 8), un elenco che il modulo scrive e che il motore legge con regole più
  strette delle altre pagine (verso il gateway passa solo il nome di chi è entrato: niente cookie, niente altro del
  login, perché dall'altra parte c'è un Raspberry che può essere rubato), come faceva Caddy accanto a infra-TAK;
- quando l'elenco cambia, mesh2tak non tocca l'ingresso: chiede alla console di farlo (`takit_console.py chiedi`,
  solo da amministratore e solo per tre pulsanti: rileggere gli indirizzi, cercare gli aggiornamenti, aggiornare un
  modulo installato). Così il lavoro resta in fila con gli altri e tra le operazioni della console, con il nome di
  chi l'ha chiesto;
- "Aggiorna il server" dalla pagina della rete chiede alla console i due pulsanti che si premerebbero a mano;
- le figure delle icone vengono dallo stesso catalogo di infra-TAK, scaricato da un commit fisso del suo
  repository e usato solo con la sua impronta: nei nostri repository non entra (licenza delle figure da verificare).
Ogni release di mesh2tak passa le prove di tutti e due i modi; quella con lo stack anche con la console e il motore
veri dello stack (a mano, prima di pubblicarla).

**Il punto di ritorno del TAK Server è sempre una versione che funzionava.** (Andrea, 20/11, 21:24, correzione)
Nella alfa.27 ogni tentativo di aggiornamento metteva la versione di quel momento al posto del punto di ritorno, anche
se poi non riusciva. Andrea: "questa è una grande cazzata! deve ritornare indietro ad una versione stabile e
funzionante". Ha ragione: dopo due tentativi falliti di fila il punto di ritorno poteva non essere più quello buono.
Dalla alfa.28 la copia di un tentativo sta a parte (`tentativo/`) e diventa il punto di ritorno (`prima/`) solo quando
la versione nuova risponde; un tentativo che non riesce, o interrotto, viene tolto e lascia il punto di ritorno com'era,
e il risultato lo dice. Lo spazio del punto di ritorno non si conta tra quello che serve per aggiornare: non si toglie
mai per fare posto (se il disco non basta, va ingrandito).

**La porta 9001 che non risponde: si dice perché, e "Accendi" rifà il contenitore che non la pubblica.** (laboratorio,
20/11, 21:24) Andrea ha incollato "sulla porta 9001 rifiuta il collegamento" con la federazione accesa. Lettura: il
rifiuto arriva dal server stesso, quindi la 9001 non è pubblicata; il contenitore del TAK Server è nato prima della
alfa.25 (che pubblica la porta) e la porta di un contenitore non cambia con un riavvio. Dalla alfa.28 i pulsanti
distinguono le tre cause (non pubblicata, pubblicata ma il TAK Server dentro non ascolta, ascolta ma non ci si arriva)
e dicono il rimedio; "Accendi la federazione" rifà da solo il contenitore con il motore, e se alla fine la porta non
risponde non scrive più "✔ accesa". Da fare a parte: un avviso fisso in "Da fare" quando un aggiornamento dello stack
cambia i servizi di un modulo installato (è la causa vera: oggi lo dice solo il risultato dell'aggiornamento).

**Console: Riepilogo a una colonna, "Catalogo dei moduli", segni ed etichette nei pulsanti.** (Andrea, 20/11, 21:24)
"Non mi piace la visualizzazione del riepilogo a 2 colonne": torna una colonna, con la striscia del server sotto il
verdetto. "Aggiungi o togli" diventa "Catalogo dei moduli": è il nome di quello che si vede (tutti i moduli aggiuntivi,
in uso o no); aggiungere e togliere stanno nella pagina di ogni modulo. "Migliorare l'infografica della scheda cosa
puoi fare": ogni pulsante ha un segno per il genere di cosa che fa e, sotto il nome, le etichette di quello che
comporta (chiede dei dati, dà o riceve un file, lo fa anche da solo, può durare a lungo). Scelte di Claude: i segni si
ricavano dal nome del pulsante (comincia con il verbo), senza una voce nuova nelle schede; le etichette dalle voci che
le schede hanno già.

**Gli indirizzi dei moduli: tutti nella pagina dell'ingresso; il nome si cambia solo a tre pagine.** (Andrea, 20/11,
21:24: "caddy dovrebbe mostrare tutti gli indirizzi degli altri moduli, eventualmente modificabili"; scelte di Claude)
Si mostrano tutti: pagine (con chi entra) e porte dirette. Il nome si cambia solo dove lo usa soltanto chi apre la
pagina dal browser: console, portale, editor di Node-RED. Restano fissi, e la console dice perché: il login (lo
conoscono ICARO, il portale e ogni pagina protetta: cambiarlo vuol dire rifare il collegamento con ICARO), il TAK Server
(il nome è nei certificati e in ogni dispositivo arruolato), la rete radio (lo decide mesh2tak). Il cambio non lascia
mai una pagina senza un nome che funziona: prima il DNS, poi la prova del nome nuovo con il suo certificato, e solo
allora il cambio; il nome di fabbrica resta e porta a quello nuovo. Quali pagine si rinominano lo decide lo stack
(`NOMI_CHE_SI_CAMBIANO`), non le schede: una voce nuova nelle schede vorrebbe un formato nuovo per tre pagine, e un
modulo di un'estensione non deve poter dire da sé che il suo nome si cambia.

**Un modulo da reinstallare resta in "Da fare" finché non lo si reinstalla.** (Andrea, 20/11, 22:40: "si fallo",
alla proposta di Claude dopo la porta 9001) Ogni installazione riuscita annota le impronte dei file di `servizi/`; se
un aggiornamento dello stack li cambia, la console lo dice in "Da fare" e nella pagina del modulo, con il pulsante.
Scelte di Claude: conta solo `servizi/` (la regola già scritta il 19/11: quello che viene installato sta lì); un
avviso in più per un commento cambiato costa poco, perché rifare l'installazione non riaccende un contenitore che non
è cambiato; per i server di prima le impronte si ricostruiscono con git, e se git non lo sa dire non si avvisa (meglio
un avviso in meno che uno sbagliato); il controllo più preciso (l'impronta della configurazione di Docker di ogni
contenitore) non si è fatto perché non vede quello che cambia `prepara.sh`.

**La parte web del TAK Server ferma dopo "Aggiorna l'installazione": errore dello stack, alfa.25.** (laboratorio, 20/11,
23:10: rapporto per l'assistenza) Dopo l'aggiornamento alla alfa.29 Andrea ha premuto "Aggiorna l'installazione" del TAK
Server, come chiedeva "Da fare": il TAK Server è ripartito, ma la sua parte web no ("the trustAnchors parameter must be
non-empty" sul connettore 8444): niente 8443, 8446 e portale; 8089 e la federazione (9001, finalmente pubblicata)
funzionavano. Causa: "Accendi la federazione" toglie dal deposito della federazione le autorità di questo stesso server,
e la radice era l'unica; il deposito vuoto non dà fastidio finché il TAK Server non riparte. Correzioni (alfa.30): il
deposito non resta mai vuoto (un segnaposto senza chiave, che non apre la federazione a nessuno; la scelta di togliere le
autorità di questo server resta, perché con loro qualunque dispositivo arruolato potrebbe presentarsi come server
federato); l'installazione ripara un deposito già vuoto. Ed è venuto fuori un difetto più largo: **le prove dello stack
aprivano soltanto le porte**, e una porta pubblicata da Docker si apre anche quando nel contenitore nessuno ascolta.
Così l'installazione del TAK Server ha detto "✔ installato e acceso" con la parte web morta, e la sorveglianza non se ne
sarebbe accorta. Regola da qui: una porta conta se chi c'è dietro tiene il collegamento (o comincia quello cifrato).

**Le chiavi per entrare nel server dalla console (alfa.31).** (Andrea, 21/11 alle 19:12: "Procedi con i prossimi passi";
è il punto 5 dell'ordine del 20/11.) Pagina "Accesso al server", modulo `accesso-server` del gruppo Sistema. Scelte di
Claude:
- **La chiave la crea il server e si scarica una volta sola**, protetta da una password scelta nella console, come il
  certificato dell'amministratore del TAK Server. Più sicuro sarebbe crearla sul proprio computer e incollare la parte
  pubblica, ma chiede il terminale proprio a chi non lo usa; si può aggiungere un pulsante per incollarla (serve un
  tipo di campo nuovo, quindi un formato nuovo delle schede).
- **Una chiave per ogni dispositivo**, con un nome: se un telefono si perde si toglie solo la sua.
- **La password si spegne solo dopo un ingresso riuscito con una chiave**, visto nel registro di sistema negli ultimi 30
  giorni. È la prova che la chiave funziona davvero dal dispositivo di chi preme. Prima di cambiare, `sshd -t`; dopo,
  `sshd -T` e un collegamento di prova da 127.0.0.1 che chiede al programma in funzione con che cosa si può entrare
  (la regola del 20/11: si guarda quello che fa il programma, non solo i file); se qualcosa non torna si rimette com'era.
- **L'amministratore resta root**, con `PermitRootLogin prohibit-password` (solo chiavi), come fa Hetzner quando un server
  nasce con una chiave. Un utente in più con sudo vorrebbe dire un'altra password da ricordare per ogni comando.
- **La sorveglianza continua a non cambiare niente da sola** (decisione del 19/11): avvisa, e la cosa da fare porta alla
  pagina. I cambi li fa chi amministra.
- **Rete di sicurezza**: "Riaccendi l'accesso con la password" dalla console, che non passa da ssh; e la console del
  fornitore, che fa entrare con la password di root anche con ssh chiuso.
- Mai provato con OpenSSH vero: nella sessione di lavoro non c'è. Le prove usano programmi finti che si comportano come
  quelli veri nelle cose che contano (ordine dei file di `sshd_config.d`, programma in funzione che cambia solo dopo il
  ricarico, `SSH_ASKPASS_REQUIRE`). La prima prova vera è in laboratorio (`docs/laboratorio.md`).

**Si resta con la password, con il blocco dei tentativi (alfa.32).** Andrea, 21/11 alle 20:11: "Ma l'accesso con la
chiave é proprio necessario? Io resterei con la password come ora senza complicare ulteriormente il login". Risposta di
Claude: non è indispensabile, se la password è lunga, casuale e usata solo lì; la chiave resta più sicura, e per il server
vero la consigliava. Proposta: fail2ban dalla console e, con il blocco acceso, l'avviso che esce da "Da fare". Andrea alle
20:18: "Restiamo con la password e aggiungiamo fail2ban". Fatto così:
- **Pulsante, non automatico**: un blocco può fermare anche l'amministratore che sbaglia la password, quindi lo accende
  chi amministra (la regola del 19/11: la sorveglianza non cambia da sola come si entra). "Togli tutti i blocchi" è la
  via d'uscita, e la console non è mai bloccata (il blocco riguarda solo la porta di ssh).
- **5 errori in 10 minuti, un'ora di blocco, che cresce fino a una settimana per chi ci riprova**: abbastanza largo per chi
  sbaglia a scrivere, abbastanza stretto per i programmi che provano password a ripetizione.
- **Il controllo "Ingresso nel server dal terminale"**: password con il blocco acceso = verde, con la scelta scritta
  ("va bene se la password è lunga, casuale e usata solo qui; una chiave resta più sicura"); password senza blocco =
  giallo, in "Da fare". Un avviso fisso per una scelta già fatta diventa rumore, e si impara a non guardarlo.
- La sorveglianza torna a guardare e basta: la alfa.31 le faceva creare `/run/sshd` quando mancava; tolto (lo fanno
  solo i pulsanti).
- Le chiavi restano nella pagina, per quando serviranno (server vero).

**Le piccole cose della console (alfa.33).** Punto 6 dell'ordine del 20/11 (Andrea, 21/11 alle 21:15: "ok procedi col
prossimo passo"). Scelte di Claude:
- **"Mostra solo gli errori"** è un pulsante di Manutenzione su ogni modulo con i servizi, accanto a "Mostra il
  registro": le ultime 24 ore, righe uguali raccolte con il conto. Legge anche i file di registro (formato 12), perché
  il TAK Server i suoi errori li scrive lì: senza, il pulsante avrebbe detto "nessun errore" proprio la sera della
  parte web ferma (regola del 20/11: una prova non deve poter dire il falso).
- **"Cancella i dati rimasti"** solo per un aggiuntivo già disinstallato, separato da "Disinstalla" (che i dati li
  lascia apposta: reinstallando si ritrova tutto). Toglie la cartella dei dati e basta; segreti e risposte restano,
  perché servono a reinstallarlo e non pesano. Era una domanda aperta ("se Disinstalla deve offrire anche di
  cancellare i dati"): risolta tenendole separate.
- **"Che cosa è cambiato"** nel rapporto: oltre alle operazioni della console (che c'erano), quello che cambia il server
  senza passare dalla console: aggiornamenti automatici del sistema, accensioni, contenitori rifatti, file cambiati.

**Note sulle schede che dicevano una cosa sbagliata (alfa.34).** Andrea, 21/11 alle 21:51, sulle note "interfaccia
'tak-arruolamento' / 'tak-federazione': nessun modulo la usa ancora": "però abbiamo sia un modulo federazione che tak
portal per gli arruolamenti". Aveva ragione: il portale manda i telefoni all'arruolamento del TAK Server (i suoi QR) ma
la sua scheda non lo diceva, e la federazione la usano gli altri server TAK, non un modulo dello stack. Corretto: il
portale usa `tak-arruolamento`; in `interfacce.json` la voce nuova `usata_da_fuori` (telefoni, altri server) toglie la
nota per le interfacce che per natura servono a chi sta fuori. Restano le note vere: licenze da scrivere, moduli fuori
dai profili (CloudTAK scartato, video in attesa), carte offline e video che nessuno usa ancora.

**Uno stack pronto per le versioni che verranno (alfa.36).** Andrea, 23/11 alle 11:25: "Non possiamo già preparare lo
stack per Authentik 26.11? Così quando esce l'aggiornamento siamo già pronti anche per i successivi. L'ideale sarebbe
un sistema che si autoregola su questo." Letta la bozza delle note della 2026.11 (ramo `main` di Authentik, 20/11).
Per lo stack conta una cosa sola: l'indirizzo pubblico del login ("Base URL") diventa obbligatorio, e senza
Authentik non parte. Lo stack ora lo dà in due modi: `AUTHENTIK_WEB__BASE_URL` a server e worker, e `dopo.sh` del
login che lo legge nelle impostazioni e, se manca o è diverso, lo scrive. Le altre voci della bozza non toccano lo
stack: multi-tenancy mai accesa, password ancora scrivibili dai blueprint e da `set_password`, la mappa di ICARO
restituisce sempre un dizionario, nessuna chiamata a `/core/applications/` con i parametri tolti, l'avamposto LDAP e
i suoi backend restano. Detto ad Andrea, come scelta di Claude: un sistema non si adatta da solo a un cambiamento
che non ha mai visto; si può fare in modo che **non proponga** quello che nessuno ha controllato. Da qui la regola:
il Riepilogo propone solo le versioni già controllate (versione provata della scheda); le altre si vedono nella
pagina del modulo, "non ancora controllate", e si installano solo con "Aggiorna lo stesso". Il passo dopo,
proposto e non ancora fatto: prima di ogni aggiornamento una copia dei dati del modulo, e se la versione nuova non
parte lo stack rimette da solo dati e versione di prima. (Superata dalla alfa.37, qui sotto.)

**Il controllo di compatibilità delle versioni nuove (alfa.37).** Andrea, 23/11 alle 12:42, alla proposta di
rimettere da solo dati e versione di prima: "No, impostiamo il sistema in modo che le nuove versioni che vengono
pubblicate passino attraverso un controllo di compatibilità con lo stack e se sono compatibili si può procedere
all'installazione. Se non sono compatibili compare un messaggio di avviso che dice nuova versione disponibile ma non
compatibile." La prima forma (una copia del modulo accesa di notte con la versione nuova: per il login fino a 1,6 GB
e 45 minuti, per il portale anche la costruzione dell'immagine) l'ha fermata lui, alle 13:15: "Non si può trovare un
modo in cui non vengono consumate un sacco di risorse da parte del server e fa solo un controllo di compatibilità
senza prove particolari?" Giusto: il server lavora anche di notte (gli interventi non hanno orario) e il portale esce
spesso. Fatto così:

- la scheda di un modulo con una versione da seguire dice (formato 13, `versione.prova`) come si **controlla** una
  versione nuova: un file del modulo che non accende nulla. Esce con 0 (compatibile), 1 (non compatibile), 4 (il
  controllo leggero non basta: "da verificare") o altro (non si è potuto fare: si riprova la notte dopo), e scrive il
  motivo in una riga;
- il controllo parte da solo subito dopo quello degli aggiornamenti, e l'email dice già il verdetto. Il risultato resta
  in `compatibilita.json` con l'impronta dei file del modulo (`servizi/` e `prova/`): se un aggiornamento dello stack
  li cambia, il controllo si rifà;
- si installa solo una versione compatibile: "Aggiorna" c'è solo per quelle, e il motore rifiuta le altre anche se lo
  si chiama a mano. Una versione già provata da chi cura lo stack (`versione.provata`) è compatibile senza controllo.
  "Aggiorna lo stesso" della alfa.36 non c'è più;
- i controlli: **Ingresso**, il Caddy nuovo legge il Caddyfile dello stack senza rete (`caddy validate`, pochi
  secondi). **Portale**, dal progetto ufficiale si leggono solo `docker-compose.yml` e `package.json` della versione
  nuova (circa 300 KB, un secondo, provato sul progetto vero): se il modo di accendersi è uno di quelli che lo stack
  conosce è compatibile, e il codice della versione si annota (se poi qualcuno sposta il nome, l'aggiornamento si
  ferma). **Login**, le regole di Authentik: le correzioni della principale in uso (o di una già verificata) sono
  compatibili; saltare una principale no, e quali principali sono uscite lo dice l'elenco dei rilasci, non un
  calendario (nel 2025 una ogni due mesi, nel 2026 una ogni tre); una principale nuova è "da verificare";
- per quello che il controllo leggero non sa dire resta la **prova su una copia** del Login, **solo a mano** ("Prova su
  una copia", meglio sul server di prova): mai di notte, mai da sola. Altrimenti la verifica chi cura lo stack.

Limiti, detti ad Andrea: un controllo così non trova un difetto interno della versione nuova (lo si vede solo
installandola); rete radio e Node-RED non hanno ancora il controllo, e le loro versioni nuove restano ferme finché chi
cura lo stack non le prova.

**Il server decide da solo (alfa.38).** Andrea, 23/11 alle 17:20, dopo la alfa.37 ("la verifico io" per una
principale nuova di Authentik, rete radio e Node-RED senza controllo): "Il server deve essere autonomo, una volte
installato lo stack non deve dipendere da te per i controlli e gli aggiustamenti da fare per installare un
aggiornamento". Fatto così:

- ogni modulo con una versione da seguire ha il suo controllo: anche Node-RED (immagine pubblicata; stessa versione
  principale = compatibile; principale nuova = prova su una copia dei flussi) e la rete radio (release integra,
  versione scritta dentro, opzioni del comando `installa` che lo stack usa; impronta annotata);
- quello che il controllo leggero non sa dire (una principale nuova di Authentik o di Node-RED) il server lo prova da
  solo su una copia, di notte (`versione.prova.a_fondo.di_notte`), ma solo se è libero: memoria libera senza la
  memoria di scambio più 1 GB, carico sotto 0,7 per processore, 2 GB di disco. Altrimenti rimanda; dopo 14 notti
  un'email. Questo riprende in parte la prima forma che Andrea aveva fermato alle 13:15 ("senza consumare un sacco
  di risorse"): qui la copia parte solo per le principali nuove (4 l'anno per Authentik) e solo con risorse libere;
  detto ad Andrea;
- gli aggiustamenti già previsti li fa lo stack quando installa (per esempio l'indirizzo pubblico del login per la
  2026.11, dalla alfa.36).

Il limite, detto ad Andrea subito dopo: nessun programma può inventarsi l'aggiustamento per un cambiamento che nessuno
ha previsto (un programma in più, un database di un'altra versione principale: è successo a TAK Portal il 4/9/2026,
"implement 3 container logic", "updated postgres version"). Allora il server dice "non compatibile", resta sulla
versione che funziona e avvisa; serve un aggiornamento dello stack, scritto da chi lo cura (non per forza Claude).

**Avvisi solo per i problemi, installazioni rifatte da sole (alfa.39).** Andrea, 24/11 alle 18:48, dal telefono:
"Il controllo della compatibilità di nuove versioni dei moduli deve essere fatto in automatico e mostrare un avviso
solo se c'è un problema, l'aggiornamento delle installazioni deve partire in automatico dopo un aggiornamento dello
stack, la scritta info può essere ridotta alla sola icona standard delle informazioni. Sto provando a generare un
rapporto da smartphone, da Chrome riesco a scaricarlo. Da Google no". Fatto così:

- **dopo un aggiornamento dello stack** chi lavora per la console riparte con il codice nuovo, vede che la versione
  non è più quella con cui era partito l'ultima volta (`servizio/stack-al-lavoro.txt`) e mette in coda, in ordine di
  accensione, "Aggiorna l'installazione" dei moduli accesi i cui file di `servizi/` sono cambiati, poi "Controlla gli
  aggiornamenti" (che ricontrolla le versioni trovate prima, con i controlli nuovi). Chi le preme è
  `takit-dopo-aggiornamento` ("lo stack, da solo"); l'email arriva solo se una non riesce. Vale anche per
  `aggiorna.sh` dal terminale, che alla fine fa partire chi lavora. La prima volta che parte questo codice annota
  soltanto la versione: non sa se lo stack è cambiato;
- **il TAK Server**: la sua installazione rifatta lo può far ripartire (due-cinque minuti con i telefoni scollegati).
  Il controllo di ogni mattina annota quali moduli la versione nuova dello stack cambierà (`stack.cambiano`); se tra
  quelli accesi c'è il TAK Server, "Aggiorna" nel Riepilogo chiede conferma. Scelto di chiedere prima di aggiornare
  lo stack, non di lasciare il TAK Server da premere a mano: Andrea voleva tutto in automatico, e l'aggiornamento
  dello stack lo preme comunque lui (corretto nella alfa.40: vedi sotto);
- **nel Riepilogo un avviso è un problema**: la versione compatibile e lo stack nuovo diventano righe normali, con il
  pulsante; la versione ancora da controllare, quella che stanotte si prova su una copia e l'installazione che si
  sta rifacendo da sola non sono avvisi (le prime due si vedono solo nella pagina del modulo). Diventano avvisi: il
  controllo che non riesce due volte di fila (`tentativi`), la prova su una copia rimandata per tre notti, la
  versione non compatibile, quella da verificare a mano, l'installazione da rifare che non è in coda;
- **"info"** è diventata l'icona standard delle informazioni (una i in un cerchio), 44 punti sul telefono;
- **il rapporto dall'app Google**: l'app apre le pagine nel suo browser interno, che non salva i file; e il file si
  scarica una volta sola, quindi lo scaricamento lo consumava senza salvarlo. Dentro quelle app (Google, Facebook,
  Instagram, LinkedIn, WeChat, LINE, le WebView di Android) il pulsante non c'è più: la riga dice di aprire la console
  in Chrome o Safari, con l'indirizzo da copiare, e il file resta sul server.

**Rilettura del lavoro fatto con Opus 5.5, e CloudTAK tolto (alfa.40).** Andrea, 24/11 alle 20:10: "Togli pure
cloudtak e fai un controllo su tutto quello che abbiamo fatto con opus 5.5 per vedere se si può ottimizzare o migliorare
qualcosa". Sono 26 commit, dalla alfa.18 alla alfa.39, circa 22.500 righe. Fatto: un controllo automatico di tutto il
codice Python (ruff) e di tutti i file di shell (sintassi, cancellazioni, comandi senza controllo dei certificati,
contenitori lasciati in giro), la suite con gli avvisi di Python accesi e i tempi di ogni prova, e la rilettura riga per
riga delle parti che lavorano da sole o da amministratore nelle ultime tre versioni (aggiornamenti e compatibilità,
giro di notte, dopo l'aggiornamento dello stack, controlli del login). **Non** rilette riga per riga: federazione,
pacchetto del TAK Server, ripristino, accesso al server, ICARO (alfa.23–alfa.32), che hanno le loro prove e aspettano
quella in laboratorio. Trovato e corretto:

- **la conferma per il TAK Server non scattava quasi mai** (alfa.39): si basava sul controllo delle 6:20, ma lo stack si
  aggiorna appena esce una versione, e dalla pagina Sistema non c'era. Ora guarda il pulsante, al momento, e la prima
  volta si ferma a dirlo (scelta: fermarsi una volta, non lasciare il TAK Server da rifare a mano, che è il modo in cui
  il 20/11 la porta 9001 è rimasta chiusa). Il Riepilogo non promette più "moduli e dati non vengono toccati";
- **un'email e un'operazione per ogni notte rimandata** (alfa.38): con la memoria del laboratorio (2,7 GB liberi, ne
  servono 2,6) sarebbe successo quasi ogni notte dall'uscita di Authentik 2026.11. La regola scritta era "un'email dopo
  14 notti": le prove chiamavano il motore senza passare dalla console, che è quella che scriveva;
- **due email per lo stesso verdetto** di notte (una del motore, una della console);
- **Authentik fermo per sempre con due principali uscite** (alfa.37): vedi "Una versione principale alla volta" in
  `docs/console.md`. Formato 14 delle schede;
- **GitHub che non risponde faceva dimenticare la versione trovata**, e poi riannunciarla;
- nelle app con un browser loro "Copia l'indirizzo" può non funzionare: l'indirizzo ora è anche scritto;
- il registro dei contenitori letto da "Mostra solo gli errori" restava aperto (avviso di Python, senza conseguenze).

Guardato e lasciato com'è: i tempi delle prove (955 prove in 7 minuti, nessuna sopra i 9 secondi: non c'è una prova
lenta da sistemare; farle girare in parallelo le renderebbe meno affidabili); i controlli senza nome del certificato
verso `127.0.0.1` (voluti e commentati); il margine di 1 GB della prova di notte (prudente: sul laboratorio vuol dire
che la prova di Authentik 2026.11 potrà aspettare più notti, e alla quattordicesima arriva l'email).

CloudTAK: tolta la scheda `mappa-web` (mai installata; fuori dal profilo dal 20/11).

**Allarme da fuori e avvisi trattenuti durante i lavori automatici (alfa.41).** Alla domanda di Andrea ("hai altri
suggerimenti prima?", 24/11 alle 21:23) Claude ne ha dati cinque, in ordine: provare in laboratorio prima di aggiungere
moduli; un pulsante "Collaudo" che fa in fila le prove che non toccano niente; un allarme da fuori; avvisi in pausa
durante le installazioni rifatte da sole; un foglio "cosa fare se". Andrea: "Procedi" (con il terzo e il quarto,
proposti per primi perché piccoli). Scelte di Claude:

- l'allarme da fuori usa il meccanismo che c'era (il server chiama, il servizio si accorge del silenzio): non serve
  aprire niente verso il server e funziona con qualunque servizio di questo tipo. Consigliato healthchecks.io (piano
  gratuito, 20 controlli); l'iscrizione la fa Andrea, con il suo indirizzo: lo stack non manda dati suoi a nessuno;
- nel Riepilogo, finché non è impostato, è un avviso: è la sola cosa che la sorveglianza non può dire da sé;
- durante una pausa degli avvisi il server chiama lo stesso (prima taceva se un modulo era fermo): un lavoro previsto
  non deve far scattare l'allarme di "server spento";
- la pausa dei lavori automatici ha il suo segno (`chi: dopo-aggiornamento`) e non compare tra le cose da fare.

Restano da fare, nell'ordine detto: il pulsante "Collaudo", le prove di Andrea in laboratorio, il foglio "cosa fare
se", poi il modulo APRS.

**Il collaudo del server (alfa.42, 25/11/2026).** Andrea: "Procedi" (25/11 alle 09:41, alla domanda "Procedo con il
pulsante Collaudo?"). Scelte di Claude:

- quali prove fare lo dicono le schede (formato 15, `"collaudo": true` su un pulsante), non un elenco nel programma:
  un modulo nuovo porta la sua prova e il collaudo la fa senza essere toccato;
- sono prove solo i pulsanti che non chiedono niente e non cambiano niente di importante (lo controlla
  `controlla.py`: niente campi, conferme, file). Un backup e un'email di prova si fanno: sono la prova stessa;
- il ripristino di un backup, l'arruolamento con la password di un utente, un telefono vero e lo spegnimento del
  server restano a mano, e il collaudo li elenca ogni volta: un "passato" non deve far credere di più;
- il file dei dettagli si scarica anche quando il collaudo non passa (`consegna.sempre`, formato 15): è allora che
  serve. Per ogni altro pulsante resta la regola di prima: file solo se riesce;
- un allarme da fuori mai impostato, la posta o i backup non in uso sono "da guardare", non errori: sono cose da
  fare, non cose rotte. Il collaudo non passa solo se qualcosa che c'è non funziona;
- la console mostra subito otto righe: sotto il verdetto ne stanno sei, e del resto si dice quanto è.

Restano da fare, nell'ordine detto: le prove di Andrea in laboratorio (ora con il collaudo come primo passo), il
foglio "cosa fare se", poi il modulo APRS.

**"Non hai un account? Registrati" nella pagina del login (alfa.43, 25/11/2026).** Andrea, alle 16:43: "bisogna
aggiungere sulla pagina iniziale del login la funzione Non hai un account? Registrati". Scelte di Claude:

- il collegamento porta alla richiesta di accesso di TAK Portal (`/request-access`), non a un'iscrizione dentro
  Authentik: utenti e gruppi nascono solo dal portale (decisione del 17/11), e una richiesta va approvata;
- si usa il modo previsto da Authentik (flusso di iscrizione sul passo di identificazione), con un flusso di un
  passo solo che rimanda al portale. Il testo lo scrive Authentik nella lingua del browser: in italiano "Hai
  bisogno di un account? Registrati.". Per le parole esatte chieste da Andrea servirebbe modificare Authentik;
- quale pagina raccoglie le richieste lo dice la scheda (formato 16, `registrazione` su un indirizzo), non il
  motore: senza il portale installato il collegamento non c'e';
- sta in un file suo per Authentik (`takit-registrazione.yaml`): se non si applicasse, le pagine protette restano;
- `motore.py sistema` (lanciato da ogni aggiornamento dello stack) ora riscrive i file per il login dei moduli
  installati: il collegamento arriva con l'aggiornamento, senza far ripartire niente.

**Errore della alfa.43, corretto con la alfa.44 (25/11, 17:19).** Andrea, dal laboratorio: "Non c'e' nessuna nuova
opzione per registrarsi". Il file per Authentik scriveva sul passo di identificazione il solo `enrollment_flow`;
il controllo di Authentik su quel passo guarda soltanto le voci ricevute e, senza `user_fields` ne' sorgenti,
rifiuta l'intero file. Il file era stato controllato contro lo schema, che questo non lo dice: andava letto anche
`stages/identification/api.py`. Ora il file scrive anche `user_fields` (email, username: i valori di fabbrica).

**Marchio e colori (26/11).** Andrea, 25/11 sera: "Abbiamo poi bisogno di un po' di customizzazione e branding
della console, comprese le icone della pagina di authentik". Tra sei proposte ha scelto la "A" (26/11, 09:00):
fondo ardesia `#14181d`, arancio `#ff7a1a` per marchio, pulsante principale e scheda attiva, giallo `#ffc02e` solo
per gli avvisi; marchio = cima a curve di livello; icone delle applicazioni a riquadro bordato. Nome sul marchio:
"takit", senza stemmi del Soccorso Alpino (lo stack sara' pubblicato). Con la alfa.45 la console usa colori e icona
nuovi; i file per Authentik (logo, favicon, sfondo, icone, CSS) stanno in `marca/` e per ora si mettono a mano:
farli applicare allo stack chiede di leggere sul sorgente di Authentik dove vuole i file e che cosa controlla sul
brand (lezione della alfa.43), ed e' il passo dopo. La pagina non carica caratteri da fuori (regola di sicurezza
della console): restano quelli del sistema.

**Il marchio nel login, applicato dallo stack (alfa.46, 26/11).** Andrea: "Vai con la modifica completa". Come:
- le figure non passano dal deposito dei file di Authentik: l'ingresso le pubblica dalla cartella `marca/` sotto
  l'indirizzo del login (`/takit-marca/`, solo `.svg` e `.png`), e ad Authentik si danno indirizzi `https://` interi.
  Letto sul sorgente 2026.8.6: `admin/files/validation.py` e `backends/passthrough.py` li accettano cosi' come sono,
  e `%(theme)s` diventa `light` o `dark`. Il deposito di Authentik 2026.8 e' `/data/media`, che nella sua immagine e' un
  collegamento a `/media` (`lifecycle/container/Dockerfile`), la cartella che lo stack monta: i file restano sul
  server. Pero' Authentik permette di caricare file dalla sua pagina solo se `/data` o `/data/media` e' una cartella
  montata (`backends/file.py`, `manageable`), e un collegamento non conta: **sullo stack il caricamento dalla pagina
  di Authentik e' quasi certamente spento** (non visto su un server). Niente si perde. (Corretto il 26/11 alle
  10:20: la prima stesura diceva che i file caricati si perdevano, ed era sbagliato.) Per accenderlo servirebbe
  montare `<dati>/identita/data` in `/data`, spostandoci dentro `media`: rifa' l'installazione del login, quindi
  si fa solo se Andrea lo chiede;
- un terzo file per Authentik, `login/takit-marca.yaml`: cambia il marchio di fabbrica (dominio `authentik-default`:
  titolo, logo, iconcina, sfondo, colori, tema scuro di partenza) e da' la figura alle applicazioni dello stack.
  Ogni voce ha una condizione: se l'oggetto non c'e' si salta. Non scrive la voce `default` del marchio, l'unica
  che il suo controllo guarda (`brands/api.py`, `validate`). File a parte: se non si applica, le pagine protette restano;
- i colori sono variabili di PatternFly non documentate (`--pf-global--primary-color--100` e simili): possono
  cambiare con una versione nuova. Il pulsante del login ha la scritta bianca, quindi il suo arancio e' piu' scuro
  (`#c2570c`, contrasto 4,5 a 1) di quello del marchio;
- il tema scuro e' quello di partenza del marchio, non un obbligo: un utente puo' avere il suo. La documentazione
  di Authentik avverte che imporre un tema puo' andare contro le impostazioni di accessibilita' di chi guarda;
- il file dei servizi dell'ingresso ha una cartella in piu' (`marca`, in sola lettura): dopo l'aggiornamento dello
  stack la sua installazione si rifa' da sola (alfa.39), ed e' quello che fa riscrivere il file dell'ingresso;
- chi installa lo stack con un altro marchio oggi deve cambiare i file di `marca/`: una cartella a parte per il
  marchio di chi installa (che un aggiornamento non tocchi) e' da fare prima di pubblicare.


hCaptcha sulla richiesta di accesso: Andrea, 25/11 alle 17:11, "Per ora non mettiamola". Il modulo delle richieste
resta aperto a chiunque, e ogni richiesta va comunque approvata. Da riprendere se arrivano richieste fasulle (TAK
Portal lo prevede: due chiavi nelle sue impostazioni, `HCAPTCHA_SITE_KEY` e `HCAPTCHA_SECRET_KEY`).

**Un gateway per piu' server, conversione nel server (alfa.47 con mesh2tak 1.23.0, 26/11).** Andrea, 25/11: "Vorrei
un gateway che puo' instradare verso diversi server, magari la conversione e il passaggio dei dati al server tak si
fa direttamente dentro il server stesso"; poi "Dobbiamo stare molto attenti a non rompere nulla che blocchi
l'utilizzo sul server principale" e, sul ritorno verso le radio da piu' server, "l'ideale sarebbe che le
comunicazioni funzionino sempre in entrambi i sensi, ma credo ci si possa lavorare dopo". Fatta la prima tappa:
un gateway lavora come sempre per il suo server e in piu' manda una copia dei pacchetti ricevuti a un altro, che
li converte (stesso programma del gateway, servizio senza privilegi) e ascolta soltanto. Nello stack il
certificato per scrivere sulla mappa lo crea il modulo, come per Node-RED (pulsante "Certificato per i gateway in
ascolto": un programma, un canale, sola scrittura). Scelte di Claude, dette ad Andrea: il convertitore porta sul
server un ambiente Python con le librerie Meshtastic (un'installazione in piu', che ad Andrea non piace: l'alternativa
era convertire sul Raspberry e mandare il risultato, peggiore per i doppioni tra gateway); si installa solo quando
si approva il primo gateway in ascolto. Restano: due gateway sullo stesso server senza doppioni, il ritorno verso
le radio, e solo alla fine se anche il server principale passa alla conversione nel server.

**Il certificato dei gateway in ascolto legge oltre che scrivere (ramo `rete-radio-ascolto-legge`, 1/12; entrato in
`main` il 5/12 con la `2.1.3`, vedi in fondo "La rete radio nei due sensi").** Nella revisione del 1/12 e' emerso che
con la sola scrittura il convertitore non riceve niente dal TAK Server, quindi non sa chi e' collegato via internet e
porta sulla mappa anche la copia arrivata dalla radio di quelle persone (il loro telefono si vede tornare indietro la
propria posizione; con l'app ICARO, che si presenta con l'identificativo della sua radio, le due fonti si alternano
sullo stesso segnaposto). Con lettura e scrittura vale la stessa regola del gateway. Leggere non fa trasmettere niente
a un gateway in ascolto (dal 5/12 leggere serve anche a portare alle radio quello che arriva dal TAK Server, per i
gateway che affidano la conversione al server). Dopo l'unione, chi ha gia' premuto "Certificato per i gateway in
ascolto" lo preme di nuovo.

## Ancora da decidere

- Come fare la prima installazione dei moduli necessari in un colpo solo (vedi sopra): una pagina che chiede
  tutto all'inizio e installa in fila, oppure lasciare la strada guidata di oggi. In sospeso per volontà di
  Andrea (19/11). Insieme a quella: se "Installa" debba cercare da sé l'ultima versione uscita.

- Se far ripartire l'elenco ogni notte, per dare un limite (un giorno) a password cambiate e chiavi di
  arruolamento scadute che l'elenco ricorda. Contro: per qualche secondo, di notte, il TAK Server non
  legge utenti e gruppi, e non è ancora provato che cosa vede un telefono che si collega proprio allora.
  Da decidere dopo averlo provato in laboratorio.

- Se aprire a tutti la richiesta di accesso al portale (oggi è come la lascia TAK Portal: aperta), e se
  metterci davanti un controllo contro i programmi automatici (hCaptcha).
- Le email del portale: da collegare alla posta dello stack quando quella sarà provata.
- Le domande aperte dei profili (vedi [quadro.md](quadro.md)).

**Verso una versione non alfa (26/11/2026).** Andrea, alle 16:35: "Quando usciremo con una versione non alpha?".
Claude ha proposto di fermare le funzioni nuove (solo correzioni e prove) e di rimandare APRS e Hub ICARO a dopo la
beta. Andrea, alle 16:40: "Aprs lo possiamo fare dopo senza problemi, hub Icaro e' una parte importante". Quindi:

- **APRS (`aprs2tak`) si fa dopo la beta.**
- **L'Hub ICARO resta in programma**: e' l'unica funzione nuova ammessa prima della beta. Nasce come modulo
  aggiuntivo, quindi non installato non tocca il resto; aspetta il pacchetto Docker del gestore e i consumi del
  Raspberry (le regole sono nel documento "ICARO in Docker: cosa si aspetta lo stack takit").
- Per il resto dello stack valgono solo correzioni e prove. Criteri detti ad Andrea per la beta: le prove mai fatte
  in laboratorio (posta, archivio fuori dal server, ripristino sullo stesso server, arruolamento di prova,
  certificato per un programma, aggiornamento del pacchetto del TAK Server, spegnimento con avviso) e una settimana
  di laboratorio acceso senza correzioni. Per la stabile: installazione da zero su un secondo server con ripristino,
  federazione con quel server, un telefono vero, un gateway radio vero, le cose "prima di un server vero".

**La conservazione dei dati del TAK Server (alfa.50, 26/11/2026).** Andrea, alle 19:55: "sul server tak ufficiale e
su infratak c'e' tutta una parte che serve a non far crescere i database all'infinito. Penso sarebbe una buona cosa
sapere cosa fa e se e' utile". Letto sul sorgente pubblico 5.7 e su infra-TAK: il TAK Server ha uno strumento suo
(Data Retention) che di fabbrica tiene tutto per sempre e non parte mai; infra-TAK aggiunge il controllo della
grandezza e la pulizia ordinaria (gia' presi il 19/11), piu' la cancellazione a pezzi quando la pulizia ufficiale si
blocca e la compattazione con pg_repack (non presi: servono a database di decine di GB e non si scrivono senza uno
su cui provarli). Quello che mancava allo stack non e' di infra-TAK: e' impostare la regola. Proposta di Claude: 30
giorni per posizioni e chat, missioni e file per sempre. Andrea, alle 20:01: "Per il momento va bene".

- "Controlla il database del TAK Server" dice anche che cosa e' impostato, e lo segnala se e' "per sempre";
- pulsante "Imposta la conservazione dei dati" (pagina del TAK Server): giorni per le posizioni, giorni per le chat
  (0 = per sempre), con conferma. Lo stack imposta lo strumento ufficiale (`/Marti/api/retention/policy` e
  `/service/schedule`, pulizia ogni notte alle 02:30 dell'orologio del TAK Server): a cancellare e' il TAK Server;
- e' l'unica aggiunta fatta dopo il blocco delle funzioni, oltre all'Hub ICARO: serve a un server che deve reggersi
  da solo. Pulsanti per modulo: da 12 a 16 al massimo (il TAK Server ne ha 13);
- limite noto, **tolto con la alfa.51**: le regole stanno in `conf/retention/*.yml` del pacchetto, che non andava nei
  backup.

**Le regole di conservazione non si perdono (alfa.51, 26/11/2026).** Andrea, alle 20:32: "impostato" (30 e 30 sul
laboratorio, con il TAK Server 5.8 vero: le domande lette sul sorgente 5.7 valgono anche li'). Guardando dove
mettere le regole nei backup e' venuto fuori un errore piu' vecchio, della alfa.27:

- **nei backup**: il TAK Server ha un dato in piu', "conservazione", la cartella `tak/conf/retention`. Un backup
  fatto prima non ce l'ha e si rimette lo stesso (le regole restano quelle di adesso);
- **a un pacchetto nuovo del TAK Server**: "Aggiorna il TAK Server al pacchetto caricato" cercava le regole in
  `tak/retention/*.yml`. Li' il pacchetto tiene solo gli script; le regole sono in `tak/conf/retention` (sorgente
  pubblico: `file:conf/retention/retention-policy.yml`, e la regola di costruzione `copyFullRetentionServiceSpec`).
  Con il pacchetto vero le regole sarebbero tornate a "per sempre" senza dirlo, e le missioni archiviate
  (`tak/mission-archive`, che il pacchetto nuovo ha gia' come cartella) sarebbero rimaste con il pacchetto di prima.
  Ora passano tutte e due: sono i file che anche l'aggiornamento ufficiale mette da parte e rimette;
- la prova non se n'era accorta perche' il pacchetto finto era fatto come lo immaginava il codice. Ora il pacchetto
  finto ha la forma di quello vero, letta sul sorgente. **Lezione**: un finto costruito sulle stesse ipotesi del
  codice non prova le ipotesi; la forma del pacchetto vero va letta (o chiesta al laboratorio) prima.

**Il primo "Rimetti un backup" in laboratorio, e due errori (alfa.52, 26/11/2026).** Andrea, alle 22:23, con il
risultato del ripristino e un rapporto per l'assistenza. Il ripristino ha rimesso tutti e sei i moduli (216 secondi) e
ha detto "✔"; due minuti dopo "Controlla il database del TAK Server" e' fallito e il TAK Server non rispondeva piu'.

- **Che cosa e' successo** (dal rapporto): alle 21:15:45 UTC, mentre il ripristino reinstallava la rete radio, tutti i
  contenitori dello stack sono stati riavviati insieme. Il database del TAK Server, fermato di forza dopo 10 secondi,
  e' ripartito come contenitore ma senza PostgreSQL dentro (3 MB di memoria, "Connection refused" dal TAK Server).
- **Primo errore, dello stack dalla alfa.20**: `motore.py`, `ricarica_ingresso`, componeva il comando togliendo l'ultimo
  pezzo di quello del modulo (`base[:-1]`). Per un modulo fatto di servizi del server (la rete radio) quel comando non
  finisce con un file: ne usciva `docker compose -p takit ... --env-file <file dell'ingresso> restart`, senza `-f`, e
  Docker Compose senza un file prende il progetto dai contenitori accesi. **Ogni installazione o reinstallazione della
  rete radio ha riavviato tutto lo stack**, in silenzio (l'uscita del comando non si mostrava): con ogni probabilita' anche alle 14:55 dello
  stesso giorno, con la alfa.47. Corretto; a Docker non si chiede piu' nulla per un modulo senza contenitori.
  Le prove non se n'erano accorte: guardavano che il comando finisse con il file dell'ingresso e "restart", non che ci
  fosse `-f`. Ora ogni comando di Docker Compose visto dalle prove del motore deve nominare il suo file.
- **Secondo guaio, non ancora capito**: perche' PostgreSQL non sia ripartito. Le altre volte (riavvio del server del
  25/11, 14:55 del 26/11) e' ripartito. Nel rapporto mancava il registro del contenitore del database: ora c'e' (due
  giorni, senza le righe ripetute dello script d'avvio), con i programmi accesi dentro e la risposta di `pg_isready`.
  Lo script ufficiale d'avvio (`configureInDocker.sh`) lancia PostgreSQL in sottofondo e poi resta in `tail`: non
  passa il segnale di arresto, quindi ogni arresto del contenitore finisce di forza dopo l'attesa. Da decidere, dopo
  aver letto il registro, se fermare PostgreSQL con garbo prima di fermare il contenitore.
- **Terzo errore, dello stack**: il ripristino provava ogni modulo appena riacceso e non guardava piu'. Ora, dopo
  l'ultimo modulo, c'e' un controllo finale con la misura della sorveglianza (fino a 3 minuti): un modulo che alla fine
  non risponde e' un errore, scritto per primo.
- **Quarto**: "Fai ripartire il TAK Server", che e' anche il rimedio automatico, faceva ripartire solo il TAK Server.
  Se a non rispondere e' il database, ora fa ripartire prima lui; se non torna, non tocca il TAK Server e chiede il
  rapporto.
- Riuscito, e confermato sul server vero: backup di com'era prima (51,5 MB, anche su R2), i tre database rimessi
  (Authentik 264 MB, TAK Server, TAK Portal), le cartelle, "conservazione" (3 file, 331 byte: la cartella
  `tak/conf/retention` nel pacchetto 5.8 vero c'e'), il registro dei programmi, la rete radio, Node-RED.
- **Lezione**: una prova che guarda come finisce un comando non dice che il comando e' giusto; i comandi verso Docker
  vanno guardati interi.

**Il database del TAK Server che non riparte dopo un arresto di forza (alfa.53, 26/11/2026).** Dal secondo rapporto
di Andrea (23:01), che con la alfa.52 porta il registro del contenitore del database: PostgreSQL ha provato a
partire e si e' chiuso in 80 millisecondi ("pg_ctl: could not start server"); lo script del contenitore non riprova e
resta acceso a scrivere "non pronto". Ipotesi (righe e ragionamento in `docs/laboratorio.md`): un file "sono acceso"
rimasto dall'arresto di forza, con dentro un numero di processo che alla partenza dopo era di un altro programma.

- "Fai ripartire il TAK Server" (e quindi il rimedio automatico): se nel contenitore del database PostgreSQL non e'
  acceso, toglie `postmaster.pid` e i `.s.PGSQL.*.lock` e fa ripartire il contenitore; se PostgreSQL e' acceso ma non
  ancora pronto (si avvia, rilegge il suo diario) aspetta e non tocca niente. Togliere quei file e' sicuro solo perche'
  PostgreSQL non e' acceso e la cartella dei dati la usa quel contenitore soltanto.
- rapporto: il registro di PostgreSQL (`$PGDATA/log`), i file rimasti con il numero scritto dentro, dove sta la
  cartella dei dati e che cosa e' montato nel contenitore.
- **Non fatto, e da decidere con i fatti in mano**: la cura alla radice, cioe' far partire il contenitore del database
  con un involucro dello stack che toglie quei file all'avvio e ferma PostgreSQL con garbo quando arriva il segnale di
  arresto. Cambia `servizi/compose.yaml`, quindi il contenitore si rifa': prima va verificato sul laboratorio che la
  cartella dei dati stia davvero nel volume (`/var/lib/postgresql/data` e' il percorso scritto nello stack dalla prima
  versione; il pacchetto 5.8 usa PostgreSQL 18 e uno script d'avvio diverso da quello del sorgente 5.7).
- Il rimedio di prima aveva detto "✔ ripartito" con il database fermo: guardava che le porte cominciassero un
  collegamento cifrato. Ora guarda il database prima di toccare il TAK Server.

**Il database del TAK Server parte e si ferma attraverso un involucro dello stack; tolto l'archivio del diario
(alfa.54, 27/11/2026).** Dal terzo rapporto di Andrea (righe in `docs/laboratorio.md`).

- **La causa del 26/11 e' riprodotta**, su un PostgreSQL vero: un file `.s.PGSQL.5432.lock` rimasto da un arresto di
  forza, con dentro un numero di processo che alla partenza dopo e' di un altro programma. Nel contenitore i numeri
  ricominciano da capo a ogni avvio: PostgreSQL parte di solito con il 10 (il file porta 10, e' "lui", lo ignora); il
  26/11 e' partito con il 9, il suo programma dei registri ha preso il 10, e PostgreSQL ha concluso che un altro era
  gia' in funzione. Una volta su quattro delle ultime partenze dopo un arresto di forza. La riga FATAL del laboratorio
  manca ancora (sta nel registro del giovedi'): il rapporto ora la cerca in tutti i registri.
- **Perche' ogni arresto era di forza**: lo script ufficiale del contenitore lancia PostgreSQL e resta in `tail -f
  /dev/null`; il segnale di arresto di Docker non arriva a PostgreSQL, e dopo 10 secondi Docker spegne tutto.
- **Cura**: `moduli/nucleo-tak/servizi/avvio-db.sh`, montato in sola lettura e messo come primo programma del
  contenitore del database (`entrypoint`). Toglie `postmaster.pid` e i `.s.PGSQL.*.lock` (all'avvio del contenitore
  nessun PostgreSQL puo' essere acceso, e la cartella dei dati la usa quel contenitore soltanto), lancia lo script
  ufficiale senza cambiarlo, e al segnale di arresto fa `pg_ctl stop -m fast`. `stop_grace_period: 90s`. E' una
  differenza voluta dalle istruzioni ufficiali, scritta in testa a `compose.yaml`: lo script ufficiale resta quello.
  Il rimedio della alfa.53 resta, per i contenitori nati prima.
- **Verificato sul laboratorio prima di rifare il contenitore**: la cartella dei dati e' nel volume
  (`/var/lib/postgresql/data` = `PGDATA` = `show data_directory`).
- **Archivio del diario**: il pacchetto 5.8 ha `archive_mode = on` e `archive_command = cp "%p"
  "/var/lib/postgresql/archivedir/%f"`, cartella che nel contenitore non c'e'. Nel sorgente pubblico 5.7 quelle righe
  stanno solo nella variante a piu' database (`docker/hardened/full`, con pgpool). Con un database solo l'archivio non
  serve; fallendo, tiene tutti i file del diario per sempre: su un server con molti telefoni riempie il disco. Lo
  stack mette `archive_command = 'true'` con `ALTER SYSTEM` (file `postgresql.auto.conf` nella cartella dei dati, resta
  se il contenitore si rifa'; si toglie con `ALTER SYSTEM RESET archive_command`) a ogni installazione del TAK
  Server (`servizi/comune.sh`, `sistema_il_diario`); non spegne `archive_mode`, che vorrebbe un riavvio del database.
  Provato su un PostgreSQL vero: dopo dieci secondi l'archivio non risulta piu' fermo e i file vengono riusati. Non
  scelto: creare la cartella (si riempirebbe lei, e nessuno la svuota). "Controlla il database del TAK Server" dice
  quanto occupa il diario e avvisa se l'archivio e' fermo (anche di notte, cioe' per posta).
- Il TAK Server riparte se il suo database e' partito dopo di lui (`database_partito_dopo` in `dopo.sh`).
- Il rapporto: righe FATAL di tutti i registri di PostgreSQL, stato del diario e dell'archivio, registro di oggi
  senza le righe dell'archivio che fallisce.
- **Da tenere a mente per il server vero** (non lo stack: infra-TAK): se il suo TAK Server e' in Docker con lo stesso
  pacchetto, ha con ogni probabilita' lo stesso archivio che fallisce. Da guardare quando si prepara il passaggio.

**"Riavvia" aspetta che il modulo risponda; il rapporto non nasconde piu' "passato: 12" (alfa.55, 27/11/2026).**

- Il 27/11 alle 10:10 UTC "Riavvia" del TAK Server aveva detto "✔ è stato riavviato" in 11 secondi, con il suo
  database fermo: il motore guardava soltanto che Docker (o systemd) avesse eseguito il comando. Ora, dopo il
  riavvio, misura il modulo con la stessa misura della sorveglianza (`salute.misura`, compreso il controllo in
  piu' di ogni scheda: per il TAK Server il database visto da dentro) e aspetta fino a 300 secondi
  (`aspetta_che_risponda` in `strumenti/motore.py`). Risponde: "✔ ... è stato riavviato e risponde". Non risponde:
  errore, con il perche' e con che cosa fare. Un modulo senza controllo nella scheda passa subito. "Spegni" non
  cambia.
- Non scelto: far partire da li' il rimedio ("Fai ripartire"). Chi preme "Riavvia" deve sapere com'e' andata; i
  rimedi restano della sorveglianza, che dopo tre giri li fa da sola.
- Il rapporto toglieva tutto quello che segue una parola che comincia per "pass" e i due punti: "Collaudo passato:
  ••• moduli rispondono". Ora "pass" da solo conta quando la parola finisce li' (`pass=`, `db_pass:`,
  `keystorePass=`) o e' `password`, `passphrase`, `passwd`, `passcode`, `passkey` con quello che segue.
- Nessun file sotto `servizi/`: l'aggiornamento dello stack non rifa' nessuna installazione.

**Niente "versione 3.0"; il modulo Collegamento; il laboratorio automatico (2/12/2026).**

- Il 2/12 era stato scritto un piano per una "3.0" in sei lavori, su un ramo `tre-zero`. Lo stesso giorno Andrea l'ha
  cancellato ("cancelliamo tutto quello che è legato alla versione 3.0") tenendo il codice già provato: il piano e
  il nome non esistono più, il ramo si chiama `collegamento`.
- **Collegamento** (Andrea: "un modulo come il Connectivity di infra-TAK, attivabile secondo necessità: così il
  pacchetto è sempre pronto indipendentemente dalla macchina"; e dopo aver visto il primo pezzo: "il loro modo mi
  sembra migliore: studia bene come fanno e facciamo qualcosa come il loro, anche prendendo parti del loro lavoro o
  qualcosa di migliore"). Un solo stack e un solo file di installazione; nessuna domanda sul tipo di macchina. Studiato
  il codice di infra-TAK 10.4.8-alpha e rifatto come il loro:
  - **modulo aggiuntivo** `collegamento` (spento di fabbrica; in uso quando l'impianto ha la voce `collegamento`), con
    cinque pulsanti: "Misura la rete", "Prepara la chiave per il relay", "Collega il relay", "Prova le porte da
    fuori", "Scollega il relay"; e il controllo del tunnel per la sorveglianza;
  - **misura**: indirizzo con cui si esce (STUN, e due servizi HTTPS di riserva), primi sei salti verso internet,
    classe A / B / C come loro (router solo, doppio router, rete di un operatore), con il caso della strada "muta";
  - **relay**: una macchinetta con indirizzo pubblico fisso. Lo stack ci entra via SSH con una chiave sua, manda
    `moduli/collegamento/relay/relay.sh` (adattato dal loro), genera sul posto le chiavi del tunnel, lo apre;
  - **prova delle porte**: collegandosi all'indirizzo pubblico del relay, cioè facendo la strada dei telefoni;
    senza relay un collegamento fallito non si chiama rosso ma "non si può dire da qui".
  - Diverso dal loro, apposta: nessuna chiave privata da caricare (lo stack mostra la sua chiave pubblica, da
    incollare dal fornitore quando si crea il relay); le porte girate sono quelle dichiarate dalle schede dei moduli
    (a loro è successo più volte di dimenticarne una), mai la 22; lo script del relay non si scarica da internet;
    niente pacchetti Python in più; regole del relay in catene proprie, riscritte per intero a ogni passaggio.
  - Lasciato fuori per ora: gestione del Wi-Fi e Wi-Fi di servizio, DDNS con apertura delle porte, NetBird; il
    programma di prova sul relay.
  - **Il relay si aggiorna da solo** (2/12/2026, sera; commit `f587476` e `bcfdda9`): quando si installa o si toglie
    un modulo e dopo "Aggiorna lo stack", lo stack confronta le porte e lo script con quelli che il relay ha avuto
    l'ultima volta e, se sono cambiati, rimanda lo script e rifà le regole. C'è anche il pulsante "Aggiorna il
    relay", che lo fa comunque. Le chiavi del tunnel non cambiano e il tunnel non si spegne: la prima versione,
    dove non c'è systemd, lo spegneva e riaccendeva, e per una ventina di secondi da fuori non passava niente
    (trovato dal laboratorio automatico, che ora toglie le regole al relay e controlla che tornino). Il muro del
    fornitore resta a mano: lo stack non lo può toccare, e lo ricorda a ogni aggiornamento.
  - Guida passo passo per creare il relay: `docs/relay-guida.md`. I passi nel pannello del fornitore vengono dalla
    sua documentazione, non da una prova fatta.
  - Il primo accesso su una macchina non raggiungibile è il **secondo accesso** della console (porta 19392, con
    password), che c'è già: l'idea dei certificati interni per questo era sbagliata (in locale i nomi non portano
    alla macchina).
  - "Guarda il collegamento a internet" resta nella pagina Sistema e in `installa.sh`: è la sintesi della misura,
    senza i salti.
- La prova delle porte da fuori senza relay non si può fare da dentro: lo si dice, e si indica la prova vera (un
  telefono in rete cellulare). Il certificato pubblico resta la prova che le porte 80 e 443 si raggiungono.
- **Certificati interni** (`"certificati": "interni"` nell'impianto): l'ingresso se li firma da solo. Nati per il
  laboratorio automatico; saranno anche il primo accesso alla console su una macchina che internet non raggiunge.
- **Laboratorio automatico**: vedi `docs/laboratorio-automatico.md`.

**La beta: `2.0.0-beta.1` (4/12/2026).**

- Le due condizioni scritte il 26 e 27/11 sono soddisfatte: una settimana senza correzioni sul ramo `main` (dal 27/11
  al 4/12 nessun commit) e il collaudo sul laboratorio vero, 12 su 12, con un rapporto senza riavvii, senza rimedi e
  senza errori nei registri (vedi `docs/laboratorio.md`).
- La beta e' la alfa.55 con il nome cambiato: `VERSIONE` e la prova che la legge. Il confronto tra versioni
  (`ripristino.chiave_della_versione`) metteva gia' "beta" dopo "alfa": un backup fatto con la alfa.55 si rimette
  sulla beta.1, e la prova c'era gia'.
- Che cosa vuol dire "beta" qui: lo stack sta in piedi da solo per una settimana e tutte le sue prove passano su un
  server vero. Che cosa non vuol dire: non e' mai stato usato da telefoni veri, da un gateway vero o sotto carico, e
  non e' mai stato installato da una persona diversa da Andrea.
- Scopo, detto da Andrea il 2/12: una console che funzioni da sola e sia disponibile per il pubblico; prendera' il
  posto della console di infra-TAK in uso, e di quel server si portano solo i domini (tutto il resto riparte da
  zero). Nessun programma di trasloco.
- Il ramo `collegamento` (modulo Collegamento, laboratorio automatico) resta fuori da `main` finche' Andrea non
  decide di farlo entrare.

**"Aggiorna tutto"; le nuove installazioni partono dalle versioni piu' recenti; il ramo `collegamento` entra in `main`
(4/12/2026, `2.0.0-beta.2`).**

- Andrea, dopo l'aggiornamento di TAK Portal alla 2.1.4 (un commit per segnarla "provata", un altro "Aggiorna lo
  stack", il portale reinstallato): "le nuove installazioni devono sempre partire dalle versioni piu' recenti
  pubblicate, tutto il sistema degli aggiornamenti e' un po' macchinoso". Alla proposta in tre punti ha risposto
  "B, vai con tutti e tre i punti e fai entrare il ramo collegamento".
- **Prima installazione** (punto 1, scelta B: "l'ultima pubblicata da almeno tre giorni"). Realizzata come "l'ultima
  rimasta senza correzioni per tre giorni": con la regola alla lettera, il 4/12 pomeriggio un server nuovo avrebbe
  preso TAK Portal 2.1.0, cioe' la versione corretta quattro volte nei due giorni dopo. Detto ad Andrea. Deve
  passare il controllo di compatibilita' del modulo; altrimenti vale la versione di riserva della scheda, e
  l'installazione dice perche'. `aggiornamenti.assestata`, `aggiornamenti.per_una_installazione_nuova`,
  `motore.versione_per_una_installazione_nuova`.
- **Che cosa non e' cambiato, apposta**: le versioni nuove di un modulo gia' installato si propongono appena escono
  (Andrea, 19/11: dopo una release di mesh2tak deve poter aggiornare subito). I tre giorni valgono solo per chi
  installa da zero, che non ha scelto niente.
- **L'elenco a mano delle versioni provate non si allunga piu'** (punto 3): via l'avviso "non e' tra quelle provate da
  chi cura lo stack". Il controllo di compatibilita' sul server e il codice annotato la prima volta bastano; chi cura
  lo stack non deve essere nel giro per ogni versione che esce (Andrea, 23/11: il server deve essere autonomo).
- **"Aggiorna tutto"** (punto 2): backup, stack, controllo, moduli compatibili, collaudo, riepilogo. E' una fila di
  pulsanti gia' esistenti messi in coda uno alla volta (`strumenti/aggiorna_tutto.py`), non un secondo modo di
  aggiornare: quello che riesce a mano riesce da li', e viceversa. Scelte:
  - se il backup non riesce si ferma; senza backup attivi va avanti e lo scrive nel riepilogo;
  - un modulo che non si aggiorna non ferma gli altri: il collaudo si fa comunque e il giro finisce con un errore;
  - l'avviso dello stack "ripartira' il TAK Server, premi di nuovo" viene premuto la seconda volta dal giro: la
    conferma di "Aggiorna tutto" dice gia' che i telefoni possono scollegarsi;
  - non parte mai da solo, e il pacchetto del TAK Server resta fuori (va scaricato da tak.gov).
- **Il ramo `collegamento` in `main`**: modulo Collegamento (provato solo con un relay finto), laboratorio automatico
  (ora gira anche su `main`, con `[laboratorio]` nel messaggio), certificati interni per le prove, `premi.py`. La
  prova con un relay vero resta da fare.
- **Non provato**: una prima installazione vera di TAK Portal, rete radio e Node-RED con la scelta della versione (il
  laboratorio automatico installa solo ingresso e login); "Aggiorna tutto" su un server con il TAK Server.

**Fuori dalla beta: `2.0.0`, e numerazione progressiva (4/12/2026).**

- Andrea, dopo il giro di "Aggiorna tutto" riuscito sul laboratorio vero (12 su 12): "vorrei uscire dalla beta e
  iniziare con le versioni con la numerazione progressiva".
- La `2.0.0` e' la beta.2 con il modulo Revisione degli interventi (entrato poco prima da un'altra sessione) e il
  numero cambiato. Nessun altro file di codice.
- **Numerazione delle versioni** (regola per chi pubblica su `main`), tre numeri:
  - il terzo sale di uno a ogni pubblicazione che cambia qualcosa che gira su un server: una correzione, un
    ritocco (`2.0.0` -> `2.0.1`);
  - il secondo sale di uno, e il terzo torna a zero, quando entra un modulo nuovo o una funzione nuova per chi
    amministra (`2.0.4` -> `2.1.0`);
  - il primo sale solo se un server non potesse piu' aggiornarsi con il pulsante: da evitare;
  - un commit che cambia solo documenti o prove non cambia il numero;
  - il numero si cambia nello stesso commit della modifica: la riga `VERSIONE` in `console/takit_console.py`. Niente
    piu' "alfa", "beta" o altro dopo il numero.
- Che cosa dice "2.0.0", e che cosa no (detto ad Andrea): tutte le prove passano, il laboratorio vero ha retto una
  settimana e "Aggiorna tutto" ci funziona. Non dice che sia stato usato in un intervento: nessun telefono vero,
  nessun gateway vero, nessun relay vero, nessuna installazione fatta da un'altra persona; Collegamento e Revisione
  sono entrati lo stesso giorno. Il repository e' ancora privato e l'unico server e' il laboratorio: il numero non
  espone nessuno. Prima di renderlo pubblico quelle prove vanno fatte.

**Rifiniture senza funzioni nuove: `2.0.1` (4/12/2026).**

- Andrea: "senza mettere nuove funzioni, possiamo rendere qualcosa piu' fluido e meno macchinoso? Rifiniamo dove
  possiamo". Proposti otto punti; ha detto di fare i primi sei, e per il settimo ha deciso: "l'installazione va in
  automatico sui moduli necessari e rimane a decisione dell'utente sui moduli aggiuntivi" (da fare, sara' la 2.1.0).
- Che cosa cambia per chi amministra:
  1. "Stack aggiornato dalla versione 2.0.0 alla 2.0.1", non piu' i codici di git; il collaudo dice "stack 2.0.1
     (codice)". Se il numero non cambia (documenti, prove) lo dice com'e'.
  2. Il giro "Aggiorna tutto" lascia tra le ultime operazioni i passi veri e il riepilogo, non piu' cinque voci
     uguali; mentre va, il Riepilogo dice a che punto e'.
  3. Le righe con cui Docker dice a che punto e' ogni contenitore non escono piu' nei risultati; si vedono se Docker
     non riesce.
  4. "Controlla le schede", e quindi il collaudo, non elenca piu' le note per chi sviluppa i moduli.
  5. Pagina Sistema: "Aggiorna tutto" e' il pulsante grande (prima la pagina lo metteva tra le azioni delicate, in
     fondo e chiuso: errore della 2.0.0, a Andrea era stato detto "il primo pulsante"); i passi singoli e gli
     strumenti di chi cura lo stack stanno in un elenco chiuso. Da qui un pulsante in evidenza resta grande anche se
     chiede conferma.
  6. `README.md` riscritto (diceva ancora "tappa 0", "niente e' mai stato acceso su una macchina") e
     `docs/installazione.md`: la guida di una pagina per chi installa da zero. **Mai seguita da un'altra persona.**
- Lasciato com'e', per scelta di Andrea: ogni commit su `main` fa comparire "c'e' una versione nuova".
- Da fare, non in questa versione: i moduli necessari che si installano da soli (2.1.0); dire che cosa premere per
  una versione che aspetta la prova su una copia, e la soglia di memoria della prova di notte (Authentik 2026.11).

**I moduli necessari si installano da soli, e il primo amministratore del login lo crea lo stack: `2.1.0` (4/12/2026).**

- Andrea, sulla 2.0.1: "Il pulsante aggiorna tutto e' in uno stile completamente diverso dagli altri pulsanti presenti
  nel menu sistema. L'elenco chiuso puo' avere anche solo il nome strumenti. Penso che tu possa procedere con la
  versione 2.1.0."
- Pagina Sistema: "Aggiorna tutto" torna una riga come le altre, la prima; nessun pulsante grande. L'elenco chiuso si
  chiama "Strumenti". Il pulsante di conferma di una riga che non e' un pericolo ha il colore dei pulsanti normali.
- Prima installazione automatica (decisione di Andrea del 4/12: "l'installazione va in automatico sui moduli necessari
  e rimane a decisione dell'utente sui moduli aggiuntivi"). Come funziona sta in `docs/console.md`, "Prima
  installazione". Scelte fatte scrivendola:
  - parte solo su un server nuovo (il file dell'impianto scritto da `installa.sh` in quel momento, niente di
    installato). Sul laboratorio vero non cambia niente;
  - il TAK Server non si puo' installare da solo: servono il pacchetto di tak.gov e i dati dei certificati. Li' la
    console aspetta, e lo dice; il portale parte da solo appena il TAK Server c'e';
  - dopo un'installazione non riuscita non riprova: una seconda prova uguale alla prima non insegna niente, e sul TAK
    Server costa dieci minuti. Decide chi amministra dopo aver letto l'errore;
  - parte subito alla fine di `installa.sh`, anche se il dominio non porta ancora alla macchina: l'ingresso si
    installa lo stesso e i certificati arrivano quando il dominio e' a posto. **Non provato**: che cosa fanno login e
    portale installati prima che il dominio risponda.
- Trovato preparando l'installazione automatica (**un buco, detto ad Andrea**): lo stack non creava il primo
  amministratore del login. Authentik, finche' nessuno lo fa, a chiunque apra l'indirizzo del login fa scegliere la
  password di `akadmin` (la "prima impostazione"): chi ci arriva per primo e' amministratore di tutto. Ne' il
  risultato dell'installazione ne' `docs/installazione.md` dicevano di farlo; sul laboratorio era stato fatto a mano
  il 16/11. Con il login che si installa da solo la pagina sarebbe rimasta aperta finche' qualcuno non se ne
  accorgeva. Adesso: segreto nuovo `IDENTITA_PRIMA_PASSWORD`, passato ad Authentik come
  `AUTHENTIK_BOOTSTRAP_PASSWORD` (all'avvio, finche' il server non risulta impostato, Authentik crea `akadmin` con
  quella password solo se non c'e', e chiude la prima impostazione; sta su tutti e due i contenitori perche' lo fa
  quello che parte per primo; letto sul sorgente della 2026.8.7); dopo l'installazione il risultato dice com'e' messo `akadmin`; pulsante
  "Scarica la password del primo amministratore" (consegna una volta, solo finche' la password e' quella di fabbrica).
  Su un server gia' impostato Authentik ignora la variabile, e in ogni caso un `akadmin` che c'e' non viene toccato.
  Caso limite, detto: un server mai impostato dalla pagina e a cui `akadmin` e' stato tolto se lo vede ricreare con
  la password di fabbrica.
- Aggiornando il laboratorio vero alla 2.1.0 l'installazione del login si rifa' da sola (sono cambiati i suoi file):
  il login si ferma per un paio di minuti.
- Provato: prove al banco (`prova_prima_installazione.py`, `prova_elenco.py`); laboratorio automatico, dove ingresso e
  login si installano senza che nessuno prema, la prima installazione si ferma al TAK Server, `akadmin` nasce con la
  password di fabbrica e l'indirizzo del login porta alla pagina per entrare, non piu' alla prima impostazione. Il primo
  giro del laboratorio ha fatto scoprire che al primo avvio il login risponde un paio di minuti prima che `akadmin`
  ci sia: il controllo adesso aspetta. Non provato: TAK Server e
  portale nel giro automatico (manca il pacchetto), e tutto questo su un server nuovo vero.

**La prima installazione e' guidata, e la password di akadmin la chiede il terminale: `2.1.1` (4/12/2026).**

- Andrea, un'ora dopo la 2.1.0: "L'installazione deve essere automatica ma guidata passo passo sulle parti che
  richiedono l'intervento del futuro amministratore, la prima password per akadmin deve essere scelta durante il
  processo di installazione". Claude l'aveva letta come "tutto nella pagina"; Andrea ha precisato: "Si' il terminale
  deve chiedere la password da dare ad akadmin".
- Che cosa cambia rispetto alla 2.1.0:
  - `installa.sh` chiede la password di `akadmin` (due volte), prima di far partire l'installazione automatica. Via il
    pulsante "Scarica la password del primo amministratore": la password a caso resta, ma e' solo provvisoria e non
    la vede nessuno (serve a non lasciare il login aperto al primo che passa nei minuti prima che arrivi quella vera);
  - nel Riepilogo la carta "Prima installazione" e' una guida: i passi di chi amministra si fanno li' (caricare il
    pacchetto, scrivere i dati dei certificati), anche mentre un modulo si installa; dati quelli, il TAK Server
    parte da solo. Nessun "Installa" da premere.
- Scelte fatte scrivendola:
  - della password sul server va solo l'impronta, nel formato in cui Authentik le conserva; la calcola il comando del
    terminale. Scartato: passarla ad Authentik in chiaro come `AUTHENTIK_BOOTSTRAP_PASSWORD` (resterebbe nel file dei
    segreti, nei backup e nell'ambiente dei contenitori); scartato anche `AUTHENTIK_BOOTSTRAP_PASSWORD_HASH`
    (l'impronta contiene `$`, che nei file letti da Docker Compose vuol dire altro);
  - l'impronta si applica solo se `akadmin` ha ancora la password provvisoria o nessuna: una password gia' sua non
    si tocca. Quindi il comando `scegli-password` non e' un modo per rientrare se la si dimentica;
  - se chi installa non sceglie la password (tre tentativi sbagliati), l'installazione va avanti lo stesso e la
    guida resta aperta con il comando da lanciare;
  - la password scelta deve stare alle regole delle password nuove della console: almeno 12 caratteri, solo
    caratteri della tastiera senza accenti (un'impronta calcolata qui e una calcolata da Authentik devono dare lo
    stesso risultato).
- Provato: prove al banco; laboratorio automatico, dove la password (a caso, in un file) arriva ad Authentik vero e
  Authentik stesso conferma che apre `akadmin` e che quella provvisoria non vale piu'. Non provato: la domanda nel
  terminale fatta a una persona, e la carta della guida usata da un browser su un server nuovo.

**La rete radio nei due sensi: `2.1.3` (5/12/2026).**

- Andrea, 5/12: "Ok attiviamo tutta la nuova trasmissione bidirezionale sullo stack". Prima: il 2/12 "l'instradamento
  del solo pacchetto dati e la conversione sullo stack sara' l'architettura principale una volta che andremo a
  introdurre lo stack come server di riferimento", e il 3/12 "in tutte le nuove installazioni la logica standard deve
  essere quella della traduzione sul server".
- Che cos'e': con mesh2tak 1.27.0 un gateway puo' non parlare con il TAK Server. Manda al server della rete i
  pacchetti che riceve dalla radio; li' lo stesso programma del gateway (il "convertitore", un servizio per gateway)
  li converte e parla con il TAK Server, e quello che dal TAK Server va alle radio lo fa trasmettere al Raspberry.
  Dalla 1.28.0 ogni gateway nuovo nasce cosi'. Che cosa va in aria lo decide il Raspberry (solo pacchetti TAK, solo
  il canale della squadra, un tetto di tempo radio suo); la chiave del canale non esce dal Raspberry.
- Dove sta il lavoro (Andrea, 5/12: "ma tutti questi aggiornamenti non dovrebbero stare in mesh2tak?"). In mesh2tak
  tutto quello che e' di mesh2tak: la conversione, il controllo dei convertitori, i file dopo un ripristino. Nello
  stack solo quello che solo lo stack puo' fare: il certificato, che crea il TAK Server dello stack. Una prima
  versione di questa `2.1.3` controllava i convertitori leggendo i file interni di mesh2tak: tolta prima di
  pubblicarla, perche' si sarebbe rotta in silenzio al primo cambio dentro mesh2tak. E non serve: un convertitore
  fermo lo avvisa gia' mesh2tak, con la posta dello stack ("Gateway X: non collegato al TAK Server", dopo 10 minuti,
  con il motivo); ripeterlo dallo stack manderebbe due email per lo stesso guasto. Quello che mancava davvero, l'avviso
  del certificato dei convertitori in scadenza, e' in mesh2tak 1.29.0.
- Che cosa cambia nello stack: il programma del pulsante "Certificato per i gateway in ascolto" scrive **e legge**
  nel suo canale (era sola scrittura). Leggendo riceve quello che dal TAK Server va alle radio; con la sola
  scrittura la conversione nel server andrebbe in un senso solo. Il nome del pulsante resta quello, perche' e' il nome
  che mesh2tak 1.28.0 scrive nel suo messaggio quando il certificato manca; descrizione e testi dicono che serve a ogni
  gateway nuovo. **Chi l'aveva gia' premuto lo preme di nuovo.**
- Scelte fatte scrivendola:
  - nessuna versione "provata" alzata e nessuna riga nuova in `versioni-provate.txt` (regola del 4/12): su un server
    che ha gia' la rete radio le versioni nuove di mesh2tak si propongono da sole. La versione di riserva della scheda
    resta la 1.23.0, che non sa convertire per i gateway nuovi: **una rete radio installata da zero che cadesse sulla
    riserva va aggiornata prima di approvare un gateway nuovo**. Da rivedere se capita;
  - il certificato resta un pulsante con il canale scritto a mano: il canale del TAK Server non si puo' indovinare.
    Finche' non e' premuto, l'approvazione di un gateway nuovo si ferma con il messaggio di mesh2tak;
  - dopo un ripristino il certificato dei convertitori resta valido: il backup del TAK Server ne conserva la CA e i
    permessi (scheda di `nucleo-tak`, "certificati" e "UserAuthenticationFile.xml").
- Provato: prove al banco dello stack; in mesh2tak 776 prove automatiche, con sshd e Caddy veri, gateway e
  convertitore nei due sensi con radio e TAK Server finti. **Non provato: niente di tutto questo con un Raspberry, una
  radio e un TAK Server veri.** La prima prova dal vero e' quella del laboratorio, passi in `docs/laboratorio.md`
  ("La rete radio nei due sensi in laboratorio").
- Resta: il gateway di casa lavora ancora per takit e li' converte da solo; portarlo allo stack e' una scelta a parte.
- Resta: la console non rinnova i certificati dei programmi (ripremendo il pulsante ridà quello che c'e'). Per i
  convertitori conta: quando scade quel certificato si fermano tutti i gateway nuovi insieme. mesh2tak 1.29.0 lo
  avvisa 30, 7 e 1 giorno prima; il rinnovo dalla console va fatto prima di quella data.

**La posta dello stack anche al login e al portale; "Password dimenticata?": `2.2.0` (5/12/2026).**

- Andrea, con il testo dell'opzione di infra-TAK ("Push this relay (localhost:25) and your From address into Authentik
  so recovery emails and other Authentik mail use the same relay"): "in infratak c'è questa opzione, noi non l'abbiamo,
  se la impostiamo possiamo usare il servizio di reporting anche di tak portal". Poi: "quindi per le nuove
  installazioni una volta impostata la posta di servizio vengono collegati in automatico anche authentik e tak portal?"
  (sì).
- Detto ad Andrea: sono **due impostazioni separate**. Quella di Authentik serve alle sue email ("password
  dimenticata"); TAK Portal ha le sue (Locate, l'email ai nuovi utenti, gli avvisi sulle richieste di accesso). In
  infra-TAK funzionano tutte e due perché l'Email Relay le scrive in entrambi i posti. Qui lo stack scrive tutte e due
  da "Posta di servizio"; era in sospeso dal 19/11 ("le email del portale: da collegare alla posta dello stack quando
  quella sarà provata").
- Come funziona: `docs/console.md`, "La posta del login e del portale"; per chi scrive un modulo,
  `docs/contratto-moduli.md` ("La posta, per un programma che manda email da solo").
- Scelte fatte scrivendola:
  - diretti al fornitore, niente Postfix sul server (infra-TAK lo usa): un programma in meno da tenere acceso e
    aggiornare. Authentik controlla il certificato del fornitore (Django 5.2, `ssl.create_default_context`);
  - il flusso "Password dimenticata?" è quello d'esempio di Authentik (`blueprints/example/flows-recovery-email-
    verification.yaml`, uguale nella 2026.8.7 e nella 2026.11.0) con quattro differenze. **La prima è di sicurezza**:
    nell'esempio `activate_user_on_success` è `true`, e l'identificazione trova anche gli utenti disattivati (letto sul
    sorgente 2026.11.0: `stages/identification/stage.py`, `get_user`; nessun passo controlla `is_active`). TAK Portal
    disattiva un utente con `is_active=false`: con l'esempio, chi è stato disattivato e legge ancora la sua posta si
    riattiverebbe da solo con "password dimenticata". **infra-TAK ha questo difetto** (`app.py`,
    `_ensure_authentik_recovery_flow`: `'activate_user_on_success': True`, rimesso a ogni "Configure Authentik"), e
    sul server in funzione l'opzione risulta impostata: detto ad Andrea, che lo segnala lui. Letto sul codice, non
    provato sul server in funzione (che non si tocca);
  - finisce con l'uscita invece che con l'ingresso: con l'ingresso, arrivando dal collegamento dell'email (che il
    fornitore fa passare dal suo contatore dei clic), il browser non manda il biscotto dell'avamposto e la risposta è
    un 400. Lo documenta infra-TAK, visto con Brevo (agosto 2026);
  - nel portale lo stack accende le email solo quando scrive un trasporto nuovo: chi amministra il portale le può
    spegnere, e restano spente finché la posta dello stack non cambia. Le voci di trasporto invece sono sempre quelle
    dello stack (una scritta a mano nel portale, con la posta dello stack impostata, viene sostituita). Senza posta
    dello stack, una posta scritta a mano nel portale non si tocca;
  - quando la posta cambia o si toglie, la console rifà da sola l'installazione di login e portale: Authentik legge
    le impostazioni solo quando parte. Il login si ferma un paio di minuti (come in infra-TAK, dove "Configure
    Authentik" fa ripartire server e lavoratore);
  - una posta "senza cifratura" (solo verso 127.0.0.1, un programma del server) non va ai moduli: da un contenitore
    quel nome non porta al server;
  - il pulsante "Manda un'email di prova dal login" manda l'email subito, dal lavoratore del login, e non con il
    comando di Authentik (`ak test_email`): quello la mette in coda e aspetta la risposta solo 10 secondi. Nel primo
    giro del laboratorio automatico, con il lavoratore acceso da un minuto e ancora occupato, ha detto "non è partita"
    di un'email che sarebbe partita dopo.
- Pubblicata su `main` il 5/12/2026 alle 13:16, su decisione di Andrea ("Pubblica"), dopo il resoconto con il
  difetto di infra-TAK e i limiti del portale.
- Provato (giro 47513712389 sul commit `cd54ec1`, Authentik 2026.8.7): 1180 prove al banco; laboratorio automatico con
  un fornitore di posta finto (Mailpit) e un certificato suo: "Imposta la posta" dal pulsante vero, la console rifà da
  sola l'installazione del login, il login dice che non riconosce chi ha firmato il certificato del fornitore
  (finché i suoi contenitori non se ne fidano: Authentik lo controlla davvero), poi l'email di prova del login arriva,
  e "Password dimenticata?" è percorso tutto da un programma (email in italiano, "Continua", collegamento aperto da un
  altro browser e che non vale due volte, password debole rifiutata, password nuova scritta, utente disattivato che
  resta disattivato, nome che non c'è senza email). Non provato: il portale (il laboratorio automatico non ha il TAK
  Server); Authentik 2026.11 (quella del laboratorio vero: il codice letto è lo stesso); tutto questo con Brevo vero.

**Da infra-TAK: il codice per chi amministra e il limite alle password sbagliate: `2.3.0` (7/12/2026).**

- Andrea: "Il nostro stack è meglio o peggio di infratak? Sii il più schietto e sincero possibile". Risposta di
  Claude: oggi infra-TAK è più affidabile perché usato sul campo e seguito dal suo autore (9.610 prove automatiche
  contro 1.169, molte più funzioni); lo stack è più adatto al CNSAS ma non provato sul campo, e lo conosce solo Claude.
  Poi Andrea: "Prendiamo tutto il codice possibile e migliora da infratak allora".
- Detto ad Andrea: prendere *tutto* il codice non conviene (l'affidabilità di infra-TAK viene dall'uso, non dal
  codice; il codice portato qui diventa codice nuovo da riprovare; ogni riga in più la conosce solo Claude). Si prende
  l'esperienza, e il codice dove un pezzo delicato si adatta. Scelte di Andrea: nessuna funzione nuova per la squadra
  ("Nessuna per ora": niente video, CloudTAK, Federation Hub); il secondo fattore "Sì, per chi amministra".
- **Errore di Claude, corretto subito**: nel primo elenco aveva messo "pulizia automatica del disco" (c'è dal 19/11,
  presa da infra-TAK) e "nome e logo CNSAS nel login" (il login ha il marchio takit; lo stemma del Soccorso Alpino
  Andrea aveva deciso il 26/11 di non metterlo, perché lo stack sarà pubblicato). Aveva guardato lo studio del 18/11
  invece del codice. Lezione: un elenco di "che cosa manca" si fa sul codice di oggi.
- Andrea: "Non abbiamo installato fail2ban?". Sì, per l'accesso al server dal terminale (prigione `sshd`, pulsante
  "Attiva il blocco dei tentativi", scelta del 21/11). infra-TAK usa fail2ban anche per il login, la sua console, le
  pagine pubbliche di TAK Portal e la 8089. Per il login lo stack usa invece il conto che Authentik tiene già: un
  blocco di fail2ban sulle porte delle pagine, con Docker, ha bisogno di regole del firewall in più, facili da
  sbagliare. Pagine pubbliche del portale e 8089: da guardare dopo.
- Come funziona: `docs/console.md`, "Il codice per chi amministra e il limite alle password sbagliate".
- Scelte, letto sul sorgente di Authentik 2026.8.7 e 2026.11.0 (uguali in questo):
  - il passo di fabbrica del secondo fattore (ordine 30) resta com'è: chiede il codice a chi ne ha uno, salta gli
    altri. Un passo in più (ordine 31) lo fa configurare a chi amministra e non l'ha (`not_configured_action:
    configure`), deciso da una regola valutata quando il passo arriva (`ak_is_group_member`,
    `ak_user_has_authenticator`). Un passo uguale per tutti chiederebbe il codice due volte: il "ricordati" del
    secondo fattore (un biscotto) vale per un passo solo (`stages/authenticator_validate/stage.py`);
  - Authentik, aprendo il collegamento dell'email di "Password dimenticata?", non fa entrare: il recupero finisce con
    l'uscita, poi si entra dal login con il codice. Il recupero non scavalca il codice;
  - il limite: la regola "reputation" di Authentik (`policies/reputation`) con un passo di rifiuto all'ordine 15. Il
    conto scende di uno a ogni password sbagliata, fino a -5 e non oltre (impostazioni di sistema di Authentik: per
    questo il limite è di 5 password, non 10 come nel primo giro, dove il login non si fermava mai). Ogni accesso
    riuscito ridà un punto, fino a +5 (secondo giro del laboratorio: dopo un accesso riuscito, 5 password sbagliate
    lasciavano il conto a -4 e il login non si fermava): chi è entrato da poco ha fino a 10 tentativi; di fabbrica vale un giorno, qui 30 minuti
    (`AUTHENTIK_REPUTATION__EXPIRY`). Per nome e non per indirizzo: con il relay il ritorno è mascherato
    (`moduli/collegamento/relay/relay.sh`) e tutti arriverebbero dallo stesso indirizzo, quindi un blocco per
    indirizzo fermerebbe tutti per gli errori di uno (vale anche per fail2ban). Chi amministra è escluso: lo
    protegge il codice, e un blocco sul suo nome sarebbe un modo di chiuderlo fuori;
  - un interruttore per spegnere il codice, per un guasto (per esempio l'orologio del server sbagliato: i codici
    dipendono dall'ora). Stessa regola di sempre: chi amministra non deve poter restare chiuso fuori.
- Non preso: il resto di "Hardened" di infra-TAK (secondo fattore per tutti gli utenti, blocco dopo un periodo di
  inattività): per i volontari che entrano dal portale con il telefono, sul campo, costa più di quello che protegge.
- Pubblicata su `main` il 7/12/2026 alle 12:38, su decisione di Andrea ("Sì"), dopo il resoconto con che cosa
  cambia al primo accesso e che cosa non è provato.
- Provato (giro 47807418503 sul commit `fd2286c`, Authentik 2026.8.7): 1194 prove al banco; laboratorio automatico con
  un programma che entra come una persona e calcola i codici come l'app del telefono (`prove/secondo_fattore.py`):
  akadmin configura il codice dal QR, poi entra solo con il codice giusto (uno sbagliato no); chi non amministra entra
  con la sola password; dopo cinque password sbagliate il login si ferma per quel nome, anche con quella giusta;
  akadmin, dopo sei password sbagliate col suo nome, arriva comunque al codice; "Togli il codice di un utente",
  "Spegni" e "Riaccendi" fanno quello che dicono, e Authentik applica il cambio da solo in pochi secondi. Ci sono
  voluti tre giri: il primo con una soglia di -10 (il conto non ci arriva mai), il secondo con un accesso riuscito
  appena prima delle prove (+1). Non provato: Authentik 2026.11 (quella del laboratorio vero: il codice letto è lo
  stesso), un'app vera su un telefono vero, il relay.

**Il gateway nei due sensi per takit e takit lab insieme: mesh2tak 1.30.0 (7/12/2026).**

- Andrea, 7/12: "Fino a quando chiuderemo la piattaforma di InfraTac e quindi faremo il passaggio allo stack come
  server ufficiale. La trasmissione e la ricezione da parte del Raspberry devono funzionare in parallelo su entrambi i
  server." E sui nomi: lo stack (lab.takit.org) si chiama **takit lab**, il server ufficiale di oggi (infra-TAK) si
  chiama **takit**.
- Quindi la guida del 5/12 (spostare il gateway di casa sul laboratorio, togliendolo da takit) non vale piu'.
- Prima della 1.30.0 un gateway trasmetteva alle radio per un server solo, il principale; gli altri ricevevano la
  copia dei pacchetti e basta. Con la 1.30.0 il Raspberry puo' permettere anche agli altri server di far trasmettere
  (`--inoltro-trasmette=si`, spento di serie). Tutto in mesh2tak: nello stack non cambia niente (il certificato dei
  convertitori legge e scrive dalla `2.1.3`).
- Il gateway di casa: principale resta takit (il Raspberry converte e trasmette per takit come prima, takit non si
  aggiorna); a takit lab manda la copia e da takit lab accetta pacchetti da trasmettere. Che cosa va in aria lo
  decide il Raspberry: solo pacchetti TAK, canale della squadra, per gli altri server al massimo il tempo radio
  impostato (a parte quello di takit: in tutto fino al doppio); lo stesso oggetto arrivato da tutti e due va in aria
  una volta.
- Da fare: takit lab con la rete radio alla 1.30.0 e il pulsante del certificato ripremuto; sul Raspberry
  `sudo bash installa-ponte-meshtastic.sh --inoltro-trasmette=si`. Passi nel documento del progetto
  "gateway-casa-takit-e-takit-lab".
- Provato: prove automatiche di mesh2tak con due TAK Server finti (dai due verso le radio, una volta sola lo stesso
  oggetto, senza permesso niente). Non provato con il Raspberry, le radio e i due TAK Server veri.

**Revisione della 1.30.0 e mesh2tak 1.30.1 (9/12/2026).**

- Andrea, 9/12: "Rivedi il lavoro fatto da opus e dimmi se cambi qualcosa", poi "Fai tutte le correzioni del caso".
- In mesh2tak 1.30.1: lo stesso oggetto arrivato dai due server nello stesso istante non va piu' in aria due volte
  (controllo del doppione nello stesso lucchetto della trasmissione); il tempo radio di gateway e altri server
  insieme non supera il 10% di legge (agli altri il tempo impostato solo fin dove resta spazio: 3 e 3, 8 e 2).
- Nello stack: solo il commento del pulsante del certificato, che diceva ancora "per un gateway in ascolto il
  convertitore non trasmette mai".
- Da sapere, e scritto nella guida: con `--inoltro-trasmette=si` le prove su takit lab non sono piu' silenziose.
  Quello che si scrive nel canale del certificato va in aria sulle radio vere.
- Controllato: la regola "una volta sola" tiene anche con i contrassegni che ogni TAK Server aggiunge al messaggio
  (provato con la libreria vera). Resta non provato con Raspberry, radio e TAK Server veri.

**2.3.1: l'elenco di utenti e gruppi torna a rispondere dalla memoria con Authentik 2026.11 (9/12/2026).**

- Come è venuto fuori. Andrea, 9/12: "Rivedi il lavoro fatto da opus e dimmi se cambi qualcosa". Rileggendo il
  sorgente di Authentik per la `2.3.0` (limite alle password), nel file dell'avamposto LDAP
  (`internal/outpost/ldap/bind/memory/memory.go`) le due versioni non sono uguali: nella 2026.8.7 l'esito di un
  controllo di nome e password va in memoria per `time.Until(scadenza dell'ingresso)`; nella 2026.11.0, prima, c'è
  "session cookie has no expiry (session_duration=0), skipping bind cache". Lo stack scriveva apposta un ingresso
  senza durata (`seconds=0`, decisione del 18/11): nella 2026.8 una scadenza che non c'è diventa una durata negativa,
  che per quella memoria vuol dire "per sempre"; nella 2026.11 vuol dire "non mettere in memoria".
- Il rapporto del laboratorio vero, mandato da Andrea lo stesso giorno, lo conferma: nel registro dell'elenco quella
  riga a ogni domanda del TAK Server, ogni controllo dell'utente di servizio da 840 a 1067 millesimi di secondo, il
  login al 98% di un processore e il suo database al 68%, carico 3 su 4 processori, con sei utenti e nessun telefono.
  È il sovraccarico del 18/11. Il laboratorio reggeva perché è vuoto.
- Perché nessuno se n'è accorto: il controllo dello stack ("Controlla l'elenco", il passo dopo l'installazione, la
  prova di una versione nuova su una copia) guardava l'impostazione (`bind_mode: cached`), non che cosa l'elenco fa.
  Nello stesso rapporto diceva "✔ L'elenco risponde dalla sua memoria". La prova sulla copia ha dato la 2026.11 per
  compatibile.
- Che cosa cambia:
  - l'ingresso del flusso dell'elenco dura dieci anni (`days=3650`): una scadenza vera e lontana, cioè "in memoria
    finché l'elenco non riparte", nella 2026.8 e nella 2026.11. Stesso prezzo deciso il 18/11: una password cambiata
    o una chiave di arruolamento scaduta, per l'elenco, restano buone finché l'elenco non riparte. Non una durata
    breve (infra-TAK usa un'ora): nella 2026.8 un controllo rifatto alla scadenza e fallito per un guasto momentaneo
    resta in memoria come rifiuto senza scadenza, e capiterebbe all'utente di servizio. La 2026.11 questo non lo fa
    più: quando lo stack non girerà più con la 2026.8 una durata più breve si può riprendere in mano;
  - la prova dell'elenco misura: dopo il primo controllo dell'utente di servizio lo rifà due volte e scrive il tempo
    del più veloce (riga `TEMPO`). Dalla memoria sono pochi millesimi di secondo; oltre 150 non è memoria
    (`TAKIT_ELENCO_MEMORIA_MS`). "Controlla l'elenco" e il passo dopo l'installazione lo dicono come errore; la
    prova di una versione nuova su una copia dà la versione per non compatibile;
  - il portale, che guarda solo l'impostazione, ora dice "è impostato per rispondere dalla sua memoria".
- Non cambiato, da decidere: la guardia ogni cinque minuti guarda ancora solo se l'elenco è pronto. Il suo rimedio è
  far ripartire l'elenco, che qui non rimedierebbe; servirebbe un avviso senza rimedio, che oggi la sorveglianza dei
  moduli non ha.
- Da studiare a parte: `updateinterval="60"` nella configurazione del TAK Server. infra-TAK sostiene, citando la guida
  di configurazione 5.7 e 5.8, che l'unità sia il millesimo di secondo: se è così, il TAK Server non tiene mai in
  memoria i gruppi e chiede all'elenco a ogni domanda, che è quello che si vede. Era già tra le cose da vedere
  (`docs/laboratorio.md`, `docs/studio-infra-tak.md`). Va letto sulla guida ufficiale prima di toccarlo.
- Andrea, 9/12, dopo il resoconto della revisione: "Fai una sola pubblicazione con dentro tutto gli aggiornamenti".
  Nella stessa versione, quindi:
  - **chi amministra senza il codice.** Chi amministra e non ha ancora configurato il codice è escluso dal limite
    alle password e non ha il codice: akadmin, se si entra sempre con un altro nome; tutti, con "Spegni il codice".
    La proposta fatta ad Andrea era togliere l'esclusione a chi non ha ancora il codice. Scrivendola, non regge:
    "akadmin" è un nome che conosce chiunque, e cinque password sbagliate ogni mezz'ora lo terrebbero fuori dal
    login proprio mentre deve entrare per configurare il codice; e con "Spegni il codice", che serve quando qualcosa
    è già rotto, chi amministra diventerebbe bloccabile. La regola scritta il 7/12 vale di più: "chi amministra non
    deve poter restare chiuso fuori". L'esclusione resta com'è. Si aggiunge un controllo tra quelli del server
    (gruppo sicurezza, `vigilanza._codice`): chiede al login chi amministra e chi ha un codice confermato, e dopo un
    giorno senza lo dice come avviso, per nome, con che cosa fare; lo stesso se il codice resta spento più di un
    giorno. Guarda e basta;
  - **il messaggio del blocco**: "al massimo 30 minuti", perché il conto vale dal primo errore e non dall'ultimo;
  - **Authentik 2026.11 nel laboratorio automatico**: il login sale alla 2026.11 per la strada di chi amministra, e
    lì si riprovano l'elenco, il codice per chi amministra e il limite alle password.
- Trovato dal primo giro del laboratorio sulla 2026.11 (48271594344): **dalla 2026.11 la password di un utente non
  si scrive più sull'utente** (`User.set_password` risponde "Use PasswordDevice.set_password()"; sta in un oggetto a
  parte, `authentik.stages.password.models.PasswordDevice`). Si era fermato lì il programma di prova, che crea il suo
  utente. Nello stack lo fa un posto solo: la password scelta per akadmin alla prima installazione
  (`servizi/primo-amministratore.sh`), che sulla 2026.11 sarebbe rimasta "in attesa" per sempre. Ora prova prima la
  strada nuova. **Scritto leggendo il sorgente, non provato sulla 2026.11**: quella strada non si percorre finché le
  installazioni nuove partono dalla 2026.8 (la scheda), e la prova da zero del laboratorio automatico la percorrerà
  il giorno che la scheda passerà alla 2026.11. Sulla 2026.8 non cambia nulla (provato). Da sapere anche: la 2026.11
  ha un blocco suo dopo N password sbagliate (`failed_attempts_before_lockout`, spento di fabbrica, e si sblocca solo
  a mano): non lo usiamo, resta quello della `2.3.0`.
- Lasciato fuori, e detto ad Andrea: il limite alle password sulla porta dell'arruolamento (8446). Lì nome e password
  si provano senza limite, e gli errori fatti lì contano per il blocco della pagina del login. Un blocco messo nel
  flusso dell'elenco finirebbe nella memoria dell'elenco: un rifiuto dato a nome e password giusti resta finché
  l'elenco non riparte (lo documenta anche infra-TAK), cioè mezz'ora di blocco diventerebbe un blocco senza fine. E
  nel laboratorio automatico non c'è il TAK Server per provarlo. Serve prima un modo di svuotare quella memoria.
- Provato (giro 48278109150 sul commit `200ce8d`): 1202 prove al banco; laboratorio automatico, 26 minuti. Sulla
  2026.8.7: "Controlla l'elenco" dice che risponde dalla memoria, 4 millesimi di secondo; il giro di sorveglianza
  chiede al login vero chi amministra e chi ha il codice. Poi il login sale alla **2026.11.0** per la strada di chi
  amministra: la prova sulla copia misura la memoria (4 millesimi) e dà la versione per compatibile; dopo
  l'aggiornamento l'elenco risponde dalla memoria (nel suo registro "authenticated from session", 0 millesimi,
  nessun "skipping bind cache"); akadmin configura il codice dal QR, uno sbagliato non entra, chi non amministra
  entra con la sola password, dopo cinque password sbagliate il login si ferma per quel nome e per akadmin no; la
  sorveglianza dice "Non ha ancora configurato il codice: akadmin" e poi "Chi amministra ha il codice (1 su 1)".
  Due giri: il primo si è fermato nel programma di prova (la password dell'utente di prova, vedi sopra).
- Non provato: il passaggio dalla `2.3.0` alla `2.3.1` su un login già alla 2026.11 con il TAK Server e il portale
  accesi (è quello che farà il laboratorio vero); la password di akadmin scelta alla prima installazione su una
  2026.11; l'avviso dopo un giorno intero senza codice (al banco sì, su un server no).
- Pubblicata su `main` il 9/12/2026, su decisione di Andrea ("Fai una sola pubblicazione con dentro tutto gli
  aggiornamenti"), dopo il giro riuscito.
- **Confermata sul laboratorio vero il 10/12/2026** (due rapporti mandati da Andrea, 18:55 e 18:58 UTC, stack
  `0cac84b`, cioè la `2.4.0` che la contiene; Authentik 2026.11, TAK Server e portale accesi). "Aggiorna tutto" delle
  16:57 UTC: login reinstallato in 19 secondi, collaudo 12 su 12. Poi: "✔ L'elenco risponde dalla sua memoria (un
  controllo rifatto: 3 millesimi di secondo)"; nel registro dell'elenco ogni controllo dell'utente di servizio è
  "authenticated from session" in 0 millesimi, nessun "skipping bind cache"; a cinque minuti dall'avvio il login
  lavora al 2% di un processore e il suo database al 2% (il 9/12: 98% e 68%), carico 0,86; il TAK Server risponde
  al portale in 0,0-0,1 secondi (il 9/12: 0,6-0,9). Era il "non provato" di questa versione: l'aggiornamento su un
  login già alla 2026.11 con TAK Server e portale accesi. Il primo dei due rapporti è di un minuto dopo un riavvio
  del server (chiesto da Andrea dalla console alle 18:52, dopo il nucleo nuovo del sistema installato la mattina):
  lì il carico e i "CHIUSO" del TAK Server sono quelli dell'avvio, non un guasto. Misurato a cinque minuti
  dall'avvio e senza telefoni: sotto carico vero resta da vedere.

**I canali scelti da un elenco: `2.4.0` (9/12/2026), sul ramo `canali-a-scelta`.**

- Andrea, 9/12, davanti a "Certificato per i gateway in ascolto": "non posso scegliere il/i gruppi da assegnare da un
  elenco a discesa? e poterli modificare nel tempo?".
- Che cos'e': nei campi `canali` la pagina mostra una casella per ogni canale che esiste, piu' una riga per uno che
  non c'e' ancora. I canali che esistono sono i gruppi `tak_` del login (TAK Portal), senza i ruoli: li rilegge il
  giro di guardia con la chiave con cui lo stack gestisce il login (`strumenti/canali.py`); il servizio web la chiave
  non la vede. Formato 17 delle schede: `"ricorda": true` su un campo `canali`.
- La rete radio: il pulsante del certificato accetta piu' canali (la stessa opzione di `certmod` ripetuta) e
  ritrova segnati quelli dell'ultima volta riuscita. Ripremuto, li sostituisce.
- Scelte fatte scrivendola:
  - caselle e non un menu a discesa: se ne scelgono piu' d'uno, e su un telefono un menu a scelta multipla si usa
    male;
  - l'elenco si rilegge ogni cinque minuti e non all'apertura del pulsante: chi serve la pagina non ha la chiave del
    login, e non la deve avere. Per un gruppo appena creato resta la riga da scrivere;
  - "ricorda" lo chiede la scheda, campo per campo: nella federazione ogni volta si parla di un altro server, e
    ritrovare segnati i canali di quello di prima sarebbe sbagliato;
  - un modulo alla volta: "Crea il certificato per un programma" e Node-RED restano con un canale scritto a mano.
- Provato: prove al banco (login finto, pagina aperta in un browser con un elenco finto); nel laboratorio automatico
  l'elenco letto dal login vero. **Non provato: piu' canali su un TAK Server vero** (`certmod -g A -g B`: lo dice la
  guida, qui non c'e' un TAK Server per provarlo). Se il TAK Server lo rifiuta il pulsante si ferma e i canali di
  prima restano: con un canale solo il comando e' quello di sempre.
- In `main` dal 9/12 sera: Andrea, "Cerchiamo di non avere troppi rami aperti. Quelli conclusi direi che possono
  tornare nel principale".
- **Per il ramo `hub-icaro`** (ancora aperto, di un'altra sessione): anche li' c'e' un "formato 17" delle schede,
  per un'altra cosa (`pagina.altre`). Il 17 adesso e' questo, dei canali ricordati: al rientro in `main` quello di
  `hub-icaro` diventa il **18** (`strumenti/controlla.py`, la sua scheda, le sue prove e `contratto-moduli.md`).

**I rami: pochi e corti (9/12/2026).**

- Andrea, 9/12: "Cerchiamo di non avere troppi rami aperti. Quelli conclusi direi che possono tornare nel
  principale, no? O e' meglio lasciare molti rami come stiamo facendo ora?".
- Regola: un ramo per un lavoro non finito; quando e' provato e Andrea lo decide entra in `main` e **il ramo si
  cancella subito**. Un ramo gia' entrato che resta non serve a niente e fa credere che ci sia lavoro in sospeso; due
  rami aperti a lungo finiscono per pestarsi (vedi sopra: due "formato 17").
- Da una sessione di Claude un ramo non si puo' cancellare (GitHub lo rifiuta su quel collegamento: per questo si
  erano accumulati). Li toglie GitHub da solo, a ogni arrivo in `main` (`.github/workflows/rami.yml`): i rami il cui
  ultimo commit e' gia' nella storia di `main` e ha piu' di dodici ore (uno appena aperto non si tocca), e quelli
  scritti in `.github/rami-superati.txt` con il loro ultimo commit (lavoro entrato in `main` per un'altra strada).
  Un ramo tolto per sbaglio si riapre spingendolo di nuovo.
- Il 9/12 vanno via cosi': `collegamento`, `da-infratak`, `due-uno`, `guida`, `posta-moduli`, `rete-radio-due-sensi`,
  `rifiniture`, `tre-zero` (tutti in `main`), `canali-a-scelta` e `rete-radio-ascolto-legge` (superati: le due
  modifiche del secondo sono in `main` dalla `2.1.3`). `elenco-memoria` al primo arrivo in `main` dopo dodici ore.
  Resta `hub-icaro`, che ha lavoro suo. In mesh2tak lo stesso file toglie i rami di prova `prove/...` gia' pubblicati.
- Nel laboratorio automatico l'elenco dei rami provati torna a essere solo `main`: chi apre un ramo di lavoro
  aggiunge il suo nome, e lo toglie quando entra.

**Dopo "Riaccendi il codice" il login puo' metterci tre minuti (9/12/2026, sera).**

- Portando la `2.4.0` in `main` il laboratorio automatico si e' fermato due volte di fila al passo del codice per chi
  amministra, fase "riacceso": dopo 120 secondi akadmin entrava ancora con la sola password. A mezzogiorno, con lo
  stesso codice, erano bastati 56 secondi. Con un'attesa piu' lunga (`prove/secondo_fattore.py`, fino a otto minuti,
  e dice quanto ci ha messo): **175 secondi**, poi tutto il giro e' passato, canali compresi. Non era un guasto dei
  canali: e' Authentik che applica il file quando gli pare.
- Il pulsante diceva "in pochi secondi": ora dice che puo' metterci fino a tre minuti e che fino ad allora si entra
  ancora senza codice. Da guardare, per chi cura il login: se tre minuti sono troppi dopo un guasto, serve un modo
  per farglielo applicare subito.

**2.4.1 (pubblicata l'11/12/2026, preparata sul ramo `in-attesa`): il rapporto dice che cosa scrive il TAK Server di `updateinterval`; via la riga "Oggi" dalle schede (10/12/2026).**

- Andrea, 10/12, sui due punti rimasti dalla revisione del 9/12: "Non so su che base scegliere quei due punti". Scelto
  da Claude, con le ragioni, e accettato: il limite alle password sulla porta dell'arruolamento (8446) si rimanda a
  prima di spegnere infra-TAK, con le prove dei telefoni (corretto male blocca gli arruolamenti fino a un riavvio
  dell'elenco); `updateinterval` non si tocca finché non si sa l'unità, perché cambiarlo ritarda l'arrivo ai
  telefoni di un cambio di gruppo, e oggi ogni domanda all'elenco costa zero (login al 2%).
- Il rapporto per l'assistenza riporta le righe dello schema del TAK Server (`CoreConfig.xsd`, accanto a
  `CoreConfig.xml`) che parlano di `updateinterval`. Legge e basta; se lo schema non c'è lo dice.
- Andrea: "Ok teniamo lì pronta questa modifica, vediamo se ce ne sono altre da far uscire assieme". Tenuta
  sul ramo `in-attesa`, provata al banco, fino alla pubblicazione (in fondo a questa voce). Il laboratorio automatico non ha il TAK Server, quindi
  lì quella riga dirà solo che lo schema non c'è.
- Nello stesso messaggio: "C'è anche la parte scheda e dettagli tecnici da rivedere, dentro ci sono continui
  raffronti e rimandi con infra tak. Che non hanno senso su una release pubblica". Guardato che cosa la console
  mostra davvero di un modulo: l'unico posto era la riga **"Oggi"** dei "Dettagli tecnici" ("Oggi lo fa infra-TAK."
  più una nota), che veniva dalla voce `oggi` di ogni scheda: chi faceva quel lavoro sul server takit in funzione.
  Serviva a noi per il passaggio; a chi installa lo stack altrove non dice niente, e in tre schede c'erano nomi,
  date e indirizzi nostri.
  - **Tolta la voce `oggi`**: dalle 17 schede, dalla pagina, dallo stato che la console dà alla pagina, dal quadro
    (`docs/quadro.md`, via la colonna "Oggi lo fornisce") e dalla scheda di un modulo nuovo. Il formato delle schede
    resta 16: una scheda scritta prima (un'estensione) può averla ancora, viene accettata e non si guarda.
  - Restano "Che cos'è", "Da dove viene" (progetto, come lo si usa, licenza: sono la provenienza, e vanno dette),
    "Dati nei backup", "Segreti".
  - Tolti anche: il confronto con infra-TAK dalla descrizione del profilo `centrale`; "preso da collega-icaro.sh di
    Takit-admin" dalla provenienza di ICARO; `pc-andrea` come esempio di nome di una chiave (ora `pc-ufficio`); il
    dominio `takit.org` come esempio nella domanda di `installa.sh` e in un errore (ora `tak.example.org`).
  - Una prova tiene pulite schede, profili e quadro: niente infra-TAK, console di prima, nomi di persone, "deciso
    con".
  - **Non toccato, e detto ad Andrea**: i commenti nel codice e le intestazioni di provenienza (dove c'è codice
    adattato da infra-TAK vanno tenute: lo chiede la licenza, vedi `docs/provenienza.md`); i documenti in `docs/`
    (questo diario, `laboratorio.md`, `studio-infra-tak.md`, la storia dentro `console.md`, `architettura.md`,
    `tappe.md`): sono la storia del lavoro, pieni di rimandi a infra-TAK, al laboratorio e alle decisioni. Per una
    pubblicazione vanno separati dalla guida per chi installa: è un lavoro a parte, da decidere.
  - Le note tolte, perché non si perdano (com'era il server takit in funzione per ogni modulo, al 10/12/2026):

  | Modulo | Chi lo faceva | Nota |
  |---|---|---|
  | `accesso-server` | nessuno | Sul server in funzione l'accesso dal terminale si imposta a mano. |
  | `carte-offline` | nessuno | Non esiste. È uno dei due moduli che mancano rispetto all'obiettivo 'con o senza rete dati'. Va chiarito con il gestore di ICARO che cosa copre già l'app. |
  | `collegamento` | nessuno | Deciso con Andrea il 2/12/2026: lo stesso stack e lo stesso file di installazione per un server fisso e per una macchina portatile; questo modulo si accende solo dove serve. Fatto come il Connectivity di infra-TAK, da cui vengono lo schema del relay e le classi di rete (docs/provenienza.md). Provato nel laboratorio automatico con un relay finto; mai con un relay vero. |
  | `copie` | takit | Sul server in funzione c'è la copia di Takit-admin verso Cloudflare R2, con un elenco fisso di cose da copiare. Questa legge le schede. |
  | `federazione` | nessuno | Sul server takit la federazione non è accesa. |
  | `flussi` | infra-TAK | Node-RED installato dalla console infra-TAK. Il flusso degli elicotteri scrive sul canale Elicotteri con un certificato dedicato. |
  | `icaro` | takit | Sul server takit il collegamento al login l'ha creato collega-icaro.sh di Takit-admin il 15/11/2026 (funziona dal 16/11). Questo modulo fa lo stesso dalla console. |
  | `identita` | infra-TAK | Authentik con il suo collegamento LDAP, installati dalla console infra-TAK. L'indirizzo pubblico va rilevato dal server. |
  | `ingresso` | infra-TAK | Caddy installato e configurato dalla console infra-TAK; le nostre righe stanno sotto il marcatore dei blocchi aggiunti. |
  | `nucleo-tak` | infra-TAK | TAK Server 5.8 installato come pacchetto di sistema (non in Docker), in /opt/tak. Nello stack nuovo andrà in Docker: è un passaggio da provare. |
  | `portale` | infra-TAK | TAK Portal installato dalla console infra-TAK, su takportal.takit.org. ICARO dipende dagli attributi che scrive sugli utenti. |
  | `posta` | infra-TAK | Email Relay di infra-TAK verso Brevo. I nostri programmi oggi passano da un indirizzo interno di Guard Dog: è il primo filo da tagliare. |
  | `rete-radio` | takit | mesh2tak: pagina della rete su meshtastic.takit.org e un gateway a casa, accanto a infra-TAK. Dalla 1.21.0 mesh2tak si installa anche dentro lo stack, con questo modulo. |
  | `revisione` | nessuno | Sul server takit non c'è: le posizioni restano nel database del TAK Server e nessuno le riguarda. |
  | `sistema` | takit | Sul server in funzione c'è la console 1.4 di Takit-admin (admin.takit.org), che lancia gli script elencati in catalogo.json. Questa console, che legge le schede dei moduli, gira solo in prova. |
  | `sorveglianza` | takit | Sul server in funzione c'è la sorveglianza di Takit-admin, con un elenco fisso di cose da guardare. Questa legge le schede. |
  | `video` | infra-TAK | Disponibile come modulo della console infra-TAK. Se e come è usato oggi va rilevato dal server. |

- Sui documenti, Andrea (10/12): "Fai come è meglio". Deciso: **l'uscita pubblica del repository è un lavoro a parte**,
  non di questa versione. Non cambia niente di ciò che gira su un server, e una copia pulita fatta adesso sarebbe
  vecchia il giorno della pubblicazione. Misurato su `ec83bcc`: la storia dei commit non si può pubblicare (92 righe
  dei messaggi di 187 commit nominano Andrea o infra-TAK), quindi il repository pubblico sarà nuovo, fatto da una
  copia pulita, e questo resta privato; documenti di sola storia da non copiare (questo diario, `laboratorio.md`,
  `studio-infra-tak.md`, `tappe.md`, `laboratorio-automatico.md`); documenti misti da riscrivere come guida
  (`console.md`, `architettura.md`, `README.md`, `installazione.md`); 52 righe di commento in 32 file di codice che
  nominano Andrea; `provenienza.md` e le intestazioni di provenienza restano. Servirà un programma che fa la copia e
  controlla che non restino nomi, il dominio del laboratorio e rimandi al server di oggi. Da fare con le prove prima
  di spegnere infra-TAK.
- Regola da adesso: nei testi che la console mostra (schede, profili, pagina, risultati dei pulsanti) niente nomi di
  persone, niente infra-TAK, niente server takit di oggi. La storia va in questo diario.
- Andrea, 10/12 sera: "Ci sono altre cose da aggiungere prima della nuova versione? Facciamo tutto e pubblichiamo".
  Aggiunte tre cose piccole, tutte venute dai rapporti di questi giorni, e nient'altro:
  - **il rapporto dice se il server è appena partito.** Il primo rapporto del 10/12 era di un minuto dopo un riavvio:
    carico 10, TAK Server "CHIUSO" perché stava ancora partendo; è servito un secondo rapporto per sapere che non
    era un guasto. Sotto i dieci minuti dall'accensione lo scrive in testa al file e nel risultato del pulsante;
  - **i testi dicono "a chi cura lo stack"**, non "mandami" (nove risultati di pulsanti) né "allegalo alla
    conversazione" (il rapporto): erano scritti per questa conversazione, non per chi installa lo stack altrove;
  - **la chiave segreta del login, per le installazioni nuove, ha 64 caratteri** invece di 48: Authentik (Django) a
    ogni avvio scrive nel registro un avviso di sicurezza sotto i 50 ("security.W009"). Non era debole, ma chi legge
    quel registro non lo sa. Su un server già installato la chiave **non si cambia** (cambiarla butta fuori chi è
    entrato): lì l'avviso resta, ed è innocuo.
- Lasciato fuori anche stavolta: un avviso senza rimedio nella guardia per una memoria dell'elenco che smette di
  rispondere (oggi lo dicono l'installazione, "Controlla l'elenco" e la prova di una versione nuova); il limite
  sulla 8446; `updateinterval` (si aspetta la riga nuova del rapporto).
- Dal laboratorio automatico (giro 48635940307, fallito): **la prova di una versione nuova su una copia poteva
  fallire a caso** con "la copia del database non si carica". Non c'entrano le modifiche di questa versione: un
  database nuovo, mentre si prepara, accende per qualche secondo un PostgreSQL provvisorio che risponde solo dalla
  porta interna; la prova chiedeva "sei pronto?" da lì, cominciava a caricare e il provvisorio le si spegneva sotto.
  Ora lo chiede dalla rete (`pg_isready -h 127.0.0.1`), dove risponde solo quello definitivo, e se il caricamento
  fallisce dice la riga dell'errore (senza i dati). Su un server vero voleva dire una prova "non si è potuta fare"
  ogni tanto, da ripremere.
- Dalle prove automatiche (giro 48635940115, fallito): una prova del rapporto cercava le due parole "appena
  partito" in tutto il file, e il rapporto riporta anche il titolo dell'ultima modifica dello stack, che quella
  volta le conteneva. Solo la prova era sbagliata: ora cerca la riga dell'avviso.
- **Pubblicata l'11/12/2026 alle 07:41 UTC** (commit `ce3a4c1`; le prove automatiche su `main` sono passate). Andrea, il 10/12: "Ci sono altre cose da aggiungere prima della nuova versione? Facciamo
  tutto e pubblichiamo". Prima: 1224 prove al banco; laboratorio automatico passato (giro 48641594660, sul commit
  `bbfa907`: installazione da zero con la chiave lunga 64 caratteri e senza l'avviso W009, prova su una copia e
  aggiornamento del login alla 2026.11.0, elenco dalla memoria in 2-4 millesimi di secondo). Non provato dal
  laboratorio, che non ha il TAK Server: la riga del rapporto su `updateinterval` (lì dice solo che lo schema non
  c'è); la dirà il primo rapporto fatto sul laboratorio vero.

**2.4.1 confermata sul laboratorio vero; `updateinterval` è in secondi e resta a 60 (11/12/2026).**

- Rapporto di Andrea delle 08:22 UTC, stack `1fc454c`. "Aggiorna tutto" in 6 minuti: backup, stack dalla 2.4.0 alla
  2.4.1, installazione rifatta da sola di login, TAK Server e portale, collaudo 12 moduli e 12 prove su 12. Elenco
  dalla memoria in 3 millesimi di secondo ("authenticated from session", `took-ms` 0), login al 2% di un processore,
  il TAK Server risponde al portale in 0,0 secondi, nessun processo fermato per memoria.
- La "cosa da guardare" del giro è l'avviso che la versione ha rifatto l'installazione del TAK Server (ripartito
  alle 08:18:52, di nuovo in ascolto alle 08:19:33). **Causa: una riga di testo** ("mandami" diventato "a chi cura
  lo stack") in `moduli/nucleo-tak/servizi/per-i-servizi.sh`: ogni file cambiato in `servizi/` fa rifare
  l'installazione. Claude non l'aveva detto ad Andrea prima di pubblicare. In laboratorio non c'erano telefoni; su
  un server in uso sarebbero stati due-cinque minuti di telefoni scollegati per un ritocco di testo. Regola per
  ogni sessione: un ritocco di solo testo dentro `moduli/nucleo-tak/servizi/` si tiene per una versione che fa
  già ripartire il TAK Server, e prima di pubblicare si dice ad Andrea se la versione lo fa ripartire.
- **`updateinterval`**: la riga nuova del rapporto non dà l'unità. Lo schema del 5.8 dice solo
  `<xs:attribute name="updateinterval" type="xs:int" use="optional"/>`, senza spiegazioni: Claude aveva detto che
  il rapporto l'avrebbe data, e non è così. L'unità è stata letta sul sorgente del TAK Server 5.7-RELEASE-14 (il
  5.8 non è pubblicato; la riga dello schema è la stessa): `LdapAuthenticator.java` passa il valore a
  `setUpdateIntervalSeconds`, e `AbstractAuthenticator.java` programma il controllo con
  `scheduleWithFixedDelay(auth, 0, updateIntervalSeconds, TimeUnit.SECONDS)`; senza valore sono 300 secondi.
  Quindi **sono secondi**: 60 vuol dire che i gruppi di ogni utente collegato si rileggono ogni minuto. Quello che
  sostiene infra-TAK (millesimi di secondo) non trova riscontro nel sorgente. **Non si cambia**: un cambio di
  gruppo arriva ai telefoni entro un minuto e ogni domanda all'elenco costa pochi millesimi.
- Da fare alla prossima versione che fa già ripartire il TAK Server, non prima: togliere dal rapporto la riga
  dello schema su `updateinterval` (non dice niente); far dire al rapporto "appena partito" anche quando è un
  modulo a essere ripartito da meno di dieci minuti (questo rapporto è stato preso 4 minuti dopo la ripartenza del
  TAK Server, con il server acceso da 13 ore: l'avviso non è comparso, e il carico di 2,4 era quello dell'avvio).

**2.4.2 (pubblicata l'11/12/2026, preparata sul ramo `certificato-maschera`): il pulsante del certificato lancia
mesh2tak con la maschera normale; il convertitore non partiva sul laboratorio vero.**

- **Che cosa è successo.** Prima prova vera del gateway di casa nei due sensi con takit lab (mesh2tak 1.30.1 sul
  Raspberry e sul server). Il Raspberry ha aperto il collegamento alle 09:53; sul server la scheda è rimasta "non
  risponde" per un'ora e mezza. Nel registro di `mesh2tak-rete-converte@casa`: `Failed to execute
  /opt/mesh2tak-rete/convertitore/venv/bin/python: Permission denied`, `status=203/EXEC`, 530 ripartenze.
- **Causa.** `moduli/rete-radio/azioni/certificato-ascolto.sh` ha `umask 077` (giusto per i suoi file) e con quella
  maschera lanciava `certificato-convertitore` di mesh2tak, che alla prima volta installa anche le librerie del
  convertitore (`python -m venv` e `pip`). Le librerie nascevano 700/600 di root; il convertitore gira con un utente
  senza privilegi e non poteva nemmeno entrare nella cartella. Nello stack il certificato viene sempre prima del
  primo gateway convertito, quindi le librerie nascevano **sempre** così: la conversione nel server non era mai
  partita su un server vero dello stack. Accanto a infra-TAK lo stesso comando si lancia a mano con la maschera
  normale, e lì funziona.
- **Perché non si era visto.** Il laboratorio automatico non ha il TAK Server, quindi non preme quel pulsante; le
  prove di mesh2tak usano un interprete finto al posto delle librerie scaricate. Nessuna prova faceva partire il
  convertitore con il suo utente dopo un'installazione fatta dallo stack.
- **Correzione, in due posti, ognuno per la sua parte.** In mesh2tak **1.30.2**: i permessi li decide il programma
  e non chi lo lancia (`umask 022` all'inizio di ogni comando di root; quello che è riservato aveva già i permessi
  scritti file per file), e a ogni preparazione del convertitore le librerie tornano leggibili (ripara i server già
  installati così, all'aggiornamento). Nello stack, questa versione: il pulsante lancia mesh2tak con la maschera
  normale, così vale anche con un mesh2tak di prima della 1.30.2. Lo stack non tocca le cartelle di mesh2tak.
- **Sul laboratorio vero**, intanto, a mano: `chmod -R go+rX /opt/mesh2tak-rete/convertitore/venv` e riavvio del
  servizio; `systemctl is-active` risponde `active` (11:30).
- Questa versione cambia un file in `azioni/` e la prova: non rifà nessuna installazione e non fa ripartire il TAK
  Server.
- mesh2tak `v1.30.2` pubblicata l'11/12 (commit `61eb049`): prove su GitHub passate, 224 controlli
  dell'installatore, file della release controllati con SHA256SUMS e uguali alla costruzione locale. Server
  `455f8cda39225b67708fdf093a733541f5f271a311abffa962e41885ca11a0c2`. Sul laboratorio vero va ancora installata
  ("Aggiorna il server" dalla pagina della rete): fino ad allora tiene la correzione fatta a mano.
- Prove di questa versione: `prova_rete_radio` (27, tutte), tutte le prove in locale (1225, fallisce solo
  `prova_collaudo...test_il_file_resta_da_scaricare_anche_se_il_collaudo_non_passa`, che è di questo ambiente e su
  GitHub passa), Prove su GitHub passate sul ramo. Non provata sul laboratorio vero.
- **In `main` l'11/12 alle 12:50, su richiesta di Andrea** ("Unisci i rami e pubblica gli aggiornamenti"). Il ramo
  si toglie da solo.
- **Chiesto da Andrea l'11/12 (11:50): "le funzionalità devono essere complete su ogni server".** Un gateway
  collegato a due server deve offrire tutto su tutti e due (radio da lontano, gestione del Raspberry), non solo sul
  principale. È lavoro di mesh2tak (prossima versione, la 1.31.0), non dello stack: lo permette il Raspberry con un
  suo comando, come per la trasmissione.
- **Resta da fare, se Andrea lo chiede:** "Mostra il registro" di Rete radio non mostra il registro dei
  convertitori (`mesh2tak-rete-converte@NOME`): con quelle righe la causa si leggeva dalla console, senza terminale.
- Il laboratorio automatico sulla 2.4.2 in `main` (`9393059`) si è fermato al passo "Codice per chi amministra":
  subito dopo "Spegni il codice" il login ha risposto **500** a un accesso, mentre applicava i file nuovi, e lo
  script della prova non lo metteva in conto (aspettava solo la pagina giusta). Non c'entra con la 2.4.2, che cambia
  il pulsante del certificato. `prove/secondo_fattore.py`: dentro l'attesa un 500 del login vuol dire "non ancora
  pronto" e si riprova; fuori dall'attesa resta un errore.

**mesh2tak 1.31.0: un gateway con due server, tutti e due con tutte le funzioni (11/12/2026).**

- Chiesto da Andrea alle 11:50 ("le funzionalità devono essere complete su ogni server") e confermato alle 12:50
  ("Fai tutto. Unisci i rami e pubblica gli aggiornamenti"). È tutto in mesh2tak: **nello stack non cambia niente**.
- Come: se il Raspberry lo permette (`--inoltro-completo=si`, spento di serie), per l'altro server il gateway è un
  gateway normale i cui dati converte il server, cioè quello che lo stack sa già fare. Lo stack gli pubblica
  l'indirizzo `meshtastic-NOME` come a ogni gateway (`pagine.json`). Restano del server principale il certificato
  del TAK Server del gateway, chi converte e l'elenco degli altri server.
- Un gateway che sullo stack era "in ascolto" va tolto dalla pagina della rete e poi, tra quelli tolti, "Lascia
  rientrare": dalla 1.31.0 rientra come chiede adesso (gateway normale), non com'era quando è stato tolto.
- Pubblicata: `v1.31.0`, commit `2d8f61f`. GitHub 812 prove (con sshd e Caddy veri), 231 controlli
  dell'installatore, file della release controllati con SHA256SUMS e uguali alla costruzione locale. Server
  `da8d0e1017df32687efae8df219e066de84e30c5daae971f2c9dfb9d94ee44ea`.
- **Non provato sul vero.** In particolare sul laboratorio vero non è mai stato approvato un gateway normale
  (finora solo "in ascolto"): è la prima cosa da guardare quando Andrea segue la guida
  (`claude/gateway-casa-takit-e-takit-lab.md` nel progetto).
- La 2.4.2 è in `main` (`bc722d3`): Prove e laboratorio automatico passati al secondo giro (il primo si era fermato
  sul 500 del login, vedi sopra).

**Etichette e release su GitHub per ogni versione (11/12/2026).**

- Andrea: "ho visto che su github nemmeno takit stack ha una release, corretto?" (lo aveva appena letto di ICARO).
  Era così: zero etichette, zero release; il numero stava solo in `console/takit_console.py`. Poi: "si cerchiamo di
  essere il più a posto e puliti possibili su github", e sulla proposta di farlo fare a GitHub: "procedi con la 1".
- Da una sessione di Claude le etichette non si possono spingere (il collegamento con GitHub risponde 403; i rami
  sì). Lo fa `.github/workflows/versioni.yml`, come `rami.yml` per i rami: quando in `main` arriva un numero di
  versione che non ha ancora la sua release, mette l'etichetta `vX.Y.Z` sul commit arrivato e crea la release con
  il testo della voce di quella versione in `docs/novita.md` (file nuovo, con le voci dalla 2.0.0). Una release che
  c'è già non si tocca; niente alfa e beta. A mano, con un commit, crea quella di una versione passata.
- **Regola per ogni sessione, che si aggiunge alla numerazione**: nello stesso commit che cambia `VERSIONE` si
  scrive la voce in `docs/novita.md` (in alto, `## X.Y.Z (data)`), senza nomi di persone e senza rimandi ad altri
  prodotti o server, e dicendo se la versione fa ripartire il TAK Server. Una prova al banco fallisce se la voce
  della versione di adesso manca (`prove/prova_novita.py`).
- Non cambia niente sui server: "Aggiorna tutto" prende ancora l'ultimo commit di `main`. Far aggiornare i server
  all'ultima etichetta invece che all'ultimo commit è un lavoro a parte, da fare prima dell'uscita pubblica e da
  provare in laboratorio: toglierebbe anche l'avviso "c'è una versione nuova" per i commit di soli documenti.
- Il numero non cambia (resta 2.4.2): non cambia niente che gira su un server.

**Repository riordinato (11/12/2026).** Andrea: "puliamo e aggiorniamo anche il repository". Solo documenti:

- `README.md`: via il numero di versione scritto a mano (era fermo a "2.3.x"): rimanda alle release e a
  `docs/novita.md`; aggiunti i lavori che GitHub fa da solo, il repository del programma della Revisione, le novità
  e i due documenti dei primi giorni nell'indice.
- `docs/architettura.md` era fermo al 24/11: diceva che il nucleo lo installava un altro prodotto e che il motore
  "sarà" a Docker Compose. Riscritte le parti rimaste indietro (gruppi dei moduli, schema delle dipendenze, motore
  e console), al presente e senza la storia, che sta in questo diario.
- `docs/tappe.md`: in testa dice che è il piano dei primi giorni, fermo al 18/11, tenuto come storia.
- `docs/installazione.md`: dove leggere che cosa cambia in una versione.
- `.github/rami-superati.txt`: tolte le due righe di rami che non ci sono più.
- Non toccati, perché sono il lavoro dell'uscita pubblica (repository nuovo da una copia pulita): `console.md`
  (guida e storia insieme), i nomi nei commenti del codice, la storia dei commit.
- Proposto ad Andrea e in attesa della sua risposta: descrizione e argomenti del repository su GitHub; lo stato
  "in lavorazione" che le schede dei moduli portano ancora.

**2.4.4 (pubblicata l'11/12/2026, preparata sul ramo `tema-pagine`): l'aspetto dello stack anche sulla pagina della
rete radio.**

- Chiesto da Andrea alle 19:39: "Sarebbe il caso di applicare lo stesso tema e gli stessi colori anche a tutta la
  pagina della rete mesh". Era il punto 5 di "che cosa manca" del marchio (26/11).
- **Dove sta il lavoro.** La pagina è di mesh2tak, che è pubblico e gira anche fuori dallo stack: il marchio non ci
  entra. Lo stack pubblica i suoi colori come dati, `marca/tema.json` (due serie di nove colori, con i nomi della
  console); mesh2tak **1.32.0** li legge dalla cartella dello stack quando riscrive la sua pagina e li mette al posto
  dei suoi. Con due serie, in fondo alla pagina c'è "Tema chiaro" / "Tema scuro", come nella console; la scelta resta
  nel browser. Accanto a infra-TAK, o senza il file, la pagina resta com'è.
- **Alle 19:52, viste le prime figure con i soli colori:** "cerca di rendere il tutto il più coerente possibile.
  Anche icone, carattere del testo, dimensione del testo, deve essere tutto omogeneo." Quindi nel file ci sono anche
  il carattere, la grandezza del testo (15 px), l'arrotondamento dei riquadri (12 px) e la figura della pagina (la
  stessa del login), e mesh2tak con un aspetto dato dallo stack prende anche la **forma** delle pagine della console:
  titolo nel colore del testo con la figura accanto, stato in una pillola, gateway e ripetitori in riquadri,
  pulsanti e campi arrotondati, titoli delle parti della stessa misura. La forma sta nel foglio di stile di mesh2tak
  (senza marchio: vale per qualunque stack che pubblichi il suo aspetto); dal file arrivano solo valori controllati.
- Le voci del file devono restare quelle di `console/pagina.html`: `prove/prova_marca.py` le confronta una per una.
- Il file può servire anche ad altre pagine di moduli scritte fuori da questo repository (la Revisione).
- Non rifà nessuna installazione e non fa ripartire il TAK Server. Sul server serve poi "Aggiorna il server" dalla
  pagina della rete, per avere mesh2tak 1.32.0 e far riscrivere la pagina.
- **Non fatto:** la pagina di gestione del singolo gateway (`meshtastic-NOME`, quella servita dal Raspberry) e TAK
  Portal hanno ancora i loro colori. I comandi sopra la mappa restano chiari apposta (stanno sopra una carta chiara).
- **Stato:** visto in sessione nel browser a misura di telefono e di computer, scuro e chiaro, accanto all'anteprima
  della console. Prove dello stack passate su GitHub sul ramo; mesh2tak 1.32.0: 844 prove su GitHub (con le prove
  della pagina nel browser), 231 controlli dell'installatore. **Non visto su un server.**
- **In `main` alle 21:05, su richiesta di Andrea** ("Pubblica", dopo aver visto le figure della seconda versione).
  mesh2tak 1.32.0 esce insieme (commit `f6a6dc1`). Sul server: "Aggiorna tutto" nella console, poi "Aggiorna il
  server" sulla pagina della rete.
- Il laboratorio automatico sulla 2.4.4 in `main` (`3d0e488`) si è fermato al passo "La macchina si fida dei
  certificati interni": il contenitore dell'ingresso (`takit-ingresso-1`, Caddy) ripartiva di continuo. Dall'ultimo
  giro passato (`bc722d3`, alle 13) nel repository non è cambiato niente che tocchi l'ingresso (solo documenti, prove,
  la figura della Revisione e `marca/tema.json`): dal registro del giro la causa non si vede. Aggiunte al passo finale
  le ultime righe dei contenitori che non restano accesi, e giro rifatto.
- Il giro rifatto (`470d028`) è passato per intero: l'ingresso che ripartiva nel giro di prima non si è ripetuto, e
  la causa resta non trovata (non era nel repository). Se ricapita, ora il registro del giro mostra le ultime righe
  del contenitore.
- mesh2tak `v1.32.0` pubblicata alle 22: file della release controllati con SHA256SUMS e uguali alla costruzione
  locale. Server `9c1054e3b7b9d8b1b4c7b285fc29b5c52f808201c3814f7631eb6a12db1f156b`. Stack `v2.4.4`: etichetta e
  release create da GitHub. **Sul server vero la pagina nuova non è ancora stata vista.**

**Il Riepilogo comincia con una frase e con la cordata (11/12/2026, sul ramo `riepilogo-frase-e-cordata`, non
pubblicato).**

- Andrea, 19:54: "Se fossi un graphic designer, come cambieresti la vista o tutte le viste dello stack? Prova a farmi
  una proposta estremamente curata." La proposta è una tela di otto tavole (computer e telefono), rifatta in due
  giri: https://claude.ai/artifact/HMA33u1SzpUSmadFoVysRu. Le sue risposte: "L'impianto generale è ottimo, mi piace
  particolarmente il riepilogo e la pagina di aggiornamento"; "Ok mi piace, ma non il cursore notte e giorno!"
  (resta la scritta "Tema chiaro", com'è oggi); poi "Procedi", sulla proposta di cominciare dal solo Riepilogo, su
  un ramo.
- **Che cosa c'è in questo primo passo** (`console/pagina.html`, solo quella):
  - il verdetto è una frase in grande al posto del riquadro con la barra colorata; un solo modulo fermo si chiama
    per nome ("TAK Server non risponde."); il titolo "Riepilogo" resta per i lettori di schermo;
  - la cordata: i moduli necessari in fila, nell'ordine in cui si installano, fino a "Telefoni e gateway"; corda
    tratteggiata dal primo che non risponde in poi; ogni anello porta alla pagina del modulo; sul telefono è in
    piedi. Prende il posto delle tessere "Moduli";
  - l'ordine: frase, cordata, cose da fare, striscia del server, moduli, storia. La striscia del server non risale
    più sotto il verdetto (quando il server è sotto sforzo lo dice già una riga tra le cose da fare);
  - i segni di stato hanno una forma in tutta la console: cerchio a posto, rombo da guardare, triangolo fermo. Sono
    quelli della pagina della rete radio (Andrea, 19:52, per quella pagina: "deve essere tutto omogeneo"). Nella
    prima proposta erano cerchio, triangolo e quadrato: cambiati per questo.
- **Che cosa non c'è, apposta**: il carattere nuovo (Atkinson Hyperlegible: va messo nel repository, la console
  deve funzionare senza internet, e va deciso che cosa pubblica `marca/tema.json`, che la pagina della rete legge);
  la colonna di sinistra con i punti piccoli; "Chi sorveglia e chi salva" e "Ultimi fatti" al posto delle tessere e
  delle ultime operazioni; la pagina del modulo; le pagine dell'aggiornamento; il menu in basso sul telefono.
  "Telefoni collegati", "acceso da" e simili nella cordata non ci sono perché lo stato della console non li porta:
  sotto il nome c'è il perché, se il modulo non va, o la versione.
- "Telefoni e gateway" guarda il modulo `nucleo-tak`, se è nella fila: è l'unico punto del pezzo nuovo che nomina un
  modulo. Senza, vale tutta la fila.
- Provato: 1244 prove al banco; la pagina vista in sessione dall'anteprima (`takit_console.py anteprima`) con tre
  stati finti (tutto a posto, TAK Server fermo, server nuovo), a misura di computer e di telefono, scuro e chiaro.
  **Non visto su un server.** Cambia solo la pagina: nessuna installazione da rifare, il TAK Server non riparte.
- Da fare alla pubblicazione, quando Andrea lo decide: numero di versione, voce in `docs/novita.md`.

**La veste nuova su tutte le pagine, e il carattere dentro lo stack (11/12/2026, stesso ramo, non pubblicato).**

- Andrea, 22:23: "Procedi con la nuova versione grafica di tutto lo stack".
- **Il carattere**: Atkinson Hyperlegible Next per il testo, Atkinson Hyperlegible Mono per indirizzi e comandi
  (Braille Institute, licenza SIL OFL 1.1). I due file `.woff2` stanno in `console/caratteri/`, presi senza modifiche
  dai repository ufficiali (i commit sono scritti in `console/caratteri/LEGGIMI.md`; dal 12/12 la cartella è `marca/caratteri/`), con le due licenze accanto:
  la OFL lo chiede, non vanno tolte. La console li consegna da sé a `/caratteri/<file>`, solo i due dell'elenco,
  anche prima del login (come l'icona: non dicono niente del server) e il browser li tiene 30 giorni. Niente viene
  preso da internet: la console deve funzionare anche su un server senza uscita. Se il file manca, la pagina usa il
  carattere del telefono o del computer, come prima.
- `marca/tema.json` pubblica il carattere nuovo. **La pagina della rete radio non lo ha**: finché mesh2tak non
  porta con sé il file, quella pagina resta con il carattere del sistema. Colori, misure e figura restano uguali.
  È una differenza che si vede poco, ma c'è: va chiusa in mesh2tak, non qui.
- **L'arancio vuol dire "premi qui"**: resta al marchio e ai pulsanti che fanno partire qualcosa. Icone, segni
  delle righe e voce attiva del menu non sono più arancioni.
- **Menu**: chi sta bene ha un punto piccolo; la forma (rombo, triangolo) resta a chi ha bisogno di uno sguardo.
- **Meno riquadri**: nella pagina di un modulo il nome è in grande, "Cosa puoi fare" e "Scheda" sono un titolo con
  le sue righe; lo stesso in Aiuto e nella premessa del Catalogo. Restano riquadri le cose da fare, gli avvisi, il
  lavoro in corso, il risultato dell'ultima operazione, i moduli da compilare e il pacchetto del TAK Server.
  Sotto il nome di un'azione, "chiede 2 dati" e "ti dà un file" sono scritte e non pillole.
- È solo stile (più una classe, `premessa`, sul primo paragrafo del Catalogo): quello che i pulsanti fanno non cambia.
- **Rimandato, da proporre a parte** perché non è solo grafica: la pagina dell'aggiornamento a tappe (la console
  oggi non sa a che tappa è "Aggiorna tutto": servono dati nuovi dal motore); il menu in basso sul telefono (cambia
  come ci si muove, e le prove del menu a cassetto); "Chi sorveglia e chi salva", "Ultimi fatti", i dati vitali e
  il posto nella cordata nella pagina del modulo (dati che lo stato non porta).
- Provato: prove al banco tutte verdi (il numero è nel messaggio del commit); richieste vere alla console per i caratteri
  (consegnati, tenuti, e 404 per tutto il resto della cartella); pagine viste dall'anteprima: Riepilogo, un modulo,
  Sistema, Catalogo, Aiuto, a misura di computer e di telefono, scuro e chiaro, con tutto a posto e con il TAK
  Server fermo. **Non visto su un server.** Cambiano solo la pagina e la console: nessuna installazione da rifare,
  il TAK Server non riparte.

**Solo pallini, pulsante del pacchetto, menu in basso, aggiornamento a tappe, caratteri anche per la rete radio
(12/12/2026, stesso ramo, non pubblicato).**

- Andrea, 08:45: "Lascia solo pallini, niente rombi o triangoli. Adegua il pulsante per caricare i nuovi file di tak
  server, adegua mesh2tak, e procedi con l'aggiornamento a tappe e il menu in basso per i cellulari".
- **Solo pallini.** Verde a posto, giallo da guardare, rosso fermo, in tutta la console. La forma serviva a chi non
  distingue i colori (in una squadra di soli uomini è uno su dodici): al suo posto, dove accanto al pallino non c'è
  la parola (menu, e solo lì), chi sta bene ha un punto piccolo e gli altri un pallino più grande. Detto ad Andrea.
- **Pulsante del pacchetto del TAK Server.** Era già arancione solo senza pacchetto caricato; nell'anteprima dell'11/12
  lo si vedeva arancione perché lo stato finto non aveva un pacchetto, e ad Andrea avevo scritto che lo era sempre:
  non era vero. Ora è arancione solo se il pacchetto manca **e** il modulo è ancora da installare (su un server che
  funziona, caricare un pacchetto non è "la cosa da fare").
- **Menu in basso sul telefono.** Barra fissa con Riepilogo, Moduli, Sistema, Aiuto. "Moduli" apre il menu intero
  (la colonna del computer, stesse voci e stesso ordine), che sale da sotto e si ferma sopra la barra; il pulsante in
  alto a sinistra non c'è più. Si chiude scegliendo, toccando fuori, toccando di nuovo "Moduli", con Esc. Il nome
  che legge il lettore di schermo comincia con la scritta che si vede ("Moduli: apri il menu").
- **Aggiornamento a tappe.** Il giro tiene già in un file i passi che ha messo in coda; mancava chi li leggesse
  mentre va. `giro_dal_vivo` (in `takit_console.py`) lo fa a ogni richiesta dello stato: passi dal file, com'è andato
  ognuno dai risultati, chi lavora dal lavoro in corso, quello che viene dopo dalla fase. La pagina disegna il
  percorso in cima al Riepilogo e alla pagina Sistema; il riepilogo finale ha la stessa forma. Non c'è il tempo che
  manca (non si sa) e non c'è "che cosa cambia in questa versione" (verrà dalle novità, a parte). Il riquadro del
  lavoro in corso e l'anello che gira non sono più arancioni: non sono pulsanti.
- **I caratteri per le pagine dei moduli.** I due file sono passati da `console/caratteri/` a `marca/caratteri/` e
  `marca/tema.json` li elenca (`caratteri`, più `carattere_fisso`): così una pagina ospitata li può prendere dalla
  cartella dello stack. La console li legge da lì. mesh2tak 1.32.0 ignora le voci nuove (provato con il suo
  controllo); la **1.33.0** (ramo `prove/carattere-e-pallini` di mesh2tak, non pubblicata) li copia accanto alla sua
  pagina, li consegna dopo il login e, dentro uno stack, mostra lo stato con soli pallini. Accanto a infra-TAK non
  cambia niente. Vista in un browser vero con il marchio vero: il carattere si carica dalla pagina stessa.
- Resta diverso, e non l'ho toccato: nella pagina della rete la scheda attiva e la scelta della mappa sono arancioni.
- Alla pubblicazione, con il sì di Andrea: prima mesh2tak 1.33.0 su `main` (esce la release), poi lo stack (numero di
  versione, voce in `docs/novita.md`); sul server "Aggiorna tutto" e, nella pagina della rete, "Aggiorna il server".
  Il TAK Server non riparte (per l'ingresso vedi la voce dopo).

**Sei ritocchi proposti da Claude (12/12/2026, stesso ramo, non pubblicato).**

- Andrea, 10:02: "Hai dei ritocchi da proporre?"; 10:14, sui cinque proposti e su quello che Claude non avrebbe fatto
  subito: "Fai tutto da 1 a5 e anche il 'cosa cambia in questa versione' mi piace".
- **Aggiornamento finito in primo piano.** La console legge l'ultimo giro finito (`giro_finito`: l'ultimo risultato
  di "Aggiorna tutto" del giro stesso che non sia un passaggio) e la pagina lo mette in cima al Riepilogo, con le
  tappe, finché non si preme "Ho visto, togli dal Riepilogo" (resta sul dispositivo, nel browser) o per una settimana.
  Un giro finito male lo dice nel titolo. Se dopo ne parte un altro, conta quello.
- **Durante il giro, niente riquadro doppio.** Nel Riepilogo e in Sistema il riquadro del lavoro in corso sparisce:
  il percorso dice tutto e la tappa in corso ha il suo anello che gira. Nelle altre pagine è una riga, "Aggiornamento
  in corso · le tappe sono nel Riepilogo". Lo stato "da guardare" delle tappe si chiama `guardare`: `nota` era già il
  riquadro giallo della console, e la tappa ne prendeva l'aspetto.
- **Pagina per entrare dal secondo accesso** con lo stesso carattere (la console lo consegna anche lì).
- **Rete radio** (mesh2tak 1.33.0, ramo `prove/carattere-e-pallini`): dentro lo stack scheda attiva, sfondo della
  mappa scelto, figura scelta, riquadro della versione nuova e codice di controllo non sono più arancioni. Restano
  arancioni i pulsanti principali e i collegamenti, come nella console; i grafici tengono il loro colore.
- **Login con il carattere dello stack.** Letto sul sorgente di Authentik 2026.8.3: il foglio di stile del marchio
  finisce nella testata della pagina (`base/skeleton.html`, `<style data-id="brand-css">`), quindi i `@font-face`
  valgono; Authentik cambia solo `<`, `>`, `&` (`brands/utils.py`) e non manda limiti ai caratteri (nessuna
  Content-Security-Policy nei suoi middleware). I nomi delle variabili sono quelli di
  `web/src/styles/global/theme/fonts.css` (`--ak-generic-*`) e quelli di PatternFly che ne derivano: si scrivono tutti
  e due. `marca/authentik-custom.css` prende i file da `/takit-marca/caratteri/`, cioè dallo stesso indirizzo del
  login; l'ingresso ora pubblica lì anche i `.woff2`, con il loro tipo. Non provato su un Authentik vero: se un nome
  di variabile non regge, il login resta con il suo carattere, nient'altro.
- **Come arriva sul server.** I file del login li riscrive già `aggiorna.sh` (`motore.py sistema`); quello
  dell'ingresso no, finché non si installa qualcosa. Nuovo: subito dopo un aggiornamento dello stack chi lavora
  confronta il file dell'ingresso con quello che scriverebbe la versione nuova (`rileggi_se_cambiati`); se è diverso
  mette in coda "Rileggi gli indirizzi dei moduli", che lo riscrive e **fa ripartire l'ingresso: qualche secondo
  senza pagine** (i telefoni collegati al TAK Server non passano dall'ingresso). Vale per questa versione e per ogni
  versione futura che cambi quel file. Nel percorso e nel riepilogo del giro compare come "(da solo, dopo
  l'aggiornamento dello stack)"; il controllo degli aggiornamenti che lo stack fa da solo non compare (il giro lo
  rifà subito dopo).
- **"Che cosa cambia in questa versione."** Il controllo degli aggiornamenti, dopo aver scaricato l'elenco, legge dalla
  versione nuova (`git show @{upstream}`, senza installarla) il numero e `docs/novita.md`, e tiene le voci delle
  versioni tra quella del server e quella nuova (`novita_in_arrivo`, `strumenti/novita.py` → `nuove`). La console le
  controlla (`novita_valide`) e la riga "È uscita la versione 2.4.5 dello stack" del Riepilogo le mostra, aperte, con
  l'ora del controllo: può essere uscita un'altra versione dopo, e la domanda sul TAK Server la fa sempre il pulsante,
  guardando al momento. Con lo stesso numero (diario, prove) lo dice. Alla fine di "Aggiorna lo stack" la sezione
  "Che cosa cambia" usa le stesse voci al posto dei titoli dei commit, quando il numero cambia.
- Da qui in avanti le voci di `docs/novita.md` le legge anche chi amministra prima di aggiornare: vanno scritte per
  lui (lo dicevano già le regole del file).

**2.4.5 in main (12/12/2026), su richiesta di Andrea** ("Pubblica", alle 11:17, dopo aver visto le anteprime dei
ritocchi). Entrano insieme i cinque commit del ramo `riepilogo-frase-e-cordata`: Riepilogo con la frase e la cordata,
veste nuova e carattere, solo pallini, menu in basso, aggiornamento a tappe, caratteri per le pagine dei moduli, i sei
ritocchi. mesh2tak 1.33.0 è uscita prima (main `ec92c31`).

- Nessun file `servizi/` cambia: nessuna installazione si rifà da sola e il TAK Server non riparte. Cambia
  `strumenti/motore.py` (l'ingresso pubblica i `.woff2` del marchio): sui server con il login lo stack, ripartito,
  preme da solo "Rileggi gli indirizzi dei moduli" e l'ingresso riparte una volta.
- Questa volta l'aggiornamento lo fanno la console e lo script di prima: la riga della versione nuova non mostra
  ancora "Che cosa cambia", e alla fine di "Aggiorna lo stack" ci sono i titoli delle modifiche. Le tappe di "Aggiorna
  tutto" si vedono dal passo dopo lo stack, quando la console è ripartita con il codice nuovo.
- Sul server: "Aggiorna tutto" nella console, poi "Aggiorna il server" sulla pagina della rete (per mesh2tak 1.33.0).
- **Controllato dopo la pubblicazione.** mesh2tak `v1.33.0` (release delle 11:48, commit `ec92c31`): i file scaricati
  passano il controllo con `SHA256SUMS`; l'installatore del Raspberry è identico alla costruzione locale; il file del
  server lo è tranne i byte del gateway compresso dentro di lui (il Python della sessione usa zlib-ng, GitHub zlib):
  decompresso è identico byte per byte. Stack: Prove su `main` (`dce8586`) passate; GitHub ha messo l'etichetta
  `v2.4.5` e creato la release con la voce di `docs/novita.md`.
- **Il laboratorio automatico su `dce8586` si è fermato** al passo "Codice per chi amministra", fase "con il codice
  giusto akadmin entra": "Invalid Token". Letto sul sorgente di Authentik (2026.8.3,
  `stages/authenticator/models.py`, `ThrottlingMixin`): dopo un codice sbagliato il successivo non viene verificato
  per un secondo (poi 2, 4...) e conta come un altro sbagliato. La prova manda un codice sbagliato, aspetta il passo
  di 30 secondi nuovo e manda quello giusto: questa volta il passo nuovo è cominciato subito, dentro il secondo di
  freno. Non c'entra con la 2.4.5 (non tocca il login). `prove/secondo_fattore.py` ora aspetta almeno 3 secondi dal
  codice sbagliato e calcola il codice dopo l'attesa; laboratorio rifatto.
- Il laboratorio rifatto (`fa68b87`) è passato per intero: codice per chi amministra (anche "con il codice giusto
  akadmin entra"), backup e ripristino, relay, "Aggiorna tutto" con l'installazione cambiata rifatta da sola, collaudo
  dopo l'aggiornamento, Authentik 2026.11. **Sul server vero la 2.4.5 non è ancora stata vista.**
- Il commit dopo (`3a32f9e`, solo il diario) le prove su GitHub non le ha fatte: "The job was not started because
  recent account payments have failed or your spending limit needs to be increased". I minuti gratuiti di GitHub
  Actions per i repository privati sono finiti per questo mese (takit-stack è privato; mesh2tak è pubblico e non ha
  il limite). Finché non si azzerano: niente prove automatiche, laboratorio automatico, etichette e release delle
  versioni nuove (il lavoro "Versioni" si potrà rifare dopo). Le prove le fa girare chi lavora, al banco.

**L'intestazione della colonna di sinistra resta ferma (12/12/2026, sera, ramo `intestazione-ferma`).**

- Andrea, 19:41: "da migliorare nella parte grafica: l'intestazione con logo e nome takit nella vista da pc non
  devono sparire con lo scrolling".
- Visto nell'anteprima con un browser vero, su un portatile (1366×760): la colonna era già ferma mentre scorreva la
  pagina (`position:sticky`), ma era alta 1036 punti e scorreva da sola (`overflow-y:auto`): con la rotella sopra il
  menu il marchio usciva di 258 punti. Con la 2.4.5 l'elenco è diventato più alto (carattere più grande, più
  spazio), e su un server con più moduli lo è di più.
- Ora, solo sul computer (da 900 punti in su): marchio in alto e piede in basso fermi, scorre solo l'elenco in mezzo,
  tra due righe sottili; la voce della pagina aperta si porta dove si vede quando si cambia pagina da fuori dal
  menu. Il telefono resta com'è.
- Andrea, 20:35: "vorrei che il piede seppur fermo occupasse meno spazio possibile". Il piede era di cinque righe
  (profilo, "Collegato come", versione con il codice, sorgente e licenza, "Tema chiaro": 158 punti); ora due (48):
  nome di chi è entrato e versione, con "Tema chiaro" accanto, poi "Sorgente · licenza AGPL-3.0" (la licenza chiede
  che il sorgente resti a portata di chi usa la pagina: resta lì). "Collegato come" lo sente ancora chi usa un
  lettore di schermo; la versione con il codice esatto è nel titolo che compare passandoci sopra. Il profilo del
  server e il codice della versione sono nella pagina Sistema, sotto la descrizione. Sul portatile l'elenco ha 110
  punti in più. Sul telefono "Tema chiaro" resta grande da toccare.
- Andrea, 21:29: "il tema chiaro e scuro mettilo su una terza linea, sulla prima linea aggiungi un'indicazione
  migliore per la versione poi pubblica". Ora tre righe (68 punti): nome di chi è entrato e "versione X.Y.Z" (prima
  c'era solo il numero, che accanto al nome non si capiva che cosa fosse); sorgente e licenza; "Tema chiaro", largo
  quanto la scritta. Sul telefono il pulsante resta alto 44 punti.
- Pubblicata come **2.4.7**: nel frattempo un'altra sessione aveva pubblicato la 2.4.6 (Revisione). Il ramo è stato
  rimesso sopra quel `main` prima di pubblicare; le prove automatiche di GitHub erano tornate a girare (Prove e
  Versioni verdi sulla 2.4.6). Laboratorio non chiesto: cambia solo la pagina della console.

**Hub di ICARO: il "cambiamento solo" sul ramo `hub-icaro` (12/12/2026, sera).**

- Il 9/12 Andrea aveva deciso "aspettiamo la versione ufficiale e facciamo un cambiamento solo". La 0.3.0 è uscita e
  il 12/12 alle 21:29 Andrea vede le tre immagini nei Packages del repository di ICARO; alle 21:55: "ok usa il ramo
  icaro". Il passaggio su `main` aspetta il suo sì, come sempre.
- **Ramo unito con `main` 2.4.7.** `main` aveva già pubblicato un formato 17 suo (canali ricordati, usato dalla rete
  radio): le "altre" pagine "Apri" che il ramo chiamava formato 17 diventano il **formato 18**. Dalla scheda tolti
  "oggi" e il nome di persona negli esempi (regole del 10/12).
- **La versione dal meccanismo comune** (revisione del 9/12, punti 2 e 4). Nuova voce di scheda, formato 18:
  `versione.novita.registro` (un'immagine "host/proprietario/nome") con `accesso` (i nomi dei due segreti con utente e
  token di sola lettura), al posto di `github`. `strumenti/registri.py` legge le etichette (lo usano il controllo
  degli aggiornamenti e i pulsanti del modulo); `aggiornamenti.ultima_nel_registro` la versione più alta. "Installa"
  non chiede più il numero; le versioni nuove arrivano come le altre: avviso nella console e per email, e "Aggiorna
  alla ..." quando lo stack le conosce.
- **Scostamento, voluto.** La regola del 4/12 ("le installazioni nuove partono dall'ultima rimasta senza correzioni
  per tre giorni") per un registro non si può applicare: il registro non dice quando è uscita ogni versione. Un Hub
  nuovo parte dalla versione che lo stack conosce (`provata`, oggi la 0.3.0); le più nuove arrivano come avviso.
- **Niente controllo automatico di compatibilità** (`versione.prova`): le immagini di ICARO non portano l'etichetta
  del patto chiesta al gestore il 7/12. Una versione nuova si annuncia con "si potrà installare quando chi cura lo
  stack l'avrà provata" e diventa installabile quando un aggiornamento dello stack la aggiunge a
  `servizi/versioni-provate.txt` e alza `provata`. Tolto da `prepara.sh` il ramo del patto, che non serviva più.
- **Avvisi per email** (punto 4): le versioni nuove le manda il controllo degli aggiornamenti; l'accesso perso e il
  token in scadenza li manda "Versioni di ICARO pubblicate" di notte, con `posta.manda_per_un_modulo` (rispetta la
  pausa degli avvisi), una volta sola.
- **Privacy** (punto 1, e lettura dell'11/12): "Installa" chiede l'email di contatto della pagina pubblica sulla
  privacy (`ICARO_CONTACT_EMAIL`: senza, ICARO ci mette quella del suo autore); `prepara.sh` la controlla e la scrive in
  `<dati>/hub-icaro/hub.env` con `ICARO_PUBLIC_HUB` (il nome pubblico di questo Hub: senza, la gestione di ICARO
  chiede lo stato all'Hub del gestore). Resta da chiedere al gestore la frase della pagina che dice chi gestisce il
  server.
- **"Provata" detto com'è** (punto 3): `versioni-provate.txt` dice che la 0.3.0 è stata letta (7/12 e 11/12, dopo il
  rilascio) e non ancora accesa; `prepara.sh` dice "provata" solo per una riga con le impronte. File dei servizi
  riletto sul commit `85da868f`: la configurazione delle pagine è dentro l'immagine (il pacchetto ci monta sopra lo
  stesso file), il bot Telegram resta fuori, il resto come il 7/12.
- **Spazio** (punto 5): "Controlla l'Hub di ICARO" dice quanto è pieno il disco dei backup di ICARO e se è lo stesso
  del database; oltre l'80 per cento (la soglia della sorveglianza) consiglia di spegnere quei backup dalla gestione
  di ICARO.
- Provato: tutte le prove al banco (`prova_hub_icaro.py` 49, più `RegistroPrivato` in `prova_aggiornamenti.py`),
  `controlla.py`. Mai acceso su un server: restano da provare sul laboratorio lo scaricamento vero, l'Hub dietro
  l'ingresso, il login, ICARO Web che si arruola al TAK Server dello stack, backup e ripristino; dopo la prova, le
  impronte delle tre immagini in `versioni-provate.txt`. Prima dell'uso vero: il permesso d'uso firmato.
- **2.5.0 in main** (12/12/2026, 22:55, Andrea: "pubblica"). Il numero di mezzo sale perché cambia il formato delle
  schede (18), come con la 2.4.0 per il 17. Prove al banco: 1337, tutte a posto. Laboratorio automatico non chiesto:
  l'Hub non lo installa, e il resto è coperto dalle prove al banco. La prova vera la fa Andrea sul laboratorio:
  "Aggiorna tutto", poi nella pagina "Hub di ICARO" "Accesso alle immagini di ICARO" e "Installa".

**Il modulo "ICARO" non c'è più (12/12/2026, notte, ramo `togli-modulo-icaro`).**

- Andrea, 23:11: "tra i moduli che si possono aggiungere vedo sia ICARO che Hub di ICARO"; alle 23:15, dopo la
  spiegazione (il primo collega al login un Hub che gira altrove, il secondo fa girare l'Hub qui, e usano lo stesso
  collegamento): "il modulo ICARO lo eliminiamo del tutto".
- Tolti `moduli/icaro` (scheda, sei pulsanti, controllo), la voce dal profilo del server centrale e da
  `controlla.SI_PUO_FARE_SENZA`, il caso speciale in `impianto.in_uso`. Restano la voce `icaro` dell'impianto (la
  scrive l'Hub) e il suo ripristino dal backup.
- Il programma del collegamento al login non si butta: l'Hub lo usava. Spostato in `moduli/hub-icaro/servizi/icaro.py`
  con i soli comandi `collega` (da `prepara.sh`, come prima) e `scollega`; tolti `codici`, `segreto`, `verifica`,
  `confronta`, `stato`. Righe di `docs/provenienza.md` aggiornate.
- Con il modulo spariva anche "Scollega ICARO": disinstallando l'Hub, l'icona di ICARO sarebbe rimasta nel login verso
  una pagina spenta. Ora il motore lancia `servizi.togli` anche per un modulo con Docker (voce del formato 18, appena
  pubblicato e usato solo dall'Hub), prima di togliere i contenitori: per l'Hub, `servizi/togli.sh` lo scollega dal
  login. Se non riesce, il modulo resta installato e acceso: si riprova.
- Prove: `prova_icaro.py` ora prova il programma nel posto nuovo (collega, scollega rilanciabile, regole e mappa
  eseguite davvero, ripristino); nuove: il file "togli" nel motore (prima il file, poi i contenitori; se non riesce
  non si toglie niente) e `togli.sh` dell'Hub con l'Authentik finto.
- **2.5.1 in main** (13/12/2026, 09:09, Andrea: "pubblica e poi procedo"). `main` era ancora alla 2.5.0: nessuna
  unione da rifare. Prove al banco sul ramo: 1336, tutte a posto.

**Email della privacy, riavvii visti, "Servizi essenziali" (13/12/2026, mattina, ramo `email-riavvii-catena`).**

- Andrea, 09:47, alla prima installazione dell'Hub di ICARO sul laboratorio: "Email di contatto per la privacy:
  può contenere solo lettere senza accento, cifre, spazi, punto e trattino". **Errore di Claude**: la domanda era di
  tipo `testo`, che non accetta la chiocciola. Ora i dati dell'installazione possono essere anche di tipo `email`
  (formato 18, con il controllo che la console fa già per i campi email dei pulsanti) e la domanda dell'Hub lo è. Le
  prove scritte il 12/12 davano l'email direttamente al file di preparazione, senza passare dal controllo della
  console: per questo non l'hanno visto. Ora la prova passa anche dal controllo della console.
- La frase sopra i dati dell'installazione diceva "dopo non si cambiano senza rifare tutto": non è vero (c'è "Cambia i
  dati scritti all'installazione"). Ora: "Si possono cambiare anche dopo, ma ciò che è già stato creato con questi dati
  (per esempio i certificati) non cambia da solo."
- Andrea: dopo uno spegnimento del server la voce "Riavvii del server" restava tra le cose da fare "nonostante gli
  ulteriori controlli e aggiornamenti" (la sorveglianza la tiene 24 ore). Ora un fatto della sorveglianza (con
  `evento`) ha "Ho visto" accanto ad "Apri": la console lo scrive in `servizio/visti.json` (lo scrive il servizio web,
  vale per tutti e per quel fatto solo), la pagina lo toglie dalle cose da fare e dal segno del menu, e nella pagina
  Sorveglianza resta con "Visto da ...". Un riavvio nuovo torna tra le cose da fare.
- Andrea: "l'intestazione «la cordata» deve essere cambiata con qualcosa di migliore, in generale la parte scritta di
  tutto lo stack dovrebbe essere un po' più professionale". Titolo ora "Servizi essenziali", con "In ordine di
  dipendenza: ciascuno si appoggia al precedente. Se uno si ferma, ne risentono quelli che seguono." La revisione del
  resto dei testi aspetta che Andrea scelga la direzione su esempi.
- **2.5.2 in main** (13/12/2026, 10:19, Andrea: "va bene procedi", alla domanda se pubblicare e se la direzione degli
  esempi per i testi andava bene). `main` era ancora alla 2.5.1: nessuna unione da rifare. Prove: 1338 al banco e le
  prove complete su GitHub, tutte a posto. Nessun file di installazione dei moduli è cambiato (`servizi/`): dopo
  l'aggiornamento riparte solo la console, l'Hub di ICARO non si reinstalla.

**La figura di ICARO nel login (13/12/2026, `2.5.3`).** Andrea, 10:40: "l'icona di icaro nella pagina principale non
è in linea con le altre". Dalla alfa.46 l'applicazione di ICARO teneva l'icona dell'Hub: scelta di Claude, fatta quando
l'Hub girava altrove, mai chiesta. Ora `servizi/icaro.py` (`icona_nel_login`) le dà `marca/icone/icaro.svg`, servita
dall'ingresso sotto l'indirizzo del login come le figure delle pagine protette; senza marchio resta l'icona dell'Hub.
Perché non nel file del marchio per Authentik (`takit-marca.yaml`): l'applicazione la crea `icaro.py` durante
l'installazione del modulo, dopo che i file del login sono stati scritti; la voce con `!Find` sarebbe saltata e non
riprovata finché il file non cambia, e a ogni reinstallazione `icaro.py` rimetterebbe l'icona dell'Hub. Un solo posto
la scrive. Cambiando un file di `servizi/`, dopo l'aggiornamento l'Hub si reinstalla da solo e la figura cambia anche
sui server già installati. Il controllo da internet accetta anche una figura SVG.
Il disegno: la prima proposta di Claude (strati sovrapposti, "cartografie", col tratto delle altre figure) per Andrea
non somigliava abbastanza: "non possiamo creare un'icona più simile a quella originale? il più simile possibile".
L'originale (`/img/icaro-app-icon-192.png` dell'Hub, 192×192) è un riquadro azzurro con curve di livello bianche e un
segnaposto pieno con due cerchi sotto la punta; il file ha anche una fascia grigia e due bordi azzurri, quindi messo
così com'è nella cornice stava male. Ricalcarlo avrebbe portato il disegno del gestore di ICARO nel repository
pubblico: Claude ha disegnato lo stesso soggetto con curve sue (curve di livello di un rilievo inventato, distanze
ammorbidite da quattro cime appena fuori dal riquadro, terreno deformato da onde lunghe; passo 4,2, tratto 0,95), nei
colori dello stack. Due proposte: A (come l'originale, più fitta delle altre figure) e B (segnaposto e cerchi col tratto
comune). Andrea, 11:43: "A". Per questo `icaro.svg` è l'unica figura con un disegno suo dentro la cornice comune
(`FIGURE_CON_DISEGNO_PROPRIO` in `prove/prova_marca.py`).

**Testi più professionali (13/12/2026, ramo `testi-professionali`).**

- Andrea, 09:47: "in generale la parte scritta di tutto lo stack dovrebbe essere un po' più professionale". Claude ha
  proposto la direzione su cinque esempi (titoli come etichette di stato, pulsanti verbo e oggetto, niente "tu", niente
  gergo); Andrea, 10:19: "va bene procedi".
- Le regole sono in `docs/testi.md` (registro, forme, parole da evitare); `prove/prova_testi.py` controlla le forme più
  comuni (il "tu", la console in prima persona, le parole sostituite) nelle schede, nella pagina e nei messaggi della
  console e della sorveglianza.
- Riscritti: i testi della pagina della console (Riepilogo, cose da fare, pagine dei moduli, campi, aiuto), i messaggi
  della console (`takit_console.py`: errori dei campi e dei file, accesso diretto, email delle operazioni automatiche,
  ripristini), i controlli del server (`vigilanza.py`), i risultati e le email della sorveglianza (`salute.py`), le
  descrizioni e le conferme delle schede.
- Parole cambiate in tutto lo stack: "secondo accesso" → "accesso diretto" (alla console), "allarme da fuori" →
  "allarme esterno", "rimedi automatici" → "ripristini automatici", "avvisi per posta" → "avvisi email", "chi cura lo
  stack" → "i manutentori dello stack", "Ho visto" → "Segna come letto". La riga del Riepilogo con i telefoni dice
  "Operativi" (era "Via libera").
- 35 pulsanti delle schede e 5 della console rinominati (gli `id` non cambiano), per esempio "Imposta l'allarme da fuori" → "Configura l'allarme
  esterno", "Rimetti un backup" → "Ripristina un backup", "Spegni la federazione" → "Disattiva la federazione",
  "Togli una chiave" → "Rimuovi una chiave", "Fai il collaudo del server" → "Esegui il collaudo del server". I nomi
  sono cambiati anche dove i programmi li citano.
- La prima tappa di "Aggiorna tutto" si chiama "Backup preliminare" sia nella console sia in `aggiorna_tutto.py`: la
  console riconosce le tappe dal nome, che deve essere uguale nei due posti.
- Non toccati apposta i file `servizi/` dei moduli: cambiarli fa rifare l'installazione dopo l'aggiornamento (login,
  portale, TAK Server). Tre messaggi rari lì dentro citano ancora i nomi di prima ("Fai ripartire l'elenco di utenti e
  gruppi", "Manda un'email di prova"): si allineano la prossima volta che quei file cambiano per altri motivi.
- **Seconda parte** (Andrea, 11:53: "prosegui e pubblichiamo una volta sola"): riscritti i risultati delle operazioni
  (backup e archivio esterno, ripristino, motore, aggiornamenti e "Aggiorna tutto", collaudo, collegamento e relay,
  posta, federazione, accesso al server, codice per gli amministratori, pacchetto e certificati del TAK Server, nomi
  delle pagine, rapporto, pulizia del disco, prove di versione dei moduli), `installa.sh`, `aggiorna.sh` e i documenti
  per chi amministra (`README.md`, `installazione.md`, `relay-guida.md`; in `console.md` nomi e termini). Le regole
  per i risultati e le eccezioni sono in `docs/testi.md`; `prove/prova_testi.py` controlla anche questi programmi.
- Altri pulsanti rinominati: "Server federati" → "Mostra i server federati", "Dati di questo server per la
  federazione" → "Scarica i dati per la federazione", "Rifai autorità e certificati" → "Rigenera autorità e
  certificati", "Crea o cambia un utente per l'arruolamento" → "Crea o modifica un utente per l'arruolamento". Nella
  posta, i campi "Indirizzo che manda" e "Chi riceve gli avvisi" ora sono "Indirizzo mittente" e "Destinatari degli
  avvisi" (stessi `id`).
- Lasciati com'erano, apposta: i file `servizi/` (come sopra); i testi dei file generati per ingresso e login, che
  vedono i volontari (cambiarli farebbe riscrivere quei file su ogni server); le parole che un programma legge (stati,
  "Che cosa è stato fatto", "cambia l'installazione del TAK Server"); i messaggi di `strumenti/controlla.py`, che è
  per chi sviluppa; quattro pulsanti citati fuori dalle schede ("Certificato per i gateway in ascolto" da mesh2tak,
  "Torna al pacchetto di prima", "Accesso alle immagini di ICARO" e "Versioni di ICARO pubblicate" dai file
  `servizi/`).
- Corretto di passaggio: nel caricamento di un backup dalla console la data compariva come "del del 13/12/2026".
- **2.5.4 in main** (13/12/2026, Andrea: "prosegui e pubblichiamo una volta sola"). `main` era alla 2.5.3, già unita
  nel ramo: nessuna unione da rifare. Prove: 1347 al banco, tutte a posto. Nessun file di installazione dei moduli è
  cambiato (`servizi/`) e i file generati per ingresso e login sono identici a quelli della 2.5.3 (confrontati
  generandoli dalle due versioni): dopo l'aggiornamento riparte solo la console.

**Le versioni nuove dell'Hub di ICARO si verificano da sole (13/12/2026, `2.5.5`, ramo `icaro-controllo-versioni`).**

- Andrea, 13:31: "Le versioni che [il gestore di ICARO] pubblica dovrebbero essere sempre compatibili, non possiamo
  avere lo stesso approccio che usiamo con gli altri moduli?". Claude: lo stesso approccio sì; "sempre compatibili"
  invece non si può dare per certo (l'11/12 una versione mostrava l'email dell'autore nella pagina sulla privacy e
  chiedeva lo stato all'Hub del gestore). Quindi controllo leggero e prova su una copia, come per il login. Andrea,
  13:41: "La memoria del server é stata aumentata a 16 gb con 8 core quindi credo si possa fare".
- Leggero (`prova/immagini.py`, `"minuti": 3`): `registri.descrizione()` legge indice, manifesto per il processore e
  configurazione di ogni immagine (pochi KB, l'accesso non segue il rinvio verso l'indirizzo da cui il registro manda i
  file) e l'impronta che Docker annoterà. Controlla che le tre immagini ci siano, la versione dichiarata, le impronte
  già note con lo stesso numero, il patto con lo stack se c'è. Esce con "da verificare" e lascia le impronte lette.
- A fondo (`prova/prova-versione.sh`, `"a_fondo": {"memoria_mb": 2048, "minuti": 45, "di_notte": true}`): scarica le
  immagini (devono avere le impronte appena lette), copia il database in uso (schema `public` con `--no-owner
  --no-privileges`, senza i dati di `osm_*`, `overpass_cache`, `dem_rasters`; nella copia prima le stesse estensioni) e
  i dati dell'Hub (fino a 500 MB), avvia programma e pagine su una rete `internal` senza porte, e chiede attraverso le
  pagine: stato e versione, login (`/api/auth/oidc/status`, nessuna rete serve), privacy con l'email scelta e nessun
  altro indirizzo (si contano, non si scrivono), pagina principale, Socket.IO (`EIO=4`, polling). Il lavoratore non si
  avvia (i suoi lavori scaricano meteo e radar): `supercronic -test` sul suo file degli orari, senza rete. Se passa,
  `versioni-compatibili.txt` con le impronte: `prepara.sh` accetta la versione e non riscarica le immagini.
- Esiti: programma fermo o risposte sbagliate → non compatibile, immagini rimosse (si ricontrolla dalla pagina).
  Copia che non risponde entro 15 minuti → da riprovare, non "non compatibile": può dipendere dal server. Prima di
  copiare si stima lo spazio (due volte il peso delle tabelle copiate più 1,5 GB): se manca, da riprovare.
- Trovato provando con un PostgreSQL vero: una copia del solo schema `public` inizia con `CREATE SCHEMA public`, che nel
  database nuovo c'è già: con `ON_ERROR_STOP` il caricamento si fermava sempre. Quella riga si salta. Le prove
  (`prove/prova_hub_icaro_versione.py`) provano la copia con due PostgreSQL veri quando ci sono (su GitHub sì).
- Limiti, detti ad Andrea: la prova automatica non vede un'impostazione nuova che, se manca, usa risorse del gestore
  (com'era l'email della privacy): quella della privacy si controlla, le altre no. Non prova il TAK Server, le carte e
  i lavori del lavoratore. Le immagini vere e PostGIS vero non sono mai passate da qui: si vedono su takit lab.
- Di passaggio: nei file dell'Hub i segreti si nascondono prima di accorciare una riga (tagliata a metà di un segreto
  ne lasciava un pezzo); i testi di `prepara.sh` e dei pulsanti dell'Hub seguono `docs/testi.md` (lasciati nella 2.5.4
  perché stanno in `servizi/`, ora cambiati comunque); `prove/prova_testi.py` guarda anche i file Python delle prove
  di versione.
- **2.5.5 in main** (13/12/2026, 15:32, Andrea: "Pubblica"). `main` era alla 2.5.4: nessuna unione da rifare. Prove: tutte
  quelle su GitHub, compresa la copia del database in due PostgreSQL veri; al banco 1362, una sola non passa ed è la
  stessa che non passa con `main` 2.5.4 sulla stessa macchina (il collaudo dalla console: dipende dall'ambiente).
  Cambiano i file `servizi/` dell'Hub di ICARO: se è installato, dopo l'aggiornamento si reinstalla da solo. Il TAK
  Server non riparte.

**Il certificato TAK dell'Hub di ICARO (13/12/2026, `2.5.6`, ramo `hub-icaro-certificato-tak`).**

- 15:55: il gestore di ICARO manda guida e pacchetto della 0.3.1 (`icaro-hub-stack-0.3.1.tgz`). Confrontati con la
  copia del 7/12: file uguali, in più il bot Telegram (escluso dallo stack). Per il modulo nessuna impostazione nuova;
  i passi a mano della guida non vanno eseguiti su un server con lo stack (la console fa già tutto, e `docker login`
  lascerebbe il token salvato sul server). La novità che riguarda lo stack: dalla 0.3.1 ICARO Web dal computer non è
  un EUD (non manda la posizione) e ascolta TAK con il certificato dell'Hub; diventa EUD per la sessione con "EUD di
  emergenza". Nello stack l'Hub non aveva un certificato TAK (scelta del 27/11: "se serve, solo un certificato che
  legge"), quindi ICARO Web non mostrava i dati TAK.
- Due strade proposte: A, lasciare così; B, dare all'Hub un certificato che legge soltanto. Claude consigliava A finché
  il gestore non conferma che l'Hub mostra a ogni utente solo i canali dei suoi gruppi (il difetto B1 del 16/11).
  Andrea, 16:03: "facciamo B". La 0.3.1 era intanto installata su takit lab dalla verifica automatica della 2.5.5
  (controllo leggero, prova su una copia, "Aggiorna alla 0.3.1"): la prima volta con immagini e PostGIS veri.
- Il pulsante "Certificato TAK dell'Hub" (`azioni/certificato-tak.sh`, canali da un elenco come per la rete radio):
  programma `hub-icaro` del TAK Server, `certmod -og` (legge soltanto), mai amministratore, con
  `nucleo-tak/servizi/programmi.sh`; nella cartella `<dati>/hub-icaro/tak` (al posto di `tak-vuota`, montata in sola
  lettura in `data/tak-tls`) `client.pem`, `client.key` senza password e `ca.pem` con intermedia e radice (ICARO
  verifica il TAK Server con `CERT_REQUIRED` e non accetta una catena a metà); `ICARO_TAK_TLS_CERT`, `_KEY`, `_CA`
  nel file dei servizi. Niente `.p12` con la password: nel codice letto il 7/12 un `.p12` da solo non basta (serve
  anche `ICARO_TAK_TLS_CA_P12`), i tre file sì, sia indicati sia trovati nella cartella. Il codice della 0.3.1 non è
  stato letto: se la cerca altrove, il pulsante lo dice ("l'Hub non trova il certificato"). Poi riavvia il programma
  dell'Hub e chiede a `/api/tak/status` (senza login) se è collegato. L'Hub si collega a `takserver.<dominio>:8089`,
  che dentro lo stack porta direttamente al TAK Server.
- La conferma del pulsante dice che quello che arriva nei canali scelti è visibile a chiunque acceda a ICARO Web. Da
  chiedere comunque al gestore se l'Hub filtra per gruppi.
- "Controlla l'Hub di ICARO" dice se l'Hub ascolta e in quali canali (anomalia se il certificato è registrato ma
  l'Hub non lo trova o non si collega; senza certificato è solo un'informazione). `servizi/togli.sh` alla
  disinstallazione toglie l'ascolto (`certmod -D`, in un processo a parte: i file del TAK Server hanno variabili con
  gli stessi nomi di quelli dell'Hub) e cancella il certificato; i suoi testi seguono `docs/testi.md`. La copia della
  prova di versione resta senza certificato: non ascolta il TAK Server.
- **2.5.6 in main** (13/12/2026, 16:42, Andrea: "Pubblica"). `main` era alla 2.5.5: nessuna unione da rifare. Prove:
  tutte quelle su GitHub; al banco 1373, una sola non passa ed è quella del collaudo che non passa nemmeno con `main`
  sulla stessa macchina. Cambiano i file `servizi/` dell'Hub: dopo l'aggiornamento si reinstalla da solo (programma e
  lavoratore ripartono con la cartella del certificato montata). Il TAK Server non riparte.

**Il certificato TAK dell'Hub di ICARO nei due sensi (13/12/2026, `2.5.7`, ramo `hub-icaro-certificato-entrambi`).**

- 18:45, Andrea: "il certificato per l'hub di icaro deve essere in entrambi i sensi e con i canali selezionabili come
  fatto per altri moduli". I canali si sceglievano già da un elenco (campo "canali" con "ricorda", come il
  "Certificato per i gateway in ascolto" della rete radio): resta così. Cambia il verso: `certmod -g` (scrive e legge)
  invece di `-og`, come `rete-radio/azioni/certificato-ascolto.sh`. Ripremendo, `registra_il_programma` sostituisce
  canali e verso: un Hub registrato con la 2.5.6 resta in sola lettura finché non si ripreme il pulsante.
- Che cosa invia l'Hub, dal codice letto il 7/12 (`tak/tak_stream.py`; quello della 0.3.1 non è stato letto): appena
  collegato, tutti i disegni di ICARO; ogni 25 secondi le posizioni recenti (meno di 180 secondi, non LoRa) degli
  utenti di ICARO, di qualunque agenzia, tutte con l'identità del programma `hub-icaro`. Di serie aggiunge a ogni
  messaggio un gruppo di destinazione, "CNSAS-Varese" (un canale del server takit, non dello stack; commento del
  gestore: il TAK Server 5.4+ instrada anche per gruppo di destinazione). Nel file dei servizi
  `ICARO_TAK_DEST_GROUPS: "off"` (nel codice del 7/12 lascia il messaggio com'è): i messaggi vanno nei canali scelti
  con il pulsante, gli stessi da cui l'Hub riceve.
- Detto ad Andrea, prima di pubblicare: le posizioni di utenti di altre agenzie arrivano a chiunque sia nei canali
  scelti; chi usa l'app di ICARO come EUD potrebbe comparire due volte; consigliato un canale apposta per ICARO, in
  cui entrano solo i dispositivi che devono scambiare dati con ICARO. La conferma del pulsante dice dell'invio.
- "Controlla l'Hub di ICARO" dice il verso (riga 2 del file del programma: "entrambi", oppure "legge" se registrato
  con la 2.5.6, con l'invito a ripremere il pulsante). La copia della prova di versione resta senza certificato.
- Cambia `servizi/compose.yaml`: dopo l'aggiornamento l'Hub si reinstalla da solo. Il TAK Server non riparte.
- **2.5.7 in main** (13/12/2026, 19:34, Andrea: "pubblica"). `main` era alla 2.5.6: nessuna unione da rifare. Prove:
  tutte quelle su GitHub (1374); al banco una sola non passa ed è quella del collaudo che non passa nemmeno con
  `main` sulla stessa macchina. Dopo l'aggiornamento l'Hub si reinstalla da solo; il pulsante "Certificato TAK
  dell'Hub" va ripremuto per passare ai due sensi. Il TAK Server non riparte.

**Diagnosi per il gestore di ICARO e pacchetto 0.3.2 (13/12/2026, `2.5.8`, ramo `hub-icaro-diagnosi`).**

- 22:28, Andrea: "Ci sono ancora un po di problemi"; il gestore di ICARO chiede di lanciare `bash icaro-setup.sh
  diagnosi` nella cartella del pacchetto `icaro-hub-stack-0.3.2` e di mandargli il `.tgz` che crea. Pacchetto allegato
  da Andrea alle 22:35, letto e mai eseguito. Lo script è pensato per l'installazione a mano: la diagnosi si ferma
  senza il `.env` del pacchetto ("Manca .env: lancia prima bash icaro-setup.sh"); `docker compose` con il file del
  pacchetto non vedrebbe i contenitori dello stack; l'installazione che consiglia creerebbe un secondo Hub (`.env`
  nuovo, cartelle in `/srv/icaro`, `docker login`, porta 8080, amministratore di emergenza). Quindi non va lanciato
  su takit lab.
- Pulsante `azioni/diagnosi.sh`, "Diagnosi per il gestore di ICARO": lo stesso archivio (`icaro-diagnosi-DATA/` con
  `env-senza-segreti.txt`, `sistema.txt`, `docker.txt`, `compose-config.txt`, `ps.txt`, `immagini.txt`,
  `log-api|worker|db|edge.txt`, `health.json`, `cartelle.txt`) fatto dall'Hub dello stack, più `LEGGIMI.txt` (nomi
  dei contenitori e delle cartelle rispetto al pacchetto), `tak-status.json`, `controllo-dello-stack.txt` e
  `log-lavori/` (registri dei lavori del lavoratore, `cron-logs` dalla 0.3.2). Al posto del `.env`: le variabili del
  contenitore del programma come le vede Docker. Si scarica dalla pagina (`consegna`, `icaro-diagnosi-*.tgz`, 30
  minuti).
- Segreti tolti (***) prima di impacchettare: i valori del file dei segreti dello stack, quelli con un nome da segreto
  in `login.env` e `hub.env`, le chiavi dell'Hub (`hub_secrets.json`, `flask_secret_key`, `rclone.conf`, anche i
  valori dentro il token), le regole del rapporto per l'assistenza (password, token, chiavi private, impronte md5) e in
  più parametri degli indirizzi (`?code=`, `?apikey=`...), `Authorization`, cookie, token JWT e GitHub. Restano i
  percorsi dentro il contenitore (`/home/pi/...`) e il file dei servizi così com'è (solo nomi di variabili). Verifica
  finale: se un valore segreto resta in un file, il file non si consegna. Restano nomi degli utenti e indirizzi nei
  registri: lo dicono il risultato e la descrizione del file.
- Pacchetto 0.3.2 confrontato con il 0.3.1: `compose.takit.yml` monta `CARTE/maps` in `/home/pi/icaro-server/maps`
  (OpenFreeMap): aggiunto a programma e lavoratore, e `prepara.sh` crea la cartella. `nginx-edge.conf` serve
  `/tiles/local-topo/` (PMTiles Topo Alpi): nello stack vale la configurazione dentro l'immagine delle pagine
  (`Dockerfile.edge` copia `deploy/docker/nginx-edge.conf`), quindi arriva con l'immagine 0.3.2; da verificare in
  laboratorio. Dalla 0.3.2 la gestione di ICARO controlla le pagine a `edge:80`: `ICARO_EDGE_URL` resta, e le pagine
  rispondono anche al nome `edge` (nessun altro modulo usa quel nome). Nuovo nel pacchetto anche `importa PACK`
  (carte e tabelle geografiche preparate sul Raspberry del gestore): nello stack non c'è ancora un pulsante, da
  decidere.
- **2.5.8 in main** (13/12/2026, 23:16, Andrea: "Pubblica"). `main` era alla 2.5.7: nessuna unione da rifare. Prove:
  tutte quelle su GitHub (1384); al banco una sola non passa ed è quella del collaudo che non passa nemmeno con
  `main` sulla stessa macchina. Cambiano i file `servizi/` dell'Hub: dopo l'aggiornamento si reinstalla da solo.
  Il TAK Server non riparte.
- 23:27, prima diagnosi vera su takit lab (Hub 0.3.2, allegata da Andrea): nessun segreto rimasto (cercati anche
  stringhe casuali e nomi da segreto: nessuno). Dentro c'e' l'email della pagina sulla privacy, che quella pagina
  mostra gia'. `immagini.txt` vuoto: "template parsing error ... <.RepoTags>: wrong type for value; expected []string;
  got []interface {}" (in `image inspect -f` il Docker vero non accetta `join` sugli elenchi). Corretto con `range`
  (`2.5.9`, ramo `hub-icaro-diagnosi-immagini`); il Docker finto delle prove ora rifiuta `join` come quello vero.
  Cosa mostra la diagnosi: contenitori accesi, falsi allarmi della gestione di ICARO spariti; l'Hub senza certificato
  TAK ("certificato client mancante": il pulsante non e' ancora stato premuto con successo); carte assenti (cartelle
  vuote); ECMWF fallisce perche' nel lavoratore manca `cdo` (giro delle 21:20 UTC sulla 0.3.1); 9 deadlock del
  database tra le 20:01 e le 20:36 UTC durante l'import OSM (`INSERT ... ON CONFLICT` su `osm_crossings` e
  `osm_access`), con "checkpoints are occurring too frequently". Le ultime due sono del gestore.

**Il certificato TAK dell'Hub torna in sola lettura (13/12/2026, `2.5.9`, ramo `hub-icaro-diagnosi-immagini`).**

- 23:46, Andrea: "É giusto che il certificato vada nei due sensi?". Risposta di Claude: no. La scrittura va contro le
  regole fissate da Andrea il 15/11 ("takit unica fonte": ogni utente di ICARO arriva al TAK Server con il suo
  certificato; niente certificato condiviso per i dati degli utenti, quello che l'Hub aveva su takit era provvisorio).
  Le app di ICARO sono gia' EUD e mandano la posizione da sole; scrivendo, l'Hub le rimanda con l'identita'
  `hub-icaro` (persone doppie sulla mappa), nel canale scelto e non in quelli della persona (gruppi di TAK Portal
  scavalcati, anche per utenti di altre agenzie), e porta nei telefoni i disegni di chiunque usi ICARO Web. La rete
  radio e' diversa: le radio non possono avere un certificato loro. Per mandare dati da ICARO Web c'e' "EUD di
  emergenza", con il certificato personale (mai provato sullo stack). Ammesso da Claude: alle 19:34 aveva segnalato i
  rischi senza dire chiaramente che la richiesta delle 18:45 andava contro quelle regole.
- 23:51, Andrea: "Sì e pubblica". `certmod -og` (legge soltanto) come nella 2.5.6, testi della scheda e del pulsante
  come allora. `ICARO_TAK_DEST_GROUPS` resta "off" (un gruppo di destinazione di un canale in cui l'Hub non e' farebbe
  scartare i messaggi dal TAK Server). "Controlla l'Hub di ICARO" segnala un Hub registrato nei due sensi con la 2.5.7
  o la 2.5.8 e invita a ripremere il pulsante; ripremendo, `registra_il_programma` sostituisce canali e verso. Alla
  diagnosi delle 23:24 l'Hub di takit lab non aveva ancora il certificato.
- **2.5.9 in main** (14/12/2026, 00:05, Andrea alle 23:51: "Sì e pubblica"). `main` era alla 2.5.8: nessuna unione
  da rifare. Prove: tutte quelle su GitHub (1384), dopo ciascuno dei due commit; al banco quelle dell'Hub e dei
  testi. Cambia un commento del file dei servizi dell'Hub: dopo l'aggiornamento si reinstalla da solo. Il TAK Server
  non riparte.

**Il modulo APRS (14/12/2026, `2.6.0`, programma `aprs2tak` 1.0.0).**

- 20/11, Andrea: APRStac come modulo no (sorgente chiuso, si collega di serie a un riflettore pubblico, un suo ponte
  Meshtastic in conflitto con la rete radio); "potremmo fare una versione ad-hoc con tutto quello che ci interessa".
  Risposte alle domande di Claude: solo ricezione, solo internet (APRS-IS) per ora, dopo i punti 5 e 6.
  Poi: "devono essere previsti più elenchi dei nominativi e degli ssid a seconda delle organizzazioni, ogni elenco deve
  poter essere inserito direttamente dalla console, il programma deve trasmettere ogni agenzia su un canale dedicato la
  cui vista deve poter essere accesa e spenta direttamente dall'user all'interno dell'app o interfaccia web";
  "il programma deve poter essere completamente standalone, nel momento in cui viene integrato nella console si
  comporta come mesh2tak"; "evitiamo il terzo modo". Il repository `aprs2tak` (AGPL-3.0) l'ha creato Andrea.
- 13/12, 22:53, Andrea: "Procediamo con lo sviluppo di questo modulo alla luce di tutto quello fatto finora".
- Canali privati in APRS non esistono (via radio non si può cifrare): si filtra quello che arriva. Il filtro di
  APRS-IS (`b/`, elenco dei nominativi) è una riga di al massimo 512 caratteri e i filtri si sommano: aprs2tak ne usa
  fino a quattro collegamenti; oltre, le organizzazioni con una zona si chiedono per zona (`r/`) e i nominativi si
  filtrano in casa. In tutto circa 140 nominativi scritti uno per uno; con l'asterisco una serie di SSID conta uno.
- Scelte di Claude: un programma solo, libreria standard di Python, un file costruito sempre uguale dagli stessi
  sorgenti (l'impronta della 1.0.0 in `versioni-provate.txt` si ricalcola dal codice). Due modi, da solo e nello
  stack, come mesh2tak. Organizzazioni ed elenchi si gestiscono nella pagina di aprs2tak in tutti e due i modi
  (elenchi lunghi, zona, nomi sulla mappa); nella console ci sono anche "Aggiungi un'organizzazione" e "Rimuovi
  un'organizzazione" per i casi semplici (il campo "riga" ha al massimo 128 caratteri e niente spazi).
- Un canale per organizzazione: ogni organizzazione ha un programma suo nel TAK Server (`aprs-<codice>`, come "Crea il
  certificato per un programma") registrato **solo in scrittura** (`certmod -ig`) nel suo canale. Così una stazione
  arriva solo a chi è nel canale dell'organizzazione e ciascuno la mostra o la nasconde come ogni canale; aprs2tak non
  riceve niente dal TAK Server. Quando dalla pagina si aggiunge un'organizzazione, aprs2tak chiede alla console il
  pulsante "Aggiorna i certificati delle organizzazioni" (`takit_console.py chiedi`, permesso aggiunto in
  `SI_PUO_CHIEDERE`): il pulsante non riceve campi, crea e registra i programmi mancanti, li consegna ad aprs2tak e
  revoca l'accesso a quelli delle organizzazioni rimosse. Gli avvisi li invia la sorveglianza (`controllo.in_piu`).
- Il nome con cui aprs2tak entra in APRS-IS è scelto a caso all'installazione ("AT" e sei caratteri): due collegamenti
  con lo stesso nome sullo stesso server si escludono (regola di APRS-IS). I collegamenti in più usano SSID da 91 in
  su, che nessuna stazione radio può avere.
- Il punto che solo il laboratorio può dire è scritto in `laboratorio.md`: che il TAK Server 5.8 consegni ai telefoni
  del canale quello che scrive un certificato in sola scrittura.
- Da fare dopo, fuori dallo stack: gli elenchi dei nominativi li raccoglie Andrea dalle organizzazioni; nell'app di
  ICARO e in ICARO Web serve un modo per mostrare e nascondere un canale (da chiedere al gestore di ICARO).
- **2.6.0 in main** (14/12/2026, 06:38, Andrea alle 06:24: "Pubblica entrambi"). Prima aprs2tak: ramo `prima-versione`,
  prove su GitHub con Python 3.10 e 3.13 passate, poi `main`: release v1.0.0 con `aprs2tak.py` identico a quello
  costruito in sessione (impronta `34f0afab…`, la stessa di `servizi/versioni-provate.txt`), scaricato dalla release vera
  e installato con `servizi/installa.py` in una cartella di prova ("è quello provato con lo stack"). Poi lo stack:
  `main` era passato alla 2.5.9 (Hub di ICARO), ramo riportato in cima con conflitti solo in novità, diario e numero di
  versione. Prove: tutte quelle su GitHub (3.10 e 3.12); al banco 1411, una sola non passa ed è quella del collaudo
  che non passa nemmeno con `main` sulla stessa macchina. Riparte solo la console; il TAK Server non riparte. Il modulo
  si installa da "Moduli aggiuntivi"; i passi per la prova sono in `laboratorio.md`.

**Le pagine dell'Hub di ICARO non leggevano carte e meteo (14/12/2026, `2.6.1`, ramo `hub-icaro-permessi-pagine`).**

- 15:38, Andrea allega la terza diagnosi (Hub 0.3.3, stack 2.5.9, creata alle 14:37 UTC). Nel registro delle pagine
  "Permission denied" su `/var/www/html` (`carte/www`), su `/mnt/nvme/icaro-tiles/local-topo` (`carte/icaro-tiles`) e,
  dietro i collegamenti `meteo_data_*`, su `/mnt/nvme/icaro-meteo` (`cache/icaro-meteo`): 30 risposte 403. In
  `cartelle.txt` quelle tre cartelle sono `drwx------` dell'utente 1000. Causa: `prepara.sh` ha `umask 077`, quindi
  `mkdir -p` le creava 700, e il `chmod 755` toccava solo `carte` e `cache`. Il pacchetto di ICARO
  (`prepare-dirs.sh`) non cambia l'umask: 755. Le pagine (nginx, un utente diverso da 1000) non potevano entrarci:
  in ICARO Web niente livelli meteo serviti dalle pagine e niente carte locali.
- Correzione: `chmod 755` sulle cartelle di carte e meteo che crea la preparazione (solo la cima di ognuna: dentro, il
  lavoratore crea gia' cartelle 755); `dati`, `tak` e `backup-icaro` restano 700, come la cartella del modulo (i
  contenitori montano le sottocartelle). "Controlla l'Hub di ICARO" verifica i permessi delle sei cartelle che le pagine
  montano. Cambia `prepara.sh`: dopo l'aggiornamento l'Hub si reinstalla da solo e le cartelle si sistemano.
- Diagnosi: le barre di avanzamento dei registri dei lavori (righe riscritte con "\r") ora tengono solo l'ultimo stato;
  i file si leggono e si scrivono senza convertire i ritorni a capo (prima l'ECMWF diventava 3115 righe e 294 KB).
- Il resto della terza diagnosi. TAK: l'Hub riceve dal TAK Server, nel canale "CNSAS - VA", le posizioni del ripetitore e
  del gateway della rete radio di Varese (246 messaggi `a-f-G-I` in un'ora e 40 minuti); nessun telefono in quel
  periodo (`presenceCount` 0 conta le persone). ECMWF a posto con la 0.3.3 (giri delle 09:20, 10:20 e 11:20 UTC con
  codice 0). Database ancora a 2741 MB: l'import OSM resta fermo. Nuovo: 10 errori "function
  get_elevations_batch(unknown) does not exist" tra le 10:18 e le 10:20 UTC, con risposte 502 a `POST
  /api/missions/elevation/batch` (la funzione dovrebbe arrivare con i dati delle quote, nel pack di Mauro). Meteo a
  14,4 GB, in calo.
- **2.6.1 in main** (14/12/2026, 15:58, Andrea: "Pubblica"). `main` era alla 2.6.0: nessuna unione da rifare. Prove:
  tutte quelle su GitHub (1412); al banco quelle dell'Hub e dei testi. Cambia `prepara.sh` dell'Hub: dopo l'aggiornamento
  si reinstalla da solo e le cartelle di carte e meteo diventano 755. Il TAK Server non riparte.

**Rapporto di takit lab del 14/12/2026 e quattro difetti dello stack (14/12/2026, `2.6.2`, ramo `rapporto-14-12`).**

- 22:25, Andrea allega un rapporto per l'assistenza di takit lab (stack 2.6.1, preso alle 21:25 UTC), poi: "ho fatto
  questo rapporto per un controllo generale". Il server è sano: 15 contenitori accesi, nessun riavvio, nessuna chiusura
  per memoria; disco al 30%, 10 GB di memoria liberi su 16; aggiornamento alla 2.6.1 riuscito; collaudo delle 06:10
  superato (13 su 13); il portale raggiunge il TAK Server in tutti e 7 i modi. Per un controllo generale il pulsante
  giusto è "Esegui il collaudo del server" (moduli, un backup fatto e verificato, scadenze dei certificati, tutti i
  controlli della sorveglianza); il rapporto serve quando qualcosa non va.
- Da fare per Andrea: un amministratore è senza codice dal telefono da sabato sera (avviso della sorveglianza); si
  risolve con un accesso con quel nome, che fa configurare il codice. Da decidere: il certificato TAK dell'Hub di ICARO
  (06:15) ascolta il canale "CNSAS - VA", e quello che vi arriva lo vede ogni utente di ICARO Web, di qualunque agenzia;
  in alternativa un gruppo dedicato nel portale e di nuovo "Certificato TAK dell'Hub". Da tenere d'occhio: l'API di
  ICARO usa 1,46 dei suoi 2 GB.
- Normali: i collegamenti respinti sulla 8089 (programmi che esplorano internet); un telefono scollegato per tre
  minuti; un errore isolato del portale nell'elenco dei certificati; due contenitori fermi di metà novembre con nomi
  casuali, che non sono dello stack. L'ingresso è ripartito alle 21:40 con l'aggiornamento alla 2.6.1: ogni
  installazione o reinstallazione di un modulo lo riavvia (`ricarica_ingresso()` in `motore.py`), e la nota della 2.6.1
  ("Per il resto riparte solo la console") non lo diceva.
- 22:47, Andrea: "vai" (alla domanda "Correggo i quattro piccoli difetti dello stack nella 2.6.2? Riparte solo la
  console."). Le correzioni:
  1. "Certificato TAK dell'Hub" citava il pulsante con il nome di prima del 13/12/2026, "Togli l'accesso a un
     programma": il testo era stato scritto da un'altra parte dello stack mentre i pulsanti cambiavano nome. Ora
     "Revoca l'accesso a un programma"; "Controlla l'Hub di ICARO" dice "revocato". `prova_testi` controlla che nessun
     testo citi un pulsante con il nome di prima (`VECCHI_NOMI`).
  2. "chi amministra" restava nel nome del controllo della sorveglianza, nell'intestazione di `codice.py` e nella
     descrizione di "Riattiva il codice per gli amministratori": ora "gli amministratori", e `prova_testi` lo cerca.
     Restano i testi che il motore scrive nella configurazione del login ("takit - codice per chi amministra"):
     cambiarli fa riscrivere quei file su ogni server (`NEI_FILE_GENERATI`; `testi.md`, "Eccezioni"). La sorveglianza
     ricorda il controllo con la chiave `codice`, non con il nome: il nome nuovo non manda avvisi nuovi.
  3. Il rapporto scriveva "(finito con codice 1…)" dopo un conteggio a zero (`grep -c` esce con 1 quando non trova
     nulla): non più. "indirizzo=invalid IP", che Docker scrive per i contenitori sulla rete del server o fermi, diventa
     "nessuno (rete del server, o contenitore fermo)". "rifai il rapporto" diventa "ripetere il rapporto".
  4. Nel registro dei messaggi del TAK Server 40 righe di errore su 45 erano collegamenti respinti sulla 8089
     (`NotSslRecordException` o `OpenSslHandshakeException` con "Certificate error: peer not verified", anche tagliate
     a 400 caratteri) e coprivano le altre: ora si contano per indirizzo in una riga in fondo, e le altre righe restano,
     comprese quelle con il certificato di un telefono ("Peer certificate Subject DN"). Il rapporto non diceva nulla
     dell'Hub di ICARO: ora, se è installato, ha una sezione con il risultato di "Controlla l'Hub di ICARO" (lanciato
     senza `TAKIT_PAGINA`, che nel rapporto è quella del modulo Sistema) e gli errori delle ultime 24 ore di ogni suo
     contenitore.
  Altri testi allineati: "Libera spazio sul disco" ("Docker non ha rimosso i residui della costruzione delle
  immagini") e la domanda sul ruolo nell'installazione dell'Hub di ICARO ("Ruolo in ICARO degli utenti non
  amministratori"), che sta in `modulo.json` e non in `servizi/`: nessun modulo si reinstalla.
- **2.6.2 in main** (14/12/2026, Andrea: "vai"). `main` era alla 2.6.1: nessuna unione da rifare. Prove al banco:
  1416, tutte passate (6 saltate). Riparte solo la console; nessun modulo si reinstalla, quindi nemmeno l'ingresso
  riparte. Il TAK Server non riparte.

**La console sul telefono, rifatta (15/12/2026, `2.7.0`, ramo `console-telefono`).** Il 14/12 alle 22:01 Andrea:
"bisogna rivedere ampiamente la visualizzazione su dispositivi mobili, com'e' ora e' poco fruibile". Una prima
correzione (cordata più bassa, testata più corta, la barra in alto che dice quando si lavora) non è stata pubblicata:
"penso si possa fare meglio". Alle due domande di Claude ha risposto: che cosa non va, tutte e quattro ("Computer
rimpicciolito", "Troppo testo", "Azioni scomode", "Aspetto grafico"); come procedere, "2-3 proposte". Il 15/12 tre
proposte su una tela (A "Quadro", B "Elenco", C "Guida"); alle 08:40 Andrea: "La A mi piace come grafica, ma vorrei
che fosse semplice da usare". Una quarta pagina della tela, "A, semplice da usare", otto schermate; alle 08:59 "Ok
procedi". Che cosa cambia, solo sotto i 900 punti di larghezza (sul computer le dieci pagine provate sono identiche
a quelle della 2.6.2, punto per punto):
- Riepilogo: un riquadro con il pallino, la frase e i servizi essenziali in fila da sinistra a destra (la cordata
  corta: nomi di una parola, corda tratteggiata dal primo che non risponde); poi "Da fare adesso", una cosa sola con
  il pulsante grande, e sotto "Poi" le altre: toccandone una diventa quella di adesso. Restano il server in quattro
  numeri, le ultime operazioni e le note. I moduli non si ripetono: hanno la loro pagina.
- "Moduli" nella barra in basso è una pagina, non più il menu che saliva da sotto: una ricerca che trova moduli e
  azioni (nome, scorciatoia, descrizione; senza maiuscole e senza accenti), i moduli in tessere su due colonne
  (servizi essenziali, sistema, aggiuntivi e Catalogo), in fondo utente, versione, sorgente e tema. La colonna di
  sinistra sul telefono non c'è più.
- La pagina di un modulo: "‹ Moduli"; il disegno, il nome e come sta; la descrizione ferma alla terza riga con
  "Continua a leggere"; le scorciatoie in tessere; le altre azioni sotto "Altre azioni"; la scheda sotto "Scheda e
  dettagli tecnici"; l'ultima operazione in una riga che si apre.
- Ogni azione passa da un foglio che sale dal basso. I dati uno alla volta ("Passo 1 di 4"), con "Avanti" e
  "Indietro"; quelli che hanno già un valore (l'ultima risposta che la scheda fa ricordare, o quello appena scritto)
  stanno in "Già compilati", con "Cambia". I campi e il controllo finale sono quelli di sempre (`apriCampi`): il foglio
  sceglie solo quali si vedono, e un errore trovato alla fine riporta al passo del suo campo. Poi il foglio mostra il
  lavoro (le ultime righe, il tempo) e alla fine il risultato, con il file da scaricare. Si può chiudere: il lavoro si
  vede in una pillola sopra la barra in basso, e il risultato si riapre da solo alla fine. Un'azione che non chiede
  niente parte al tocco, come sul computer.
- Schede, formato 19: `scorciatoia` (nome di al massimo 22 caratteri, riga sotto di al massimo 24, al massimo quattro
  per modulo). `controlla.py` la controlla, la console la passa alla pagina. Le schede cambiate sono solo `modulo.json`:
  nessun modulo si reinstalla.
- Ripresi dalla correzione del 14/12: i bordi dello schermo (tacca, angoli), la barra in basso che si toglie mentre si
  scrive, il segno al tocco, la barra più bassa con il telefono girato.
Scelte di Claude, da rivedere se non vanno:
- Le scorciatoie. TAK Server: "Scadenze", "Prova un utente", "Certificato" (dell'amministratore), "Nuovo certificato";
  non "Crea o modifica un utente" (dove c'è il login gli utenti li gestisce il portale) e non "Riavvia il TAK Server"
  (parte senza conferma, e in una tessera si preme facilmente). Backup: "Backup adesso", "Verifica", "Elenco",
  "Scarica". Sistema: "Aggiorna tutto", "Collaudo", "Rapporto", "Libera spazio". Sorveglianza: "Controlla adesso",
  "Sospendi gli avvisi" o "Riattiva gli avvisi", "Allarme esterno".
- Dalla proposta alla pagina vera: "Cosa puoi fare" è rimasto "Azioni", "Il tuo certificato" è diventato "Certificato"
  e "Già scelto per te" "Già compilati" (la seconda persona `testi.md` la esclude). Il pulsante che manda i dati resta
  "Procedi", come sul computer.
- Nelle tessere il nome del modulo è senza la parte tra parentesi ("Login unico", non "Login unico (Authentik)").
- "Da fare adesso" è la cosa più urgente nell'ordine del computer: con gli aggiornamenti di sicurezza in attesa vengono
  prima della versione nuova del portale, che nella proposta era in cima.
- Il canale del "Nuovo certificato" è una riga da scrivere: la scheda non lo fa ricordare, quindi la prima volta i
  passi sono quattro e "Già compilati" non c'è.
- **2.7.0 in main** (15/12/2026, 10:12, Andrea: "Pubblica", dopo le schermate). `main` era alla 2.6.2: nessuna unione
  da rifare. Prove al banco: 1438, una non passa ed è quella del collaudo che al banco non passa nemmeno con `main`
  (gira come root). Sul computer 14 pagine identiche alla 2.6.2, punto per punto; sul telefono 31 prove in un browser
  vero (passi, Invio, errore che riporta al campo, "Già compilati", Esc, velo, pillola, telefono girato). **Da vedere
  su takit lab**: il percorso intero di un'azione (lavoro e risultato nel foglio), che nell'anteprima non parte.
  Riparte solo la console; nessun modulo si reinstalla. Il TAK Server non riparte.

**Rapporto di takit lab del 16/12/2026 (16/12/2026, `2.7.1`, ramo `rapporto-16-12`).**

- 16:42, Andrea allega un rapporto per l'assistenza di takit lab (stack 2.7.0, preso alle 15:40 UTC), senza testo:
  come il 14/12, un controllo generale. Il server è sano: 15 contenitori accesi, nessun riavvio, nessuna chiusura per
  memoria; carico 0,5 su 8 processori; 9,4 GB di memoria liberi su 16 (scambio usato 1,6 GB, come il 14/12); disco al
  30%. TAK Portal 2.1.10, aggiornato alle 07:30 UTC, è acceso e si è ricollegato al TAK Server. Hub di ICARO 0.3.3: a
  posto in tutti i controlli; meteo a 14,6 GB (14,4 il 14/12); l'API di ICARO da 1,46 GB a 130 MB (il 14/12 era un
  picco, non una tendenza).
- Da decidere, già aperto il 14/12 (`claude/icaro-hub-modulo-stack.md`, "Le carte"): alle 07:11 UTC ICARO Web ha
  chiesto `alps-basemap`, `alps-contours` e `alps-terrain.pmtiles` e ha avuto 25 risposte "No such file": la cartella
  `carte/icaro-tiles` è vuota. Proposta ad Andrea: base e rilievo (circa 74 GB) dalla gestione di ICARO, "Carte → Topo
  Alpi", direttamente sul server (le carte non entrano nei backup dello stack: il backup prende solo `dati` e il
  database senza le tabelle OSM); il pacchetto di Mauro (circa 30 GB) da un indirizzo di download, con un pulsante
  nuovo della console che lo scarica, lo verifica e lo importa, invece di ssh o di un disco USB (un disco USB non si
  collega a un server in affitto; con ssh un'altra persona avrebbe l'accesso al server).
- Da guardare: il database dell'Hub da 2741 MB (14/12) a 3919 MB; probabilmente l'importazione OSM, ferma il 14/12, è
  ripartita (lo dirà la prossima diagnosi per Mauro). Normale: il server di ECMWF ha risposto 503 dalle 09:20 alle 11:20
  UTC circa, e il lavoratore di ICARO ha riprovato da solo fino a scaricare.
- Difetti del rapporto della 2.6.2, trovati in questo rapporto: il filtro dei collegamenti senza certificato
  riconosceva solo quelli respinti (`NotSslRecordException`, `OpenSslHandshakeException`), e 19 delle 21 righe
  rimaste erano "Connection reset by peer" con "Certificate error: peer not verified"; nella sezione dell'Hub 16 righe
  su 25 del lavoratore erano lavori riusciti (`"error": null`, `'errors': []`) e c'erano le barre di avanzamento dei
  download (righe riscritte con "\r", che il rapporto spezza); le pagine avevano 25 righe uguali di carte che non ci
  sono; il registro del database del TAK Server era una sezione vuota; mancava quello che vede la sorveglianza, e quindi
  non si capiva se l'avviso del codice dal telefono del 14/12 c'era ancora. "Controlla l'Hub di ICARO" scriveva "la
  cartella delle carte e' vuota" sotto "carte e altimetria: 1170 MB" (quella riga conta tutta la cartella `carte`, con
  le pagine di ICARO Web).
- Correzioni nella 2.7.1, preparate sul ramo prima del sì di Andrea (si pubblicano solo con il suo sì): conta ogni riga
  con "Certificate error: peer not ver" (anche tagliata), qualunque sia la causa, tranne quelle con "Peer certificate
  Subject DN"; per i contenitori dell'Hub un filtro in Python che toglie i campi di errore vuoti prima di cercare
  "error", spezza le righe sui "\r" (ogni pezzo con l'ora della sua riga) e conta per file le richieste di file che non
  ci sono; "(nessuna riga nelle ultime 48 ore)" per il registro del database vuoto (resta il codice di uscita di
  Docker, se fallisce); sezione "Sorveglianza" da `salute.json` e `pausa-avvisi.json` (ultimo giro, moduli e controlli
  non a posto per intero, non misurati, quanti a posto, pausa degli avvisi); in "Controlla l'Hub di ICARO" il messaggio
  nomina le carte Topo Alpi. Nessun file `servizi/` cambia: dopo l'aggiornamento riparte solo la console. Filtri
  provati anche sulle righe vere del rapporto del 16/12. Prove al banco: 1439, tutte passate (6 saltate); su GitHub,
  sul ramo, passate.
- **2.7.1 in main** (16/12/2026, Andrea: "Pubblica"). `main` era alla 2.7.0: nessuna unione da rifare. Riparte solo la
  console; nessun modulo si reinstalla; il TAK Server non riparte. Nello stesso messaggio Andrea ha chiesto se dal
  rapporto si vedeva una radio nuova collegata alla rete Meshtastic ("Si chiama F161"): no, il rapporto non legge la
  rete radio (sotto).

**Connettore per Claude (21/12/2026, `2.8.0`, ramo `connettore-claude`).** Andrea ha chiesto se si potesse creare
"un connettore mio per te" da usare con lo stack: oggi Claude non raggiunge il server e ogni diagnosi passa da un
rapporto allegato o da comandi copiati. Alla domanda se valesse la pena ha risposto che i problemi da diagnosticare
capitano "abbastanza spesso". Scelte di Claude, dette ad Andrea prima di cominciare e non contestate:
- **sola lettura** nella prima versione: nessun pulsante che modifica (è un sistema di soccorso; un errore su
  "Rigenera autorità e certificati" o su un ripristino lascia fuori i telefoni). Eventuali pulsanti che modificano,
  più avanti, uno alla volta e con conferma dell'amministratore;
- **niente posizioni dei volontari** tra i dati letti: il connettore non legge il database del TAK Server né la rete
  radio. Quello che legge va ad Anthropic; con regole del CNSAS sui dati, vanno verificate prima di usarlo sul server
  vero;
- dietro il **login unico** con il codice dal telefono, solo per gli amministratori; un registro delle richieste.
Scelte tecniche di Claude: il connettore è un server MCP sul server (utente `takit-assistente`, senza privilegi, niente
Docker, solo libreria standard) che fa da server di autorizzazione OAuth per Claude (registrazione dinamica solo per
gli indirizzi di ritorno di Claude, PKCE, rotazione dei rinnovi) e rimanda ad Authentik con un fornitore suo; ogni
rinnovo ripassa da Authentik, così un amministratore tolto dal gruppo perde l'accesso entro un'ora. I pulsanti li
esegue la console da amministratore del server, ricontrollati contro `moduli/assistente/pulsanti.json` (un solo
elenco, letto da tutti e due), e compaiono tra le operazioni con l'utente `claude.<nome>`. Requisiti dei connettori
di Claude presi dalla documentazione di Anthropic (claude.com/docs/connectors/building/authentication, letta il
21/12/2026): 401 con `resource_metadata`, `authorization_servers` con il solo emittente, ritorno
`https://claude.ai/api/mcp/auth_callback` e, per Claude Code, `http://localhost:<porta>/callback` con la porta libera.
**Mai provato su un server né con Claude vero**: provato con un login finto e con le prove al banco.
- **2.8.0 in main** (21/12/2026, Andrea: "Sì"). `main` era alla 2.7.1: nessuna unione da rifare. Riparte solo la
  console; nessun modulo si reinstalla; il TAK Server non riparte. Il modulo Assistente si installa a parte, dopo aver
  aggiunto `mcp.<dominio>` nel DNS.
- **2.8.1** (21/12/2026): primo collegamento da Claude su takit lab, "Consenti" respinto con "Richiesta non valida".
  Causa: `Referrer-Policy: no-referrer` su tutte le risposte del connettore; con quella regola il browser manda
  `Origin: null` con il modulo della pagina di conferma, e il connettore accettava solo la propria origine. Ora
  `same-origin`, e "null" è accettato (la protezione vera è il gettone della pagina, casuale e da usare una volta).
  Pubblicata subito, senza chiedere: correzione della 2.8.0 appena approvata, con Andrea fermo su quel passo.

**Quattro difetti trovati rileggendo il codice (24/12/2026, `2.8.2`).** Andrea ha chiesto una revisione del lavoro fatto
sullo stack. Correzioni, preparate in una richiesta di unione e da pubblicare solo con il suo sì:
- connettore per Claude: le registrazioni sono aperte a tutti e se ne tenevano 50, le più recenti; registrandone altre si
  faceva dimenticare Claude. Ora un programma con un collegamento attivo non si toglie mai; il limite all'ora è per
  indirizzo (20) oltre che in tutto (300);
- connettore per Claude: se il login dava il rinnovo nuovo e poi non rispondeva, si rimetteva quello vecchio, già
  consumato. Ora si tiene il nuovo;
- accesso diretto: il conto delle password sbagliate era uno per tutti, e si aggiornava dopo il controllo. Ora è per
  indirizzo e si conta prima. Non c'è più un limite in tutto: con almeno 12 caratteri non ovvi, provare da molti
  indirizzi resta impraticabile, mentre un limite comune lascia fuori l'amministratore;
- "Mostra le modalità di accesso": confrontava anche le chiavi degli altri utenti con quelle di root.
