import type { Mandato } from "@/lib/datos";
import { fechaCorta } from "@/lib/formato";

// Línea de tiempo de los miembros del Gobierno: una fila por persona y una barra
// por mandato. Se dibuja en el servidor (SVG estático, sin JavaScript).

const CARGOS_GOBIERNO = ["presidente-gobierno", "vicepresidente-gobierno", "ministro"];
const RANGO: Record<string, number> = { "presidente-gobierno": 0, "vicepresidente-gobierno": 1, ministro: 2 };

const ANCHO = 1000;
const ETIQUETA = 250; // columna de nombres
const FILA = 24;
const ARRIBA = 34;

const ms = (iso: string) => Date.parse(`${iso}T00:00:00Z`);

export default function LineaGobierno({ mandatos, hoy }: { mandatos: Mandato[]; hoy: string }) {
  const gob = mandatos.filter((m) => CARGOS_GOBIERNO.includes(m.cargo_id) && m.desde);
  if (!gob.length) return null;

  // Personas ordenadas por su primer nombramiento y, a igualdad, por rango del cargo.
  const personas = new Map<string, { nombre: string; primero: string; rango: number; mandatos: Mandato[] }>();
  for (const m of gob) {
    const p = personas.get(m.persona_id) ?? { nombre: m.persona?.nombre ?? m.persona_id, primero: m.desde!, rango: 9, mandatos: [] };
    p.mandatos.push(m);
    p.primero = p.primero < m.desde! ? p.primero : m.desde!;
    p.rango = Math.min(p.rango, RANGO[m.cargo_id]);
    personas.set(m.persona_id, p);
  }
  const filas = [...personas.values()].sort((a, b) => a.primero.localeCompare(b.primero) || a.rango - b.rango || a.nombre.localeCompare(b.nombre));

  const inicio = ms(gob.reduce((a, m) => (m.desde! < a ? m.desde! : a), gob[0].desde!));
  const fin = ms(hoy);
  const x = (iso: string) => ETIQUETA + ((ms(iso) - inicio) / (fin - inicio || 1)) * (ANCHO - ETIQUETA - 10);
  const alto = ARRIBA + filas.length * FILA + 10;

  // Marcas de año en el eje.
  const anios: string[] = [];
  for (let a = new Date(inicio).getUTCFullYear() + 1; a <= new Date(fin).getUTCFullYear(); a++) anios.push(`${a}-01-01`);

  return (
    <figure className="linea-gobierno">
      <div className="mapa-lienzo">
        <svg viewBox={`0 0 ${ANCHO} ${alto}`} role="img" aria-label="Línea de tiempo de los miembros del Gobierno">
          <defs>
            <pattern id="rayado" width="6" height="6" patternUnits="userSpaceOnUse" patternTransform="rotate(45)">
              <rect width="6" height="6" className="fondo-rayado" />
              <line x1="0" y1="0" x2="0" y2="6" className="raya" />
            </pattern>
          </defs>
          {anios.map((a) => (
            <g key={a} className="eje">
              <line x1={x(a)} x2={x(a)} y1={ARRIBA - 8} y2={alto - 6} />
              <text x={x(a) + 4} y={ARRIBA - 14}>{a.slice(0, 4)}</text>
            </g>
          ))}
          {filas.map((p, i) => {
            const y = ARRIBA + i * FILA;
            return (
              <g key={p.nombre}>
                <text x={ETIQUETA - 10} y={y + FILA / 2} dy="0.32em" textAnchor="end" className="nombre">{p.nombre}</text>
                {p.mandatos.map((m) => {
                  const hasta = m.hasta && !m.en_funciones ? m.hasta : hoy;
                  const corte = m.hasta && m.en_funciones ? m.hasta : null;
                  // Presidencia y vicepresidencia: franja fina arriba; ministerio: barra debajo.
                  const alto = m.cargo_id === "ministro" ? 12 : 5;
                  const dy = m.cargo_id === "ministro" ? 8 : 1;
                  const titulo = `${p.nombre}: ${m.denominacion ?? m.cargo_id}, desde ${fechaCorta(m.desde!)}${
                    m.hasta ? ` hasta ${fechaCorta(m.hasta)}${m.en_funciones ? " (sigue en funciones)" : ""}` : " (en el cargo)"}`;
                  return (
                    <g key={m.id} className={`barra ${m.cargo_id}`}>
                      <title>{titulo}</title>
                      <rect x={x(m.desde!)} y={y + dy} width={Math.max(2, x(corte ?? hasta) - x(m.desde!))} height={alto} rx={2} />
                      {corte && <rect x={x(corte)} y={y + dy} width={Math.max(2, x(hoy) - x(corte))} height={alto} rx={2} fill="url(#rayado)" />}
                    </g>
                  );
                })}
              </g>
            );
          })}
        </svg>
      </div>
      <figcaption className="leyenda-linea">
        <span><i className="muestra presidente-gobierno" /> Presidencia</span>
        <span><i className="muestra vicepresidente-gobierno" /> Vicepresidencia</span>
        <span><i className="muestra ministro" /> Ministerio</span>
        <span><i className="muestra rayado" /> En funciones tras el cese</span>
        <span className="meta">Fechas de publicación en el BOE. Pasa el ratón por una barra para ver el cargo.</span>
      </figcaption>
    </figure>
  );
}
