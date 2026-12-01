#!/usr/bin/env python3
"""
Carga en SQLite los JSON que deja radar_diario.py
=================================================
Lee ingesta/salida/AAAA-MM-DD/{boe,votaciones}.json y los vuelca en
ingesta/db/radar.sqlite con el modelo de datos de docs/modelo-datos.md.

Es idempotente: se puede ejecutar tantas veces como se quiera; cada día se
reemplaza entero. Solo librería estándar.

Uso:
  python ingesta/cargar_db.py                       # todas las fechas de salida/
  python ingesta/cargar_db.py --fecha 2026-09-30    # solo un día
"""

from __future__ import annotations

import argparse
import json
import sqlite3
import sys
from pathlib import Path

import estructura
from normalizar import TABLAS, carpetas_de_salida, normalizar_dia

RAIZ = Path(__file__).resolve().parent

ESQUEMA = """
PRAGMA foreign_keys = ON;

CREATE TABLE IF NOT EXISTS legislatura (
    numero      TEXT PRIMARY KEY,          -- 'XV', 'XVI'
    inicio      TEXT,
    fin         TEXT
);

CREATE TABLE IF NOT EXISTS grupo (
    id          TEXT PRIMARY KEY,          -- '<legislatura>-<siglas>'
    nombre      TEXT,                      -- nombre completo (pendiente: Open Data de órganos)
    siglas      TEXT NOT NULL,             -- tal como figura en las votaciones: 'GP', 'GS'...
    legislatura TEXT NOT NULL REFERENCES legislatura(numero)
);

CREATE TABLE IF NOT EXISTS diputado (
    id              TEXT PRIMARY KEY,      -- '<legislatura>-<nombre>' (las votaciones no traen id)
    nombre          TEXT NOT NULL,         -- 'Apellidos, Nombre'
    circunscripcion TEXT,                  -- pendiente: Open Data de diputados
    grupo           TEXT REFERENCES grupo(id),
    partido         TEXT                   -- pendiente: Open Data de diputados
);

CREATE TABLE IF NOT EXISTS iniciativa (
    expediente  TEXT PRIMARY KEY,          -- '162/000814'
    tipo        TEXT,                      -- prefijo del expediente ('162' = PNL en Pleno...)
    autor       TEXT,
    estado      TEXT,
    fechas      TEXT,                      -- JSON libre
    titulo      TEXT,
    legislatura TEXT REFERENCES legislatura(numero)
);

CREATE TABLE IF NOT EXISTS votacion (
    id                  TEXT PRIMARY KEY,  -- '<legislatura>-<sesion>-<numero>'
    legislatura         TEXT REFERENCES legislatura(numero),
    fecha               TEXT NOT NULL,     -- ISO
    sesion              INTEGER,
    numero              INTEGER,
    punto               TEXT,              -- punto del orden del día
    titulo              TEXT,              -- texto de la iniciativa votada
    subgrupo            TEXT,
    expediente          TEXT REFERENCES iniciativa(expediente),
    metodo              TEXT,              -- electronica / llamamiento / sin-json
    desglose_disponible INTEGER,           -- 1 si hay voto por diputado
    mayoria             TEXT,              -- simple / absoluta
    asentimiento        INTEGER,
    resultado           TEXT,              -- aprobada / rechazada
    presentes           INTEGER,
    a_favor             INTEGER,
    en_contra           INTEGER,
    abstenciones        INTEGER,
    no_votan            INTEGER,
    url                 TEXT,              -- JSON de Open Data (o Diario de Sesiones)
    url_detalle         TEXT,
    url_grafico         TEXT
);

CREATE TABLE IF NOT EXISTS voto (
    votacion_id TEXT NOT NULL REFERENCES votacion(id) ON DELETE CASCADE,
    diputado_id TEXT NOT NULL REFERENCES diputado(id),
    sentido     TEXT NOT NULL CHECK (sentido IN ('si','no','abstencion','no_vota')),
    grupo_id    TEXT REFERENCES grupo(id),  -- grupo en el momento de votar
    asiento     TEXT,
    PRIMARY KEY (votacion_id, diputado_id)
);

CREATE TABLE IF NOT EXISTS disposicion_boe (
    id_boe          TEXT PRIMARY KEY,      -- 'BOE-A-2026-20264'
    fecha           TEXT NOT NULL,
    seccion         TEXT,
    seccion_nombre  TEXT,
    departamento    TEXT,
    epigrafe        TEXT,
    titulo          TEXT,
    url             TEXT,
    url_pdf         TEXT
);

CREATE TABLE IF NOT EXISTS declaracion (
    id            INTEGER PRIMARY KEY,
    persona       TEXT NOT NULL,
    fecha         TEXT NOT NULL,
    texto_literal TEXT NOT NULL,           -- solo de la transcripción oficial
    fuente_id     INTEGER REFERENCES fuente(id),
    contexto      TEXT
);

CREATE TABLE IF NOT EXISTS fuente (
    id          INTEGER PRIMARY KEY,
    url         TEXT NOT NULL UNIQUE,
    tipo        TEXT,                      -- boe / votacion / diario_sesiones / iniciativa / otra
    titulo      TEXT,
    consultado  TEXT
);

-- Estructura del Estado (estructura/*.toml; ver docs/modelo-datos.md).
CREATE TABLE IF NOT EXISTS norma (
    id      TEXT PRIMARY KEY,                  -- 'BOE-A-1978-31229'
    titulo  TEXT NOT NULL,
    rango   TEXT,
    url     TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS precepto (
    norma_id        TEXT NOT NULL REFERENCES norma(id),
    articulo        TEXT NOT NULL,
    titulo          TEXT,
    texto           TEXT NOT NULL,             -- literal, última versión vigente
    fecha_vigencia  TEXT,
    url             TEXT NOT NULL,
    PRIMARY KEY (norma_id, articulo)
);

CREATE TABLE IF NOT EXISTS institucion (
    id        TEXT PRIMARY KEY,
    nombre    TEXT NOT NULL,
    tipo      TEXT NOT NULL,
    poder     TEXT,
    ambito    TEXT NOT NULL DEFAULT 'estatal',
    padre_id  TEXT REFERENCES institucion(id),
    orden     INTEGER,
    capa      INTEGER NOT NULL,
    norma_id  TEXT NOT NULL,
    articulo  TEXT NOT NULL,
    apartado  TEXT,
    cita      TEXT NOT NULL,
    FOREIGN KEY (norma_id, articulo) REFERENCES precepto(norma_id, articulo)
);

CREATE TABLE IF NOT EXISTS funcion (
    id              TEXT PRIMARY KEY,
    institucion_id  TEXT NOT NULL REFERENCES institucion(id),
    etiqueta        TEXT NOT NULL,
    norma_id        TEXT NOT NULL,
    articulo        TEXT NOT NULL,
    apartado        TEXT,
    cita            TEXT NOT NULL,
    FOREIGN KEY (norma_id, articulo) REFERENCES precepto(norma_id, articulo)
);

CREATE TABLE IF NOT EXISTS relacion (
    id          TEXT PRIMARY KEY,
    origen_id   TEXT NOT NULL REFERENCES institucion(id),
    destino_id  TEXT NOT NULL REFERENCES institucion(id),
    tipo        TEXT NOT NULL,
    etiqueta    TEXT NOT NULL,
    norma_id    TEXT NOT NULL,
    articulo    TEXT NOT NULL,
    apartado    TEXT,
    cita        TEXT NOT NULL,
    FOREIGN KEY (norma_id, articulo) REFERENCES precepto(norma_id, articulo)
);

CREATE TABLE IF NOT EXISTS cargo (
    id              TEXT PRIMARY KEY,
    institucion_id  TEXT NOT NULL REFERENCES institucion(id),
    nombre          TEXT NOT NULL,
    plazas          INTEGER,
    norma_id        TEXT NOT NULL,
    articulo        TEXT NOT NULL,
    apartado        TEXT,
    cita            TEXT NOT NULL,
    FOREIGN KEY (norma_id, articulo) REFERENCES precepto(norma_id, articulo)
);

CREATE TABLE IF NOT EXISTS persona (
    id      TEXT PRIMARY KEY,
    nombre  TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS mandato (
    id                   TEXT PRIMARY KEY,
    persona_id           TEXT NOT NULL REFERENCES persona(id),
    cargo_id             TEXT NOT NULL REFERENCES cargo(id),
    denominacion         TEXT,                 -- literal del BOE: 'Ministra de Defensa'
    desde                TEXT,
    hasta                TEXT,
    en_funciones         INTEGER NOT NULL DEFAULT 0,
    propuesto_por        TEXT REFERENCES institucion(id),
    fuente_nombramiento  TEXT,
    fuente_cese          TEXT
);

CREATE TABLE IF NOT EXISTS afiliacion (
    persona_id  TEXT NOT NULL REFERENCES persona(id),
    formacion   TEXT NOT NULL,
    desde       TEXT,
    hasta       TEXT,
    fuente      TEXT NOT NULL,
    PRIMARY KEY (persona_id, formacion, fuente)
);

-- Tablas del canal de vídeos heredadas del diseño inicial: no son del dataset.
DROP TABLE IF EXISTS afirmacion_fuente;
DROP TABLE IF EXISTS afirmacion;
DROP TABLE IF EXISTS episodio;

CREATE INDEX IF NOT EXISTS idx_votacion_fecha ON votacion(fecha);
CREATE INDEX IF NOT EXISTS idx_voto_grupo ON voto(grupo_id);
CREATE INDEX IF NOT EXISTS idx_boe_fecha ON disposicion_boe(fecha);
"""


