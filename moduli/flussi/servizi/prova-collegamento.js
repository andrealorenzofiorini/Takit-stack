// Prova, da dentro il contenitore di Node-RED, il collegamento al TAK Server con il certificato di un programma:
// lo stesso che farebbe un flusso (TLS sulla porta 8089, certificato e chiave da /certs, il TAK Server
// riconosciuto con /certs/ca.pem e con il suo nome). Non manda niente: si collega, guarda e chiude.
// Uso: node - <nome> <server> [porta] [cartella]   (lo lancia azioni/controlla.sh con docker exec)
// Scrive una riga: "ok", oppure "errore: <che cosa>". Esce sempre con 0.
"use strict";
const fs = require("fs");
const tls = require("tls");
const path = require("path");

const [nome, server, portaScritta, cartellaScritta] = process.argv.slice(2);
const porta = Number(portaScritta || 8089);
const cartella = cartellaScritta || "/certs";
let detto = false;
function di(riga) {
    if (!detto) { detto = true; console.log(riga); }
}
let presa;
try {
    presa = tls.connect({
        host: server, port: porta, servername: server,
        cert: fs.readFileSync(path.join(cartella, nome + ".pem")),
        key: fs.readFileSync(path.join(cartella, nome + ".key")),
        ca: fs.readFileSync(path.join(cartella, "ca.pem")),
        rejectUnauthorized: true
    }, () => {
        if (!presa.authorized) {
            di("errore: il TAK Server non si fa riconoscere (" + presa.authorizationError + ")");
            presa.end();
            return;
        }
        // con TLS 1.3 il server controlla il certificato del programma dopo che il collegamento sembra fatto: se
        // non lo accetta chiude subito. Si aspetta un momento prima di dire "ok".
        setTimeout(() => { di("ok"); presa.end(); }, 1500);
    });
} catch (e) {
    di("errore: non leggo i file del certificato (" + (e.code || e.message) + ")");
    process.exit(0);
}
presa.setTimeout(10000, () => { di("errore: il TAK Server non risponde entro 10 secondi"); presa.destroy(); });
presa.on("error", (e) => {
    const quale = e.code || "";
    if (quale === "ENOTFOUND" || quale === "EAI_AGAIN") di("errore: non trovo " + server + " (il TAK Server è acceso?)");
    else if (quale === "ECONNREFUSED") di("errore: il TAK Server non accetta collegamenti sulla porta " + porta);
    else if (/certificate|self.signed|unable to verify|altname/i.test(e.message)) di("errore: il TAK Server non si fa riconoscere (" + e.message + ")");
    else di("errore: " + (quale ? quale + " " : "") + e.message);
});
presa.on("close", () => di("errore: il TAK Server ha chiuso il collegamento (non accetta questo certificato?)"));
