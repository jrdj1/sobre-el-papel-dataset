import type { Metadata } from "next";
import Link from "next/link";
import { Suspense } from "react";
import { paginaVotaciones } from "@/lib/datos";
import { ListaVotaciones } from "@/lib/formato";

export const metadata: Metadata = { title: "Votaciones del Pleno" };

async function Listado({ searchParams }: { searchParams: PageProps<"/votaciones">["searchParams"] }) {
  const sp = await searchParams;
  const pedida = Number(Array.isArray(sp.pagina) ? sp.pagina[0] : sp.pagina) || 1;
  const pagina = Math.max(1, Math.floor(pedida));
  const { filas, paginas } = await paginaVotaciones(pagina);
  return (
    <>
      <ListaVotaciones votaciones={filas} conFecha />
      <div className="paginacion">
        {pagina > 1 ? <Link href={`/votaciones?pagina=${pagina - 1}`}>← Más recientes</Link> : <span />}
        <span className="meta">
          Página {pagina} de {paginas}
        </span>
        {pagina < paginas ? <Link href={`/votaciones?pagina=${pagina + 1}`}>Más antiguas →</Link> : <span />}
      </div>
    </>
  );
}

export default function Votaciones(props: PageProps<"/votaciones">) {
  return (
    <>
      <h1>Votaciones del Pleno del Congreso</h1>
      <p className="sub">De la más reciente a la más antigua. Cada votación enlaza a su fuente en el Congreso.</p>
      <Suspense fallback={<p>Cargando…</p>}>
        <Listado searchParams={props.searchParams} />
      </Suspense>
    </>
  );
}
