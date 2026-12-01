-- =============================================================================
-- Sobre el Papel · Dataset — capa 2: mandatos (quién ocupa cada cargo)
-- =============================================================================
-- Fuente de verdad: estructura/boe-gobierno.json (disposiciones del BOE con su
-- texto literal) → estructura/mandatos.json (ingesta/mandatos.py extraer).
-- =============================================================================

-- Denominación literal del nombramiento ("Ministra de Defensa") y si, tras el
-- cese, la persona sigue en funciones (art. 101.2 CE: "El Gobierno cesante
-- continuará en funciones hasta la toma de posesión del nuevo Gobierno").
alter table mandato add column denominacion text;
alter table mandato add column en_funciones boolean not null default false;

-- {"personas": [...], "mandatos": [...]}
-- Reemplaza todos los mandatos y actualiza las personas en una sola transacción.
create or replace function cargar_mandatos(datos jsonb)
returns jsonb
language plpgsql
security invoker
set search_path = public
as $$
begin
    delete from mandato where true;

    insert into persona (id, nombre)
    select id, nombre
    from jsonb_populate_recordset(null::persona, coalesce(datos -> 'personas', '[]'))
    on conflict (id) do update set nombre = excluded.nombre;

    insert into mandato (id, persona_id, cargo_id, denominacion, desde, hasta, en_funciones,
                         propuesto_por, fuente_nombramiento, fuente_cese)
    select id, persona_id, cargo_id, denominacion, desde, hasta, coalesce(en_funciones, false),
           propuesto_por, fuente_nombramiento, fuente_cese
    from jsonb_populate_recordset(null::mandato, coalesce(datos -> 'mandatos', '[]'));

    -- Personas que ya no tienen mandatos ni afiliaciones.
    delete from persona p
    where p.id not in (select x ->> 'id' from jsonb_array_elements(coalesce(datos -> 'personas', '[]')) x)
      and not exists (select 1 from afiliacion a where a.persona_id = p.id);

    return jsonb_build_object(
        'personas', (select count(*) from persona),
        'mandatos', (select count(*) from mandato),
        'vigentes', (select count(*) from mandato where hasta is null or en_funciones));
end
$$;

revoke execute on function cargar_mandatos(jsonb) from public, anon, authenticated;
grant execute on function cargar_mandatos(jsonb) to service_role;
