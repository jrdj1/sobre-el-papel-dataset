"use client";

import { useMemo, useState } from "react";
import { stratify, tree, type HierarchyPointNode } from "d3-hierarchy";
import type { Estructura, Institucion, Relacion } from "@/lib/datos";
import { fechaCorta } from "@/lib/formato";

// --------------------------------------------------------------------------
// Vocabulario
// --------------------------------------------------------------------------

/** Familias de relaciones, para colorear y filtrar. */
const CATEGORIAS = [
  { id: "eleccion", nombre: "Elige o nombra", tipos: ["elige", "designa", "nombra", "propone", "inviste"] },
  { id: "control", nombre: "Controla", tipos: ["censura", "controla", "fiscaliza", "supervisa", "juzga", "recurre", "revisa", "solicita_confianza"] },
  { id: "disolucion", nombre: "Disuelve o convoca", tipos: ["disuelve", "convoca"] },
  { id: "aprobacion", nombre: "Aprueba o autoriza", tipos: ["sanciona", "aprueba", "autoriza", "delega", "refrenda"] },
  { id: "direccion", nombre: "Dirige o asesora", tipos: ["dirige", "gobierna", "asesora", "informa"] },
] as const;
type Categoria = (typeof CATEGORIAS)[number]["id"];
const CATEGORIA_DE: Record<string, Categoria> = Object.fromEntries(
  CATEGORIAS.flatMap((c) => c.tipos.map((t) => [t, c.id])),
);

const TIPO_RELACION: Record<string, string> = {
  elige: "elige", designa: "designa", nombra: "nombra", propone: "propone", inviste: "inviste",
  censura: "censura", solicita_confianza: "pide la confianza de", controla: "controla", disuelve: "disuelve",
  convoca: "convoca", sanciona: "sanciona", refrenda: "refrenda", aprueba: "aprueba", autoriza: "autoriza",
  delega: "delega en", revisa: "revisa", recurre: "recurre ante", juzga: "juzga", fiscaliza: "fiscaliza",
  supervisa: "supervisa", asesora: "asesora", dirige: "dirige", gobierna: "gobierna", informa: "informa",
};

const PODER: Record<string, string> = { legislativo: "Poder legislativo", ejecutivo: "Poder ejecutivo", judicial: "Poder judicial" };

const CORTO: Record<string, string> = {
  pueblo: "Pueblo español",
  corona: "Rey",
  "cortes-generales": "Cortes Generales",
  congreso: "Congreso",
  senado: "Senado",
  "defensor-pueblo": "Defensor del Pueblo",
  "tribunal-cuentas": "Tribunal de Cuentas",
  gobierno: "Gobierno",
  "administracion-estado": "Administración",
  "consejo-estado": "Consejo de Estado",
  "fuerzas-armadas": "Fuerzas Armadas",
  "fuerzas-seguridad": "Fuerzas de Seguridad",
  cgpj: "CGPJ",
  "tribunal-supremo": "Tribunal Supremo",
  "juzgados-tribunales": "Juzgados y Tribunales",
  "ministerio-fiscal": "Ministerio Fiscal",
  "tribunal-constitucional": "Tribunal Constitucional",
  "comunidades-autonomas": "Comunidades Autónomas",
  municipios: "Municipios",
  provincias: "Provincias",
};
const corto = (i: Institucion | undefined) => (i ? CORTO[i.id] ?? i.nombre : "");

/** Posición de cada institución en el diagrama de contrapesos (viewBox 1000×720). */
const POSICION: Record<string, [number, number]> = {
  pueblo: [500, 46],
  municipios: [250, 46],
  corona: [500, 160],
  "cortes-generales": [180, 250],
  congreso: [95, 370],
  senado: [265, 370],
  "defensor-pueblo": [95, 520],
  "tribunal-cuentas": [265, 520],
  gobierno: [500, 300],
  "consejo-estado": [395, 420],
  "administracion-estado": [500, 520],
  "fuerzas-armadas": [620, 420],
  cgpj: [820, 260],
  "ministerio-fiscal": [915, 380],
  "tribunal-supremo": [730, 380],
  "juzgados-tribunales": [820, 520],
  "tribunal-constitucional": [500, 650],
  "comunidades-autonomas": [180, 650],
};

type Seleccion = { tipo: "institucion"; id: string } | { tipo: "relacion"; id: string } | null;

// --------------------------------------------------------------------------
// Componente principal
// --------------------------------------------------------------------------

