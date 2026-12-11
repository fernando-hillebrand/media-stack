#!/usr/bin/env python3
"""
Crea en Sonarr y Radarr lo necesario para bajar contenido infantil con
audio DUAL (idioma original + español):

  * Custom Formats:
      - "Audio Español"           → el release trae audio en español (o latino)
      - "Audio Dual (Orig + Esp)" → el release trae el idioma original Y español
      - "Dual/Multi en título"    → el título dice DUAL / MULTI / Dual Audio
  * Quality Profile "Infantil (Dual)": clon de un perfil existente con scores
    para esos formatos y un score mínimo que exige audio dual.

Idempotente: si los formatos o el perfil ya existen, los actualiza.

Se corre desde scripts/configure-dual-audio.sh, que le pasa las API keys y
lo ejecuta dentro de la red Docker `proxy`. Solo usa la stdlib de Python.

Variables de entorno:
  SONARR_URL / SONARR_API_KEY
  RADARR_URL / RADARR_API_KEY
  PROFILE_NAME     nombre del perfil a crear (default "Infantil (Dual)")
  BASE_PROFILE     perfil a clonar (default: el primero que exista)
  MIN_SCORE        score mínimo para aceptar un release (default 500 = dual)
  CUTOFF_SCORE     score hasta el que sigue buscando upgrades (default 1700)
"""
import json
import os
import sys
import urllib.error
import urllib.request

PROFILE_NAME = os.environ.get("PROFILE_NAME", "Infantil (Dual)")
BASE_PROFILE = os.environ.get("BASE_PROFILE", "")
MIN_SCORE = int(os.environ.get("MIN_SCORE", "500"))
CUTOFF_SCORE = int(os.environ.get("CUTOFF_SCORE", "1700"))

CF_SPANISH = "Audio Español"
CF_DUAL = "Audio Dual (Orig + Esp)"
CF_DUAL_TITLE = "Dual/Multi en título"

# Scores en el perfil infantil.
#  - dual detectado por idiomas: 1000
#  - "DUAL"/"MULTI" en el título: 500 (alcanza el mínimo por sí solo)
#  - español: 200 (suma, pero solo no alcanza el mínimo)
SCORES = {CF_DUAL: 1000, CF_DUAL_TITLE: 500, CF_SPANISH: 200}

DUAL_TITLE_REGEX = r"\b(dual([ ._-]?audio)?|multi([ ._-]?(audio|lang(uage)?s?))?)\b"


def log(msg):
    print(f"[+] {msg}", flush=True)


def warn(msg):
    print(f"[!] {msg}", flush=True)


class Arr:
    def __init__(self, name, url, key):
        self.name = name
        self.url = url.rstrip("/") + "/api/v3"
        self.key = key

    def req(self, method, path, body=None):
        data = json.dumps(body).encode() if body is not None else None
        r = urllib.request.Request(
            self.url + path,
            data=data,
            method=method,
            headers={"X-Api-Key": self.key, "Content-Type": "application/json"},
        )
        try:
            with urllib.request.urlopen(r, timeout=30) as resp:
                raw = resp.read()
                return json.loads(raw) if raw else None
        except urllib.error.HTTPError as e:
            detail = e.read().decode(errors="replace")
            raise SystemExit(f"[x] {self.name}: {method} {path} → HTTP {e.code}: {detail}")

    def get(self, path):
        return self.req("GET", path)

    def post(self, path, body):
        return self.req("POST", path, body)

    def put(self, path, body):
        return self.req("PUT", path, body)


def find_languages(arr):
    langs = arr.get("/language")
    by_name = {l["name"].lower(): l for l in langs}
    spanish = [l for l in langs if l["name"].lower().startswith("spanish")]
    original = by_name.get("original")
    any_lang = by_name.get("any")
    if not spanish:
        raise SystemExit(f"[x] {arr.name}: no encontré el idioma Spanish en /language")
    log(f"{arr.name}: idiomas español → {', '.join(l['name'] for l in spanish)}")
    if not original:
        warn(f"{arr.name}: esta versión no tiene el idioma 'Original'; "
             f"'{CF_DUAL}' solo va a chequear español")
    return spanish, original, any_lang


def lang_spec(lang, required):
    return {
        "name": lang["name"],
        "implementation": "LanguageSpecification",
        "negate": False,
        "required": required,
        "fields": [{"name": "value", "value": lang["id"]}],
    }


