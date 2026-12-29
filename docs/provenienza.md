# Provenienza: da dove viene ogni pezzo

Uno stack fatto di pezzi altrui deve sapere, per ognuno, che cosa può farne. Questo file dice cosa si usa, come,
e che cosa non si può copiare.

## Le regole

1. **I programmi di altri non si copiano in questo repository.** Si usano così come li pubblica chi li fa
   (immagine o pacchetto ufficiale) a una versione precisa, scritta nella scheda del modulo.
2. **Da un progetto senza licenza chiara si prendono le idee, non il codice.** Vale per FastTAK e PVARKI finché
   la loro licenza non è verificata.
3. **Da infra-TAK si possono prendere anche pezzi di codice, alle condizioni della sua licenza** (decisione
   del 18/11/2026). infra-TAK è AGPL-3.0-or-later (Copyright (C) 2026 Andreas Johansson, TAKWERX); dal
   18/11/2026 lo è anche tutto questo repository, per poterlo fare senza tenere due licenze. Dichiarare la
   provenienza non basta: valgono gli articoli 4, 5 e 13 della licenza.
   - In testa a ogni file che contiene codice preso da lì: da dove viene (progetto, versione, file di
     origine), di chi è, la licenza, e che è stato modificato, con la data.
   - Il pezzo va segnato nella tabella "Codice preso da altri", qui sotto.
   - La console offre il sorgente a chi la usa: nel piede di ogni pagina c'è il collegamento "Sorgente", che
     porta al repository alla versione in uso. Perché valga per tutti il repository deve essere pubblico
     prima che lo stack venga usato da altri.
   Si copia dove un pezzo è delicato e già provato sul campo; dove è piccolo si scrive da capo, perché il
   programma di infra-TAK è costruito attorno a un impianto diverso. I fatti (quali porte, quali impostazioni,
   quali trappole) si usano liberamente, come prima.
4. **TAK Server non si ridistribuisce.** Lo scarica l'amministratore da tak.gov con il proprio account.
5. **Il codice di ICARO è di un altro gestore.** Qui c'è solo il suo collegamento.
6. **Nessun segreto**, mai.
7. **Un'estensione ha la sua licenza**, scritta nella scheda di ogni suo modulo. Non entra in questo repository,
   quindi non ne prende la licenza e non gliela impone.

## I pezzi

