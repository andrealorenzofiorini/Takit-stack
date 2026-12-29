# Quadro dei moduli

Questo file è scritto da `strumenti/controlla.py --scrivi-quadro` a partire dalle schede in `moduli/` e dai profili in `profili/`. Non va modificato a mano.

## Moduli

| Modulo | Cosa fa | Viene da | Stato nello stack |
|---|---|---|---|
| Accesso al server (`accesso-server`) | Accesso al server dal terminale (SSH), per le operazioni che la console non esegue. Da qui si attiva il blocco dei tentativi, che ferma chi prova a indovinare la password, e si creano le chiavi che possono sostituirla. Riguarda l'amministratore del server (root). | takit-stack | in-lavorazione |
| APRS (aprs2tak) (`aprs`) | Porta sulla mappa TAK le posizioni APRS delle stazioni di altre organizzazioni (sezioni di radioamatori, protezione civile), ciascuna nel proprio canale, da un elenco di nominativi. Solo ricezione, da internet (APRS-IS): non trasmette nulla. | aprs2tak | in-lavorazione |
| Assistente (connettore per Claude) (`assistente`) | Un connettore che permette a Claude di leggere lo stato del server per conto di un amministratore: moduli, sorveglianza, risultati delle operazioni, memoria e disco. Può eseguire solo pulsanti di lettura, come i controlli dei moduli e il rapporto per l'assistenza, e non modifica nulla. Si collega dal login unico con il codice dal telefono, solo per gli amministratori; ogni richiesta resta nel registro. I dati letti vengono inviati a Claude (Anthropic). | takit-stack | in-lavorazione |
| Carte offline (`carte-offline`) | Prepara e distribuisce pacchetti di carte per zona, da usare dove non c'è rete. | takit-stack | previsto |
| Collegamento (`collegamento`) | Rende raggiungibile da internet una macchina che altrimenti non lo è: dietro un router, dietro Starlink, dietro la rete di un operatore cellulare, oppure in movimento. La macchina apre un tunnel cifrato verso un relay, un piccolo server in affitto con un indirizzo pubblico fisso, che le inoltra tutto il traffico in arrivo. Non serve dove c'è già un indirizzo pubblico. | takit-stack | in-lavorazione |
| Backup (`copie`) | Ogni notte esegue il backup dei dati di tutti i moduli (utenti, certificati, database), lo cifra e lo conserva, anche fuori dal server. Se un backup è incompleto invia un'email. La chiave di cifratura dei backup va conservata anche fuori dal server: senza, i backup non si possono aprire. | takit-stack | in-lavorazione |
| Federazione (`federazione`) | Collega questo TAK Server ad altri server TAK (un nodo da campo, un'altra stazione, un altro ente): i canali scelti passano da un server all'altro, nelle due direzioni o in una sola. È la federazione del TAK Server, versione 2, sulla porta 9001. | takit-stack | in-lavorazione |
| Flussi di dati (Node-RED) (`flussi`) | Node-RED: flussi disegnati dalla sua pagina per portare sulla mappa i dati di altri sistemi, o i dati della mappa altrove. | Node-RED | in-lavorazione |
| Hub di ICARO (`hub-icaro`) | La parte server di ICARO (carte, meteo, pianificazione, ICARO Web) su questo server. Lo stack scarica dal registro del gestore di ICARO le immagini di una versione rilasciata e le verifica, collega l'Hub al login unico e lo include nei backup. ICARO resta del suo gestore: lo stack non contiene il suo codice. | ICARO | in-lavorazione |
| Login unico (Authentik) (`identita`) | Utenti, gruppi e login unico per tutte le pagine. Da qui il TAK Server legge chi può entrare e in quali canali. | authentik | in-lavorazione |
| Ingresso (Caddy) (`ingresso`) | La porta d'ingresso di tutte le pagine: riceve le richieste https, gestisce i certificati e inoltra ogni richiesta al modulo corretto. | Caddy | in-lavorazione |
| TAK Server (`nucleo-tak`) | Il server TAK ufficiale con il suo database: riceve e distribuisce posizioni, chat e oggetti, firma i certificati dei dispositivi. | TAK Server | in-lavorazione |
| Portale di arruolamento (TAK Portal) (`portale`) | Il volontario richiede l'accesso, un responsabile lo approva e il volontario riceve il QR. Gestisce utenti, gruppi, agenzie e nominativi: è l'unico punto da cui si creano. | TAK Portal | in-lavorazione |
| Posta di servizio (`posta`) | Gli avvisi dello stack inviati direttamente al fornitore di posta, senza passare da altri programmi del server: un modulo che non risponde o torna a funzionare, un ripristino eseguito automaticamente, le operazioni notturne quando c'è qualcosa da segnalare, un backup da verificare, gli aggiornamenti disponibili. Con la stessa posta il login invia le email di "Password dimenticata?" e il portale le sue (Locate, l'email ai nuovi utenti, le richieste di accesso). | takit-stack | in-lavorazione |
| Rete radio (mesh2tak) (`rete-radio`) | Porta sulla mappa TAK le radio LoRa (Meshtastic) attraverso i gateway su Raspberry, e ne gestisce la rete da una pagina: gateway, radio della squadra, copertura, avvisi. | mesh2tak | in-lavorazione |
| Revisione degli interventi (`revisione`) | Consente di rivedere un intervento concluso: su una mappa e una linea del tempo, la posizione di ciascuno e i messaggi in chat. Legge il database del TAK Server senza poterlo modificare e conserva gli interventi che si sceglie di salvare. | After action review (takit) | in-lavorazione |
| Sistema (`sistema`) | Il server e lo stack nel loro insieme: aggiornamento dello stack, riavvio del server, rapporto per l'assistenza. Le operazioni su un singolo modulo sono nella pagina di quel modulo. | takit-stack | in-lavorazione |
| Sorveglianza (`sorveglianza`) | Ogni cinque minuti verifica che i moduli rispondano, secondo la scheda di ciascuno, e controlla il server: disco, memoria, rete, contenitori, riavvii, orologio. Dove la posta è in uso invia un'email quando qualcosa si guasta e quando torna a funzionare. Ripristina automaticamente ciò che può, al massimo tre volte al giorno. Un nuovo modulo viene sorvegliato automaticamente. | takit-stack | in-lavorazione |
| Video (MediaMTX) (`video`) | Riceve e distribuisce video in diretta, per esempio quello di un drone. | MediaMTX | previsto |
| Voce (Mumble) (`voce`) | Un server Mumble per parlare a gruppi dal telefono, tenendo premuto un tasto, come con una radio. Si entra con l'account del portale e si parla nei canali TAK assegnati. La voce passa da internet: dove non c'è copertura dati non funziona, e non sostituisce le radio. | Mumble | in-lavorazione |

