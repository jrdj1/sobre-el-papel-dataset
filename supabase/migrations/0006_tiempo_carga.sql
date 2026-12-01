-- =============================================================================
-- Sobre el Papel · Dataset — más tiempo para las cargas de service_role
-- =============================================================================
-- Recargar un día con muchas votaciones (p. ej. 19/12/2024: 107 votaciones y
-- 37.450 votos) borra e inserta decenas de miles de filas en una transacción y
-- superaba el límite de tiempo por sentencia ("canceling statement due to
-- statement timeout"). Solo afecta a service_role, que usa la carga
-- (ingesta/cargar_supabase.py); anon y authenticated mantienen sus límites.
-- =============================================================================

alter role service_role set statement_timeout = '120s';

-- PostgREST lee la configuración de los roles al arrancar: que la recargue ya.
notify pgrst, 'reload config';
