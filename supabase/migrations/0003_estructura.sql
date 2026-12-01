-- =============================================================================
-- Sobre el Papel · Dataset — estructura del Estado (árbol + red de contrapesos)
-- =============================================================================
-- Modelo descrito en docs/modelo-datos.md ("Estructura del Estado").
-- Fuente de verdad: estructura/*.toml (anotación con cita literal) y
-- estructura/preceptos.json (texto de cada artículo, descargado del BOE).
--
-- Cada institución, función, relación y cargo lleva su fundamento:
-- norma_id + articulo (→ precepto), apartado y una cita literal del artículo.
-- =============================================================================

create table norma (
    id          text primary key,                 -- 'BOE-A-1978-31229'
    titulo      text not null,
    rango       text,                             -- 'Constitución', 'Ley Orgánica'…
    url         text not null,                    -- ficha en boe.es
    cargado_en  timestamptz not null default now()
);

create table precepto (
    norma_id        text not null references norma(id),
    articulo        text not null,                -- '99' (bloque 'a99' de la API del BOE)
    titulo          text,                         -- 'Artículo 99'
    texto           text not null,                -- literal, última versión vigente
    fecha_vigencia  date,
    url             text not null,                -- bloque en la API de legislación consolidada
    cargado_en      timestamptz not null default now(),
    primary key (norma_id, articulo)
);

create table institucion (
    id          text primary key,                 -- 'congreso', 'tribunal-constitucional'
    nombre      text not null,
    tipo        text not null check (tipo in (
                    'estado', 'soberania', 'jefatura_estado', 'camara', 'parlamento',
                    'gobierno', 'administracion', 'organo_constitucional', 'organo_auxiliar',
                    'organo_consultivo', 'organo_judicial', 'ministerio_fiscal', 'fuerzas',
                    'territorial')),
    poder       text check (poder in ('legislativo', 'ejecutivo', 'judicial')),
    ambito      text not null default 'estatal' check (ambito in ('estatal', 'autonomico', 'local')),
    padre_id    text references institucion(id),
    orden       integer,                          -- orden entre hermanos para mostrar el árbol
    capa        integer not null,                 -- 1 = núcleo constitucional…
    norma_id    text not null,
    articulo    text not null,
    apartado    text,
    cita        text not null,
    cargado_en  timestamptz not null default now(),
    foreign key (norma_id, articulo) references precepto(norma_id, articulo)
);

create table funcion (
    id              text primary key,             -- '<institucion>-<n>'
    institucion_id  text not null references institucion(id),
    etiqueta        text not null,
    norma_id        text not null,
    articulo        text not null,
    apartado        text,
    cita            text not null,
    cargado_en      timestamptz not null default now(),
    foreign key (norma_id, articulo) references precepto(norma_id, articulo)
);

create table relacion (
    id          text primary key,                 -- '<origen>-<tipo>-<destino>[-n]'
    origen_id   text not null references institucion(id),
    destino_id  text not null references institucion(id),
    tipo        text not null check (tipo in (
                    'elige', 'designa', 'nombra', 'propone', 'inviste', 'censura',
                    'solicita_confianza', 'controla', 'disuelve', 'convoca', 'sanciona',
                    'refrenda', 'aprueba', 'autoriza', 'delega', 'revisa', 'recurre', 'juzga',
                    'fiscaliza', 'supervisa', 'asesora', 'dirige', 'gobierna', 'informa')),
    etiqueta    text not null,
    norma_id    text not null,
    articulo    text not null,
    apartado    text,
    cita        text not null,
    cargado_en  timestamptz not null default now(),
    foreign key (norma_id, articulo) references precepto(norma_id, articulo)
);

create table cargo (
    id              text primary key,             -- 'ministro', 'magistrado-tc'
    institucion_id  text not null references institucion(id),
    nombre          text not null,
    plazas          integer,                      -- null si la norma no fija un número
    norma_id        text not null,
    articulo        text not null,
    apartado        text,
    cita            text not null,
    cargado_en      timestamptz not null default now(),
    foreign key (norma_id, articulo) references precepto(norma_id, articulo)
);

-- Capa 2 (quién ocupa cada cargo). Se crean ya para no cambiar el esquema después.
create table persona (
    id          text primary key,
    nombre      text not null,                    -- solo el nombre público del cargo
    cargado_en  timestamptz not null default now()
);

create table mandato (
    id                   text primary key,
    persona_id           text not null references persona(id),
    cargo_id             text not null references cargo(id),
    desde                date,
    hasta                date,                    -- null = en el cargo
    propuesto_por        text references institucion(id),
    fuente_nombramiento  text,                    -- URL del BOE
    fuente_cese          text,
    cargado_en           timestamptz not null default now()
);

create table afiliacion (
    persona_id  text not null references persona(id),
    formacion   text not null,
    desde       date,
    hasta       date,
    fuente      text not null,                    -- solo con fuente oficial
    cargado_en  timestamptz not null default now(),
    primary key (persona_id, formacion, fuente)
);

create index on institucion (padre_id);
create index on funcion (institucion_id);
create index on relacion (origen_id);
create index on relacion (destino_id);
create index on cargo (institucion_id);
create index on mandato (cargo_id);
create index on mandato (persona_id);

-- Mismo régimen de acceso que el resto: lectura pública, escritura solo service_role.
do $$
declare
    t text;
begin
    foreach t in array array[
        'norma', 'precepto', 'institucion', 'funcion', 'relacion', 'cargo',
        'persona', 'mandato', 'afiliacion'
    ] loop
        execute format('alter table %I enable row level security', t);
        execute format(
            'create policy "lectura publica" on %I for select to anon, authenticated using (true)', t);
        execute format('revoke insert, update, delete, truncate on %I from anon, authenticated', t);
        execute format('grant select on %I to anon, authenticated', t);
        execute format('grant select, insert, update, delete on %I to service_role', t);
    end loop;
end
$$;

-- -----------------------------------------------------------------------------
-- Carga de la estructura completa (todas las capas anotadas)
-- -----------------------------------------------------------------------------
-- {"normas": [...], "preceptos": [...], "instituciones": [...], "funciones": [...],
--  "relaciones": [...], "cargos": [...]}
-- Funciones y relaciones se reemplazan enteras; normas, preceptos, instituciones
-- y cargos se actualizan, y se borran los que ya no están en la anotación (si un
-- mandato apunta a un cargo borrado, la clave foránea lo impide y no se carga nada).

create or replace function cargar_estructura(datos jsonb)
returns jsonb
language plpgsql
security invoker
set search_path = public
as $$
begin
    delete from funcion;
    delete from relacion;

    insert into norma (id, titulo, rango, url)
    select id, titulo, rango, url
    from jsonb_populate_recordset(null::norma, coalesce(datos -> 'normas', '[]'))
    on conflict (id) do update set titulo = excluded.titulo, rango = excluded.rango, url = excluded.url;

    insert into precepto (norma_id, articulo, titulo, texto, fecha_vigencia, url)
    select norma_id, articulo, titulo, texto, fecha_vigencia, url
    from jsonb_populate_recordset(null::precepto, coalesce(datos -> 'preceptos', '[]'))
    on conflict (norma_id, articulo) do update set
        titulo = excluded.titulo, texto = excluded.texto,
        fecha_vigencia = excluded.fecha_vigencia, url = excluded.url;

    insert into institucion (id, nombre, tipo, poder, ambito, padre_id, orden, capa,
                             norma_id, articulo, apartado, cita)
    select id, nombre, tipo, poder, coalesce(ambito, 'estatal'), padre_id, orden, capa,
           norma_id, articulo, apartado, cita
    from jsonb_populate_recordset(null::institucion, coalesce(datos -> 'instituciones', '[]'))
    on conflict (id) do update set
        nombre = excluded.nombre, tipo = excluded.tipo, poder = excluded.poder,
        ambito = excluded.ambito, padre_id = excluded.padre_id, orden = excluded.orden,
        capa = excluded.capa, norma_id = excluded.norma_id, articulo = excluded.articulo,
        apartado = excluded.apartado, cita = excluded.cita;

    insert into cargo (id, institucion_id, nombre, plazas, norma_id, articulo, apartado, cita)
    select id, institucion_id, nombre, plazas, norma_id, articulo, apartado, cita
    from jsonb_populate_recordset(null::cargo, coalesce(datos -> 'cargos', '[]'))
    on conflict (id) do update set
        institucion_id = excluded.institucion_id, nombre = excluded.nombre,
        plazas = excluded.plazas, norma_id = excluded.norma_id, articulo = excluded.articulo,
        apartado = excluded.apartado, cita = excluded.cita;

    insert into funcion (id, institucion_id, etiqueta, norma_id, articulo, apartado, cita)
    select id, institucion_id, etiqueta, norma_id, articulo, apartado, cita
    from jsonb_populate_recordset(null::funcion, coalesce(datos -> 'funciones', '[]'));

    insert into relacion (id, origen_id, destino_id, tipo, etiqueta, norma_id, articulo, apartado, cita)
    select id, origen_id, destino_id, tipo, etiqueta, norma_id, articulo, apartado, cita
    from jsonb_populate_recordset(null::relacion, coalesce(datos -> 'relaciones', '[]'));

    -- Lo que ya no está en la anotación.
    delete from cargo where id not in (
        select x ->> 'id' from jsonb_array_elements(coalesce(datos -> 'cargos', '[]')) x);
    delete from institucion where id not in (
        select x ->> 'id' from jsonb_array_elements(coalesce(datos -> 'instituciones', '[]')) x);
    delete from precepto p where not exists (
        select 1 from jsonb_array_elements(coalesce(datos -> 'preceptos', '[]')) x
        where x ->> 'norma_id' = p.norma_id and x ->> 'articulo' = p.articulo);
    delete from norma where id not in (
        select x ->> 'id' from jsonb_array_elements(coalesce(datos -> 'normas', '[]')) x);

    return jsonb_build_object(
        'normas', (select count(*) from norma),
        'preceptos', (select count(*) from precepto),
        'instituciones', (select count(*) from institucion),
        'funciones', (select count(*) from funcion),
        'relaciones', (select count(*) from relacion),
        'cargos', (select count(*) from cargo));
end
$$;

revoke execute on function cargar_estructura(jsonb) from public, anon, authenticated;
grant execute on function cargar_estructura(jsonb) to service_role;