export default function MapaEstado({ datos }: { datos: Estructura }) {
  const [vista, setVista] = useState<"red" | "arbol">("red");
  const [seleccion, setSeleccion] = useState<Seleccion>(null);
  const [activas, setActivas] = useState<Set<Categoria>>(new Set(CATEGORIAS.map((c) => c.id)));

  const porId = useMemo(() => new Map(datos.instituciones.map((i) => [i.id, i])), [datos]);
  const preceptos = useMemo(
    () => new Map(datos.preceptos.map((p) => [`${p.norma_id}|${p.articulo}`, p])),
    [datos],
  );

  const alternar = (c: Categoria) =>
    setActivas((prev) => {
      const s = new Set(prev);
      if (s.has(c)) s.delete(c);
      else s.add(c);
      return s.size ? s : new Set(CATEGORIAS.map((x) => x.id));
    });

  return (
    <div className="mapa">
      <div className="mapa-controles" role="tablist" aria-label="Vista">
        <button role="tab" aria-selected={vista === "red"} className={vista === "red" ? "activo" : ""} onClick={() => setVista("red")}>
          Contrapesos
        </button>
        <button role="tab" aria-selected={vista === "arbol"} className={vista === "arbol" ? "activo" : ""} onClick={() => setVista("arbol")}>
          Árbol de instituciones
        </button>
      </div>

      {vista === "red" && (
        <div className="leyenda" aria-label="Filtrar relaciones">
          {CATEGORIAS.map((c) => {
            const n = datos.relaciones.filter((r) => CATEGORIA_DE[r.tipo] === c.id).length;
            return (
              <button key={c.id} className={`chip cat-${c.id} ${activas.has(c.id) ? "on" : ""}`} aria-pressed={activas.has(c.id)} onClick={() => alternar(c.id)}>
                <span className="punto" /> {c.nombre} <span className="n">{n}</span>
              </button>
            );
          })}
        </div>
      )}

      <div className="mapa-cuerpo">
        <div className="mapa-lienzo">
          {vista === "red" ? (
            <Red datos={datos} porId={porId} activas={activas} seleccion={seleccion} onSeleccion={setSeleccion} />
          ) : (
            <Arbol datos={datos} seleccion={seleccion} onSeleccion={setSeleccion} />
          )}
        </div>
        <aside className="mapa-panel" aria-live="polite">
          <Panel datos={datos} porId={porId} preceptos={preceptos} seleccion={seleccion} onSeleccion={setSeleccion} />
        </aside>
      </div>
    </div>
  );
}

// --------------------------------------------------------------------------
// Red de contrapesos
// --------------------------------------------------------------------------

const R = 11; // radio de los nodos

