# Installare takit-stack

Guida scritta il 4/12/2026 e aggiornata alla versione 2.10.0. Descrive la procedura seguita sul server di prova;
**non è ancora stata seguita da una persona diversa da chi ha scritto lo stack**: se un passo non corrisponde a quanto
si vede, è la guida che va corretta.

Nel terminale si esegue un solo comando. Tutto il resto si svolge dal browser.

## Requisiti

| Requisito | Note |
|---|---|
| Un server con **Ubuntu 24.04** | Una macchina dedicata: lo stack installa Docker e i propri servizi |
| **8 GB di memoria** | Il TAK Server da solo ne occupa circa 3. Con 8 GB e i moduli di serie restano liberi circa 2 GB: sufficienti, ma senza margine per altro |
| **40 GB di disco** o più | È una stima: la crescita con l'uso reale non è stata misurata. La sorveglianza avvisa quando il disco supera l'80% |
| Un **nome di dominio** gestibile | Due record di tipo A verso l'indirizzo del server: il nome (per esempio `tak.esempio.it`) e lo stesso preceduto dall'asterisco (`*.tak.esempio.it`). Su Cloudflare con la nuvola **grigia** ("solo DNS") |
| Le porte **80, 443, 8089, 8443, 8446** raggiungibili da internet | Più la **19392** per il primo accesso, preferibilmente aperta solo al proprio indirizzo. Se il fornitore ha un proprio firewall, vanno aperte anche lì |
| Il **pacchetto Docker del TAK Server** | Si scarica da tak.gov con un account gratuito: il file `takserver-docker-hardened-<versione>.zip`. Lo stack non può scaricarlo e non lo contiene. Verificato con la 5.8 |

