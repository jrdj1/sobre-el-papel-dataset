#!/usr/bin/env python3
"""
Radar político diario
=====================
Descarga cada día:
  1. El sumario del BOE (API oficial de datos abiertos).
  2. Las votaciones del Pleno del Congreso (portal Open Data).

Genera en salida/AAAA-MM-DD/:
  - boe.json           -> disposiciones del día (crudo normalizado)
  - votaciones.json    -> votaciones del día con desglose por grupo
  - resumen.md         -> artículo base en Markdown para el guion

Solo usa la librería estándar de Python (3.9+). Sin dependencias.

Uso:
  python radar_diario.py                 # hoy
  python radar_diario.py --fecha 2026-11-27
  python radar_diario.py --dias 7        # últimos 7 días
"""

from __future__ import annotations

import argparse
import json
import re
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from collections import Counter, defaultdict
from datetime import date, datetime, timedelta
from pathlib import Path

USER_AGENT = "RadarPolitico/1.0 (datos abiertos; uso informativo)"
TIMEOUT = 30
REINTENTOS = 3

BOE_API = "https://www.boe.es/datosabiertos/api/boe/sumario/{fecha}"
CONGRESO_BASE = "https://www.congreso.es"
CONGRESO_VOTACIONES = (
    "https://www.congreso.es/es/opendata/votaciones"
    "?p_p_id=votaciones&p_p_lifecycle=0&p_p_state=normal&p_p_mode=view"
    "&targetLegislatura={leg}&targetDate={fecha}"
)

# Legislatura en curso. Tras el 29N la XVI empezará al constituirse las Cortes;
# hasta entonces no habrá votaciones nuevas en el Pleno (Diputación Permanente aparte).
LEGISLATURAS_A_PROBAR = ["XVI", "XV"]

# Secciones del BOE que interesan al canal (las demás se ignoran en el resumen).
SECCIONES_RELEVANTES = {
    "1": "Disposiciones generales",
    "2A": "Nombramientos y ceses",
    "2B": "Oposiciones y concursos",
    "3": "Otras disposiciones",
    "T": "Tribunal Constitucional",
}

# Palabras que marcan una disposición como destacada en el resumen.
PALABRAS_CLAVE = re.compile(
    r"\b(Ley Orgánica|Ley \d|Real Decreto-ley|Real Decreto Legislativo|"
    r"Presupuestos|nombra|cesa|Tribunal Constitucional|recurso de inconstitucionalidad)\b",
    re.IGNORECASE,
)


# --------------------------------------------------------------------------
# Utilidades HTTP
# --------------------------------------------------------------------------

class FuenteNoDisponible(Exception):
    """La fuente no respondió (403, 5xx, red…). No es lo mismo que "no hay datos":
    en ese caso no se escribe nada, para no hacer pasar un fallo por un día vacío."""


def descargar(url: str, aceptar: str = "*/*") -> bytes | None:
    """GET con reintentos. Devuelve None si el recurso no existe (404) y lanza
    FuenteNoDisponible si no se pudo descargar por otro motivo."""
    peticion = urllib.request.Request(
        url, headers={"User-Agent": USER_AGENT, "Accept": aceptar}
    )
    for intento in range(1, REINTENTOS + 1):
        try:
            with urllib.request.urlopen(peticion, timeout=TIMEOUT) as r:
                return r.read()
        except urllib.error.HTTPError as e:
            if e.code == 404:
                return None
            error = e
        except (urllib.error.URLError, TimeoutError) as e:
            error = e
        if intento < REINTENTOS:
            time.sleep(2 * intento)
    print(f"  ! No se pudo descargar {url}: {error}", file=sys.stderr)
    raise FuenteNoDisponible(f"{url}: {error}")


# --------------------------------------------------------------------------
# BOE
# --------------------------------------------------------------------------

def _como_lista(x):
    if x is None:
        return []
    return x if isinstance(x, list) else [x]


def _texto(x):
    """Algunos campos del BOE vienen como {'texto': ...} y otros como cadena."""
    if isinstance(x, dict):
        return x.get("texto") or x.get("#text") or ""
    return x or ""


