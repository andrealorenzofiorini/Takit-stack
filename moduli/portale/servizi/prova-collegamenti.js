// Prova dei due collegamenti del portale, fatta da dentro il suo contenitore (lo lancia servizi/comune.sh con
// "docker exec -i ... node -"). E' un programma dello stack takit, non di TAK Portal: legge le impostazioni
// che il portale usa davvero (data/settings.json) e fa le stesse due strade che fa lui:
//   - il login (Authentik), con la chiave scritta nelle impostazioni;
//   - il TAK Server sulla porta 8443, con il certificato e le autorita' scritti nelle impostazioni. Come fa
//     TAK Portal, si controlla che il certificato del server sia firmato da quelle autorita', non il nome.
// Risponde con una riga per cosa, che comune.sh traduce in parole:
//   LOGIN PRONTO | LOGIN NON-AMMINISTRATORE <utente> | LOGIN RIFIUTATO <codice> | LOGIN NON-RISPONDE <motivo>
//   TAK PRONTO <versione> | TAK RIFIUTATO <codice> | TAK NON-RISPONDE <motivo>
//   TAK MUTO <secondi> <indirizzo>   il TAK Server ha riconosciuto il portale ma la risposta non e' arrivata in tempo
//   TEMPO <secondi>                  la prima risposta e' arrivata, ma dopo parecchio
//   AMMINISTRATORE SI | AMMINISTRATORE NO <codice>
//   CANALI SI | CANALI NO          (la memoria dei canali di chi e' collegato; se non si sa, nessuna riga)
//   POSTA PRONTA <server> | POSTA SPENTA | POSTA INCOMPLETA | POSTA RIFIUTATA | POSTA NON-RISPONDE <motivo> | POSTA NON-SO
//                                  (5/12/2026) la posta con cui il portale manda le sue email: si apre il collegamento
//                                  con il fornitore e ci si presenta con nome utente e chiave, senza mandare niente
// Solo libreria standard di Node, tranne per la posta: li' si usa nodemailer, la libreria con cui il portale manda
// davvero (e con le sue stesse scelte, compresa quella di non controllare il certificato del fornitore).
"use strict";
const fs = require("fs");
const dns = require("dns");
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

// Una domanda al TAK Server. Tiene il conto di dove si e' arrivati (porta, cifratura, risposta) e di quanto
// tempo e' passato: se la risposta non arriva, cosi' si sa che cosa non ha funzionato.
function chiedi(opzioni, indirizzo, intero, attesa) {
  return new Promise((fatto) => {
    const u = new URL(indirizzo);
    const inizio = Date.now();
    const secondi = () => Math.round((Date.now() - inizio) / 1000);
    let fase = "porta";
    let scaduto = false;
    const r = https.request(
      { ...opzioni, host: u.hostname, port: u.port || 443, path: u.pathname + u.search, method: "GET", headers: { Accept: "application/json" } },
      (risposta) => {
        if (!intero) {
          risposta.destroy(); // basta sapere se la porta si apre: l'elenco non serve
          return fatto({ codice: risposta.statusCode, testo: "", secondi: secondi() });
        }
        let testo = "";
        risposta.setEncoding("utf8");
        risposta.on("data", (pezzo) => { if (testo.length < 20000) testo += pezzo; });
        risposta.on("end", () => fatto({ codice: risposta.statusCode, testo, secondi: secondi() }));
      }
    );
    r.on("socket", (presa) => {
      presa.once("connect", () => { fase = "cifratura"; });
      presa.once("secureConnect", () => { fase = "risposta"; });
    });
    r.setTimeout(attesa, () => { scaduto = true; r.destroy(new Error("tempo scaduto")); });
    r.on("error", (e) => fatto({ errore: pulito(e.code || e.message), fase, scaduto, secondi: secondi() }));
    r.end();
  });
}

