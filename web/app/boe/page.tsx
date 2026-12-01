import { redirect } from "next/navigation";
import { connection } from "next/server";
import { Suspense } from "react";
import { ultimaFechaBoe } from "@/lib/datos";

// /boe lleva al último sumario cargado. La redirección se decide en cada petición
// (la fecha se lee de la caché), no al compilar.
async function IrAlUltimo() {
  await connection();
  const fecha = await ultimaFechaBoe();
  if (fecha) redirect(`/boe/${fecha}`);
  return <p>Todavía no hay disposiciones del BOE cargadas.</p>;
}

export default function Boe() {
  return (
    <Suspense fallback={<p>Cargando…</p>}>
      <IrAlUltimo />
    </Suspense>
  );
}
