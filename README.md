# takit-stack

Un server TAK completo che si installa e si amministra **da una pagina web**: dopo il primo comando non serve più il
terminale. Riunisce il TAK Server ufficiale, il login unico, il portale per arruolare i telefoni, i backup, la
sorveglianza e, dove servono, la rete radio LoRa, Node-RED e altri moduli. Nasce dall'esperienza di takit (CNSAS
Varese).

La versione attuale e le novità di ciascuna versione: pagina **Releases** di questo repository, oppure
[docs/novita.md](docs/novita.md).

## Stato del progetto

**Verificato su un server reale** (un server di prova con TAK Server 5.8, attivo da metà novembre 2026):

- installazione dalla console di tutti i moduli del profilo centrale;
- una settimana di funzionamento senza interventi: nessun riavvio, nessun errore nei registri;
- backup cifrati ogni notte, inviati anche fuori dal server, e **un backup effettivamente ripristinato**;
- spegnimento improvviso del server: alla riaccensione tutto riparte automaticamente e viene inviato l'avviso;
- aggiornamento del TAK Server a un nuovo pacchetto e ritorno a quello precedente;
- "Aggiorna tutto": backup, stack, moduli e collaudo con un solo pulsante;
- aggiornamento del login a una nuova versione principale (Authentik 2026.11): ha fatto emergere un difetto che la
  prova su una copia non aveva rilevato, corretto nella 2.3.1 e da allora misurato a ogni installazione.

**Non ancora verificato**, e quindi da non considerare affidabile:

- telefoni e gateway reali collegati durante un intervento, e il server sotto carico;
- un'installazione eseguita da una persona diversa da chi ha scritto lo stack;
- il modulo Collegamento con un relay reale (finora solo con uno simulato, nelle prove automatiche);
- la macchina portatile da campo (il profilo `campo` esiste solo sulla carta).

## Installazione

Una pagina: **[docs/installazione.md](docs/installazione.md)**. In sintesi: un server Ubuntu 24.04 con 8 GB di
memoria, un nome di dominio, il pacchetto del TAK Server scaricato da tak.gov e un solo comando nel terminale. Il resto
si svolge dal browser.

## Componenti

Il sistema è composto da **moduli**. Quelli **necessari** fanno funzionare il server; quelli **aggiuntivi** si
aggiungono dalla console solo se servono, e si possono rimuovere.

| Modulo | Funzione | |
|---|---|---|
| Ingresso (Caddy) | La porta d'ingresso di tutte le pagine, con i certificati | necessario |
| Login unico (Authentik) | Utenti, gruppi e un unico login per tutto | necessario |
| TAK Server | Il server TAK ufficiale: posizioni, chat, missioni | necessario |
| Portale di arruolamento (TAK Portal) | Il volontario richiede l'accesso e riceve il QR | necessario |
| Sistema, Sorveglianza, Accesso al server | Aggiornamento, collaudo, controllo ogni cinque minuti, avvisi | necessario |
| Backup | Backup cifrati ogni notte, anche fuori dal server | aggiuntivo |
| Posta di servizio | Gli avvisi email; la stessa posta è usata dal login ("Password dimenticata?") e dal portale | aggiuntivo |
| Rete radio (mesh2tak) | Le radio LoRa (Meshtastic) sulla mappa | aggiuntivo |
| Flussi di dati (Node-RED) | Dati di altri sistemi sulla mappa | aggiuntivo |
| Federazione | Collegamento del server ad altri server TAK | aggiuntivo |
| Collegamento | Raggiungibilità di una macchina dietro un router o una rete cellulare | aggiuntivo |
| Revisione degli interventi | Revisione di un intervento concluso su mappa e linea del tempo | aggiuntivo |
| Hub di ICARO | La parte server di ICARO (carte, meteo, pianificazione); il codice resta del suo gestore | aggiuntivo |
| APRS (aprs2tak) | Le posizioni APRS delle stazioni di altre organizzazioni sulla mappa, ciascuna nel suo canale; solo ricezione | aggiuntivo |
| Assistente (connettore per Claude) | Claude legge lo stato del server per un amministratore, in sola lettura | aggiuntivo |
| Voce (Mumble) | Parlare dal telefono nei propri canali TAK, tenendo premuto un tasto; si entra con l'account del portale, serve la copertura dati | aggiuntivo |
| Video dei droni (MediaMTX) | Il video in diretta di un drone nel pannello DRONI di ICARO Web, per chi in ICARO può vedere i droni; non registra | aggiuntivo |

Le carte offline sono previste, non ancora realizzate.

Ogni modulo ha una **scheda** (`moduli/<nome>/modulo.json`) che descrive le funzioni offerte, le dipendenze, i dati da
salvare e i pulsanti. La console, i backup e la sorveglianza leggono le schede: un nuovo modulo si aggiunge senza
modificare lo stack, anche da un altro repository.

## Documentazione

