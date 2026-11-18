// Diagnosi del collegamento tra il portale e il TAK Server, per il rapporto per l'assistenza. Gira dentro il
// contenitore del portale (docker exec -i ... node -), legge le impostazioni che il portale usa davvero e fa la
// stessa domanda al TAK Server in piu' modi, uno alla volta, dicendo per ognuno fin dove e' arrivato e dopo
// quanti secondi. Non cambia nulla. E' un programma dello stack takit; solo libreria standard di Node.
"use strict";
const fs = require("fs");
const dns = require("dns");
const https = require("https");
const net = require("net");
const os = require("os");
const path = require("path");
const tls = require("tls");

const ATTESA = Number(process.env.TAKIT_ATTESA_TAK) || 25000;
const cartella = process.env.TAKIT_CARTELLA_DEL_PORTALE || process.cwd();
const percorso = (p) => (path.isAbsolute(p) ? p : path.join(cartella, p));
const pulito = (t) => String(t == null ? "" : t).replace(/[^A-Za-z0-9 ._:()\/=-]/g, " ").replace(/\s+/g, " ").trim().slice(0, 110);

let S, base, u;
try {
  S = JSON.parse(fs.readFileSync(percorso("data/settings.json"), "utf8"));
  u = new URL(String(S.TAK_URL || "").replace(/\/+$/, "") + "/api/version");
  base = {
    pfx: fs.readFileSync(percorso(String(S.TAK_API_P12_PATH || ""))),
    passphrase: String(S.TAK_API_P12_PASSPHRASE || ""),
    ca: fs.readFileSync(percorso(String(S.TAK_CA_PATH || ""))),
    rejectUnauthorized: true,
    checkServerIdentity: () => undefined,
  };
} catch (e) {
  console.log("non posso partire: " + pulito(e.code || e.message));
  process.exit(0);
}
const porta = Number(u.port || 443);

function cronometro() {
  const inizio = Date.now();
  return () => ((Date.now() - inizio) / 1000).toFixed(1) + "s";
}

function porta_aperta(numero) {
  return new Promise((fatto) => {
    const dt = cronometro();
    const s = net.connect(numero, u.hostname);
    s.setTimeout(8000, () => { console.log(`porta ${numero}: non si apre in 8 secondi`); s.destroy(); fatto(); });
    s.on("connect", () => { console.log(`porta ${numero}: aperta in ${dt()} verso ${s.remoteAddress}`); s.destroy(); fatto(); });
    s.on("error", (e) => { console.log(`porta ${numero}: errore ${pulito(e.code || e.message)}`); fatto(); });
  });
}

// Una domanda fatta a mano, su un collegamento cifrato aperto qui: si decide tutto (nome presentato, versione
// della cifratura, intestazioni).
function a_mano(titolo, scelte) {
  return new Promise((fatto) => {
    const dt = cronometro();
    const fasi = [];
    let visto = false;
    const opzioni = { ...base, host: u.hostname, port: porta };
    if (scelte.nome) opzioni.servername = u.hostname;
    if (scelte.versione) opzioni.maxVersion = scelte.versione;
    if (scelte.alpn) opzioni.ALPNProtocols = ["http/1.1"];
    const domanda = scelte.come_node
      ? `GET ${u.pathname} HTTP/1.1\r\nAccept: application/json\r\nHost: ${u.host}\r\nConnection: keep-alive\r\n\r\n`
      : `GET ${u.pathname} HTTP/1.1\r\nHost: takserver\r\nAccept: */*\r\nConnection: close\r\n\r\n`;
    let s;
    try {
      s = tls.connect(opzioni);
    } catch (e) {
      console.log(`${titolo}: non parte (${pulito(e.code || e.message)})`);
      return fatto();
    }
    s.setTimeout(ATTESA, () => { fasi.push(`${dt()} nessuna risposta, mi fermo`); s.destroy(); });
    s.on("connect", () => fasi.push(`${dt()} porta aperta`));
    s.on("secureConnect", () => {
      let chi = "";
      try { chi = (s.getPeerCertificate().subject || {}).CN || ""; } catch (e) { /* non importa */ }
      fasi.push(`${dt()} cifrato ${s.getProtocol()} con ${pulito(chi)}${s.alpnProtocol ? " alpn " + s.alpnProtocol : ""}`);
      s.write(domanda);
    });
    s.on("data", (pezzo) => {
      if (visto) return;
      visto = true;
      fasi.push(`${dt()} risposta: ${pulito(String(pezzo).split("\r\n")[0])}`);
      s.destroy();
    });
    s.on("error", (e) => fasi.push(`${dt()} errore ${pulito(e.code || e.message)}`));
    s.on("close", () => { console.log(`${titolo}: ${fasi.join("; ") || "chiuso senza dire nulla"}`); fatto(); });
  });
}

// La domanda come la fa la prova dei collegamenti (e, piu' o meno, TAK Portal): con la libreria di Node.
function con_la_libreria(titolo, agente) {
  return new Promise((fatto) => {
    const dt = cronometro();
    const fasi = [];
    const r = https.request({ ...base, host: u.hostname, port: porta, path: u.pathname, method: "GET", headers: { Accept: "application/json" }, agent: agente },
      (risposta) => {
        fasi.push(`${dt()} risposta ${risposta.statusCode}`);
        risposta.resume();
        risposta.on("end", () => { fasi.push(`${dt()} finita`); });
      });
    r.on("socket", (s) => {
      s.once("connect", () => fasi.push(`${dt()} porta aperta`));
      s.once("secureConnect", () => fasi.push(`${dt()} cifrato ${s.getProtocol()}${s.alpnProtocol ? " alpn " + s.alpnProtocol : ""}`));
    });
    r.setTimeout(ATTESA, () => { fasi.push(`${dt()} nessuna risposta, mi fermo`); r.destroy(); });
    r.on("error", (e) => { if (!/socket hang up/.test(String(e.message))) fasi.push(`${dt()} errore ${pulito(e.code || e.message)}`); });
    r.on("close", () => { console.log(`${titolo}: ${fasi.join("; ") || "chiuso senza dire nulla"}`); fatto(); });
    r.end();
  });
}

(async () => {
  const miei = Object.values(os.networkInterfaces()).flat().filter((i) => i && !i.internal).map((i) => i.address);
  console.log("questo contenitore ha gli indirizzi: " + pulito(miei.join(" ")));
  try {
    const dove = await dns.promises.lookup(u.hostname, { all: true });
    console.log(`il nome ${pulito(u.hostname)} qui porta a: ` + pulito(dove.map((d) => d.address).join(" ")));
  } catch (e) {
    console.log(`il nome ${pulito(u.hostname)} qui non porta da nessuna parte (${pulito(e.code || e.message)})`);
  }
  await porta_aperta(porta);
  await porta_aperta(8089);
  await con_la_libreria("1. come la prova dei collegamenti (libreria di Node, collegamento tenuto aperto)", undefined);
  await con_la_libreria("2. libreria di Node, collegamento chiuso alla fine", false);
  await a_mano("3. a mano, senza presentare il nome, chiude alla fine", {});
  await a_mano("4. a mano, presentando il nome, chiude alla fine", { nome: true });
  await a_mano("5. a mano, senza nome, con le intestazioni di Node", { come_node: true });
  await a_mano("6. a mano, senza nome, cifratura TLS 1.2", { versione: "TLSv1.2" });
  await a_mano("7. a mano, con nome e ALPN, chiude alla fine", { nome: true, alpn: true });
  process.exit(0);
})();