## Chi offre e chi usa ogni interfaccia

| Interfaccia | A cosa serve | La offre | La usa |
|---|---|---|---|
| Pagina dietro il login (`accesso-protetto`) | Mette una pagina dietro il login unico: chi non è entrato viene mandato al login, e alla pagina arrivano il nome e i gruppi di chi è entrato. Una pagina può lasciare aperti alcuni percorsi a chi non è entrato. | identita | aprs, flussi, portale, rete-radio, revisione, sistema, carte-offline (se c'è) |
| Archivio esterno (`archivio-s3`) | Archivio fuori dal server per le copie di sicurezza (oggi Cloudflare R2). | servizio esterno | copie |
| Portale di arruolamento (`arruolamento-utenti`) | Richiesta di accesso, approvazione, agenzie, QR di arruolamento e delle preferenze, nominativo calcolato. | portale | hub-icaro |
| Pacchetti di carte offline (`carte-pacchetti`) | Pacchetti di carte per zona, da scaricare e usare senza rete. | carte-offline | nessuno |
| Pubblicazione HTTPS (`https`) | Pubblica una pagina o un servizio su un indirizzo https con un certificato valido. | ingresso | aprs, assistente, carte-offline, flussi, hub-icaro, identita, portale, rete-radio, revisione, sistema, video, voce |
| Gestione di utenti e applicazioni (`identita-gestione`) | Interfaccia per creare e cambiare utenti, gruppi, applicazioni e regole di accesso del login unico. Chi la offre risponde, dentro lo stack, a http://identita-server:9000 (su questo server: 127.0.0.1:9000) e accetta come chiave di amministratore il segreto IDENTITA_TOKEN_GESTIONE, che appartiene all'utente di servizio adm_takit-gestione. | identita | assistente, hub-icaro, portale, sistema |
| Elenco di utenti e gruppi (LDAP) (`ldap`) | Elenco di utenti e gruppi letto dal TAK Server. I gruppi che iniziano con tak_ diventano canali. Chi lo offre risponde, dentro lo stack, al nome takit-elenco sulla porta 3389, con radice dc=takldap (utenti in ou=users, gruppi in ou=groups) e l'utente di servizio cn=adm_ldapservice, la cui password è il segreto LDAP_SERVIZIO_PASSWORD. | identita | nucleo-tak, voce, video (se c'è) |
| Login unico (OpenID Connect) (`oidc`) | Un programma chiede al login unico chi è l'utente e riceve nome, gruppi e attributi. | identita | assistente, hub-icaro |
| Invio di email (`posta`) | Un modulo consegna un'email (avvisi, inviti) senza sapere quale fornitore la spedisce. | posta | copie (se c'è), identita (se c'è), portale (se c'è), rete-radio (se c'è), sorveglianza (se c'è) |
| Fornitore di posta (`smtp-esterno`) | Servizio esterno che spedisce davvero le email (oggi Brevo). | servizio esterno | posta |
| API del TAK Server (`tak-api`) | API del TAK Server con certificato del client (porta 8443): canali, pacchetti dati, missioni, certificati. Chi la offre risponde, dentro lo stack, al suo nome pubblico takserver.<dominio> sulla porta 8443, e lascia in <dati>/nucleo-tak/per-i-servizi/ un certificato di amministratore per gli altri moduli (takit-servizi.p12, la cui password è il segreto TAK_SERVIZI_PASSWORD) e le autorità con cui riconoscere il server (ca.pem). | nucleo-tak | federazione, hub-icaro, portale, voce |
| Archivio del TAK Server in sola lettura (`tak-archivio`) | Il database in cui il TAK Server tiene posizioni, oggetti e chat, per chi deve solo rileggerli. Chi la offre risponde, dentro lo stack, al nome tak-database sulla porta 5432 (database cot); chi la usa si crea da solo un utente che può soltanto leggere le tabelle che gli servono, e non scrive mai. | nucleo-tak | revisione |
| Arruolamento dei dispositivi (`tak-arruolamento`) | Un dispositivo ottiene il proprio certificato con nome utente e password (porta 8446). | nucleo-tak | hub-icaro, portale, fuori dallo stack |
| Flusso dei dati TAK (`tak-dati`) | Collegamento TAK cifrato con certificato del client (porta 8089): posizioni, chat, oggetti. | nucleo-tak | aprs, flussi, hub-icaro, rete-radio |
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

Lo stack completo su un server sempre collegato a internet.

Moduli necessari: ingresso, identita, nucleo-tak, portale, sistema, sorveglianza, accesso-server.

Moduli aggiuntivi (si installano su richiesta e si possono togliere): copie, posta, rete-radio, hub-icaro, flussi, federazione, collegamento, revisione, aprs, assistente, voce.

Servizi esterni: smtp-esterno, archivio-s3.

Domande aperte:

- Il modulo video serve davvero? Dipende dall'uso dei droni.

## Da guardare

- video: non e' in nessun profilo
- interfaccia 'carte-pacchetti': nessun modulo la usa ancora
- interfaccia 'video-rtsp': nessun modulo la usa ancora
