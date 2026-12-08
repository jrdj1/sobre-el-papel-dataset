#!/usr/bin/env python3
"""
Capa 2 de la estructura: quién ocupa cada cargo, según los nombramientos y ceses del BOE
=======================================================================================
  python ingesta/mandatos.py escanear [--desde AAAA-MM-DD] [--hasta AAAA-MM-DD]
      Recorre el sumario del BOE día a día y guarda en estructura/boe-gobierno.json
      cada disposición de la sección 2A sobre miembros del Gobierno, con el texto
      literal de su cuerpo (XML oficial). Reanudable.
  python ingesta/mandatos.py extraer
      Sin red: convierte esas disposiciones en personas y mandatos
      (estructura/mandatos.json) y avisa de lo que no sabe interpretar.

Solo librería estándar. Ver docs/modelo-datos.md, "Capa 2".
"""

from __future__ import annotations

import argparse
import json
import os
import re
import sys
import time
import unicodedata
import urllib.error
import urllib.request
import xml.etree.ElementTree as ET
from datetime import date, datetime, timedelta
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import radar_diario as radar  # noqa: E402

RAIZ = Path(__file__).resolve().parent.parent
FUENTE = RAIZ / "estructura" / "boe-gobierno.json"
SALIDA = RAIZ / "estructura" / "mandatos.json"

# Primer día de la XV Legislatura con Gobierno nombrado tras la investidura (RD 828/2023).
DESDE = "2023-11-17"
URL_XML = "https://www.boe.es/diario_boe/xml.php?id={id}"
URL_HTML = "https://www.boe.es/diario_boe/txt.php?id={id}"

DEPARTAMENTOS = {"JEFATURA DEL ESTADO", "PRESIDENCIA DEL GOBIERNO"}
RE_INTERES = re.compile(r"Presidente del Gobierno|Presidenta del Gobierno|Vicepresident|Ministr|miembros del Gobierno")


# --------------------------------------------------------------------------
# Escaneo del BOE
# --------------------------------------------------------------------------

def texto_disposicion(id_boe: str) -> list[str]:
    """Párrafos del cuerpo de la disposición, del XML oficial del BOE."""
    peticion = urllib.request.Request(URL_XML.format(id=id_boe), headers={"User-Agent": radar.USER_AGENT})
    for intento in range(1, 4):
        try:
            with urllib.request.urlopen(peticion, timeout=30) as r:
                raiz = ET.fromstring(r.read())
            break
        except (urllib.error.URLError, TimeoutError, ET.ParseError) as e:
            if intento == 3:
                raise SystemExit(f"No se pudo descargar {id_boe}: {e}")
            time.sleep(2 * intento)
    texto = raiz.find(".//texto")
    if texto is None:
        return []
    return [p for p in (re.sub(r"\s+", " ", "".join(x.itertext())).strip() for x in texto.iter("p")) if p]


def leer_fuente() -> dict:
    if FUENTE.exists():
        return json.loads(FUENTE.read_text(encoding="utf-8"))
    return {"escaneado_desde": None, "escaneado_hasta": None, "disposiciones": []}


