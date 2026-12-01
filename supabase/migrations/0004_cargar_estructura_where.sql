-- =============================================================================
-- Sobre el Papel · Dataset — corrección de cargar_estructura()
-- =============================================================================
-- Supabase activa pg_safeupdate en las peticiones de la API REST: rechaza
-- DELETE sin WHERE ("DELETE requires a WHERE clause"). La versión de 0003
-- vaciaba funcion y relacion con `delete from funcion;`. Aquí se añade
-- `where true`, que vacía igual pero pasa el control. El resto no cambia.
-- =============================================================================

create or replace function cargar_estructura(datos jsonb)
returns jsonb
language plpgsql
security invoker
set search_path = public
as $$
begin
    delete from funcion where true;
    delete from relacion where true;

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
