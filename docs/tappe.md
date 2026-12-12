# Tappe

> **Documento dei primi giorni, fermo al 18/11/2026.** È il piano con cui lo stack è partito; lo si tiene come
> storia. Da allora il lavoro procede per versioni: che cosa c'è in ognuna è in [novita.md](novita.md), il perché
> di ogni scelta in [decisioni.md](decisioni.md), che cosa è provato e che cosa no nel [README](../README.md).

Ogni tappa ha un risultato che si può provare. Non si passa alla successiva finché le prove non passano.
Il server takit in funzione non viene toccato fino alla tappa 5, che è una decisione a parte.

**Regola che vale per tutte le tappe.** Lo stack deve restare espandibile: a ogni tappa il modulo dell'estensione
di esempio deve fare tutto quello che fanno i moduli veri (essere controllato, acceso, mostrato nella console,
copiato, sorvegliato) **senza modificare lo stack**. Se non ci riesce, la tappa non è chiusa.

## Tappa 0 — La mappa (fatta, 16/11/2026)

**Risultato.** Le schede di tutti i moduli, le interfacce, i due profili, il programma che li controlla, il piano
di un profilo, le estensioni con un esempio, la creazione guidata di un modulo.

**Prove.**
- `python3 strumenti/controlla.py` non trova errori, da solo e con l'estensione di esempio.
- `python3 strumenti/piano.py` dà il piano dei profili `centrale`, `campo` e di quello dell'esempio.
- Le 65 prove passano, qui e su GitHub.

## Tappa 1 — Il nucleo in laboratorio

