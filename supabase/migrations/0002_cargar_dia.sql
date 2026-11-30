-- =============================================================================
-- Sobre el Papel · Dataset — función de carga de un día
-- =============================================================================
-- La llama ingesta/cargar_supabase.py (POST /rest/v1/rpc/cargar_dia) con la
-- salida de ingesta/normalizar.py:
--   {"fecha": "AAAA-MM-DD", "legislaturas": [...], "iniciativas": [...],
--    "grupos": [...], "diputados": [...], "votaciones": [...], "votos": [...],
--    "disposiciones": [...], "fuentes": [...]}
--
-- Reemplaza el día entero dentro de una sola transacción (la de la llamada):
-- si algo falla, no queda nada a medias. Es idempotente y aplica las mismas
-- reglas que el cargador de SQLite (ingesta/cargar_db.py).
--
-- Solo puede ejecutarla service_role; el público no.
-- =============================================================================

create or replace function cargar_dia(datos jsonb)
returns jsonb
language plpgsql
security invoker
set search_path = public
as $$
declare
    dia date := (datos ->> 'fecha')::date;
begin
    if dia is null then
        raise exception 'cargar_dia: falta la fecha';
    end if;

    -- Se reemplaza el día entero (los votos caen en cascada con su votación).
    delete from votacion where fecha = dia;
    delete from disposicion_boe where fecha = dia;

    insert into legislatura (numero, inicio, fin)
    select numero, inicio, fin
    from jsonb_populate_recordset(null::legislatura, coalesce(datos -> 'legislaturas', '[]'))
    on conflict (numero) do nothing;

    insert into iniciativa (expediente, tipo, titulo, legislatura)
    select expediente, tipo, titulo, legislatura
    from jsonb_populate_recordset(null::iniciativa, coalesce(datos -> 'iniciativas', '[]'))
    on conflict (expediente) do update
        set titulo = excluded.titulo, cargado_en = now();

    insert into grupo (id, siglas, legislatura)
    select id, siglas, legislatura
    from jsonb_populate_recordset(null::grupo, coalesce(datos -> 'grupos', '[]'))
    on conflict (id) do nothing;

    insert into diputado (id, nombre, grupo)
    select id, nombre, grupo
    from jsonb_populate_recordset(null::diputado, coalesce(datos -> 'diputados', '[]'))
    on conflict (id) do update
        set grupo = excluded.grupo, cargado_en = now();

    insert into votacion (
        id, legislatura, fecha, sesion, numero, punto, titulo, subgrupo, expediente,
        metodo, desglose_disponible, mayoria, asentimiento, resultado,
        presentes, a_favor, en_contra, abstenciones, no_votan, url, url_detalle, url_grafico)
    select
        id, legislatura, fecha, sesion, numero, punto, titulo, subgrupo, expediente,
        metodo, desglose_disponible, mayoria, asentimiento, resultado,
        presentes, a_favor, en_contra, abstenciones, no_votan, url, url_detalle, url_grafico
    from jsonb_populate_recordset(null::votacion, coalesce(datos -> 'votaciones', '[]'))
    on conflict (id) do update set
        legislatura = excluded.legislatura, fecha = excluded.fecha, sesion = excluded.sesion,
        numero = excluded.numero, punto = excluded.punto, titulo = excluded.titulo,
        subgrupo = excluded.subgrupo, expediente = excluded.expediente,
        metodo = excluded.metodo, desglose_disponible = excluded.desglose_disponible,
        mayoria = excluded.mayoria, asentimiento = excluded.asentimiento,
        resultado = excluded.resultado, presentes = excluded.presentes,
        a_favor = excluded.a_favor, en_contra = excluded.en_contra,
        abstenciones = excluded.abstenciones, no_votan = excluded.no_votan,
        url = excluded.url, url_detalle = excluded.url_detalle,
        url_grafico = excluded.url_grafico, cargado_en = now();

    insert into voto (votacion_id, diputado_id, sentido, grupo_id, asiento)
    select votacion_id, diputado_id, sentido, grupo_id, asiento
    from jsonb_populate_recordset(null::voto, coalesce(datos -> 'votos', '[]'))
    on conflict (votacion_id, diputado_id) do update set
        sentido = excluded.sentido, grupo_id = excluded.grupo_id,
        asiento = excluded.asiento, cargado_en = now();

    insert into disposicion_boe (
        id_boe, fecha, seccion, seccion_nombre, departamento, epigrafe, titulo, url, url_pdf)
    select id_boe, fecha, seccion, seccion_nombre, departamento, epigrafe, titulo, url, url_pdf
    from jsonb_populate_recordset(null::disposicion_boe, coalesce(datos -> 'disposiciones', '[]'))
    on conflict (id_boe) do update set
        fecha = excluded.fecha, seccion = excluded.seccion,
        seccion_nombre = excluded.seccion_nombre, departamento = excluded.departamento,
        epigrafe = excluded.epigrafe, titulo = excluded.titulo, url = excluded.url,
        url_pdf = excluded.url_pdf, cargado_en = now();

    -- `fuente.id` es autonumérico: se leen solo las columnas propias.
    insert into fuente (url, tipo, titulo, consultado)
    select f.url, f.tipo, f.titulo, f.consultado
    from jsonb_to_recordset(coalesce(datos -> 'fuentes', '[]'))
        as f(url text, tipo text, titulo text, consultado date)
    on conflict (url) do update set consultado = excluded.consultado;

    return jsonb_build_object(
        'fecha', dia,
        'disposiciones', jsonb_array_length(coalesce(datos -> 'disposiciones', '[]')),
        'votaciones', jsonb_array_length(coalesce(datos -> 'votaciones', '[]')),
        'votos', jsonb_array_length(coalesce(datos -> 'votos', '[]'))
    );
end
$$;

-- service_role ya tiene estos permisos en Supabase por defecto; se dejan explícitos
-- para no depender de esa configuración.
grant select, insert, update, delete on all tables in schema public to service_role;
grant usage, select on all sequences in schema public to service_role;

-- Postgres da EXECUTE a PUBLIC por defecto: se quita y se concede solo a service_role.
revoke execute on function cargar_dia(jsonb) from public, anon, authenticated;
grant execute on function cargar_dia(jsonb) to service_role;
