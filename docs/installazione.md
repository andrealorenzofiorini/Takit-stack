# Installare takit-stack

Scritta il 4/12/2026, aggiornata alla versione 2.1.0. È la strada seguita sul server di prova; **non è ancora stata seguita da una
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

Facoltativi, si possono aggiungere dopo: un conto presso un fornitore di posta (per gli avvisi via email) e un
archivio fuori dal server per i backup (per esempio Cloudflare R2).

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

`installa.sh` fa due domande e fa scegliere una password:

1. **Dominio di questo server**: il nome preparato sopra (`tak.esempio.it`).
2. **Profilo**: `centrale` (premi Invio).
3. **La password del secondo accesso**, scritta due volte. Serve per entrare la prima volta, e per rientrare se un
   giorno il login non dovesse funzionare. Conservala.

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

## 3. I moduli necessari

Dalla 2.1.0 **si installano da soli**, uno alla volta, nell'ordine giusto: il Riepilogo, nella carta "Prima
installazione", dice a che punto sono. La console si ferma in un punto solo, dove serve una cosa che puoi dare
soltanto tu: il TAK Server.

1. **Ingresso (Caddy)**. Da solo. Si procura i certificati pubblici per i tuoi nomi: se le due righe del dominio non
   sono a posto, è qui che si vede.
2. **Login unico (Authentik)**. Da solo, qualche minuto. Poi fai subito il passo 3a qui sotto.
3. **TAK Server**. **Aspetta te.** Nella sua pagina carica il pacchetto scaricato da tak.gov, poi premi **Installa**:
   chiede i dati che finiranno in tutti i certificati (organizzazione, unità, città, regione, paese, e un nome per
   ciascuna delle due autorità che li firmano, radice e intermedia: due nomi diversi). **Scegli con calma: non si
   cambiano senza arruolare di nuovo tutti i telefoni.** È il passo più lungo, una decina di minuti.
4. **Portale di arruolamento (TAK Portal)**. Da solo, appena il TAK Server è installato. Qualche minuto.

Se un'installazione non riesce, la console **non riprova da sola**: il Riepilogo lo dice in rosso. Apri la pagina di
quel modulo, leggi l'ultima operazione, premi **Installa**: quando riesce, le successive ripartono da sole.

Sistema, Sorveglianza e Accesso al server ci sono già: li ha messi `installa.sh`.

### 3a. Il primo amministratore del login

Il primo amministratore del login si chiama `akadmin` e lo crea lo stack, con una password a caso che conosce solo il
server. (Prima della 2.1.0 la si sceglieva su una pagina di Authentik aperta a chiunque finché qualcuno non la usava:
adesso quella pagina non si apre più.)

1. Pagina **Login unico** → "Azioni delicate" → **"Scarica la password del primo amministratore"**.
2. Apri `https://authentik.<dominio>`, entra con `akadmin` e quella password.
3. **Cambiala subito** (l'ingranaggio in alto a destra → "Cambia password") e cancella il file scaricato.

Con `akadmin` entri anche nella console dal suo indirizzo vero, `https://admin.<dominio>`. Dopo che la password è
cambiata, il pulsante non ha più niente da consegnare.

Ogni modulo parte dall'ultima versione pubblicata che lo stack ha controllato come compatibile; il risultato
dell'installazione dice quale ha scelto.

## 4. I moduli aggiuntivi

Sono a tua scelta: il sistema funziona anche senza. Si aggiungono dal **Catalogo dei moduli**, nel Riepilogo, e si
possono togliere. Due conviene metterli subito:

- **Backup**: copie cifrate ogni notte. La console fa scaricare una volta sola la chiave dei backup: **senza quella
  chiave i backup non si riaprono**. Conservala fuori dal server.
- **Posta di servizio**: senza, gli avvisi della sorveglianza si vedono solo aprendo la console.

## 5. Controllare che sia tutto a posto

- Pagina **Sistema** → **"Fai il collaudo del server"**. Deve finire con "Collaudo passato".
- Pagina **TAK Server** → **"Prova l'arruolamento di un utente"**, dopo aver creato un utente dal portale.
- Quando il login funziona, chiudi il **secondo accesso** dal Riepilogo (si riapre dal terminale, con
  `sudo python3 /opt/takit-stack/console/takit_console.py apri-accesso --impianto /etc/takit-stack/impianto.json`).

## Dopo

- **Utenti, gruppi e telefoni** si gestiscono dal portale: `https://takportal.<dominio>`. I gruppi creati lì diventano
  i canali del TAK Server.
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
  pacchetto del TAK Server); il passaggio "TAK Server installato → il portale parte da solo" è provato solo con
  le prove al banco.

- Questa guida seguita da zero da un'altra persona.
- I passi 1-4 su un fornitore diverso da Hetzner.
- Un server con meno di 8 GB di memoria.
