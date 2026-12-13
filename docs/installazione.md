# Installare takit-stack

Scritta il 4/12/2026, aggiornata alla versione 2.3.0. È la strada seguita sul server di prova; **non è ancora stata seguita da una
persona diversa da chi ha scritto lo stack**: se un passo non torna, è la guida che va corretta.

Nel terminale si lancia un comando solo. Tutto il resto si fa dal browser.

## Che cosa serve prima di cominciare

| Che cosa | Note |
|---|---|
| Un server con **Ubuntu 24.04** | Una macchina dedicata: lo stack installa Docker e i suoi servizi |
| **8 GB di memoria** | Il TAK Server da solo ne tiene circa 3. Con 8 GB e i moduli di serie restano liberi circa 2 GB: bastano, senza margine per altro |
| **40 GB di disco** o più | È una stima: quanto cresce con l'uso vero non è stato misurato. La sorveglianza avvisa quando il disco passa l'80% |
| Un **nome di dominio** che puoi gestire | Due righe di tipo A verso l'indirizzo del server: il nome (per esempio `tak.esempio.it`) e lo stesso con l'asterisco davanti (`*.tak.esempio.it`). Su Cloudflare con la nuvola **grigia** ("solo DNS") |
| Le porte **80, 443, 8089, 8443, 8446** raggiungibili da internet | E la **19392** per il primo accesso, meglio se aperta solo al tuo indirizzo. Se il fornitore ha un suo firewall, vanno aperte anche lì |
| Il **pacchetto Docker del TAK Server** | Si scarica da tak.gov con un conto gratuito: il file `takserver-docker-hardened-<versione>.zip`. Lo stack non lo può scaricare per te e non lo contiene. Provato con la 5.8 |

Facoltativi, si possono aggiungere dopo: un conto presso un fornitore di posta (per gli avvisi via email, per
"Password dimenticata?" nel login e per le email del portale) e un archivio fuori dal server per i backup (per esempio
Cloudflare R2).

Se la macchina non è raggiungibile da internet (dietro un router di casa, Starlink, una rete cellulare) serve in più
un relay: vedi [relay-guida.md](relay-guida.md).

## 1. Il comando nel terminale

Entra nel server e lancia:

```
sudo apt-get update && sudo apt-get install -y git
sudo git clone https://github.com/andrealorenzofiorini/takit-stack /opt/takit-stack
sudo bash /opt/takit-stack/installa.sh
```

Finché il repository è privato, il secondo comando chiede un nome utente e una chiave di lettura di GitHub.

`installa.sh` fa due domande e fa scegliere due password. Mentre scrivi una password non si vede niente: è normale.

1. **Dominio di questo server**: il nome preparato sopra (`tak.esempio.it`).
2. **Profilo**: `centrale` (premi Invio).
3. **La password di `akadmin`**, scritta due volte. È il primo amministratore del login: con questo nome e questa
   password entrerai nel login e nella console. Almeno 12 caratteri, senza lettere accentate. Sul server non viene
   conservata: se ne tiene solo l'impronta, finché il login non l'ha presa. Al primo accesso dal login, a chi
   amministra si chiede anche di configurare un **codice dal telefono** (secondo fattore): tieni pronta un'app per i
   codici, per esempio Google Authenticator, Microsoft Authenticator o FreeOTP.
4. **La password dell'accesso diretto**, scritta due volte. Serve per entrare nella console la prima volta, e per
   rientrare se un giorno il login non dovesse funzionare. Diversa dalla prima. Conservale tutte e due.

Alla fine dice l'indirizzo da aprire: `https://<indirizzo del server>:19392/`. Dice anche come vede il collegamento a
internet della macchina: se avvisa che da fuori non è raggiungibile, sistemalo prima di andare avanti.

Da questo momento **Ingresso e Login si installano da soli**, uno dopo l'altro: non serve aspettarli nel terminale.

Si può rilanciare senza danni: non tocca quello che c'è già.

## 2. Il primo accesso

Apri `https://<indirizzo del server>:19392/` nel browser.

- Il browser avvisa che il certificato non è riconosciuto: **è previsto** (il certificato vero arriva con il modulo
  Ingresso). Vai avanti.
- Entra con la password scelta al passo 1.

Sei nel **Riepilogo** della console. In alto dice che cosa c'è da fare.

## 3. La guida della prima installazione

In cima al Riepilogo c'è la carta **"Prima installazione"**. La console installa da sola i moduli necessari, uno alla
volta; la carta dice a che punto è e ti chiede, in ordine, le sole cose che puoi dare tu. Si fanno lì, senza cambiare
pagina, e **anche mentre un modulo si sta installando**: quello che mandi viene sistemato appena la console è libera.

1. **La password del primo amministratore**: già fatta, l'hai scelta nel terminale. (Se l'avevi saltata, la carta ti
   dà il comando da lanciare sul server.)
2. **Carica il pacchetto del TAK Server**: il file `takserver-docker-hardened-<versione>.zip` scaricato da tak.gov.
3. **Scrivi i dati dei certificati**: organizzazione, unità, città, regione, paese, e un nome per ciascuna delle due
   autorità che li firmano (radice e intermedia: due nomi diversi). **Scegli con calma: non si cambiano senza
   arruolare di nuovo tutti i telefoni.**

