"""Un Authentik finto, per le prove: solo le API che usano i pulsanti di ICARO, con le stesse risposte di quello vero.

Preso dal finto di Takit-admin (prove/finto_authentik.py, usato per provare collega-icaro.sh, stesso autore): qui gira
dentro le prove, in un filo, e ogni server finto ha il suo stato.
"""
import copy
import json
import secrets
import threading
import uuid
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qs, urlparse

TOKEN = "chiave-della-gestione-di-prova"

STATO_INIZIALE = {
    "flussi": [
        {"pk": "f-exp", "slug": "default-provider-authorization-explicit-consent", "designation": "authorization"},
        {"pk": "f-imp", "slug": "default-provider-authorization-implicit-consent", "designation": "authorization"},
        {"pk": "f-inv", "slug": "default-invalidation-flow", "designation": "invalidation"},
        {"pk": "f-pinv", "slug": "default-provider-invalidation-flow", "designation": "invalidation"},
    ],
    "certi": [{"pk": "c-1", "name": "authentik Self-signed Certificate"}],
    "ambiti": [
        {"pk": "s-openid", "name": "authentik default OAuth Mapping: OpenID 'openid'", "scope_name": "openid",
         "managed": "goauthentik.io/providers/oauth2/scope-openid"},
        {"pk": "s-email", "name": "authentik default OAuth Mapping: OpenID 'email'", "scope_name": "email",
         "managed": "goauthentik.io/providers/oauth2/scope-email"},
        {"pk": "s-profile", "name": "authentik default OAuth Mapping: OpenID 'profile'", "scope_name": "profile",
         "managed": "goauthentik.io/providers/oauth2/scope-profile"},
        {"pk": "s-offline", "name": "authentik default OAuth Mapping: OpenID 'offline_access'", "scope_name": "offline_access",
         "managed": "goauthentik.io/providers/oauth2/scope-offline_access"},
    ],
    "provider": {},
    "app": {},
    "gruppi": [
        {"pk": "g-sq", "name": "tak_PROVA Squadra"},
        {"pk": "g-main", "name": "tak_PROVA Main"},
        {"pk": "g-adm", "name": "authentik Admins"},
        {"pk": "g-ag", "name": "authentik-PROVA-AgencyAdmin"},
    ],
    "politiche": {},
    "legami": [],
    "utenti": [
        {"pk": 1, "username": "prova1lab", "name": "Prova Laboratorio", "email": "p@esempio.org", "is_active": True,
         "groups_obj": [{"name": "tak_PROVA Squadra"}]},
        {"pk": 2, "username": "akadmin", "name": "authentik Default Admin", "email": "a@esempio.org", "is_active": True,
         "groups_obj": [{"name": "authentik Admins"}]},
    ],
    "registro": [],
}
CAMPI_PROVIDER = {"name", "authorization_flow", "invalidation_flow", "client_type", "redirect_uris", "grant_types",
                  "property_mappings", "sub_mode", "include_claims_in_id_token", "refresh_token_validity", "signing_key",
                  "client_secret", "access_token_validity"}


def pagina(risultati):
    return {"pagination": {"next": 0, "count": len(risultati)}, "results": risultati}


class Authentik(ThreadingHTTPServer):
    """Un Authentik finto in un filo: s.stato e' quello che contiene; s.porta dove risponde."""
    daemon_threads = True

    def __init__(self):
        self.stato = copy.deepcopy(STATO_INIZIALE)
        super().__init__(("127.0.0.1", 0), Gestore)
        self.porta = self.server_address[1]
        threading.Thread(target=self.serve_forever, daemon=True).start()

    def chiudi(self):
        self.shutdown()
        self.server_close()


