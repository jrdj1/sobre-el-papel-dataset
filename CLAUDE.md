# Sobre el Papel · Dataset

Ecosistema de datos abiertos sobre la actividad política en España: recoge cada día lo que publican las fuentes oficiales (BOE, Congreso de los Diputados y, más adelante, Senado y otros), lo guarda en una base de datos y lo presenta en una web y en informes en Markdown y PDF.

Es un proyecto **independiente** del canal de vídeos *Sobre el Papel* (`F:\PROYECTOS\YOUTUBE\sobre-el-papel`). El canal es un consumidor más: lee los informes en Markdown y nunca modifica nada de este repositorio.

## Reglas de oro (no negociables)

1. **Solo fuentes oficiales.** Cada registro guarda la URL de la que sale. Sin fuente, no entra.
2. **Neutral.** El dataset describe hechos (qué se votó, qué se publicó). No valora ni aplica ninguna línea editorial; eso es cosa de quien lo consuma.
3. **Fiel al original.** No se corrigen ni se reinterpretan los datos de la fuente. Si algo falta (p. ej. el desglose de una votación por llamamiento), se marca como no disponible, nunca se rellena a mano ni se estima.
4. **Datos personales fuera.** Solo información pública del cargo (nombre, grupo, voto). Nunca domicilios, familia ni datos privados.
5. **Reproducible.** Cualquier dato debe poder regenerarse ejecutando los scripts contra las fuentes.

## Estructura

```
F:\Proyectos_GitHub\sobre-el-papel-dataset\
├── CLAUDE.md
├── docs/modelo-datos.md     # tablas (SQLite y Postgres) y formato de los JSON
├── docs/puesta-en-marcha.md # pasos manuales: GitHub, Supabase, secrets, Vercel
├── ingesta/
│   ├── radar_diario.py      # descarga BOE + votaciones del Congreso de un día
│   ├── normalizar.py        # convierte salida/AAAA-MM-DD/ en filas (común a ambos cargadores)
│   ├── cargar_db.py         # vuelca salida/ en db/radar.sqlite (idempotente)
│   ├── cargar_supabase.py   # vuelca salida/ en Supabase vía cargar_dia() (idempotente)
│   ├── estructura.py        # descarga y valida los artículos citados en estructura/
│   ├── historico_congreso.py # todos los días con votaciones de una legislatura
│   ├── mandatos.py          # capa 2: nombramientos y ceses del Gobierno en el BOE
│   ├── db/radar.sqlite      # copia local, ignorada en git
│   └── salida/AAAA-MM-DD/   # boe.json, votaciones.json, resumen.md
├── supabase/migrations/     # esquema (0001), carga diaria (0002), estructura del Estado (0003-0006)
├── estructura/              # anotación del Estado (*.toml, con cita literal) y preceptos.json (texto del BOE)
├── informes/                # (pendiente) informes .md y .pdf para consumidores
├── web/                     # (pendiente) Next.js desplegado en Vercel
├── .env.example             # variables necesarias, sin valores (copiar a .env)
└── .github/workflows/radar.yml   # ejecución diaria en GitHub Actions
```

## Arquitectura (decidida en noviembre de 2026)

- **Fuente de verdad:** los JSON de `ingesta/salida/`, versionados en git. Todo lo demás se regenera desde ellos.
- **Base de datos: Supabase (Postgres).** Es la base "oficial" que lee la web.
  - El esquema vive en `supabase/migrations/*.sql`, versionado. Se parte del modelo de `docs/modelo-datos.md` sin las tablas del canal (`episodio`, `afirmacion`, `afirmacion_fuente`).
  - La carga la hace `ingesta/cargar_supabase.py` (solo librería estándar, API REST). El script llama a una función Postgres `cargar_dia(...)` que reemplaza cada día entero en una sola transacción, así que la carga es idempotente.
  - RLS activado en todas las tablas, con una sola política: `SELECT` para `anon`. Nadie escribe desde fuera.
