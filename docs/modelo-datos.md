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

## Estructura del Estado: `estructura/`

Describe cómo está organizado el Estado: qué instituciones hay, qué hace cada una, cómo se controlan entre sí y qué cargos tienen. Es a la vez un árbol (cada institución tiene un padre) y una red (las relaciones entre instituciones cruzan el árbol).

### Fuente de verdad

- `estructura/*.toml`: anotación hecha a mano, versionada. Cada institución, función, relación y cargo lleva su **fundamento**: norma (identificador del BOE), artículo, apartado y una **cita literal** breve del artículo.
- `estructura/preceptos.json`: texto literal de cada artículo citado, descargado de la API de legislación consolidada del BOE (`https://www.boe.es/datosabiertos/api/legislacion-consolidada/id/<norma>/texto/bloque/a<N>`). Lo genera `ingesta/estructura.py descargar`. Se guarda la última versión vigente del artículo.
- `ingesta/estructura.py validar` comprueba, sin red, que cada cita aparece literalmente en el texto de su artículo, que no hay identificadores repetidos y que todas las referencias (padre, origen, destino) existen. Si algo no cuadra, no se carga.

Las anotaciones (`etiqueta` de funciones y relaciones, `padre` de cada institución) son descripciones breves y neutras escritas por el dataset para poder navegar. Lo que tiene valor de fuente es el texto literal del artículo, que siempre acompaña a la anotación. El `padre` sigue la dependencia que fija la norma (el Tribunal de Cuentas «dependerá directamente de las Cortes Generales»; el Consejo de Estado es «órgano consultivo del Gobierno») y, si no la fija, el título en que se regula (el Ministerio Fiscal cuelga del Poder Judicial porque la Constitución lo regula en su Título VI). Si un artículo de otra norma no tiene en la API el identificador `a<N>` (la LOREG los escribe en letra: `acientosesentaydos`), la anotación lo indica con `bloque`.

### Capas

1. **Núcleo constitucional** (`01-nucleo.toml`): Estado, soberanía, Corona, Cortes, Gobierno, Poder Judicial, Tribunal Constitucional, órganos constitucionales y organización territorial, con sus funciones y contrapesos según la Constitución.
2. **Quién ocupa cada cargo**: `persona` y `mandato`, a partir de los nombramientos y ceses del BOE (sección 2A). Ver «Capa 2» más abajo. `afiliacion` sigue vacía.
3. **Administración General del Estado** (pendiente): ministerios hasta direcciones generales, según sus reales decretos de estructura.
4. **Comunidades autónomas** y 5. **Entidades locales y organismos públicos** (pendiente).

### Tablas

| Tabla | Campos | Notas |
|---|---|---|
| `norma` | id, titulo, rango, url | id del BOE, p. ej. `BOE-A-1978-31229` (Constitución) |
| `precepto` | norma_id, articulo, titulo, texto, fecha_vigencia, url | Texto literal del artículo. Clave: (norma_id, articulo) |
| `institucion` | id, nombre, tipo, poder, ambito, padre_id, orden, *fundamento* | `poder` ∈ {legislativo, ejecutivo, judicial} o vacío |
| `funcion` | id, institucion_id, etiqueta, *fundamento* | |
| `relacion` | id, origen_id, destino_id, tipo, etiqueta, *fundamento* | Contrapesos: quién elige, nombra, controla… a quién |
| `cargo` | id, institucion_id, nombre, plazas, *fundamento* | `plazas` vacío si la norma no fija un número |
| `persona` | id, nombre | Capa 2. Solo el nombre: nada de datos privados |
| `mandato` | id, persona_id, cargo_id, denominacion, desde, hasta, en_funciones, propuesto_por, fuente_nombramiento, fuente_cese | Capa 2. `propuesto_por` es una institución, tal como consta en el nombramiento |
| `afiliacion` | persona_id, formacion, desde, hasta, fuente | Capa 2. Solo si una fuente oficial la publica; si no, no hay fila |

*fundamento* = `norma_id`, `articulo`, `apartado`, `cita`. `(norma_id, articulo)` apunta a `precepto`.

Valores cerrados:
- `institucion.tipo` ∈ {`estado`, `soberania`, `jefatura_estado`, `camara`, `parlamento`, `gobierno`, `administracion`, `organo_constitucional`, `organo_auxiliar`, `organo_consultivo`, `organo_judicial`, `ministerio_fiscal`, `fuerzas`, `territorial`}
- `institucion.ambito` ∈ {`estatal`, `autonomico`, `local`}
- `relacion.tipo` ∈ {`elige`, `designa`, `nombra`, `propone`, `inviste`, `censura`, `solicita_confianza`, `controla`, `disuelve`, `convoca`, `sanciona`, `refrenda`, `aprueba`, `autoriza`, `delega`, `revisa`, `recurre`, `juzga`, `fiscaliza`, `supervisa`, `asesora`, `dirige`, `gobierna`, `informa`}

