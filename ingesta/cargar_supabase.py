#!/usr/bin/env python3
"""
Carga en Supabase los JSON que deja radar_diario.py
===================================================
Lee ingesta/salida/AAAA-MM-DD/, lo normaliza con normalizar.py (lo mismo que
recibe el SQLite) y llama, una vez por día, a la función Postgres
`cargar_dia` (supabase/migrations/0002_cargar_dia.sql) a través de la API REST.
La función reemplaza el día entero en una transacción: la carga es idempotente.

Credenciales (nunca en el código ni en git):
  SUPABASE_URL                 https://<proyecto>.supabase.co
  SUPABASE_SERVICE_ROLE_KEY    clave secreta (service_role o sb_secret_…)
Se leen del entorno o, si no están, del archivo .env de la raíz del repo.

Uso:
  python ingesta/cargar_supabase.py                       # todas las fechas de salida/
  python ingesta/cargar_supabase.py --fecha 2026-09-30    # solo un día
  python ingesta/cargar_supabase.py --dias 2              # ayer y hoy (workflow)
  python ingesta/cargar_supabase.py --volcar carpeta/     # sin red: escribe lo que enviaría

Solo librería estándar.
"""

from __future__ import annotations

import argparse
import json
import os
import sys
import urllib.error
import urllib.request
from pathlib import Path

import estructura
from normalizar import carpetas_de_salida, normalizar_dia

RAIZ = Path(__file__).resolve().parent
RAIZ_REPO = RAIZ.parent


def leer_env(ruta: Path) -> None:
    """Carga KEY=valor de un .env en os.environ sin pisar lo que ya exista."""
    if not ruta.exists():
        return
    for linea in ruta.read_text(encoding="utf-8").splitlines():
        linea = linea.strip()
        if not linea or linea.startswith("#") or "=" not in linea:
            continue
        clave, valor = linea.split("=", 1)
        os.environ.setdefault(clave.strip(), valor.strip().strip('"').strip("'"))


def credenciales() -> tuple[str, str]:
    leer_env(RAIZ_REPO / ".env")
    url_base = os.environ.get("SUPABASE_URL", "").strip()
    clave = os.environ.get("SUPABASE_SERVICE_ROLE_KEY", "").strip()
    if not url_base or not clave:
        sys.exit("Faltan SUPABASE_URL o SUPABASE_SERVICE_ROLE_KEY (en el entorno o en .env).")
    return url_base, clave


def llamar_cargar_dia(url_base: str, clave: str, datos: dict, funcion: str = "cargar_dia",
                      etiqueta: str | None = None) -> dict:
    cuerpo = json.dumps({"datos": datos}, ensure_ascii=False).encode("utf-8")
    cabeceras = {"apikey": clave, "Content-Type": "application/json"}
    # Las claves nuevas (sb_secret_…) no son JWT y van solo en `apikey`.
    if not clave.startswith("sb_"):
        cabeceras["Authorization"] = f"Bearer {clave}"
    peticion = urllib.request.Request(
        f"{url_base.rstrip('/')}/rest/v1/rpc/{funcion}",
        data=cuerpo, headers=cabeceras, method="POST")
    try:
        with urllib.request.urlopen(peticion, timeout=120) as r:
            return json.loads(r.read().decode("utf-8"))
    except urllib.error.HTTPError as e:
        # No se muestra la petición: llevaría la clave en las cabeceras.
        detalle = e.read().decode("utf-8", errors="replace")[:500]
        raise SystemExit(f"Supabase respondió {e.code} para {etiqueta or datos.get('fecha')}: {detalle}")
    except urllib.error.URLError as e:
        raise SystemExit(f"No se pudo conectar con Supabase: {e.reason}")


def main() -> None:
    for flujo in (sys.stdout, sys.stderr):
        if hasattr(flujo, "reconfigure"):
            flujo.reconfigure(encoding="utf-8", errors="replace")

    p = argparse.ArgumentParser(description="Carga la salida del radar en Supabase.")
    p.add_argument("--salida", default=str(RAIZ / "salida"), help="Carpeta con AAAA-MM-DD/.")
    p.add_argument("--fecha", help="Día a cargar (AAAA-MM-DD); con --dias, último día.")
    p.add_argument("--dias", type=int, help="Cargar los N días que acaban en --fecha (o en hoy).")
    p.add_argument("--volcar", metavar="CARPETA",
                   help="No conecta: escribe en CARPETA el JSON que enviaría por día.")
    p.add_argument("--estructura", action="store_true",
                   help="Carga solo la estructura del Estado (estructura/*.toml) con cargar_estructura().")
    p.add_argument("--mandatos", action="store_true",
                   help="Carga solo la capa 2 (estructura/mandatos.json) con cargar_mandatos().")
    args = p.parse_args()

    if args.mandatos:
        datos = json.loads((RAIZ_REPO / "estructura" / "mandatos.json").read_text(encoding="utf-8"))
        envio = {"personas": datos["personas"], "mandatos": datos["mandatos"]}
        if args.volcar:
            destino = Path(args.volcar)
            destino.mkdir(parents=True, exist_ok=True)
            (destino / "mandatos.json").write_text(json.dumps(envio, ensure_ascii=False), encoding="utf-8")
            print(f"→ mandatos: volcados en {destino / 'mandatos.json'}")
            return
        url_base, clave = credenciales()
        r = llamar_cargar_dia(url_base, clave, envio, "cargar_mandatos", "los mandatos")
        print("→ mandatos: " + ", ".join(f"{v} {k}" for k, v in r.items()))
        return

    if args.estructura:
        datos = estructura.filas()  # valida antes de enviar nada
        if args.volcar:
            destino = Path(args.volcar)
            destino.mkdir(parents=True, exist_ok=True)
            (destino / "estructura.json").write_text(json.dumps(datos, ensure_ascii=False), encoding="utf-8")
            print(f"→ estructura: volcada en {destino / 'estructura.json'}")
            return
        url_base, clave = credenciales()
        r = llamar_cargar_dia(url_base, clave, datos, "cargar_estructura", "la estructura")
        print("→ estructura: " + ", ".join(f"{v} {k}" for k, v in r.items()))
        return

    carpetas = carpetas_de_salida(Path(args.salida), args.fecha, args.dias)
    if not carpetas:
        print(f"No hay días que cargar en {args.salida}.")
        return

    if args.volcar:
        destino = Path(args.volcar)
        destino.mkdir(parents=True, exist_ok=True)
        for c in carpetas:
            datos = normalizar_dia(c)
            (destino / f"{c.name}.json").write_text(
                json.dumps(datos, ensure_ascii=False), encoding="utf-8")
            print(f"→ {c.name}: volcado en {destino / (c.name + '.json')}")
        return

    url_base, clave = credenciales()

    for c in carpetas:
        r = llamar_cargar_dia(url_base, clave, normalizar_dia(c))
        print(f"→ {c.name}: {r.get('disposiciones')} BOE · {r.get('votaciones')} votaciones · "
              f"{r.get('votos')} votos individuales")


if __name__ == "__main__":
    main()
