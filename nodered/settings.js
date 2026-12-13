/**
 * Configuration Node-RED - Smart Environment
 * L'éditeur est protégé par identifiant / mot de passe.
 * Les identifiants sont lus dans les variables d'environnement (fichier .env),
 * jamais écrits dans ce fichier.
 */
module.exports = {
    uiPort: process.env.PORT || 1880,
    flowFile: "flows.json",

    adminAuth: {
        type: "credentials",
        users: function (username) {
            if (username === process.env.NODERED_USER) {
                return Promise.resolve({ username: username, permissions: "*" });
            }
            return Promise.resolve(null);
        },
        authenticate: function (username, password) {
            if (process.env.NODERED_USER && process.env.NODERED_PASSWORD &&
                username === process.env.NODERED_USER &&
                password === process.env.NODERED_PASSWORD) {
                return Promise.resolve({ username: username, permissions: "*" });
            }
            return Promise.resolve(null);
        }
    },

    logging: {
        console: { level: "info", metrics: false, audit: false }
    }
};
