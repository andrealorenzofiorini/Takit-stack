# Architettura

## Obiettivo

Un prodotto unico e completo, fatto a moduli, che dia carte e posizione di tutti (situational awareness) sia con
la rete dati sia senza.

## I tre strati

```
  Chi lo usa        App ICARO (telefoni, tablet, Mac, Web)        client TAK standard di altri enti
                          |                                                  |
  ------------------------+--------------------------------------------------+-----------------
  Interfacce        TAK (8089, 8443, 8446)    login unico (OIDC)    pagine https dietro il login
  ------------------------+--------------------------------------------------+-----------------
  Moduli            ingresso     identita   nucleo-tak   portale             <- il nucleo
                    sistema      sorveglianza   accesso-server   copie   posta   <- la gestione
                    rete-radio   icaro   flussi   federazione   collegamento   revisione   aprs   voce   <- le funzioni
                    video        carte-offline                              <- previsti, non ancora fatti
```

Il punto fermo è lo strato di mezzo. Finché le interfacce restano standard:

- l'app si può cambiare senza toccare il server, e un ente esterno con ATAK o WinTAK può collegarsi;
- un modulo si può sostituire (per esempio il modo in cui si installa il TAK Server) senza toccare gli altri.

## I moduli

L'elenco completo, sempre aggiornato, è in [quadro.md](quadro.md). In sintesi:

| Gruppo | Moduli | Che cosa sono |
|---|---|---|
| Nucleo | `ingresso` (Caddy), `identita` (Authentik), `nucleo-tak` (TAK Server), `portale` (TAK Portal) | Programmi di altri, richiamati per versione: lo stack li installa, li collega tra loro e li aggiorna |
| Gestione | `sistema` (la console), `sorveglianza`, `accesso-server`, `copie` (backup), `posta` | Programmi dello stack |
| Funzioni | `rete-radio` (mesh2tak), `icaro`, `flussi` (Node-RED), `federazione`, `collegamento`, `revisione`, `aprs` (aprs2tak), `voce` (Mumble) | Si aggiungono dalla console solo se servono, e si possono togliere |
| Previsti | `video` (MediaMTX), `carte-offline` | C'è solo la scheda: non si installano ancora |

Su un server i moduli **necessari** sono `ingresso`, `identita`, `nucleo-tak`, `portale`, `sistema`, `sorveglianza` e
`accesso-server`; gli altri sono **aggiuntivi**.

## Le interfacce

Un modulo non parla "con Authentik" o "con Caddy": usa un'interfaccia (`oidc`, `https`, `posta`...). Chi la offre
è scritto nella scheda di un altro modulo. È questo che rende i moduli sostituibili.

Esempio concreto. Backup, sorveglianza, login e portale mandano le loro email attraverso l'interfaccia `posta`:
quale programma la offra, e quale fornitore spedisca davvero, non li riguarda.

Due interfacce sono **esterne**, cioè fornite da un servizio fuori dallo stack: il fornitore di posta (`smtp-esterno`,
oggi Brevo) e l'archivio delle copie (`archivio-s3`, oggi Cloudflare R2). Il nodo da campo non ne ha nessuna:
deve funzionare senza internet.

## I profili

Un profilo è l'elenco dei moduli accesi su una macchina.

- **`centrale`**: lo stack completo su un server sempre collegato a internet. È il profilo che si installa oggi.
- **`campo`**: la valigetta. TAK completo vicino al posto di comando anche senza internet, LoRa per chi è lontano,
  carte offline, riallineamento con il centrale quando c'è un'uscita. È ancora una bozza: le domande aperte sono
  scritte nel profilo stesso.

Il programma di controllo verifica che ogni profilo sia chiuso: ogni modulo trova i moduli che richiede e le
interfacce che usa, e nessun indirizzo è usato due volte.

## Come si allarga

Lo stack deve poter crescere con moduli che oggi non immaginiamo, senza essere modificato ogni volta. Le regole:

- **Scoperta, non elenco.** Un modulo è una cartella con una scheda: gli strumenti la trovano da soli.
- **Estensioni.** Un modulo può vivere in un'altra cartella o in un altro repository, anche di altri. Si passa
  agli strumenti con `--estensione`.
- **Aggiungere sì, ridefinire no.** Un'estensione porta moduli, interfacce e profili nuovi; non può toccare quelli
  che esistono. Per cambiare un pezzo si scrive un modulo che offre le stesse interfacce e un profilo che lo usa.
- **Profili che estendono profili.** `"estende": "centrale"` aggiunge moduli al server centrale senza modificarne
  il profilo.
- **Una sola fonte.** Controllo, piano, motore, console, backup e sorveglianza leggono le stesse schede. Un modulo
  nuovo compare ovunque senza toccare nessuno di loro.
- **Formato numerato.** Le voci nuove arrivano con un formato nuovo; le schede vecchie restano valide.

La guida è in [aggiungere-un-modulo.md](aggiungere-un-modulo.md). L'estensione di esempio
(`esempi/estensione-di-esempio`) è la prova vivente: se smette di entrare senza modifiche allo stack, le prove si
fermano.

## Cosa dipende da cosa

```
ingresso ──> identita ──> nucleo-tak ──> portale ──> icaro
                │              │
                │              ├──> rete-radio
                │              ├──> flussi
                │              ├──> revisione
                │              ├──> aprs
                │              ├──> voce
                │              └──> federazione
                └──> sistema (la console)
posta, copie, sorveglianza, accesso-server, collegamento: non richiedono altri moduli per partire
```

È quello che dicono le schede (`richiede`); il programma di controllo lo verifica a ogni modifica.

## Cosa chiede ICARO al nucleo

ICARO è l'app scelta per i volontari. Chiede quattro cose al nucleo, e sono il
motivo per cui `identita` e `portale` restano Authentik e TAK Portal:

1. TAK Server ufficiale (`tak-dati`, `tak-api`, `tak-arruolamento`);
2. login unico (`oidc`) con gli attributi dell'utente;
3. portale con agenzie, QR e nominativo calcolato (`arruolamento-utenti`);
4. gruppi `tak_...` che diventano canali (`ldap`).

## Il motore e la console

Il **motore** (`strumenti/motore.py`) legge il profilo di una macchina e accende i moduli con Docker Compose. Ogni
modulo porta nella sua cartella `servizi/` il proprio file dei servizi e, se servono, quello che va fatto prima e
dopo l'accensione; il motore li mette insieme, prepara i segreti che mancano e dice all'ingresso quali pagine
pubblicare.

La **console** (`console/`, modulo `sistema`) è la pagina web da cui si fa tutto il resto: installare e togliere i
moduli, premere i pulsanti che ogni scheda dichiara, aggiornare, fare e rimettere i backup, collaudare. Non ha un
elenco suo: mostra quello che trova nelle schede. I segreti stanno in un file sul server che legge solo
l'amministratore; nelle schede c'è soltanto il loro nome.

Che cosa c'è su una macchina (profilo, dominio, estensioni, dove stanno dati e segreti) è scritto in un file solo,
l'**impianto**, che tutti gli strumenti leggono.

Come si installa: [installazione.md](installazione.md). Come è fatta la console, pagina per pagina:
[console.md](console.md).

## Cosa non è deciso

- Le domande aperte dei due profili (in `profili/*.json`, riportate in [quadro.md](quadro.md)): riguardano quasi
  tutte il nodo da campo, che è ancora sulla carta.
- Se il modulo video serve davvero.
