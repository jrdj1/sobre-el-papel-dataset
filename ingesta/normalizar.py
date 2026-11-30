"""
Normalización de la salida del radar
====================================
Convierte una carpeta ingesta/salida/AAAA-MM-DD/ en filas listas para cargar,
con la forma de las tablas de docs/modelo-datos.md. La usan los dos cargadores
(cargar_db.py para SQLite y cargar_supabase.py para Supabase), así que ambas
bases reciben exactamente los mismos datos.

No corrige ni completa nada: solo cambia de forma lo que trae la fuente.
Solo librería estándar.
"""

from __future__ import annotations

import json
import sys
from datetime import datetime
from pathlib import Path

# Inicio y fin de cada legislatura (fin = fecha del real decreto de disolución).
LEGISLATURAS = {
    "XV": ("2023-08-17", "2026-10-06"),
    "XVI": (None, None),
}

SENTIDOS = {"Sí": "si", "Si": "si", "No": "no", "Abstención": "abstencion", "No vota": "no_vota"}

# Orden de carga: cada tabla solo referencia a las anteriores.
TABLAS = ("legislaturas", "iniciativas", "grupos", "diputados", "votaciones", "votos",
          "disposiciones", "fuentes")


def fecha_iso(texto: str | None, por_defecto: str) -> str:
    """'30/9/2026' -> '2026-09-30'."""
    if texto:
        try:
            return datetime.strptime(texto.strip(), "%d/%m/%Y").date().isoformat()
        except ValueError:
            pass
    return por_defecto


def url_iniciativa(legislatura: str, expediente: str) -> str:
    return ("https://www.congreso.es/busqueda-de-iniciativas?p_p_id=iniciativas"
            "&p_p_lifecycle=0&p_p_state=normal&p_p_mode=view"
            f"&_iniciativas_mode=mostrarDetalle&_iniciativas_legislatura={legislatura}"
            f"&_iniciativas_id={expediente}")