### Capa 2: mandatos

Fuente de verdad, en dos pasos y ambos versionados:
- `estructura/boe-gobierno.json`: lo genera `ingesta/mandatos.py escanear`. Recorre el sumario del BOE día a día y guarda cada disposición de la sección 2A (Jefatura del Estado y Presidencia del Gobierno) sobre el Presidente, los Vicepresidentes y los Ministros, con su título y el **texto literal de su cuerpo**, del XML oficial (`boe.es/diario_boe/xml.php?id=…`). Indica el periodo escaneado (`escaneado_desde`, `escaneado_hasta`).
- `estructura/mandatos.json`: lo genera `ingesta/mandatos.py extraer`, sin red, a partir del anterior. Contiene `cobertura`, `personas` y `mandatos`.

Reglas de extracción:
- Un nombramiento abre un mandato; un cese cierra el mandato abierto de esa persona en ese cargo (si tiene dos, el de la misma denominación).
- Si alguien es nombrado «Vicepresidenta Segunda del Gobierno y Ministra de Trabajo», son dos mandatos.
- `desde` y `hasta` son la **fecha de publicación en el BOE** del nombramiento y del cese, no la fecha del real decreto ni la de toma de posesión.
- `en_funciones` = true si el cese dice que la persona continúa en funciones (cese del Gobierno tras elecciones, art. 101.2 CE). En ese caso sigue ejerciendo hasta que tome posesión el siguiente Gobierno, aunque `hasta` tenga fecha.
- `propuesto_por` es la institución que figura tras «a propuesta del…» en el texto; si el texto no lo dice, queda vacío.
- Los ceses de personas nombradas antes del inicio del escaneo no tienen mandato que cerrar y se ignoran con un aviso.
- `persona.id` es el nombre sin tildes en minúsculas y con guiones (`pedro-sanchez-perez-castejon`). Solo se guarda el nombre público del cargo.

Actualización: el workflow diario ejecuta `escanear` (retoma desde `escaneado_hasta` y vuelve a revisar ese día, por si hubo un BOE extraordinario por la tarde) y `extraer`, commitea ambos archivos y recarga los mandatos en Supabase con `cargar_mandatos`.

Cobertura actual: Gobierno (Presidente, Vicepresidentes y Ministros) desde el 17/11/2023 (nombramiento del Presidente tras la investidura de la XV Legislatura). Tribunal Constitucional, CGPJ, Fiscal General, Defensor del Pueblo, diputados y senadores: pendientes.

Columnas que añade la migración `0005`: `mandato.denominacion` (literal del BOE, p. ej. «Ministra de Defensa») y `mandato.en_funciones`. La función `cargar_mandatos(datos jsonb)` reemplaza todos los mandatos en una transacción.

Carga: `cargar_db.py` incluye la estructura en SQLite; `cargar_supabase.py --estructura` la envía a la función `cargar_estructura(datos jsonb)` (migración `0003`), que reemplaza funciones y relaciones y actualiza el resto en una sola transacción.

## JSON diarios: `ingesta/salida/AAAA-MM-DD/`

- `boe.json`: lista de disposiciones `{id, titulo, seccion, seccion_nombre, departamento, epigrafe, url_pdf, url_html}`.
- `votaciones.json`: lista de votaciones `{url, metodo, desglose_disponible, legislatura, sesion, numero, fecha, punto, titulo, expediente, num_expediente, subgrupo, totales{presentes, a_favor, en_contra, abstenciones, no_votan}, asentimiento, mayoria, aprobada, por_grupo{siglas: {sentido: n}}, diputados[{asiento, diputado, grupo, voto}], url_detalle, url_grafico}`.
  - En votaciones sin JSON (`desglose_disponible: false`), `presentes` y `no_votan` son `null` y `por_grupo` y `diputados` van vacíos.
- `resumen.md`: resumen legible del día.

Si una fuente **no responde** (403, error del servidor, red…), su archivo no se escribe: se conserva el de una ejecución anterior o, si no lo había, el archivo no existe. Así un fallo nunca se confunde con un día sin datos (`[]`). El `resumen.md` lo indica («⚠ La web del Congreso no respondió…») y `radar_diario.py` termina con código 2. El workflow guarda y carga lo que sí obtuvo y acaba en rojo para que se relance. Un 404 sí significa «no hay»: un domingo sin BOE o un JSON de votación que el Congreso enlaza pero no existe (en ese caso se usan los totales del HTML).

## Informes para consumidores (pendiente)

Formato por definir. Propuesta: Markdown con una cabecera YAML (frontmatter) que lleve los datos estructurados (totales y voto por grupo de cada votación, disposiciones destacadas con su URL), seguida del texto legible. Así un consumidor puede leer los números sin interpretar el texto.
