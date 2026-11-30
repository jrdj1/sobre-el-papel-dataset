#!/usr/bin/env python3
"""
Carga en SQLite los JSON que deja radar_diario.py
=================================================
Lee ingesta/salida/AAAA-MM-DD/{boe,votaciones}.json y los vuelca en
ingesta/db/radar.sqlite con el modelo de datos de docs/pre-proyecto.md.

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
from datetime import datetime
from pathlib import Path

RAIZ = Path(__file__).resolve().parent

# Inicio y fin de cada legislatura (fin = fecha del real decreto de disolución).
LEGISLATURAS = {
    "XV": ("2023-08-17", "2026-10-06"),
    "XVI": (None, None),
}

SENTIDOS = {"Sí": "si", "Si": "si", "No": "no", "Abstención": "abstencion", "No vota": "no_vota"}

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

CREATE TABLE IF NOT EXISTS episodio (
    id      TEXT PRIMARY KEY,              -- 'AAAA-MM-DD-<formato>-<slug>'
    formato TEXT NOT NULL,
    estado  TEXT NOT NULL,
    fechas  TEXT,                          -- JSON
    enlaces TEXT                           -- JSON
);

CREATE TABLE IF NOT EXISTS afirmacion (
    id          TEXT NOT NULL,             -- 'a1'... dentro del episodio
    episodio_id TEXT NOT NULL REFERENCES episodio(id) ON DELETE CASCADE,
    texto       TEXT NOT NULL,
    tipo        TEXT CHECK (tipo IN ('dato','cita','opinion')),
    estado      TEXT CHECK (estado IN ('verificada','sin-fuente','dudosa')),
    PRIMARY KEY (episodio_id, id)
);

CREATE TABLE IF NOT EXISTS afirmacion_fuente (
    episodio_id   TEXT NOT NULL,
    afirmacion_id TEXT NOT NULL,
    fuente_id     INTEGER NOT NULL REFERENCES fuente(id),
    PRIMARY KEY (episodio_id, afirmacion_id, fuente_id),
    FOREIGN KEY (episodio_id, afirmacion_id) REFERENCES afirmacion(episodio_id, id) ON DELETE CASCADE
);

CREATE INDEX IF NOT EXISTS idx_votacion_fecha ON votacion(fecha);
CREATE INDEX IF NOT EXISTS idx_voto_grupo ON voto(grupo_id);
CREATE INDEX IF NOT EXISTS idx_boe_fecha ON disposicion_boe(fecha);
"""


def fecha_iso(texto: str | None, por_defecto: str) -> str:
    """'30/9/2026' -> '2026-09-30'."""
    if texto:
        try:
            return datetime.strptime(texto.strip(), "%d/%m/%Y").date().isoformat()
        except ValueError:
            pass
    return por_defecto


def fuente(con: sqlite3.Connection, url: str, tipo: str, titulo: str, consultado: str) -> None:
    if url:
        con.execute(
            "INSERT INTO fuente(url, tipo, titulo, consultado) VALUES (?,?,?,?) "
            "ON CONFLICT(url) DO UPDATE SET consultado = excluded.consultado",
            (url, tipo, titulo[:300], consultado),
        )