def guardar_fuente(datos: dict) -> None:
    datos["disposiciones"].sort(key=lambda d: (d["fecha"], d["id"]))
    FUENTE.write_text(json.dumps(datos, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def escanear(desde: date, hasta: date) -> None:
    datos = leer_fuente()
    ids = {d["id"] for d in datos["disposiciones"]}
    # Reanuda donde se quedó si el rango ya estaba empezado. Repasa también el
    # último día escaneado: un BOE extraordinario puede salir por la tarde, después
    # de la ejecución diaria. Las disposiciones ya guardadas no se duplican.
    if datos["escaneado_hasta"] and datos["escaneado_desde"] and date.fromisoformat(datos["escaneado_desde"]) <= desde:
        desde = max(desde, date.fromisoformat(datos["escaneado_hasta"]))
        datos_desde = datos["escaneado_desde"]
    else:
        datos_desde = desde.isoformat()
    dia = desde
    while dia <= hasta:
        try:
            sumario = radar.obtener_boe(dia) or []
        except radar.FuenteNoDisponible:
            # Se guarda lo escaneado hasta el día anterior; la próxima vez sigue aquí.
            guardar_fuente(datos)
            print(f"✗ El BOE no respondió el {dia}: escaneo detenido (se reanudará).", file=sys.stderr)
            sys.exit(2)
        nuevas = 0
        for x in sumario:
            if x["seccion"] != "2A" or x["departamento"] not in DEPARTAMENTOS or not RE_INTERES.search(x["titulo"]):
                continue
            if x["id"] in ids:
                continue
            datos["disposiciones"].append({
                "id": x["id"],
                "fecha": dia.isoformat(),
                "departamento": x["departamento"],
                "epigrafe": x["epigrafe"],
                "titulo": x["titulo"],
                "url": URL_HTML.format(id=x["id"]),
                "texto": texto_disposicion(x["id"]),
            })
            ids.add(x["id"])
            nuevas += 1
        if nuevas:
            print(f"  {dia}: {nuevas} disposiciones")
        datos["escaneado_desde"] = datos_desde
        datos["escaneado_hasta"] = max(dia.isoformat(), datos["escaneado_hasta"] or "")
        if dia.day == 1 or nuevas:
            guardar_fuente(datos)  # guarda a menudo para poder reanudar
        dia += timedelta(days=1)
        time.sleep(0.2)
    guardar_fuente(datos)
    print(f"→ {len(datos['disposiciones'])} disposiciones en {FUENTE.relative_to(RAIZ)} "
          f"({datos['escaneado_desde']} … {datos['escaneado_hasta']})")


# --------------------------------------------------------------------------
# Extracción de mandatos
# --------------------------------------------------------------------------

def slug(nombre: str) -> str:
    s = unicodedata.normalize("NFKD", nombre).encode("ascii", "ignore").decode().lower()
    return re.sub(r"[^a-z0-9]+", "-", s).strip("-")


def cargo_de(denominacion: str) -> str | None:
    """Cargo del Gobierno de España; None para otros ('Presidente del Gobierno Vasco')."""
    d = denominacion.strip().rstrip(".").lower()
    if d in ("presidente del gobierno", "presidenta del gobierno"):
        return "presidente-gobierno"
    if re.fullmatch(r"vicepresident[ea] (?:(?:primer|segund|tercer|cuart|quint)[oa] )?del gobierno", d):
        return "vicepresidente-gobierno"
    if re.match(r"ministr[oa] ", d):
        return "ministro"
    return None


PROPONE = {
    "presidente del gobierno": "gobierno",
    "gobierno": "gobierno",
    "consejo general del poder judicial": "cgpj",
    "congreso de los diputados": "congreso",
    "senado": "senado",
}


def propuesto_por(texto: list[str]) -> str | None:
    m = re.search(r"a propuesta del? (Presidente del Gobierno|Gobierno|Consejo General del Poder Judicial|"
                  r"Congreso de los Diputados|Senado)", " ".join(texto))
    return PROPONE.get(m.group(1).lower()) if m else None


# Patrones (título y cuerpo). Los nombres van tras "don"/"doña".
RE_NOMBRA_TITULO = re.compile(r"por el que se nombra (?P<den>.+?) a (?:don|doña) (?P<nombre>.+?)\.?$")
RE_NOMBRA_LINEA = re.compile(r"^(?P<den>(?:Ministr|Vicepresident)\w* .+?) a (?:don|doña) (?P<nombre>.+?)\.$")
RE_CESE_TITULO = re.compile(r"(?:dispone|declara) el cese de (?:don|doña) (?P<nombre>.+?),? como (?P<den>.+?)\.?$")
RE_CESE_LINEA = re.compile(r"^(?:Don|Doña) (?P<nombre>.+?), como (?P<den>.+?)\.$")


def partir_denominaciones(den: str) -> list[str]:
    """'Vicepresidenta Segunda del Gobierno y Ministra de Trabajo' → dos cargos."""
    trozos = re.split(r" y (?=(?:Ministr|Vicepresident|President))", den)
    return [t.strip().rstrip(",") for t in trozos if t.strip()]


def eventos(d: dict) -> tuple[list[dict], list[str]]:
    """Nombramientos y ceses que contiene una disposición, y avisos si no se entiende."""
    titulo = d["titulo"]
    salida, avisos = [], []
    base = {"fecha": d["fecha"], "fuente": d["url"], "id_boe": d["id"]}
    en_funciones = any("continuar" in p and "en funciones" in p for p in d["texto"])
    if "nombra" in titulo:
        m = RE_NOMBRA_TITULO.search(titulo)
        pares = [(m["den"], m["nombre"])] if m else [
            (x["den"], x["nombre"]) for p in d["texto"] if (x := RE_NOMBRA_LINEA.match(p))]
        for den, nombre in pares:
            for parte in partir_denominaciones(den):
                salida.append(base | {"accion": "nombra", "nombre": nombre.strip(), "denominacion": parte,
                                      "propuesto_por": propuesto_por(d["texto"])})
    elif "cese" in titulo:
        m = RE_CESE_TITULO.search(titulo)
        pares = [(m["den"], m["nombre"])] if m else [
            (x["den"], x["nombre"]) for p in d["texto"] if (x := RE_CESE_LINEA.match(p))]
        for den, nombre in pares:
            for parte in partir_denominaciones(den):
                salida.append(base | {"accion": "cesa", "nombre": nombre.strip(), "denominacion": parte,
                                      "en_funciones": en_funciones})
    for e in salida:
        if not cargo_de(e["denominacion"]) and re.match(r"(Ministr|Vicepresident)", e["denominacion"]):
            avisos.append(f"{d['id']}: cargo no reconocido «{e['denominacion']}»")
    if not salida and re.search(r"nombra|cese", titulo):
        avisos.append(f"{d['id']}: no se ha sabido leer «{titulo}»")
    return [e for e in salida if cargo_de(e["denominacion"])], avisos


def extraer() -> None:
    datos = leer_fuente()
    personas: dict[str, dict] = {}
    mandatos: list[dict] = []
    avisos: list[str] = []
    abiertos: dict[tuple[str, str], list[dict]] = {}  # (persona, cargo) → mandatos sin fecha de fin

    for d in datos["disposiciones"]:
        evs, av = eventos(d)
        avisos += av
        for e in evs:
            pid, cargo = slug(e["nombre"]), cargo_de(e["denominacion"])
            if e["accion"] == "nombra":
                personas.setdefault(pid, {"id": pid, "nombre": e["nombre"]})
                m = {
                    "id": f"{pid}--{cargo}--{e['fecha']}",
                    "persona_id": pid, "cargo_id": cargo, "denominacion": e["denominacion"],
                    "desde": e["fecha"], "hasta": None, "en_funciones": False,
                    "propuesto_por": e["propuesto_por"],
                    "fuente_nombramiento": e["fuente"], "fuente_cese": None,
                }
                mandatos.append(m)
                abiertos.setdefault((pid, cargo), []).append(m)
            else:
                lista = abiertos.get((pid, cargo), [])
                # Si hay varios abiertos (p. ej. dos carteras), el de la misma denominación.
                elegido = next((m for m in lista if m["denominacion"] == e["denominacion"]), lista[0] if lista else None)
                if not elegido:
                    if e["fecha"] > (datos["escaneado_desde"] or ""):
                        avisos.append(f"{e['id_boe']}: cese de {e['nombre']} ({e['denominacion']}) sin nombramiento "
                                      f"registrado (anterior al {datos['escaneado_desde']}?)")
                    continue
                lista.remove(elegido)
                elegido.update({"hasta": e["fecha"], "en_funciones": e.get("en_funciones", False),
                                "fuente_cese": e["fuente"]})

    resultado = {
        "cobertura": {"desde": datos["escaneado_desde"], "hasta": datos["escaneado_hasta"],
                      "cargos": ["presidente-gobierno", "vicepresidente-gobierno", "ministro"]},
        "personas": sorted(personas.values(), key=lambda p: p["id"]),
        "mandatos": sorted(mandatos, key=lambda m: (m["desde"], m["id"])),
    }
    SALIDA.write_text(json.dumps(resultado, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    vigentes = [m for m in mandatos if m["hasta"] is None or m["en_funciones"]]
    print(f"→ {len(personas)} personas, {len(mandatos)} mandatos ({len(vigentes)} vigentes o en funciones) "
          f"en {SALIDA.relative_to(RAIZ)}")
    # En GitHub Actions, los avisos salen como anotaciones visibles en la ejecución.
    prefijo = "::warning::" if os.environ.get("GITHUB_ACTIONS") else "  ! "
    for a in avisos:
        print(f"{prefijo}{a}")


def main() -> None:
    for flujo in (sys.stdout, sys.stderr):
        if hasattr(flujo, "reconfigure"):
            flujo.reconfigure(encoding="utf-8", errors="replace")
    p = argparse.ArgumentParser(description=__doc__.splitlines()[1])
    p.add_argument("orden", choices=["escanear", "extraer"])
    p.add_argument("--desde", default=DESDE)
    p.add_argument("--hasta", default=date.today().isoformat())
    a = p.parse_args()
    if a.orden == "escanear":
        escanear(datetime.strptime(a.desde, "%Y-%m-%d").date(), datetime.strptime(a.hasta, "%Y-%m-%d").date())
    else:
        extraer()


if __name__ == "__main__":
    main()
