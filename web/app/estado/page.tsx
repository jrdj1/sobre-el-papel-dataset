import type { Metadata } from "next";
import { cacheLife } from "next/cache";
import LineaGobierno from "@/components/LineaGobierno";
import MapaEstado from "@/components/MapaEstado";
import { estructura } from "@/lib/datos";

export const metadata: Metadata = {
  title: "Cómo se organiza el Estado",
  description: "Instituciones del Estado español, sus funciones y cómo se controlan entre sí, según la Constitución.",
};

export default async function Estado() {
  "use cache";
  cacheLife("hours");
  const datos = await estructura();
  return (
    <>
      <h1>Cómo se organiza el Estado</h1>
      <p className="sub">
        Las instituciones que crea la Constitución, qué hace cada una y cómo se controlan entre sí. Cada elemento enlaza al
        artículo que lo establece. {datos.instituciones.length} instituciones · {datos.relaciones.length} relaciones ·{" "}
        {datos.funciones.length} funciones.
      </p>
      <MapaEstado datos={datos} />

      {datos.mandatos.length > 0 && (
        <section>
          <h2>Quién ha formado el Gobierno</h2>
          <p className="sub">
            Presidente, vicepresidentes y ministros desde la investidura de la XV Legislatura, según los reales decretos de
            nombramiento y cese publicados en el BOE.
          </p>
          <LineaGobierno mandatos={datos.mandatos} hoy={new Date().toISOString().slice(0, 10)} />
        </section>
      )}
    </>
  );
}