function Red({
  datos, porId, activas, seleccion, onSeleccion,
}: {
  datos: Estructura;
  porId: Map<string, Institucion>;
  activas: Set<Categoria>;
  seleccion: Seleccion;
  onSeleccion: (s: Seleccion) => void;
}) {
  // Solo las instituciones que participan en alguna relación.
  const conRelacion = useMemo(() => {
    const s = new Set<string>();
    datos.relaciones.forEach((r) => { s.add(r.origen_id); s.add(r.destino_id); });
    return s;
  }, [datos]);

  // Posición: la fija si existe; si no (capas futuras), una fila al pie.
  const pos = useMemo(() => {
    const m = new Map<string, [number, number]>();
    let extra = 0;
    for (const id of conRelacion) {
      m.set(id, POSICION[id] ?? [80 + (extra++ % 9) * 105, 700]);
    }
    return m;
  }, [conRelacion]);

  // Curvas: las relaciones entre el mismo par se separan.
  const curvas = useMemo(() => {
    const vistos = new Map<string, number>();
    return datos.relaciones.map((r) => {
      const clave = `${r.origen_id}>${r.destino_id}`;
      const k = vistos.get(clave) ?? 0;
      vistos.set(clave, k + 1);
      const [x1, y1] = pos.get(r.origen_id)!;
      const [x2, y2] = pos.get(r.destino_id)!;
      const dx = x2 - x1, dy = y2 - y1;
      const len = Math.hypot(dx, dy) || 1;
      const curva = 26 + k * 24;
      const cx = (x1 + x2) / 2 - (dy / len) * curva;
      const cy = (y1 + y2) / 2 + (dx / len) * curva;
      // Recorta los extremos para que la flecha no se meta en el círculo.
      const recorta = (x: number, y: number, d: number): [number, number] => {
        const l = Math.hypot(cx - x, cy - y) || 1;
        return [x + ((cx - x) / l) * d, y + ((cy - y) / l) * d];
      };
      const [ax, ay] = recorta(x1, y1, R + 2);
      const [bx, by] = recorta(x2, y2, R + 7);
      return { r, d: `M${ax},${ay} Q${cx},${cy} ${bx},${by}` };
    });
  }, [datos, pos]);

  const idSel = seleccion?.tipo === "institucion" ? seleccion.id : null;
  const relSel = seleccion?.tipo === "relacion" ? seleccion.id : null;
  const toca = (r: Relacion) => (idSel ? r.origen_id === idSel || r.destino_id === idSel : relSel ? r.id === relSel : true);

  return (
    <svg viewBox="0 0 1000 720" className="red" role="img" aria-label="Diagrama de contrapesos entre las instituciones del Estado">
      <defs>
        {CATEGORIAS.map((c) => (
          <marker key={c.id} id={`flecha-${c.id}`} viewBox="0 0 10 10" refX="8" refY="5" markerWidth="7" markerHeight="7" orient="auto-start-reverse">
            <path d="M0,0 L10,5 L0,10 z" className={`relleno-${c.id}`} />
          </marker>
        ))}
      </defs>

      {/* Bandas de los tres poderes */}
      <g className="bandas" aria-hidden="true">
        <rect x="10" y="200" width="335" height="380" rx="14" className="banda legislativo" />
        <rect x="352" y="230" width="296" height="350" rx="14" className="banda ejecutivo" />
        <rect x="655" y="200" width="335" height="380" rx="14" className="banda judicial" />
        <text x="22" y="222">Legislativo</text>
        <text x="364" y="252">Ejecutivo</text>
        <text x="667" y="222">Judicial</text>
      </g>

      <g className="aristas" onClick={(e) => e.stopPropagation()}>
        {curvas.map(({ r, d }) => {
          const cat = CATEGORIA_DE[r.tipo];
          if (!activas.has(cat)) return null;
          const resaltada = toca(r);
          return (
            <g key={r.id} className={`arista cat-${cat} ${resaltada ? "" : "atenuada"} ${relSel === r.id ? "elegida" : ""}`}>
              <path d={d} className="trazo" markerEnd={`url(#flecha-${cat})`} />
              <path
                d={d}
                className="zona"
                tabIndex={0}
                role="button"
                aria-label={`${corto(porId.get(r.origen_id))} ${TIPO_RELACION[r.tipo]} ${corto(porId.get(r.destino_id))}: ${r.etiqueta}`}
                onClick={() => onSeleccion({ tipo: "relacion", id: r.id })}
                onKeyDown={(e) => e.key === "Enter" && onSeleccion({ tipo: "relacion", id: r.id })}
              >
                <title>{`${corto(porId.get(r.origen_id))} → ${corto(porId.get(r.destino_id))}: ${r.etiqueta} (art. ${r.articulo})`}</title>
              </path>
            </g>
          );
        })}
      </g>

      <g className="nodos">
        {[...pos].map(([id, [x, y]]) => {
          const i = porId.get(id)!;
          const atenuado = (idSel && idSel !== id && !datos.relaciones.some((r) => toca(r) && (r.origen_id === id || r.destino_id === id)))
            || (relSel && !datos.relaciones.some((r) => r.id === relSel && (r.origen_id === id || r.destino_id === id)));
          return (
            <g
              key={id}
              transform={`translate(${x},${y})`}
              className={`nodo poder-${i.poder ?? "otro"} ${idSel === id ? "elegido" : ""} ${atenuado ? "atenuado" : ""}`}
              tabIndex={0}
              role="button"
              aria-label={i.nombre}
              onClick={() => onSeleccion(idSel === id ? null : { tipo: "institucion", id })}
              onKeyDown={(e) => e.key === "Enter" && onSeleccion({ tipo: "institucion", id })}
            >
              <circle r={R} />
              <text y={R + 15} textAnchor="middle">{corto(i)}</text>
            </g>
          );
        })}
      </g>
    </svg>
  );
}

// --------------------------------------------------------------------------
// Árbol
// --------------------------------------------------------------------------

