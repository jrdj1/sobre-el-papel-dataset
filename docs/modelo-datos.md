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

> Nota: las tablas `episodio`, `afirmacion` y `afirmacion_fuente`, heredadas del diseño conjunto con el canal, ya no forman parte del dataset. `cargar_db.py` las borra (`DROP TABLE IF EXISTS`) si encuentra una base antigua que aún las tenga.

## Postgres (Supabase): `supabase/migrations/`

Es la base de datos que lee la web. El esquema exacto está en las migraciones (`0001_esquema.sql`…), que se aplican en orden. Contiene las mismas entidades que SQLite, **sin** `episodio`, `afirmacion` ni `afirmacion_fuente`, y con los mismos identificadores, de modo que ambas bases son intercambiables.

Diferencias con SQLite:
- Tipos nativos: `date` para las fechas, `boolean` para `desglose_disponible` y `asentimiento`, y `jsonb` para `iniciativa.fechas`. `fuente.id` es `bigint` autonumérico.
- Valores cerrados con `CHECK`:
  - `votacion.metodo` ∈ {`electronica`, `llamamiento`, `sin-json`}
  - `votacion.mayoria` ∈ {`simple`, `absoluta`}
  - `votacion.resultado` ∈ {`aprobada`, `rechazada`}
  - `voto.sentido` ∈ {`si`, `no`, `abstencion`, `no_vota`}
  - `fuente.tipo` ∈ {`boe`, `votacion`, `diario_sesiones`, `iniciativa`, `otra`}
- Cada tabla tiene `cargado_en` (`timestamptz`), con la fecha en que la fila entró en la base. No es un dato de la fuente.
- Vista `votacion_por_grupo`: cuenta los votos de cada grupo en cada votación (`si`, `no`, `abstencion`, `no_vota`) a partir de `voto`. Equivale al `por_grupo` de los JSON. Las votaciones sin desglose no aparecen en ella.

Carga (`0002_cargar_dia.sql`):
- `ingesta/normalizar.py` convierte cada carpeta `salida/AAAA-MM-DD/` en filas con la forma de estas tablas. Lo usan tanto `cargar_db.py` (SQLite) como `cargar_supabase.py` (Supabase), así que ambas bases reciben los mismos datos.
- `cargar_supabase.py` envía esas filas, un día por llamada, a la función `cargar_dia(datos jsonb)` (`POST /rest/v1/rpc/cargar_dia`). La función borra las votaciones y disposiciones de ese día y vuelve a insertarlo todo en una sola transacción, así que es idempotente y nunca deja un día a medias.
- Solo `service_role` puede ejecutar `cargar_dia`.

Acceso:
- RLS activado en todas las tablas. La única política es de lectura (`SELECT`) para los roles `anon` y `authenticated`, y además se les retiran los permisos de escritura.
- Solo escribe la carga (`ingesta/cargar_supabase.py`), con la clave `service_role`, que se salta el RLS y nunca sale de `.env` ni de los secrets de GitHub.

## JSON diarios: `ingesta/salida/AAAA-MM-DD/`

- `boe.json`: lista de disposiciones `{id, titulo, seccion, seccion_nombre, departamento, epigrafe, url_pdf, url_html}`.
- `votaciones.json`: lista de votaciones `{url, metodo, desglose_disponible, legislatura, sesion, numero, fecha, punto, titulo, expediente, num_expediente, subgrupo, totales{presentes, a_favor, en_contra, abstenciones, no_votan}, asentimiento, mayoria, aprobada, por_grupo{siglas: {sentido: n}}, diputados[{asiento, diputado, grupo, voto}], url_detalle, url_grafico}`.
  - En votaciones sin JSON (`desglose_disponible: false`), `presentes` y `no_votan` son `null` y `por_grupo` y `diputados` van vacíos.
- `resumen.md`: resumen legible del día.

## Informes para consumidores (pendiente)

Formato por definir. Propuesta: Markdown con una cabecera YAML (frontmatter) que lleve los datos estructurados (totales y voto por grupo de cada votación, disposiciones destacadas con su URL), seguida del texto legible. Así un consumidor puede leer los números sin interpretar el texto.
