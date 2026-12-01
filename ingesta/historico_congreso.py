"""Descarga histórica: todos los días con votaciones en el Pleno de una legislatura.

Lee la lista `diasVotaciones` de la página Open Data del Congreso y procesa cada
día con `radar_diario.procesar()`, así que el resultado tiene exactamente el
mismo formato que la ejecución diaria (boe.json, votaciones.json, resumen.md).

Se puede interrumpir y relanzar: salta los días que ya tienen votaciones guardadas.

    python ingesta/historico_congreso.py --legislatura XV --salida ingesta/salida
"""
from __future__ import annotations

import argparse
import json
import re
import sys
import time
import urllib.parse
from datetime import datetime
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import radar_diario as radar  # noqa: E402

RE_DIAS = re.compile(r"diasVotaciones\s*=\s*\[([^\]]*)\]")


def dias_con_votaciones(legislatura: str, fecha_ref: str) -> list:
    """Días con votaciones de la legislatura, según la propia página del Congreso."""
    url = radar.CONGRESO_VOTACIONES.format(
        leg=legislatura, fecha=urllib.parse.quote(fecha_ref, safe=""))
    crudo = radar.descargar(url, aceptar="text/html")
    if not crudo:
        raise SystemExit(f"No se pudo descargar {url}")
    m = RE_DIAS.search(crudo.decode("utf-8", errors="replace"))
    if not m:
        raise SystemExit("La página no contiene diasVotaciones: ¿ha cambiado el formato?")
    return [datetime.strptime(d, "%Y%m%d").date() for d in re.findall(r"\d{8}", m.group(1))]


def ya_descargado(carpeta: Path) -> bool:
    f = carpeta / "votaciones.json"
    try:
        return bool(json.loads(f.read_text(encoding="utf-8")))
    except (OSError, json.JSONDecodeError):
        return False


def main() -> None:
    for flujo in (sys.stdout, sys.stderr):
        if hasattr(flujo, "reconfigure"):
            flujo.reconfigure(encoding="utf-8", errors="replace")

    p = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    p.add_argument("--legislatura", default="XV")
    p.add_argument("--fecha-ref", default="30/09/2026",
                   help="Cualquier día de la legislatura (DD/MM/AAAA); solo sirve para abrir la página.")
    p.add_argument("--salida", default="ingesta/salida")
    p.add_argument("--pausa", type=float, default=1.0, help="Segundos entre días.")
    args = p.parse_args()

    # Solo se prueba la legislatura pedida (la XVI no tiene votaciones todavía).
    radar.LEGISLATURAS_A_PROBAR = [args.legislatura]
    salida = Path(args.salida)
    dias = dias_con_votaciones(args.legislatura, args.fecha_ref)
    print(f"{args.legislatura}: {len(dias)} días con votaciones ({dias[0]} … {dias[-1]})")
    for n, dia in enumerate(dias, 1):
        if ya_descargado(salida / dia.isoformat()):
            print(f"[{n}/{len(dias)}] {dia} ya descargado")
            continue
        print(f"[{n}/{len(dias)}]", end=" ")
        radar.procesar(dia, salida)
        time.sleep(args.pausa)


if __name__ == "__main__":
    main()
