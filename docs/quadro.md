# Quadro dei moduli

Questo file è scritto da `strumenti/controlla.py --scrivi-quadro` a partire dalle schede in `moduli/` e dai profili in `profili/`. Non va modificato a mano.

## Moduli

| Modulo | Cosa fa | Oggi lo fornisce | Viene da | Stato nello stack |
|---|---|---|---|---|
| Accesso al server (`accesso-server`) | Come si entra nel server dal terminale (SSH), per i lavori che la console non fa. Qui si accende il blocco dei tentativi, che ferma chi prova a indovinare la password, e si creano le chiavi che possono prenderne il posto. Riguarda l'amministratore del server (root). | nessuno | takit-stack | in-lavorazione |
| Carte offline (`carte-offline`) | Prepara e distribuisce pacchetti di carte per zona, da usare dove non c'è rete. | nessuno | takit-stack | previsto |
| Collegamento (`collegamento`) | Rende raggiungibile da internet una macchina che da sola non lo è: dietro un router, dietro Starlink, dietro la rete di un operatore cellulare, o che si sposta. La macchina apre un tunnel cifrato verso un relay, una macchinetta in affitto con un indirizzo pubblico fisso, che le gira tutto quello che arriva. Dove c'è già un indirizzo pubblico non serve. | nessuno | takit-stack | in-lavorazione |
| Backup (`copie`) | Ogni notte copia i dati di tutti i moduli (utenti, certificati, database), li cifra e li mette al sicuro, anche fuori dal server. Se a una copia manca qualcosa lo dice con un'email. La chiave che cifra le copie va conservata anche fuori dal server: senza, non si riaprono. | takit | takit-stack | in-lavorazione |
| Federazione (`federazione`) | Collega questo TAK Server ad altri server TAK (un nodo da campo, un'altra stazione, un altro ente): i canali scelti passano da un server all'altro, nelle due direzioni o in una sola. È la federazione del TAK Server, versione 2, sulla porta 9001. | nessuno | takit-stack | in-lavorazione |
| Flussi di dati (Node-RED) (`flussi`) | Node-RED: flussi disegnati dalla sua pagina per portare sulla mappa i dati di altri sistemi, o i dati della mappa altrove. | infra-TAK | Node-RED | in-lavorazione |
| Hub di ICARO (`hub-icaro`) | La parte server di ICARO (carte, meteo, pianificazione, ICARO Web) su questo stesso server, al posto dell'Hub che gira altrove. Lo stack scarica una versione precisa dal repository del gestore di ICARO, la costruisce, le dà il login unico e la mette nei backup. Il codice di ICARO resta del suo gestore: qui non ce n'è. | esterno | ICARO | in-lavorazione |
| ICARO (`icaro`) | Carte, meteo e pianificazione per gli interventi, con l'app dei volontari. L'Hub è di un altro gestore e gira altrove: lo stack lo fa entrare con il login unico (icona, chi entra, ruoli e attributi di TAK Portal) e prepara i codici per l'Hub. | takit | takit-stack | in-lavorazione |
| Login unico (Authentik) (`identita`) | Utenti, gruppi e login unico per tutte le pagine. Da qui il TAK Server legge chi può entrare e in quali canali. | infra-TAK | authentik | in-lavorazione |
| Ingresso (Caddy) (`ingresso`) | La porta d'ingresso di tutte le pagine: riceve le richieste https, tiene i certificati e le passa al modulo giusto. | infra-TAK | Caddy | in-lavorazione |
| TAK Server (`nucleo-tak`) | Il server TAK ufficiale con il suo database: riceve e distribuisce posizioni, chat e oggetti, firma i certificati dei dispositivi. | infra-TAK | TAK Server | in-lavorazione |
| Portale di arruolamento (TAK Portal) (`portale`) | Dove un volontario chiede l'accesso, un responsabile lo approva e arriva il QR. Gestisce utenti, gruppi, agenzie e nominativi: è l'unico posto da cui si creano. | infra-TAK | TAK Portal | in-lavorazione |
| Posta di servizio (`posta`) | Gli avvisi dello stack mandati direttamente al fornitore di posta, senza passare da altri programmi del server: un modulo che non risponde o torna a posto, un rimedio che lo stack ha premuto da solo, il giro di notte quando ha qualcosa da dire, una copia da guardare, gli aggiornamenti usciti. Con la stessa posta il login manda le email di "Password dimenticata?" e il portale le sue (Locate, l'email ai nuovi utenti, le richieste di accesso). | infra-TAK | takit-stack | in-lavorazione |
| Rete radio (mesh2tak) (`rete-radio`) | Porta sulla mappa TAK le radio LoRa (Meshtastic) attraverso i gateway su Raspberry, e ne gestisce la rete da una pagina: gateway, radio della squadra, copertura, avvisi. | takit | mesh2tak | in-lavorazione |
| Revisione degli interventi (`revisione`) | Fa rivedere un intervento finito: su una mappa e una linea del tempo, chi era dove e che cosa si è scritto in chat. Legge il database del TAK Server senza poterlo cambiare e conserva gli interventi che si sceglie di salvare. | nessuno | After action review (takit) | in-lavorazione |
| Sistema (`sistema`) | Il server e lo stack nel loro insieme: aggiornare lo stack, riavviare il server, preparare un rapporto per l'assistenza. Quello che riguarda un solo modulo sta nella pagina di quel modulo. | takit | takit-stack | in-lavorazione |
| Sorveglianza (`sorveglianza`) | Ogni cinque minuti misura se i moduli rispondono, come dice la scheda di ciascuno, e controlla il server: disco, memoria, rete, contenitori, riavvii, orologio. Dove la posta è in uso manda un'email quando qualcosa si guasta e quando torna. Quello che sa riparare da sola lo ripara, al massimo tre volte in un giorno. Un modulo nuovo viene sorvegliato da solo. | takit | takit-stack | in-lavorazione |
| Video (MediaMTX) (`video`) | Riceve e distribuisce video in diretta, per esempio quello di un drone. | infra-TAK | MediaMTX | previsto |

## Chi offre e chi usa ogni interfaccia

| Interfaccia | A cosa serve | La offre | La usa |
|---|---|---|---|
| Pagina dietro il login (`accesso-protetto`) | Mette una pagina dietro il login unico: chi non è entrato viene mandato al login, e alla pagina arrivano il nome e i gruppi di chi è entrato. Una pagina può lasciare aperti alcuni percorsi a chi non è entrato. | identita | flussi, portale, rete-radio, revisione, sistema, carte-offline (se c'è) |
| Archivio esterno (`archivio-s3`) | Archivio fuori dal server per le copie di sicurezza (oggi Cloudflare R2). | servizio esterno | copie |
| Portale di arruolamento (`arruolamento-utenti`) | Richiesta di accesso, approvazione, agenzie, QR di arruolamento e delle preferenze, nominativo calcolato. | portale | hub-icaro, icaro |
| Pacchetti di carte offline (`carte-pacchetti`) | Pacchetti di carte per zona, da scaricare e usare senza rete. | carte-offline | nessuno |
| Pubblicazione HTTPS (`https`) | Pubblica una pagina o un servizio su un indirizzo https con un certificato valido. | ingresso | carte-offline, flussi, hub-icaro, identita, portale, rete-radio, revisione, sistema, video |
| Gestione di utenti e applicazioni (`identita-gestione`) | Interfaccia per creare e cambiare utenti, gruppi, applicazioni e regole di accesso del login unico. Chi la offre risponde, dentro lo stack, a http://identita-server:9000 (su questo server: 127.0.0.1:9000) e accetta come chiave di amministratore il segreto IDENTITA_TOKEN_GESTIONE, che appartiene all'utente di servizio adm_takit-gestione. | identita | hub-icaro, icaro, portale, sistema |
| Elenco di utenti e gruppi (LDAP) (`ldap`) | Elenco di utenti e gruppi letto dal TAK Server. I gruppi che iniziano con tak_ diventano canali. Chi lo offre risponde, dentro lo stack, al nome takit-elenco sulla porta 3389, con radice dc=takldap (utenti in ou=users, gruppi in ou=groups) e l'utente di servizio cn=adm_ldapservice, la cui password è il segreto LDAP_SERVIZIO_PASSWORD. | identita | nucleo-tak, video (se c'è) |
| Login unico (OpenID Connect) (`oidc`) | Un programma chiede al login unico chi è l'utente e riceve nome, gruppi e attributi. | identita | hub-icaro, icaro |
| Invio di email (`posta`) | Un modulo consegna un'email (avvisi, inviti) senza sapere quale fornitore la spedisce. | posta | copie (se c'è), identita (se c'è), portale (se c'è), rete-radio (se c'è), sorveglianza (se c'è) |
| Fornitore di posta (`smtp-esterno`) | Servizio esterno che spedisce davvero le email (oggi Brevo). | servizio esterno | posta |
| API del TAK Server (`tak-api`) | API del TAK Server con certificato del client (porta 8443): canali, pacchetti dati, missioni, certificati. Chi la offre risponde, dentro lo stack, al suo nome pubblico takserver.<dominio> sulla porta 8443, e lascia in <dati>/nucleo-tak/per-i-servizi/ un certificato di amministratore per gli altri moduli (takit-servizi.p12, la cui password è il segreto TAK_SERVIZI_PASSWORD) e le autorità con cui riconoscere il server (ca.pem). | nucleo-tak | federazione, hub-icaro, portale |
| Archivio del TAK Server in sola lettura (`tak-archivio`) | Il database in cui il TAK Server tiene posizioni, oggetti e chat, per chi deve solo rileggerli. Chi la offre risponde, dentro lo stack, al nome tak-database sulla porta 5432 (database cot); chi la usa si crea da solo un utente che può soltanto leggere le tabelle che gli servono, e non scrive mai. | nucleo-tak | revisione |
| Arruolamento dei dispositivi (`tak-arruolamento`) | Un dispositivo ottiene il proprio certificato con nome utente e password (porta 8446). | nucleo-tak | hub-icaro, portale, fuori dallo stack |
| Flusso dei dati TAK (`tak-dati`) | Collegamento TAK cifrato con certificato del client (porta 8089): posizioni, chat, oggetti. | nucleo-tak | flussi, hub-icaro, rete-radio |
| Federazione tra server TAK (`tak-federazione`) | Due server TAK si scambiano i dati dei canali scelti quando sono collegati tra loro: federazione versione 2 del TAK Server, porta 9001, con certificato da tutte e due le parti. Ognuno si fida delle autorita' dell'altro in un deposito suo (fed-truststore.jks); uno solo dei due si collega all'altro, con il nome scritto nel suo certificato. | federazione | fuori dallo stack |
| Video in diretta (`video-rtsp`) | Ricezione e distribuzione di flussi video (RTSP). | video | nessuno |

## Profili

### Nodo da campo (`campo`, bozza)

Una valigetta con un piccolo computer: TAK completo attorno al posto di comando anche senza internet, radio LoRa per chi è lontano, carte offline. Quando c'è un'uscita su internet si riallinea con il server centrale.

Moduli: ingresso, identita, nucleo-tak, sistema, accesso-server, rete-radio, carte-offline, federazione.

Domande aperte:

- Login sul nodo: Authentik completo, oppure un elenco utenti più leggero copiato dal centrale?
- Come entrano i volontari già arruolati sul centrale: stesso certificato (stessa CA) o nuovo arruolamento sul nodo?
- TAK Server ufficiale anche qui (serve un computer con parecchia memoria) o un server più leggero?
- Che computer: mini PC o Raspberry Pi 5?
- Avvisi senza internet: come avverte il nodo se qualcosa si rompe?

### Server centrale (`centrale`, previsto)

Lo stack completo su un server sempre collegato a internet. Corrisponde a quello che oggi fa il server takit con infra-TAK e i programmi di takit.

Moduli necessari: ingresso, identita, nucleo-tak, portale, sistema, sorveglianza, accesso-server.

Moduli aggiuntivi (si installano su richiesta e si possono togliere): copie, posta, rete-radio, icaro, hub-icaro, flussi, federazione, collegamento, revisione.

Servizi esterni: smtp-esterno, archivio-s3.

Domande aperte:

- Il modulo video serve davvero? Dipende dall'uso dei droni.

## Da guardare

- hub-icaro: licenza da verificare
- video: non e' in nessun profilo
- interfaccia 'carte-pacchetti': nessun modulo la usa ancora
- interfaccia 'video-rtsp': nessun modulo la usa ancora
