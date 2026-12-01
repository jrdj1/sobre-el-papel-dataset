import Link from "next/link";
import { notFound } from "next/navigation";
import { Suspense } from "react";
import { disposicionesDeFecha, fechaBoeVecina, type Disposicion } from "@/lib/datos";
import { esFechaIso, fechaLarga } from "@/lib/formato";

async function Sumario({ params }: { params: PageProps<"/boe/[fecha]">["params"] }) {
  const { fecha } = await params;
  if (!esFechaIso(fecha)) notFound();
  const [disposiciones, anterior, siguiente] = await Promise.all([
    disposicionesDeFecha(fecha),
    fechaBoeVecina(fecha, "anterior"),
    fechaBoeVecina(fecha, "siguiente"),
  ]);

  const secciones = new Map<string, Disposicion[]>();
  for (const d of disposiciones) {
    const s = d.seccion_nombre || d.seccion || "Sin sección";
    secciones.set(s, [...(secciones.get(s) ?? []), d]);
  }

  return (
    <>
      <h1>BOE del {fechaLarga(fecha)}</h1>
      <p className="sub">
        {disposiciones.length
          ? `${disposiciones.length} disposiciones, por sección.`
          : "No hay disposiciones cargadas para este día (los domingos no se publica el BOE)."}{" "}
        <a href={`https://www.boe.es/boe/dias/${fecha.replaceAll("-", "/")}/`}>Sumario original en boe.es</a>
      </p>

      {[...secciones].map(([s, lista]) => (
        <section key={s}>
          <h2>{s} ({lista.length})</h2>
          <ul className="lista">
            {lista.map((d) => (
              <li key={d.id_boe}>
                {d.url ? <a href={d.url}>{d.titulo}</a> : d.titulo}
                <div className="meta">
                  {d.id_boe}
                  {d.departamento && <> · {d.departamento}</>}
                  {d.url_pdf && <> · <a href={d.url_pdf}>PDF</a></>}
                </div>
              </li>
            ))}
          </ul>
        </section>
      ))}

      <div className="paginacion">
        {anterior ? <Link href={`/boe/${anterior}`}>← {anterior}</Link> : <span />}
        {siguiente ? <Link href={`/boe/${siguiente}`}>{siguiente} →</Link> : <span />}
      </div>
    </>
  );
}

export default function PaginaBoe(props: PageProps<"/boe/[fecha]">) {
  return (
    <Suspense fallback={<p>Cargando…</p>}>
      <Sumario params={props.params} />
    </Suspense>
  );
}
