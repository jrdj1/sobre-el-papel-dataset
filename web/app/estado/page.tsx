import type { Metadata } from "next";
import { cacheLife } from "next/cache";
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
    </>
  );
}