def build_formats(spanish, original):
    # Varias condiciones del mismo tipo NO requeridas = "alcanza con una"
    # (Spanish O Spanish Latino). Las requeridas tienen que cumplirse todas.
    es_specs = [lang_spec(l, required=False) for l in spanish]
    dual_specs = list(es_specs)
    if original:
        dual_specs.append(lang_spec(original, required=True))
    return {
        CF_SPANISH: es_specs,
        CF_DUAL: dual_specs,
        CF_DUAL_TITLE: [{
            "name": "Dual / Multi",
            "implementation": "ReleaseTitleSpecification",
            "negate": False,
            "required": True,
            "fields": [{"name": "value", "value": DUAL_TITLE_REGEX}],
        }],
    }


def upsert_formats(arr, formats):
    existing = {cf["name"]: cf for cf in arr.get("/customformat")}
    ids = {}
    for name, specs in formats.items():
        body = {"name": name, "includeCustomFormatWhenRenaming": False, "specifications": specs}
        if name in existing:
            body["id"] = existing[name]["id"]
            arr.put(f"/customformat/{body['id']}", body)
            log(f"{arr.name}: custom format '{name}' actualizado")
        else:
            body = arr.post("/customformat", body)
            log(f"{arr.name}: custom format '{name}' creado")
        ids[name] = body["id"]
    return ids


def upsert_profile(arr, cf_ids, any_lang):
    profiles = arr.get("/qualityprofile")
    if not profiles:
        raise SystemExit(f"[x] {arr.name}: no hay ningún quality profile para clonar")
    current = next((p for p in profiles if p["name"] == PROFILE_NAME), None)
    if current:
        profile = current
    else:
        base = next((p for p in profiles if p["name"] == BASE_PROFILE), None) if BASE_PROFILE else None
        if BASE_PROFILE and not base:
            raise SystemExit(f"[x] {arr.name}: no existe el perfil base '{BASE_PROFILE}'. "
                             f"Disponibles: {', '.join(p['name'] for p in profiles)}")
        base = base or profiles[0]
        log(f"{arr.name}: clonando perfil '{base['name']}' → '{PROFILE_NAME}'")
        profile = json.loads(json.dumps(base))
        profile.pop("id", None)
        profile["name"] = PROFILE_NAME

    wanted = {cf_ids[n]: s for n, s in SCORES.items()}
    items = profile.get("formatItems", [])
    seen = set()
    for item in items:
        if item["format"] in wanted:
            item["score"] = wanted[item["format"]]
            seen.add(item["format"])
    for fid, score in wanted.items():
        if fid not in seen:
            name = next(n for n, i in cf_ids.items() if i == fid)
            items.append({"format": fid, "name": name, "score": score})
    profile["formatItems"] = items
    profile["minFormatScore"] = MIN_SCORE
    profile["cutoffFormatScore"] = CUTOFF_SCORE
    profile["upgradeAllowed"] = True
    # Radarr filtra por idioma a nivel perfil: con "Any" no descarta releases
    # en español (el filtro real lo hacen los custom formats).
    if "language" in profile and any_lang:
        profile["language"] = {"id": any_lang["id"], "name": any_lang["name"]}

    if current:
        arr.put(f"/qualityprofile/{profile['id']}", profile)
        log(f"{arr.name}: perfil '{PROFILE_NAME}' actualizado")
    else:
        arr.post("/qualityprofile", profile)
        log(f"{arr.name}: perfil '{PROFILE_NAME}' creado")


def configure(name, url, key):
    if not url or not key:
        warn(f"{name}: sin URL/API key, lo salteo")
        return
    arr = Arr(name, url, key)
    status = arr.get("/system/status")
    log(f"{name}: conectado (v{status.get('version')})")
    spanish, original, any_lang = find_languages(arr)
    cf_ids = upsert_formats(arr, build_formats(spanish, original))
    upsert_profile(arr, cf_ids, any_lang)


def main():
    configure("Sonarr", os.environ.get("SONARR_URL"), os.environ.get("SONARR_API_KEY"))
    configure("Radarr", os.environ.get("RADARR_URL"), os.environ.get("RADARR_API_KEY"))
    log(f"Listo. Perfil '{PROFILE_NAME}': mínimo {MIN_SCORE}, busca upgrades hasta {CUTOFF_SCORE}.")


if __name__ == "__main__":
    sys.exit(main())
