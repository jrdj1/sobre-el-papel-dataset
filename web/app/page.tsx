import Link from "next/link";
import { cacheLife } from "next/cache";
import { disposicionesDeFecha, ultimaFechaBoe, ultimaFechaVotaciones, votacionesDeFecha } from "@/lib/datos";
import { ListaVotaciones, fechaLarga } from "@/lib/formato";

export default async function Inicio() {
  "use cache";
  cacheLife("hours");
  const [fechaVot, fechaBoe] = await Promise.all([ultimaFechaVotaciones(), ultimaFechaBoe()]);
  const [votaciones, disposiciones] = await Promise.all([
    fechaVot ? votacionesDeFecha(fechaVot) : [],
    fechaBoe ? disposicionesDeFecha(fechaBoe) : [],
  ]);
  const porSeccion = new Map<string, number>();
  for (const d of disposiciones) {
    const s = d.seccion_nombre || d.seccion || "Sin sección";
    porSeccion.set(s, (porSeccion.get(s) ?? 0) + 1);
  }

  return (
    <>
      <h1>Lo último publicado</h1>
      <p className="sub">
        Votaciones del Pleno del Congreso y sumario del BOE, recogidos cada día de las fuentes oficiales.
      </p>

      <h2>BOE {fechaBoe ? `del ${fechaLarga(fechaBoe)}` : ""}</h2>
      {fechaBoe ? (
        <>
          <p>
            {disposiciones.length} disposiciones.{" "}
            <Link href={`/boe/${fechaBoe}`}>Ver el sumario completo</Link>
          </p>
          <ul>
            {[...porSeccion].map(([s, n]) => (
              <li key={s}>
                {s}: {n}
              </li>
            ))}
          </ul>
        </>
      ) : (
        <p>Todavía no hay disposiciones cargadas.</p>
      )}

      <h2>Últimas votaciones en el Pleno {fechaVot ? `(${fechaLarga(fechaVot)})` : ""}</h2>
      {votaciones.length ? (
        <>
          <ListaVotaciones votaciones={votaciones} />
          <p>
            <Link href="/votaciones">Todas las votaciones</Link>
          </p>
        </>
      ) : (
        <p>Todavía no hay votaciones cargadas.</p>
      )}
    </>
  );
}