- **SQLite local:** se mantiene como copia secundaria para trabajar sin conexión y para probar, sin las tablas del canal.
- **Web: Next.js + TypeScript en `web/`, desplegada en Vercel.** Lee Supabase con la clave `anon` y regenera las páginas cada pocas horas (ISR). Páginas iniciales: inicio (último día), `/votaciones`, `/votaciones/[id]`, `/boe/[fecha]` y `/metodologia`.
- **Secretos:** `SUPABASE_URL` y `SUPABASE_SERVICE_ROLE_KEY` van en `.env` (ignorado) y como secrets del repo de GitHub para el workflow. La clave `service_role` nunca va a Vercel ni al código. Vercel solo tiene `NEXT_PUBLIC_SUPABASE_URL` y `NEXT_PUBLIC_SUPABASE_ANON_KEY`.
- **Cuentas y nube:** las cuentas y proyectos de GitHub, Supabase y Vercel los crea Jorge a mano, y también introduce las claves. Antes de crear recursos, migrar datos, desplegar o borrar hay que pedirle permiso explícito.
- **Orden de trabajo:** esquema → limpiar SQLite → carga (primero en local, luego contra Supabase) → cuentas → carga real → web en local → despliegue.

## Uso

```
python ingesta/radar_diario.py --fecha 2026-09-30 --salida ingesta/salida
python ingesta/cargar_db.py --fecha 2026-09-30
python ingesta/cargar_supabase.py --fecha 2026-09-30   # necesita .env
python ingesta/cargar_supabase.py --volcar carpeta/    # sin red: escribe lo que enviaría
python ingesta/historico_congreso.py --legislatura XV  # todos los días con votaciones (reanudable)
python ingesta/estructura.py descargar                # artículos citados en estructura/*.toml → preceptos.json
python ingesta/estructura.py validar                  # sin red: cada cita aparece literal en su artículo
python ingesta/cargar_supabase.py --estructura        # carga la estructura (necesita la migración 0003)
python ingesta/mandatos.py escanear                   # nombramientos y ceses del Gobierno en el BOE (reanudable)
python ingesta/mandatos.py extraer                    # sin red: → estructura/mandatos.json
python ingesta/cargar_supabase.py --mandatos          # carga los mandatos (migración 0005)
npm --prefix web run dev                               # web en local (necesita web/.env.local)
```

`radar_diario.py --dias N` y `cargar_supabase.py --dias N` procesan los N días que acaban en la fecha (por defecto, hoy). El workflow diario procesa ayer y hoy: descarga, actualiza los nombramientos y ceses del Gobierno (`mandatos.py escanear` y `extraer`), commitea los JSON y, si el repo tiene los secrets `SUPABASE_URL` y `SUPABASE_SERVICE_ROLE_KEY`, carga Supabase (días y mandatos).

## Fuentes y sus particularidades

- **BOE:** API oficial `https://www.boe.es/datosabiertos/api/boe/sumario/AAAAMMDD` (JSON). Domingos sin publicación (404). Algunos sumarios (sobre todo los extraordinarios) anidan departamentos, epígrafes e items dentro de una clave `texto`; `obtener_boe` avisa si alguna disposición del JSON queda sin leer.
- **Fuente caída ≠ día vacío:** si el BOE o el Congreso no responden (403, 5xx…), no se escribe su archivo y `radar_diario.py` sale con código 2; el workflow guarda lo obtenido y termina en rojo. El 1/12/2026 congreso.es devolvió 403 durante unas horas, tanto a GitHub Actions como en local.
- **Congreso, votaciones:** la página Open Data (`/es/opendata/votaciones`) no tiene API estable; se lee su HTML. Cada votación electrónica enlaza un JSON con el voto de cada diputado.
  - Las votaciones **públicas por llamamiento** no tienen JSON: solo totales en el HTML; el voto por diputado está en el Diario de Sesiones (PDF). Se guardan con `metodo: llamamiento` y `desglose_disponible: false`.
  - Las votaciones **separadas por puntos** aparecen como un bloque contenedor sin totales con un sub-bloque por punto.
  - La página incluye `diasVotaciones`, la lista de días con votaciones de la legislatura.
  - Las leyes orgánicas exigen mayoría absoluta (176) en la votación de conjunto; la detección es heurística (`mayoria`).