def _niveles(nodo: dict) -> list[dict]:
    """El nodo y, si lo hay, su envoltorio "texto". En algunos sumarios (sobre todo
    los BOE extraordinarios, p. ej. el 312 del 29/12/2023 o el 307 del 22/12/2025)
    los departamentos, epígrafes e items van dentro de una clave "texto"."""
    texto = nodo.get("texto")
    return [nodo] + ([texto] if isinstance(texto, dict) else [])


def parsear_boe(datos: dict) -> list[dict]:
    """Aplana el sumario del BOE en una lista de disposiciones."""
    disposiciones = []
    sumario = datos.get("data", {}).get("sumario", {})
    for diario in _como_lista(sumario.get("diario")):
        for seccion in _como_lista(diario.get("seccion")):
            cod_seccion = seccion.get("codigo", "")
            nombre_seccion = seccion.get("nombre", "")
            deptos = [d for nivel in _niveles(seccion) for d in _como_lista(nivel.get("departamento"))]
            for depto in deptos:
                nombre_depto = depto.get("nombre", "")
                # Los items cuelgan del departamento o de sus epígrafes.
                grupos = []
                for base in _niveles(depto):
                    grupos += [(None, base)] + [
                        (ep.get("nombre"), ep) for ep in _como_lista(base.get("epigrafe"))
                    ]
                for epigrafe, contenedor in grupos:
                    for item in _como_lista(contenedor.get("item")):
                        disposiciones.append({
                            "id": item.get("identificador", ""),
                            "titulo": item.get("titulo", "").strip(),
                            "seccion": cod_seccion,
                            "seccion_nombre": nombre_seccion,
                            "departamento": nombre_depto,
                            "epigrafe": epigrafe,
                            "url_pdf": _texto(item.get("url_pdf")),
                            "url_html": _texto(item.get("url_html")),
                        })
    return disposiciones


def obtener_boe(dia: date) -> list[dict] | None:
    url = BOE_API.format(fecha=dia.strftime("%Y%m%d"))
    crudo = descargar(url, aceptar="application/json")
    if crudo is None:
        return None  # domingo/festivo o fallo
    try:
        disposiciones = parsear_boe(json.loads(crudo))
    except (json.JSONDecodeError, AttributeError) as e:
        print(f"  ! Sumario del BOE con formato inesperado: {e}", file=sys.stderr)
        return None
    # Control: toda disposición que aparezca en el JSON debe haberse leído. Si la
    # estructura del sumario cambia, se avisa en vez de perder datos en silencio.
    en_crudo = set(re.findall(r'"identificador"\s*:\s*"(BOE-A-\d{4}-\d+)"', crudo.decode("utf-8", "replace")))
    perdidas = en_crudo - {d["id"] for d in disposiciones}
    if perdidas:
        print(f"  ! Sumario del BOE {dia}: {len(perdidas)} disposiciones sin leer "
              f"({', '.join(sorted(perdidas)[:3])}…): revisa parsear_boe", file=sys.stderr)
    return disposiciones


# --------------------------------------------------------------------------
# Congreso
# --------------------------------------------------------------------------

# La página Open Data de votaciones (Liferay) no tiene API: se lee su HTML.
# Estructura observada (nov. 2026) para cada día con votaciones:
#   <h3>Sesión Plenaria número 202</h3>
#   <h4>PUNTO ... Proposiciones no de Ley.</h4>          -> punto del orden del día
#   <div id="accordionEstN"> <h5 class="con_est">texto</h5>
#       <a ...iniciativas_id=162/000814>                     -> nº de expediente
#       <p>Si: 137</p><p>No: 175</p><p>Abstenciones: 34</p>
#       enlaces Detalle (PDF), XML, JSON y gráfico PNG
# Las votaciones públicas por llamamiento (p. ej. RDL del 2/10/2026) no tienen
# XML ni JSON: solo totales en el HTML y "Detalle" apunta al Diario de Sesiones.
RE_SESION = re.compile(r"<h3>\s*(Sesi[oó]n[^<]*?n[uú]mero\s+(\d+))\s*</h3>", re.IGNORECASE)
RE_TROZO = re.compile(r'<h4>(?P<h4>.*?)</h4>|id="accordionEst\d+"', re.IGNORECASE | re.DOTALL)
# h5 = iniciativa; h6 = "Punto N." cuando se vota separada por puntos (anidado
# dentro de un accordionEst contenedor que no tiene totales propios).
RE_H5 = re.compile(r'<h([56])[^>]*class="con_est"[^>]*>(.*?)</h\1>', re.IGNORECASE | re.DOTALL)
RE_EXPTE = re.compile(r"_iniciativas_id=([\d/]+)")
RE_TOTAL = re.compile(r"<p>\s*(Si|Sí|No|Abstenciones)\s*:\s*(\d+)\s*</p>", re.IGNORECASE)
RE_HREF = re.compile(r'(?:href|src)="([^"]+)"', re.IGNORECASE)
RE_VOTACION_N = re.compile(r"/Votacion(\d+)/", re.IGNORECASE)
SIN_VOTACIONES = re.compile(r"No hay votaciones", re.IGNORECASE)