function Arbol({ datos, seleccion, onSeleccion }: { datos: Estructura; seleccion: Seleccion; onSeleccion: (s: Seleccion) => void }) {
  const { nodos, enlaces, alto } = useMemo(() => {
    const raiz = stratify<Institucion>().id((d) => d.id).parentId((d) => d.padre_id)(datos.instituciones);
    raiz.sort((a, b) => (a.data.orden ?? 0) - (b.data.orden ?? 0));
    const hojas = raiz.leaves().length;
    const dispuesto = tree<Institucion>().nodeSize([30, 230])(raiz);
    return { nodos: dispuesto.descendants(), enlaces: dispuesto.links(), alto: hojas * 30 + 40 };
  }, [datos]);
  const desplaz = 20 - Math.min(...nodos.map((n) => n.x));
  const idSel = seleccion?.tipo === "institucion" ? seleccion.id : null;
  const y = (n: HierarchyPointNode<Institucion>) => n.x + desplaz;

  return (
    <svg viewBox={`0 0 980 ${alto}`} className="arbol" role="img" aria-label="Árbol de instituciones del Estado">
      <g className="enlaces">
        {enlaces.map((l) => (
          <path
            key={`${l.source.id}-${l.target.id}`}
            d={`M${l.source.y + 30},${y(l.source)} C${(l.source.y + l.target.y) / 2 + 30},${y(l.source)} ${(l.source.y + l.target.y) / 2 + 30},${y(l.target)} ${l.target.y + 30},${y(l.target)}`}
          />
        ))}
      </g>
      {nodos.map((n) => (
        <g
          key={n.id}
          transform={`translate(${n.y + 30},${y(n)})`}
          className={`nodo poder-${n.data.poder ?? "otro"} ${idSel === n.id ? "elegido" : ""}`}
          tabIndex={0}
          role="button"
          aria-label={n.data.nombre}
          onClick={() => onSeleccion({ tipo: "institucion", id: n.id! })}
          onKeyDown={(e) => e.key === "Enter" && onSeleccion({ tipo: "institucion", id: n.id! })}
        >
          <circle r={7} />
          <text x={12} dy="0.32em">{n.data.nombre}</text>
        </g>
      ))}
    </svg>
  );
}

// --------------------------------------------------------------------------
// Panel de detalle
// --------------------------------------------------------------------------

function Articulo({
  f, preceptos,
}: {
  f: { norma_id: string; articulo: string; apartado: string | null; cita?: string };
  preceptos: Map<string, Estructura["preceptos"][number]>;
}) {
  const p = preceptos.get(`${f.norma_id}|${f.articulo}`);
  const ref = `art. ${f.articulo}${f.apartado ? `.${f.apartado}` : ""}`;
  const norma = f.norma_id === "BOE-A-1978-31229" ? "CE" : "LOREG";
  return p ? <a href={p.url} target="_blank" rel="noreferrer">{ref} {norma}</a> : <span>{ref}</span>;
}

function Titulares({ mandatos }: { mandatos: Estructura["mandatos"] }) {
  if (!mandatos.length) return null;
  return (
    <ul className="titulares">
      {mandatos.map((m) => (
        <li key={m.id}>
          <b>{m.persona?.nombre ?? m.persona_id}</b>
          {m.denominacion && <span className="meta"> · {m.denominacion}</span>}
          <span className="meta">
            {" · "}
            {m.fuente_nombramiento ? <a href={m.fuente_nombramiento} target="_blank" rel="noreferrer">desde {fechaCorta(m.desde ?? "")}</a> : `desde ${m.desde}`}
            {m.en_funciones && m.hasta && (
              <> · {m.fuente_cese ? <a href={m.fuente_cese} target="_blank" rel="noreferrer">en funciones</a> : "en funciones"} desde {fechaCorta(m.hasta)}</>
            )}
          </span>
        </li>
      ))}
    </ul>
  );
}

function ListaRel({
  lista, otro, porId, preceptos, onSeleccion,
}: {
  lista: Relacion[];
  otro: "origen_id" | "destino_id";
  porId: Map<string, Institucion>;
  preceptos: Map<string, Estructura["preceptos"][number]>;
  onSeleccion: (s: Seleccion) => void;
}) {
  return (
    <ul className="rels">
      {lista.map((r) => (
        <li key={r.id}>
          <span className={`punto cat-${CATEGORIA_DE[r.tipo]}`} />
          <button className="enlace" onClick={() => onSeleccion({ tipo: "relacion", id: r.id })}>{r.etiqueta}</button>
          <span className="meta"> · {corto(porId.get(r[otro]))} · <Articulo f={r} preceptos={preceptos} /></span>
        </li>
      ))}
    </ul>
  );
}

