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
├── docs/modelo-datos.md     # tablas SQLite y formato de los JSON
├── ingesta/
│   ├── radar_diario.py      # descarga BOE + votaciones del Congreso de un día
│   ├── cargar_db.py         # vuelca salida/ en db/radar.sqlite (idempotente)
│   ├── db/radar.sqlite
│   └── salida/AAAA-MM-DD/   # boe.json, votaciones.json, resumen.md
├── informes/                # (pendiente) informes .md y .pdf para consumidores
├── web/                     # (pendiente) página que presenta los datos
└── .github/workflows/radar.yml   # ejecución diaria en GitHub Actions
```

## Uso

```
python ingesta/radar_diario.py --fecha 2026-09-30 --salida ingesta/salida
python ingesta/cargar_db.py --fecha 2026-09-30
```

`radar_diario.py --dias N` procesa los N días anteriores a la fecha. El workflow diario procesa ayer y hoy.

## Fuentes y sus particularidades

- **BOE:** API oficial `https://www.boe.es/datosabiertos/api/boe/sumario/AAAAMMDD` (JSON). Domingos sin publicación (404).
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

Diciembre de 2026. La ingesta del BOE y de las votaciones del Pleno funciona y tiene datos reales del 30/09 al 02/10/2026 (último Pleno con votaciones de la XV Legislatura; Cortes disueltas por el RD 806/2026, BOE del 6/10/2026). La XVI Legislatura no tendrá votaciones hasta que se constituyan las Cortes tras las elecciones del 29N.

Pendiente:
- [ ] Definir el formato del informe diario en Markdown (contrato con el canal).
- [ ] Decidir si `ingesta/db/radar.sqlite` se versiona en git o se regenera.
- [ ] Desglose de votaciones por llamamiento desde el Diario de Sesiones.
- [ ] Datos de diputados y grupos (circunscripción, partido, nombre completo del grupo) desde Open Data.
- [ ] Web e informes en PDF.
