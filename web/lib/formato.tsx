import Link from "next/link";
import type { Votacion } from "./datos";

/** '2026-09-30' → 'miércoles, 30 de septiembre de 2026' (sin depender de la zona del servidor). */
export function fechaLarga(iso: string): string {
  const [a, m, d] = iso.split("-").map(Number);
  return new Intl.DateTimeFormat("es-ES", {
    weekday: "long", day: "numeric", month: "long", year: "numeric", timeZone: "UTC",
  }).format(new Date(Date.UTC(a, m - 1, d)));
}

export function fechaCorta(iso: string): string {
  const [a, m, d] = iso.split("-");
  return `${d}/${m}/${a}`;
}

export const esFechaIso = (s: string) => /^\d{4}-\d{2}-\d{2}$/.test(s);

export const SENTIDO: Record<string, string> = {
  si: "Sí",
  no: "No",
  abstencion: "Abstención",
  no_vota: "No vota",
};

export const METODO: Record<string, string> = {
  electronica: "Electrónica",
  llamamiento: "Por llamamiento",
  "sin-json": "Sin desglose publicado",
};

export function ListaVotaciones({ votaciones, conFecha = false }: { votaciones: Votacion[]; conFecha?: boolean }) {
  return (
    <ul className="lista">
      {votaciones.map((v) => (
        <li key={v.id}>
          <Link href={`/votaciones/${v.id}`}>{v.titulo || "(sin título en la fuente)"}</Link>
          <div className="meta">
            {v.resultado && <span className={`etiqueta ${v.resultado}`}>{v.resultado === "aprobada" ? "Aprobada" : "Rechazada"}</span>}
            {v.asentimiento && <span className="etiqueta">Por asentimiento</span>}
            {v.metodo !== "electronica" && <span className="etiqueta">{METODO[v.metodo]}</span>}
            {conFecha && <>{fechaCorta(v.fecha)} · </>}
            {v.a_favor ?? "–"} sí · {v.en_contra ?? "–"} no · {v.abstenciones ?? "–"} abst.
            {v.expediente && <> · Expte. {v.expediente}</>}
          </div>
        </li>
      ))}
    </ul>
  );
}
