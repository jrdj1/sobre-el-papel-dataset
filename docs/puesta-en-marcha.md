# Puesta en marcha (GitHub, Supabase y Vercel)

Pasos manuales para dejar el dataset en la nube. Las cuentas, los proyectos y las claves los crea y gestiona Jorge. Las claves nunca se pegan en el código, en el chat ni en un commit.

## 1. GitHub (repo público)

1. Revisa con qué email firmas los commits. En un repo público el email de cada commit es visible. Si prefieres no mostrar el tuyo, usa el email `…@users.noreply.github.com` (GitHub → Settings → Emails → "Keep my email addresses private") y configúralo en este repo:
   ```
   git config user.email "<ID>+<usuario>@users.noreply.github.com"
   ```
2. Crea en GitHub el repo **vacío** `sobre-el-papel-dataset`, **público** y sin README, `.gitignore` ni licencia (ya están en el repo local).
3. Antes de subir nada, haz commit de lo pendiente. Después:
   ```
   git remote add origin https://github.com/<usuario>/sobre-el-papel-dataset.git
   git push -u origin main
   ```
4. En Settings → Actions → General → *Workflow permissions*, comprueba que el workflow puede escribir en el repo ("Read and write"); lo necesita para commitear los JSON diarios.

## 2. Supabase

1. Crea la cuenta en https://supabase.com y un proyecto nuevo:
   - Nombre: `sobre-el-papel-dataset`.
   - Región: **Central EU (Frankfurt)** o **West EU (Ireland)**.
   - Contraseña de la base de datos: guárdala en tu gestor de contraseñas. La carga no la usa.
2. Aplica las migraciones en orden. En el panel: **SQL Editor** → nueva consulta → pega el contenido completo del archivo → *Run*.
   1. `supabase/migrations/0001_esquema.sql`
   2. `supabase/migrations/0002_cargar_dia.sql`
   3. `supabase/migrations/0003_estructura.sql` (estructura del Estado)
   4. `supabase/migrations/0004_cargar_estructura_where.sql` (corrige la función de carga de 0003; después: `python ingesta/cargar_supabase.py --estructura`)
   5. `supabase/migrations/0005_mandatos.sql` (capa 2: quién ocupa cada cargo; después: `python ingesta/cargar_supabase.py --mandatos`)
   6. `supabase/migrations/0006_tiempo_carga.sql` (120 s por sentencia para service_role: los días con muchas votaciones tardan más)
3. Comprueba en **Table Editor** que hay 18 tablas (9 con 0001-0002 y 9 más con 0003), todas con el candado de RLS activado.
4. En **Project Settings → API** (o *Data API* / *API Keys*), copia:
   - la **Project URL**;
   - la clave **secreta**: `service_role` (pestaña *Legacy*) o una `sb_secret_…`.
5. En la raíz del repo, copia `.env.example` como `.env` y rellena los dos valores. `.env` está en `.gitignore`.
   ```
   copy .env.example .env
   ```
6. Primera carga (cuando la autorices):
   ```
   python ingesta/cargar_supabase.py
   ```

## 3. Secrets del repo para el workflow

En GitHub → Settings → Secrets and variables → Actions → *New repository secret*:

| Nombre | Valor |
|---|---|
| `SUPABASE_URL` | la Project URL |
| `SUPABASE_SERVICE_ROLE_KEY` | la clave secreta |

También puedes hacerlo con GitHub CLI. Cada comando pide el valor sin mostrarlo:
```
gh secret set SUPABASE_URL
gh secret set SUPABASE_SERVICE_ROLE_KEY
```
Después, lanza el workflow a mano una vez (Actions → *Radar político diario* → *Run workflow*) para comprobar que carga.

## 4. Vercel (cuando la web exista en `web/`)

1. Crea la cuenta en https://vercel.com entrando con GitHub.
2. *Add New → Project* → importa `sobre-el-papel-dataset` → **Root Directory: `web`**.
3. Variables de entorno: solo las **públicas**.
   - `NEXT_PUBLIC_SUPABASE_URL`: la Project URL.
   - `NEXT_PUBLIC_SUPABASE_ANON_KEY`: la clave `anon` o `sb_publishable_…`.

   **Nunca** la clave secreta.
4. El primer despliegue se hace solo cuando lo apruebes.
