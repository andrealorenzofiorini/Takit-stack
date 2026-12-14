# La prima prova su un server

Tutto quello che c'è in questo repository è stato provato con servizi finti. Questa pagina dice che cosa serve
per la prima prova vera e che cosa ci si aspetta di trovare rotto.

## Che cosa serve

| Cosa | Chi | Note |
|---|---|---|
| Un server temporaneo Hetzner, Ubuntu 24.04, almeno 4 GB di memoria | Andrea | Si spegne e si cancella a fine prova |
| Un sottodominio di prova, per esempio `lab.takit.org`: due voci, `lab` e `*.lab`, che puntano al server | Andrea | Su Cloudflare, senza la nuvola arancione |
| Il pacchetto Docker di TAK Server 5.8 da tak.gov | Andrea | Si carica dalla console, nella pagina del TAK Server. Non in chat e non nel repository |
| Nome utente e password SMTP di Brevo | Andrea | Vanno scritti nel file dei segreti, sul server |
| Le chiavi dell'archivio Cloudflare R2 (un contenitore di prova) | Andrea | Come sopra |

## Che cosa si fa, in ordine

1. Questo repository in `/opt/takit-stack` (è privato: serve una chiave di sola lettura, come per `Takit-admin`).
2. `sudo bash /opt/takit-stack/installa.sh`: installa Docker e la console, chiede dominio e profilo e fa
   scegliere la password del secondo accesso.
3. Da qui in poi si lavora dal browser, sulla porta 19392. Posta e archivio delle copie si aggiungono al file
   dell'impianto.
4. Dalla console: "Installa" su Ingresso, poi su Login. I segreti che può creare li crea il motore; dice quali
   vanno scritti a mano.
4. `motore.py accendi`: accende ingresso e login. Si guarda se le pagine rispondono con il certificato.
5. Si installano i servizi di sistema di console, sorveglianza e copie (i file li ha scritti il motore).
6. Si entra nella console passando dal login. Le tre prove della tappa 2 con i servizi veri: il modulo di
   esempio, una copia completa riaperta, un modulo spento che fa arrivare l'email.
7. Si scrivono i servizi di TAK Server e del portale, guardandoli partire.
8. Si collegano i quattro moduli tra loro. È il lavoro più lungo.
9. La prova di ripristino: server nuovo, ultima copia, tutto torna.

## Che cosa non è stato verificato

Aggiornato al 17/11/2026, dopo le prime accensioni vere (vedi il diario qui sotto).

- **Il TAK Server visto da fuori**: la console dice che è acceso e che risponde sulla porta 8443, ma nessuno è
  ancora entrato nella sua pagina di amministrazione e nessun telefono si è collegato.
- **Entrare nella pagina del TAK Server con il certificato consegnato dalla console**: il pulsante è scritto e
  provato qui con openssl vero e un browser vero, ma non ancora sul server.
- **Il login davanti alla console**: il blocco dell'ingresso è lo stesso che funziona oggi su `admin.takit.org`,
  ma l'applicazione dentro Authentik va ancora creata. Finché non c'è, si entra dal secondo accesso.
- **L'email verso Brevo e il caricamento su R2**: provati solo contro un fornitore finto (la posta) o non
  provati affatto (R2, il cui codice però è quello in uso oggi).
- **Sorveglianza, copie e controllo degli aggiornamenti a orario**: i servizi di sistema sono installati, ma
  nessuno ha ancora guardato un loro giro vero.
- **Il portale** e i collegamenti tra i moduli (utenti, certificati, arruolamento): non c'è ancora nulla.
- **Spegnere e riaccendere tutto, copia e ripristino**: mai provati.

## Diario del laboratorio

Server di prova Hetzner, Ubuntu 24.04, dominio `lab.takit.org`. Quello che si è visto davvero, in ordine.

