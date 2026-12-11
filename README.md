# takit-stack

Un server TAK completo che si installa e si amministra **da una pagina web**, senza usare il terminale dopo il primo
comando. Mette insieme il TAK Server ufficiale, il login unico, il portale per arruolare i telefoni, i backup, la
sorveglianza e, per chi li vuole, la rete radio LoRa, Node-RED e altro. Nasce dall'esperienza di takit (CNSAS Varese).

La versione di adesso e quello che cambia in ognuna: pagina **Releases** di questo repository, oppure
[docs/novita.md](docs/novita.md). Repository ancora privato.

## A che punto è, detto chiaro

**Provato su un server vero** (un server di prova con TAK Server 5.8, acceso da metà novembre 2026):

- installazione dalla console di tutti i moduli del profilo centrale;
- una settimana acceso senza interventi: nessun riavvio, nessun errore nei registri;
- backup cifrati ogni notte, mandati anche fuori dal server, e **un backup rimesso davvero**;
- spegnimento brusco del server: alla riaccensione riparte tutto da solo, e arriva l'avviso;
- aggiornamento del TAK Server a un pacchetto nuovo, e ritorno a quello di prima;
- "Aggiorna tutto": backup, stack, moduli, collaudo, con un pulsante;
- il login aggiornato a una versione principale nuova (Authentik 2026.11): ha fatto emergere un difetto che la prova
  su una copia non aveva visto, corretto nella 2.3.1 e da allora misurato a ogni installazione.

**Non ancora provato**, e quindi da non dare per buono:

- telefoni e gateway veri collegati per un intervento, e il server sotto carico;
- un'installazione fatta da una persona diversa da chi lo ha scritto;
- il modulo Collegamento con un relay vero (finora solo con uno finto, nelle prove automatiche);
- la macchina portatile da campo (il profilo `campo` è solo sulla carta).

## Installarlo

Una pagina: **[docs/installazione.md](docs/installazione.md)**. In breve: un server Ubuntu 24.04 con 8 GB di memoria,
un nome di dominio, il pacchetto del TAK Server scaricato da tak.gov, un comando solo nel terminale. Il resto dal
browser.

## Che cosa c'è dentro

Il sistema è fatto di **moduli**. Quelli **necessari** fanno funzionare il server; quelli **aggiuntivi** si
aggiungono dalla console solo se servono, e si possono togliere.

| Modulo | A che cosa serve | |
|---|---|---|
| Ingresso (Caddy) | La porta d'ingresso di tutte le pagine, con i certificati | necessario |
| Login unico (Authentik) | Utenti, gruppi e un solo login per tutto | necessario |
| TAK Server | Il server TAK ufficiale: posizioni, chat, missioni | necessario |
| Portale di arruolamento (TAK Portal) | Dove un volontario chiede l'accesso e riceve il QR | necessario |
| Sistema, Sorveglianza, Accesso al server | Aggiornare, collaudare, controllare ogni cinque minuti, avvisare | necessario |
| Backup | Copie cifrate ogni notte, anche fuori dal server | aggiuntivo |
| Posta di servizio | Gli avvisi per email; la stessa posta la usano il login ("Password dimenticata?") e il portale | aggiuntivo |
| Rete radio (mesh2tak) | Le radio LoRa (Meshtastic) sulla mappa | aggiuntivo |
| Flussi di dati (Node-RED) | Dati di altri sistemi sulla mappa | aggiuntivo |
| Federazione | Collegare il server ad altri server TAK | aggiuntivo |
| Collegamento | Rendere raggiungibile una macchina dietro un router o una rete cellulare | aggiuntivo |
| Revisione degli interventi | Rivedere un intervento finito su mappa e linea del tempo | aggiuntivo |
| ICARO | Carte e pianificazione, con l'app dei volontari (l'Hub è di un altro gestore) | aggiuntivo |

Video e carte offline sono previsti, non ancora fatti.

Ogni modulo ha una **scheda** (`moduli/<nome>/modulo.json`) che dice che cosa offre, che cosa usa, quali dati vanno
salvati e quali pulsanti ha. La console, i backup e la sorveglianza leggono le schede: un modulo nuovo si aggiunge
senza modificare lo stack, anche da un altro repository.

## Dove leggere