# Tabla destino y política ante una clave repetida, para cada lista de normalizar_dia().
DESTINOS = {
    "legislaturas": ("legislatura", "INSERT OR IGNORE"),
    "iniciativas": ("iniciativa", "UPSERT titulo"),
    "grupos": ("grupo", "INSERT OR IGNORE"),
    "diputados": ("diputado", "UPSERT grupo"),
    "votaciones": ("votacion", "INSERT OR REPLACE"),
    "votos": ("voto", "INSERT OR REPLACE"),
    "disposiciones": ("disposicion_boe", "INSERT OR REPLACE"),
    "fuentes": ("fuente", "UPSERT consultado"),
}
CLAVES = {"iniciativa": "expediente", "diputado": "id", "fuente": "url"}


def insertar(con: sqlite3.Connection, tabla: str, politica: str, fila: dict) -> None:
    columnas = ", ".join(fila)
    marcas = ", ".join("?" * len(fila))
    if politica.startswith("UPSERT"):
        campo = politica.split()[1]
        sql = (f"INSERT INTO {tabla}({columnas}) VALUES ({marcas}) "
               f"ON CONFLICT({CLAVES[tabla]}) DO UPDATE SET {campo} = excluded.{campo}")
    else:
        sql = f"{politica} INTO {tabla}({columnas}) VALUES ({marcas})"
    con.execute(sql, tuple(fila.values()))


