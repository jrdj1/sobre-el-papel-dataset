# Web de Sobre el Papel · Dataset

Next.js (App Router, Cache Components) que lee Supabase con la clave pública (`anon` / `sb_publishable_…`). El RLS solo permite lectura.

```
cp .env.example .env.local   # rellenar URL y clave pública
npm install
npm run dev                  # http://localhost:3000
```

Páginas: `/` (lo último), `/votaciones`, `/votaciones/[id]`, `/estado` (contrapesos y árbol de instituciones), `/boe/[fecha]` y `/metodologia`. Los datos se cachean una hora (`cacheLife("hours")`).