| File | Contenuto |
|---|---|
| [docs/installazione.md](docs/installazione.md) | L'installazione, passo per passo |
| [docs/novita.md](docs/novita.md) | Le novità di ogni versione (è il testo delle release) |
| [docs/assistente.md](docs/assistente.md) | Il connettore per Claude: installazione, collegamento, sicurezza |
| [docs/console.md](docs/console.md) | La console: struttura, aggiornamenti, backup, sorveglianza |
| [docs/relay-guida.md](docs/relay-guida.md) | Rendere raggiungibile una macchina con un relay |
| [docs/testi.md](docs/testi.md) | Le regole per i testi della console e dei moduli |
| [docs/quadro.md](docs/quadro.md) | Tutti i moduli in una tabella |
| [docs/architettura.md](docs/architettura.md) | Come si combinano i componenti e perché |
| [docs/aggiungere-un-modulo.md](docs/aggiungere-un-modulo.md) | Come si aggiunge un modulo |
| [docs/contratto-moduli.md](docs/contratto-moduli.md) | Tutte le voci di schede, profili ed estensioni |
| [docs/provenienza.md](docs/provenienza.md) | La provenienza di ogni componente |
| [docs/laboratorio-automatico.md](docs/laboratorio-automatico.md) | La prova automatica di installazione da zero |

## Versioni

Tre numeri (`2.4.2`): il terzo aumenta a ogni correzione, il secondo quando entra un nuovo modulo o una nuova
funzione. Nella console il numero è in alto nella pagina; "Aggiorna tutto" porta il server all'ultima versione.

Dalla 2.4.2 in poi ogni versione ha su GitHub la sua etichetta (`v2.4.2`) e la sua release: GitHub le crea
automaticamente quando il nuovo numero arriva in `main`, con il testo scritto in [docs/novita.md](docs/novita.md). Chi
cambia il numero scrive lì la voce, nello stesso commit.

## Sviluppo

Per le prove e i controlli serve solo Python 3, senza altre installazioni.

```
python3 strumenti/controlla.py                          # controlla schede e profili
python3 strumenti/piano.py centrale                     # che cosa comporta attivare un profilo
python3 strumenti/nuovo_modulo.py droni --nome "Droni"  # crea la scheda di un nuovo modulo
python3 strumenti/controlla.py --scrivi-quadro          # riscrive docs/quadro.md dopo la modifica di una scheda
python3 -m unittest discover -s prove -p "prova_*.py"   # tutte le prove
python3 console/takit_console.py anteprima --impianto FILE --esce pagina.html   # la console in un unico file
python3 strumenti/motore.py prepara --impianto FILE --esce CARTELLA             # che cosa farebbe su un server
python3 strumenti/salute.py stato --impianto FILE                               # quali moduli rispondono
python3 strumenti/copie.py copia --impianto FILE                                # un backup immediato
```

Con un'estensione si aggiunge `--estensione CARTELLA`:

```
python3 strumenti/controlla.py --estensione esempi/estensione-di-esempio
python3 strumenti/piano.py centrale-con-meteo --estensione esempi/estensione-di-esempio
```

## Automazioni di GitHub

| Lavoro | Quando | Che cosa fa |
|---|---|---|
| Prove | a ogni modifica | Controlla schede e profili ed esegue tutte le prove |
| Laboratorio automatico | quando è richiesto nel messaggio di una modifica | Installa lo stack da zero su una macchina temporanea e lo verifica (vedere `docs/laboratorio-automatico.md`) |
| Versioni | quando in `main` arriva un nuovo numero di versione | Applica l'etichetta e crea la release |
| Rami già entrati in main | a ogni arrivo in `main` | Rimuove i rami il cui lavoro è già in `main` |

## Repository collegati

| Repository | Contenuto | Rapporto con questo |
|---|---|---|
| `mesh2tak` (pubblico) | Gateway radio e pagina della rete | Resta separato: qui è richiamato come modulo, per versione |
| `After-action-review-` | Il programma del modulo Revisione degli interventi | Resta separato: qui è richiamato come modulo, per versione |
| `aprs2tak` (pubblico) | Il programma del modulo APRS, che funziona anche da solo | Resta separato: qui è richiamato come modulo, per versione |
| `Takit-admin` (privato) | La console precedente | Resta separato |

## Regole

1. Nessun segreto in questo repository: nelle schede compare solo il nome dei segreti, mai il valore.
2. Il codice di altri progetti non si copia qui: si richiama per versione (vedere `docs/provenienza.md`).
3. Dopo la modifica di una scheda: `--scrivi-quadro`, poi le prove.
4. Lo stack deve superare il controllo da solo: non dipende mai da un'estensione.
5. Il repository è pubblico: nei file non si scrivono nomi di persone, indirizzi IP e domini di server veri, né il diario
   delle scelte. Negli esempi e nelle prove si usano `esempio.org` e indirizzi di fantasia (`203.0.113.x`).

## Licenza

**AGPL-3.0-or-later** (GNU Affero General Public License, versione 3 o successive). Vedere [LICENSE](LICENSE).

In sintesi: lo stack si può usare, studiare, modificare e distribuire, senza alcun costo. Chi lo modifica e lo mette a
disposizione di altri, anche solo attraverso la rete come fa la console, deve offrire a quelle persone il sorgente
della propria versione, con la stessa licenza. Per questo la console riporta in ogni pagina il collegamento al
sorgente.

Fino al 18/11/2026 la licenza era GPL-3.0. È stata cambiata, per decisione dell'autore dello stack, per poter
riutilizzare parti di infra-TAK, che è AGPL-3.0: quali parti, e la loro provenienza, sono indicate in
`docs/provenienza.md`. `Takit-admin` e `mesh2tak` restano nei loro repository, con la loro licenza (GPL-3.0).