Facoltativi, aggiungibili in seguito: un account presso un fornitore di posta (per gli avvisi email, per "Password
dimenticata?" nel login e per le email del portale) e un archivio esterno per i backup (per esempio Cloudflare R2).

Se la macchina non è raggiungibile da internet (dietro un router domestico, Starlink, una rete cellulare) serve anche
un relay: vedere [relay-guida.md](relay-guida.md).

## 1. Il comando nel terminale

Accedere al server ed eseguire:

```
sudo apt-get update && sudo apt-get install -y git
sudo git clone https://github.com/andrealorenzofiorini/takit-stack /opt/takit-stack
sudo bash /opt/takit-stack/installa.sh
```

`installa.sh` pone tre domande e richiede due password. Durante la digitazione di una password non compare nulla: è
normale.

1. **Dominio di questo server**: il nome preparato sopra (`tak.esempio.it`). Il comando controlla subito che i nomi portino
   a questo server; se qualcosa non va si ferma e indica i record da creare. Correggerli e premere Invio per ricontrollare
   (`cambia` per scrivere un altro dominio, `salta` per proseguire comunque, per esempio dietro un relay). Poi elenca le
   porte da aprire nel firewall del fornitore e attende Invio: da lì non le può verificare.
2. **Profilo**: `centrale` (premere Invio).
3. **Ripristinare un backup di un server precedente?** `no` (premere Invio) per un server nuovo. Rispondere `sì` solo se
   il server ne sostituisce un altro con lo stesso dominio e se ne possiede un backup: in quel caso la password di
   `akadmin` non viene chiesta, nessun modulo si installa e i passi sono in
   [Rifare un server da un backup](#rifare-un-server-da-un-backup).
4. **La password di `akadmin`**, digitata due volte. `akadmin` è il primo amministratore del login: con questo nome e
   questa password si accede al login e alla console. Almeno 12 caratteri, senza lettere accentate. Sul server non
   viene conservata: ne resta solo l'impronta, finché il login non l'ha ricevuta. Al primo accesso dal login, agli
   amministratori viene richiesto anche di configurare un **codice dal telefono** (secondo fattore): tenere pronta
   un'app per i codici, per esempio Google Authenticator, Microsoft Authenticator o FreeOTP.
5. **La password dell'accesso diretto**, digitata due volte. Serve per entrare nella console la prima volta e per
   rientrare se il login non dovesse funzionare. Deve essere diversa dalla precedente. Conservarle entrambe.

Al termine il comando indica l'indirizzo da aprire, `https://<indirizzo del server>:19392/`, e riporta lo stato del
collegamento a internet della macchina: se segnala che dall'esterno non è raggiungibile, risolvere prima di proseguire.

Da questo momento **Ingresso e Login si installano automaticamente**, uno dopo l'altro: non occorre attenderli nel
terminale.

Il comando si può eseguire di nuovo senza rischi: non modifica ciò che è già presente. Se era stato interrotto prima di
avviare l'installazione automatica, riprende da lì.

## 2. Il primo accesso

Aprire `https://<indirizzo del server>:19392/` nel browser.

- Il browser segnala che il certificato non è riconosciuto: **è previsto** (il certificato definitivo arriva con il
  modulo Ingresso). Proseguire.
- Accedere con la password dell'accesso diretto impostata al passo 1.

Si apre il **Riepilogo** della console, che indica in alto le operazioni da svolgere.

## 3. La guida della prima installazione

In cima al Riepilogo compare la carta **"Prima installazione"**. La console installa automaticamente i moduli
necessari, uno alla volta; la carta ne mostra l'avanzamento e richiede, in ordine, i soli dati che deve fornire
l'amministratore. Si inseriscono lì, senza cambiare pagina, **anche mentre un modulo si sta installando**: quanto
inviato viene applicato appena la console è libera.

1. **La password del primo amministratore**: già impostata nel terminale. Se il passo era stato saltato, la carta
   mostra il comando da eseguire sul server.
2. **Carica: Pacchetto di TAK Server**: il file `takserver-docker-hardened-<versione>.zip` scaricato da tak.gov.
3. **Inserisci i dati per TAK Server**: organizzazione, unità, città, regione, paese e un nome per ciascuna delle due
   autorità che firmano i certificati (radice e intermedia: due nomi diversi). **Sceglierli con attenzione: non si
   possono cambiare senza arruolare di nuovo tutti i telefoni.**

Operazioni che la console esegue automaticamente, nell'ordine:

- **Ingresso (Caddy)**: ottiene i certificati pubblici per i nomi del dominio. Se i due record DNS non sono corretti,
  il problema emerge in questa fase.
- **Login unico (Authentik)**: qualche minuto. Al termine `akadmin` riceve la password impostata e la console diventa
  raggiungibile anche dal suo indirizzo definitivo, `https://admin.<dominio>`.
- **TAK Server**: si avvia automaticamente quando dispone del pacchetto e dei dati (passi 2 e 3). È il più lungo,
  circa dieci minuti.
- **Portale di arruolamento (TAK Portal)**: subito dopo il TAK Server. Qualche minuto.

Non c'è alcun pulsante "Installa" da premere. Se un'installazione non riesce, la console **non riprova
automaticamente**: la carta lo segnala in rosso. Aprire la pagina di quel modulo, leggere l'ultima operazione e
premere **Installa**: quando riesce, le installazioni successive riprendono automaticamente.

Quando tutti i moduli sono installati la carta lascia il posto a **"Completare l'installazione"**, con i passi che restano,
in ordine: codice dal telefono per gli amministratori, email, backup, chiave dei backup, archivio esterno, allarme esterno,
moduli aggiuntivi, un telefono di prova, collaudo, disattivazione dell'accesso diretto. La console segna da sola quelli
riusciti. Quelli facoltativi si possono saltare; codice, collaudo e accesso diretto no. Al termine la carta scompare. I
paragrafi 4 e 5 spiegano gli stessi passi. Sistema, Sorveglianza e Accesso al server sono già presenti:
li installa `installa.sh`.

Il login non resta mai accessibile a chiunque: finché `akadmin` non ha ricevuto la password impostata, ne ha una
provvisoria, casuale, che nessuno conosce.

## 4. I moduli aggiuntivi

Sono facoltativi: il sistema funziona anche senza. Si aggiungono dal **Catalogo dei moduli**, nel Riepilogo, e si
possono rimuovere. Due sono consigliati fin da subito:

- **Backup**: backup cifrati ogni notte. La console fa scaricare una sola volta la chiave dei backup: **senza quella
  chiave i backup non si possono aprire**. Conservarla fuori dal server.
- **Posta di servizio**: senza, gli avvisi della sorveglianza sono visibili solo aprendo la console. Con la posta
  configurata, automaticamente e senza doverla impostare altrove: nella pagina del login compare **"Password
  dimenticata?"** (chi l'ha dimenticata ne imposta una nuova tramite email) e il portale invia le proprie email (Locate
  via email, l'email ai nuovi utenti, gli avvisi sulle richieste di accesso). Dopo la configurazione la console ripete
  automaticamente l'installazione di login e portale: il login resta fermo per un paio di minuti. Per verificarla:
  pagina Posta di servizio, "Invia un'email di prova"; pagina Login unico, "Invia un'email di prova dal login".

## 5. Verifica finale

- Pagina **Sistema** → **"Esegui il collaudo del server"**. Deve terminare con "Collaudo superato".
- Pagina **TAK Server** → **"Prova l'arruolamento di un utente"**, dopo aver creato un utente dal portale.
- Quando il login funziona, disattivare l'**accesso diretto** dal Riepilogo (si riattiva dal terminale, con
  `sudo python3 /opt/takit-stack/console/takit_console.py apri-accesso --impianto /etc/takit-stack/impianto.json`).
  L'accesso diretto non richiede il codice dal telefono: per questo va tenuto disattivato.
- **Telefono perso o sostituito**: pagina Login unico → **"Rimuovi il codice di un utente"**; al successivo accesso il
  login ne fa configurare uno nuovo. Se nessun amministratore riesce più a entrare, riattivare l'accesso diretto dal
  terminale (comando qui sopra) e premere lo stesso pulsante da lì.

## Dopo l'installazione

- **Utenti, gruppi e telefoni** si gestiscono dal portale: `https://takportal.<dominio>`. I gruppi creati lì diventano
  i canali del TAK Server.
- **Novità di ogni versione**: [novita.md](novita.md), che è anche il testo delle release su GitHub. Indica se la
  versione riavvia il TAK Server.
- **Aggiornamento**: pagina Sistema → **"Aggiorna tutto"**. Esegue un backup, aggiorna lo stack e i moduli che hanno
  una nuova versione compatibile, poi il collaudo, e al termine riepiloga le operazioni eseguite. Non si avvia mai
  automaticamente.
- **Assistenza**: pagina Sistema → **"Prepara un rapporto per l'assistenza"**. Il file non contiene password.

## Rifare un server da un backup

Servono: il backup (nell'archivio esterno o sul computer), la **chiave dei backup** e lo **stesso pacchetto** del TAK
Server usato prima. Il dominio deve essere lo stesso.

1. Spostare i due record DNS sull'indirizzo del server nuovo.
2. Eseguire `installa.sh` come al passo 1 e rispondere **`sì`** alla domanda sul ripristino di un backup. Va deciso qui:
   un modulo installato prima del ripristino ha segreti diversi da quelli del backup, e il ripristino viene rifiutato.
3. Entrare dall'accesso diretto. Il Riepilogo mostra la carta **"Ripristino di un backup"**, con i passi: archivio esterno
   (o "Carica un backup"), pacchetto del TAK Server, "Ripristina un backup". Finché non è stato eseguito, i pulsanti
   "Installa" sono fermi.
4. Al termine si accede con gli utenti e le password del backup. Disattivare l'accesso diretto.

Se si è risposto `sì` per errore, la stessa carta riporta il comando per passare all'installazione da zero. Se si è
risposto `no` e il login è già installato, occorre reinstallare il sistema operativo e ripetere dal passo 2.

## Posizione dei file sul server

| Contenuto | Percorso |
|---|---|
| Lo stack | `/opt/takit-stack` |
| Il file dell'impianto e i segreti | `/etc/takit-stack` (da non copiare altrove) |
| I dati dei moduli | `/var/lib/takit-stack/dati` |
| I backup | `/var/lib/takit-stack/copie` |

## Non ancora verificato

- L'installazione automatica di TAK Server e portale: il laboratorio automatico la verifica fino al login (non
  dispone del pacchetto del TAK Server); la sequenza "pacchetto e dati inseriti → avvio automatico del TAK Server →
  portale" è verificata solo dalle prove automatiche.
- La carta "Prima installazione" usata in un browser reale: verificata in anteprima, mai su un server nuovo.
- Il ripristino di un backup su un server appena installato, seguendo la carta "Ripristino di un backup": verificato dalle
  prove automatiche, mai su un server vero.
- Questa guida seguita da zero da un'altra persona.
- I passi 1-4 su un fornitore diverso da Hetzner.
- Un server con meno di 8 GB di memoria.
