# La prima prova su un server

Tutto quello che c'è in questo repository è stato provato con servizi finti. Questa pagina dice che cosa serve
per la prima prova vera e che cosa ci si aspetta di trovare rotto.

## Che cosa serve

| Cosa | Chi | Note |
|---|---|---|
| Un server temporaneo Hetzner, Ubuntu 24.04, almeno 4 GB di memoria | Andrea | Si spegne e si cancella a fine prova |
| Un sottodominio di prova, per esempio `lab.takit.org`: due voci, `lab` e `*.lab`, che puntano al server | Andrea | Su Cloudflare, senza la nuvola arancione |
| Il pacchetto Docker di TAK Server 5.8 da tak.gov | Andrea | Si carica dalla console, nella pagina del TAK Server. Non in chat e non nel repository |
| Nome utente e password SMTP di Brevo | Andrea | Vanno scritti nel file dei segreti, sul server |
| Le chiavi dell'archivio Cloudflare R2 (un contenitore di prova) | Andrea | Come sopra |

## Che cosa si fa, in ordine

1. Questo repository in `/opt/takit-stack` (è privato: serve una chiave di sola lettura, come per `Takit-admin`).
2. `sudo bash /opt/takit-stack/installa.sh`: installa Docker e la console, chiede dominio e profilo e fa
   scegliere la password del secondo accesso.
3. Da qui in poi si lavora dal browser, sulla porta 19392. Posta e archivio delle copie si aggiungono al file
   dell'impianto.
4. Dalla console: "Installa" su Ingresso, poi su Login. I segreti che può creare li crea il motore; dice quali
   vanno scritti a mano.
4. `motore.py accendi`: accende ingresso e login. Si guarda se le pagine rispondono con il certificato.
5. Si installano i servizi di sistema di console, sorveglianza e copie (i file li ha scritti il motore).
6. Si entra nella console passando dal login. Le tre prove della tappa 2 con i servizi veri: il modulo di
   esempio, una copia completa riaperta, un modulo spento che fa arrivare l'email.
7. Si scrivono i servizi di TAK Server e del portale, guardandoli partire.
8. Si collegano i quattro moduli tra loro. È il lavoro più lungo.
9. La prova di ripristino: server nuovo, ultima copia, tutto torna.

## Che cosa non è stato verificato

- **Nessun contenitore è mai stato acceso.** Docker Compose legge il progetto senza errori, ma non è la stessa cosa.
- **Il file dei servizi di Authentik** segue lo schema ufficiale ma non è stato confrontato riga per riga con
  quello della versione che si installerà (le cartelle montate vanno controllate).
- **Il login davanti alla console**: il blocco dell'ingresso è lo stesso che funziona oggi su `admin.takit.org`,
  ma l'applicazione dentro Authentik va creata a mano la prima volta.
- **L'email verso Brevo e il caricamento su R2**: provati solo contro un fornitore finto (la posta) o non
  provati affatto (R2, il cui codice però è quello in uso oggi).
- **I servizi di sistema**: scritti, mai installati.
- **TAK Server e portale**: non c'è ancora nulla.

## Diario del laboratorio

Server di prova Hetzner, Ubuntu 24.04, dominio `lab.takit.org`. Quello che si è visto davvero, in ordine.

| Quando | Che cosa | Com'è andata |
|---|---|---|
| 16/11/2026 | `installa.sh` | Arriva in fondo. La porta del secondo accesso non si apriva: lo script stringeva i permessi dei file scritti dopo. Corretto (`6c58252`) |
| 16/11/2026 | Secondo accesso, porta 19392 | Funziona, con la password scelta dal terminale |
| 16/11/2026 | "Installa" su Ingresso (Caddy) | Funziona al primo colpo. `https://lab.takit.org` risponde con il certificato vero |
| 16/11/2026 | "Installa" su Login (Authentik 2026.8.3) | Parte e risponde su `authentik.lab.takit.org`. La prima impostazione va aperta dall'indirizzo di base: l'indirizzo lungo `/if/flow/initial-setup/` viene rifiutato da questa versione |

Da ricordare: finché l'amministratore del login non ha scelto la sua password, chiunque apra per primo quella
pagina può farlo al posto suo. Va fatto subito dopo l'installazione.
