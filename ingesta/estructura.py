#!/usr/bin/env python3
"""
Estructura del Estado: anotación en estructura/*.toml + texto literal del BOE
=============================================================================
  python ingesta/estructura.py descargar   # baja del BOE los artículos citados → estructura/preceptos.json
  python ingesta/estructura.py validar     # sin red: comprueba citas, identificadores y referencias

`filas()` devuelve los datos con la forma de las tablas (migración 0003); la usan
cargar_db.py (SQLite) y cargar_supabase.py --estructura. Solo librería estándar.
Ver docs/modelo-datos.md, "Estructura del Estado".
"""

from __future__ import annotations

import json
import re
import sys
import time
import tomllib
import urllib.error
import urllib.request
import xml.etree.ElementTree as ET
from pathlib import Path

RAIZ = Path(__file__).resolve().parent.parent
CARPETA = RAIZ / "estructura"
PRECEPTOS = CARPETA / "preceptos.json"

CONSTITUCION = "BOE-A-1978-31229"
API_BLOQUE = "https://www.boe.es/datosabiertos/api/legislacion-consolidada/id/{norma}/texto/bloque/{bloque}"
URL_NORMA = "https://www.boe.es/buscar/act.php?id={norma}"
USER_AGENT = "RadarPolitico/1.0 (datos abiertos; uso informativo)"

TIPOS_INSTITUCION = {
    "estado", "soberania", "jefatura_estado", "camara", "parlamento", "gobierno", "administracion",
    "organo_constitucional", "organo_auxiliar", "organo_consultivo", "organo_judicial",
    "ministerio_fiscal", "fuerzas", "territorial",
}
PODERES = {None, "legislativo", "ejecutivo", "judicial"}
AMBITOS = {"estatal", "autonomico", "local"}
TIPOS_RELACION = {
    "elige", "designa", "nombra", "propone", "inviste", "censura", "solicita_confianza", "controla",
    "disuelve", "convoca", "sanciona", "refrenda", "aprueba", "autoriza", "delega", "revisa",
    "recurre", "juzga", "fiscaliza", "supervisa", "asesora", "dirige", "gobierna", "informa",
}


# --------------------------------------------------------------------------
# Anotación
# --------------------------------------------------------------------------

def leer_anotacion(carpeta: Path = CARPETA) -> list[dict]:
    """Un dict por archivo .toml, en orden de nombre (01-…, 02-…)."""
    capas = []
    for f in sorted(carpeta.glob("*.toml")):
        with f.open("rb") as fh:
            datos = tomllib.load(fh)
        datos["_archivo"] = f.name
        capas.append(datos)
    return capas


def fundamento(e: dict) -> dict:
    """'161.1.a' → {norma_id, articulo: '161', apartado: '1.a', cita}."""
    articulo, _, apartado = str(e["art"]).partition(".")
    return {
        "norma_id": e.get("norma", CONSTITUCION),
        "articulo": articulo,
        "apartado": apartado or None,
        "cita": e["cita"],
    }


def articulos_citados(capas: list[dict]) -> dict[tuple[str, str], str]:
    """{(norma, articulo): bloque}. El bloque es el id del artículo en la API del BOE:
    'a99' en la Constitución; en otras normas puede ir en letra ('acientosesentaydos'),
    y entonces la anotación lo indica con `bloque = "…"`."""
    vistos: dict[tuple[str, str], str] = {}
    for capa in capas:
        for clave in ("institucion", "funcion", "relacion", "cargo"):
            for e in capa.get(clave, []):
                f = fundamento(e)
                vistos.setdefault((f["norma_id"], f["articulo"]), e.get("bloque", f"a{f['articulo']}"))
    return vistos


# --------------------------------------------------------------------------
# Descarga del BOE
# --------------------------------------------------------------------------

def _texto(elemento: ET.Element) -> str:
    return re.sub(r"\s+", " ", "".join(elemento.itertext())).strip()


def descargar_precepto(norma: str, bloque: str) -> dict:
    url = API_BLOQUE.format(norma=norma, bloque=bloque)
    peticion = urllib.request.Request(url, headers={"User-Agent": USER_AGENT, "Accept": "application/xml"})
    for intento in range(1, 4):
        try:
            with urllib.request.urlopen(peticion, timeout=30) as r:
                raiz = ET.fromstring(r.read())
            break
        except (urllib.error.URLError, TimeoutError) as e:
            if intento == 3:
                raise SystemExit(f"No se pudo descargar {url}: {e}")
            time.sleep(2 * intento)
    bloque = raiz.find(".//bloque")
    if bloque is None:
        raise SystemExit(f"Respuesta sin bloque: {url}")
    version = bloque.findall("version")[-1]  # la última versión es la vigente
    parrafos = [_texto(p) for p in version.findall("p") if p.get("class") != "articulo"]
    vigencia = version.get("fecha_vigencia") or ""
    return {
        "titulo": bloque.get("titulo"),
        "texto": " ".join(p for p in parrafos if p),
        "fecha_vigencia": f"{vigencia[:4]}-{vigencia[4:6]}-{vigencia[6:8]}" if len(vigencia) == 8 else None,
        "url_api": url,
    }