| File | Che cosa trovi |
|---|---|
| [docs/installazione.md](docs/installazione.md) | Come si installa, passo per passo |
| [docs/novita.md](docs/novita.md) | Che cosa cambia in ogni versione (è il testo delle release) |
| [docs/console.md](docs/console.md) | La console: come è fatta, gli aggiornamenti, i backup, la sorveglianza |
| [docs/relay-guida.md](docs/relay-guida.md) | Rendere raggiungibile una macchina con un relay |
| [docs/quadro.md](docs/quadro.md) | Tutti i moduli in una tabella |
| [docs/architettura.md](docs/architettura.md) | Come stanno insieme i pezzi e perché |
| [docs/aggiungere-un-modulo.md](docs/aggiungere-un-modulo.md) | Come si aggiunge un modulo |
| [docs/contratto-moduli.md](docs/contratto-moduli.md) | Tutte le voci di schede, profili ed estensioni |
| [docs/provenienza.md](docs/provenienza.md) | Da dove viene ogni pezzo |
| [docs/decisioni.md](docs/decisioni.md), [docs/laboratorio.md](docs/laboratorio.md) | Il diario: decisioni e prove, con la data |
| [docs/laboratorio-automatico.md](docs/laboratorio-automatico.md) | La prova automatica di installazione da zero |
| [docs/tappe.md](docs/tappe.md), [docs/studio-infra-tak.md](docs/studio-infra-tak.md) | Documenti dei primi giorni (novembre 2026), tenuti come storia |

## Le versioni

Tre numeri (`2.4.2`): il terzo sale a ogni correzione, il secondo quando entra un modulo o una funzione nuova. Sulla
console il numero è in alto nella pagina; "Aggiorna tutto" porta il server all'ultima.

Ogni versione ha su GitHub la sua etichetta (`v2.4.2`) e la sua release, dalla 2.4.2 in poi: le crea GitHub da solo
quando il numero nuovo arriva in `main`, con il testo scritto in [docs/novita.md](docs/novita.md). Chi cambia il
numero scrive lì la voce, nello stesso commit.

## Per chi ci lavora

Per le prove e i controlli serve solo Python 3, niente altro da installare.

```
python3 strumenti/controlla.py                          # controlla schede e profili
python3 strumenti/piano.py centrale                     # che cosa comporta accendere un profilo
python3 strumenti/nuovo_modulo.py droni --nome "Droni"  # crea la scheda di un modulo nuovo
python3 strumenti/controlla.py --scrivi-quadro          # riscrive docs/quadro.md dopo aver cambiato una scheda
python3 -m unittest discover -s prove -p "prova_*.py"   # tutte le prove
python3 console/takit_console.py anteprima --impianto FILE --esce pagina.html   # la console in un file solo
python3 strumenti/motore.py prepara --impianto FILE --esce CARTELLA             # che cosa farebbe su un server
python3 strumenti/salute.py stato --impianto FILE                               # quali moduli rispondono
python3 strumenti/copie.py copia --impianto FILE                                # una copia di sicurezza adesso
```

Con un'estensione si aggiunge `--estensione CARTELLA`:

```
python3 strumenti/controlla.py --estensione esempi/estensione-di-esempio
python3 strumenti/piano.py centrale-con-meteo --estensione esempi/estensione-di-esempio
```

## Che cosa fa GitHub da solo

| Lavoro | Quando | Che cosa fa |
|---|---|---|
| Prove | a ogni modifica | Controlla schede e profili e fa girare tutte le prove |
| Laboratorio automatico | quando lo si chiede nel messaggio di una modifica | Installa lo stack da zero su una macchina usa e getta e lo prova (vedi `docs/laboratorio-automatico.md`) |
| Versioni | quando in `main` arriva un numero di versione nuovo | Mette l'etichetta e crea la release |
| Rami già entrati in main | a ogni arrivo in `main` | Toglie i rami il cui lavoro è già in `main` |

## Gli altri repository

| Repository | Che cosa contiene | Rapporto con questo |
|---|---|---|
| `mesh2tak` (pubblico) | Gateway radio e pagina della rete | Resta dov'è: qui è richiamato come modulo, per versione |
| `After-action-review-` | Il programma del modulo Revisione degli interventi | Resta dov'è: qui è richiamato come modulo, per versione |
| `Takit-admin` (privato) | La console di prima, in funzione sul server takit con infra-TAK | Resta dov'è finché quel server non viene sostituito |

## Regole

1. Nessun segreto in questo repository: nelle schede va solo il nome dei segreti, mai il valore.
2. Il codice di altri progetti non si copia qui dentro: si richiama per versione (vedi `docs/provenienza.md`).
3. Dopo aver cambiato una scheda: `--scrivi-quadro`, poi le prove.
4. Lo stack deve passare il controllo da solo: non dipende mai da un'estensione.

## Licenza

**AGPL-3.0-or-later** (GNU Affero General Public License, versione 3 o successive). Vedi [LICENSE](LICENSE).

In parole semplici: lo stack si può usare, studiare, modificare e passare ad altri, senza pagare nulla. Chi
lo modifica e lo fa usare ad altri, anche solo attraverso la rete come fa la console, deve offrire a quelle
persone il sorgente della sua versione, con la stessa licenza. Per questo la console porta in ogni pagina il
collegamento al sorgente.

Fino al 18/11/2026 la licenza era GPL-3.0. È cambiata, per decisione di chi ha scritto lo stack, per poter
riusare pezzi di infra-TAK, che è AGPL-3.0: quali pezzi, e da dove vengono, è scritto in
`docs/provenienza.md`. `Takit-admin` e `mesh2tak` restano nei loro repository, con la loro licenza (GPL-3.0).