| Quando | Che cosa | Com'è andata |
|---|---|---|
| 16/11/2026 | `installa.sh` | Arriva in fondo. La porta del secondo accesso non si apriva: lo script stringeva i permessi dei file scritti dopo. Corretto (`6c58252`) |
| 16/11/2026 | Secondo accesso, porta 19392 | Funziona, con la password scelta dal terminale |
| 16/11/2026 | "Installa" su Ingresso (Caddy) | Funziona al primo colpo. `https://lab.takit.org` risponde con il certificato vero |
| 16/11/2026 | "Installa" su Login (Authentik 2026.8.3) | Parte e risponde su `authentik.lab.takit.org`. La prima impostazione va aperta dall'indirizzo di base: l'indirizzo lungo `/if/flow/initial-setup/` viene rifiutato da questa versione |
| 16/11/2026 | Prima impostazione di Authentik | Fatta dall'indirizzo di base: amministratore `akadmin` creato |
| 16/11/2026 | Caricamento del pacchetto di TAK Server dalla console | Riuscito con il file vero: `takserver-docker-hardened-5.8-RELEASE-103.zip` |
| 17/11/2026 | "Installa" su TAK Server, primo tentativo | Pacchetto aperto, certificati e configurazione riusciti. Costruzione del database fallita: sul server c'era solo il costruttore vecchio di Docker. Corretto (`44ab340`) |
| 17/11/2026 | "Installa" su TAK Server, secondo tentativo, dopo `apt-get install -y docker-buildx` | Riuscito: immagini costruite, database e server accesi, porta 8443 che risponde, certificato dell'amministratore registrato |
| 17/11/2026 | Stato di salute dei contenitori, sette ore dopo | Server del TAK Server: sano (risponde all'amministratore con il certificato e supera il controllo dei file, anche con la cartella `tak/` montata). Database: funziona ma risultava "non sano" per un difetto della lista di file del pacchetto. Corretto nel file dei servizi |
| 17/11/2026 | Memoria con ingresso, login e TAK Server accesi | 7,6 GB in tutto, 4,3 usati, 3,3 disponibili. Nessuna memoria di scambio |
| 17/11/2026 | Console 2.0.0-alfa.3: dati dell'autorità, "Rifai autorità e certificati", "Aggiorna l'installazione", "Consegna il certificato dell'amministratore" | Andrea è entrato nella pagina di amministrazione del TAK Server con il certificato consegnato dalla console. Tutti i contenitori risultano sani, database compreso: la correzione al suo controllo è applicata, e il database ricreato ha ritrovato i suoi dati. Il testo del rifacimento dei certificati non è stato riportato: la catena nuova è da confermare leggendo il certificato del server |
| 17/11/2026 | Catena dei certificati sul server, letta con openssl | Confermata: il certificato del server porta i dati scritti nella console (CNSAS, Stazione di Varese, Varese, Lombardia, IT) ed è firmato dall'intermedia `takit-lab-intermedia`; scade il 16/11/2028. Gli script del pacchetto 5.8 si comportano come quelli della guida |
| 17/11/2026 | Riavvio del server (`reboot`, nucleo nuovo 6.8.0-149) | Dopo un minuto tutti i contenitori sono di nuovo accesi e sani, senza toccare nulla. Da confermare: console riaperta sulla porta 19392 e pagina del TAK Server riaperta con il certificato |
| 17/11/2026 | Dopo il riavvio: console dal secondo accesso | Si riapre (Andrea ci ha premuto "Aggiorna l'installazione" sul Login). La pagina del TAK Server dopo il riavvio non è stata riportata |
| 17/11/2026 | La console dietro al login: `https://admin.lab.takit.org` | Funziona al primo colpo: la console si apre "Collegato come akadmin". Il file scritto dal motore è stato applicato da Authentik senza toccare nulla a mano. La pagina di login non è comparsa perché nel browser c'era già la sessione di Authentik del giorno prima: da confermare con una finestra anonima |
| 17/11/2026 | Preparato, da provare: certificato pubblico sulla porta dell'arruolamento, certificato del server con il nome vero, utente di prova | Vedi sotto, "L'arruolamento di un telefono" |
| 17/11/2026 | Finestra anonima su `https://admin.lab.takit.org` | Porta al login: chi non è entrato non vede la console |
| 17/11/2026 | Lucchetto su `https://takserver.lab.takit.org:8446` | **Senza avvisi**: Caddy ha ottenuto il certificato e il TAK Server 5.8 lo usa sulla porta dell'arruolamento |
| 17/11/2026 | `aggiorna.sh` e giro di ogni notte | `systemctl list-timers takit-notte.timer`: prossima partenza 18/11 alle 04:30:52. Il comando nuovo ha installato il servizio |
| 17/11/2026 | Prova dei telefoni | Rimandata da Andrea a quando tutta la parte della console è finita |
| 17/11/2026 | Utenti e gruppi dal login (commit da `6f804e3`) | **Non applicato al server**: Andrea ha chiesto di studiare prima TAK Portal. Corretto di conseguenza, vedi sotto |
| 18/11/2026 | Modulo del portale (TAK Portal 2.0.36), certificato dei moduli, chiave del login, percorsi aperti | Scritti e pubblicati, **da provare sul server**. Vedi sotto, "Il portale" |
| 18/11/2026 | `aggiorna.sh`, poi "Aggiorna l'installazione" su Login e TAK Server | Fatti da Andrea. Si deduce dal passo dopo: Authentik ha applicato il file della chiave del portale (la chiave è accettata ed è di amministratore) e il TAK Server ha creato, registrato e lasciato il certificato dei moduli, con gli script veri del pacchetto 5.8 |
| 18/11/2026 | "Installa" sul Portale | **Quasi tutto al primo colpo**: codice 2.0.36 scaricato (è quello provato), immagine costruita sul server, certificato e chiave al loro posto, impostazioni scritte, database e portale accesi e in salute, dal portale il login risponde. **Non riuscito**: dal portale il TAK Server "non risponde in tempo" (la prova aspettava 10 secondi). Causa non ancora accertata, vedi sotto |
| 18/11/2026 | Le due prove nuove, dopo `aggiorna.sh` | **Dal server**, con il certificato dei moduli, il TAK Server risponde subito (versione `5.8-RELEASE-103-HEAD`, 0 secondi): certificato, registrazione come amministratore ed elenco del login funzionano. **Dal contenitore del portale**, stesso certificato: il nome porta a `172.18.0.4`, la porta si apre, il collegamento cifrato riesce, ma la risposta non arriva in 90 secondi. Nello stesso momento la console segnava il Login "non risponde" (errore 503 sulla pagina di salute) |
| 18/11/2026 | "Prepara un rapporto per l'assistenza" | Il pulsante funziona (anche la fotografia dei fili del TAK Server). **Dal rapporto si vede la causa**: il TAK Server interroga l'elenco del login a ogni domanda con un certificato, l'elenco era nel modo che chiede ad Authentik ogni volta, e con il portale acceso Authentik è andato in sovraccarico. Errore di configurazione dello stack, non del server. Vedi sotto, "Il sovraccarico del login" |
| 18/11/2026 | Correzione: elenco che risponde dalla memoria, flusso suo, ripartenza e verifica dell'elenco, portale che non si accende con l'elenco nel modo lento | Scritta e pubblicata, **da provare sul server** |
| 18/11/2026 | Console 2.0.0-alfa.4, dallo studio della console di infra-TAK: server nel Riepilogo, moduli a gruppi, "Aggiorna lo stack", "Riavvia il server", pagina di aiuto, limite ai registri | Scritta e provata con un browser vero sul computer di lavoro. **Da vedere sul server**: i numeri veri del server e i nomi dei contenitori, il pulsante che aggiorna lo stack (riavvia la console mentre lavora), i contenitori ricreati con il limite ai registri |
| 18/11/2026 | Memoria di scambio da 4 GB (decisione di Andrea): pulsante "Crea la memoria di scambio" | Scritto, **da premere sul server**. Dopo, nel Riepilogo, sotto "Memoria" deve comparire "scambio: 0 MB di 4 GB" |
| 18/11/2026, sera | Tutti i passi sul server (versione `3433cab`), poi il rapporto delle 19:36 con il portale acceso | **La correzione del sovraccarico regge.** L'elenco risponde dalla memoria (6 utenti, in 1 secondo); nel suo registro le domande del TAK Server sono servite in 0 millisecondi; dal contenitore del portale il TAK Server risponde in 0,0 secondi in tutte e sette le varianti (la mattina: fino a 25 secondi o niente); carico del server 0,19 (la mattina 11-14), database del login al 6% (la mattina 240%). Il flusso riservato agli avamposti accetta l'avamposto dello stack. Memoria di scambio: 4 GB, usati 0. Contenitori ricreati con il limite ai registri, tutti in salute, nessun riavvio. `https://takportal.lab.takit.org` porta al login e, entrati come `akadmin`, al portale |
| 18/11/2026, 19:50 | Prima prova del pulsante "Aggiorna lo stack all'ultima versione", dal secondo accesso | **Il pulsante funziona, la pagina no.** Sul server: versione nuova (`0b4a512`), servizi riscritti, console riavviata, lavoro finito senza errori in 4 secondi (dal registro di sistema). Nella pagina: cerchio che gira per un quarto d'ora, fino a un F5. Causa: il login del secondo accesso sta nella memoria della console e si perde quando la console riparte; la pagina riceveva "serve il login" a ogni domanda, lo scriveva solo in piccolo in cima e teneva il cerchio. Corretto nella console `2.0.0-alfa.6` (vedi sotto) |
| 18/11/2026, 20:25 | Dal portale: agenzia, gruppo e utente di prova (`prova1lab`); poi "Controlla l'elenco" e il rapporto | **L'utente creato dal portale arriva al login e all'elenco** (da 6 a 7 utenti, entro un minuto). "Controlla l'elenco" diceva però "nessun gruppo che inizi con tak_": **era sbagliata la prova, non il portale** (vedi sotto). Corretta. Dal rapporto, in più: "Controlla le scadenze dei certificati" dice "la più vicina è tra 728 giorni"; la sezione nuova con le ultime operazioni della console funziona; carico 0,10 |
| 18/11/2026, 23:10 | Stack aggiornato alla `56a4308` dal pulsante; "Controlla l'elenco" con la prova corretta; ingresso nella console con l'utente di prova | **Tutta la catena portale → login → elenco è confermata.** "L'elenco di utenti e gruppi risponde: 7 utenti. Gruppi che il TAK Server userà come canali: PROVA Main (0 utenti), PROVA Squadra (1 utente)". `PROVA Main` lo crea TAK Portal da solo insieme all'agenzia (`services/autoCreateGroups.service.js`). **La console respinge chi non è amministratore**: `prova1lab`, entrato dal login, riceve "Permesso negato" |
| 18/11/2026, 23:20 | Andrea decide: la prova con un telefono aspetta l'app di ICARO | Scritto il pulsante "Prova l'arruolamento di un utente" (console `2.0.0-alfa.7`, formato 7 delle schede): fa dal server le domande di un dispositivo che si arruola. Provato nella sessione contro un TAK Server finto su due porte e nella pagina con un browser vero. **Da provare sul server** con `prova1lab` |
| 19/11/2026, notte | "Procedi" di Andrea: avvisi per email | Console `2.0.0-alfa.8`: "Imposta la posta" nella pagina Posta di servizio (prova prima di salvare) ed email quando lo stack fa una cosa da solo. Provato nella sessione con un fornitore finto che vuole cifratura e chiave, e nella pagina con un browser vero. **Da provare sul server** con i dati di Brevo: è la prima email vera dello stack |
| 19/11/2026, 00:20 | "Aggiorna lo stack", per quel che si ricava dalla `56a4308` alla `dab79c5` (non c'è un'uscita del server che lo dica: è l'ultima versione vista sul server e l'ultima pubblicata a quell'ora) | Andrea: "appena dopo l'aggiornamento sembra che tutto il sistema si disattivi e ci metta un paio di minuti prima di tornare raggiungibile". **Non si era spento niente: era lo stato della console a essere sbagliato.** Chi esegue i pulsanti resta in memoria con il codice di prima fino a fine lavoro; l'aggiornamento portava schede in formato 7; finito il lavoro ha rifatto lo stato leggendo le schede nuove con le regole vecchie (formati fino al 6): "le schede hanno errori", pulsanti fermi. Dopo 120 secondi la console ha chiesto uno stato nuovo, fatto da un programma appena partito, ed è tornato tutto. Riprodotto nella sessione: il codice della `56a4308` sulle schede della `dab79c5` trova 32 errori. Corretto nella console `2.0.0-alfa.9` |
| 19/11/2026, 10:13 | Risposta di Andrea su che cosa ha visto in quei due minuti | "Nella pagina non c'erano messaggi di errore, semplicemente tutti i pallini non erano colorati e le scritte erano tutte attenuate." **È lo stesso guasto, e la riproduzione lo mostra uguale**: programma della `56a4308` in memoria, file della `dab79c5` sul disco, pagina aperta in un browser vero. Lo stato che ne esce ha tutte le misure "ignote" (spie grigie), i pulsanti fermi (scritte attenuate), TAK Server e Posta spariti dall'elenco. La frase "Le schede hanno errori" c'era solo nel Riepilogo: nella pagina di un modulo, dov'era Andrea, non c'era scritto niente. Corretto nella console `2.0.0-alfa.10`: ogni pagina con i pulsanti fermi lo dice in cima |
| 19/11/2026, 11:51 | Andrea aggiorna lo stack alla alfa.11 e, vista la notifica, TAK Portal alla versione nuova (la 2.0.37, uscita la sera del 18/11) | **Il controllo di ogni mattina ha trovato da solo la versione nuova di TAK Portal e il pulsante "Aggiorna alla ..." l'ha installata**: è la prima volta, sul server, di tutte e due le cose. La notifica del portale è sparita. Quella dello stack ("È uscita una versione nuova dello stack") **è rimasta anche dopo l'aggiornamento: difetto dello stack**. Il conto delle modifiche lo scrive il controllo, una volta al giorno, e dopo l'aggiornamento nessuno lo correggeva (per i moduli lo fa il motore). Corretto nella console `2.0.0-alfa.12`: il conto vale solo per la versione dello stack per cui è stato fatto. **Non ancora visto**: il risultato dell'aggiornamento del portale. La notifica sparisce appena il portale si accende con la versione nuova, anche se l'ultimo controllo (salute e collegamenti) non riesce: serve il risultato di "Controlla i collegamenti del portale" |
| 19/11/2026, 13:37 | Andrea: "Prova arruolamento fatta" | **Il risultato non l'ha detto**: non si sa ancora se il TAK Server 5.8 ha accettato nome e password di `prova1lab`, se gli ha firmato il certificato e quale canale gli ha dato. Chiesto di nuovo. La posta la imposterà più avanti |
| 19/11/2026, 15:00 | Andrea: è a casa, non al server; manderà le righe di "In breve" della prova di arruolamento. Chiede "una visualizzazione ottimizzata per lo smartphone" | Fatta nella sessione (console `2.0.0-alfa.14`), provata con un browser che fa il telefono. **Sul server e su un telefono vero non è ancora stata vista.** Il laboratorio, per quel che ha riferito Andrea, è alla alfa.11 con TAK Portal 2.0.37 |
| 19/11/2026, 16:10 | Andrea chiede: il non necessario in elenchi chiusi; tutti i controlli del Guard Dog di infra-TAK nella sorveglianza; "procedi col prossimo punto" | Fatti i primi due nella sessione (console `2.0.0-alfa.15`). **Nessuno dei controlli nuovi è stato visto su un server.** Il "prossimo punto" è stato letto come il secondo dell'ordine in `studio-infra-tak.md`, i certificati del TAK Server dalla console: non cominciato, chiesto ad Andrea da quale dei tre pezzi partire |
| 19/11/2026, 16:52 | Andrea: "va bene" al certificato per un programma come prossimo punto; guardia e sicurezza "il più sicure possibile"; descrizioni dei pulsanti sotto una tendina "info" | Fatte guardia, sicurezza e tendina (console `2.0.0-alfa.16`), provate nella sessione. **Sul server non è ancora arrivata nemmeno la alfa.15.** Il certificato per un programma non è cominciato |
| 19/11/2026, 17:15 | Andrea: "procedi col prossimo punto del programma, ma l'impaginazione è da migliorare ancora, è troppo semplicistica e poco professionale" | Fatti nella sessione il certificato per un programma e una veste nuova della pagina (console `2.0.0-alfa.17`). **Nessuno dei due visto sul server.** Per il certificato la prova vera è collegare un programma e vedere se entra nel canale |
| 19/11/2026, 17:49 | Andrea: "ok procedi, poi vedrò il risultato sul PC una volta a casa" | Aggiunto "Togli l'accesso a un programma" (stessa versione `2.0.0-alfa.17`, la pagina non cambia). Per la veste si aspetta il suo parere dal computer. Nuova autorità intermedia e revoca non cominciate: aspettano la prova del certificato per un programma sul laboratorio |
| 19/11/2026, 18:02 | Andrea: "procedi con tutti i punti che puoi già portare avanti per arrivare a completare il sistema" | Fatti nella sessione (console `2.0.0-alfa.18`): archivio dei backup dalla console, verifica della copia fuori dal server, chiave dei backup da scaricare. **Trovato un difetto mai visto su un server**: l'invio all'archivio non avrebbe mai funzionato (vedi sotto) |
| 19/11/2026, 18:07 | Andrea: "procedi" | Fatti nella sessione (console `2.0.0-alfa.19`): versione dell'ingresso scritta (Caddy 2.11.7 invece di "l'ultima"), regole di sicurezza della pagina mandate al browser, controllo delle porte aperte che conta anche quelle legate all'indirizzo pubblico del server. Guardato l'avviso del TAK Server su `takserver.jks` (vedi sotto): innocuo, non toccato |
| 19/11/2026, 19:13 | Andrea: "non ho altri server di prova a disposizione ora, procedi con mesh2tak" | Fatti nella sessione: mesh2tak 1.21.0 (la rete dentro lo stack) e console `2.0.0-alfa.20` (modulo Rete radio, schede formato 8 con servizi del server). Provato con server finti, un gateway finto in HTTPS e le prove di mesh2tak su GitHub (sshd e Caddy veri, browser). **Mai provato su un server**: è la prossima prova in laboratorio (vedi sotto, "La rete radio in laboratorio") |
| 19/11/2026, 20:49 | Andrea: una release non deve peggiorare l'uso su un altro sistema, il server ufficiale va aggiornato dopo ogni release, e nello stack servono tutte le funzioni del programma originale | Fatti nella sessione: mesh2tak 1.22.0 e console `2.0.0-alfa.21`. Nello stack tornano "Gestisci la radio" da internet (`meshtastic-NOME`, pubblicato dall'ingresso dello stack dietro al login), "Aggiorna il server" dalla pagina (lo esegue la console) e le figure delle icone. Accanto a infra-TAK la 1.22.0 si comporta come la 1.20.0: provata con tutte le prove di mesh2tak su GitHub (sshd, Caddy, browser veri). Con lo stack provata anche con la console e il motore veri dello stack, su un server finto. **Non provato con un gateway vero dentro lo stack**: in laboratorio non ce n'è uno |
| 20/11/2026, 10:23 | Andrea: Node-RED generale, senza il flusso degli elicotteri; CloudTAK non si usa | Fatti nella sessione: modulo Flussi (Node-RED 5.0.10) e console `2.0.0-alfa.22`, con il pulsante che dà a Node-RED il certificato di un programma; CloudTAK fuori dal profilo. Provati: la scheda e il file dei servizi (validato da Docker Compose), l'installazione con il motore vero su un server finto, i pulsanti dei certificati con openssl vero, la prova del collegamento contro un TAK Server finto in TLS. **Mai provato su un server** (vedi sotto, "Node-RED in laboratorio") |
| 20/11/2026, 11:33 | Andrea: "Il prossimo punto?" | Fatto nella sessione: il ripristino dei backup, console `2.0.0-alfa.23` (pagina Backup, "Mostra i backup" e "Rimetti un backup"; backup con versioni, stato e proprietari dei file). Provato con il motore vero e un Docker finto (stesso server, server nuovo, rifiuti, un database che non si carica) e, per i database, con un PostgreSQL 16 vero. **Mai provato su un server** (vedi sotto, "Rimettere un backup sullo stesso server") |
| 20/11/2026, 12:44 | Andrea: "concentriamoci sulla costruzione delle parti mancanti" | Fatto nella sessione: il modulo ICARO, console `2.0.0-alfa.24` (il collegamento dell'Hub con il login, come `collega-icaro.sh` sul server takit, dalla console, con i codici da scaricare) e il certificato di un programma che legge soltanto. Provato con un Authentik finto, con le regole del login eseguite davvero e con un browser vero. **Mai provato su un server** (vedi sotto, "ICARO in laboratorio") |
| 20/11/2026, 12:52 | Andrea: "Punto C sicuramente dobbiamo implementare la federazione" | Fatto nella sessione: il modulo Federazione, console `2.0.0-alfa.25` (accendere e spegnere la federazione del TAK Server a server fermo, i dati di questo server da scaricare, aggiungere un server federato con le sue autorità e i canali, collegarsi con il controllo del nome e dell'autorità, cambiare i canali, togliere; porta 9001 pubblicata dal TAK Server; campi `certificato` e `canali` della console, formato 10). Provato contro un TAK Server finto che risponde come il sorgente pubblico 5.7, con porte di federazione finte in TLS e con un browser vero. **Mai provato con un TAK Server vero** (vedi sotto, "Federazione in laboratorio") |
| 20/11/2026, 17:21 | Andrea: "Procedi" (scaricare e caricare un backup dalla console) | Fatto nella sessione: console `2.0.0-alfa.26`, pagina Backup con "Scarica un backup" (l'ultimo o per nome, anche dall'archivio fuori o quello caricato) e "Carica un backup"; la console dà i file a pezzi (fino a 20 GB, con l'avanzamento nella pagina e un nuovo tentativo se il collegamento cade) e riceve file per i pulsanti (formato 11). Provato con gpg vero, l'archivio S3 finto, il ripristino vero fino a un server nuovo, e con un browser vero (40 MB a rete rallentata, interruzione, nome cambiato dal computer). **Mai provato su un server** (vedi sotto, "Scaricare e caricare un backup") |
| 20/11/2026, 18:36 | Andrea: "si procedi, prendi come riferimento quello che fa infratak e se puoi miglioralo" (aggiornare il TAK Server a un pacchetto nuovo) | Fatto nella sessione: console `2.0.0-alfa.27`, pagina TAK Server con "Aggiorna il TAK Server al pacchetto caricato" (controlli, backup, immagini costruite a TAK Server acceso, copia del database, scambio, controllo della versione che risponde, ritorno da solo se non risponde) e "Torna al pacchetto di prima"; con lo stesso pacchetto rifà le immagini. Provato con un Docker e un TAK Server finti e con un server cifrato vero per la domanda della versione. **Mai provato con un pacchetto vero** (vedi sotto, "Aggiornare il pacchetto del TAK Server") |
| 20/11/2026, 21:24 | Andrea, dal laboratorio: "Server federati" dice "sulla porta 9001 rifiuta il collegamento" con la federazione accesa; il punto di ritorno della alfa.27 è "una grande cazzata"; Riepilogo a due colonne e "Aggiungi o togli" da cambiare; "Cosa puoi fare" da migliorare; Caddy deve mostrare tutti gli indirizzi, "eventualmente modificabili" | Fatto nella sessione, console `2.0.0-alfa.28`: il punto di ritorno resta una versione che funzionava (un tentativo non riuscito non lo tocca); la porta 9001 era quasi certamente non pubblicata dal contenitore del TAK Server, nato prima della alfa.25 (i pulsanti adesso lo distinguono, "Accendi" rifà il contenitore); Riepilogo a una colonna, "Catalogo dei moduli", segni ed etichette nei pulsanti; pagina Ingresso con tutti gli indirizzi e il cambio del nome di console, portale e Node-RED, provato prima di farlo. **Da provare sul laboratorio** (vedi sotto, "La alfa.28 in laboratorio") |
| 20/11/2026, 22:40 | Andrea: "si fallo" (l'avviso fisso per i moduli da reinstallare) | Fatto nella sessione, console `2.0.0-alfa.29`: ogni installazione annota i file con cui è stata fatta; se un aggiornamento dello stack li cambia, "Da fare" dice "va aggiornata l'installazione" con il pulsante. Per i moduli installati prima le impronte si ricostruiscono dal registro di git al primo aggiornamento. **Da vedere sul laboratorio**: dopo l'aggiornamento alla alfa.29 il TAK Server deve comparire in "Da fare" (passi in "La alfa.28 in laboratorio") |
| 20/11/2026, 23:10 | Andrea, dopo l'aggiornamento alla alfa.29: "Controlla i collegamenti del portale" dice "porta 8443 chiusa" (rapporto delle 22:09) | **Errore dello stack (alfa.25), visto adesso.** "Accendi la federazione" aveva tolto dal deposito delle autorità della federazione la radice di questo server, l'unica; alla ripartenza chiesta da "Da fare" (22:05) la parte web del TAK Server non è partita ("the trustAnchors parameter must be non-empty", connettore 8444): niente 8443, 8446 e portale. Funzionavano 8089 e la federazione sulla 9001 (la correzione della alfa.28 c'è: "Federation server (v2/https) started, listening on port 9001"). L'installazione ha detto "✔" perché provava solo ad aprire la porta, che Docker tiene aperta. Corretto nella console `2.0.0-alfa.30` (vedi sotto, "La alfa.30 in laboratorio") |
| 17/11/2026 | Arruolamento, passi da 1 a 5 (aggiornamento, "Aggiorna l'installazione", lucchetto sulla 8446, "Rifai autorità e certificati", certificato nuovo dell'amministratore) | Andrea riferisce di essere arrivato al passo 5, senza segnalare errori. Non ho visto i testi dei risultati: il certificato pubblico sulla 8446 lo considero confermato solo quando un telefono si è arruolato |

Da ricordare: finché l'amministratore del login non ha scelto la sua password, chiunque apra per primo quella
pagina può farlo al posto suo. Va fatto subito dopo l'installazione.

## TAK Server 5.8: quello che si sa dal pacchetto vero

Per la 5.8 tak.gov offre un solo pacchetto Docker, quello **hardened**. Non serve nessun account in più: le tre
immagini partono da archivi pubblici (Red Hat UBI 10 per i certificati e per il database, `eclipse-temurin` di
Docker Hub per il TAK Server). Le istruzioni ufficiali stanno nel codice sorgente pubblico
(`TAK-Product-Center/Server` su GitHub, GPL-3.0, cartella `src/takserver-core/docker/hardened`), che però è
fermo alla 5.7: per i dettagli della 5.8 fanno fede i file del pacchetto.

| Contenitore | File di costruzione | Che cosa fa |
|---|---|---|
| Certificati | `docker/Dockerfile.ca` | Crea autorità e certificati (`generateClusterCertsIfNoneExist.sh`) in `/tak/certs/files`, poi resta fermo. Serve una volta sola: i file si copiano fuori e finiscono in `tak/certs/files` |
| Database | `docker/Dockerfile.hardened-takserver-db` | PostgreSQL 18 con PostGIS. Copia `tak/` dentro l'immagine; parte con `db-utils/configureInDocker.sh` |
| TAK Server | `docker/Dockerfile.hardened-takserver` | Copia `tak/` dentro l'immagine (configurazione e certificati compresi), utente `tak` (1001). Parte con `configureInDocker.sh init`: cinque processi Java |

Conseguenze per il modulo `nucleo-tak`:

- Prima di costruire le immagini vanno preparati, dentro la cartella `tak/` del pacchetto aperto, i certificati e
  `CoreConfig.xml` (indirizzo del database e password): l'immagine se li porta dentro.
- Le costruzioni durano molti minuti: il limite di 15 minuti dei pulsanti della console non basta per questa
  installazione.
- I dati del database vanno in un volume con nome; certificati e registri in cartelle montate, come fa il file
  di composizione ufficiale della variante "full".
- L'amministratore del TAK Server si registra dopo l'avvio, con l'impronta del certificato `admin.pem`.

### Come lo fa il modulo (scritto il 17/11/2026, da provare)

`moduli/nucleo-tak/servizi/prepara.sh` apre il pacchetto in `<dati>/nucleo-tak/pacchetto-aperto`, costruisce e
lancia il contenitore dei certificati (una volta sola), copia i certificati in `tak/certs/files`, scrive
`CoreConfig.xml` (password del database; la password di fabbrica `atakatak` dei certificati sostituita con un
segreto del server), dà alla cartella `tak/` i permessi dell'utente 1001 e costruisce le due immagini.
`servizi/compose.yaml` accende database e server; `servizi/dopo.sh` aspetta la porta 8443 e registra il
certificato dell'amministratore.

Due scelte diverse dalle istruzioni ufficiali, da tenere d'occhio: la cartella `tak/` è montata in `/opt/tak`
invece di restare dentro l'immagine (così configurazione, certificati e utenti restano sul server e vanno nelle
copie), e i certificati non usano la password di fabbrica.

Da decidere prima del server vero: i dati scritti nell'autorità di certificazione (paese, regione, città,
unità). Oggi sono valori generici (`IT`, `takit`); cambiarli dopo vuol dire rifare tutti i certificati.

### Primo tentativo sul server (17/11/2026)

Pacchetto aperto, certificati creati dal contenitore ufficiale e configurazione scritta: tutti e tre riusciti
al primo colpo. La costruzione dell'immagine del database è fallita, ma il motivo non si è visto: la console
teneva solo l'inizio dei testi lunghi e Docker, quando fallisce, li stampa per intero. Corretto: di un testo
lungo restano inizio e fine, e le costruzioni scrivono in `<dati>/nucleo-tak/costruzione/*.log`, mostrando
solo le ultime righe se vanno male.

### Il motivo: il costruttore vecchio di Docker (17/11/2026)

La costruzione del database si ferma al passo `initdb` con
`could not change permissions of directory "/var/lib/postgresql/data": Operation not permitted`.

Non è un difetto del pacchetto: il suo file di costruzione dichiara quella cartella `VOLUME` e **dopo** le
cambia proprietario e ci crea il database. Il costruttore vecchio di Docker butta via ogni modifica fatta a una
cartella dopo che è stata dichiarata `VOLUME`; quello attuale (BuildKit) la tiene. È una differenza
documentata da Docker. Sul server di prova c'era solo il costruttore vecchio, perché su Ubuntu quello nuovo sta
in un pacchetto a parte, `docker-buildx`, che `installa.sh` non metteva.

Corretto così:

- `installa.sh` installa anche `docker-buildx` e controlla che risponda;
- `prepara.sh` si ferma subito, prima di toccare qualsiasi cosa, se BuildKit manca, e dice il comando per
  metterlo; le costruzioni lo chiedono in modo esplicito (`DOCKER_BUILDKIT=1`);
- l'architettura (`TARGETARCH`) non viene più passata a mano: con BuildKit arriva da sola, come il file di
  costruzione si aspetta.

Nota: i certificati erano stati creati con il costruttore vecchio e sono buoni lo stesso, perché quel file di
costruzione non usa `VOLUME`.

### Secondo tentativo: riuscito (17/11/2026)

Con `docker-buildx` installato l'installazione dalla console arriva in fondo. "Riuscita" vuol dire, in
ordine: le due immagini costruite dal pacchetto, database e server accesi, la porta 8443 che risponde, il
certificato dell'amministratore registrato con `UserManager.jar`.

Non vuol dire ancora che il TAK Server sia stato usato: vedi "Che cosa non è stato verificato".

Da fare prima di un server vero, e da non dimenticare:

- Il contenitore ufficiale dei certificati crea anche un certificato di prova, `user`. Su un server vero va
  tolto o revocato: è un certificato valido che nessuno ha chiesto.
- I dati scritti nell'autorità di certificazione sono ancora quelli generici (`IT`, `takit`).
- Il certificato del server porta il nome `takserver`, non il nome del dominio: il browser avvisa, e
  l'arruolamento dei telefoni sulla porta 8446 andrà sistemato quando si collegano i moduli.
- Le porte 8089, 8443 e 8446 sono pubblicate da Docker su tutte le interfacce, quindi raggiungibili da
  internet anche se sul server c'è un firewall locale: Docker lo scavalca.

### Il database "non sano" (17/11/2026)

`docker ps` mostrava `takit-nucleo-tak-db-1` come `unhealthy` mentre tutto funzionava. Il controllo ufficiale
di quel contenitore fa due cose: chiede al database se risponde (risponde) e verifica una lista di file,
`/opt/tak/health/takserver-db/critical_file_list.txt`. Se anche un solo file della lista manca, fallisce. Nel
contenitore costruito dal pacchetto 5.8-RELEASE-103 manca
`/usr/share/crypto-policies/back-ends/FUTURE/openssl.config`: la lista lo nomina, l'immagine di base aggiornata
non lo ha più.

Non dipende dalle scelte dello stack: il contenitore del database non usa la cartella montata. Il file dei
servizi ora sostituisce quel controllo con la sola risposta del database (`pg_isready`). Si perde la verifica
dei file del database, che comunque non riusciva nemmeno a partire. Per applicarlo: "Aggiorna l'installazione"
nella pagina del TAK Server; il database viene ricreato, i dati restano nel loro volume.

### L'autorità di certificazione: che cosa c'è e che cosa manca (17/11/2026)

Osservazione di Andrea: l'installazione non gli ha mai chiesto i dati dell'autorità di certificazione né
dell'autorità intermedia. Ha ragione, e per un server vero non va bene.

Che cosa c'è oggi sul server di prova:

- una sola autorità, la radice, di nome `takit-ca`, con dati generici scelti dallo stack senza chiedere:
  paese `IT`, regione `IT`, città `takit`, organizzazione `TAK` (il valore di fabbrica del pacchetto), unità
  `takit`. Vale dieci anni;
- **nessuna autorità intermedia**: i certificati del server, dell'amministratore e quello di prova `user` sono
  firmati direttamente dalla radice e valgono due anni;
- la firma dei certificati dei telefoni all'arruolamento (porta 8446) non è configurata: nel file di esempio
  la voce `certificateSigning` è solo un segnaposto.

Da dove viene: il contenitore ufficiale dei certificati del pacchetto hardened (`generateClusterCerts.sh`)
crea solo la radice e tre certificati, e non chiede nulla. L'intermedia è un passo in più della guida di TAK
Server (`makeCert.sh ca <nome>`), quello che fa infra-TAK sul server di oggi (intermedia `INTERMEDIATECA`,
organizzazione `TAKIT`).

Un fatto da non ripetere: lo script ufficiale dà all'intermedia due anni di vita, come a un certificato
qualsiasi. È coerente con quello che si vede sul server di oggi, dove l'intermedia scade il 14/09/2028, prima
di certificati che ha firmato.

Fatto lo stesso giorno, su indicazione di Andrea ("i dati di radice e intermedia devono essere chiesti durante
l'installazione; segui la guida di TAK con attenzione"):

1. "Installa TAK Server" chiede prima i sette dati: organizzazione, unità, città, regione, paese, nome della
   radice, nome dell'intermedia;
2. autorità e certificati si creano con i comandi della guida ufficiale (Appendici B e C), nel contenitore
   ufficiale dei certificati, con gli script del pacchetto: `makeRootCa.sh`, `makeCert.sh ca`, `makeCert.sh
   server takserver`, `makeCert.sh client admin`;
3. `CoreConfig.xml` riceve il deposito dell'intermedia e la voce `certificateSigning`;
4. per il server di prova, già installato con i dati generici: nella pagina del TAK Server si scrivono i dati
   ("Scrivi i dati") e poi, tra le azioni delicate, "Rifai autorità e certificati". I certificati di prima
   vengono messi da parte in `<dati>/nucleo-tak/certificati-di-prima/`.

Come è stato provato, senza il server: gli script ufficiali della versione pubblica 5.7 sono stati eseguiti
davvero, con Java e openssl veri, attraverso i file del modulo. La catena radice, intermedia, server e
amministratore si verifica; la configurazione ottenuta è stata confrontata con lo schema ufficiale (gli unici
due difetti che segnala stanno già nel file di esempio). **Non provato**: gli script del pacchetto 5.8 sul
server, e un TAK Server vero che parte con questa configurazione.

Deciso da Andrea il 17/11: l'intermedia dura 2 anni, come da script ufficiale. Resta aperto l'arruolamento vero
di un telefono.

Da decidere più avanti, per il passaggio del server vero: portare nello stack l'autorità di oggi (i telefoni
restano collegati) oppure farne una nuova (tutti rifanno l'arruolamento).

### La console dietro al login (17/11/2026, da provare)

L'ingresso pubblicava già `admin.lab.takit.org` chiedendo al login, ma ad Authentik nessuno aveva detto che
quella pagina esiste. Ora il motore scrive il file che glielo dice (vedi `docs/console.md`, "Il login davanti
alle pagine"), e il file dei servizi di Authentik monta la cartella dove sta.

Sul server: `git pull`, riavvio della console, poi "Aggiorna l'installazione" nella pagina del Login (i
contenitori di Authentik vengono ricreati con la cartella montata). Dopo due o tre minuti
`https://admin.lab.takit.org` deve chiedere il login e poi mostrare la console, "Collegato come akadmin".

Se non va, le righe che servono: `docker logs takit-identita-worker-1 2>&1 | grep -i blueprint | tail -20`.

Il secondo accesso non va chiuso finché l'ingresso dal login non ha retto almeno un riavvio del server.

Esito (17/11/2026): riuscito, vedi il diario. Come si sa che si è passati davvero dal login anche senza vedere
la sua pagina: la console mostra un nome solo se glielo dà l'ingresso, e l'ingresso glielo dà solo dopo il sì
di Authentik; senza, la console risponde "serve il login".

### L'arruolamento di un telefono (17/11/2026, da provare)

Che cosa è cambiato, seguendo la guida ufficiale (Appendice E, "Proper Use of Trusted CAs"):

1. la scheda del TAK Server chiede all'ingresso un certificato pubblico per `takserver.<dominio>`; il motore
   aggiunge quel nome al file dell'ingresso, che lo ottiene da Let's Encrypt e lo rinnova;
2. dopo l'accensione il modulo converte quel certificato nel deposito `certs/files/letsencrypt-server-cert.jks`
   e lo scrive sul connettore 8446, esattamente come nella guida. Nella voce `<tls>` e tra le autorità di cui
   il server si fida non entra;
3. il certificato del server si crea con il nome vero (`./makeCert.sh server takserver.<dominio>`);
4. un pulsante "Crea o cambia un utente per l'arruolamento" lancia `UserManager.jar usermod -p`.

Sul server di prova, in ordine: `git pull`, riavvio della console; nella pagina del TAK Server "Aggiorna
l'installazione" (arriva il certificato pubblico, il server riparte una volta); poi, tra le azioni delicate,
"Rifai autorità e certificati" (il certificato del server prende il nome vero); poi un certificato nuovo per
l'amministratore, un utente di prova, e l'arruolamento da un telefono con indirizzo `takserver.lab.takit.org`,
nome utente e password.

Come è stato provato, senza il server: script ufficiali 5.7, openssl e keytool veri; un certificato finto al
posto di quello di Let's Encrypt, nella stessa cartella e con gli stessi nomi che usa Caddy. Il deposito
ottenuto è un JKS con la catena intera; la configurazione supera lo stesso confronto con lo schema di prima.

**Non provato**, e si vede solo in laboratorio:

- che Caddy ottenga il certificato per un nome che non manda a nessuna porta (non c'è motivo che non lo faccia);
- che il TAK Server 5.8 parta con quel deposito sul connettore 8446. Il certificato di Caddy ha una chiave a
  curve ellittiche; se il server non la accettasse, il rimedio è chiedere a Caddy una chiave RSA per quel nome;
- che ATAK e iTAK si arruolino davvero, e che poi restino collegati sulla 8089.

Se l'arruolamento non va, le righe che servono:
`echo | openssl s_client -connect takserver.lab.takit.org:8446 2>/dev/null | openssl x509 -noout -issuer -subject -enddate`
(deve rispondere Let's Encrypt, con il nome del server) e
`docker logs --tail 60 takit-nucleo-tak-server-1 2>&1 | grep -i -E "8446|keystore|letsencrypt"`.

### Il rinnovo del certificato pubblico (17/11/2026, da provare)

Andrea ha scelto il riavvio automatico di notte. Com'è fatto:

- il TAK Server ha un pulsante in più, "Aggiorna il certificato pubblico dell'arruolamento": prende
  dall'ingresso il certificato più recente e, solo se è cambiato, rifà il deposito e riavvia il TAK Server;
- lo stesso pulsante lo preme lo stack ogni notte alle 4:30 (`takit-notte.timer`). Se non c'è niente di nuovo
  non lascia traccia; se il certificato sta per scadere e l'ingresso non l'ha rinnovato, lo scrive come errore;
- "Aggiorna l'installazione" non serve più per questo.

Sul server: `sudo bash /opt/takit-stack/aggiorna.sh` (comando nuovo, che installa anche il servizio del giro
di notte), poi nella pagina del TAK Server premere una volta il pulsante: deve rispondere che il certificato è
già il più recente. Con `systemctl list-timers takit-notte.timer` si vede la prossima partenza.

Non provato: il servizio di sistema vero e il primo rinnovo vero. Se il certificato del 17/11/2026 è di quelli
da 90 giorni, l'ingresso lo rinnoverà verso metà gennaio 2027: è allora che si vede se di notte tutto gira.

### Utenti e gruppi dal login (17/11/2026, da provare)

Che cosa è cambiato:

- il login ha un contenitore in più, `identita-ldap`: l'elenco di utenti e gruppi (LDAP) di Authentik. Il
  file `takit-elenco.yaml`, che Authentik applica da solo, crea il fornitore `takit-elenco` (radice
  `dc=takldap`), la sua applicazione, l'utente di servizio `adm_ldapservice`, l'avamposto e la sua chiave;
- il login ha un pulsante, "Controlla l'elenco di utenti e gruppi": fa all'elenco le domande del TAK Server,
  con il suo utente, e dice quanti utenti e quali canali trova;
- il TAK Server, se il login è installato, scrive nella sua configurazione le voci `<auth>` e `<ldap>` come
  le documenta TAK Portal (vedi sotto), riparte una volta e controlla di raggiungere l'elenco.

Sul server, in ordine: `bash /opt/takit-stack/aggiorna.sh`; nella pagina del login "Aggiorna l'installazione"
(Authentik riparte: la console aperta dal login resta senza risposta per qualche minuto, meglio farlo dal
secondo accesso); poi nella pagina del TAK Server "Aggiorna l'installazione"; poi nella pagina del login
"Controlla l'elenco di utenti e gruppi". Senza utenti e senza canali la risposta giusta è: l'elenco risponde,
nessun canale. Utenti e canali arrivano con il portale.

### TAK Portal, studiato prima di aggiornare il server (17/11/2026)

Andrea ha fermato l'aggiornamento: utenti e gruppi li gestisce TAK Portal, quindi prima va capito che cosa
si aspetta. Letto il suo repository (`ValleyTacticalSolutions/TAK-Portal`, versione 2.0.36 del 15/11/2026,
licenza AGPL-3.0 verificata sul file LICENSE: si usa così com'è, senza copiarne il codice). I fatti:

- **Che cos'è.** Un programma (pagina web, lavoratore, database Postgres) che crea e gestisce *tutti* gli
  utenti e i gruppi dentro Authentik: agenzie, modelli di gruppi, richieste di accesso, QR di arruolamento.
  Tiene nel suo database una copia di utenti e gruppi di Authentik e la tiene allineata.
- **Con Authentik** parla con una chiave di amministratore: crea utenti, gruppi, password e le chiavi
  personali che finiscono nei QR. Sugli utenti scrive gli attributi che poi legge ICARO (`agency`,
  `radio_callsign`, `role`, `current_template`...). I gruppi che crea iniziano con `tak_`.
- **Con il TAK Server** parla con un certificato di amministratore (porta 8443): elenco e revoca dei
  certificati, canali accesi e spenti per chi è collegato, missioni. Il nome scritto nei QR è quello
  dell'indirizzo del TAK Server che gli si dà: deve essere il nome pubblico, `takserver.<dominio>`.
- **Come vuole la configurazione del TAK Server** lo documenta in `docs/authentik-tak-server.md`. Coincideva
  già con la nostra per indirizzo, nome dell'utente, intervallo, filtro dei gruppi e posizione di utenti e
  gruppi. Mancavano: cinque valori sulla voce `<auth>` (gruppi letti dall'elenco per chi entra con il
  certificato, memoria dei gruppi con i canali accesi in partenza, niente gruppo di tutti per chi non ha
  gruppi, controllo dei certificati revocati) e due sulla voce `<ldap>` (`dnAttributeName`, `nameAttr`). Sono
  le voci lasciate in sospeso "da copiare dal server di oggi": ora sono scritte, e la configurazione è
  validata contro lo schema di CoreConfig del TAK Server 5.7 pubblico. Nel sorgente pubblico 5.7 la pagina
  che dà i canali di un utente collegato legge proprio la memoria dei gruppi; il comando con cui TAK Portal
  li cambia (`activeForce`) lì non c'è: è del 5.8, che non è pubblico, e si vedrà funzionare solo sul server.
- **L'utente di servizio** nella sua documentazione si chiama `adm_ldapservice`. Il nostro si chiamava
  `takit-elenco`: rinominato, e marcato con l'attributo (`tak_portal_hidden`) con cui TAK Portal riconosce un
  utente di sistema e non lo mostra tra le persone.
- **Chi entra nel portale** lo decide un gruppo di Authentik scritto nelle sue impostazioni; senza login
  attivo, per TAK Portal chiunque arrivi è amministratore. Le pagine dietro al login per tutti gli utenti il
  motore le sapeva già fare; mancavano i percorsi aperti a chi non è entrato (arrivati con il formato 5).
- **Il pulsante "Crea o cambia un utente" del login è stato tolto** prima di arrivare su un server: creava
  utenti senza agenzia e senza gli attributi di TAK Portal, cioè utenti che TAK Portal avrebbe mostrato a
  metà e ICARO ricevuto incompleti. Era nato perché Andrea non sa usare le pagine di Authentik e aveva
  proposto di lasciare a Claude la password del secondo accesso (no: le password non passano dalla
  conversazione). La risposta giusta a quel bisogno è il portale.

### Il portale: TAK Portal 2.0.36 (18/11/2026, da provare)

Andrea: "procedi con TAK Portal, con un controllo automatico degli aggiornamenti che saranno installati solo
dopo autorizzazione". Il modulo `portale` c'è. Com'è fatto:

- **Il codice.** TAK Portal non pubblica un'immagine pronta. `servizi/prepara.sh` scarica dal progetto
  ufficiale la versione scritta nella scheda (2.0.36), controlla che sotto quel numero ci sia proprio il
  codice provato con lo stack (il nome di una versione, su GitHub, si può spostare; il codice no) e
  costruisce l'immagine con il file di costruzione del progetto. Niente viene modificato.
- **I servizi.** Database (Postgres 18), pagina web e lavoratore, come nel file ufficiale. La pagina è aperta
  solo sul server (porta 19330): ci arriva l'ingresso, che la mette dietro al login su
  `takportal.<dominio>`. Il database non apre porte e ha una password sua.
- **Chi entra.** Tutti quelli che sono entrati dal login arrivano al portale; lo amministra chi sta nel
  gruppo `authentik Admins`. Restano aperti a chi non è entrato solo i percorsi che TAK Portal documenta
  (richiesta di accesso, ricerca del proprio nome utente, condivisione della posizione di un disperso,
  immagini). Il portale non può essere acceso "senza login": le impostazioni vengono rimesse a posto a ogni
  aggiornamento dell'installazione, e un gruppo di amministratori vuoto (che per TAK Portal vuol dire
  "tutti") non viene mai lasciato.
- **Il collegamento con il login.** Authentik applica un secondo file dello stack (`takit-gestione.yaml`):
  crea l'utente di servizio `adm_takit-gestione`, amministratore, e la sua chiave (segreto
  `IDENTITA_TOKEN_GESTIONE`). È la chiave con cui TAK Portal crea utenti, gruppi, password e i codici dei QR.
- **Il collegamento con il TAK Server.** Il TAK Server prepara un certificato di amministratore tutto per i
  moduli, `takit-servizi` (stesso script ufficiale e stesso comando di registrazione di quello
  dell'amministratore), e ne lascia una copia con una password sua. Dentro lo stack il TAK Server risponde
  anche al suo nome pubblico, `takserver.<dominio>`: il portale lo chiama con lo stesso nome che scrive nei QR.
- **Le prove dal vivo.** Dopo l'accensione, e con il pulsante "Controlla i collegamenti del portale", un
  piccolo programma dello stack gira dentro il contenitore del portale e fa le sue due strade: il login con
  la chiave, il TAK Server con il certificato. Dice in parole che cosa non va e dove premere.
- **Gli aggiornamenti.** Ogni giorno lo stack guarda se TAK Portal ha pubblicato una versione nuova e, se
  c'è, lo mostra nella console (e manda un'email, quando la posta sarà impostata). Non installa nulla. La
  versione nuova si installa solo premendo "Aggiorna alla versione nuova" nella pagina del portale. In quel
  momento: scarica e costruisce la versione nuova; se il suo file dei servizi è diverso da quello che lo
  stack conosce **si ferma e non cambia nulla** (vuol dire che TAK Portal si accende in un altro modo, e
  prima va aggiornato lo stack); mette da parte database e impostazioni della versione di prima
  (`<dati>/portale/prima-di-aggiornare/`, le ultime cinque); solo allora accende la nuova e rifà le prove.

Sul server, in ordine (ogni passo dipende dal precedente):

1. `bash /opt/takit-stack/aggiorna.sh`
2. dal secondo accesso, pagina del Login: "Aggiorna l'installazione" (Authentik riparte e applica i due file);
3. pagina del TAK Server: "Aggiorna l'installazione" (riparte una volta; prepara il certificato dei moduli);
4. pagina del Login: "Controlla l'elenco di utenti e gruppi";
5. pagina del Portale: "Installa" (una decina di minuti: scarica e costruisce);
6. `https://takportal.lab.takit.org`: si entra con l'amministratore del login.

Come è stato provato senza il server:

- lo scarico vero da GitHub della versione 2.0.36: il codice è `393fc48e44bb`, e file dei servizi, file di
  costruzione e impostazioni di partenza sono identici a quelli studiati;
- il certificato dei moduli creato davvero con gli script ufficiali del TAK Server (5.7 pubblico): firmato
  dall'intermedia, valido come certificato di un programma, la catena torna;
- la copia del certificato aperta **con il programma stesso di TAK Portal** (`services/p12Pem.js`, con la
  sua libreria alla versione che usa): si apre. Si apre anche con Node 22, che è quello dell'immagine;
- il programma delle prove, contro un TAK Server finto che come quello vero vuole un certificato firmato
  dalla sua autorità, e un login finto: i casi buoni e quelli cattivi (certificato di un'altra autorità,
  server non riconosciuto, password sbagliata, chiave rifiutata, chiave non di amministratore);
- il file per Authentik contro lo schema dei "blueprint" di Authentik 2026.8.3;
- il progetto intero letto da Docker Compose, con i servizi del portale e il nome pubblico del TAK Server.

Non provato, e si vedrà solo sul server: la costruzione dell'immagine (serve la rete: una decina di minuti
e qualche gigabyte), TAK Portal acceso, Authentik che applica il file della chiave, l'ingresso con i
percorsi aperti, che il TAK Server 5.8 risponda al certificato dei moduli quando utenti e gruppi vengono
dal login, e che GitHub dica allo stack qual è l'ultimo rilascio di TAK Portal (si vede con "Controlla gli
aggiornamenti" nella pagina della console). Se qualcosa non va, i registri sono in
`/var/lib/takit-stack/dati/portale/costruzione/` (scarico e costruzione) e in "Mostra il registro".

**Il primo avvio (18/11/2026).** Sul server tutto è andato fino all'ultima prova: dal contenitore del
portale, la domanda al TAK Server non ha avuto risposta in 10 secondi. Che cosa si sa: il nome del TAK
Server dentro lo stack porta al suo contenitore (Docker lo risolve anche con i punti nel nome); un
certificato rifiutato o una porta chiusa darebbero un errore subito, non un'attesa. Che cosa non si sa: se
il TAK Server, alla prima domanda con un certificato dopo un riavvio, ci mette semplicemente più di 10
secondi (è un programma che a freddo è lento, e quella era la prima), o se resta fermo su qualcosa (per
esempio sull'elenco del login, che interroga a ogni ingresso con certificato e senza un tempo massimo).
Per distinguerlo, senza terminale:

- la prova del portale ora dice dove si ferma (il nome, la porta, il collegamento cifrato, la risposta), a
  quale indirizzo ha chiamato e quanto ha aspettato; aspetta la prima risposta fino a 90 secondi;
- il TAK Server, in "Aggiorna l'installazione", fa lui stesso la prima domanda con il certificato dei
  moduli (`servizi/prova-servizi.py`, da questo server, fino a 120 secondi) e dice in quanti secondi ha
  avuto risposta. Così la prima risposta lenta la aspetta lui, e non il primo modulo che si collega.

**Dopo le due prove (18/11/2026, ore 9:20).** Il guasto non è nel certificato né nel TAK Server in sé: la
stessa domanda, con lo stesso certificato, ha risposta immediata se parte dal server e nessuna se parte dal
contenitore del portale. Restano da distinguere: qualcosa nel modo in cui il portale fa la domanda (il nome
presentato, il collegamento tenuto aperto), qualcosa che dipende da dove arriva la domanda, o il login in
difficoltà (era a 503) che tiene ferme le domande del TAK Server al suo elenco. Per vederlo serve guardare
dentro: la console ha un pulsante nuovo, **"Prepara un rapporto per l'assistenza"** (pagina della Console),
che raccoglie in un file memoria, stato e riavvii dei contenitori, la salute del login, la stessa domanda al
TAK Server fatta in più modi dal server e dal portale, i fili del TAK Server presi mentre il portale
aspetta, e le ultime righe dei registri. Password e chiavi vengono tolte.

### Il sovraccarico del login (18/11/2026): la causa e la correzione

**Che cosa diceva il rapporto.** Carico del server tra 11 e 14 (quattro processori); il database del login al
240% di processore e il login al 114%; nessun contenitore riavviato o fermato per memoria. Nel registro di
Authentik, a ripetizione: `FATAL: sorry, too many clients already` sul flusso di accesso. Nel registro
dell'elenco, senza pause: "Bind request" dell'utente di servizio dal TAK Server (`172.18.0.4`), ognuna da 15
a 17 secondi o fallita con errore 500. Nella fotografia del TAK Server: 15 fili fermi nello stesso punto,
`LdapClient.ldapBind`, chiamato da `X509Authenticator.auth`. Nel registro del portale: l'elenco dei
certificati chiesto al TAK Server e mai arrivato entro 60 secondi, a ripetizione. Le sette varianti della
stessa domanda al TAK Server davano tempi a caso, da un decimo di secondo a più di 25: non dipendeva da come
la domanda era fatta.

**La causa.** Il TAK Server, a ogni domanda che riceve con un certificato, apre un collegamento nuovo con
l'elenco e si presenta con l'utente di servizio: non tiene nulla in memoria e non ha un tempo massimo (lo si
legge nel suo sorgente, 5.7). Lo stack aveva configurato l'elenco nel modo "direct" di Authentik, in cui ogni
presentazione è un accesso completo dentro Authentik (più chiamate, più scritture nel database). Il portale
fa domande al TAK Server in continuazione: appena acceso, Authentik ha esaurito i collegamenti al suo
database, le presentazioni sono passate da millesimi a 15 secondi, i fili del TAK Server si sono fermati ad
aspettarle, il portale ha riprovato. Per questo dal server, a portale spento, il TAK Server rispondeva in 0
secondi, e a portale acceso no. **Errore dello stack** (di chi lo scrive): il modo "direct" era stato scelto
il 17/11 senza sapere quanto spesso il TAK Server interroga l'elenco.

**La correzione**, nel file che Authentik applica (`moduli/identita/servizi/elenco/takit-elenco.yaml`):

- l'elenco risponde **dalla memoria** ("cached"), sia per i controlli di nome e password sia per le
  ricerche. Le ricerche le rifà da zero ogni minuto: è il tempo massimo dopo cui un utente o un gruppo
  cambiati dal portale arrivano al TAK Server;
- l'elenco ha un **flusso suo** (`takit-elenco-accesso`: nome, password, ingresso), che possono usare solo
  gli avamposti di Authentik e non un browser. Così quello che un giorno si aggiunge al flusso delle pagine
  (un secondo fattore) non rompe l'elenco, e l'elenco non diventa un modo di entrare nelle pagine senza;
- l'esito di un controllo di nome e password resta in memoria **finché l'elenco non riparte**. Una scadenza
  breve era la prima idea ed è stata scartata leggendo il programma dell'avamposto (Authentik 2026.8.3,
  `internal/outpost/ldap/bind/memory/memory.go` e `bind/direct/bind.go`): quando l'esito scade e il controllo
  rifatto fallisce per un guasto momentaneo di Authentik, il rifiuto viene messo in memoria con la durata
  calcolata dall'ingresso di prima, già scaduto; una durata negativa, per quella memoria (ttlcache 3.4.1),
  vuol dire "senza scadenza". Con una scadenza di 5 minuti, ogni riavvio di Authentik avrebbe avuto buone
  probabilità di lasciare l'utente di servizio rifiutato fino a una ripartenza dell'elenco.

E attorno:

- "Aggiorna l'installazione" del login, dopo aver aspettato che Authentik applichi il file, **fa ripartire
  l'elenco** e gli fa la prima domanda con l'utente di servizio. Se la rifiuta lo fa ripartire ancora (un
  rifiuto resta in memoria: aspettare non serve); se resta rifiutato, è un errore e lo dice;
- "Controlla l'elenco di utenti e gruppi" dice in che modo lavora l'elenco e quanto ci mette a rispondere.
  Nel modo lento è un errore, e mostra in che stato Authentik tiene i file dello stack;
- il portale **non si accende** se l'elenco è nel modo lento.

**Da ricordare.** Se "Controlla l'elenco" dice che l'elenco non accetta l'utente di servizio, il rimedio è
"Aggiorna l'installazione" nella pagina del login. Una password cambiata o una chiave di arruolamento
scaduta, per l'elenco, restano buone finché l'elenco non riparte (vedi `decisioni.md`).

**Provato sul server la sera del 18/11** (vedi il diario): Authentik applica il file nuovo e il flusso
riservato agli avamposti riconosce l'avamposto dello stack.

**Visto nel rapporto della sera, senza conseguenze.**

- Nel registro di Authentik, ogni cinque minuti, un avviso `Flow not applicable to current user` per il
  flusso `takit-elenco-accesso`. È la chiamata con cui l'avamposto "scalda" il flusso
  (`TimerFlowCacheExpiry`): a differenza dei controlli veri non porta l'indirizzo di chi chiede, Authentik
  non la riconosce come di un avamposto e il flusso la rifiuta. I controlli veri passano. Il rapporto ora
  toglie questi avvisi e dice quanti erano.
- Authentik avvisa che la sua chiave segreta ha meno di 50 caratteri (`security.W009`). È di 48 caratteri
  casuali, come tutti i segreti creati dallo stack (288 bit): l'avviso guarda la lunghezza, la chiave è
  robusta. Non si cambia su un server in uso.
- Il TAK Server avvisa `TLS enabled, but no certificate revocation lists`: non ha un elenco di certificati
  revocati da file. Da guardare insieme alla gestione dei certificati dalla console.
- Nel registro del portale, righe `ECONNREFUSED` verso il TAK Server: sono del minuto in cui il TAK Server
  ripartiva per "Aggiorna l'installazione". Dopo non ce ne sono più.

**Il pulsante "Aggiorna lo stack", provato il 18/11 alle 19:50.** Andrea ha visto il cerchio girare per
sette minuti e ha scritto. Dal registro di sistema (un comando solo, incollato in chat): partenza alle
19:49:57, due riletture dei servizi alle 19:49:59, console fermata e riaccesa alle 19:50:00, lavoro finito
alle 19:50:01 con esito buono; poi più nessuna richiesta di stato fino alle 20:05:19, il momento dell'F5. Il
server era a posto dal quarto secondo. Tre correzioni, tutte nella `2.0.0-alfa.6`:

- la pagina che riceve "serve il login" torna alla porta (`/?errore=3`), e la porta del secondo accesso
  spiega che la console è ripartita; dopo la password la pagina ritrova l'operazione che aspettava (la
  ricorda la scheda del browser) e ne mostra il risultato;
- se la console non risponde da più di otto secondi, al posto del cerchio c'è un cartello che lo dice, con il
  motivo e "Ricarica la pagina"; una domanda senza risposta viene lasciata dopo 20 secondi;
- il pulsante mostra le righe di `aggiorna.sh` mentre escono (prima uscivano tutte alla fine: dalla pagina
  non si capiva a che punto fosse) e dice a git di non aspettare un nome e una password che da un pulsante
  nessuno può scrivere.

Provato con un browser vero contro la console vera, nei due modi: console spenta per dieci secondi entrando
dal login, console riavviata entrando dal secondo accesso. **Non provato sul server**: lo si vede al prossimo
"Aggiorna lo stack". La pagina aperta in quel momento è ancora quella vecchia: dal secondo accesso, per
quella volta, serve ancora un F5.

Il comando usato per guardare, quando la console sembra ferma e il rapporto non si può chiedere (legge
soltanto; l'ultimo pezzo nasconde una chiave di GitHub che comparisse nella riga di un processo di git):

```
( echo "== versione"; git -C /opt/takit-stack rev-parse --short HEAD; echo "== servizi"; systemctl is-active takit-console.service takit-console-lavori.service takit-console-lavori.path; echo "== in attesa"; systemctl list-jobs --no-pager; echo "== chi lavora"; systemctl status takit-console-lavori.service --no-pager -l | head -25; echo "== coda"; ls -l /var/lib/takit-stack/console/servizio/lavori; cat /var/lib/takit-stack/console/pubblico/in-corso.json; echo; echo "== registro"; journalctl --since "-90min" --no-pager | grep -E "takit-console|console takit|Reload" | tail -40 ) 2>&1 | sed -E 's#://[^/@[:space:]]+@#://***@#g'
```

Non scelto: far sopravvivere il login del secondo accesso a una ripartenza della console (un biscotto
firmato al posto dell'elenco in memoria). Tocca il codice che decide chi entra, per un accesso che è fatto
per essere chiuso.

**I gruppi fatti da TAK Portal e la prova dell'elenco (18/11, 20:25).** TAK Portal scrive su ogni suo gruppo
un'etichetta `CN` con il nome senza `tak_` (`routes/groups.routes.js`: `attributes.CN = nameWithoutTak`).
L'avamposto LDAP di Authentik mostra le etichette di un gruppo come voci e, se una si chiama come una delle
sue senza badare alle maiuscole, **non mette la sua** (`internal/outpost/ldap/utils/utils.go`,
`MustHaveAttribute`, con `strings.EqualFold`). Quindi nell'elenco il gruppo `tak_PROVA Squadra` ha indirizzo
`cn=tak_PROVA Squadra,ou=groups,dc=takldap` e voce `CN: PROVA Squadra`. La prova dello stack
(`moduli/identita/servizi/elenco/prova.py`) leggeva la voce `cn` e cercava quelle che iniziano con `tak_`:
non ne trovava. Il TAK Server non ha questo problema: riconosce i canali dagli indirizzi dei gruppi
dell'utente (`LdapAuthenticator.applyGroupPrefixFilter` sul `memberOf`, senza badare alle maiuscole, poi
`groupNameExtractorRegex`), ed è per questo che TAK Portal può scrivere quell'etichetta. Ora la prova legge
l'indirizzo, dice il nome del canale come lo vedrà il TAK Server e quanti utenti ha il gruppo: "Gruppi che il
TAK Server userà come canali: PROVA Squadra (1 utente)". **Confermato sul server alle 23:10**: la prova
corretta trova i due gruppi dell'agenzia di prova, e l'utente dentro quello giusto.

**Lo stato sbagliato dopo un aggiornamento (19/11, 00:20).** Le correzioni della `2.0.0-alfa.9`:

- chi esegue i pulsanti, finito un lavoro, guarda se la versione dello stack sul disco è cambiata rispetto a
  quando è partito. Se sì non rifà lo stato: lascia una richiesta di stato in coda e si rilancia al posto di sé
  stesso (`os.execv`), così le schede nuove le legge il codice nuovo. Il lavoro resta segnato "in corso" finché
  lo stato nuovo non c'è. Se rilanciarsi non riesce, va avanti come prima;
- "Aggiorna lo stack" dice di premere "Aggiorna l'installazione" solo per i moduli installati di cui è
  cambiata la cartella `servizi`. Prima lo diceva per qualunque file cambiato in un modulo: tre volte su tre,
  il 18/11, non serviva. Il programma della prova dell'arruolamento, che usa solo il suo pulsante, è passato da
  `servizi/` ad `azioni/`.

Vale dall'aggiornamento successivo a quello che porta la `alfa.9`: durante quello, chi lavora è ancora il
programma di prima. Le schede non cambiano formato tra la `dab79c5` e la `alfa.9`, quindi non si ripete.
**Chiarito con Andrea il 19/11 alle 10:13**: ha visto spie grigie e scritte attenuate, senza messaggi. È questo
guasto, visto dalla pagina di un modulo (riga del diario qui sopra).

**La console divisa in famiglie (19/11 mattina, console `2.0.0-alfa.10`).** Richiesta di Andrea: la sezione
"Console takit" diventa "Sistema"; i moduli si dividono in necessari e aggiuntivi, questi ultimi installati su
richiesta e disinstallabili. Fatto: il modulo `console` è diventato `sistema`; il profilo `centrale` dice quali
moduli sono aggiuntivi (rete radio, ICARO, flussi, mappa nel browser); menu e Riepilogo sono divisi in
Sistema, Moduli, Moduli aggiuntivi; c'è la pagina "Aggiungi o togli"; c'è "Disinstalla" per gli aggiuntivi.
Che cosa cambia sul server del laboratorio con questo aggiornamento: la pagina, e basta. I quattro moduli
aggiuntivi non sono ancora scritti, quindi "Disinstalla" oggi non compare da nessuna parte e non si può
provare sul server; è provato nella sessione con un Docker finto. Il file per il login resta uguale (la pagina
della console tiene sigla e nome di prima). Controllato prima di pubblicare: le regole delle versioni
`dab79c5` e `760a001`, che possono essere ancora in memoria sul server durante l'aggiornamento, leggono le
schede e i profili di oggi senza errori (la voce nuova del profilo finisce tra le cose da guardare).

**La console più facile, primo passo (19/11 pomeriggio, console `2.0.0-alfa.13`).** Richiesta di Andrea delle
13:37. Che cosa cambia sul server del laboratorio con questo aggiornamento:
- Riepilogo: una riga di verdetto, l'elenco "Da fare" con un pulsante per riga, il server in una striscia;
- se compare una versione nuova (dello stack, del login, del portale) il pulsante "Aggiorna" è nella riga;
- nella pagina di un modulo la scheda mostra indirizzo, versione, dati dell'installazione e famiglia; il resto
  è sotto "Dettagli tecnici";
- `aggiorna.sh` annota in `versioni.json` che il login di questo server è alla 2026.8.3 (il portale ha già
  annotata la 2.0.37, scritta dal pulsante "Aggiorna" di stamattina).

Provato nella sessione con un browser vero, su uno stato come quello del laboratorio con tutte le cose da fare
insieme: ogni pulsante dell'elenco manda alla console la domanda giusta (`aggiorna-stack` su `sistema`;
`sistema-aggiorna` sul modulo, dopo la conferma; `riavvia-server` dopo la conferma della scheda; `attiva` sui
backup; `/api/accesso`), "Annulla" non manda niente, sul telefono le righe vanno a capo senza uscire dallo
schermo. **Da vedere sul server**: tutto, e in particolare che dopo "Aggiorna" premuto dal Riepilogo si arrivi
al risultato nella pagina del modulo.

**Un difetto trovato provando la pagina nuova, mai visto sul server.** Con il giro vero (backup spenti, "Attiva i
backup" premuto dalla riga del Riepilogo, chi lavora che esegue) il pulsante riusciva e il Riepilogo
continuava a dire "I backup automatici sono spenti". Chi esegue i pulsanti legge il file dell'impianto quando
parte; il pulsante lo cambia; lo stato scritto subito dopo veniva ancora dal file di prima, e restava così
fino al giro successivo (due minuti al massimo). Sarebbe successo uguale con "Imposta la posta", che c'è dalla
alfa.8 e sul server non è mai stata premuta. Corretto: dopo ogni pulsante il file dell'impianto viene riletto
(`takit_console.riletto`).

**Backup fuori dal server e chiave dei backup (19/11 sera, console `2.0.0-alfa.18`).** Che cosa cambia sul
laboratorio con questo aggiornamento: nel Riepilogo compaiono due righe, "I backup stanno solo su questo
server" e "La chiave dei backup c'è solo su questo server". Sono vere: sul laboratorio non c'è un archivio.

**Il difetto trovato.** Il programma che parla con l'archivio (`strumenti/archivio_s3.py`, preso dal programma
delle copie di Takit-admin) usava due librerie senza caricarle (`os` e `shutil`). Al primo backup con un
archivio impostato l'invio si sarebbe fermato con un errore di Python, non con un messaggio. Non era mai
successo perché nessun server ha mai avuto un archivio impostato da questo stack. Trovato dalla prova nuova,
che fa parlare il programma vero con un archivio finto; corretto. Cercati nello stesso modo, in tutti i file
Python dello stack, altri nomi usati senza essere definiti: nessuno. **Da guardare anche nel programma delle
copie del server takit in funzione** (Takit-admin): se ha la stessa riga, lì funziona solo perché qualcos'altro
carica quelle librerie, o non funziona affatto. Non toccato: il server in funzione non si tocca.

Provato nella sessione: il programma vero contro un archivio S3 finto in HTTP (invio con ricontrollo, elenco,
scaricamento, cancellazione, i rifiuti di permesso e di chiave sbagliata); la firma delle richieste contro i
tre esempi della documentazione di Amazon S3; la verifica che riscarica la copia fuori e se ne accorge quando è
rovinata; la chiave preparata dal programma vero che esegue i pulsanti; la pagina con un browser vero.
**Mai provato contro Cloudflare R2 vero**: l'HTTPS e la risposta vera di R2 si vedono solo premendo "Imposta
l'archivio fuori dal server" sul laboratorio.

**Guardia più prudente, sicurezza del server, tendina "info" (19/11, console `2.0.0-alfa.16`).** Che cosa cambia
sul laboratorio: nella pagina Sorveglianza compare "Sicurezza del server". **Ci si aspetta un avviso giallo**:
"Nel server si entra ancora con una password" (nel laboratorio si entra come `root` con la password; è nella
lista delle cose da fare prima di un server vero). Arriva anche nel Riepilogo, tra le cose da fare. Non è un
guasto e non si sistema dalla console: si passa alla chiave dal terminale, con chi cura lo stack.
Mai provato su un server: che `sshd -T` e `ss -H -ltn` rispondano come ci si aspetta (se non rispondono il
controllo dice "non si riesce a leggere" e non avvisa); che tra le porte aperte non ce ne siano di non
previste (se ne elenca qualcuna, **va detto quali**: può essere una porta dello stack dimenticata nelle
schede, e allora è la scheda da correggere).

**I controlli del Guard Dog e gli elenchi chiusi (19/11, console `2.0.0-alfa.15`).** Che cosa cambia sul server
del laboratorio con questo aggiornamento, senza premere altro:
- dal giro di sorveglianza successivo la pagina Sorveglianza mostra "Controlli del server" (otto controlli);
- il TAK Server ha il controllo in più: se un suo programma interno è fermo o ha finito la memoria, dopo due
  giri lo stack lo fa ripartire da solo. **È la prima cosa che su questo server può riavviare il TAK Server
  senza che nessuno prema un pulsante**;
- un modulo che non risponde da tre giri viene riavviato; sopra l'80% di disco parte la pulizia;
- ogni notte, in più, il controllo del database del TAK Server.

Provato nella sessione: i controlli con un server finto (ogni soglia, da una parte e dall'altra); il giro vero
con la posta finta (un guaio manda una email sola, la pausa trattiene e alla fine ne manda una); la guardia
(riavvio al terzo giro, tre volte al giorno, mai sotto sforzo; pulizia una volta al giorno); i file del TAK
Server contro un Docker finto; la pagina con un browser vero, telefono e computer. Le sonde vere leggono il
computer della sessione senza rompersi.

**Mai provato, e si vede solo sul server:**
- che `docker top` sul contenitore del TAK Server 5.8 mostri i tre programmi con `spring.profiles.active=...`
  (letto sul sorgente 5.7: `docker_entrypoint.sh`). Se non ne mostra nessuno il controllo non giudica e lo
  dice ("i programmi interni qui non si riescono a leggere"): **va guardato che cosa dice la pagina del TAK
  Server dopo il primo giro**. Farebbe ripartire un TAK Server sano solo se ne mostrasse alcuni e non altri in
  quella forma (al massimo tre volte in un giorno);
- che dentro il contenitore del database `psql -U postgres -d cot` risponda senza password (il controllo di
  ogni notte, altrimenti, dice "non risponde alle domande" e non fa nulla);
- che `journalctl -b -1` dica come si è spento il server (il riconoscimento è provato su righe scritte a mano);
- che `docker builder prune` e `journalctl --vacuum-size` liberino davvero spazio su quel server.

**La console sul telefono (19/11 pomeriggio, console `2.0.0-alfa.14`).** Richiesta di Andrea delle 15:00. Che
cosa cambia sul server del laboratorio con questo aggiornamento: la pagina, e basta.
- sul telefono: barra in alto con il pulsante del menu e una spia generale; il menu in un cassetto al posto
  delle linguette; moduli come righe; pulsanti alti almeno 44 punti;
- su tutti gli schermi: nella pagina di un modulo "Riavvia", "Mostra il registro", "Aggiorna l'installazione"
  e "Cambia i dati scritti all'installazione" sono sotto "Manutenzione" (chiusa; aperta da sola se il modulo
  non risponde), e i dati scritti all'installazione sono sotto "Dettagli tecnici".

Provato nella sessione con un browser vero che fa il telefono (390×844 e 320×568, tocco, tema scuro e
chiaro), su uno stato come quello del laboratorio: il menu si apre, porta alla pagina scelta e si chiude; si
chiude con Esc e toccando fuori; chiuso non si raggiunge con la tastiera; su uno schermo alto 568 punti il
menu scorre; nessuna pagina esce di lato; nessun pulsante sotto i 40 punti (prima lo erano quelli di "Da fare", "Tema chiaro", "Copia" e la voce "Chi
sta usando il server"); "Riavvia" da dentro
"Manutenzione" manda `sistema-riavvia` sul modulo; con il TAK Server che non risponde "Manutenzione" è aperta
e la spia in alto è rossa. Rifatti i giri della alfa.13 sul computer (ogni pulsante di "Da fare"): uguali.
**Non provato**: un telefono vero. Il browser che fa il telefono non ha la tacca, la tastiera a schermo, né
Safari: su iPhone vanno guardati la barra in alto sotto la tacca e i campi di "Imposta la posta" con la
tastiera aperta. Non rifatto nemmeno il giro vero dell'aggiornamento (quello con chi esegue i pulsanti): dalla
alfa.13 cambiano solo la pagina e il numero di versione, e il passaggio di consegne è quello provato dalla
alfa.8 in poi.

**Un difetto trovato provando il menu.** La pagina si ridisegna da sola quando lo stato cambia; con il menu
aperto le voci venivano rifatte e chi lo stava girando con la tastiera si ritrovava fuori dal menu. Corretto:
il posto viene ricordato e ridato. Per come era scritta, sul computer succedeva uguale nella colonna di
sinistra (letto sul codice, non provato).

**Authentik 2026.8.5, letta sul sorgente il 19/11 (codice `4ec0d19b98da`, uscita il 21/10/2026).** Dalla
2026.8.3: correzioni (SAML, SCIM, il passo del consenso, un controllo in `flows/planner.py` per chi rientra da
una sorgente esterna, i valori dei fornitori "proxy" sistemati all'avvio dentro una sola operazione). Nei
"blueprint" cambia solo il titolo dello schema; l'avamposto LDAP e i modelli che lo stack scrive non cambiano.
Da oggi è la versione da cui parte un server nuovo. **Mai accesa su un server con questo stack.** Non è
chiaro perché il controllo di stamattina sul laboratorio non l'abbia proposta insieme a TAK Portal (Andrea ha
parlato solo della notifica del portale): da guardare al prossimo controllo.

**TAK Portal 2.0.37, letta sul sorgente il 19/11 (codice `0b9d5781d430`).** Che cosa cambia dalla 2.0.36:
gruppi e utenti creati mentre gira il riallineamento con Authentik non spariscono più dal portale per mezzo
minuto (`services/directorySync.service.js`); un controllo in più su un caricamento di file; per un flusso di
dati nuovo la scelta già fatta diventa "X.509" al posto di "Anonymous"; due voci del catalogo di CloudTAK;
librerie aggiornate (tra cui `ejs` dalla 3 alla 7). **Il file dei servizi ufficiale è identico** (stessa
impronta di `servizi-conosciuti.txt`): il modo in cui lo stack accende il portale resta valido. Non cambia
niente di quello che lo stack scrive o legge (impostazioni, intestazioni del login, pagina della salute).
Dal 19/11 pomeriggio è la versione da cui parte un server nuovo (`versione.provata` e `versioni-provate.txt`):
Andrea ha chiesto le versioni più recenti, e sul laboratorio gira da stamattina senza segnalazioni. Il
risultato di "Controlla i collegamenti del portale" con la 2.0.37 non è stato ancora visto.

**Posta e backup tra i moduli aggiuntivi (19/11, 11:15 circa, console `2.0.0-alfa.11`).** Richiesta di Andrea
delle 10:57. Che cosa cambia sul server del laboratorio con questo aggiornamento:
- "Posta di servizio" esce dal gruppo Sistema e, non essendo mai stata impostata, sta in "Aggiungi o togli"
  tra quelli che si possono aggiungere. Non è più segnata in rosso; nel Riepilogo compare l'avviso "Gli avvisi
  non arrivano a nessuno". "Imposta la posta" è nella sua pagina, come prima;
- "Copie di sicurezza" si chiama "Backup" e sta tra i moduli aggiuntivi, **in uso**: la copia di ogni notte
  continua (il file dell'impianto ha la voce `copie`, scritta da `installa.sh`). Tra le azioni delicate c'è
  "Disattiva i backup";
- il servizio della copia di ogni notte viene riscritto da `aggiorna.sh` con `--da-solo`.

**L'aggiornamento intero provato prima di pubblicare, con il programma vero che esegue i pulsanti.** Le regole
della `55446b8` (alfa.10) rifiutano il profilo di oggi: contenevano "un pezzo dello stack non può essere
aggiuntivo", scritta un'ora prima e ora cambiata. È il caso per cui la alfa.9 ha il passaggio di consegne, e
qui lo si è visto funzionare per la prima volta fuori dalle prove: repository vero, richiesta "Aggiorna lo
stack" messa in coda, `takit_console.py lavora` della versione di partenza (con un `systemctl` finto).

| Versione di partenza | Che cosa succede |
|---|---|
| `55446b8` (alfa.10) | Aggiornamento riuscito; chi lavora si rilancia; lo stato lo scrive la alfa.11, senza errori, con le famiglie giuste (backup in uso, posta no) |
| `85c9951` (alfa.9) | Uguale |
| `dab79c5` (alfa.8) | Aggiornamento riuscito; non c'è il passaggio di consegne, quindi il primo stato lo scrive ancora la alfa.8: senza errori, ma senza famiglie. Per due minuti al massimo la pagina mostra tutti i moduli in un gruppo solo e la posta "da guardare"; poi lo stato lo rifà la alfa.11 |

In tutti e tre i casi il servizio della copia di ogni notte risulta riscritto con `--da-solo`.

**L'aggiornamento che cambia nome al modulo da cui parte, provato prima di pubblicarlo.** La console lancia
"Aggiorna lo stack" dalla cartella `moduli/console`, e questa versione la toglie mentre il pulsante lavora.
Provato nella sessione con il repository vero, dalla `dab79c5` e dalla `760a001`, lanciando il file di allora
da quella cartella (con un `systemctl` finto): l'aggiornamento riesce in tutti e due i casi, e lo stato rifatto
subito dopo ha le tre famiglie e nessun errore. Nei "Dettagli" del risultato restano tre righe del tipo
`getcwd: cannot access parent directories`: sono i comandi che si accorgono che la cartella di partenza non
c'è più, e non cambiano niente. Dalla versione di oggi `aggiorna.sh` e `aggiorna-stack.sh` si mettono da soli
in una cartella che resta, quindi a un prossimo cambio di nome quelle righe non ci saranno.

**Ancora da vedere sul server**: i nomi dei moduli in "Chi sta usando il server"; la guardia che gira dopo il
giro di sorveglianza; come si è comportata la pagina durante il secondo "Aggiorna lo stack" (Andrea ha scritto
solo che l'aggiornamento è fatto). **L'anello che manca alla catena** è l'ultimo: il TAK Server che accetta
nome e password di `prova1lab` e gli dà il canale `PROVA Squadra`. Dal `2.0.0-alfa.7` si vede con il
pulsante "Prova l'arruolamento di un utente", senza telefono.

**Che cosa ci si aspetta dal pulsante sul server di prova**, con `prova1lab` e la sua password: "accetta nome
e password", "gli firma il certificato: lo firma takit-lab-intermedia", "Canali che gli dà: PROVA Squadra",
"non resta nulla". **Che cosa non è provato e può andare diversamente sul TAK Server 5.8 vero** (le domande
sono lette sul sorgente pubblico del 5.7):

- che la domanda sui canali (`/Marti/api/groups/all?useCache=true`) risponda a un utente normale appena
  arruolato come risponde nel 5.7;
- che l'elenco dei certificati di un utente (`/Marti/api/certadmin/cert?username=`) e la cancellazione
  (`/Marti/api/certadmin/cert/delete/<id>`) siano rimasti quelli: se no, il risultato dice che il certificato
  di prova è rimasto e come riconoscerlo;
- che il certificato dei moduli basti per toglierlo (serve il ruolo di amministratore: `certmod -A` lo dà).

Se uno di questi passi risponde diverso, il risultato dice quale e con che numero: è già un'informazione. Dal prossimo rapporto i risultati dei pulsanti si leggono nella
sezione "le ultime operazioni della console".

**Visto nel rapporto, da guardare dopo.** All'avvio il TAK Server scrive un avviso: non trova
`/opt/tak/certs/files/takserver.jks` per "il contesto SSL predefinito". Qualche impostazione punta ancora al
nome di fabbrica del certificato. Non c'entra con questo guasto. Sul server ci sono anche due contenitori
vecchi e spenti, senza nome dello stack (`kind_mirzakhani`, `objective_beaver`): innocui.

**La rete radio in laboratorio (dal 19/11 sera, da fare).** Il gateway di casa resta collegato al server takit:
la prova in laboratorio è della pagina e del server, non di un gateway vero. Passi:

1. Aggiornare lo stack (Sistema, "Aggiorna lo stack all'ultima versione"): versione `2.0.0-alfa.21` o successiva.
2. Catalogo dei moduli (fino alla alfa.27 "Aggiungi o togli"), "Rete radio (mesh2tak)", "Installa". Atteso nelle righe: mesh2tak 1.22.0 scaricato ("è quello
   provato con lo stack"), "catalogo delle icone di ATAK scaricato e controllato", "un indirizzo anche per ogni
   gateway", "Caddy: lo gestisce lo stack takit", "Authentik: lo gestisce lo stack takit", servizio della pagina
   attivo, e l'email di prova degli avvisi (o, se la posta non è impostata, l'avviso che non partirà).
3. Aprire `https://meshtastic.lab.takit.org`: deve chiedere il login dello stack e poi mostrare la pagina della rete,
   vuota (nessun gateway). Da una finestra anonima, `https://meshtastic.lab.takit.org/icona.svg` si apre senza login.
4. Sulla pagina, Gestione, "Avvisi per email", "Manda un'email di prova": deve arrivare.
5. Rete radio nella console: "Mostra i gateway e i loro tunnel" (nessuno), "Mostra il registro".
6. Sulla pagina, le icone delle radio: devono avere le figure, come sul server takit.
7. Sistema, "Rileggi gli indirizzi dei moduli": deve finire con "Indirizzi riletti: 0 pagine dagli elenchi dei
   moduli" e, dopo qualche secondo, console e pagina della rete devono rispondere di nuovo.

"Gestisci la radio" (`meshtastic-NOME`) si prova solo con un gateway collegato al laboratorio; "Aggiorna il server"
dalla pagina solo quando uscirà una versione dopo la 1.22.0.

Da guardare: che la pagina arrivi davvero dietro al login (l'ingresso la pubblica dalla scheda, porta 19400); che il
certificato pubblico per `meshtastic.lab.takit.org` arrivi (DNS `*.lab` già presente). Un gateway vero sul laboratorio
servirebbe un secondo Raspberry: il gateway di casa lavora con il server takit e non si sposta.

**Node-RED in laboratorio (dal 20/11, da fare).** Passi:

1. Sistema, "Aggiorna lo stack all'ultima versione": versione `2.0.0-alfa.22` o successiva.
2. Catalogo dei moduli, "Flussi di dati (Node-RED)", "Installa". Atteso: "cartelle pronte", "Node-RED 5.0.10
   risponde: 0 flussi". Il primo avvio scarica l'immagine (circa 200 MB).
3. Aprire `https://flussi.lab.takit.org`: chiede il login, poi l'editor. In basso a destra non deve restare la
   scritta di collegamento perso (l'editor usa un collegamento continuo, che passa dal login).
4. Nella pagina di Node-RED nella console, "Dai a Node-RED il certificato di un programma": nome
   `flusso-prova`, canale `PROVA Squadra`, che cosa fa `scrive`. Atteso: "scrive (senza leggere) nel solo
   canale".
5. "Controlla Node-RED". Atteso: "flusso-prova: vale fino al ..., scrive nel canale "PROVA Squadra"; da
   Node-RED il TAK Server lo accetta".
6. Facoltativo, la prova vera di un flusso: nell'editor un nodo "inject" collegato a un "tcp out" configurato
   come dice il risultato del passo 4, che manda un punto (un CoT); un telefono nel canale `PROVA Squadra` lo
   vede. Senza telefono si vede solo che il nodo "tcp out" dice "connected".
7. Alla fine, "Togli un certificato a Node-RED" con `flusso-prova`.

**Rimettere un backup sullo stesso server (dal 20/11, da fare).** Serve la chiave dei backup: se non è mai stata
scaricata, pagina Backup, "Scarica la chiave dei backup". Meglio fare la prova dal secondo accesso
(`https://<indirizzo del server>:19392/`), se è ancora aperto: durante il ripristino ingresso e login sono spenti
per qualche minuto. Passi:

1. Sistema, "Aggiorna lo stack all'ultima versione": versione `2.0.0-alfa.23` o successiva.
2. Backup, "Fai un backup adesso". I backup fatti prima della `alfa.23` non si rimettono.
3. Cambiare qualcosa che si vede: in TAK Portal creare un utente `prova2lab` (oppure, nella pagina di Node-RED,
   dare un certificato a un programma `flusso-due`).
4. Backup, "Mostra i backup". Atteso: il backup del passo 2 come più recente.
5. Backup, "Rimetti un backup": quale `ultimo`, la chiave. Atteso nel risultato: "✔ Rimesso il backup ...: Ingresso
   (Caddy), Login unico (Authentik), TAK Server, Portale di arruolamento (TAK Portal)" (più Node-RED e la rete radio,
   se installati) e "Prima di cominciare ho fatto un backup di com'era: takit-...". Può volerci un quarto d'ora.
6. Ricaricare la pagina ed entrare di nuovo. In TAK Portal `prova2lab` non deve esserci più; `prova1lab` sì.
   "Controlla l'elenco di utenti e gruppi" (login) e "Controlla i collegamenti del portale" devono andare.
7. Facoltativo, per tornare a com'era prima del passo 5: "Rimetti un backup" con il nome del backup di com'era.

Da guardare soprattutto: il caricamento dei database veri (Authentik, TAK Server con PostGIS, portale), il TAK
Server che riparte con i certificati rimessi, la console che si ritrova dopo il ritorno del login.

**Scaricare e caricare un backup (dal 20/11, da fare).** Sul laboratorio, dal computer (sul telefono funziona, ma un
backup grande è meglio tenerlo su un computer). Passi:

1. Sistema, "Aggiorna lo stack all'ultima versione": versione `2.0.0-alfa.26` o successiva.
2. Backup, "Fai un backup adesso". Poi "Scarica un backup", quale `ultimo`. Atteso: "✔ Il backup takit-... è pronto
   da scaricare" e il riquadro con la grandezza; "Scarica takit-...tar.gz.gpg": la pagina dice a che punto è, poi il
   file è tra quelli scaricati dal browser, con quel nome e la stessa grandezza scritta nel risultato.
3. Facoltativo, per vedere il nuovo tentativo: un backup grande, e a metà scaricamento staccare la rete del computer
   per qualche secondo. Atteso: "Lo scaricamento si è interrotto prima della fine: riprova"; ripremuto "Scarica",
   arriva intero.
4. Backup, "Carica un backup", "Scegli il file": quello appena scaricato. Atteso: "✔ Il backup ... c'è già su questo
   server: non serve caricarlo". Poi un file qualsiasi rinominato `takit-20250101-000000.tar.gz.gpg`: atteso "non
   sembra un backup dello stack ... Non l'ho tenuto".
5. Se c'è l'archivio fuori dal server con un backup che qui non c'è più (più vecchio dei 7 tenuti), scaricarlo da lì
   con "Scarica un backup" e il suo nome, poi caricarlo: atteso "✔ Backup ... caricato" e in "Mostra i backup" la
   riga "Backup caricato dalla console".
6. Facoltativo: "Rimetti un backup" con il nome del backup caricato e la chiave, come nella prova qui sopra.

Da guardare soprattutto: che l'ingresso (Caddy) e il login lascino passare un file di qualche centinaio di MB in tutte
e due le direzioni senza tagliarlo (nessun limite scritto, ma non è mai stato provato), e quanto ci mette.

**Aggiornare il pacchetto del TAK Server (dal 20/11; passi da 1 a 4 fatti il 27/11, vedi il diario).** In laboratorio c'è un pacchetto solo, la
5.8-RELEASE-103: con quello il pulsante rifà le immagini da capo e fa tutto il giro di un aggiornamento (backup,
costruzione, copia del database, scambio, controllo della versione), e dopo si può tornare indietro. Servono circa 8 GB
liberi sul disco, più la grandezza del database. Passi:

1. Sistema, "Aggiorna lo stack all'ultima versione": versione `2.0.0-alfa.27` o successiva.
2. TAK Server, Manutenzione, "Aggiorna l'installazione". Atteso, come prima: "pacchetto
   takserver-docker-hardened-5.8-RELEASE-103 gia' aperto", e il TAK Server non riparte.
3. Un telefono collegato, e un punto o una chat sulla mappa: servono a vedere quanto resta scollegato e che dopo i dati
   ci sono ancora.
4. Azioni delicate, "Aggiorna il TAK Server al pacchetto caricato" (il pacchetto caricato è già quello: non serve
   caricarlo di nuovo). Atteso, dopo 6-10 minuti (misurato il 27/11: 377 secondi): "✔ Immagini del TAK Server rifatte dal pacchetto 5.8-RELEASE-103",
   "È rimasto fermo circa N minuti", il nome del backup fatto prima e (dalla `alfa.28`) "Il punto di ritorno adesso è
   la 5.8-RELEASE-103, che funzionava". Il telefono rientra da solo, senza rifare l'arruolamento; il punto e la chat
   di prima ci sono. Se invece il risultato è un errore, deve dire "Il punto di ritorno non è cambiato" (o che non
   c'era): un tentativo non riuscito non lo tocca mai.
5. Sul telefono un'altra chat, poi "Torna al pacchetto di prima". Atteso: "✔ Il TAK Server è tornato alla
   5.8-RELEASE-103, con il database del ..."; la chat del passo 5 non c'è più (è arrivata dopo), quelle di prima sì.
6. Le pagine che parlano con il TAK Server: il portale (un utente si vede), la rete radio e i flussi, se installati.
7. Se qualcosa non va: Sistema, "Prepara un rapporto per l'assistenza".

Da guardare soprattutto: quanto dura la costruzione da capo (scarica gli aggiornamenti del sistema operativo delle
immagini), quanto resta fermo il TAK Server, che risponda alla domanda della versione con il certificato dei moduli
(se no, il pulsante si ferma subito e lo dice), che i telefoni rientrino da soli.

**La alfa.43 in laboratorio: "Registrati" nella pagina del login (dal 25/11 sera).**

1. Sistema, "Aggiorna lo stack all'ultima versione": `2.0.0-alfa.44` (con la alfa.43 il collegamento non compare:
   Authentik rifiutava il file). Nessuna installazione da rifare.
2. Aspetta un paio di minuti (Authentik rilegge i suoi file da solo), poi apri in una finestra anonima
   `https://admin.lab.takit.org`: sotto il campo del nome deve comparire "Hai bisogno di un account? Registrati."
   (in inglese, con il browser in inglese: "Need an account? Sign up.").
3. Premi "Registrati.": deve aprirsi la richiesta di accesso di TAK Portal, senza chiedere il login.
4. Se dopo cinque minuti il collegamento non c'e': Sistema, "Rileggi gli indirizzi dei moduli", poi di nuovo il
   passo 2. Se ancora manca, serve il rapporto per l'assistenza (dice se Authentik ha applicato
   `takit-registrazione.yaml`).

**La alfa.45 in laboratorio: colori e marchio nuovi (dal 26/11).**

1. Sistema, "Aggiorna lo stack all'ultima versione": `2.0.0-alfa.45`. Nessuna installazione da rifare.
2. Ricarica la pagina (sul computer Ctrl+F5): fondo grigio ardesia, pulsante principale e scheda attiva arancio,
   avvisi gialli, icona nuova (triangolo arancio) nel menu e nella scheda del browser.
3. "Tema chiaro": l'arancio diventa piu' scuro, per restare leggibile sul bianco.
4. La pagina del login (Authentik) e le icone delle applicazioni cambiano con la alfa.46, qui sotto.

**La alfa.47 in laboratorio: il gateway di casa anche qui, in ascolto (dal 26/11).**

Serve mesh2tak 1.23.0 sul laboratorio e sul gateway di casa. Il server takit non si tocca: il gateway continua a
lavorare per lui come oggi, e al laboratorio manda solo una copia di quello che riceve dalla radio.

1. Sistema, "Aggiorna lo stack all'ultima versione": `2.0.0-alfa.47`.
2. Rete radio: "Aggiorna alla 1.23.0" (oppure, dalla pagina della rete del laboratorio, "Aggiorna il server").
3. Rete radio, "Certificato per i gateway in ascolto": scrivi il canale del TAK Server del laboratorio in cui devono
   comparire le radio. Atteso: "La rete radio ha il certificato per i gateway in ascolto".
4. Sul gateway di casa, aggiornato alla 1.23.0 dalla pagina della rete di takit, un comando solo:
   `sudo bash installa-ponte-meshtastic.sh --inoltro=https://meshtastic.lab.takit.org`
   (l'installatore e' in `/opt/mesh2tak/installatore.sh` se non l'hai piu' nella cartella).
5. Pagina della rete del laboratorio: compare la richiesta del gateway con scritto "Chiede solo di essere
   ascoltato" e il codice di controllo (lo stesso di `sudo mesh2tak-accesso` sul Raspberry). "Approva". La prima
   volta il server scarica le librerie del convertitore: un paio di minuti.
6. Atteso: il gateway compare tra i gateway del laboratorio con "In ascolto"; sulla pagina della rete di takit la
   sua scheda dice "Manda una copia dei pacchetti anche a: meshtastic.lab.takit.org (collegato)"; le radio che
   sente compaiono sulla mappa del TAK Server del laboratorio quando trasmettono (non subito: una radio ferma
   manda la posizione anche solo ogni qualche ora).
7. Per tornare indietro: sul laboratorio "Togli dalla rete"; sul Raspberry
   `sudo bash installa-ponte-meshtastic.sh --inoltro=no`.
8. Mai provato su macchine vere: solo in simulazione (sshd vero, TAK Server finto). Punti da guardare: lo scarico
   delle librerie sul server, il servizio `mesh2tak-rete-converte@casa` (`journalctl -u mesh2tak-rete-converte@casa`),
   il certificato accettato dal TAK Server.

**La alfa.46 in laboratorio: il marchio nel login (dal 26/11).**

1. Sistema, "Aggiorna lo stack all'ultima versione": `2.0.0-alfa.46`. Subito dopo lo stack rifa' da solo
   l'installazione dell'Ingresso (ha un file in piu' da vedere): per qualche secondo le pagine non rispondono.
2. Aspetta due o tre minuti (Authentik rilegge i suoi file da solo), poi apri in una finestra anonima
   `https://admin.lab.takit.org`. Atteso nella pagina del login: logo "takit" con la cima arancio, sfondo scuro a
   curve di livello, pulsante "Accedi" arancio scuro, nella scheda del browser il titolo "takit" e l'iconcina nuova.
3. Entra e apri `https://authentik.lab.takit.org`: nella pagina delle applicazioni Console, Portale e, se installati,
   Flussi e Rete radio hanno la figura nuova (riquadro scuro con bordo arancio).
4. Prova diretta dei file: `https://authentik.lab.takit.org/takit-marca/logo-dark.svg` deve mostrare il logo;
   `https://authentik.lab.takit.org/takit-marca/LEGGIMI.md` deve dare errore 404.
5. Se dopo cinque minuti il login e' ancora quello di Authentik: Sistema, "Rileggi gli indirizzi dei moduli", poi
   di nuovo il passo 2. Se il logo c'e' ma i colori no (o il contrario), serve una schermata: i colori passano da
   variabili che Authentik non documenta. Se non cambia niente, serve il rapporto per l'assistenza (dice se
   Authentik ha applicato `takit-marca.yaml`).

Mai visto con un Authentik vero: letto sul sorgente 2026.8.6 che cosa accetta (vedi `docs/decisioni.md`).
5. **Confermato da Andrea il 26/11/2026 alle 16:01, sul laboratorio con lo stack alla alfa.47**: nella pagina del
   login il collegamento compare e apre la richiesta di accesso di TAK Portal. E' la prima conferma su un Authentik
   vero del file `takit-registrazione.yaml` (com'e' dalla alfa.44) e dei file del login riscritti da
   `motore.py sistema` durante l'aggiornamento dello stack.

**Il primo collaudo su un server vero (26/11/2026, stack alfa.47, `60664fe`).** Andrea ha mandato
`takit-collaudo.txt`: 17 secondi, 10 prove passate su 11, 12 controlli del server a posto su 12.

- Visti funzionare per la prima volta su un server: il collaudo stesso e il suo file scaricato anche se non passa
  (alfa.42); l'allarme da fuori impostato e raggiunto (`hc-ping.com`, alfa.41); TAK Portal 2.0.43 installato dalla
  console, che parla con login e TAK Server 5.8-RELEASE-103; la federazione accesa sulla 9001 con il certificato
  di `takserver.lab.takit.org`; la rete radio con lo script 1.23.0 (nessun gateway registrato); Node-RED 5.0.10
  (0 flussi, nessun certificato); il blocco dei tentativi sull'ingresso dal terminale; le scadenze (la piu'
  vicina tra 720 giorni); l'elenco LDAP dalla memoria (7 utenti, canali PROVA Main e PROVA Squadra); "Fai un backup
  adesso" (51,4 MB cifrati, 12 secondi; il database del login pesa 262,9 MB prima della compressione).
- **Non passata: "Verifica l'ultimo backup"**, con "mancano 1 dati dichiarati dalle schede: flussi: certificati".
  Errore dello stack, non del server: la cartella dei certificati di Node-RED c'e' ma e' vuota, la copia la scrive
  come "copiato, 0 file" e la verifica trattava zero file come dato mancante. Il backup era buono. Corretto con la
  alfa.48 (`copie._controlla_copia`); il ripristino non era toccato (guarda `completa` dell'inventario).
- Da guardare, gia' note: posta non in uso; nessun archivio dei backup fuori dal server.
- Le ore nel file sono quelle del server, che e' sull'ora universale: un'ora indietro rispetto all'Italia d'inverno.
- **Rifatto con la alfa.48 (`97bf184`) il 26/11/2026 alle 16:30: "✔ Collaudo passato: 11 moduli rispondono, 11
  prove passate su 11"**, 17 secondi. "Verifica l'ultimo backup" passa, con la riga "flussi: certificati (vuoto: sul
  server non c'era ancora niente)". Restano le tre cose da guardare: posta non in uso, e due volte la stessa
  (nessun archivio dei backup fuori dal server: lo dicono sia la copia sia la verifica; da unire in una riga sola).
  E' il primo stato del laboratorio verificato tutto insieme: da qui si riparte per le prove a mano.

**La posta di servizio con Brevo: prima email vera dello stack (26/11/2026, alfa.48).** Andrea, alle 17:48: "Fatto
e mail arrivata". "Imposta la posta" con `smtp-relay.brevo.com`, porta 587, una chiave SMTP fatta apposta per il
laboratorio, mittente l'indirizzo gia' attivo sul dominio `takit.org` (autenticato e verificato in Brevo: guardato
prima, in sola lettura, con il connettore di Brevo). Dal registro di Brevo: l'email "takit lab.takit.org: la posta
e' impostata" e' stata presa in carico alle 17:47:17 e consegnata alle 17:47:18. E' la prima prova del codice della
posta contro un fornitore vero (finora solo contro uno finto). Da qui il collaudo ha una prova in piu' (l'email di
prova) e la riga "Posta di servizio non e' in uso" non deve piu' comparire.

**"Prova l'arruolamento di un utente" sul TAK Server 5.8 vero (26/11/2026, 17:53, alfa.48).** Andrea ha mandato
il risultato con `prova1lab`: tutte e quattro le righe a posto. Il TAK Server accetta nome e password dell'utente
creato dal portale; firma il certificato con `takit-lab-intermedia`, valido fino al 25/11/2028; gli da' il canale
"PROVA Squadra"; il certificato di prova viene tolto e la chiave cancellata. Passi: sulla 8446 certificato pubblico
valido per `takserver.lab.takit.org`; dati chiesti nel certificato `O=CNSAS, OU=Stazione di Varese`; sulla 8443 il
certificato appena firmato e' accettato. Chiude quattro voci di "Non ancora verificato sul server": le domande lette
sul sorgente del 5.7 (`tls/config`, `tls/signClient/v2`, `groups/all`, `certadmin/cert` e la cancellazione)
rispondono uguale nel 5.8; il TAK Server 5.8 accetta le voci `<auth>` e `<ldap>` scritte dallo stack; nome e
password di un utente del portale passano dall'elenco del login; i gruppi `tak_` del portale diventano canali.
Resta da vedere con un dispositivo vero: mappa, posizione, tenuta del collegamento, unita' di `updateinterval`.

**Certificato di un programma per Node-RED sul TAK Server vero (26/11/2026, 17:57, alfa.48).** Andrea ha premuto
"Dai a Node-RED il certificato di un programma" con nome `prova-flussi`, canale "PROVA Squadra", solo lettura:
"Node-RED ha il certificato del programma prova-flussi, valido fino al 25/11/2028" e "legge (senza scrivere) nel
solo canale PROVA Squadra. Non e' amministratore". Quindi sul pacchetto 5.8 vero funzionano `makeCert.sh client`
lanciato dallo stack, `UserManager.jar certmod -og` e la preparazione dei file in `/certs`. **Non ancora visto**:
che il TAK Server, con gli utenti letti dal login, faccia entrare quel certificato nel canale (lo dice "Controlla
Node-RED", che prova il collegamento TLS da dentro Node-RED, e fino in fondo solo un flusso vero).

**Terzo collaudo, con posta e certificato di Node-RED (26/11/2026, 18:02, alfa.48).** "✔ Collaudo passato: 12 moduli
rispondono, 12 prove passate su 12", 19 secondi. Novita' rispetto al secondo: la posta risponde ("ultima email
consegnata") e ha la sua prova ("consegnata a smtp-relay.brevo.com per 1 destinatario"); **"prova-flussi: ... da
Node-RED il TAK Server lo accetta"**, cioe' il TAK Server 5.8, con gli utenti letti dal login, fa entrare il
certificato di un programma registrato con `certmod -og` (era la voce rimasta aperta); nel backup "flussi:
certificati" ha 3 file e il registro dei programmi 10 KB. Due cose corrette dopo aver letto il file (alfa.49):
l'avviso sull'archivio fuori dal server usciva due volte (dalla copia e dalla verifica: nel collaudo la verifica
non lo ripete); nel file c'era per intero l'indirizzo di posta a cui arrivano gli avvisi (il file si manda a chi
cura lo stack: gli indirizzi di posta ci stanno accorciati, `a…@dominio`).

**L'archivio dei backup fuori dal server, con Cloudflare R2 vero (26/11/2026, 19:44).** Andrea ha creato un
contenitore apposta per il laboratorio (`takit-lab-backup`) e una chiave valida solo li' ("Object Read & Write"),
poi "Imposta l'archivio fuori dal server": "Archivio impostato e provato ... (mandato, riscaricato e cancellato un
file di prova)", cartella `copie/lab.takit.org/`, ultime 30 copie. E' la prima prova di `strumenti/archivio_s3.py`
(firme, invio, scarico, cancellazione) contro R2 vero: finora solo contro un archivio finto e le firme d'esempio di
AWS. La prima chiave e' andata persa prima di incollarla (il segreto si vede una volta sola): tolta e rifatta.
**Alle 19:47, "Verifica l'ultimo backup"**: la copia `takit-20261126-184554.tar.gz.gpg` si riapre sul server ed e'
completa, e "anche la copia fuori dal server piu' recente ... e' stata scaricata, si riapre ed e' completa" (le
stesse dodici voci, 263,6 MB il database del login). Quindi il giro intero funziona con R2 vero: copia, invio,
scarico, riapertura con la chiave del server. Resta da sapere se Andrea ha scaricato la chiave dei backup.

**La alfa.50 in laboratorio: la conservazione dei dati (dal 26/11 sera).**

1. Sistema, "Aggiorna lo stack all'ultima versione": `2.0.0-alfa.50`. Nessuna installazione da rifare.
2. TAK Server, "Controlla il database del TAK Server". Atteso, in fondo: "! Conservazione dei dati: il TAK Server
   tiene posizioni e chat per sempre ...". Se dice "non letta (...)", mandare la riga com'e'.
3. TAK Server, "Imposta la conservazione dei dati": 30 e 30, conferma. Atteso: "prima: posizioni per sempre, chat per
   sempre, pulizia mai", poi "✔ Il TAK Server tiene le posizioni per 30 giorni e le chat per 30 giorni".
4. Di nuovo "Controlla il database": "✔ Conservazione dei dati: posizioni 30 giorni, chat 30 giorni; missioni e file
   restano. La pulizia parte ogni notte." La stessa riga compare nel collaudo.
5. Mai provato con un TAK Server vero: le domande sono lette sul sorgente 5.7 (`RetentionApi.java`). Se il 5.8
   risponde diverso, il pulsante lo dice ("rileggendo le regole non sono quelle chieste") e non resta a meta'.
6. Sul laboratorio non c'e' niente da cancellare (19 MB, dati di dieci giorni): che la pulizia cancelli davvero si
   vedra' quando ci saranno dati piu' vecchi di 30 giorni, guardando la grandezza del database nel collaudo.

**Fatto, 26/11/2026 alle 20:32**: Andrea, "Ok grazie impostato". Le righe non le ha mandate: vale che il pulsante,
se rileggendo non trova le regole chieste, finisce in errore. E' la prima volta contro un TAK Server 5.8 vero.

**La alfa.51 in laboratorio: le regole di conservazione nei backup (dal 26/11 sera).**

1. Sistema, "Aggiorna lo stack all'ultima versione": `2.0.0-alfa.51`. Nessuna installazione da rifare.
2. Backup, "Fai un backup adesso". Atteso: completo, con una voce in piu' del TAK Server ("conservazione", tre file
   piccoli). Se dice "incompleto ... non c'è .../tak/conf/retention", il pacchetto 5.8 vero tiene le regole altrove:
   mandare la riga.
3. "Rimetti un backup" (prova della beta), dopo il passo 2: alla fine "Controlla il database del TAK Server" deve
   dire ancora "✔ Conservazione dei dati: posizioni 30 giorni, chat 30 giorni".
4. La parte sul pacchetto nuovo si vede solo alla prova "Aggiorna il TAK Server al pacchetto caricato": dopo, lo
   stesso controllo deve dire ancora 30 e 30.

**"Rimetti un backup" sullo stesso server, 26/11/2026 alle 22:12 (ora italiana), con la alfa.51.** Backup
`takit-20261126-210926` (13 voci, tra cui "nucleo-tak: conservazione (3 file, 331 byte)": la cartella delle regole nel
pacchetto 5.8 vero e' dove dice il sorgente), mandato anche su R2. Ripristino: 216 secondi, sei moduli, "✔". **Subito
dopo il TAK Server non rispondeva**: durante il ripristino la reinstallazione della rete radio ha riavviato tutti i
contenitori (errore dello stack, vedi `docs/decisioni.md`, alfa.52) e il database del TAK Server e' ripartito senza
PostgreSQL dentro. Dal rapporto delle 21:19 UTC: `takit-nucleo-tak-db-1` "Up 3 minutes (health: starting)", 3,2 MB;
TAK Server "Connection to tak-database:5432 refused"; porte 8443 e 8089 chiuse; portale senza TAK Server. Login,
portale, Node-RED, ingresso a posto. Non si sa ancora perche' PostgreSQL non sia ripartito, ne' se nel frattempo la
sorveglianza abbia rimesso in piedi il modulo.

**La alfa.52 in laboratorio (dal 26/11 notte).**

1. Sistema, "Aggiorna lo stack all'ultima versione": `2.0.0-alfa.52`. Nessuna installazione da rifare.
2. Sistema, "Prepara un rapporto per l'assistenza", PRIMA di toccare il TAK Server: ora contiene il registro del suo
   database (sezione "TAK Server: che cosa sta facendo", voci "database del TAK Server: ..."). Mandare il file.
3. Se il TAK Server non risponde: TAK Server, "Fai ripartire il TAK Server". Atteso: "il database non accetta
   collegamenti: faccio ripartire prima lui", "✔ il database risponde di nuovo", poi "✔ TAK Server ripartito" con
   l'avviso sul database. Se dice "nemmeno dopo averlo fatto ripartire": un altro rapporto.
4. TAK Server, "Controlla il database del TAK Server": "✔ Conservazione dei dati: posizioni 30 giorni, chat 30 giorni".
5. La prova "Rimetti un backup" va rifatta con la alfa.52: alla fine deve esserci "== Controllo finale" con una riga
   per modulo, e nessun contenitore riavviato fuori dal suo turno (nel rapporto, "che cosa e' cambiato": ogni
   contenitore riparte una volta sola, nel minuto del suo modulo).

**Secondo rapporto, 26/11/2026 alle 21:52 UTC, con la alfa.52: il registro del database.** Il contenitore del database
e' acceso dalle 21:15:55 con dentro solo lo script d'avvio (`configureInDocker.sh` e `sleep 2`), 2500 righe "non pronto".
Le righe che contano:

    21:15:55.78  pg_ctl: another server might be running; trying to start server anyway
    21:15:56.03  waiting for server to start.... [9] LOG: redirecting log output to logging collector process
    21:15:56.11  stopped waiting / pg_ctl: could not start server / Examine the log output.

La stessa prima riga c'e' alle 21:14:00 (partenza dopo l'arresto fatto dal ripristino), e li' PostgreSQL e' partito, con
il numero di processo 10; alle 21:15:55 ha il numero 9 e si chiude in 80 millisecondi, dopo aver acceso il programma
che scrive il registro (che prende il numero dopo: 10). Nel pacchetto 5.8 lo script usa `pg_ctl` e PostgreSQL 18, non
`docker-entrypoint.sh` come nel sorgente 5.7. **Ipotesi**: il file `.s.PGSQL.5432.lock` rimasto dall'arresto di forza
porta scritto 10; PostgreSQL lo ignora se 10 e' lui stesso o nessuno, ma stavolta 10 era un suo programma appena
acceso, e ha concluso di essere gia' in funzione. La conferma e' nel registro di PostgreSQL (`$PGDATA/log`), che il
rapporto raccoglie dalla alfa.53. Alle 21:39 la sorveglianza ha premuto il rimedio di allora (solo il TAK Server):
"✔ ripartito" dopo 335 secondi, ma le porte accettavano il collegamento e non rispondevano (201 richieste in coda per
un database che non c'e').

**La alfa.53 in laboratorio (dal 26/11 notte).**

1. Sistema, "Aggiorna lo stack all'ultima versione": `2.0.0-alfa.53`. Nessuna installazione da rifare.
2. TAK Server, "Fai ripartire il TAK Server". Atteso: "nel contenitore del database PostgreSQL non e' acceso: tolgo i
   segni rimasti dall'ultimo arresto", "✔ il database risponde di nuovo", poi "✔ TAK Server ripartito" e l'avviso "Il
   database non era acceso". Dura fino a sette-otto minuti.
3. TAK Server, "Controlla il database del TAK Server": "✔ Conservazione dei dati: posizioni 30 giorni, chat 30 giorni".
4. Sistema, "Prepara un rapporto per l'assistenza" (con il TAK Server in piedi dura venti secondi). Da leggere: "dove
   tiene i dati" (la cartella dei dati deve stare nel volume `nucleo-tak-db`: **da verificare prima di qualunque
   "Aggiorna l'installazione" del TAK Server**), "i file rimasti da un arresto", "il registro di PostgreSQL".
5. Poi: rifare "Rimetti un backup" con la alfa.53.

**Terzo rapporto, 27/11/2026 alle 07:55 UTC (alfa.53 appena messa).** Il TAK Server era tornato su da solo la sera
prima: alle 22:00 UTC la sorveglianza ha premuto il rimedio della alfa.52, che ha fatto ripartire il database
(PostgreSQL di nuovo con il numero 10) e poi il TAK Server; alle 22:03 Andrea ha premuto "Controlla il database":
18 MB, "posizioni 30 giorni, chat 30 giorni". Il passo 2 della alfa.53 non e' servito e non e' stato fatto. Dal rapporto:

- la cartella dei dati e' nel volume: `volume takit_nucleo-tak-db ... -> /var/lib/postgresql/data`, `PGDATA` e
  `show data_directory` dicono lo stesso percorso. Rifare il contenitore del database non perde i dati;
- i file "sono acceso" ci sono tutti e portano il numero 10: `postmaster.pid`, e `.s.PGSQL.5432.lock` in
  `/run/postgresql` (che e' anche `/var/run/postgresql`) e in `/tmp`;
- il registro di PostgreSQL e' uno per giorno della settimana (`postgresql-Fri.log`...), circa 1,7 MB al giorno, quasi
  tutto di una riga sola ripetuta: `archive command failed with exit code 1` /
  `cp: cannot create regular file '/var/lib/postgresql/archivedir/000000010000000000000001'`. Nel contenitore:
  `postgres: archiver failed on 000000010000000000000001`. **L'archivio del diario e' acceso dal pacchetto e non ha dove
  scrivere: fallisce dal 17/11**, e finche' fallisce PostgreSQL non butta via nessun file del diario;
- la riga FATAL della partenza fallita non c'e': sta nel registro di giovedi', il rapporto ha preso quello di venerdi'.
- di notte, alle 02:30, la pulizia della conservazione e' partita per la prima volta ("Reaper Service Running").

**Il guasto riprodotto su un PostgreSQL vero, in sessione, il 27/11.** Un file `.s.PGSQL.<porta>.lock` con dentro il
numero di un programma acceso, poi `pg_ctl start` con il registro su file: stesse righe del laboratorio ("redirecting
log output", "stopped waiting", "pg_ctl: could not start server", "Examine the log output") e nel registro
`FATAL: lock file ".s.PGSQL.<porta>.lock" already exists` / `Is another postmaster (PID n) using socket file`. Lanciato
attraverso `servizi/avvio-db.sh` parte, e all'arresto si ferma con garbo ("database system is shut down") senza
lasciare file.

**Quarto rapporto, 27/11/2026 alle 10:11 UTC: la conferma.** Lo stack era ancora alla alfa.53 (la alfa.54 non era
stata messa). Alle 10:10 Andrea ha premuto "Riavvia" sul TAK Server: il database non e' ripartito, per la seconda
volta. Stavolta il registro di PostgreSQL e' quello del giorno giusto:

    05:10:19.901 EST [9] LOG:  starting PostgreSQL 18.7 ...
    05:10:19.903 EST [9] FATAL:  lock file "/run/postgresql/.s.PGSQL.5432.lock" already exists
    05:10:19.903 EST [9] HINT:  Is another postmaster (PID 10) using socket file "/run/postgresql/.s.PGSQL.5432"?

E' la riga riprodotta in sessione: PostgreSQL con il numero 9, nel file il 10. Due partenze fallite su cinque dopo un
arresto di forza (26/11 14:55 si', 21:14 si', 21:15 no, 22:00 si' ma senza file rimasti, 27/11 10:10 no). "Riavvia"
ha detto "✔ TAK Server e' stato riavviato" in 11 secondi: guarda che i contenitori siano ripartiti, non che rispondano.
Il rimedio per uscirne e' il passo 1 qui sotto: l'installazione rifatta dalla alfa.54 rifa' il contenitore del database
con l'involucro.

**La alfa.54 sul laboratorio, 27/11/2026 tra le 10:13 e le 10:19 UTC: i passi da 1 a 4 riusciti.** Prima volta su un
TAK Server vero. Dal risultato dell'installazione rifatta da sola (107 secondi) e dal quinto rapporto:

- il contenitore del database e' stato rifatto ed e' partito attraverso l'involucro: primo programma `/bin/bash
  /takit/avvio-db.sh`, sotto `/bin/bash /opt/tak/db-utils/configureInDocker.sh`, sotto PostgreSQL (numero 13);
  montaggio `bind /opt/takit-stack/moduli/nucleo-tak/servizi/avvio-db.sh -> /takit/avvio-db.sh`;
- "il database e' partito dopo il TAK Server: il TAK Server riparte", poi tutto il resto dell'installazione a posto;
- "✔ tolto l'archivio del diario ... (prima il comando era: cp "%p" "/var/lib/postgresql/archivedir/%f")". Nel
  registro di PostgreSQL: `parameter "archive_command" changed to "true"`; dopo: archiviati 3, falliti fermi a 9,
  diario 4 file e 64 MB, "3 recycled";
- **"Riavvia" alle 10:18: arresto con garbo.** `received fast shutdown request` ... `database system is shut down`, e
  mezzo secondo dopo `database system was shut down at ...` (nessun "automatic recovery", nessun "another server might
  be running"), pronto in 15 millesimi. "Controlla il database" subito dopo ha risposto (18 MB, "Diario del database:
  64 MB, viene smaltito"); la conservazione "non letta" perche' il TAK Server stava ancora ripartendo: e' atteso;
- nel registro del giovedi' c'e' la riga che mancava: `2026-11-26 16:15:56.037 EST [9] FATAL: lock file
  "/run/postgresql/.s.PGSQL.5432.lock" already exists`. Le due partenze fallite hanno la stessa causa.

**Passi 5 e 6, 27/11/2026 tra le 10:21 e le 10:27 UTC: "Rimetti un backup" riuscito fino in fondo.** Backup
`takit-20261127-102117` (51,8 MB, anche su R2), ripristino in 216 secondi, sei moduli, e alla fine:

    == Controllo finale
      ✔ Ingresso (Caddy) risponde ... ✔ Flussi di dati (Node-RED) risponde      (sei righe)

Dal rapporto delle 10:26: ogni contenitore e' ripartito una volta sola, nel minuto del suo modulo (login 10:22-23, TAK
Server 10:23-24, portale 10:25, Node-RED 10:25, ingresso 10:25): la rete radio non ha piu' riavviato niente. Il
database del TAK Server si e' fermato con garbo anche qui ("takit: arresto chiesto ... PostgreSQL fermato", `database
system was shut down at`), nessuna riga FATAL nuova. Dopo: "Controlla il database" 18 MB, "Diario del database: 64 MB,
viene smaltito" (archiviati 5, falliti fermi a 9), "posizioni 30 giorni, chat 30 giorni": le regole di conservazione
sono tornate dal backup. Nel passo del TAK Server: "✔ i file del diario vengono riusati (... e' gia' stato tolto)".
**La prova "Rimetti un backup" della beta e' fatta.** Resta da correggere: "Riavvia" di un modulo dice "✔" senza
guardare che risponda (visto il 27/11 alle 10:10, con il database fermo).

**Spegnimento brusco, 27/11/2026 verso le 10:30 UTC (alfa.54): meta' della prova.** Andrea ha spento e riacceso il
server dal pannello di Hetzner dopo pochi minuti. Alla riaccensione i moduli sono tornati da soli, database del TAK
Server compreso (e' il caso che prima lo lasciava a terra: nessun arresto con garbo, file rimasti, li toglie
l'involucro). Collaudo delle 10:38: 12 moduli rispondono, 12 prove su 12, "Diario del database: 64 MB, viene smaltito",
"posizioni 30 giorni, chat 30 giorni". E' arrivata l'email dello stack sul riavvio non chiesto (dall'indirizzo di
servizio). **Non provato**: l'avviso di healthchecks.io, perche' il server e' rimasto spento meno dei venti minuti che
gli servono (Period 5, Grace 15). Da rifare lasciandolo spento 25 minuti.

**Spegnimento con l'avviso da fuori, 27/11/2026 a mezzogiorno: riuscito.** Andrea ha spento il server dal pannello di
Hetzner e l'ha lasciato spento 25 minuti: sono arrivate le email di healthchecks.io, quella del server che non risponde
e, dopo la riaccensione, quella del ritorno ("ok fatto tutto, gli avvisi sono arrivati da healthchecks", 13:02 ora
italiana). **La prova "spegnimento con l'avviso" della beta e' fatta**, con il collaudo 12 su 12 delle 10:38 UTC dopo
il primo spegnimento. Restano l'aggiornamento del pacchetto del TAK Server e la settimana senza correzioni.

**Correzione alla voce qui sopra, dal rapporto delle 12:11 UTC.** Il 27/11 il server e' stato acceso una volta sola,
alle 10:36 UTC (`uptime` 1:35 alle 12:11, una sola riga "server acceso", i contenitori non toccati partiti tutti alle
10:36:24): tra le 10:36 e le 12:11 non e' mai stato spento, quindi i "25 minuti" li ho scritti io sulla parola, senza
riscontro. Le email di healthchecks.io ci sono state (lo dice Andrea), e la spiegazione che torna con i tempi e'
un'altra: il campanello suona solo nei giri in cui tutto risponde; dalle 10:15 alle 10:27 c'erano installazione,
"Riavvia" e "Rimetti un backup", poi lo spegnimento, e dopo l'accensione il primo giro buono e' arrivato qualche
minuto dopo le 10:39. Piu' di venti minuti di silenzio in tutto: healthchecks ha avvisato, e poi ha detto che era
tornato. **Che cosa e' provato**: server zitto, email da fuori che arriva ad Andrea, email del ritorno. **Che cosa
non e' misurato**: quanto dopo uno spegnimento secco e senza lavori prima (atteso: venti minuti circa). Da chiedere ad
Andrea, senza rifare la prova: l'ora scritta nelle due email di healthchecks.

**Aggiornamento del pacchetto del TAK Server, 27/11/2026 dalle 12:04 alle 12:10 UTC (alfa.54): riuscito.** Prima volta
con il pacchetto vero. "Aggiorna il TAK Server al pacchetto caricato", 377 secondi in tutto (ne avevo previsti 20-40
minuti: la costruzione da capo delle due immagini dura pochi minuti), TAK Server fermo circa 2 minuti. Backup prima
(`takit-20261127-120404`), immagini nuove davvero (`...-5.8-RELEASE-103-r20261127120403`, strati esportati nei due
registri di costruzione), contenitori del database e del server rifatti alle 12:09:12, ingresso ripartito una volta
(con il suo file). Dopo: il TAK Server risponde "5.8-RELEASE-103-HEAD" al certificato dei moduli, il portale lo
raggiunge in tutti e sette i modi, "Controlla il database" 18 MB, "Diario del database: 64 MB, viene smaltito",
**"posizioni 30 giorni, chat 30 giorni"** (la correzione della alfa.51 tiene: le regole passano da un pacchetto
all'altro). Il database e' ancora avviato dall'involucro, `archive_command=true` e' rimasto (sta nella cartella dei
dati, copiata), l'arresto per lo scambio e' stato con garbo ("was shut down at"), nessuna riga FATAL nuova. Nel
registro di PostgreSQL si vede anche lo spegnimento brusco delle 10:36: "was not properly shut down; automatic
recovery", e riparte da solo. Punto di ritorno scritto: 5.8-RELEASE-103. **Non provato in questo giro**: un telefono
collegato durante l'aggiornamento (passo 3), e "Torna al pacchetto di prima" (passo 5), chiesto ad Andrea subito dopo.
Due cose piccole viste nel rapporto: "Collaudo passato: ••• moduli" (il rapporto nascondeva "12": corretto nella
alfa.55) e "SecretsUsedInArgOrEnv: •••" nell'avviso di Docker (innocuo, lasciato).

**"Torna al pacchetto di prima", 27/11/2026 verso le 12:20 UTC (alfa.54): riuscito.** L'altra meta' della prova,
dalle righe incollate da Andrea. Backup di com'era (`takit-20261127-121933`, mandato anche fuori), certificati e
utenti di adesso portati nel pacchetto di prima, database rimesso com'era alle 12:09, contenitori del database e del
server rifatti, "risponde sulla porta 8443", "i file del diario vengono riusati (... gia' stato tolto)" (l'impostazione
dell'archivio e' tornata con i dati di prima), il TAK Server risponde 5.8-RELEASE-103-HEAD al certificato dei moduli.
"✔ Il TAK Server è tornato alla 5.8-RELEASE-103, con il database del 27/11/2026 alle 12:09". Dopo, "Controlla il
database": 18 MB, diario smaltito, "posizioni 30 giorni, chat 30 giorni". **La prova "aggiornamento del pacchetto"
della beta e' fatta, andata e ritorno.** Non provato: un telefono collegato durante i due passaggi, e il passaggio a
un pacchetto davvero diverso (non ce n'e' ancora uno).

**La beta.1 in laboratorio e TAK Portal 2.1.4, 4/12/2026: confermati.** Dal file del collaudo delle 08:47 UTC e dal
risultato dell'aggiornamento incollato da Andrea:

- **Stack `1c66912`** (la `2.0.0-beta.1`): collaudo 12 moduli, 12 prove su 12, in 26 secondi.
- **TAK Portal dalla 2.0.43 alla 2.1.4**, dalla console ("Aggiorna alla versione nuova"), dopo che il controllo di
  compatibilita' aveva detto di si': codice `5f3efeb56494`, immagine costruita (Node 26), copia di database e
  impostazioni messa da parte in `dati/portale/prima-di-aggiornare`, "impostazioni gia' a posto", portale ripartito,
  i quattro collegamenti a posto (login, TAK Server 5.8-RELEASE-103-HEAD con il certificato del portale, certificato
  di un amministratore, canali in memoria). Nel collaudo: "TAK Portal 2.1.4".
- **L'amministratore entra nel portale dal browser e vede gli utenti**: detto da Andrea (nessun file lo mostra). Era
  il punto da guardare a mano: la 2.1.3 ha cambiato il modo in cui il portale decide chi amministra (non si fida
  dell'intestazione dei gruppi se un gruppo ha `;`, `|` o `,` nel nome; i gruppi del laboratorio non ne hanno).
- Prima dell'aggiornamento il sorgente e' stato letto dalla 2.0.43 alla 2.1.4 (70 commit, 101 file): le voci di
  `settings.json` che lo stack scrive ci sono tutte, `/api/system/health` c'e', `docker-compose.yml` identico,
  nessun file di struttura del database. Il controllo di compatibilita' dello stack guarda solo come si accende e
  il numero di versione: il resto va letto.
- **Novita' utile, non provata**: con il TAK Server dal 5.6 il portale firma i certificati delle integrazioni e
  costruisce le autorita' del pacchetto di arruolamento chiedendole al TAK Server (porta 8446 e porta 8443), senza
  SSH. Sullo stack l'SSH verso il TAK Server non c'e': con la 2.0.43 quelle due funzioni non potevano andare. La
  2.1.2 corregge proprio il caso del certificato pubblico sulla 8446, che e' il nostro.
- **Rete radio**: nel collaudo delle 08:11 UTC lo script era 1.24.0, in quello delle 08:47 e' 1.28.0. La pagina
  risponde; nessun gateway registrato, quindi di quella versione e' provato solo che si accende.
- La 2.1.4 e' in `moduli/portale/servizi/versioni-provate.txt` con il suo codice. La scheda parte ancora dalla
  2.0.40 per un server nuovo: una prima installazione con la 2.1.4 non e' stata vista.

**La settimana senza correzioni e' finita: collaudo e rapporto del 4/12/2026, poi la `2.0.0-beta.1`.** Dai due file
mandati da Andrea (collaudo delle 08:11 UTC, rapporto delle 08:12 UTC; stack `de2c7e1`, alfa.55):

- **Collaudo**: 12 moduli rispondono, 12 prove passate su 12, in 24 secondi. Dentro: backup fatto, mandato fuori dal
  server, riscaricato e riaperto; email accettata dal fornitore; allarme da fuori che risponde; scadenza piu' vicina
  tra 713 giorni; database del TAK Server 18 MB, diario 64 MB "viene smaltito", conservazione 30 e 30.
- **Rapporto, la settimana**: server acceso da 6 giorni e 21 ore (dal 27/11 alle 10:36 UTC, lo spegnimento di prova):
  nessun riavvio. Tutti i contenitori con `riavvii=0`, nessuno fermato per memoria. Nessun rimedio della
  sorveglianza tra le operazioni. Registri di PostgreSQL vuoti per tutti e sette i giorni, nessuna riga FATAL,
  archivio del diario "falliti: 0". Nei registri del TAK Server due soli errori, del 4/12: due indirizzi di internet
  che bussano alla 8089 senza certificato, rifiutati (e' il comportamento voluto). Pulizia dei dati partita ogni
  notte alle 02:30.
- **Risorse**: memoria 7,7 GB, disponibili 2,2 GB, memoria di scambio usata 659 MB su 4 GB (il TAK Server ne tiene
  3,1 GB); disco al 32%. Regge, ma con 8 GB non c'e' margine per moduli pesanti in piu'.
- **Che cosa e' cambiato sul laboratorio nella settimana** (non e' rimasto fermo): il 28/11 alle 23:37 UTC Andrea ha
  aggiornato dalla console la rete radio (mesh2tak) alla 1.24.0, in 2 secondi, e l'impostazione dell'ingresso e'
  stata riscritta; ogni mattina il sistema ha messo da solo gli aggiornamenti di sicurezza (tra gli altri openssl il
  4/12 e python3.12 il 3/12), senza riavvii. Lo stack e' rimasto `de2c7e1`.
- **Registro del portale**: molte righe "ECONNREFUSED" verso il TAK Server, senza data. Stanno prima dei cinque avvisi
  "2.0.43 → 2.1.0 ... 2.1.4 available": attribuite alle tre fermate del TAK Server del 27/11 (aggiornamento del
  pacchetto, ritorno, "Riavvia"). E' una deduzione dall'ordine delle righe, non una data letta. Oggi "Controlla i
  collegamenti del portale" passa.
- **TAK Portal 2.1.0 - 2.1.4 sono uscite**: non installate. Da guardare prima di premere l'aggiornamento (salto dalla
  2.0 alla 2.1).
- **Non misurato in questa settimana**: nessun telefono collegato, nessun gateway registrato, zero server federati. La
  settimana prova che lo stack sta in piedi da solo, non che regge il carico.

Con questo la `2.0.0-beta.1` e' la alfa.55 con il nome cambiato: nessun file di codice diverso, nessun file sotto
`servizi/`. In laboratorio: Sistema, "Aggiorna lo stack all'ultima versione", una volta; non rifa' nessuna
installazione. Atteso in alto nella pagina: `2.0.0-beta.1`.

**La alfa.55 in laboratorio (dal 27/11).** Nessuna installazione da rifare: "Aggiorna lo stack" basta una volta.

1. Sistema, "Aggiorna lo stack all'ultima versione": `2.0.0-alfa.55`.
2. TAK Server, Manutenzione, "Riavvia". Atteso: dura uno o due minuti invece di dieci secondi (aspetta che il TAK
   Server risponda), e alla fine "✔ TAK Server è stato riavviato e risponde (dopo circa N secondi)".
3. Da qui parte la settimana senza correzioni.

**La alfa.55 sul laboratorio, 27/11/2026 verso le 12:40 UTC: confermata.** Dalle righe incollate da Andrea: "Riavvia"
del TAK Server, contenitori del database e del server riavviati, "aspetto che risponda...", poi "✔ TAK Server è stato
riavviato e risponde (dopo circa 36 secondi)". **La settimana senza correzioni parte da qui: 27/11/2026; se non esce
niente, finisce il 4/12/2026.**

**La alfa.54 in laboratorio (dal 27/11).**

1. Sistema, "Aggiorna lo stack all'ultima versione". La prima volta dice che l'installazione del TAK Server cambia e
   che i telefoni si scollegano per qualche minuto: premere di nuovo. Poi `2.0.0-alfa.54`, e lo stack rifa' da solo
   l'installazione del TAK Server (il contenitore del database viene rifatto: e' l'ultimo arresto di forza).
2. Nel risultato di "TAK Server: Aggiorna l'installazione" (lo stack, da solo), atteso: "== Diario del database",
   "✔ tolto l'archivio del diario che il pacchetto accende senza dargli una cartella".
3. TAK Server, "Controlla il database del TAK Server": dopo un minuto, "Diario del database: N MB, viene smaltito" e
   "posizioni 30 giorni, chat 30 giorni".
4. TAK Server, Manutenzione, "Riavvia": e' la prova dell'arresto con garbo. Dopo, "Controlla il database" deve
   rispondere subito.
5. Backup, "Fai un backup adesso", poi "Rimetti un backup" (`ultimo`): alla fine "== Controllo finale" con una riga
   per modulo.
6. Sistema, "Prepara un rapporto per l'assistenza". Da leggere: "le ultime righe FATAL" (la conferma del 26/11),
   "il diario (pg_wal) e il suo archivio" (falliti fermi, archiviati che salgono), nel registro del contenitore del
   database le righe "takit: ...", e in "che cosa e' cambiato" ogni contenitore ripartito una volta sola.

**La alfa.42 in laboratorio: il collaudo (dal 25/11).**

1. Sistema, "Aggiorna lo stack all'ultima versione": `2.0.0-alfa.42`. Non cambia l'installazione di nessun modulo.
2. Sistema, "Fai il collaudo del server". Dura qualche minuto (fa anche un backup e manda un'email di prova, se
   backup e posta sono in uso). Non ferma e non riavvia niente.
3. Atteso, se tutto va: "✔ Collaudo passato: N moduli rispondono, P prove passate su P", più le cose da guardare
   (per esempio l'allarme da fuori non ancora impostato). Arriva l'email di prova e tra i backup ce n'è uno nuovo.
4. Sotto il risultato c'è "Scarica takit-collaudo.txt": c'è anche quando il collaudo non passa. È il file da
   mandare a chi cura lo stack. Dentro non ci sono password.
5. Da guardare: quanto dura; se una prova non passa, che la riga dica quale e perché; che dal telefono il file si
   scarichi (da Chrome o Safari, non dall'app di Google).
6. Il collaudo non prova: il ripristino di un backup, l'arruolamento con la password di un utente, un telefono vero,
   lo spegnimento del server. Li elenca in fondo, e restano i passi delle versioni di prima.

**La alfa.41 in laboratorio: l'allarme da fuori (dal 24/11 notte).**

1. Sistema, "Aggiorna lo stack all'ultima versione": `2.0.0-alfa.41`. Non cambia l'installazione di nessun modulo.
2. Nel Riepilogo compare "Se il server si spegne, nessuno ti avvisa".
3. Su healthchecks.io (gratuito): crea un account, poi un controllo ("check") con nome `takit laboratorio`,
   "Period" 5 minuti, "Grace Time" 15 minuti. Tra le "Integrations" c'è già l'email dell'account. Copia il "ping URL"
   del controllo (comincia con `https://hc-ping.com/`).
4. Console, pagina Sorveglianza, "Imposta l'allarme da fuori": incolla l'indirizzo. Atteso: "✔ Allarme da fuori
   impostato: la prima chiamata a hc-ping.com è riuscita". Su healthchecks.io il controllo diventa verde.
5. Dopo cinque minuti: pagina Sorveglianza, in fondo ai controlli, "Allarme da fuori: impostato. All'ultimo giro il
   servizio esterno ha risposto". Nel Riepilogo la riga del passo 2 non c'è più.
6. La prova vera, quando il laboratorio non serve: dal pannello di Hetzner spegni il server ("Power off"). Entro
   venti minuti deve arrivare l'email di healthchecks.io. Riaccendilo: i moduli tornano da soli, e arriva l'email
   "è tornato".
7. Per il server vero servirà un secondo controllo, con il suo indirizzo: uno per server.

**La alfa.40 in laboratorio: correzioni dalla rilettura (dal 24/11 sera).**

1. Sistema, "Aggiorna lo stack all'ultima versione": `2.0.0-alfa.40`. Non cambia l'installazione di nessun modulo.
   Se il laboratorio era alla alfa.38, questa volta la console annota soltanto la versione (vedi alfa.39, passo 1).
2. Riepilogo, in fondo: "Note sulle schede" sono 3 (CloudTAK non c'è più).
3. Sistema, "Controlla gli aggiornamenti": per il login, se sono uscite due versioni principali, propone la prima.
4. Niente da premere per il resto: le notti rimandate non compaiono più tra le "Ultime operazioni".

**La alfa.39 in laboratorio: avvisi solo per i problemi, installazioni rifatte da sole (dal 24/11).**

1. Sistema, "Aggiorna lo stack all'ultima versione": `2.0.0-alfa.39`. Questa versione non cambia l'installazione di
   nessun modulo: nel risultato "L'installazione dei moduli non cambia: non serve altro". Da questa volta la console
   annota la versione con cui lavora; quella che rifà da sola le installazioni si vede **dall'aggiornamento dopo**.
2. Riepilogo: le versioni compatibili e lo stack nuovo hanno il punto, non il "!"; "da controllare" e "si prova su
   una copia" non ci sono più (stanno nella pagina del modulo).
3. Una pagina con le descrizioni (Sistema): al posto di "info" c'è l'icona ⓘ; toccata si colora e apre la
   descrizione.
4. Dal telefono, nell'app Google: Sistema, "Prepara un rapporto per l'assistenza". Atteso: nessun pulsante
   "Scarica", la riga rossa "Da questa app i file non si salvano" e "Copia l'indirizzo della console". In Chrome o
   Safari, con lo stesso utente: Riepilogo, "Ultime operazioni", il rapporto, "Scarica": si scarica.
5. **All'aggiornamento successivo** (la alfa.40 o dopo), se cambia un modulo acceso: dopo "Aggiorna lo stack", senza
   premere altro, nel Riepilogo "Si rifà da sola l'installazione di ..."; nelle "Ultime operazioni" "Aggiorna
   l'installazione" premuto da "lo stack, da solo", poi "Controlla gli aggiornamenti". Se tocca il TAK Server,
   dalla alfa.40 la prima volta "Aggiorna lo stack" non aggiorna e dice perché; premuto di nuovo, parte.

**La alfa.38 in laboratorio: il server decide da solo (dal 23/11).**

1. Sistema, "Aggiorna lo stack all'ultima versione": `2.0.0-alfa.38`. Se la alfa.37 non era ancora stata messa,
   valgono anche i suoi passi qui sotto (il portale chiede "Aggiorna l'installazione").
2. Sistema, "Controlla gli aggiornamenti". Ora anche Node-RED e rete radio hanno il controllo: se escono versioni
   nuove, nel risultato c'è "controllo la compatibilità di ... con lo stack..." e il verdetto.
3. Quando uscirà Authentik 2026.11: nel Riepilogo "Login: è uscita la versione 2026.11.0, si prova su una copia".
   La notte dopo, alle 4:30, il server la prova da solo; la mattina nel Riepilogo c'è "Aggiorna" oppure l'avviso
   "non compatibile" con il motivo, e arriva un'email. Se il server non era libero, la riga dice "rimandata" e perché.
4. Da guardare la mattina dopo una prova: nel rapporto per l'assistenza nessun contenitore `takit-prova-` rimasto, e
   che il TAK Server sia rimasto raggiungibile durante la notte.
5. Se qualcosa non va: Sistema, "Prepara un rapporto per l'assistenza".

**La alfa.37 in laboratorio: il controllo di compatibilità delle versioni nuove (dal 23/11).**

1. Sistema, "Aggiorna lo stack all'ultima versione": `2.0.0-alfa.37`.
2. Nel Riepilogo il portale chiede "Aggiorna l'installazione" (è cambiata una riga di un suo file): premerlo. Il
   portale si ferma per poco.
3. Sistema, "Controlla gli aggiornamenti". Oggi le versioni uscite sono quelle già provate da chi cura lo stack
   (Authentik 2026.8.6, TAK Portal 2.0.40, Caddy 2.11.9): se il laboratorio è indietro, nel risultato e nel
   Riepilogo compaiono come "compatibile con lo stack: si può installare". Nessun controllo parte.
4. Alla prima versione nuova vera (TAK Portal ne fa uscire spesso): il controllo del mattino la trova, e nello stesso
   risultato c'è "controllo la compatibilità di ... con lo stack..." e il verdetto. L'email dice già "compatibile"
   oppure "nuova versione ... disponibile, ma non compatibile (il motivo)". Deve durare pochi secondi.
5. Compatibile: nel Riepilogo "Aggiorna". Non compatibile: l'avviso con il motivo, nessun pulsante che la installa,
   "Ricontrolla" nella pagina del modulo.
6. Quando uscirà Authentik 2026.11: "nuova versione 2026.11.0 disponibile, da verificare". Nella pagina del login,
   "Prova su una copia": in laboratorio va provata (fino a 45 minuti, circa 1,6 GB di memoria). Atteso alla fine
   "✔ ... compatibile con lo stack: si può installare." oppure il motivo per cui non lo è. Poi dirmelo: la verifico e
   aggiorno lo stack, così anche il server vero la vede compatibile.
7. Se qualcosa non va: Sistema, "Prepara un rapporto per l'assistenza".

**La alfa.36 in laboratorio: login pronto per la 2026.11, versioni non controllate (dal 23/11).** (Il punto 4 è
superato dalla alfa.37: le versioni nuove ora passano dal controllo di compatibilità.)

1. Sistema, "Aggiorna lo stack all'ultima versione": `2.0.0-alfa.36`.
2. Nel Riepilogo il login chiede "Aggiorna alla 2026.8.6" e "va aggiornata l'installazione" (i suoi servizi sono
   cambiati): basta il primo, che rifà anche l'installazione. Il login si ferma per circa un minuto.
3. Nel risultato, sotto "Elenco di utenti e gruppi", una delle due righe: "✔ Nelle impostazioni di Authentik c'e'
   l'indirizzo pubblico giusto del login: https://authentik.lab.takit.org." (Authentik l'aveva già preso
   dall'avamposto incorporato) oppure "✔ Ho scritto nelle impostazioni di Authentik l'indirizzo pubblico del login".
   Si può guardare anche nel login: Admin interface → System → Settings → Base URL.
4. Quando uscirà Authentik 2026.11, nel Riepilogo non comparirà: la pagina del login la mostrerà come "non ancora
   controllata". Va installata solo dopo un aggiornamento dello stack che la segna come provata.

**La alfa.35 in laboratorio: le versioni nuove di login, portale e ingresso (dal 23/11).** Cambiano solo le versioni
da cui parte un server nuovo (`versione.provata`); il laboratorio non cambia finché non si preme un pulsante.

- **Authentik 2026.8.6** (uscita il 20/11, codice `98ec4a7684fc`). Dalla 2026.8.5 solo correzioni e librerie
  aggiornate (Django 5.2.19, oauthlib 4.0.1); per gli avamposti "refresh channel groups on hello". Nessuna voce
  tocca LDAP, blueprint, forward auth, OIDC o password d'applicazione; nessuna nota di aggiornamento per le 2026.8.x.
  Avamposto LDAP e server restano alla stessa versione (una sola variabile).
- **TAK Portal 2.0.40** (uscita il 22/11, codice `f2a784f8aefd`), lette anche la 2.0.38 e la 2.0.39. Per lo stack:
  limite di 1200 richieste al minuto per indirizzo, con `X-Forwarded-For` creduto solo da indirizzi locali o
  privati (Caddy arriva da un indirizzo privato e scrive l'indirizzo vero); voce nuova "TAK Server type" (resta
  Standard: Docker serve solo alle funzioni via SSH, che lo stack non usa); TAK Beacon nella guida. File dei servizi
  identico (stessa impronta), Dockerfile identico, una libreria in più (`express-rate-limit`).
- **Caddy 2.11.9** (uscita il 4/11; la 2.11.8 il 3/11; codice `0d98caea58f7`). Correzioni (fastcgi, fileserver,
  rewrite, nomi non validi rifiutati, unione delle regole TLS). Nell'immagine ufficiale di Docker `caddy:2.11.9` c'è
  (elenco `library/caddy` di docker-library, 20/11).
- **Da sapere prima di Authentik 2026.11**: dalla 2026.11 sarà obbligatorio l'indirizzo pubblico del login
  (`AUTHENTIK_WEB__BASE_URL`, solo schema e nome). Lo stack oggi non lo scrive: va aggiunto prima di proporre la
  2026.11. Fino ad allora quella versione non va installata.

Passi, dopo le prove delle alfa.30-34 ancora da fare:
1. Sistema, "Aggiorna lo stack all'ultima versione": `2.0.0-alfa.35`. Nessun servizio riparte.
2. Gli aggiornamenti proposti nel Riepilogo, uno alla volta, guardando dopo ognuno che il Riepilogo torni verde:
   Ingresso (pochi secondi senza pagine), Login (un minuto circa senza login), Portale (qualche minuto: il codice si
   scarica e l'immagine si costruisce sul server). Dopo il Portale, "Controlla i collegamenti del portale".

**La alfa.34 in laboratorio: le note sulle schede (dal 21/11 sera).** Cambiano solo le schede, non i servizi.

1. Sistema, "Aggiorna lo stack all'ultima versione": `2.0.0-alfa.34`. Nessun servizio riparte.
2. Riepilogo, in fondo, "Note sulle schede": da 10 a 8. Non ci sono più "tak-arruolamento" e "tak-federazione";
   restano le licenze da scrivere, CloudTAK e Video fuori dai profili, carte offline e video che nessuno usa ancora.

**La alfa.33 in laboratorio: solo gli errori, dati rimasti, che cosa è cambiato (dal 21/11 sera).**

1. Sistema, "Aggiorna lo stack all'ultima versione": `2.0.0-alfa.33`.
2. TAK Server, Manutenzione, "Mostra solo gli errori". Atteso: "Letti: uscita dei contenitori, takserver-api.log,
   takserver-config.log, takserver-messaging.log" (o quelli che ci sono), poi gli errori delle ultime 24 ore con quante
   volte si sono ripetuti, oppure "✔ Nessun errore". Se la parte web del 20/11 non è ancora stata rimessa in piedi
   deve comparire "the trustAnchors parameter must be non-empty".
3. Lo stesso pulsante su Login e Portale: lì legge solo l'uscita dei contenitori.
4. Sistema, "Prepara un rapporto per l'assistenza": in testa, "che cosa è cambiato sul server negli ultimi 7 giorni"
   con gli aggiornamenti dello stack del 20 e del 21/11, l'installazione di fail2ban (se fatta), le ultime accensioni.
5. "Cancella i dati rimasti" compare solo nella pagina di un modulo aggiuntivo disinstallato che ha lasciato dei file:
   in laboratorio nessuno lo è ancora. Da provare solo se si toglie un aggiuntivo che non serve (per esempio Flussi).

**La alfa.32 in laboratorio: il blocco dei tentativi (dal 21/11 sera).** Andrea resta con la password (decisioni, 21/11).
Dopo i passi della alfa.30.

1. Sistema, "Aggiorna lo stack all'ultima versione": `2.0.0-alfa.32`. Nel menu, gruppo Sistema, "Accesso al server".
2. "Mostra come si entra". Atteso: "si entra anche con la password", "Password sbagliate nelle ultime 24 ore: ..." (il
   numero dice quanto il laboratorio è preso di mira), "spento: fail2ban non è installato".
3. "Attiva il blocco dei tentativi". Qualche minuto la prima volta (installa fail2ban). Atteso: "fail2ban installato",
   "acceso: chi sbaglia la password 5 volte in 10 minuti...", "Blocca solo la porta di ssh (22)". Se dà errore,
   incollare le righe: è la prima prova con fail2ban vero.
4. Dopo qualche minuto, "Mostra come si entra": nel blocco dei tentativi "Indirizzi bloccati adesso" e i tentativi
   contati devono crescere. Se restano a zero mentre le password sbagliate crescono, fail2ban non legge il registro:
   incollare le righe.
5. Al giro dopo della sorveglianza (cinque minuti) "Ingresso nel server dal terminale" esce da "Da fare" e in
   Sorveglianza, Sicurezza del server, è verde con la scelta scritta.
6. Facoltativo, per provare la via d'uscita: da un'altra rete (per esempio il telefono senza Wi-Fi) sbagliare la password
   di ssh cinque volte; al sesto tentativo il collegamento viene rifiutato. Poi "Togli tutti i blocchi" e si riprova.

**La alfa.31 in laboratorio: entrare nel server con una chiave (dal 21/11 sera, facoltativo: Andrea resta con la
password).** Dopo i passi della alfa.30. Serve il computer (o il telefono) da cui si entra nel server.

1. Sistema, "Aggiorna lo stack all'ultima versione": `2.0.0-alfa.31`. Nel menu, gruppo Sistema, compare "Accesso al
   server". Il controllo "Ingresso nel server dal terminale" in "Da fare", con "Apri", porta lì.
2. "Mostra come si entra". Atteso: "si entra anche con la password, anche come amministratore (root)", "Il programma in
   funzione offre: chiave, password", le chiavi che ci sono già (quelle messe da Hetzner come "messa fuori dalla
   console"), gli ultimi ingressi con la password. Se dice che il registro non si legge, incollare le righe.
3. "Crea una chiave per entrare nel server": nome `pc-andrea` (o del dispositivo), una password nuova. Atteso: "chiave
   pc-andrea creata", il file `chiave-pc-andrea` da scaricare, le impronte del server. È la prima prova di
   `SSH_ASKPASS_REQUIRE` con OpenSSH vero: se dice "si apre anche senza password" o "non si riapre con la password
   scelta", incollare le righe (il server non è cambiato).
4. Dal computer: `ssh -i FILE root@lab.takit.org` (su macOS prima `chmod 600 FILE`). Deve chiedere la password della
   chiave, non quella del server, e mostrare una delle impronte del passo 3.
5. "Mostra come si entra": la chiave deve avere "Ultimo ingresso il ...".
6. "Azioni delicate", "Spegni l'accesso con la password". Atteso: "la chiave pc-andrea ha funzionato", "spento: il
   programma in funzione offre solo: chiave". Poi, da un'altra finestra del terminale, `ssh root@lab.takit.org`
   senza chiave: deve rispondere "Permission denied (publickey)". La sessione già aperta resta aperta.
7. Al giro dopo della sorveglianza, "Ingresso nel server dal terminale" diventa verde.

**La alfa.30 in laboratorio: rimettere in piedi la parte web del TAK Server (dal 20/11, 23:30, da fare subito).**

1. Sistema, "Aggiorna lo stack all'ultima versione": versione `2.0.0-alfa.30` o successiva.
2. Riepilogo, "Da fare": "TAK Server: va aggiornata l'installazione". "Aggiorna l'installazione", "Sì, aggiorna". Atteso
   nelle righe, sotto "Federazione": "il deposito delle autorità della federazione era vuoto ... Ci ho messo un
   segnaposto"; poi "Riavvio del TAK Server" e "✔ ripartito: risponde sulla porta 8443" (adesso vuol dire che la parte
   web ha cominciato un collegamento cifrato, non solo che la porta si apre). Qualche minuto.
3. Portale, "Controlla i collegamenti del portale". Atteso: "✔ TAK Server: il portale ci entra con il suo certificato".
4. Federazione, "Server federati". Atteso: "risponde sulla porta 9001" e niente "autorità che lo stack non conosce" (il
   segnaposto lo conosce).
5. Se al passo 2 c'è un errore, incollare le righe: adesso dice il motivo preso dal registro della parte web.

**La alfa.28 e la alfa.29 in laboratorio (dal 20/11 sera, da fare).** Passi:

1. Sistema, "Aggiorna lo stack all'ultima versione": versione `2.0.0-alfa.29` o successiva.
2. **Porta 9001.** Riepilogo, "Da fare": deve esserci "TAK Server: va aggiornata l'installazione" (la alfa.29 ha
   ricostruito con git i file con cui era stato installato; possono esserci anche Ingresso, Login o Portale, se sono
   stati installati prima delle ultime versioni). Premere "Aggiorna l'installazione" su ognuno, uno alla volta, e
   confermare: il TAK Server riparte una volta (due-cinque minuti). Ogni riga deve sparire quando l'installazione è
   riuscita. Se la riga del TAK Server non c'è, la stessa cosa da TAK Server, Manutenzione, "Aggiorna l'installazione",
   e dirlo (vuol dire che git non ha saputo dire con che cosa era stato installato). Poi Federazione, "Server
   federati". Atteso: niente più "rifiuta il collegamento". Se c'è ancora un avviso, adesso dice quale delle tre cose è (non pubblicata, il TAK Server dentro
   non ascolta, non ci si arriva): incollare le righe di "In breve". Facoltativo, dal computer di casa, il comando
   `openssl s_client` del passo 7 della federazione qui sotto.
3. **La pagina.** Riepilogo: una colonna sola, la striscia del server sotto la prima riga. Nel menu "Catalogo dei
   moduli" al posto di "Aggiungi o togli". Nella pagina del TAK Server, "Cosa puoi fare": un segno a sinistra di ogni
   pulsante, e sotto il nome le etichette ("chiede 2 dati", "ti dà un file", "fino a 90 minuti" in giallo).
4. **Gli indirizzi.** Ingresso (Caddy): il riquadro "Indirizzi dei moduli" con `lab.takit.org`, `authentik`,
   `takserver`, `takportal`, `admin` e le porte 80, 443, 8089, 8443, 8446, 9001. "info" accanto ad `authentik` e
   `takserver` dice perché il nome resta fisso.
5. **Cambiare un nome** (in laboratorio il DNS ha `*.lab`: ogni nome nuovo porta già al server). Su
   `takportal.lab.takit.org`, "Cambia", nome `portale`, "Cambia il nome". Atteso, in un paio di minuti: "✔
   portale.lab.takit.org arriva a questo server e ha il suo certificato", "il portale scrive portale.lab.takit.org
   nelle sue email", "takportal.lab.takit.org porta a portale.lab.takit.org", e in breve "✔ La pagina Portale di
   arruolamento (TAK Portal) adesso si chiama portale.lab.takit.org". Aprire `https://takportal.lab.takit.org`: deve
   arrivare a `portale.lab.takit.org`, passando dal login. Nel portale, "Server Settings": l'indirizzo pubblico è
   quello nuovo.
6. Rimettere il nome di fabbrica: "Cambia" sulla stessa riga, nome `takportal`. Atteso: niente prova (ha già il suo
   certificato) e "portale.lab.takit.org non porta più a nessuna pagina".
7. Facoltativo, il nome della console: lo stesso con `admin` e `console`. A metà lavoro la pagina perde la console e
   mostra il collegamento a `console.lab.takit.org`; il login può chiedere di entrare di nuovo. Poi di nuovo `admin`.

Da guardare soprattutto: quanto ci mette Caddy a prendere il certificato di un nome nuovo, che il login riconosca
subito il nome nuovo (se la pagina dice "not found" per più di un minuto: Sistema, "Rileggi gli indirizzi dei moduli",
e dirlo), che i collegamenti già mandati dal portale con il nome di prima arrivino ancora.

**ICARO in laboratorio (dal 20/11; superato il 12/12/2026: il modulo "ICARO" è stato tolto, l'Hub si prova con il
modulo "Hub di ICARO", più sotto).** Resta come storia della prova di allora. L'Hub di ICARO vero resta collegato al
login del server takit: in
laboratorio si prova solo il lato del login. **I codici scaricati in laboratorio non vanno dati a chi gestisce l'Hub**:
se li caricasse, ICARO smetterebbe di entrare con il login di takit. Passi:

1. Sistema, "Aggiorna lo stack all'ultima versione": versione `2.0.0-alfa.24` o successiva.
2. Catalogo dei moduli, ICARO, "Collega ICARO": indirizzo dell'Hub quello vero (lo stesso usato per takit), ruolo `user`.
   Atteso: "✔ ICARO è collegato al login" e il file `codici-icaro.txt` da scaricare (scaricarlo e cancellarlo).
3. In una finestra anonima, `https://authentik.lab.takit.org` come `prova1lab`: nella pagina iniziale c'è l'icona di
   ICARO (presa dall'Hub). Anche per `akadmin`.
4. "Controlla ICARO". Atteso: "fornitore ICARO presente", "da internet il login risponde come ...", "l'icona si scarica
   dall'Hub" e un avviso che l'Hub usa ancora il login di takit: in laboratorio è giusto così.
5. "Cerca nomi di ICARO tra gli utenti" con `prova1lab,mario.rossi`: il primo c'è, il secondo no.
6. Alla fine, "Scollega ICARO": l'icona sparisce dalla pagina iniziale del login.

Da guardare soprattutto: che le chiamate del 15/11, provate sull'Authentik di takit, vadano anche sull'Authentik 2026.8
dello stack (fornitore con `grant_types`, icona da indirizzo).

**Federazione in laboratorio (dal 20/11, da fare).** Con un server solo si prova tutto tranne il collegamento tra due
server. Passi:

1. Sistema, "Aggiorna lo stack all'ultima versione": versione `2.0.0-alfa.25` o successiva. Il risultato chiede
   "Aggiorna l'installazione" per il TAK Server: va fatto (pubblica la porta 9001 e scrive nella federazione il deposito
   del server con il nome vero). Il TAK Server riparte.
2. Se nel pannello Hetzner il server ha un firewall: aprire la porta **9001 TCP** in entrata.
3. Catalogo dei moduli, Federazione, "Accendi la federazione", "Sì, procedi". Atteso: "federazione accesa nella
   configurazione del TAK Server", "il TAK Server è ripartito e risponde", "risponde con il certificato del server
   (takserver.lab.takit.org), firmato da "takit-lab-intermedia"", "tolte le autorità di questo stesso server
   (takit-lab-radice)". Fino a cinque minuti.
4. "Dati di questo server per la federazione": si scarica `federazione-lab.takit.org.pem`. Aperto con un editor di testo:
   in cima indirizzo, porta 9001 e due impronte; sotto due certificati, prima `takit-lab-intermedia`.
5. "Aggiungi un server federato" con nome `prova-rifiuto`, il file del passo 4, canale `PROVA Squadra`, direzione
   `entrambe`. Atteso: **rifiutato**, "è l'autorità di questo stesso server".
6. "Server federati". Atteso: "✔ Federazione accesa: 0 server federati, 0 collegati adesso." e nessun avviso su
   autorità che lo stack non conosce.
7. Facoltativo, dalla porta di casa: in un terminale del computer
   `openssl s_client -connect takserver.lab.takit.org:9001 -showcerts </dev/null 2>/dev/null | grep -E "^ *[0-9] s:"`.
   Atteso: `0 s:...CN = takserver.lab.takit.org` e `1 s:...CN = takit-lab-intermedia`. Se non esce niente, la porta è
   chiusa da qualche parte (firewall del fornitore).
8. "Spegni la federazione" (azioni delicate). Atteso: "La federazione è spenta"; il TAK Server riparte.

Da guardare soprattutto: che il TAK Server 5.8 riparta con la federazione accesa (passo 3; se no lo stack rimette la
configurazione di prima e lo dice), che la sua porta 9001 si presenti con il certificato giusto, che le chiamate
dell'API di federazione (lette sul sorgente 5.7) rispondano uguali nel 5.8.

**Federazione vera (da fare con un secondo server per qualche ora, insieme alla prova qui sotto).** Sul secondo server
lo stack con il suo dominio (per esempio `lab2.takit.org`) e il TAK Server installato. Su tutti e due: "Accendi la
federazione"; "Dati di questo server per la federazione"; il file di ognuno va nell'altro con "Aggiungi un server
federato" (canale `PROVA Squadra`, `entrambe`). Poi **da uno solo** dei due, "Collegati a un server federato" con il
nome dell'altro server così come è scritto nel suo certificato (`takserver.lab2.takit.org`). Atteso, dopo meno di un
minuto, su tutti e due in "Server federati": "collegato adesso". La prova dei dati che passano vuole un telefono per
parte (o un flusso di Node-RED che scrive da una parte e un telefono dall'altra).

**Rimettere un backup su un server nuovo (da fare quando c'è un secondo server per qualche ora).** Il caso del disco
rotto. Serve l'archivio fuori dal server già impostato sul laboratorio, con almeno un backup arrivato lì. Passi:
spegnere il laboratorio (o lasciarlo acceso con il DNS già spostato); un server Hetzner nuovo con Ubuntu 24.04;
`lab` e `*.lab` nel DNS verso il suo indirizzo; `installa.sh`; secondo accesso; Backup, "Imposta l'archivio fuori dal
server" con gli stessi dati (oppure, dalla `alfa.26`, "Carica un backup" con un backup scaricato prima: è la prova
senza archivio); TAK Server, caricare lo stesso pacchetto; Backup, "Rimetti un backup" con `ultimo` e la chiave,
**senza installare prima nessun modulo**. Atteso: i moduli installati uno alla volta, poi rimessi; dopo, si
entra con gli utenti di prima e i telefoni non rifanno niente.

**Guardato il 19/11 alle 18:07: viene quasi certamente da Ignite, ed è innocuo su un server solo.** Nello
schema del TAK Server (`TAKIgniteConfig.xsd`) il collegamento cifrato tra i pezzi di Ignite ha come valori di
fabbrica `keyStoreFilePath` = `/opt/tak/certs/files/takserver.jks` e la password `atakatak`, ma è **spento**
di fabbrica (`igniteTlsEnabled` = falso): il TAK Server cerca il file, non lo trova, lo scrive, e va avanti.
Il certificato che usa davvero per i telefoni è quello che lo stack scrive nella voce `<tls>` di
`CoreConfig.xml` (`takserver.<dominio>.jks`); la federazione, che userebbe anche lei quel nome, nello stack è spenta
finché non la si accende, e dalla `alfa.25` lo stack le scrive il deposito con il nome vero. **Non toccato**: per farlo tacere bisognerebbe aggiungere a
`TAKIgniteConfig.xml` voci che non ho potuto provare con lo schema del 5.8, e una voce sbagliata lì ferma
l'avvio del TAK Server. Da confermare al prossimo rapporto: se l'avviso è accanto alle righe di Ignite, è
questo; se compare dopo che un telefono si è collegato sulla 8089, è un'altra cosa e va guardato.

Cose da sapere:

- la chiave del portale è una chiave di **amministratore del login**: chi mette le mani sul portale le mette
  sugli utenti di tutto. È quello che TAK Portal chiede; sta nel file dei segreti e nelle impostazioni del
  portale, in una cartella che legge solo l'amministratore del server;
- il portale si fida di chi l'ingresso gli dice essere entrato. Dall'esterno non si può fingere (l'ingresso
  toglie quelle intestazioni a chi arriva); un altro contenitore dello stack, da dentro, potrebbe;
- non collegati: la posta (le email di TAK Portal), gli SMS, l'accesso SSH al server del TAK Server.

Come è stato provato senza il server: il file di Authentik contro lo schema dei "blueprint" di Authentik
2026.8.3 (l'unica differenza è il nome del permesso, che lo schema vuole corto e il programma, come le prove
di Authentik stesso, vuole completo); i modelli e l'ordine in cui Authentik crea utente e chiave
dell'avamposto letti sul suo sorgente; la voce `<ldap>` contro lo schema di CoreConfig e contro il programma
del TAK Server che la legge (5.7 pubblico); Docker Compose ha letto il progetto con il contenitore nuovo.

**Non provato**, e si vede solo in laboratorio: che Authentik applichi il file al primo colpo (in
particolare la chiave dell'avamposto, che dipende dall'utente creato da Authentik un attimo prima); che il
contenitore dell'elenco si colleghi; che il TAK Server 5.8 accetti nome e password di un utente di Authentik.

Se qualcosa non va, le righe che servono:
`docker logs --tail 30 takit-identita-ldap-1` e
`docker logs takit-identita-worker-1 2>&1 | grep -i -E "takit-elenco|blueprint" | tail -20`.

**L'Hub di ICARO sullo stesso server (modulo `hub-icaro`, ramo `hub-icaro`; mai acceso).** Scritto il 27/11/2026 sul
pacchetto Docker del gestore di ICARO, rifatto il 7/12/2026 sulla sua versione nuova (commit `4f8279be`, cartella
`deploy/docker/`), riletto l'11/12 (commit `85da868f`, dopo il rilascio) e rivisto il 12/12/2026: dalla 0.3.0 ICARO
non si costruisce più dal codice. Il gestore rilascia una versione con
un'etichetta `vX.Y.Z` (con `VERSION` uguale, controllato da GitHub) e GitHub ne mette le tre immagini (api, worker,
edge; amd64 e arm64) nel suo registro **privato** `ghcr.io/drmauro82`. Il repository resta privato; l'uso è regolato
da un permesso scritto (`LICENZA-USO.md` del suo pacchetto). Modulo aggiuntivo del server centrale: quattro
contenitori (PostGIS 15, programma, lavoratore, pagine), pagina `icaro.<dominio>` **pubblica** (il login lo fa l'Hub
con OpenID, e le app devono raggiungerlo), porta locale **19540** (la 19520 è della Revisione), stato su `/api/health`.

Prima di installare: "Accesso alle immagini di ICARO" (nome utente GitHub e un token **classic** con il solo permesso
`read:packages`: il registro di GitHub accetta solo quelli). Lo prova su GitHub e sul registro; un token con più
permessi non lo accetta, perché starebbe su un server. Senza, "Installa" resta fermo (`segreti_forniti`).

Che cosa fa "Installa" (chiede l'email di contatto della pagina sulla privacy e il ruolo di chi non amministra; la
versione la sceglie il motore, come per gli altri moduli con una versione):
1. parte dalla versione che lo stack conosce (la `provata` della scheda, oggi la 0.3.0). Il registro non dice quando è
   uscita ogni versione, quindi la regola "l'ultima rimasta senza correzioni per tre giorni" non si può applicare: le
   più nuove arrivano come avviso;
2. entra nel registro con il token in una configurazione di Docker temporanea (non in quella del server) e scarica
   le tre immagini della versione;
3. controlla che ogni immagine dica di essere quella versione (`org.opencontainers.image.version`) e ne annota
   l'impronta in `<dati>/hub-icaro/versioni-viste.txt`: le volte dopo deve essere uguale (o uguale a quella scritta in
   `servizi/versioni-provate.txt`, quando c'è). Immagini diverse dietro lo stesso numero: si ferma;
4. installa solo una versione scritta in `servizi/versioni-provate.txt` o che su questo server ha superato la prova su
   una copia (`<dati>/hub-icaro/versioni-compatibili.txt`, dal 13/12/2026), e lo ricontrolla prima di scaricare;
5. le mette in uso come `takit/hub-icaro-*:corrente`; cambiando versione, prima mette da parte il database; tiene le
   immagini della versione di prima, per tornare indietro, e toglie le più vecchie;
6. prepara le cartelle in `<dati>/hub-icaro/` (`dati` e `database` nei backup; `carte`, `cache` e `backup-icaro` no);
7. scrive in `<dati>/hub-icaro/hub.env` l'email di contatto (`ICARO_CONTACT_EMAIL`: senza, la pagina pubblica sulla
   privacy mostrerebbe quella dell'autore di ICARO) e il nome pubblico dell'Hub (`ICARO_PUBLIC_HUB`: senza, la
   gestione di ICARO chiederebbe lo stato all'Hub del suo gestore);
8. collega l'Hub al login (`servizi/icaro.py`, il programma che fino alla 2.5.0 stava nel modulo "ICARO", tolto il
   12/12/2026) e scrive i codici in `<dati>/hub-icaro/login.env`. Quando si disinstalla l'Hub, `servizi/togli.sh` lo
   scollega dal login prima che il motore tolga i contenitori.

Versioni nuove (dal 12/12/2026): la scheda dice dove guardare (`versione.novita.registro`, formato 18, con l'accesso
dei due segreti del modulo) e il controllo degli aggiornamenti dello stack, ogni notte, legge le etichette del
registro. Dal 13/12/2026 (`2.5.5`) una versione nuova si verifica da sola, come per il login e i flussi
(`versione.prova`): il controllo leggero (`prova/immagini.py`) legge dal registro le tre immagini senza scaricarle
(ci sono per il processore del server, dichiarano quella versione, non sono diverse da quelle già note con lo stesso
numero; il patto con lo stack, se il gestore lo scrive). Poi la prova su una copia (`prova/prova-versione.sh`, di
notte se il server è libero, o con "Prova su una copia"): scarica le immagini, copia il database (solo lo schema
`public`, senza i dati di `osm_*`, `overpass_cache` e `dem_rasters`; prima le stesse estensioni del database in uso) e
i dati dell'Hub, avvia programma e pagine su una rete chiusa (`prova/compose.yaml`, nessuna porta, niente internet) e
verifica: avvio con quei dati, stato e versione, login di questo server, pagina sulla privacy con l'email scelta e
nessun altro indirizzo, pagina principale, Socket.IO attraverso le pagine, orari del lavoratore (`supercronic -test`,
senza avviare i lavori). Se passa, la versione va in `versioni-compatibili.txt` con le impronte e le immagini restano:
compare "Aggiorna alla ...". Se il programma si ferma o risponde male: non compatibile, le immagini si rimuovono. Se
la prova non si può fare (database spento, spazio, copia che non risponde in 15 minuti): si riprova la notte dopo.
"Versioni di ICARO pubblicate" dice quali ci sono e quali sono verificate; di notte guarda anche se l'accesso alle
immagini funziona e se il token scade entro un mese, e lo dice una volta sola, anche per email.

"Controlla l'Hub di ICARO" dice anche quanto è pieno il disco dei backup di ICARO (di solito lo stesso del database):
oltre l'80 per cento consiglia di spegnere i backup di ICARO dalla sua gestione, perché lo stack salva già database e
dati dell'Hub.

Scelte dello stack, diverse dal file di ICARO: il TAK Server è quello dello stack (`ICARO_TAK_HOST=takserver.<dominio>`,
il nome con cui risponde anche dentro lo stack); niente amministratore di emergenza; il certificato TAK dell'Hub solo
dal pulsante "Certificato TAK dell'Hub" (dal 13/12/2026: legge soltanto, nei canali scelti; cartella in sola
lettura), niente account di servizi esterni del gestore, login per la revisione di Apple spento,
niente bot Telegram, limiti di memoria, nessun privilegio. La configurazione delle pagine è quella dentro l'immagine
(il pacchetto di ICARO ci monta sopra lo stesso file). Nel backup il database entra senza le tabelle `osm_*` e
`overpass_cache`, le stesse che ICARO lascia fuori dal suo backup di ogni giorno. ICARO fa anche i suoi backup (di
serie: ogni giorno configurazione e database, ogni settimana le tabelle OSM; tiene 7 e 2) in
`<dati>/hub-icaro/backup-icaro`, che resta fuori dai backup dello stack.

Prima di provarlo servono (al 12/12/2026 la 0.3.0 è rilasciata e l'amministratore vede le tre immagini): un token
classic con il solo permesso `read:packages`; l'email di contatto per la pagina sulla privacy; un server con 16 GB di
memoria e un disco per le carte (circa 100 GB sul Raspberry al 30/11, tra base alpina, rilievo, curve e Svizzera
invernale), montato in `<dati>/hub-icaro/carte` prima di installare.
**Mai provato**: lo scaricamento vero dal registro, l'Hub dietro l'ingresso (collegamento continuo di Socket.IO), il
login dall'Hub, ICARO Web che si arruola al TAK Server dello stack (`takserver.<dominio>:8446`, e il certificato che
quella porta presenta), il backup e il ripristino del suo database, lo spazio che occupano i backup di ICARO.

**Le versioni nuove dell'Hub di ICARO (`2.5.5`, 13/12/2026).** Mai provato con le immagini vere: la copia del database
è provata con un PostgreSQL vero (senza PostGIS), il resto con un registro, un Docker e un Hub finti. Passi su takit
lab, con l'Hub 0.3.0 installato e una versione più nuova pubblicata dal gestore:

1. "Aggiorna tutto". Dopo, l'Hub si reinstalla da solo (cambiano i suoi file `servizi/`: pochi secondi, le immagini
   restano) e parte da solo "Controlla gli aggiornamenti".
2. Pagina "Hub di ICARO". Atteso: "Disponibile la versione 0.3.x: prima dell'installazione si prova su una copia",
   con "Immagini corrette: prima dell'installazione si verificano su una copia dell'Hub". Altrimenti il motivo.
3. "Prova su una copia" (alcuni minuti: la prima volta scarica le immagini). Atteso: "✔ immagini scaricate e
   verificate", "✔ copia del database pronta", "✔ Hub di ICARO 0.3.x avviato sulla copia", "✔ stato, versione, login di
   questo server, pagina sulla privacy, pagine e collegamento continuo corretti", "✔ il lavoratore legge i suoi orari"
   e, in breve, compatibile. L'Hub in uso non si ferma.
4. "Aggiorna alla 0.3.x". Atteso: "✔ versione 0.3.x verificata su una copia su questo server", "✔ immagini già
   scaricate e verificate", "✔ database della versione 0.3.0 salvato".
5. Aprire ICARO ed entrare con il login; "Controlla l'Hub di ICARO".

Che cosa dice questa prova, che in sessione non si poteva sapere: se la copia del database con PostGIS vero si
carica; quanto tempo e quanta memoria servono alla prima partenza sulla copia; se le domande dello stack passano con
le pagine vere di ICARO. Se la prova risponde "non compatibile" per un motivo che non dipende da ICARO, "Ricontrolla"
e poi di nuovo "Prova su una copia".

**Il certificato TAK dell'Hub (`2.5.6`; nei due sensi con la `2.5.7` e la `2.5.8`, di nuovo in sola lettura dalla
`2.5.9`, 13/12/2026).** Dalla 0.3.1 ICARO Web dal computer mostra i dati TAK che l'Hub riceve con il suo certificato.
L'Hub legge soltanto. Provato con un TAK Server e un Hub finti; mai con quelli veri. Passi su takit lab, con un canale
che si può far vedere a tutti gli utenti di ICARO e un telefono che ne fa parte:

1. "Aggiorna tutto". L'Hub si reinstalla da solo (cambia un commento del suo file dei servizi).
2. Pagina "Hub di ICARO", "Certificato TAK dell'Hub": scegliere il canale e confermare. Atteso: "✔ L'Hub di ICARO è
   collegato al TAK Server e ascolta nel canale "..."" e "legge soltanto (non scrive)".
3. "Controlla l'Hub di ICARO". Atteso: "✔ collegato al TAK Server nei canali "..." (legge soltanto)".
4. Dal telefono: la sua posizione compare in ICARO Web aperto dal computer.

Che cosa dice questa prova, che in sessione non si poteva sapere: se la 0.3.2 legge il certificato dai tre file
(`client.pem`, `client.key`, `ca.pem`) come il codice del 7/12; se l'Hub mostra a tutti gli utenti quello che riceve
(entrare in ICARO Web con un utente di un'altra agenzia). Se il pulsante risponde "l'Hub non trova il certificato" dopo
"Aggiorna tutto": la 0.3.2 lo cerca altrove, da chiedere al gestore.

**Le pagine leggono carte e meteo (`2.6.1`, 14/12/2026).** Provato con le cartelle vere della preparazione e con il
controllo; mai con le pagine vere. Passi su takit lab:

1. "Aggiorna tutto". L'Hub si reinstalla da solo (cambia la preparazione delle cartelle).
2. "Controlla l'Hub di ICARO". Atteso: "✔ pagine: possono leggere carte e meteo".
3. In ICARO Web dal computer: i livelli meteo (pioggia, neve, vento, fulmini) si aprono.
4. "Diagnosi per il gestore di ICARO": nel registro delle pagine (`log-edge.txt`) niente "Permission denied"; i
   registri dei lavori di 200 righe al massimo.

**La diagnosi per il gestore e la 0.3.2 (`2.5.8`, 13/12/2026).** Provata con un Docker e un Hub finti. Passi su takit
lab:

1. "Aggiorna tutto". L'Hub si reinstalla da solo (cambia il suo file dei servizi: cartella `carte/maps`, nome `edge`).
2. Pagina "Hub di ICARO", "Diagnosi per il gestore di ICARO". Atteso: "✔ File pronto: icaro-diagnosi-...tgz (... KB)".
   Scaricarlo dalla pagina (una volta sola, entro 30 minuti) e inviarlo al gestore di ICARO.
3. Se compare "Disponibile la versione 0.3.2": "Prova su una copia", poi "Aggiorna alla 0.3.2".
4. Nella gestione di ICARO, con la 0.3.2: spariti "non è nel cron del Pi" e "Nginx Edge :81 down".

Che cosa dice questa prova, che in sessione non si poteva sapere: quanto è grande il file con i registri veri; se nei
registri veri resta qualcosa di riservato in una forma che le regole non riconoscono (si vede aprendo il file);
se la 0.3.2 trova le pagine con `ICARO_EDGE_URL` o con il nome `edge`; quando ci saranno le carte, se l'immagine delle
pagine della 0.3.2 serve davvero `/tiles/local-topo/`.

**La figura di ICARO nel login (`2.5.3`, 13/12/2026).** Dopo "Aggiorna tutto" l'Hub di ICARO si reinstalla da solo
(cambia `servizi/icaro.py`). Atteso nella pagina iniziale del login: ICARO con il riquadro scuro e il bordo arancio
delle altre applicazioni, e dentro curve di livello e un segnaposto arancio con due cerchi sotto la punta. Nel
risultato dell'installazione: "applicazione 'icaro' con l'icona dello stack" e "l'icona si scarica". Se compare ancora
l'icona di prima: ricarica la pagina; se resta, pagina del modulo, Manutenzione, "Aggiorna l'installazione".

## La Revisione degli interventi in laboratorio (modulo `revisione`, 4/12/2026)

Modulo aggiuntivo nuovo: una pagina (`revisione.<dominio>`, dietro al login, solo amministratori) che fa rivedere un
intervento su una mappa e una linea del tempo, con le chat. Legge il database del TAK Server con un utente di sola
lettura; gli interventi che si vogliono tenere si salvano dalla pagina e finiscono in `<dati>/revisione/interventi`
(nei backup). **Mai acceso su un server.**

**Dal 4/12 pomeriggio il programma vive nel suo repository** (`andrealorenzofiorini/After-action-review-`, pubblico,
AGPL-3.0, con le sue prove e le release fatte da GitHub quando le prove passano). Nello stack resta l'installazione:
`servizi/scarica.py` scarica `takit-revisione.tar.gz` della versione da installare, ne controlla l'impronta (quella
della release, e quella scritta in `servizi/versioni-provate.txt` o annotata la prima volta), legge i file uno per
uno senza estrarre l'archivio, controlla versione e patto (`FORMATO`), poi `prepara.sh` va avanti come prima. Le
versioni nuove le propone la console come per la rete radio (`prova/prova-versione.sh`). Per rilasciare: alzare
`VERSIONE` in `app/revisione.py` nel repository del modulo e pubblicare su `main`.

Passi:

1. "Aggiorna lo stack", poi Catalogo dei moduli, "Revisione degli interventi", "Installa".
   Atteso: "revisione 1.0.0 scaricata: e' quella provata con lo stack", "utente takit_revisione: può solo leggere posizioni, chat e canali", "il TAK Server scrive gli orari in ora
   universale", "Legge il database del TAK Server, in sola lettura".
2. "Apri la revisione". Senza telefoni collegati la pagina dice che il TAK Server non ha ancora posizioni: è giusto.
3. Con dei dati (un telefono, o un flusso di Node-RED che scrive posizioni): giorno, orario, "Carica", ▶.

Che cosa questa prova dice, che in sessione non si poteva sapere:

- **se il database del TAK Server 5.8 accetta l'utente dalla rete dello stack.** Nel sorgente pubblico 5.7 il file delle
  regole (`pg_hba.conf`) lascia entrare con la password qualunque utente da qualunque indirizzo; se il pacchetto 5.8
  hardened è più stretto, l'installazione si ferma con "non legge il database" e il motivo;
- **con che orologio il TAK Server scrive `servertime`** in `cot_router` (colonna senza fuso). L'installazione chiede
  l'ora al contenitore del TAK Server e la pagina ne tiene conto; se sulla linea del tempo gli orari delle posizioni
  sono spostati di ore rispetto a quelli delle chat (che hanno il fuso), l'ipotesi è sbagliata e va detto;
- che le tabelle del 5.8 siano ancora quelle lette sul sorgente 5.7 (`cot_router`, `cot_router_chat`, `groups`);
- che il server scarichi l'immagine `python:3.13-alpine` e la release del modulo da GitHub.

Provato in sessione: il programma contro un PostgreSQL 16 vero (presentazione con SCRAM e con md5, utente che non può
scrivere né leggere altre tabelle, canali con vettori da 64 e da 32768 bit, orologio spostato), la pagina in un
browser vero su schermo da computer e da telefono con le regole di sicurezza accese, Docker Compose che legge il
progetto. Le carte di fondo (OpenTopoMap, OpenStreetMap) le scarica il browser di chi guarda: in sessione non c'era
rete, quindi **le carte non le ho viste**.

### Prima installazione sul laboratorio vero (5/12/2026, mattina) e correzione `2.1.2`

Andrea ha installato la Revisione dalla console e ha incollato il registro (09:27).

**Visto funzionare sul server vero**: scarico della release 1.0.0 da GitHub con l'impronta provata; cartelle;
utente `takit_revisione` creato nel database del TAK Server 5.8 (il file SQL del pacchetto gira con `psql` nel
contenitore del database); orologio del TAK Server in ora universale (`date +%z` = `+0000`); immagine
`python:3.13-alpine` scaricata; la pagina risponde a `/api/salute` e anche a `/api/stato`.

**Fermato al controllo finale, per un errore dello stack**: in `servizi/comune.sh` il Python che legge lo stato era
scritto tra apici nella shell (`python3 -c '...'`), e un testo con l'apostrofo ("l'installazione") chiudeva l'apice.
Python si fermava con `SyntaxError`, e `dopo.sh` diceva "la pagina è accesa ma non legge il database del TAK Server"
senza averlo letto. L'apostrofo era entrato scritto come `'` in un comando della sessione di Claude, che lo
trasforma in un apostrofo vero. Nessuna prova eseguiva `dopo.sh` né `azioni/controlla.sh`.

**Non ancora visto**: se la pagina legge davvero il database (la risposta di `/api/stato` è arrivata, ma non è stata
letta).

**Corretto nella `2.1.2`**:
- `servizi/stato.py`, un file a parte, con codici d'uscita che distinguono il motivo: 0 tutto bene, 1 il database non
  si legge, 2 la pagina non risponde, 3 la pagina risponde in un modo che il controllo non capisce. `dopo.sh` e
  "Controlla la revisione" dicono il motivo vero;
- prove nuove: `ControlloFinale` (i due script contro una pagina finta: database letto, database rifiutato con un
  apostrofo nel motivo, nessuna posizione, orologio spostato, risposta strana, pagina ferma) e, a mano, i due script
  contro il programma vero della Revisione e un PostgreSQL vero, anche con il database spento a metà;
- regola per tutto il repository (`RegoleDegliScript`): ogni pezzo di Python tra apici in uno script della shell,
  ritagliato come lo ritaglia la shell, deve essere Python valido. Gli altri 11 pezzi dello stack lo sono;
- "Spazio occupato" dice "meno di 1 MB" invece di "1 MB" quando non c'è niente.

**Come si rimette sul laboratorio**: "Aggiorna lo stack". Il modulo non ha le impronte dei suoi file (si annotano
solo a installazione finita): `motore.py sistema` le ricostruisce con git all'ora dell'installazione, dopo
l'aggiornamento `comune.sh` è diverso e la console rifà da sola l'installazione della Revisione. Se dopo qualche
minuto la pagina del modulo mostra ancora l'errore di stamattina: Manutenzione, "Aggiorna l'installazione".

Lezione: uno script che nessuna prova esegue non è provato. Il messaggio di un controllo deve dire il motivo che ha
visto, non quello che si immagina.

### Seconda installazione, riuscita (5/12/2026, 09:49, stack `2.1.2`, modulo 1.0.0)

Dal registro incollato da Andrea dopo "Aggiorna lo stack": installazione finita, "Legge il database del TAK Server, in
sola lettura. Canali: 2", posizioni dal 17/11/2026 02:10 al 27/11/2026 13:40 (ora italiana), interventi salvati 0.

- **Il database del 5.8 hardened accetta l'utente di sola lettura dalla rete dello stack** (nome `tak-database`), e le
  tre tabelle sono quelle lette sul sorgente 5.7.
- Orari: l'ultima riga (27/11 13:40 italiane, 12:40 UTC) coincide con l'ultimo "Riavvia" del TAK Server di quel giorno
  scritto in questo diario. Indizio che leggere `servertime` come ora universale sia giusto; non e' ancora una prova
  con posizioni e chat insieme.
- **Non ancora visti**: la pagina con tracce e chat vere (quella settimana nessun telefono era collegato), e le
  carte di fondo. Chiesto ad Andrea; nessun riscontro fino all'11/12.

### La figura nel login (`2.4.3`) e la Revisione 1.1.0 (11/12/2026)

- Andrea: "bisogna aggiornare l'icona che viene mostrata in authentik perche' non e' nello stesso stile delle altre".
  Mancava del tutto: la pagina compariva con le iniziali. Aggiunta `marca/icone/revisione.svg` e la riga in
  `ICONE_DELLE_PAGINE` (`2.4.3`); una prova nuova pretende una figura per ogni pagina dietro al login.
  **Da vedere sul laboratorio**: dopo "Aggiorna lo stack", entro qualche minuto, nella pagina iniziale del login.
- Alla domanda "hai altri miglioramenti?" proposti cinque punti; Andrea: "Procedi con 1, 2, 3 e 4". Fatti nel
  repository del modulo, **Revisione 1.1.0** (release dell'11/12, impronta `91cf9505...55784`, uguale a quella del
  pacchetto rifatto in sessione; scaricata e accettata da `servizi/scarica.py`):
  1. pagina nei colori del marchio (ardesia e arancio) e iconcina nello stile delle altre;
  2. prove `PattoConLoStack`: fissano i dati di `/api/salute` e `/api/stato` che `servizi/stato.py` legge;
  3. forme disegnate sulla mappa (zone, rettangoli, cerchi, linee, percorsi), anche nel KMZ e nel verbale;
  4. linea del tempo che si ingrandisce fino a due minuti, con la striscia d'insieme per spostarsi.
- Nello stack non cambia niente: il patto (`FORMATO`) resta 1, e dal 4/12 le versioni dei moduli non si alzano a mano.
  **Sul laboratorio**: Sistema, "Controlla gli aggiornamenti"; la console propone "Revisione degli interventi 1.1.0";
  "Aggiorna". Atteso nel risultato: "revisione 1.1.0 scaricata e controllata con la sua release".
- Provato in sessione: prove del modulo con PostgreSQL vero, pagina in un browser vero su computer e telefono.
  **Non provato**: forme disegnate da un telefono vero (sono lette come le scrive ATAK secondo quanto si sa del
  formato; per le ellissi `major` e `minor` sono presi come semiassi, da confermare), carte di fondo, dati veri.
- Non fatto (punto 5): il repository si chiama ancora `After-action-review-`, con il trattino in fondo.

### La pagina che non si apre dopo l'aggiornamento alla 1.1.0, e l'orario delle posizioni (12/12/2026, `2.4.6` e 1.1.1)

Andrea ha aggiornato la Revisione alla 1.1.0 dalla console (19:16) e ha incollato il registro del modulo: la pagina
rispondeva `{"errore":"errore non previsto nella pagina della revisione: guarda il registro del modulo"}`, e nel
registro c'era `FileNotFoundError: [Errno 2] No such file or directory: '/app/pagina.html'`, mentre `/api/salute` e
`/api/stato` rispondevano 200.

**Causa, errore dello stack dalla prima installazione (4/12)**: `servizi/prepara.sh` toglieva la cartella del programma
(`rm -rf <dati>/revisione/programma`) e ci metteva quella nuova (`mv`). Il contenitore, acceso, continua a vedere la
cartella che c'era quando e' partito: tolta, la vede cancellata e vuota. Il programma vecchio, gia' in memoria,
continuava a rispondere ai controlli; ogni file letto a richiesta (la pagina) mancava. `docker compose up -d` non rifa'
un contenitore se il suo file dei servizi non cambia, e la versione non c'era scritta. Quindi l'aggiornamento ha detto
"fatto" con la 1.0.0 ancora in memoria, e il controllo finale ("risponde la versione 1.0.0", "legge il database") non
ha visto niente di strano: non apriva la pagina e non confrontava la versione con quella installata. Lo stesso era
successo con la reinstallazione del 5/12 alle 09:49 (fino al primo riavvio del contenitore, se c'e' stato).

**Riprodotto in sessione con il kernel vero**: il programma vero in uno spazio di montaggi suo (`unshare -m`, cartella
montata in sola lettura come fa Docker), poi le righe di `prepara.sh` della 2.4.5: pagina 500 con lo stesso
`FileNotFoundError`, `/api/salute` con la versione di prima; dopo un riavvio, pagina 200 e versione nuova.

**Corretto nella `2.4.6`**:
- `prepara.sh` aggiorna i file dentro la cartella, uno per uno (copia accanto e `mv` sul nome), toglie quelli che la
  versione non ha, e non toglie mai la cartella;
- `compose.yaml`: `REVISIONE_VERSIONE` tra le variabili del contenitore (il programma non la legge): cambiata la
  versione, Docker rifa' il contenitore;
- `dopo.sh` chiede a `stato.py pronta` se risponde la versione installata e se la pagina si apre; se no fa ripartire il
  contenitore una volta, e se non basta si ferma con il motivo. "Controlla la revisione" dice lo stesso (codici 4 e 5);
- il controllo di ogni cinque minuti apre `/` invece di `/api/salute`: una pagina che non si apre rende il modulo
  fermo, e la guardia lo fa ripartire.

**Provato da capo a fondo in sessione**: release vere scaricate da GitHub, PostgreSQL vero, il "contenitore" con il
montaggio vero e un Docker finto che lo fa ripartire. Con gli script della 2.4.5 si rifa' lo stato del laboratorio
(aggiornamento "riuscito", pagina 500); con quelli nuovi la reinstallazione dopo "Aggiorna lo stack" se ne accorge e lo
fa ripartire (anche nel caso peggiore, senza che Docker rifaccia il contenitore), l'aggiornamento alla 1.1.1 lo stesso,
e una reinstallazione della stessa versione non fa ripartire niente; la cartella e' sempre la stessa (stesso inode).

**Secondo errore, trovato cercando il primo (mio, del 4/12)**: avevo letto lo schema del TAK Server solo nella V7, dove
`cot_router.servertime` non ha il fuso. Dalla V8 (2015) ce l'ha, e lo scrive il database (`now()`). La Revisione
confrontava `servertime` con un orario senza fuso, che PostgreSQL legge con il fuso del database: il database del TAK
Server ha l'orologio di New York (i suoi registri sono in EST), quindi la finestra delle posizioni cadeva cinque ore
dopo quella chiesta, mentre le chat (confrontate con istanti) erano giuste. Con la tabella fatta come quella vera e il
database di prova a New York, le prove della 1.1.0 non trovavano nessuna posizione. **Revisione 1.1.1** (impronta
`c76a2e60...d910f`, uguale a quella rifatta in sessione): domande con istanti, sessione e ruolo in ora universale,
`fuso_del_tak` sempre 0. Lo stack (`2.4.6`) non chiede piu' l'ora al TAK Server e toglie `impostazioni.json`.

**Sul laboratorio**: "Aggiorna lo stack" (la console rifa' da sola l'installazione della Revisione, e la pagina si
apre con la 1.1.0), poi Sistema, "Controlla gli aggiornamenti", "Aggiorna" sulla Revisione (1.1.1). Atteso alla fine:
"Risponde la versione 1.1.1 e la pagina si apre". **Ancora da vedere**: le carte di fondo, e posizioni e chat vere
nella stessa finestra.

Lezione: un controllo che guarda solo le risposte del programma non dice che la pagina si apre. E una cartella montata
in un contenitore non si toglie mai: si aggiorna dentro.

## La rete radio nei due sensi in laboratorio (`2.1.3` e mesh2tak 1.29.0, dal 5/12/2026)

Mai provata con macchine vere: questa e' la prima prova. Il server takit e il gateway di casa non si toccano (il
gateway di casa lavora per takit; al laboratorio manda solo una copia, quindi li' va in un senso solo).
Serve un Raspberry di prova con la sua radio, la cui rete principale sia il laboratorio.

1. Riepilogo, "Aggiorna tutto": lo stack passa alla `2.1.3`. Se la rete radio propone "Aggiorna alla 1.29.0",
   premilo (serve almeno la 1.28.0; la 1.29.0 avvisa anche quando scade il certificato dei convertitori). Atteso in
   cima alla pagina della rete: mesh2tak 1.29.0.
2. Rete radio, "Certificato per i gateway in ascolto": scrivi il canale del TAK Server del laboratorio in cui devono
   comparire le radio. Va premuto anche se l'avevi gia' premuto prima della `2.1.3`. Atteso: "scrive e legge nel
   solo canale".
3. Sul Raspberry di prova (Raspberry Pi OS appena installato, radio collegata, cavo di rete):
   `wget https://github.com/andrealorenzofiorini/mesh2tak/releases/latest/download/installa-ponte-meshtastic.sh`
   e poi `sudo bash installa-ponte-meshtastic.sh`. Non chiede il pacchetto del TAK Server. Chiede il canale della
   squadra e la sua chiave (non si vede mentre la scrivi), il nome del gateway e l'indirizzo della pagina della rete:
   `https://meshtastic.lab.takit.org`.
4. Pagina della rete del laboratorio: compare la richiesta, con scritto "Chiede che i suoi dati li converta questo
   server", e il codice di controllo (lo stesso di `sudo mesh2tak-accesso` sul Raspberry). "Approva". La prima volta
   il server scarica le librerie del convertitore: un paio di minuti.
5. Atteso sulla scheda del gateway: la riga del TAK Server dice "collegato (converte il server, ...)".
6. Dal campo al TAK Server: una radio della squadra accesa compare sulla mappa di un telefono collegato al
   laboratorio (ATAK o iTAK), nel canale del punto 2.
7. Dal TAK Server al campo: da quel telefono una chat a tutti. Atteso: arriva al telefono collegato alla radio (app
   Meshtastic con il plugin ATAK, o app ICARO); nei contatori della scheda sale il numero "alle radio".

Se qualcosa non torna: Rete radio, "Mostra il registro", e sul Raspberry `sudo journalctl -u mesh2tak -n 50`.
Per tornare indietro su quel gateway: scheda, "Gestisci il Raspberry", "Chi converte per il TAK Server i dati delle
radio", "Questo Raspberry, con il suo certificato" (il certificato si carica nella stessa finestra, "Certificato del
TAK Server").

## I canali scelti da un elenco (`2.4.0`, dal 9/12/2026)

Da provare su takit lab dopo l'aggiornamento:

1. Riepilogo, "Aggiorna tutto". Aspetta cinque minuti (il primo giro di guardia rilegge i canali).
2. Rete radio, "Certificato per i gateway in ascolto". Atteso: una casella per ogni gruppo `tak_` del portale, con
   il nome senza `tak_`; niente di segnato la prima volta. Segna il canale di sempre e premi "Procedi". Atteso: come
   prima, "scrive e legge nel solo canale".
3. Riapri il pulsante: atteso il canale di prima gia' segnato.
4. **Piu' canali (mai provato con un TAK Server vero)**: segnane due e premi. Atteso: "scrive e legge nei soli
   canali ...". Se invece dice "il TAK Server non l'ha registrato", i canali di prima sono rimasti: segnalo, e intanto
   si usa un canale solo.
5. Nel portale crea un gruppo nuovo: entro cinque minuti compare tra le caselle.

## APRS in laboratorio (modulo `aprs`, `2.6.0`, dal 14/12/2026)

Modulo aggiuntivo nuovo: le posizioni APRS delle stazioni di altre organizzazioni sulla mappa TAK, ciascuna
organizzazione nel proprio canale, da un elenco di nominativi. Solo ricezione, da APRS-IS. Il programma è `aprs2tak`
(repository pubblico `andrealorenzofiorini/aprs2tak`, AGPL-3.0), che funziona anche da solo fuori dallo stack; qui c'è
l'installazione (`servizi/installa.py`: release da GitHub, impronta controllata, 1.0.0 scritta in
`servizi/versioni-provate.txt`) e i pulsanti che creano i certificati delle organizzazioni. **Mai acceso su un server.**

Passi:

1. "Aggiorna lo stack", poi Catalogo dei moduli, "APRS (aprs2tak)", "Installa".
   Atteso: "aprs2tak 1.0.0 scaricato: è quello provato con lo stack", poi "aprs2tak 1.0.0 installato nello stack takit".
2. "Apri la pagina APRS". Atteso: pagina con i colori della console, "Nessuna organizzazione attiva", nessuna richiesta
   di password (basta il login dello stack).
3. Nella pagina, "Aggiungi un'organizzazione": un nome di prova, un canale (l'elenco propone i canali del portale),
   uno o due nominativi di stazioni APRS attive in zona (per esempio quelli di un ripetitore o di un iGate, visibili su
   aprs.fi). Atteso entro un minuto: sotto "Operazioni recenti" la console crea il certificato ("Certificati delle
   organizzazioni pronti: 1"), la scheda dell'organizzazione passa a "Funziona" e "TAK Server: Collegato".
4. Su un telefono in quel canale: le stazioni compaiono sulla mappa quando trasmettono, con nome, nominativo, direzione
   e velocità. Nelle app che gestiscono i canali (ATAK), disattivando il canale spariscono e riattivandolo ricompaiono.
5. Nella console: "Controlla APRS" (organizzazioni, nominativi, collegamenti); "Aggiungi un'organizzazione" con un
   secondo canale; "Rimuovi un'organizzazione". Nella pagina del TAK Server, "Revoca l'accesso a un programma" mostra
   i programmi `aprs-<codice>`.
6. "Collaudo": la riga di APRS deve essere superata.

Che cosa questa prova dice, che in sessione non si poteva sapere:

- **che il TAK Server 5.8 consegni ai telefoni del canale le posizioni scritte da un certificato in sola scrittura
  (`certmod -ig`)**: in sessione il TAK Server era finto. Se le posizioni non arrivano, il certificato registrato in
  scrittura e lettura (`-g`) è la prova successiva;
- che il server raggiunga APRS-IS (`euro.aprs2.net`, porta 14580 in uscita) e GitHub per la release;
- che i simboli APRS diventino le figure giuste in ATAK e iTAK;
- che la pagina chieda e mostri i canali del portale (copiati dall'elenco che la console aggiorna ogni cinque minuti).

Provato in sessione: il programma con un APRS-IS e un TAK Server finti (TLS con certificato del client), il parser sugli
esempi della specifica APRS 1.0.1 (posizioni normali, compresse, Mic-E, oggetti, frasi GPS), la pagina in un browser
vero su computer e telefono, l'installazione nei due modi in una cartella di prova, l'aggiornamento da una release
finta, i pulsanti dello stack con openssl vero e Docker finto, e un pulsante dello stack con aprs2tak vero.