def descargar(capas: list[dict]) -> None:
    preceptos: dict[str, dict] = {}
    for (norma, articulo), bloque in articulos_citados(capas).items():
        print(f"  {norma} art. {articulo}")
        preceptos.setdefault(norma, {})[articulo] = descargar_precepto(norma, bloque) | {"bloque": bloque}
        time.sleep(0.3)
    PRECEPTOS.write_text(json.dumps(preceptos, ensure_ascii=False, indent=2, sort_keys=True) + "\n",
                         encoding="utf-8")
    print(f"→ {sum(len(v) for v in preceptos.values())} artículos en {PRECEPTOS.relative_to(RAIZ)}")


def leer_preceptos() -> dict:
    if not PRECEPTOS.exists():
        raise SystemExit(f"Falta {PRECEPTOS.relative_to(RAIZ)}: ejecuta `python ingesta/estructura.py descargar`.")
    return json.loads(PRECEPTOS.read_text(encoding="utf-8"))


# --------------------------------------------------------------------------
# Validación
# --------------------------------------------------------------------------

def _normal(s: str) -> str:
    return re.sub(r"\s+", " ", s).strip()


def validar(capas: list[dict], preceptos: dict) -> list[str]:
    errores: list[str] = []
    instituciones = {e["id"] for c in capas for e in c.get("institucion", [])}
    normas = {e["id"] for c in capas for e in c.get("norma", [])}
    ids: dict[str, set] = {"institucion": set(), "cargo": set(), "norma": set()}

    def comprobar(donde: str, e: dict) -> None:
        f = fundamento(e)
        if f["norma_id"] not in normas:
            errores.append(f"{donde}: norma {f['norma_id']} no declarada en [[norma]]")
        texto = preceptos.get(f["norma_id"], {}).get(f["articulo"], {}).get("texto")
        if texto is None:
            errores.append(f"{donde}: falta el texto del art. {f['articulo']} ({f['norma_id']}); ejecuta `descargar`")
            return
        if _normal(f["cita"]) not in _normal(texto):
            errores.append(f"{donde}: la cita no aparece literalmente en el art. {f['articulo']}: «{f['cita']}»")
        # El apartado ('1', '1.a', 'b') debe existir en el texto como '1. ' o 'a) '.
        for parte in (f["apartado"] or "").split("."):
            if parte and not re.search(rf"(^|\s){re.escape(parte)}(\.|\))\s", texto):
                errores.append(f"{donde}: el art. {f['articulo']} no tiene apartado «{parte}»")

    for capa in capas:
        a = capa["_archivo"]
        for e in capa.get("norma", []):
            if e["id"] in ids["norma"]:
                errores.append(f"{a}: norma repetida {e['id']}")
            ids["norma"].add(e["id"])
        for e in capa.get("institucion", []):
            d = f"{a} institucion {e['id']}"
            if e["id"] in ids["institucion"]:
                errores.append(f"{d}: id repetido")
            ids["institucion"].add(e["id"])
            if e["tipo"] not in TIPOS_INSTITUCION:
                errores.append(f"{d}: tipo desconocido {e['tipo']}")
            if e.get("poder") not in PODERES:
                errores.append(f"{d}: poder desconocido {e.get('poder')}")
            if e.get("ambito", "estatal") not in AMBITOS:
                errores.append(f"{d}: ámbito desconocido {e.get('ambito')}")
            if e.get("padre") and e["padre"] not in instituciones:
                errores.append(f"{d}: padre inexistente {e['padre']}")
            comprobar(d, e)
        for i, e in enumerate(capa.get("funcion", []), 1):
            d = f"{a} funcion #{i} ({e['institucion']})"
            if e["institucion"] not in instituciones:
                errores.append(f"{d}: institución inexistente")
            comprobar(d, e)
        for i, e in enumerate(capa.get("relacion", []), 1):
            d = f"{a} relacion #{i} ({e['origen']} → {e['destino']})"
            for extremo in ("origen", "destino"):
                if e[extremo] not in instituciones:
                    errores.append(f"{d}: {extremo} inexistente")
            if e["tipo"] not in TIPOS_RELACION:
                errores.append(f"{d}: tipo desconocido {e['tipo']}")
            comprobar(d, e)
        for e in capa.get("cargo", []):
            d = f"{a} cargo {e['id']}"
            if e["id"] in ids["cargo"]:
                errores.append(f"{d}: id repetido")
            ids["cargo"].add(e["id"])
            if e["institucion"] not in instituciones:
                errores.append(f"{d}: institución inexistente")
            comprobar(d, e)

    # El árbol no puede tener ciclos.
    padres = {e["id"]: e.get("padre") for c in capas for e in c.get("institucion", [])}
    for nodo in padres:
        visto, actual = set(), nodo
        while actual:
            if actual in visto:
                errores.append(f"ciclo en el árbol desde {nodo}")
                break
            visto.add(actual)
            actual = padres.get(actual)
    return errores