def cargar_dia(con: sqlite3.Connection, carpeta: Path) -> tuple[int, int, int]:
    dia = carpeta.name
    consultado = datetime.fromtimestamp(carpeta.stat().st_mtime).date().isoformat()

    # Se reemplaza el día entero para que la carga sea idempotente.
    con.execute("DELETE FROM votacion WHERE fecha = ?", (dia,))
    con.execute("DELETE FROM disposicion_boe WHERE fecha = ?", (dia,))

    # --- BOE
    n_boe = 0
    ruta_boe = carpeta / "boe.json"
    if ruta_boe.exists():
        for d in json.loads(ruta_boe.read_text(encoding="utf-8")):
            url = d.get("url_html") or f"https://www.boe.es/diario_boe/txt.php?id={d['id']}"
            con.execute(
                "INSERT OR REPLACE INTO disposicion_boe VALUES (?,?,?,?,?,?,?,?,?)",
                (d["id"], dia, d.get("seccion"), d.get("seccion_nombre"), d.get("departamento"),
                 d.get("epigrafe"), d.get("titulo"), url, d.get("url_pdf")),
            )
            fuente(con, url, "boe", d.get("titulo", ""), consultado)
            n_boe += 1

    # --- Votaciones
    n_vot = n_votos = 0
    ruta_vot = carpeta / "votaciones.json"
    if ruta_vot.exists():
        for i, v in enumerate(json.loads(ruta_vot.read_text(encoding="utf-8")), start=1):
            leg = v.get("legislatura") or "XV"
            inicio, fin = LEGISLATURAS.get(leg, (None, None))
            con.execute("INSERT OR IGNORE INTO legislatura VALUES (?,?,?)", (leg, inicio, fin))

            expte = v.get("num_expediente")
            if expte:
                con.execute(
                    "INSERT INTO iniciativa(expediente, tipo, titulo, legislatura) VALUES (?,?,?,?) "
                    "ON CONFLICT(expediente) DO UPDATE SET titulo = excluded.titulo",
                    (expte, expte.split("/")[0], v.get("expediente"), leg),
                )
                fuente(con,
                       "https://www.congreso.es/busqueda-de-iniciativas?p_p_id=iniciativas"
                       "&p_p_lifecycle=0&p_p_state=normal&p_p_mode=view"
                       f"&_iniciativas_mode=mostrarDetalle&_iniciativas_legislatura={leg}"
                       f"&_iniciativas_id={expte}",
                       "iniciativa", v.get("expediente", ""), consultado)

            numero = v.get("numero") or f"h{i}"
            vid = f"{leg}-{v.get('sesion')}-{numero}"
            t = v.get("totales", {})
            con.execute(
                "INSERT OR REPLACE INTO votacion VALUES "
                "(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
                (vid, leg, fecha_iso(v.get("fecha"), dia), v.get("sesion"), v.get("numero"),
                 v.get("punto") or v.get("titulo"), v.get("expediente"), v.get("subgrupo"), expte,
                 v.get("metodo", "electronica"), int(v.get("desglose_disponible", True)),
                 v.get("mayoria", "simple"), int(bool(v.get("asentimiento"))),
                 "aprobada" if v.get("aprobada") else "rechazada",
                 t.get("presentes"), t.get("a_favor"), t.get("en_contra"),
                 t.get("abstenciones"), t.get("no_votan"),
                 v.get("url"), v.get("url_detalle"), v.get("url_grafico")),
            )
            fuente(con, v.get("url", ""), "votacion", v.get("expediente", ""), consultado)
            if v.get("url_detalle") and "DSCD" in v["url_detalle"]:
                fuente(con, v["url_detalle"], "diario_sesiones", v.get("expediente", ""), consultado)
            n_vot += 1

            for d in v.get("diputados", []):
                siglas = d.get("grupo") or "¿?"
                gid = f"{leg}-{siglas}"
                did = f"{leg}-{d['diputado']}"
                con.execute("INSERT OR IGNORE INTO grupo(id, siglas, legislatura) VALUES (?,?,?)",
                            (gid, siglas, leg))
                # El grupo del diputado es el de su voto más reciente cargado.
                con.execute(
                    "INSERT INTO diputado(id, nombre, grupo) VALUES (?,?,?) "
                    "ON CONFLICT(id) DO UPDATE SET grupo = excluded.grupo",
                    (did, d["diputado"], gid),
                )
                sentido = SENTIDOS.get(d.get("voto", ""))
                if sentido is None:
                    print(f"  ! Sentido de voto desconocido: {d.get('voto')!r} ({vid})", file=sys.stderr)
                    continue
                con.execute("INSERT OR REPLACE INTO voto VALUES (?,?,?,?,?)",
                            (vid, did, sentido, gid, d.get("asiento")))
                n_votos += 1
    return n_boe, n_vot, n_votos


def main() -> None:
    for flujo in (sys.stdout, sys.stderr):
        if hasattr(flujo, "reconfigure"):
            flujo.reconfigure(encoding="utf-8", errors="replace")

    p = argparse.ArgumentParser(description="Carga la salida del radar en SQLite.")
    p.add_argument("--salida", default=str(RAIZ / "salida"), help="Carpeta con AAAA-MM-DD/.")
    p.add_argument("--db", default=str(RAIZ / "db" / "radar.sqlite"), help="Base de datos.")
    p.add_argument("--fecha", help="Cargar solo este día (AAAA-MM-DD).")
    args = p.parse_args()

    salida = Path(args.salida)
    carpetas = sorted(c for c in salida.iterdir() if c.is_dir() and len(c.name) == 10)
    if args.fecha:
        carpetas = [c for c in carpetas if c.name == args.fecha]
    if not carpetas:
        sys.exit(f"No hay días que cargar en {salida}")

    Path(args.db).parent.mkdir(parents=True, exist_ok=True)
    con = sqlite3.connect(args.db)
    con.executescript(ESQUEMA)
    with con:
        for c in carpetas:
            n_boe, n_vot, n_votos = cargar_dia(con, c)
            print(f"→ {c.name}: {n_boe} BOE · {n_vot} votaciones · {n_votos} votos individuales")
    con.close()


if __name__ == "__main__":
    main()