def normalizar_dia(carpeta: Path) -> dict:
    """Devuelve {'fecha', 'legislaturas': [...], 'iniciativas': [...], ...}.

    Cada lista va sin duplicados por clave primaria. Si una clave se repite en el
    día, gana la última aparición, salvo en `fuentes`, donde se conserva el primer
    título (igual que hacía el cargador original).
    """
    dia = carpeta.name
    consultado = datetime.fromtimestamp(carpeta.stat().st_mtime).date().isoformat()

    legislaturas: dict[str, dict] = {}
    iniciativas: dict[str, dict] = {}
    grupos: dict[str, dict] = {}
    diputados: dict[str, dict] = {}
    votaciones: dict[str, dict] = {}
    votos: dict[tuple[str, str], dict] = {}
    disposiciones: dict[str, dict] = {}
    fuentes: dict[str, dict] = {}

    def fuente(url: str | None, tipo: str, titulo: str | None) -> None:
        if url and url not in fuentes:
            fuentes[url] = {"url": url, "tipo": tipo, "titulo": (titulo or "")[:300],
                            "consultado": consultado}

    # --- BOE
    ruta_boe = carpeta / "boe.json"
    if ruta_boe.exists():
        for d in json.loads(ruta_boe.read_text(encoding="utf-8")):
            url = d.get("url_html") or f"https://www.boe.es/diario_boe/txt.php?id={d['id']}"
            disposiciones[d["id"]] = {
                "id_boe": d["id"], "fecha": dia, "seccion": d.get("seccion"),
                "seccion_nombre": d.get("seccion_nombre"), "departamento": d.get("departamento"),
                "epigrafe": d.get("epigrafe"), "titulo": d.get("titulo"), "url": url,
                "url_pdf": d.get("url_pdf"),
            }
            fuente(url, "boe", d.get("titulo"))

    # --- Votaciones
    ruta_vot = carpeta / "votaciones.json"
    if ruta_vot.exists():
        for i, v in enumerate(json.loads(ruta_vot.read_text(encoding="utf-8")), start=1):
            leg = v.get("legislatura") or "XV"
            inicio, fin = LEGISLATURAS.get(leg, (None, None))
            legislaturas.setdefault(leg, {"numero": leg, "inicio": inicio, "fin": fin})

            expte = v.get("num_expediente")
            if expte:
                iniciativas[expte] = {"expediente": expte, "tipo": expte.split("/")[0],
                                      "titulo": v.get("expediente"), "legislatura": leg}
                fuente(url_iniciativa(leg, expte), "iniciativa", v.get("expediente"))

            numero = v.get("numero") or f"h{i}"
            vid = f"{leg}-{v.get('sesion')}-{numero}"
            t = v.get("totales", {})
            votaciones[vid] = {
                "id": vid, "legislatura": leg, "fecha": fecha_iso(v.get("fecha"), dia),
                "sesion": v.get("sesion"), "numero": v.get("numero"),
                "punto": v.get("punto") or v.get("titulo"), "titulo": v.get("expediente"),
                "subgrupo": v.get("subgrupo"), "expediente": expte,
                "metodo": v.get("metodo", "electronica"),
                "desglose_disponible": bool(v.get("desglose_disponible", True)),
                "mayoria": v.get("mayoria", "simple"),
                "asentimiento": bool(v.get("asentimiento")),
                "resultado": "aprobada" if v.get("aprobada") else "rechazada",
                "presentes": t.get("presentes"), "a_favor": t.get("a_favor"),
                "en_contra": t.get("en_contra"), "abstenciones": t.get("abstenciones"),
                "no_votan": t.get("no_votan"),
                "url": v.get("url"), "url_detalle": v.get("url_detalle"),
                "url_grafico": v.get("url_grafico"),
            }
            fuente(v.get("url"), "votacion", v.get("expediente"))
            if v.get("url_detalle") and "DSCD" in v["url_detalle"]:
                fuente(v["url_detalle"], "diario_sesiones", v.get("expediente"))

            for d in v.get("diputados", []):
                siglas = d.get("grupo") or "¿?"
                gid = f"{leg}-{siglas}"
                did = f"{leg}-{d['diputado']}"
                grupos.setdefault(gid, {"id": gid, "siglas": siglas, "legislatura": leg})
                # El grupo del diputado es el de su voto más reciente cargado.
                diputados[did] = {"id": did, "nombre": d["diputado"], "grupo": gid}
                sentido = SENTIDOS.get(d.get("voto", ""))
                if sentido is None:
                    print(f"  ! Sentido de voto desconocido: {d.get('voto')!r} ({vid})",
                          file=sys.stderr)
                    continue
                votos[(vid, did)] = {"votacion_id": vid, "diputado_id": did, "sentido": sentido,
                                     "grupo_id": gid, "asiento": d.get("asiento")}

    return {
        "fecha": dia,
        "legislaturas": list(legislaturas.values()),
        "iniciativas": list(iniciativas.values()),
        "grupos": list(grupos.values()),
        "diputados": list(diputados.values()),
        "votaciones": list(votaciones.values()),
        "votos": list(votos.values()),
        "disposiciones": list(disposiciones.values()),
        "fuentes": list(fuentes.values()),
    }


def carpetas_de_salida(salida: Path, fecha: str | None = None, dias: int | None = None) -> list[Path]:
    """Carpetas AAAA-MM-DD de `salida`, filtradas por fecha o por los `dias` que acaban en `fecha`."""
    carpetas = sorted(c for c in salida.iterdir() if c.is_dir() and len(c.name) == 10)
    if fecha and not dias:
        return [c for c in carpetas if c.name == fecha]
    if dias:
        from datetime import date, timedelta
        fin = date.fromisoformat(fecha) if fecha else date.today()
        validas = {(fin - timedelta(days=i)).isoformat() for i in range(dias)}
        return [c for c in carpetas if c.name in validas]
    return carpetas