def _limpiar(html: str) -> str:
    """Quita etiquetas y espacios sobrantes de un fragmento HTML."""
    texto = re.sub(r"<[^>]+>", " ", html)
    texto = texto.replace("&amp;", "&").replace("&nbsp;", " ")
    return re.sub(r"\s+", " ", texto).strip()


def _absoluta(url: str) -> str:
    return urllib.parse.urljoin(CONGRESO_BASE, url.replace("&amp;", "&").strip())


def parsear_pagina_votaciones(html: str) -> list[dict]:
    """Extrae de la página Open Data un bloque por votación, con o sin JSON."""
    bloques = []
    sesiones = list(RE_SESION.finditer(html))
    for i, ms in enumerate(sesiones):
        fin = sesiones[i + 1].start() if i + 1 < len(sesiones) else len(html)
        trozo_sesion = html[ms.end():fin]
        punto = ""
        texto_padre, expte_padre = "", None
        marcas = list(RE_TROZO.finditer(trozo_sesion))
        for j, m in enumerate(marcas):
            if m.group("h4") is not None:
                punto = _limpiar(m.group("h4"))
                continue
            fin_bloque = marcas[j + 1].start() if j + 1 < len(marcas) else len(trozo_sesion)
            bloque = trozo_sesion[m.start():fin_bloque]
            cab = RE_H5.search(bloque)
            expte = RE_EXPTE.search(bloque)
            if cab and cab.group(1) == "5":
                texto = texto_padre = _limpiar(cab.group(2))
                expte_padre = expte.group(1) if expte else None
            else:  # sub-bloque "Punto N." de una votación separada por puntos
                texto = f"{texto_padre} — {_limpiar(cab.group(2)) if cab else ''}".strip(" —")
            enlaces = [_absoluta(u) for u in RE_HREF.findall(bloque)]
            totales = {k.lower().replace("í", "i"): int(v) for k, v in RE_TOTAL.findall(bloque)}
            if not totales and not any(u.lower().endswith((".json", ".png")) for u in enlaces):
                continue  # contenedor de votación por puntos: los puntos vienen después
            numero = next((int(n.group(1)) for u in enlaces if (n := RE_VOTACION_N.search(u))), None)
            bloques.append({
                "sesion": int(ms.group(2)),
                "sesion_nombre": _limpiar(ms.group(1)),
                "punto": punto,
                "texto": texto,
                "num_expediente": expte.group(1) if expte else expte_padre,
                "numero": numero,
                "totales_html": totales,
                "url_json": next((u for u in enlaces if u.lower().endswith(".json")), None),
                "url_detalle": next((u for u in enlaces if ".pdf" in u.lower()), None),
                "url_grafico": next((u for u in enlaces if u.lower().endswith(".png")), None),
            })
    return bloques


def bloques_votaciones(dia: date) -> tuple[str | None, list[dict]]:
    """Devuelve (legislatura, bloques) de las votaciones publicadas ese día."""
    fecha = dia.strftime("%d/%m/%Y")
    for leg in LEGISLATURAS_A_PROBAR:
        url = CONGRESO_VOTACIONES.format(leg=leg, fecha=urllib.parse.quote(fecha, safe=""))
        crudo = descargar(url, aceptar="text/html")
        if not crudo:
            continue
        html = crudo.decode("utf-8", errors="replace")
        bloques = parsear_pagina_votaciones(html)
        if bloques:
            return leg, bloques
        if not SIN_VOTACIONES.search(html) and leg == LEGISLATURAS_A_PROBAR[-1]:
            # Ni votaciones ni el aviso "No hay votaciones": la página ha cambiado.
            print(f"  ! La página de votaciones ({leg}) no tiene el formato esperado: {url}",
                  file=sys.stderr)
    return None, []