# --------------------------------------------------------------------------
# Filas para las bases de datos
# --------------------------------------------------------------------------

def filas(carpeta: Path = CARPETA) -> dict[str, list[dict]]:
    """Valida y devuelve {normas, preceptos, instituciones, funciones, relaciones, cargos}."""
    capas = leer_anotacion(carpeta)
    preceptos = leer_preceptos()
    errores = validar(capas, preceptos)
    if errores:
        raise SystemExit("La estructura no es válida:\n  " + "\n  ".join(errores))

    out: dict[str, list[dict]] = {k: [] for k in
                                  ("normas", "preceptos", "instituciones", "funciones", "relaciones", "cargos")}
    citados = set(articulos_citados(capas))
    for capa in capas:
        n_capa = capa.get("capa")
        for e in capa.get("norma", []):
            out["normas"].append({"id": e["id"], "titulo": e["titulo"], "rango": e.get("rango"),
                                  "url": URL_NORMA.format(norma=e["id"])})
        hermanos: dict[str | None, int] = {}
        for e in capa.get("institucion", []):
            padre = e.get("padre")
            hermanos[padre] = hermanos.get(padre, 0) + 1
            out["instituciones"].append({
                "id": e["id"], "nombre": e["nombre"], "tipo": e["tipo"], "poder": e.get("poder"),
                "ambito": e.get("ambito", "estatal"), "padre_id": padre, "orden": hermanos[padre],
                "capa": n_capa, **fundamento(e)})
        contador: dict[str, int] = {}
        for e in capa.get("funcion", []):
            contador[e["institucion"]] = contador.get(e["institucion"], 0) + 1
            out["funciones"].append({
                "id": f"{e['institucion']}-{contador[e['institucion']]}",
                "institucion_id": e["institucion"], "etiqueta": e["etiqueta"], **fundamento(e)})
        for e in capa.get("relacion", []):
            base = f"{e['origen']}-{e['tipo']}-{e['destino']}"
            contador[base] = contador.get(base, 0) + 1
            out["relaciones"].append({
                "id": base if contador[base] == 1 else f"{base}-{contador[base]}",
                "origen_id": e["origen"], "destino_id": e["destino"], "tipo": e["tipo"],
                "etiqueta": e["etiqueta"], **fundamento(e)})
        for e in capa.get("cargo", []):
            out["cargos"].append({
                "id": e["id"], "institucion_id": e["institucion"], "nombre": e["nombre"],
                "plazas": e.get("plazas"), **fundamento(e)})

    for norma, arts in sorted(preceptos.items()):
        for articulo, p in sorted(arts.items(), key=lambda x: int(x[0]) if x[0].isdigit() else 0):
            if (norma, articulo) in citados:
                out["preceptos"].append({
                    "norma_id": norma, "articulo": articulo, "titulo": p["titulo"], "texto": p["texto"],
                    "fecha_vigencia": p["fecha_vigencia"],
                    "url": f"{URL_NORMA.format(norma=norma)}#{p.get('bloque', 'a' + articulo)}"})
    return out


def main() -> None:
    for flujo in (sys.stdout, sys.stderr):
        if hasattr(flujo, "reconfigure"):
            flujo.reconfigure(encoding="utf-8", errors="replace")
    orden = sys.argv[1] if len(sys.argv) > 1 else "validar"
    capas = leer_anotacion()
    if orden == "descargar":
        descargar(capas)
    elif orden != "validar":
        raise SystemExit(__doc__)
    errores = validar(capas, leer_preceptos())
    if errores:
        print("✗ Errores:\n  " + "\n  ".join(errores))
        raise SystemExit(1)
    datos = filas()
    print("✓ Estructura válida: " + ", ".join(f"{len(v)} {k}" for k, v in datos.items()))


if __name__ == "__main__":
    main()
