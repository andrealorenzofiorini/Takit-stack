/**
 * Impostazioni di Node-RED dentro lo stack takit.
 *
 * Questo file lo scrive lo stack (servizi/prepara.sh) a ogni installazione e aggiornamento del modulo: una
 * modifica fatta qui sul server si perde. Le scelte:
 *  - nessun login di Node-RED (adminAuth non c'e'): l'editor si apre solo dall'ingresso dello stack, dietro al
 *    login, solo per gli amministratori; la porta del contenitore e' aperta solo su questo server (127.0.0.1);
 *  - le credenziali dei flussi (password, chiavi scritte nei nodi) sono cifrate con un segreto dello stack, cosi'
 *    restano leggibili dopo un aggiornamento o un ripristino da un backup;
 *  - quello che i flussi ricordano (il contesto) resta sul disco tra una ripartenza e l'altra; chi vuole un dato
 *    solo in memoria usa il deposito "memoria";
 *  - Node-RED non manda fuori notizie sull'uso (telemetry) e non controlla da solo le versioni nuove: lo fa lo
 *    stack, che le propone nella console;
 *  - niente "progetti" (git dentro Node-RED): i flussi entrano nei backup dello stack.
 */
module.exports = {
    flowFile: "flows.json",
    flowFilePretty: true,
    credentialSecret: process.env.NODE_RED_CREDENTIAL_SECRET,

    uiHost: "0.0.0.0",
    uiPort: 1880,

    diagnostics: { enabled: true, ui: true },
    runtimeState: { enabled: false, ui: false },
    telemetry: { enabled: false },

    logging: {
        console: { level: "info", metrics: false, audit: false }
    },

    contextStorage: {
        default: { module: "localfilesystem" },
        memoria: { module: "memory" }
    },
    exportGlobalContextKeys: false,

    functionExternalModules: true,
    functionTimeout: 0,
    debugMaxLength: 1000,

    editorTheme: {
        projects: { enabled: false },
        tours: false
    }
};