function Panel({
  datos, porId, preceptos, seleccion, onSeleccion,
}: {
  datos: Estructura;
  porId: Map<string, Institucion>;
  preceptos: Map<string, Estructura["preceptos"][number]>;
  seleccion: Seleccion;
  onSeleccion: (s: Seleccion) => void;
}) {
  if (!seleccion) {
    return (
      <div className="panel-vacio">
        <h2>Cómo leer el mapa</h2>
        <p>
          Cada punto es una institución y cada flecha, una facultad que la Constitución le da sobre otra: quién elige, nombra,
          controla o puede disolver a quién.
        </p>
        <p>Pulsa una institución para ver sus funciones y sus relaciones, o una flecha para leer el artículo que la establece.</p>
        <p className="meta">
          Las etiquetas son resúmenes breves; el texto que vale es el del artículo, que se muestra siempre junto a ellas.
        </p>
      </div>
    );
  }

  if (seleccion.tipo === "relacion") {
    const r = datos.relaciones.find((x) => x.id === seleccion.id);
    if (!r) return null;
    const p = preceptos.get(`${r.norma_id}|${r.articulo}`);
    return (
      <div>
        <p className={`etiqueta-cat cat-${CATEGORIA_DE[r.tipo]}`}>{CATEGORIAS.find((c) => c.id === CATEGORIA_DE[r.tipo])?.nombre}</p>
        <h2>
          <button className="enlace" onClick={() => onSeleccion({ tipo: "institucion", id: r.origen_id })}>{corto(porId.get(r.origen_id))}</button>
          {" "}{TIPO_RELACION[r.tipo]}{" "}
          <button className="enlace" onClick={() => onSeleccion({ tipo: "institucion", id: r.destino_id })}>{corto(porId.get(r.destino_id))}</button>
        </h2>
        <p>{r.etiqueta}.</p>
        <blockquote>«{r.cita}»<footer><Articulo f={r} preceptos={preceptos} /></footer></blockquote>
        {p && (
          <details>
            <summary>Texto completo del {p.titulo?.toLowerCase()}</summary>
            <p className="texto-articulo">{p.texto}</p>
          </details>
        )}
      </div>
    );
  }

  const i = porId.get(seleccion.id);
  if (!i) return null;
  const funciones = datos.funciones.filter((f) => f.institucion_id === i.id);
  const cargos = datos.cargos.filter((c) => c.institucion_id === i.id);
  const salen = datos.relaciones.filter((r) => r.origen_id === i.id);
  const entran = datos.relaciones.filter((r) => r.destino_id === i.id);
  const hijos = datos.instituciones.filter((x) => x.padre_id === i.id);
  const padre = i.padre_id ? porId.get(i.padre_id) : undefined;

  return (
    <div>
      <p className="meta">
        {i.poder ? PODER[i.poder] : "Institución"}
        {padre && <> · forma parte de <button className="enlace" onClick={() => onSeleccion({ tipo: "institucion", id: padre.id })}>{corto(padre)}</button></>}
      </p>
      <h2>{i.nombre}</h2>
      <blockquote>«{i.cita}»<footer><Articulo f={i} preceptos={preceptos} /></footer></blockquote>

      {funciones.length > 0 && (
        <>
          <h3>Funciones</h3>
          <ul>
            {funciones.map((f) => (
              <li key={f.id}>{f.etiqueta} <span className="meta">· <Articulo f={f} preceptos={preceptos} /></span></li>
            ))}
          </ul>
        </>
      )}

      {cargos.length > 0 && (
        <>
          <h3>Cargos</h3>
          <ul>
            {cargos.map((c) => (
              <li key={c.id}>
                {c.nombre}{c.plazas ? ` (${c.plazas})` : ""} <span className="meta">· <Articulo f={c} preceptos={preceptos} /></span>
                <Titulares mandatos={datos.mandatos.filter((m) => m.cargo_id === c.id && (m.hasta === null || m.en_funciones))} />
              </li>
            ))}
          </ul>
        </>
      )}

      {salen.length > 0 && (<><h3>Qué puede hacer sobre otras instituciones</h3><ListaRel lista={salen} otro="destino_id" porId={porId} preceptos={preceptos} onSeleccion={onSeleccion} /></>)}
      {entran.length > 0 && (<><h3>Qué pueden hacer otras sobre ella</h3><ListaRel lista={entran} otro="origen_id" porId={porId} preceptos={preceptos} onSeleccion={onSeleccion} /></>)}

      {hijos.length > 0 && (
        <>
          <h3>La componen</h3>
          <ul className="rels">
            {hijos.map((h) => (
              <li key={h.id}><button className="enlace" onClick={() => onSeleccion({ tipo: "institucion", id: h.id })}>{h.nombre}</button></li>
            ))}
          </ul>
        </>
      )}
    </div>
  );
}