**Risultato.** Su una macchina di prova, un comando accende `ingresso`, `identita`, `nucleo-tak` e `portale`,
collegati tra loro. Il formato delle schede passa a 3 con la voce `servizi`. Il motore installa anche la console
(servizi di sistema, indirizzo dietro all'ingresso e al login).

**Serve da Andrea.**
1. Un server temporaneo Hetzner, separato da quello di takit. Per la prova 8 GB di memoria dovrebbero bastare:
   si conferma alla prima accensione.
2. Il pacchetto Docker di TAK Server 5.8 scaricato da tak.gov. Va caricato sul server di prova, non qui e non
   in chat.
3. Un sottodominio di prova su Cloudflare, per esempio `lab.takit.org`, che punti al server temporaneo.

**Prove.**
1. Un utente chiede l'accesso dal portale, viene approvato e riceve il QR.
2. Un telefono si arruola con il QR e si collega.
3. Un gruppo `tak_...` creato dal portale compare come canale.
4. Spento e riacceso tutto, non si perde niente.
5. Copia su una seconda macchina e ripristino: il telefono si ricollega senza rifare l'arruolamento.
6. Il modulo dell'estensione di esempio si accende insieme agli altri, senza modifiche al motore.

La prova 5 chiude anche un debito del server di oggi: il ripristino non è mai stato provato.

**Da leggere prima di scrivere.** Come infra-TAK collega Authentik e TAK Server (i fatti sono nel suo
`PLATFORM_REFERENCE.md`), e come FastTAK organizza i servizi. Da entrambi si prendono idee e fatti, non codice
(vedi [provenienza.md](provenienza.md)).

**A che punto è (17/11/2026).** In laboratorio, sul server di prova `lab.takit.org`. Il diario è in
[laboratorio.md](laboratorio.md).

| Pezzo | Stato |
|---|---|
| Il motore (`strumenti/motore.py`) e `installa.sh` | Provati sul server vero: installazione con un comando, poi tutto dalla console |
| Servizi di `ingresso` (Caddy) e `identita` (Authentik) | Accesi sul server vero. L'ingresso risponde con il certificato vero; l'amministratore del login è creato |
| Servizi di `nucleo-tak` (TAK Server 5.8, pacchetto hardened) | Installato dalla console sul server vero: immagini costruite dal pacchetto caricato, acceso, amministratore registrato. Non ancora usato da un browser o da un telefono |
| Servizi di `portale` (TAK Portal 2.0.36) | Scritti il 18/11/2026, da provare sul server |
| I collegamenti tra i quattro (utenti LDAP, certificati, arruolamento) | Da fare |
| La console dietro all'ingresso e al login | Da fare: oggi si entra dal secondo accesso |

Nessuna delle sei prove della tappa è ancora superata.

Che cosa serve e che cosa si fa il primo giorno è in [laboratorio.md](laboratorio.md).

## Tappa 2 — La console come portale dei moduli

**Risultato.** La console legge le schede: ogni modulo ha la sua scheda nella pagina, con stato e azioni.
`copie` e `sorveglianza` leggono dalle schede che cosa copiare e che cosa controllare. La posta non passa più
da un indirizzo interno di infra-TAK.

**Prove.**
1. Il modulo dell'estensione di esempio compare nella console con la sua scheda e un suo pulsante, senza toccare
   il codice della console.
2. Una copia contiene tutto quello che le schede dichiarano alla voce `dati`, e niente di dichiarato manca.
3. Un modulo spento a mano fa arrivare l'email di avviso.

**A che punto è.** La tappa si fa a pezzi, perché i primi si provano senza server.

| Pezzo | Che cosa | Stato |
|---|---|---|
| 2a | La console legge le schede: una linguetta per modulo, pulsanti presi dalle schede (formato 2) | Fatto il 16/11/2026. Prova 1 superata, in automatico |
| 2b | La salute dei moduli dalla voce `controllo`; la sorveglianza la legge e avvisa | Fatto il 16/11/2026. Prova 3 superata con servizi finti |
| 2c | Le copie leggono la voce `dati` | Fatto il 16/11/2026. Prova 2 superata con dati finti |
| 2d | La posta diretta, senza passare da infra-TAK | Scritta e provata con un fornitore finto. Verso Brevo va provata in laboratorio |

Le tre prove sono superate **in automatico, con servizi finti**. La tappa si chiude davvero quando le stesse
tre prove passano in laboratorio, con i servizi veri. Manca ancora, da provare lì: il caricamento delle copie
su Cloudflare R2 (il codice è quello della copia di oggi) e l'email vera. Vedi [console.md](console.md).

## Tappa 3 — Rete radio e ICARO come moduli

**Risultato.** `rete-radio` (mesh2tak, richiamato dal suo repository) e il collegamento a `icaro` si accendono
dal profilo.

**Serve da Andrea.** Lo zip aggiornato del codice di ICARO, per verificare il collegamento sul laboratorio.

**Prove.**
1. Un gateway radio di prova si collega al laboratorio e una posizione arriva sulla mappa.
2. Le prove di accettazione di ICARO passano sul laboratorio, con due utenti di agenzie diverse.

## Tappa 4 — Il nodo da campo

**Risultato.** Il profilo `campo` su un piccolo computer: funziona senza internet, ha le carte offline, si
riallinea con il centrale quando c'è un'uscita.

**Prima vanno chiuse** le domande aperte del profilo (login sul nodo, certificati, tipo di server, computer).

**Prove.**
1. Con il cavo di rete staccato: due telefoni sul Wi-Fi del nodo si vedono, con le carte.
2. Una radio LoRa lontana compare sulla mappa del nodo.
3. Riattaccata la rete, quello che è successo sul nodo arriva al centrale.

## Tappa 5 — Passaggio del server centrale

Non è un lavoro di programmazione ma una decisione. Si prende solo se:

- le tappe da 1 a 3 sono chiuse;
- c'è un secondo amministratore;
- c'è un modo provato di passare dal TAK Server di oggi a quello dello stack senza far rifare l'arruolamento;
- c'è un modo provato di tornare indietro.

## Fuori dalle tappe: i debiti del server di oggi

Restano da fare, indipendentemente dallo stack nuovo: campanello esterno della sorveglianza, verifica in due
passaggi su GitHub, decisione sulla CA, prova sul campo della rete radio.
