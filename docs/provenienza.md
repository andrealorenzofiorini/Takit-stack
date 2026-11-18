# Provenienza: da dove viene ogni pezzo

Uno stack fatto di pezzi altrui deve sapere, per ognuno, che cosa può farne. Questo file dice cosa si usa, come,
e che cosa non si può copiare.

## Le regole

1. **I programmi di altri non si copiano in questo repository.** Si usano così come li pubblica chi li fa
   (immagine o pacchetto ufficiale) a una versione precisa, scritta nella scheda del modulo.
2. **Da un progetto senza licenza chiara si prendono le idee, non il codice.** Vale per FastTAK e PVARKI finché
   la loro licenza non è verificata.
3. **Da infra-TAK si prendono i fatti, non il codice.** È AGPL-3.0, questo repository è GPL-3.0: copiarne il
   codice obbligherebbe a cambiare licenza. I fatti (quali porte, quali impostazioni, quali trappole) si possono usare
   liberamente, e sono raccolti nel suo `PLATFORM_REFERENCE.md`.
4. **TAK Server non si ridistribuisce.** Lo scarica l'amministratore da tak.gov con il proprio account.
5. **Il codice di ICARO è di un altro gestore.** Qui c'è solo il suo collegamento.
6. **Nessun segreto**, mai.
7. **Un'estensione ha la sua licenza**, scritta nella scheda di ogni suo modulo. Non entra in questo repository,
   quindi non ne prende la licenza e non gliela impone.

## I pezzi

| Pezzo | Di chi è | Licenza | Come lo usiamo | Verificata |
|---|---|---|---|---|
| TAK Server | TAK Product Center | da verificare | Pacchetto ufficiale da tak.gov | no |
| Authentik | Authentik Security | da verificare | Immagine ufficiale | no |
| TAK Portal | ValleyTacticalSolutions | AGPL-3.0 (verificata: file LICENSE, 17/11/2026) | Codice ufficiale costruito sul server, senza modifiche (non pubblica un'immagine) | sì |
| Caddy | Caddy | Apache-2.0 | Immagine ufficiale | no |
| Node-RED | OpenJS Foundation | Apache-2.0 | Immagine ufficiale | no |
| CloudTAK | Stato del Colorado (DFPC) | da verificare | Immagine o codice ufficiale | no |
| MediaMTX | bluenviron | da verificare | Immagine ufficiale | no |
| Takit-admin | takit | GPL-3.0 | Codice nostro, richiamato | sì (file LICENSE, 16/11/2026) |
| mesh2tak | takit | GPL-3.0 | Codice nostro, richiamato | sì (scelta del 12/11/2026) |
| ICARO | un altro gestore | non pubblica | Servizio esterno | — |

"Verificata: no" vuol dire che la licenza va letta nel repository del progetto prima di rendere pubblico
takit-stack. Il programma di controllo ricorda quelle ancora aperte.

## I progetti da cui prendiamo idee

| Progetto | Licenza | Cosa prendiamo |
|---|---|---|
| infra-TAK | AGPL-3.0 (verificata: file LICENSE, 16/11/2026) | I fatti su come si collegano TAK Server, Authentik, TAK Portal e Caddy. È anche ciò che oggi installa il nucleo. Il 18/11/2026 ne è stata studiata la console (archivio della versione 10.4.1-alpha): prese idee di impostazione e fatti sul comportamento di Authentik e del TAK Server, niente codice, stile o testi (`studio-infra-tak.md`) |
| FastTAK | non trovata | L'idea del motore a Docker Compose, le due modalità (con dominio e senza internet), la distinzione tra persone e account di servizio, il ripristino documentato |
| PVARKI Deploy App | non trovata | L'idea del contratto tra portale e moduli, con un modulo finto da copiare come esempio |

## Prima di rendere pubblico il repository

1. Verificare le licenze segnate "no".
2. Rileggere tutto il repository alla ricerca di indirizzi, nomi e dettagli della squadra che non devono essere
   pubblici.