def _mayoria(texto: str) -> str:
    """Las leyes orgánicas exigen mayoría absoluta (176) en la votación final
    sobre el conjunto (art. 81 CE). El resto, mayoría simple. Heurística: el
    verificador debe confirmar el resultado con el Diario de Sesiones."""
    t = texto.lower()
    if "orgánica" in t and "conjunto" in t:
        return "absoluta"
    return "simple"


def parsear_votacion(datos: dict, url: str = "") -> dict:
    """Normaliza el JSON de una votación del Congreso."""
    info = datos.get("informacion", {})
    totales = datos.get("totales", {})
    votos = datos.get("votaciones", []) or []

    por_grupo: dict[str, Counter] = defaultdict(Counter)
    for v in votos:
        por_grupo[v.get("grupo", "¿?")][v.get("voto", "¿?")] += 1

    a_favor = int(totales.get("afavor", 0) or 0)
    en_contra = int(totales.get("enContra", 0) or 0)
    asentimiento = str(totales.get("asentimiento", "")).lower() == "si"
    mayoria = _mayoria(" ".join(str(info.get(k) or "") for k in ("titulo", "textoExpediente", "textoSubGrupo")))
    if asentimiento:
        aprobada = True
    elif mayoria == "absoluta":
        aprobada = a_favor >= 176
    else:
        aprobada = a_favor > en_contra

    return {
        "url": url,
        "metodo": "electronica",
        # Algunas votaciones (p. ej. dictámenes de la Comisión del Estatuto de los
        # Diputados) traen totales pero no el voto de cada diputado.
        "desglose_disponible": bool(votos),
        "sesion": info.get("sesion"),
        "numero": info.get("numeroVotacion"),
        "fecha": info.get("fecha"),
        "titulo": (info.get("titulo") or "").strip(),
        "expediente": (info.get("textoExpediente") or "").strip(),
        "subgrupo": (info.get("textoSubGrupo") or "").strip(),
        "totales": {
            "presentes": int(totales.get("presentes", 0) or 0),
            "a_favor": a_favor,
            "en_contra": en_contra,
            "abstenciones": int(totales.get("abstenciones", 0) or 0),
            "no_votan": int(totales.get("noVotan", 0) or 0),
        },
        "asentimiento": asentimiento,
        "mayoria": mayoria,
        "aprobada": aprobada,
        "por_grupo": {g: dict(c) for g, c in sorted(por_grupo.items())},
        "diputados": votos,
    }


def votacion_desde_html(b: dict, dia: date) -> dict:
    """Votación sin JSON (p. ej. pública por llamamiento): solo totales del HTML.
    El voto por diputado y por grupo está en el Diario de Sesiones (url_detalle)."""
    t = b["totales_html"]
    a_favor, en_contra, abst = t.get("si", 0), t.get("no", 0), t.get("abstenciones", 0)
    mayoria = _mayoria(f"{b['punto']} {b['texto']}")
    aprobada = a_favor >= 176 if mayoria == "absoluta" else a_favor > en_contra
    return {
        "url": b["url_detalle"] or "",
        "metodo": "llamamiento" if "llamamiento" in b["texto"].lower() else "sin-json",
        "desglose_disponible": False,
        "sesion": b["sesion"],
        "numero": b["numero"],
        "fecha": f"{dia.day}/{dia.month}/{dia.year}",
        "titulo": b["punto"],
        "expediente": b["texto"],
        "subgrupo": "",
        "totales": {
            "presentes": None,  # no figura en el HTML
            "a_favor": a_favor,
            "en_contra": en_contra,
            "abstenciones": abst,
            "no_votan": None,
        },
        "asentimiento": False,
        "mayoria": mayoria,
        "aprobada": aprobada,
        "por_grupo": {},
        "diputados": [],
    }


