-- =============================================================================
-- Sobre el Papel · Dataset — esquema inicial para Supabase (Postgres)
-- =============================================================================
-- Mismas entidades e identificadores que el SQLite de ingesta/cargar_db.py,
-- sin las tablas del canal de vídeos (episodio, afirmacion, afirmacion_fuente).
-- Documentado en docs/modelo-datos.md.
--
-- Acceso: RLS activado en todo; lectura pública (anon/authenticated) y
-- escritura solo con la clave service_role (que se salta el RLS).
-- =============================================================================

-- -----------------------------------------------------------------------------
-- Tablas
-- -----------------------------------------------------------------------------

create table legislatura (
    numero      text primary key,                 -- 'XV', 'XVI'
    inicio      date,
    fin         date,                             -- fecha del real decreto de disolución
    cargado_en  timestamptz not null default now()
);

create table grupo (
    id          text primary key,                 -- '<legislatura>-<siglas>', p. ej. 'XV-GP'
    nombre      text,                             -- nombre completo (pendiente: Open Data de órganos)
    siglas      text not null,                    -- tal como figura en las votaciones
    legislatura text not null references legislatura(numero),
    cargado_en  timestamptz not null default now()
);

create table diputado (
    id              text primary key,             -- '<legislatura>-<Apellidos, Nombre>'
    nombre          text not null,                -- 'Apellidos, Nombre'
    circunscripcion text,                         -- pendiente: Open Data de diputados
    grupo           text references grupo(id),    -- grupo de su voto más reciente cargado
    partido         text,                         -- pendiente: Open Data de diputados
    cargado_en      timestamptz not null default now()
);

create table iniciativa (
    expediente  text primary key,                 -- '162/000814'
    tipo        text,                             -- prefijo del expediente ('162' = PNL en Pleno…)
    autor       text,
    estado      text,
    fechas      jsonb,
    titulo      text,
    legislatura text references legislatura(numero),
    cargado_en  timestamptz not null default now()
);

create table votacion (
    id                  text primary key,         -- '<legislatura>-<sesion>-<numero>'
    legislatura         text references legislatura(numero),
    fecha               date not null,
    sesion              integer,
    numero              integer,
    punto               text,                     -- punto del orden del día
    titulo              text,                     -- texto de la iniciativa votada
    subgrupo            text,
    expediente          text references iniciativa(expediente),
    metodo              text not null check (metodo in ('electronica', 'llamamiento', 'sin-json')),
    desglose_disponible boolean not null,         -- true si hay voto por diputado
    mayoria             text check (mayoria in ('simple', 'absoluta')),   -- detección heurística
    asentimiento        boolean not null default false,
    resultado           text check (resultado in ('aprobada', 'rechazada')),
    presentes           integer,                  -- null si la fuente no lo da
    a_favor             integer,
    en_contra           integer,
    abstenciones        integer,
    no_votan            integer,                  -- null si la fuente no lo da
    url                 text,                     -- JSON de Open Data (o Diario de Sesiones)
    url_detalle         text,
    url_grafico         text,
    cargado_en          timestamptz not null default now()
);

create table voto (
    votacion_id text not null references votacion(id) on delete cascade,
    diputado_id text not null references diputado(id),
    sentido     text not null check (sentido in ('si', 'no', 'abstencion', 'no_vota')),
    grupo_id    text references grupo(id),        -- grupo en el momento de votar
    asiento     text,
    cargado_en  timestamptz not null default now(),
    primary key (votacion_id, diputado_id)
);

create table disposicion_boe (
    id_boe         text primary key,              -- 'BOE-A-2026-20264'
    fecha          date not null,
    seccion        text,
    seccion_nombre text,
    departamento   text,
    epigrafe       text,
    titulo         text,
    url            text,
    url_pdf        text,
    cargado_en     timestamptz not null default now()
);

create table fuente (
    id          bigint generated always as identity primary key,
    url         text not null unique,
    tipo        text check (tipo in ('boe', 'votacion', 'diario_sesiones', 'iniciativa', 'otra')),
    titulo      text,
    consultado  date,
    cargado_en  timestamptz not null default now()
);

create table declaracion (
    id            bigint generated always as identity primary key,
    persona       text not null,
    fecha         date not null,
    texto_literal text not null,                  -- solo de la transcripción oficial
    fuente_id     bigint references fuente(id),
    contexto      text,
    cargado_en    timestamptz not null default now()
);

-- -----------------------------------------------------------------------------
-- Índices (las claves primarias ya tienen el suyo)
-- -----------------------------------------------------------------------------

create index idx_votacion_fecha      on votacion(fecha);
create index idx_votacion_expediente on votacion(expediente);
create index idx_voto_diputado       on voto(diputado_id);
create index idx_voto_grupo          on voto(grupo_id);
create index idx_boe_fecha           on disposicion_boe(fecha);
create index idx_diputado_grupo      on diputado(grupo);
create index idx_declaracion_fecha   on declaracion(fecha);

-- -----------------------------------------------------------------------------
-- Vistas
-- -----------------------------------------------------------------------------

-- Voto por grupo en cada votación (equivale a `por_grupo` de los JSON).
-- security_invoker: la vista respeta el RLS de quien consulta.
create view votacion_por_grupo
with (security_invoker = true) as
select
    v.votacion_id,
    v.grupo_id,
    g.siglas,
    count(*) filter (where v.sentido = 'si')         as si,
    count(*) filter (where v.sentido = 'no')         as no,
    count(*) filter (where v.sentido = 'abstencion') as abstencion,
    count(*) filter (where v.sentido = 'no_vota')    as no_vota
from voto v
left join grupo g on g.id = v.grupo_id
group by v.votacion_id, v.grupo_id, g.siglas;

-- -----------------------------------------------------------------------------
-- Acceso: lectura pública, escritura solo con service_role
-- -----------------------------------------------------------------------------

do $$
declare
    t text;
begin
    foreach t in array array[
        'legislatura', 'grupo', 'diputado', 'iniciativa', 'votacion',
        'voto', 'disposicion_boe', 'fuente', 'declaracion'
    ] loop
        execute format('alter table %I enable row level security', t);
        execute format(
            'create policy "lectura publica" on %I for select to anon, authenticated using (true)', t);
        execute format('revoke insert, update, delete, truncate on %I from anon, authenticated', t);
        execute format('grant select on %I to anon, authenticated', t);
    end loop;
end
$$;

revoke insert, update, delete, truncate on votacion_por_grupo from anon, authenticated;
grant select on votacion_por_grupo to anon, authenticated;
