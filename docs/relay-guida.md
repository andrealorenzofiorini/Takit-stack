# Creare un relay e collegarlo: guida passo passo

Per gli amministratori dello stack. Serve quando la macchina dello stack non è raggiungibile da internet (dietro un
router, dietro Starlink o una rete cellulare, oppure in movimento): vedere il modulo **Collegamento**.

Il relay è una piccola macchina in affitto, con un indirizzo pubblico fisso. Non contiene dati e non può leggere il
traffico: inoltra alla macchina dello stack, attraverso un tunnel cifrato, ciò che arriva sulle sue porte.

La guida usa Hetzner, ma è adatto qualunque fornitore che offra una macchina Ubuntu con un indirizzo pubblico e
richieda una "chiave SSH" alla creazione. I nomi delle voci nei pannelli cambiano spesso: una voce con un nome
leggermente diverso è comunque quella indicata.

## Prima di iniziare: i costi

- La macchina si paga **a ore**, fino a un tetto mensile; il pagamento cessa solo **eliminandola** (anche spenta
  viene addebitata). Per una prova di qualche ora il costo è di pochi centesimi.
- L'indirizzo pubblico IPv4 si paga a parte (circa mezzo euro al mese).
- Nel 2026 i prezzi sono cambiati più volte e i modelli più economici a volte non sono disponibili. **Il prezzo
  effettivo è quello che il pannello mostra accanto al modello, prima dell'ultimo pulsante: verificarlo lì.**
- Per il relay è sufficiente il modello più piccolo disponibile: si limita a inoltrare pacchetti.

## A. La chiave, dalla console dello stack

1. Console dello stack → **Collegamento** → **"Prepara la chiave per il relay"**.
2. Il risultato contiene una riga che inizia con `ssh-ed25519`. Copiarla per intero, fino in fondo.

È una chiave pubblica: può essere mostrata. La chiave privata resta sulla macchina dello stack.

## B. Il relay, dal pannello del fornitore (Hetzner)

1. Accedere a <https://console.hetzner.com> e aprire il progetto.
2. Menu a sinistra: **Servers** → **Add server**.
3. **Type**: il modello più piccolo disponibile. Verificare il prezzo.
4. **Location**: una qualsiasi in Europa.
5. **Image**: **Ubuntu 24.04**.
6. **Networking**: lasciare attivo **Public IPv4**. Senza, il relay è inutilizzabile.
7. **SSH key**: **Add SSH key**, incollare la riga copiata al punto A e assegnarle un nome (per esempio
   `takit-stack`). **Questo passo non si può eseguire in seguito**: senza la chiave lo stack non può accedere al
   relay, e la macchina va ricreata.
8. **Volumes**, **Backups**, **Placement groups**, **Labels**, **Cloud config**: nessuna impostazione.
9. **Firewalls**: nessuna, per la prima prova. Vedere più sotto "Il firewall del fornitore".
10. **Name**: per esempio `takit-relay`.
11. **Create & Buy now**.
12. Dopo circa mezzo minuto la macchina compare nell'elenco con il suo **indirizzo IPv4** (quattro numeri): copiarlo.

## C. Il collegamento, dalla console dello stack

1. **Collegamento** → **"Collega il relay"**.
2. **Indirizzo del relay**: i quattro numeri.
3. **Utente del relay**: `root` (sulle macchine Hetzner; su altri fornitori spesso `ubuntu`).
4. **Porta del tunnel**: `51820`.
5. L'operazione deve terminare con "✔ Questa macchina è collegata al relay ...".

Se segnala che non riesce ad accedere: la chiave non è stata inserita alla creazione (punto B.7), oppure l'utente è
diverso. Se segnala che il relay non risponde sulla porta: è attivo un firewall del fornitore (vedere sotto), oppure
la rete da cui esce la macchina blocca quella porta: riprovare con `443`.

## D. I nomi del dominio

Nel pannello in cui si gestisce il dominio (per takit: Cloudflare), due record di tipo **A** devono puntare
all'indirizzo del relay:

| Nome | Valore |
|---|---|
| il dominio della macchina, per esempio `campo.esempio.org` | l'indirizzo del relay |
| lo stesso preceduto dall'asterisco: `*.campo.esempio.org` | l'indirizzo del relay |

Su Cloudflare la nuvola accanto al record deve essere **grigia** ("solo DNS"): con la nuvola arancione passa solo il
traffico web, e i telefoni non si collegano al TAK Server.

Poi **Collegamento** → **"Misura la rete"**: deve indicare che i nomi puntano al relay. Le modifiche ai nomi possono
richiedere qualche minuto.

## E. La verifica

1. **Collegamento** → **"Prova le porte dall'esterno"**: una riga per porta, tutte con ✔ (quelle con il puntino
   appartengono a moduli non installati).
2. La verifica definitiva: un telefono **in rete cellulare, con il Wi-Fi spento**, che apre la pagina del portale e si
   collega al TAK Server.

## Il firewall del fornitore

Se al relay è applicato un "Firewall" del fornitore, deve consentire in entrata:

- **TCP 22**: la porta da cui lo stack accede al relay;
- **UDP 51820 e UDP 443**: il tunnel (entrambe, anche se se ne usa una sola);
- **TCP**: le porte elencate al termine di "Collega il relay" (di solito 80, 443, 8089, 8443, 8446).

Senza alcun Firewall applicato, su Hetzner il traffico in entrata è tutto consentito: per una prova di qualche ora è
accettabile. Per un relay destinato a restare attivo è consigliabile applicarlo, con queste regole.

Quando si installa un modulo con una nuova porta, lo stack la comunica automaticamente al relay; **nel firewall del
fornitore va aggiunta manualmente**.

## Annullare il collegamento

1. **Collegamento** → **"Scollega il relay"**.
2. Ripristinare i nomi del dominio come erano in origine.
3. Dal pannello del fornitore **eliminare** la macchina (Delete): è l'unico modo per interrompere il pagamento.

## Se la console non si apre più

La console dispone di un **accesso diretto** che non passa né dal relay né dai nomi: `https://<indirizzo della
macchina>:19392`, dalla stessa rete della macchina (o dal suo indirizzo pubblico, se presente), con la password
impostata all'installazione. Il browser segnala che il certificato non è riconosciuto: è previsto. Da lì si può
scollegare il relay.

**Prima di instradare tutto il traffico attraverso un relay, verificare che l'accesso diretto sia ancora attivo** (il
Riepilogo lo segnala finché lo è). Se è stato disattivato, si riattiva solo dal terminale della macchina, con
`takit_console.py apri-accesso`.

## Non ancora verificato

Al 2/12/2026 il modulo è verificato solo con un relay simulato, sulla stessa macchina dello stack (laboratorio
automatico). Non ancora verificati: un relay reale in affitto, un telefono reale, una macchina dietro un router
domestico o una rete cellulare.