def obtener_votaciones(dia: date) -> list[dict]:
    legislatura, bloques = bloques_votaciones(dia)
    resultados = []
    for b in bloques:
        v = None
        if b["url_json"]:
            # 404: el Congreso enlaza un JSON que no existe → se usan los totales del
            # HTML. Cualquier otro fallo (FuenteNoDisponible) invalida el día entero.
            crudo = descargar(b["url_json"], aceptar="application/json")
            if crudo:
                try:
                    v = parsear_votacion(json.loads(crudo.decode("utf-8-sig")), b["url_json"])
                except (json.JSONDecodeError, AttributeError) as e:
                    print(f"  ! Votación ilegible {b['url_json']}: {e}", file=sys.stderr)
        if v is None:
            if b["url_json"]:
                print(f"  ! Sin JSON utilizable; uso los totales del HTML: {b['texto'][:60]}",
                      file=sys.stderr)
            v = votacion_desde_html(b, dia)
        v["legislatura"] = legislatura
        v["num_expediente"] = b["num_expediente"]
        v["punto"] = b["punto"]
        v["url_detalle"] = b["url_detalle"]
        v["url_grafico"] = b["url_grafico"]
        resultados.append(v)
    resultados.sort(key=lambda v: (v.get("sesion") or 0, v.get("numero") or 0))
    return resultados


# --------------------------------------------------------------------------
# Resumen en Markdown
# --------------------------------------------------------------------------

def _posicion_grupo(conteo: dict) -> str:
    """Resume el voto de un grupo: 'Sí', 'No', 'Abst.' o 'dividido'."""
    emitidos = {k: v for k, v in conteo.items() if k in ("Sí", "No", "Abstención")}
    if not emitidos:
        return "no vota"
    mayoritario, n = max(emitidos.items(), key=lambda kv: kv[1])
    etiqueta = {"Sí": "Sí", "No": "No", "Abstención": "Abst."}[mayoritario]
    total = sum(emitidos.values())
    return etiqueta if n == total else f"{etiqueta} ({n}/{total}, dividido)"


def generar_resumen(dia: date, boe: list[dict] | None, votaciones: list[dict],
                    fallos: list[str] | None = None) -> str:
    l = [f"# Radar político · {dia.strftime('%d/%m/%Y')}", ""]

    # --- Congreso
    l.append("## Congreso: votaciones del Pleno")
    fallos = fallos or []
    if any(f.startswith("Congreso") for f in fallos):
        l.append("_⚠ La web del Congreso no respondió: las votaciones de este día no están disponibles._")
    elif not votaciones:
        l.append("_No hay votaciones publicadas para este día._")
    for v in votaciones:
        t = v["totales"]
        estado = "✅ Aprobada" if v["aprobada"] else "❌ Rechazada"
        l += ["", f"### {v['titulo'] or v['expediente'] or 'Votación ' + str(v['numero'])}"]
        if v["expediente"] and v["expediente"] != v["titulo"]:
            l.append(f"_{v['expediente']}_")
        if v["asentimiento"]:
            l.append(f"**{estado} por asentimiento**")
        elif not v.get("desglose_disponible", True):
            l.append(
                f"**{estado}** · Sí {t['a_favor']} · No {t['en_contra']} · "
                f"Abst. {t['abstenciones']} · votación {v.get('metodo')}"
            )
            l.append("_Sin desglose en Open Data: el voto por diputado está en el Diario de Sesiones._")
        else:
            l.append(
                f"**{estado}** · Sí {t['a_favor']} · No {t['en_contra']} · "
                f"Abst. {t['abstenciones']} · No votan {t['no_votan']}"
            )
            if v.get("mayoria") == "absoluta":
                l.append("_Requiere mayoría absoluta (176): comprobar en el Diario de Sesiones._")
            l += ["", "| Grupo | Voto |", "|---|---|"]
            for grupo, conteo in v["por_grupo"].items():
                l.append(f"| {grupo} | {_posicion_grupo(conteo)} |")
        l.append(f"\nFuente: {v['url']}")

    # --- BOE
    l += ["", "## BOE del día"]
    if any(f.startswith("BOE") for f in fallos):
        l.append("_⚠ La API del BOE no respondió: el sumario de este día no está disponible._")
    elif boe is None:
        l.append("_No hay BOE este día._")
    else:
        relevantes = [d for d in boe if d["seccion"] in SECCIONES_RELEVANTES]
        destacadas = [d for d in relevantes if PALABRAS_CLAVE.search(d["titulo"])]
        l.append(f"{len(boe)} disposiciones publicadas, {len(destacadas)} destacadas.")
        if destacadas:
            l += ["", "### Destacadas"]
            for d in destacadas:
                enlace = d["url_html"] or d["url_pdf"] or f"https://www.boe.es/diario_boe/txt.php?id={d['id']}"
                l.append(f"- **{d['departamento']}**: {d['titulo']} ([{d['id']}]({enlace}))")
        nombramientos = [d for d in relevantes if d["seccion"] == "2A"]
        if nombramientos:
            l += ["", f"### Nombramientos y ceses ({len(nombramientos)})"]
            for d in nombramientos[:25]:
                l.append(f"- {d['departamento']}: {d['titulo']}")
            if len(nombramientos) > 25:
                l.append(f"- … y {len(nombramientos) - 25} más (ver boe.json)")

    l += ["", "---", "_Datos: BOE (boe.es/datosabiertos) y Congreso de los Diputados (Open Data)._", ""]
    return "\n".join(l)