def cargar_dia(con: sqlite3.Connection, carpeta: Path) -> tuple[int, int, int]:
    datos = normalizar_dia(carpeta)

    # Se reemplaza el día entero para que la carga sea idempotente.
    con.execute("DELETE FROM votacion WHERE fecha = ?", (datos["fecha"],))
    con.execute("DELETE FROM disposicion_boe WHERE fecha = ?", (datos["fecha"],))

    for lista in TABLAS:
        tabla, politica = DESTINOS[lista]
        for fila in datos[lista]:
            insertar(con, tabla, politica, fila)
    return len(datos["disposiciones"]), len(datos["votaciones"]), len(datos["votos"])


# Estructura: lista de filas → (tabla, clave primaria). Mismo orden y reglas que
# la función cargar_estructura() de Postgres (migración 0003).
ESTRUCTURA = [
    ("normas", "norma", "id"),
    ("preceptos", "precepto", "norma_id, articulo"),
    ("instituciones", "institucion", "id"),
    ("cargos", "cargo", "id"),
    ("funciones", "funcion", "id"),
    ("relaciones", "relacion", "id"),
]


def cargar_estructura(con: sqlite3.Connection) -> dict[str, int]:
    datos = estructura.filas()  # valida antes de tocar la base
    con.execute("DELETE FROM funcion")
    con.execute("DELETE FROM relacion")
    for lista, tabla, clave in ESTRUCTURA:
        for fila in datos[lista]:
            columnas = ", ".join(fila)
            marcas = ", ".join("?" * len(fila))
            claves = {c.strip() for c in clave.split(",")}
            cambios = ", ".join(f"{c} = excluded.{c}" for c in fila if c not in claves)
            con.execute(f"INSERT INTO {tabla}({columnas}) VALUES ({marcas}) "
                        f"ON CONFLICT({clave}) DO UPDATE SET {cambios}", tuple(fila.values()))
    # Lo que ya no está en la anotación.
    for lista, tabla in (("cargos", "cargo"), ("instituciones", "institucion"), ("normas", "norma")):
        ids = [f["id"] for f in datos[lista]]
        con.execute(f"DELETE FROM {tabla} WHERE id NOT IN ({', '.join('?' * len(ids))})", ids)
    pares = {(f["norma_id"], f["articulo"]) for f in datos["preceptos"]}
    for par in con.execute("SELECT norma_id, articulo FROM precepto").fetchall():
        if par not in pares:
            con.execute("DELETE FROM precepto WHERE norma_id = ? AND articulo = ?", par)
    return {k: len(v) for k, v in datos.items()}