// Quanto si aspetta il TAK Server. La prima risposta dopo un riavvio puo' farsi aspettare parecchio.
const ATTESA_PRIMA = Number(process.env.TAKIT_ATTESA_TAK) || 90000;
const ATTESA_DOPO = Number(process.env.TAKIT_ATTESA_TAK) || 30000;
const LENTA = Number(process.env.TAKIT_RISPOSTA_LENTA) || 10;      // secondi oltre i quali lo si dice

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
  // a quale indirizzo porta il nome del TAK Server, visto da qui: dentro lo stack deve essere il suo contenitore
  let dove = "";
  try {
    dove = (await dns.promises.lookup(new URL(base).hostname)).address;
  } catch (e) {
    return console.log("TAK NON-RISPONDE il nome " + pulito(new URL(base).hostname) + " qui dentro non porta da nessuna parte");
  }
  const versione = await chiedi(opzioni, base + "/api/version", true, ATTESA_PRIMA);
  if (versione.errore) {
    if (versione.fase === "risposta" && versione.scaduto) return console.log("TAK MUTO " + versione.secondi + " " + pulito(dove));
    const motivo = versione.fase === "porta"
      ? (versione.scaduto ? "la porta 8443 non si apre" : "la porta 8443 e' chiusa: " + versione.errore)
      : versione.fase === "cifratura"
        ? (versione.scaduto ? "la porta si apre ma il collegamento cifrato non parte" : "il collegamento cifrato non riesce: " + versione.errore)
        : "il collegamento e' caduto: " + versione.errore;
    return console.log("TAK NON-RISPONDE " + motivo + ", indirizzo " + pulito(dove));
  }
  if (versione.codice === 401 || versione.codice === 403) return console.log("TAK RIFIUTATO " + versione.codice);
  console.log("TAK PRONTO " + (versione.codice === 200 ? pulito(versione.testo.replace(/["{}]/g, " ")).slice(0, 40) || "?" : "?"));
  if (versione.secondi >= LENTA) console.log("TEMPO " + versione.secondi);
  const certificati = await chiedi(opzioni, base + "/api/certadmin/cert", false, ATTESA_DOPO);
  if (!certificati.errore) console.log(certificati.codice === 200 ? "AMMINISTRATORE SI" : "AMMINISTRATORE NO " + certificati.codice);
  const memoria = await chiedi(opzioni, base + "/api/groups/groupCacheEnabled", true, ATTESA_DOPO);
  if (!memoria.errore && memoria.codice === 200) {
    try {
      const d = JSON.parse(memoria.testo).data;
      if (d === true || d === false) console.log(d ? "CANALI SI" : "CANALI NO");
    } catch (e) { /* risposta che non capisco: non si dice nulla */ }
  }
}

const ACCESO = ["1", "true", "yes", "on"];        // come lo legge TAK Portal (services/env.js)
async function posta() {
  if (!ACCESO.includes(String(S.EMAIL_ENABLED || "").trim().toLowerCase())) return console.log("POSTA SPENTA");
  if (!String(S.SMTP_HOST || "").trim() || !String(S.SMTP_FROM || "").trim()) return console.log("POSTA INCOMPLETA");
  let nodemailer;
  try {
    nodemailer = require(require.resolve("nodemailer", { paths: [cartella, process.cwd()] }));
  } catch (e) {
    return console.log("POSTA NON-SO");
  }
  // le stesse opzioni di services/email.service.js (getTransport), con tempi brevi
  const t = nodemailer.createTransport({
    host: String(S.SMTP_HOST).trim(),
    port: Number.parseInt(String(S.SMTP_PORT || "587"), 10) || 587,
    secure: ACCESO.includes(String(S.SMTP_SECURE || "").trim().toLowerCase()),
    auth: S.SMTP_USER ? { user: String(S.SMTP_USER), pass: String(S.SMTP_PASS || "") } : undefined,
    tls: { rejectUnauthorized: false },
    connectionTimeout: 10000, greetingTimeout: 10000, socketTimeout: 15000,
  });
  try {
    await t.verify();
    console.log("POSTA PRONTA " + pulito(S.SMTP_HOST));
  } catch (e) {
    // del guasto si dice il codice, non il testo: quello del fornitore puo' contenere il nome utente
    if (e && (e.code === "EAUTH" || e.responseCode === 535)) console.log("POSTA RIFIUTATA");
    else console.log("POSTA NON-RISPONDE " + pulito((e && e.code) || "errore"));
  } finally {
    try { t.close(); } catch (_) { /* niente */ }
  }
}

login().then(tak).then(posta).then(() => process.exit(0), () => process.exit(0));