Che cosa fa la console da sola, nell'ordine:

- **Ingresso (Caddy)**: si procura i certificati pubblici per i tuoi nomi. Se le due righe del dominio non sono a
  posto, è qui che si vede.
- **Login unico (Authentik)**: qualche minuto. Appena c'è, `akadmin` riceve la password che hai scelto, e la console
  si apre anche dal suo indirizzo vero, `https://admin.<dominio>`.
- **TAK Server**: parte da solo quando ha il pacchetto e i dati (passi 2 e 3). È il più lungo, una decina di minuti.
- **Portale di arruolamento (TAK Portal)**: subito dopo il TAK Server. Qualche minuto.

Non c'è nessun "Installa" da premere. Se un'installazione non riesce, la console **non riprova da sola**: la carta lo
dice in rosso. Apri la pagina di quel modulo, leggi l'ultima operazione, premi **Installa**: quando riesce, le
successive ripartono da sole.

Quando i moduli ci sono tutti la carta sparisce. Sistema, Sorveglianza e Accesso al server ci sono già: li ha messi
`installa.sh`.

Il login non resta mai aperto al primo che passa: finché `akadmin` non ha ricevuto la tua password ne ha una
provvisoria, a caso, che non conosce nessuno.

## 4. I moduli aggiuntivi

Sono a tua scelta: il sistema funziona anche senza. Si aggiungono dal **Catalogo dei moduli**, nel Riepilogo, e si
possono togliere. Due conviene metterli subito:

- **Backup**: copie cifrate ogni notte. La console fa scaricare una volta sola la chiave dei backup: **senza quella
  chiave i backup non si riaprono**. Conservala fuori dal server.
- **Posta di servizio**: senza, gli avvisi della sorveglianza si vedono solo aprendo la console. Con la posta, da sola
  e senza scriverla altrove: nella pagina del login compare **"Password dimenticata?"** (chi l'ha scordata ne sceglie
  una nuova da un'email), e il portale manda le sue email (Locate per email, l'email ai nuovi utenti, gli avvisi sulle
  richieste di accesso). Impostandola, la console rifà da sola l'installazione di login e portale: il login si ferma
  per un paio di minuti. Per provarla: pagina Posta di servizio, "Invia un'email di prova"; pagina Login unico,
  "Invia un'email di prova dal login".

## 5. Controllare che sia tutto a posto

- Pagina **Sistema** → **"Esegui il collaudo del server"**. Deve finire con "Collaudo passato".
- Pagina **TAK Server** → **"Prova l'arruolamento di un utente"**, dopo aver creato un utente dal portale.
- Quando il login funziona, chiudi il **accesso diretto** dal Riepilogo (si riapre dal terminale, con
  `sudo python3 /opt/takit-stack/console/takit_console.py apri-accesso --impianto /etc/takit-stack/impianto.json`).
  L'accesso diretto non chiede il codice dal telefono: per questo va tenuto chiuso.
- **Telefono perso o cambiato**: pagina Login unico → **"Rimuovi il codice di un utente"**; al prossimo accesso il login
  ne fa configurare uno nuovo. Se non entra più nessun amministratore, riapri l'accesso diretto dal terminale (comando
  qui sopra) e premi lo stesso pulsante da lì.

## Dopo

- **Utenti, gruppi e telefoni** si gestiscono dal portale: `https://takportal.<dominio>`. I gruppi creati lì diventano
  i canali del TAK Server.
- **Che cosa cambia in una versione**: [novita.md](novita.md), che è anche il testo delle release su GitHub. Dice
  se la versione fa ripartire il TAK Server.
- **Aggiornare**: pagina Sistema → **"Aggiorna tutto"**. Fa un backup, aggiorna lo stack e i moduli che hanno una
  versione nuova compatibile, poi il collaudo, e alla fine dice che cosa ha fatto. Non parte mai da solo.
- **Se serve aiuto**: pagina Sistema → **"Prepara un rapporto per l'assistenza"**. Il file non contiene password.

## Dove stanno le cose sul server

| Che cosa | Dove |
|---|---|
| Lo stack | `/opt/takit-stack` |
| Il file dell'impianto e i segreti | `/etc/takit-stack` (mai da copiare in giro) |
| I dati dei moduli | `/var/lib/takit-stack/dati` |
| I backup | `/var/lib/takit-stack/copie` |

## Che cosa non è stato provato

- L'installazione automatica di TAK Server e portale: il laboratorio automatico la prova fino al login (non ha il
  pacchetto del TAK Server); il passaggio "pacchetto e dati dati → il TAK Server parte da solo → poi il portale" è
  provato solo con le prove al banco.
- La carta "Prima installazione" usata davvero da un browser: guardata in anteprima, mai su un server nuovo.

- Questa guida seguita da zero da un'altra persona.
- I passi 1-4 su un fornitore diverso da Hetzner.
- Un server con meno di 8 GB di memoria.
