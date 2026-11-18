// Prova dei due collegamenti del portale, fatta da dentro il suo contenitore (lo lancia servizi/comune.sh con
// "docker exec -i ... node -"). E' un programma dello stack takit, non di TAK Portal: legge le impostazioni
// che il portale usa davvero (data/settings.json) e fa le stesse due strade che fa lui:
//   - il login (Authentik), con la chiave scritta nelle impostazioni;
//   - il TAK Server sulla porta 8443, con il certificato e le autorita' scritti nelle impostazioni. Come fa
//     TAK Portal, si controlla che il certificato del server sia firmato da quelle autorita', non il nome.
// Risponde con una riga per cosa, che comune.sh traduce in parole:
//   LOGIN PRONTO | LOGIN NON-AMMINISTRATORE <utente> | LOGIN RIFIUTATO <codice> | LOGIN NON-RISPONDE <motivo>
//   TAK PRONTO <versione> | TAK RIFIUTATO <codice> | TAK NON-RISPONDE <motivo>
//   AMMINISTRATORE SI | AMMINISTRATORE NO <codice>
//   CANALI SI | CANALI NO          (la memoria dei canali di chi e' collegato; se non si sa, nessuna riga)
// Solo libreria standard di Node.
"use strict";
const fs = require("fs");
const https = require("https");
const path = require("path");
const tls = require("tls");

const pulito = (t) => String(t == null ? "" : t).replace(/[^A-Za-z0-9 ._:()\/-]/g, " ").replace(/\s+/g, " ").trim().slice(0, 90);
const cartella = process.env.TAKIT_CARTELLA_DEL_PORTALE || process.cwd();
const percorso = (p) => (path.isAbsolute(p) ? p : path.join(cartella, p));

let S = {};
try {
  S = JSON.parse(fs.readFileSync(percorso("data/settings.json"), "utf8"));
} catch (e) {
  console.log("LOGIN NON-RISPONDE il portale non ha ancora le sue impostazioni");
  console.log("TAK NON-RISPONDE il portale non ha ancora le sue impostazioni");
  process.exit(0);
}

async function login() {
  const base = String(S.AUTHENTIK_URL || "").replace(/\/+$/, "");
  try {
    const r = await fetch(base + "/api/v3/core/users/me/", {
      headers: { Authorization: "Bearer " + String(S.AUTHENTIK_TOKEN || ""), Accept: "application/json" },
      signal: AbortSignal.timeout(10000),
    });
    if (r.status !== 200) return console.log("LOGIN RIFIUTATO " + r.status);
    const utente = ((await r.json()) || {}).user || {};
    console.log(utente.is_superuser === true ? "LOGIN PRONTO" : "LOGIN NON-AMMINISTRATORE " + pulito(utente.username));
  } catch (e) {
    console.log("LOGIN NON-RISPONDE " + pulito((e && e.cause && (e.cause.code || e.cause.message)) || (e && e.message)));
  }
}

function chiedi(opzioni, indirizzo, intero) {
  return new Promise((fatto) => {
    const u = new URL(indirizzo);
    const r = https.request(
      { ...opzioni, host: u.hostname, port: u.port || 443, path: u.pathname + u.search, method: "GET", headers: { Accept: "application/json" } },
      (risposta) => {
        if (!intero) {
          risposta.destroy(); // basta sapere se la porta si apre: l'elenco non serve
          return fatto({ codice: risposta.statusCode, testo: "" });
        }
        let testo = "";
        risposta.setEncoding("utf8");
        risposta.on("data", (pezzo) => { if (testo.length < 20000) testo += pezzo; });
        risposta.on("end", () => fatto({ codice: risposta.statusCode, testo }));
      }
    );
    r.setTimeout(10000, () => r.destroy(new Error("non risponde in tempo")));
    r.on("error", (e) => fatto({ errore: pulito(e.code || e.message) }));
    r.end();
  });
}

async function tak() {
  const base = String(S.TAK_URL || "").replace(/\/+$/, "");
  let opzioni;
  try {
    opzioni = {
      pfx: fs.readFileSync(percorso(String(S.TAK_API_P12_PATH || ""))),
      passphrase: String(S.TAK_API_P12_PASSPHRASE || ""),
      ca: fs.readFileSync(percorso(String(S.TAK_CA_PATH || ""))),
      rejectUnauthorized: true,
      checkServerIdentity: () => undefined,
    };
  } catch (e) {
    return console.log("TAK NON-RISPONDE non leggo il certificato del portale (" + pulito(e.code || e.message) + ")");
  }
  try {
    tls.createSecureContext({ pfx: opzioni.pfx, passphrase: opzioni.passphrase });
  } catch (e) {
    return console.log("TAK NON-RISPONDE il certificato del portale non si apre con la sua password");
  }
  const versione = await chiedi(opzioni, base + "/api/version", true);
  if (versione.errore) return console.log("TAK NON-RISPONDE " + versione.errore);
  if (versione.codice === 401 || versione.codice === 403) return console.log("TAK RIFIUTATO " + versione.codice);
  console.log("TAK PRONTO " + (versione.codice === 200 ? pulito(versione.testo.replace(/["{}]/g, " ")).slice(0, 40) || "?" : "?"));
  const certificati = await chiedi(opzioni, base + "/api/certadmin/cert", false);
  if (!certificati.errore) console.log(certificati.codice === 200 ? "AMMINISTRATORE SI" : "AMMINISTRATORE NO " + certificati.codice);
  const memoria = await chiedi(opzioni, base + "/api/groups/groupCacheEnabled", true);
  if (!memoria.errore && memoria.codice === 200) {
    try {
      const d = JSON.parse(memoria.testo).data;
      if (d === true || d === false) console.log(d ? "CANALI SI" : "CANALI NO");
    } catch (e) { /* risposta che non capisco: non si dice nulla */ }
  }
}

login().then(tak).then(() => process.exit(0), () => process.exit(0));