class Gestore(BaseHTTPRequestHandler):
    def log_message(self, *a):
        pass

    def _rispondi(self, codice, corpo=None):
        dati = b"" if corpo is None else json.dumps(corpo).encode()
        self.send_response(codice)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(dati)))
        self.end_headers()
        self.wfile.write(dati)

    def _corpo(self):
        n = int(self.headers.get("Content-Length") or 0)
        return json.loads(self.rfile.read(n).decode()) if n else None

    def _gestisci(self, metodo):  # noqa: C901 - una risposta per ogni API, come il finto di Takit-admin
        S = self.server.stato
        u = urlparse(self.path)
        q = {k: v[0] for k, v in parse_qs(u.query).items()}
        if self.headers.get("Authorization") != f"Bearer {TOKEN}":
            return self._rispondi(403, {"detail": "Token invalid/expired"})
        p = u.path[len("/api/v3/"):] if u.path.startswith("/api/v3/") else None
        if p is None:
            return self._rispondi(404, {"detail": "no"})
        corpo = self._corpo() if metodo in ("POST", "PATCH") else None
        S["registro"].append([metodo, p])
        cerca = q.get("search", "")

        if p == "flows/instances/" and metodo == "GET":
            return self._rispondi(200, pagina([f for f in S["flussi"] if f["designation"] == q.get("designation")]))
        if p == "crypto/certificatekeypairs/" and metodo == "GET":
            return self._rispondi(200, pagina(S["certi"]))
        if p == "propertymappings/provider/scope/":
            if metodo == "GET":
                return self._rispondi(200, pagina([m for m in S["ambiti"] if cerca.lower() in (m.get("name") or "").lower()]))
            if metodo == "POST":
                if not corpo.get("name") or not corpo.get("scope_name") or not corpo.get("expression"):
                    return self._rispondi(400, {"detail": "campi"})
                obj = dict(corpo, pk=str(uuid.uuid4()), managed=None)
                S["ambiti"].append(obj)
                return self._rispondi(201, obj)
        if p.startswith("propertymappings/provider/scope/"):
            pk = p.split("/")[3]
            obj = next((m for m in S["ambiti"] if m["pk"] == pk), None)
            if not obj:
                return self._rispondi(404, {"detail": "no"})
            if metodo == "PATCH":
                obj.update(corpo)
                return self._rispondi(200, obj)
            if metodo == "DELETE":
                S["ambiti"].remove(obj)
                return self._rispondi(204)

        if p == "providers/oauth2/":
            if metodo == "GET":
                return self._rispondi(200, pagina([{"pk": v["pk"], "name": v["name"]} for v in S["provider"].values()
                                                   if cerca.lower() in v["name"].lower()]))
            if metodo == "POST":
                ignoti = set(corpo) - CAMPI_PROVIDER
                if ignoti or not isinstance(corpo.get("redirect_uris"), list) or \
                        any(not any(m["pk"] == x for m in S["ambiti"]) for x in corpo.get("property_mappings", [])):
                    return self._rispondi(400, {"campi": sorted(ignoti)})
                pk = max(S["provider"] or [0]) + 1
                obj = dict(corpo, pk=pk, client_id=secrets.token_hex(20), client_secret=secrets.token_hex(64))
                S["provider"][pk] = obj
                return self._rispondi(201, obj)
        if p.startswith("providers/oauth2/"):
            pk = int(p.split("/")[2])
            obj = S["provider"].get(pk)
            if not obj:
                return self._rispondi(404, {"detail": "no"})
            if metodo == "GET":
                return self._rispondi(200, obj)
            if metodo == "PATCH":
                ignoti = set(corpo) - CAMPI_PROVIDER
                if ignoti:
                    return self._rispondi(400, {"campi": sorted(ignoti)})
                obj.update(corpo)
                return self._rispondi(200, obj)
            if metodo == "DELETE":
                del S["provider"][pk]
                return self._rispondi(204)

        if p == "core/applications/" and metodo == "POST":
            if not corpo.get("slug") or corpo.get("provider") not in S["provider"]:
                return self._rispondi(400, {"detail": "slug/provider"})
            obj = dict(corpo, pk=str(uuid.uuid4()), meta_icon=None)
            S["app"][corpo["slug"]] = obj
            return self._rispondi(201, obj)
        if p.startswith("core/applications/"):
            parti = p.split("/")
            obj = S["app"].get(parti[2])
            if not obj:
                return self._rispondi(404, {"detail": "Not found."})
            if len(parti) > 3 and parti[3] == "set_icon_url":
                obj["meta_icon"] = corpo["url"]
                return self._rispondi(200, {})
            if metodo == "GET":
                return self._rispondi(200, obj)
            if metodo == "PATCH":
                obj.update(corpo)
                return self._rispondi(200, obj)
            if metodo == "DELETE":
                S["legami"] = [b for b in S["legami"] if b["target"] != obj["pk"]]
                del S["app"][parti[2]]
                return self._rispondi(204)

        if p == "core/groups/" and metodo == "GET":
            return self._rispondi(200, pagina([g for g in S["gruppi"] if cerca.lower() in g["name"].lower()]))

        if p == "policies/expression/":
            if metodo == "GET":
                return self._rispondi(200, pagina([v for v in S["politiche"].values() if cerca.lower() in v["name"].lower()]))
            if metodo == "POST":
                obj = dict(corpo, pk=str(uuid.uuid4()))
                S["politiche"][obj["pk"]] = obj
                return self._rispondi(201, obj)
        if p.startswith("policies/expression/"):
            pk = p.split("/")[2]
            obj = S["politiche"].get(pk)
            if not obj:
                return self._rispondi(404, {"detail": "no"})
            if metodo == "PATCH":
                obj.update(corpo)
                return self._rispondi(200, obj)
            if metodo == "DELETE":
                S["legami"] = [b for b in S["legami"] if b.get("policy") != pk]
                del S["politiche"][pk]
                return self._rispondi(204)

        if p == "policies/bindings/":
            if metodo == "GET":
                return self._rispondi(200, pagina([b for b in S["legami"] if b["target"] == q.get("target")]))
            if metodo == "POST":
                # (2.8.0) un legame a un gruppo (connettore per Claude) invece che a una regola
                legato = (corpo.get("group") in {g["pk"] for g in S["gruppi"]}) if "group" in corpo \
                    else corpo.get("policy") in S["politiche"]
                if not legato or not any(a["pk"] == corpo["target"] for a in S["app"].values()):
                    return self._rispondi(400, {"detail": "target/policy"})
                obj = dict(corpo, pk=str(uuid.uuid4()))
                S["legami"].append(obj)
                return self._rispondi(201, obj)

        if p == "core/users/" and metodo == "GET":
            c = cerca.lower()
            return self._rispondi(200, pagina([x for x in S["utenti"] if c in x["username"].lower() or c in x["name"].lower()]))
        return self._rispondi(405, {"detail": f"non previsto {metodo} {p}"})

    def do_GET(self):  # noqa: N802
        self._gestisci("GET")

    def do_POST(self):  # noqa: N802
        self._gestisci("POST")

    def do_PATCH(self):  # noqa: N802
        self._gestisci("PATCH")

    def do_DELETE(self):  # noqa: N802
        self._gestisci("DELETE")
