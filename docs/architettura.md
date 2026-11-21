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
  Moduli            nucleo-tak   identita   portale   ingresso   posta       <- il nucleo
                    console      copie      sorveglianza                     <- la gestione
                    rete-radio   icaro      flussi    mappa-web   video      <- le funzioni
                    carte-offline           federazione                      <- quello che manca
```

Il punto fermo è lo strato di mezzo. Finché le interfacce restano standard:

- l'app si può cambiare senza toccare il server, e un ente esterno con ATAK o WinTAK può collegarsi;
- un modulo si può sostituire (per esempio il modo in cui si installa il TAK Server) senza toccare gli altri.

## I moduli

L'elenco completo, sempre aggiornato, è in [quadro.md](quadro.md). In sintesi:

| Gruppo | Moduli | Oggi |
|---|---|---|
| Nucleo | `ingresso`, `identita`, `nucleo-tak`, `portale`, `posta` | Li installa e li aggiorna infra-TAK |
| Gestione | `sistema` (la console), `copie`, `sorveglianza`, `accesso-server` (chiavi per entrare dal terminale) | Programmi di takit (`Takit-admin`); l'accesso dal terminale si imposta a mano |
| Funzioni | `rete-radio`, `icaro`, `flussi`, `mappa-web`, `video` | In parte takit, in parte infra-TAK, ICARO è di un altro gestore. `mappa-web` (CloudTAK) dal 20/11/2026 non si usa: fuori dal profilo del server centrale |
| Mancanti | `carte-offline`, `federazione` | Non esistono |

## Le interfacce

Un modulo non parla "con Authentik" o "con Caddy": usa un'interfaccia (`oidc`, `https`, `posta`...). Chi la offre
è scritto nella scheda di un altro modulo. È questo che rende i moduli sostituibili.

Esempio concreto. Oggi tre nostri programmi mandano gli avvisi passando da un indirizzo interno di infra-TAK
(la posta di Guard Dog). Nello stack usano l'interfaccia `posta`: quale programma la offra non li riguarda più.

Due interfacce sono **esterne**, cioè fornite da un servizio fuori dallo stack: il fornitore di posta (`smtp-esterno`,
oggi Brevo) e l'archivio delle copie (`archivio-s3`, oggi Cloudflare R2). Il nodo da campo non ne ha nessuna:
deve funzionare senza internet.

## I profili

Un profilo è l'elenco dei moduli accesi su una macchina.

- **`centrale`**: lo stack completo su un server sempre collegato. Corrisponde a quello che fa oggi il server takit.
- **`campo`**: la valigetta. TAK completo vicino al posto di comando anche senza internet, LoRa per chi è lontano,
  carte offline, riallineamento con il centrale quando c'è un'uscita. È ancora una bozza: le domande aperte sono
  scritte nel profilo stesso.

Il programma di controllo verifica che ogni profilo sia chiuso: ogni modulo trova i moduli che richiede e le
interfacce che usa, e nessun indirizzo è usato due volte.

## Come si allarga

Lo stack deve poter crescere con moduli che oggi non immaginiamo, senza essere modificato ogni volta. È il
limite che ci ha fatto lasciare la console di infra-TAK, e non va ricreato qui. Le regole:

- **Scoperta, non elenco.** Un modulo è una cartella con una scheda: gli strumenti la trovano da soli.
- **Estensioni.** Un modulo può vivere in un'altra cartella o in un altro repository, anche di altri. Si passa
  agli strumenti con `--estensione`.
- **Aggiungere sì, ridefinire no.** Un'estensione porta moduli, interfacce e profili nuovi; non può toccare quelli
  che esistono. Per cambiare un pezzo si scrive un modulo che offre le stesse interfacce e un profilo che lo usa.
- **Profili che estendono profili.** `"estende": "centrale"` aggiunge moduli al server centrale senza modificarne
  il profilo.
- **Una sola fonte.** Controllo, piano e, più avanti, motore, console, copie e sorveglianza leggono le stesse
  schede. Un modulo nuovo compare ovunque senza toccare nessuno di loro.
- **Formato numerato.** Le voci nuove arrivano con un formato nuovo; le schede vecchie restano valide.

La guida è in [aggiungere-un-modulo.md](aggiungere-un-modulo.md). L'estensione di esempio
(`esempi/estensione-di-esempio`) è la prova vivente: cresce a ogni tappa, e se smette di entrare senza modifiche
allo stack le prove si fermano.

## Cosa dipende da cosa

```
ingresso ──> identita ──> nucleo-tak ──> portale ──> icaro
                │              │
                │              ├──> rete-radio
                │              ├──> flussi
                │              ├──> mappa-web
                │              └──> federazione
                └──> console
posta, copie, sorveglianza: non richiedono altri moduli per partire
```

## Cosa chiede ICARO al nucleo

ICARO è l'app scelta per i volontari, ed è costruita sopra l'impianto di oggi. Chiede quattro cose, e sono il
motivo per cui `identita` e `portale` restano Authentik e TAK Portal:

1. TAK Server ufficiale (`tak-dati`, `tak-api`, `tak-arruolamento`);
2. login unico (`oidc`) con gli attributi dell'utente;
3. portale con agenzie, QR e nominativo calcolato (`arruolamento-utenti`);
4. gruppi `tak_...` che diventano canali (`ldap`).

## Il motore (tappa 1)

"Motore" è il programma che legge un profilo e accende i moduli su una macchina. Oggi questo lavoro lo fa
infra-TAK, che però non accetta moduli di terzi. Il motore di takit-stack sarà a Docker Compose: ogni modulo
porta il proprio file di servizi, il motore li mette insieme secondo il profilo.

Nasce e si prova su una macchina di laboratorio. Il server takit di oggi passa al motore nuovo solo con una
decisione separata, a prove fatte (tappa 5).

## Cosa non è deciso

- Le domande aperte dei due profili (in `profili/*.json`, riportate in [quadro.md](quadro.md)).
- Dove tenere, su una macchina, l'elenco delle estensioni da caricare (si decide con il motore).
- Come passare il TAK Server di oggi, installato come pacchetto di sistema, a quello in Docker senza far rifare
  l'arruolamento ai dispositivi.
