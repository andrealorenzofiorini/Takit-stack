# Creare un relay e collegarlo: guida passo passo

Per chi amministra lo stack. Serve quando la macchina dello stack non è raggiungibile da internet (dietro un router,
dietro Starlink o una rete cellulare, o perché si sposta): vedi il modulo **Collegamento**.

Il relay è una macchina piccola in affitto, con un indirizzo pubblico fisso. Non contiene dati e non può leggere
niente: gira alla macchina dello stack, dentro un tunnel cifrato, quello che arriva sulle sue porte.

La guida usa Hetzner, ma va bene qualunque fornitore che dia una macchina Ubuntu con un indirizzo pubblico e chieda
una "chiave SSH" alla creazione. I nomi delle voci nei pannelli cambiano spesso: se una voce si chiama in modo un po'
diverso, è quella.

## Prima di cominciare: i costi

- La macchina si paga **a ore**, fino a un tetto mensile; si smette di pagare solo **cancellandola** (spenta si paga lo
  stesso). Per una prova di qualche ora sono pochi centesimi.
- L'indirizzo pubblico IPv4 si paga a parte (circa mezzo euro al mese).
- Nel 2026 i prezzi sono cambiati più volte e i modelli più economici a volte non si possono creare. **Il prezzo vero
  è quello che il pannello mostra accanto al modello, prima di premere l'ultimo pulsante: guardalo lì.**
- Al relay basta il modello più piccolo che c'è: inoltra pacchetti e basta.

## A. La chiave, dalla console dello stack

1. Console dello stack → **Collegamento** → **"Prepara la chiave per il relay"**.
2. Nel risultato c'è una riga che comincia con `ssh-ed25519`. Copiala tutta, fino in fondo.

È una chiave pubblica: si può mostrare. Quella privata resta sulla macchina dello stack.

## B. Il relay, dal pannello del fornitore (Hetzner)

1. Entra in <https://console.hetzner.com> e apri il progetto.
2. Menu a sinistra: **Servers** → **Add server**.
3. **Type**: il modello più piccolo che si può scegliere. Guarda il prezzo.
4. **Location**: una qualunque in Europa.
5. **Image**: **Ubuntu 24.04**.
6. **Networking**: lascia acceso **Public IPv4**. Senza, il relay non serve a niente.
7. **SSH key**: **Add SSH key**, incolla la riga copiata al punto A, dalle un nome (per esempio `takit-stack`).
   **Questo passo non si può fare dopo**: senza la chiave lo stack non entra nel relay, e la macchina va rifatta.
8. **Volumes**, **Backups**, **Placement groups**, **Labels**, **Cloud config**: niente.
9. **Firewalls**: per la prima prova niente. Vedi più sotto "Il muro del fornitore".
10. **Name**: per esempio `takit-relay`.
11. **Create & Buy now**.
12. Dopo mezzo minuto la macchina compare nell'elenco con il suo **indirizzo IPv4** (quattro numeri): copialo.

## C. Il collegamento, dalla console dello stack

1. **Collegamento** → **"Collega il relay"**.
2. **Indirizzo del relay**: i quattro numeri.
3. **Utente del relay**: `root` (sulle macchine Hetzner; su altri fornitori spesso `ubuntu`).
4. **Porta del tunnel**: `51820`.
5. Deve finire con "✔ Questa macchina è collegata al relay ...".

Se dice che non riesce a entrare: la chiave non è stata incollata alla creazione (punto B.7), oppure l'utente è un
altro. Se dice che il relay non risponde sulla porta: c'è un muro del fornitore (vedi sotto), oppure la rete da cui
esce la macchina blocca quella porta: riprova con `443`.

## D. I nomi del dominio

Dove si gestisce il dominio (per takit: Cloudflare), due righe di tipo **A** devono portare all'indirizzo del relay:

| Nome | Valore |
|---|---|
| il dominio della macchina, per esempio `campo.takit.org` | l'indirizzo del relay |
| lo stesso con l'asterisco davanti: `*.campo.takit.org` | l'indirizzo del relay |

Su Cloudflare la nuvola accanto alla riga deve essere **grigia** ("solo DNS"): con la nuvola arancione passa solo il
web, e i telefoni non si collegano al TAK Server.

Poi **Collegamento** → **"Misura la rete"**: deve dire che i nomi portano al relay. I cambi dei nomi possono metterci
qualche minuto.

## E. La prova

1. **Collegamento** → **"Prova le porte dall'esterno"**: una riga per porta, tutte con ✔ (quelle con il puntino sono di
   moduli non installati).
2. La prova vera: un telefono **in rete cellulare, con il Wi-Fi spento**, che apre la pagina del portale e si collega
   al TAK Server.

## Il muro del fornitore

Se al relay è applicato un "Firewall" del fornitore, deve lasciar entrare:

- **TCP 22**: è da lì che lo stack entra nel relay;
- **UDP 51820 e UDP 443**: il tunnel (tutte e due, anche se ne usi una);
- **TCP**: le porte che "Collega il relay" elenca alla fine (di solito 80, 443, 8089, 8443, 8446).

Senza nessun Firewall applicato, su Hetzner entra tutto: per una prova di qualche ora va bene. Per un relay che resta
acceso conviene metterlo, con queste regole.

Quando installi un modulo che ha una porta nuova lo stack la dice al relay da solo; **nel muro del fornitore va
aggiunta a mano**.

## Tornare indietro

1. **Collegamento** → **"Scollega il relay"**.
2. Rimetti i nomi del dominio com'erano.
3. Dal pannello del fornitore **cancella** la macchina (Delete): è l'unico modo per smettere di pagarla.

## Se qualcosa va storto e la console non si apre più

La console ha un **secondo accesso** che non passa né dal relay né dai nomi: `https://<indirizzo della macchina>:19392`,
dalla stessa rete della macchina (o dal suo indirizzo pubblico, se ne ha uno), con la password scelta
all'installazione. Il browser avvisa che il certificato non è riconosciuto: è previsto. Da lì si può scollegare il
relay.

**Prima di far passare tutto da un relay, controlla che il secondo accesso sia ancora aperto** (il Riepilogo lo
ricorda finché lo è). Se l'hai chiuso, si riapre solo dal terminale della macchina, con
`takit_console.py apri-accesso`.

## Che cosa non è ancora stato provato

Al 2/12/2026 il modulo è provato solo con un relay finto, sulla stessa macchina dello stack (laboratorio
automatico). Non ancora: un relay vero in affitto, un telefono vero, una macchina dietro un router di casa o una rete
cellulare.