MANDATOS = RAIZ.parent / "estructura" / "mandatos.json"


def cargar_mandatos(con: sqlite3.Connection) -> dict[str, int]:
    """Capa 2 (estructura/mandatos.json): reemplaza todos los mandatos."""
    # Bases creadas antes de la capa 2 no tienen estas columnas.
    columnas = {c[1] for c in con.execute("PRAGMA table_info(mandato)")}
    if "denominacion" not in columnas:
        con.execute("ALTER TABLE mandato ADD COLUMN denominacion TEXT")
    if "en_funciones" not in columnas:
        con.execute("ALTER TABLE mandato ADD COLUMN en_funciones INTEGER NOT NULL DEFAULT 0")
    datos = json.loads(MANDATOS.read_text(encoding="utf-8"))
    con.execute("DELETE FROM mandato")
    for p in datos["personas"]:
        con.execute("INSERT INTO persona(id, nombre) VALUES (?, ?) "
                    "ON CONFLICT(id) DO UPDATE SET nombre = excluded.nombre", (p["id"], p["nombre"]))
    for m in datos["mandatos"]:
        con.execute(f"INSERT INTO mandato({', '.join(m)}) VALUES ({', '.join('?' * len(m))})",
                    tuple(int(v) if isinstance(v, bool) else v for v in m.values()))
    ids = [p["id"] for p in datos["personas"]]
    con.execute(f"DELETE FROM persona WHERE id NOT IN ({', '.join('?' * len(ids))}) "
                "AND id NOT IN (SELECT persona_id FROM afiliacion)", ids)
    return {"personas": len(datos["personas"]), "mandatos": len(datos["mandatos"])}


def main() -> None:
    for flujo in (sys.stdout, sys.stderr):
        if hasattr(flujo, "reconfigure"):
            flujo.reconfigure(encoding="utf-8", errors="replace")

    p = argparse.ArgumentParser(description="Carga la salida del radar en SQLite.")
    p.add_argument("--salida", default=str(RAIZ / "salida"), help="Carpeta con AAAA-MM-DD/.")
    p.add_argument("--db", default=str(RAIZ / "db" / "radar.sqlite"), help="Base de datos.")
    p.add_argument("--fecha", help="Cargar solo este día (AAAA-MM-DD).")
    args = p.parse_args()

    carpetas = carpetas_de_salida(Path(args.salida), args.fecha)
    if not carpetas:
        sys.exit(f"No hay días que cargar en {args.salida}")

    Path(args.db).parent.mkdir(parents=True, exist_ok=True)
    con = sqlite3.connect(args.db)
    con.executescript(ESQUEMA)
    with con:
        for c in carpetas:
            n_boe, n_vot, n_votos = cargar_dia(con, c)
            print(f"→ {c.name}: {n_boe} BOE · {n_vot} votaciones · {n_votos} votos individuales")
        if not args.fecha and estructura.PRECEPTOS.exists():
            n = cargar_estructura(con)
            print("→ estructura: " + ", ".join(f"{v} {k}" for k, v in n.items()))
            if MANDATOS.exists():
                n = cargar_mandatos(con)
                print("→ mandatos: " + ", ".join(f"{v} {k}" for k, v in n.items()))
    con.close()


if __name__ == "__main__":
    main()