## Convenciones

- Idioma: todo en español (código comentado en español, nombres en español o inglés técnico).
- Fechas en ISO (`2026-12-03`). Zona horaria Europe/Madrid.
- Python 3.12, solo librería estándar en la ingesta.
- Cambiar el formato de `salida/` o de los informes es cambiar el contrato con los consumidores: se documenta en `docs/modelo-datos.md` antes de hacerlo.

## Estado actual

Diciembre de 2026. La ingesta del BOE y de las votaciones del Pleno funciona y tiene todas las votaciones del Pleno de la XV Legislatura (147 días, 19/09/2023–02/10/2026: 2.195 votaciones y 760.518 votos, cargadas en Supabase el 01/12/2026), con el BOE de esos días y el diario desde el 30/11/2026 (último Pleno: 02/10/2026; Cortes disueltas por el RD 806/2026, BOE del 6/10/2026). La XVI Legislatura no tendrá votaciones hasta que se constituyan las Cortes tras las elecciones del 29N.

Pendiente:
- [ ] Definir el formato del informe diario en Markdown (contrato con el canal).
- [x] `ingesta/db/radar.sqlite` no se versiona: se regenera desde los JSON.
- [x] Esquema Postgres en `supabase/migrations/` y carga con `cargar_supabase.py` (probados en PGlite y en Supabase real).
- [x] Quitar de `cargar_db.py` las tablas del canal.
- [x] Paso de carga a Supabase en el workflow diario (se salta si faltan los secrets).
- [x] Proyecto de Supabase creado (región UE), migraciones 0001 y 0002 aplicadas y primera carga real hecha el 30/11/2026 (30/09–02/10: 23 votaciones, 7.000 votos, 567 disposiciones; coincide con SQLite y con el `por_grupo` de los JSON).
- [x] Web en `web/` (Next.js 16) funcionando en local contra Supabase: inicio, votaciones, detalle, BOE, metodología y `/estado` (diagrama de contrapesos y árbol de instituciones con los artículos de la Constitución).
- [ ] Visualizaciones (hemiciclo, afinidad, cohesión) y despliegue en Vercel.
- [x] Repo de GitHub público. Licencias: código MIT (`LICENSE`), datos CC BY 4.0 (`LICENSE-datos.md`).
- [x] Repo en GitHub: https://github.com/jrdj1/sobre-el-papel-dataset (público, `main` subido el 30/11/2026).
- [x] Secrets `SUPABASE_URL` y `SUPABASE_SERVICE_ROLE_KEY` añadidos al repo (30/11/2026). Primera ejecución completa del workflow el 01/12/2026, lanzada a mano: commit de los JSON y carga en Supabase correctos. La ejecución programada de esa mañana no llegó a dispararse.
- [ ] Desglose de votaciones por llamamiento desde el Diario de Sesiones.
- [ ] Datos de diputados y grupos (circunscripción, partido, nombre completo del grupo) desde Open Data.
- [ ] Informes en PDF.
- [x] Estructura del Estado, capa 1 (núcleo constitucional): 24 instituciones, 43 funciones, 60 relaciones y 11 cargos, cada uno con su cita literal validada contra el BOE. Probada en SQLite y PGlite y cargada en Supabase el 01/12/2026 (migraciones 0003 y 0004).
- [x] Estructura, capa 2 (Gobierno): 28 personas y 37 mandatos de Presidente, Vicepresidentes y Ministros desde el 17/11/2023, extraídos de 38 disposiciones del BOE (`ingesta/mandatos.py`). Cargados en Supabase (migraciones 0005 y 0006) y visibles en `/estado`.
- [ ] Capa 2, resto de cargos: Tribunal Constitucional, CGPJ, Fiscal General, Defensor del Pueblo, diputados y senadores.
- [x] El workflow diario actualiza los mandatos: escanea el BOE desde el último día revisado (repasándolo), regenera `estructura/mandatos.json`, lo commitea con los JSON del día y recarga los mandatos en Supabase.
- [ ] Estructura, capas 3-5: Administración General del Estado, comunidades autónomas y entidades locales.