# --------------------------------------------------------------------------
# Principal
# --------------------------------------------------------------------------

def _leer_lista(ruta: Path) -> list:
    try:
        return json.loads(ruta.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return []


def procesar(dia: date, salida: Path) -> list[str]:
    """Descarga un día. Devuelve las fuentes que no respondieron.

    Si una fuente falla, su archivo no se toca: se conserva el de una ejecución
    anterior o, si no lo había, no se crea (nunca un `[]` que parezca un día vacío).
    """
    print(f"→ {dia.isoformat()}")
    carpeta = salida / dia.isoformat()
    carpeta.mkdir(parents=True, exist_ok=True)
    fallos = []

    try:
        boe = obtener_boe(dia)
        print(f"  BOE: {'sin publicación' if boe is None else f'{len(boe)} disposiciones'}")
        (carpeta / "boe.json").write_text(json.dumps(boe or [], ensure_ascii=False, indent=2), encoding="utf-8")
    except FuenteNoDisponible:
        print("  BOE: NO DISPONIBLE (se conserva lo que hubiera)")
        fallos.append(f"BOE {dia.isoformat()}")
        boe = _leer_lista(carpeta / "boe.json") or None

    try:
        votaciones = obtener_votaciones(dia)
        print(f"  Congreso: {len(votaciones)} votaciones")
        (carpeta / "votaciones.json").write_text(json.dumps(votaciones, ensure_ascii=False, indent=2), encoding="utf-8")
    except FuenteNoDisponible:
        print("  Congreso: NO DISPONIBLE (se conserva lo que hubiera)")
        fallos.append(f"Congreso {dia.isoformat()}")
        votaciones = _leer_lista(carpeta / "votaciones.json")

    if not fallos or not (carpeta / "resumen.md").exists():
        (carpeta / "resumen.md").write_text(generar_resumen(dia, boe, votaciones, fallos), encoding="utf-8")
    return fallos


def main() -> None:
    # La consola de Windows usa cp1252 por defecto y no admite '→' ni emojis.
    for flujo in (sys.stdout, sys.stderr):
        if hasattr(flujo, "reconfigure"):
            flujo.reconfigure(encoding="utf-8", errors="replace")

    p = argparse.ArgumentParser(description="Descarga BOE y votaciones del Congreso.")
    p.add_argument("--fecha", help="Día a procesar (AAAA-MM-DD). Por defecto, hoy.")
    p.add_argument("--dias", type=int, default=1, help="Número de días hacia atrás.")
    p.add_argument("--salida", default="salida", help="Carpeta de salida.")
    args = p.parse_args()

    fin = datetime.strptime(args.fecha, "%Y-%m-%d").date() if args.fecha else date.today()
    fallos = []
    for i in range(args.dias - 1, -1, -1):
        fallos += procesar(fin - timedelta(days=i), Path(args.salida))
    if fallos:
        # Código 2: hay datos que no se han podido obtener. Lo demás sí se ha guardado.
        print(f"✗ Fuentes que no respondieron: {', '.join(fallos)}", file=sys.stderr)
        sys.exit(2)


if __name__ == "__main__":
    main()