| Pezzo | Di chi è | Licenza | Come lo usiamo | Verificata |
|---|---|---|---|---|
| TAK Server | TAK Product Center | GPL-3.0, con permessi aggiuntivi per le librerie di altri che usa (file `LICENSE.md` del codice pubblico, che arriva alla 5.7-RELEASE-14) | Pacchetto ufficiale da tak.gov (la 5.8 non ha ancora il codice pubblico): lo scarica l'amministratore con il suo account, lo stack non lo ridistribuisce (regola 4) | sì (file LICENSE.md, 24/11/2026) |
| Authentik | Authentik Security (Jens Langhammer) | MIT; la parte `authentik/enterprise/` ha una licenza sua e funziona solo con una chiave a pagamento, che lo stack non usa; il sito è CC BY-SA 4.0 | Immagine ufficiale | sì (file LICENSE, 24/11/2026) |
| TAK Portal | ValleyTacticalSolutions | AGPL-3.0 (verificata: file LICENSE, 17/11/2026) | Codice ufficiale costruito sul server, senza modifiche (non pubblica un'immagine) | sì |
| Caddy | Caddy | Apache-2.0 | Immagine ufficiale | sì (file LICENSE, 24/11/2026) |
| Node-RED | OpenJS Foundation | Apache-2.0 | Immagine ufficiale | sì (file LICENSE, 24/11/2026) |
| MediaMTX | bluenviron (aler9) | MIT | Immagine ufficiale (`bluenviron/mediamtx`, etichetta `<versione>-ffmpeg`), usata così com'è (modulo `video`). Contiene FFmpeg (LGPL/GPL), usato solo per il video di prova | sì (file LICENSE, 24/11/2026) |
| Takit-admin | takit | GPL-3.0 | Codice nostro, richiamato | sì (file LICENSE, 16/11/2026) |
| mesh2tak | takit | GPL-3.0 | Codice nostro, richiamato: dal 19/11/2026 il modulo `rete-radio` scarica `rete-meshtastic.sh` dalla release di mesh2tak e lo lancia, senza copiarlo qui | sì (scelta del 12/11/2026) |
| Figure delle icone di ATAK (catalogo `nodered/icon-catalog.json` di infra-TAK) | raccolte da infra-TAK dagli insiemi di icone di ATAK | da verificare (il repository di infra-TAK è AGPL-3.0, ma le figure vengono da altri) | Dato scaricato sul server dal modulo `rete-radio`, da un commit fisso di infra-TAK e solo con l'impronta scritta in `moduli/rete-radio/servizi/catalogo-icone.txt`; la pagina della rete ne usa 27 dell'insieme "OSM". Non entra in questo repository né in mesh2tak | no |
| Node-RED | OpenJS Foundation e contributori | Apache-2.0 | Immagine ufficiale (`nodered/node-red`, etichetta `<versione>-24`), usata così com'è. Le impostazioni (`moduli/flussi/servizi/settings.js`) sono scritte da noi | sì (file LICENSE, 24/11/2026) |
| Mumble (server) | The Mumble Developers | BSD-3-Clause | Immagine ufficiale (`mumblevoip/mumble-server`), usata così com'è (modulo `voce`). Il controllo degli accessi (`moduli/voce/servizi/accessi`) è scritto da noi sull'interfaccia pubblica di Mumble (Ice); gira in un'immagine costruita sul server da Ubuntu 24.04 con i suoi pacchetti `python3-zeroc-ice` (GPL-2.0), `python3-ldap3` (LGPL-3.0) e `python3-cryptography` (Apache-2.0/BSD), usati così come sono | sì (file LICENSE, 28/12/2026) |
| ICARO | un altro gestore | non pubblica | Immagini rilasciate dal gestore nel suo registro privato, con permesso d'uso scritto: lo stack le scarica, le controlla e le accende (`moduli/hub-icaro`), il suo codice non entra qui | — |

"Verificata: no" vuol dire che la licenza va letta nel repository del progetto prima di rendere pubblico
takit-stack. Il programma di controllo ricorda quelle ancora aperte.

## Codice preso da altri

| File nello stack | Da dove viene | Licenza | Che cosa è stato preso | Quando |
|---|---|---|---|---|
| `moduli/nucleo-tak/azioni/scadenze.sh` | infra-TAK 10.4.1-alpha, `scripts/guarddog/tak-intca-watch.sh` (Copyright (C) 2026 Andreas Johansson, TAKWERX) | AGPL-3.0-or-later | La regola degli avvisi di scadenza: a 90, 75, 60 e 45 giorni, poi ogni giorno sotto i 30, con il ricordo dell'ultimo avviso. Cambiati i certificati guardati, i testi e il modo di avvisare | 18/11/2026 |
| `strumenti/vigilanza.py`, `moduli/nucleo-tak/servizi/guardia.sh`, `moduli/nucleo-tak/azioni/database.sh`, `moduli/sistema/azioni/libera-spazio.sh` | infra-TAK 10.4.1-alpha, `scripts/guarddog/` (`tak-disk-watch.sh`, `tak-swap-reclaim.sh`, `tak-network-watch.sh`, `tak-diskio-watch.sh`, `tak-restart-watch.sh`, `tak-process-watch.sh`, `tak-oom-watch.sh`, `tak-db-watch.sh`, `tak-cotdb-watch.sh`, `tak-auto-vacuum.sh`, `tak-buildcache-reclaim.sh`; Copyright (C) 2026 Andreas Johansson, TAKWERX) | AGPL-3.0-or-later | Le regole e le soglie dei controlli (che cosa guardare, a che valore avvisare, dopo quanti fallimenti). I programmi sono scritti da capo, per un impianto in contenitori; ogni file dice in testa da dove viene | 19/11/2026 |
| `moduli/nucleo-tak/servizi/pacchetto_tak.py` | infra-TAK 10.4.1-alpha, `app.py`, funzioni `_patch_tak_hardened_dockerfile` e `_patch_tak_db_pgdg_releasever` (Copyright (C) 2026 Andreas Johansson, TAKWERX) | AGPL-3.0-or-later | I due rimedi della costruzione delle immagini del TAK Server: `microdnf update --nobest` e gli archivi di PostgreSQL (PGDG) sulla versione principale di RHEL, con le loro regole di sostituzione. Cambiato il quando: qui si correggono i file solo dopo una costruzione che si ferma proprio su quel guaio, e si riprova una volta. L'aggiornamento del pacchetto (`moduli/nucleo-tak/azioni/pacchetto.py`) segue come impostazione `run_takserver_upgrade_container` dello stesso file, ma è scritto da capo | 20/11/2026 |
| `moduli/hub-icaro/servizi/icaro.py` (fino alla 2.5.0 `moduli/icaro/azioni/icaro.py`), `prove/finto_authentik.py` | Takit-admin (`collega-icaro.sh` 1.6.0 e `prove/finto_authentik.py`; stesso autore, codice nostro) | GPL-3.0 (lo stack è AGPL-3.0: la sezione 13 delle due licenze permette di unirli) | Le chiamate al login per collegare ICARO (fornitore, applicazione, regola, mappa, codici per l'Hub) e il login finto delle prove. Qui leggono l'impianto dello stack e i codici si scaricano dalla console | 20/11/2026 |
| `moduli/collegamento/relay/relay.sh` | infra-TAK 10.4.8-alpha, `scripts/connectivity-anchor-bootstrap.sh` (Copyright (C) 2026 Andreas Johansson, TAKWERX) | AGPL-3.0-or-later | Lo schema del relay: tunnel WireGuard a due capi con indirizzi fissi, inoltro DNAT del nucleo e ritorno mascherato, le due porte UDP 51820 e 443, MTU 1280, regole inserite in testa, la porta del tunnel mai girata nel tunnel. Cambiato: porte dette dallo stack (schede dei moduli), catene proprie riscritte per intero, niente programma di prova sul relay, funziona senza systemd, non si scarica da internet | 2/12/2026 |
| `strumenti/collegamento.py` | infra-TAK 10.4.8-alpha, `app.py`, funzioni `_conn_classify`, `_conn_configure_box_tunnel`, `_run_connectivity_provision`, `_run_connectivity_verify` (Copyright (C) 2026 Andreas Johansson, TAKWERX) | AGPL-3.0-or-later | Le tre classi di rete riconosciute dai salti verso internet (compresa la strada "muta" delle reti cellulari), il file del tunnel sulla macchina, i passi del collegamento al relay, la prova delle porte con "qualcuno ascolta qui?" e "non verificabile". Riscritti: STUN e salti con la sola libreria di Python, porte dalle schede, chiave SSH generata dallo stack (nessuna chiave privata caricata), script mandato via SSH | 2/12/2026 |
| `moduli/collegamento/controllo/stato.sh` (con `strumenti/collegamento.py stato`) | infra-TAK 10.4.8-alpha, `scripts/guarddog/tak-relay-watch.sh` (Copyright (C) 2026 Andreas Johansson, TAKWERX) | AGPL-3.0-or-later | La regola: il tunnel è fermo se l'ultimo scambio ha più di tre minuti. Avvisi e ripetizioni sono quelli della sorveglianza dello stack | 2/12/2026 |

Presa come impostazione e riscritta, senza codice: le protezioni contro i rimedi a catena della guardia
(`console/takit_console.py`, `cmd_guardia`), che seguono quelle del "Guard Dog" di infra-TAK.

## I progetti da cui prendiamo idee

| Progetto | Licenza | Cosa prendiamo |
|---|---|---|
| infra-TAK | AGPL-3.0 (verificata: file LICENSE, 16/11/2026) | I fatti su come si collegano TAK Server, Authentik, TAK Portal e Caddy. È anche ciò che oggi installa il nucleo. Il 18/11/2026 ne è stata studiata la console (archivio della versione 10.4.1-alpha): prese idee di impostazione e fatti sul comportamento di Authentik e del TAK Server, senza codice. Dallo stesso giorno se ne può prendere anche codice: vedi la regola 3 e la tabella "Codice preso da altri" |
| FastTAK | non trovata | L'idea del motore a Docker Compose, le due modalità (con dominio e senza internet), la distinzione tra persone e account di servizio, il ripristino documentato |
| PVARKI Deploy App | non trovata | L'idea del contratto tra portale e moduli, con un modulo finto da copiare come esempio |

## Prima di rendere pubblico il repository

1. Verificare le licenze segnate "no".
2. Rileggere tutto il repository alla ricerca di indirizzi, nomi e dettagli della squadra che non devono essere
   pubblici.
