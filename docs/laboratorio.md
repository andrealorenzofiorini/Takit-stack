# La prima prova su un server

Tutto quello che c'è in questo repository è stato provato con servizi finti. Questa pagina dice che cosa serve
per la prima prova vera e che cosa ci si aspetta di trovare rotto.

## Che cosa serve

| Cosa | Chi | Note |
|---|---|---|
| Un server temporaneo Hetzner, Ubuntu 24.04, almeno 4 GB di memoria | Andrea | Si spegne e si cancella a fine prova |
| Un sottodominio di prova, per esempio `lab.takit.org`, con `*.lab.takit.org` che punta al server | Andrea | Su Cloudflare, senza la nuvola arancione |
| Il pacchetto Docker di TAK Server 5.8 da tak.gov | Andrea | Va caricato sul server. Non in chat e non nel repository |
| Nome utente e password SMTP di Brevo | Andrea | Vanno scritti nel file dei segreti, sul server |
| Le chiavi dell'archivio Cloudflare R2 (un contenitore di prova) | Andrea | Come sopra |

## Che cosa si fa, in ordine

1. Docker sul server, poi questo repository in `/opt/takit-stack`.
2. Il file dell'impianto in `/etc/takit-stack/impianto.json` (profilo, dominio, posta, copie).
3. `takit_console.py apri-accesso`: apre il secondo accesso alla console e mostra la password. Da qui in poi si
   lavora dal browser.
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
