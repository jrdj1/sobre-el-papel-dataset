# Modelo de datos

## SQLite: `ingesta/db/radar.sqlite`

Lo crea y rellena `ingesta/cargar_db.py` a partir de `ingesta/salida/`. El esquema exacto está en la constante `ESQUEMA` de ese script.

| Entidad | Campos clave | Origen |
|---|---|---|
| legislatura | numero, inicio, fin | Congreso |
| diputado | id, nombre, circunscripcion, grupo, partido | Votaciones (nombre, grupo); el resto pendiente de Open Data de diputados |
| grupo | id, nombre, siglas, legislatura | Votaciones (siglas); nombre pendiente |
| votacion | id, fecha, sesion, numero, punto, titulo, expediente, metodo, desglose_disponible, mayoria, resultado, totales, urls | Congreso Open Data |
| voto | votacion_id, diputado_id, sentido (si/no/abstencion/no_vota), grupo_id, asiento | Congreso Open Data |
| iniciativa | expediente, tipo, autor, estado, fechas, titulo | Congreso Open Data (de momento solo expediente, tipo y título) |
| disposicion_boe | id_boe, fecha, seccion, departamento, epigrafe, titulo, url, url_pdf | API del BOE |
| declaracion | persona, fecha, texto_literal, fuente, contexto | Diario de Sesiones (pendiente) |
| fuente | url, tipo, titulo, consultado | Todas las anteriores |

Identificadores:
- `votacion.id` = `<legislatura>-<sesion>-<numero>`, p. ej. `XV-202-1`.
- `diputado.id` = `<legislatura>-<Apellidos, Nombre>` (los JSON de votaciones no traen identificador propio).
- `grupo.id` = `<legislatura>-<siglas>`, p. ej. `XV-GP`.

> Nota: `cargar_db.py` crea todavía las tablas `episodio`, `afirmacion` y `afirmacion_fuente`, heredadas del diseño conjunto con el canal. Son del pipeline de vídeos, no del dataset, y se quitarán.

## JSON diarios: `ingesta/salida/AAAA-MM-DD/`

- `boe.json`: lista de disposiciones `{id, titulo, seccion, seccion_nombre, departamento, epigrafe, url_pdf, url_html}`.
- `votaciones.json`: lista de votaciones `{url, metodo, desglose_disponible, legislatura, sesion, numero, fecha, punto, titulo, expediente, num_expediente, subgrupo, totales{presentes, a_favor, en_contra, abstenciones, no_votan}, asentimiento, mayoria, aprobada, por_grupo{siglas: {sentido: n}}, diputados[{asiento, diputado, grupo, voto}], url_detalle, url_grafico}`.
  - En votaciones sin JSON (`desglose_disponible: false`), `presentes` y `no_votan` son `null` y `por_grupo` y `diputados` van vacíos.
- `resumen.md`: resumen legible del día.

## Informes para consumidores (pendiente)

Formato por definir. Propuesta: Markdown con una cabecera YAML (frontmatter) que lleve los datos estructurados (totales y voto por grupo de cada votación, disposiciones destacadas con su URL), seguida del texto legible. Así un consumidor puede leer los números sin interpretar el texto.
