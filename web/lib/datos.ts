// Lectura de Supabase vía su API REST (PostgREST) con la clave pública (anon /
// publishable). El RLS solo permite SELECT, así que esta clave no puede escribir.
// Cada función se cachea unas horas: las páginas se regeneran solas (ISR).
import { cacheLife } from "next/cache";

export type Votacion = {
  id: string;
  legislatura: string | null;
  fecha: string;
  sesion: number | null;
  numero: number | null;
  punto: string | null;
  titulo: string | null;
  subgrupo: string | null;
  expediente: string | null;
  metodo: "electronica" | "llamamiento" | "sin-json";
  desglose_disponible: boolean;
  mayoria: "simple" | "absoluta" | null;
  asentimiento: boolean;
  resultado: "aprobada" | "rechazada" | null;
  presentes: number | null;
  a_favor: number | null;
  en_contra: number | null;
  abstenciones: number | null;
  no_votan: number | null;
  url: string | null;
  url_detalle: string | null;
  url_grafico: string | null;
};

export type VotoGrupo = {
  grupo_id: string;
  siglas: string;
  si: number;
  no: number;
  abstencion: number;
  no_vota: number;
};

export type Voto = {
  diputado_id: string;
  sentido: "si" | "no" | "abstencion" | "no_vota";
  grupo_id: string | null;
  asiento: string | null;
  diputado: { nombre: string } | null;
};

export type Disposicion = {
  id_boe: string;
  fecha: string;
  seccion: string | null;
  seccion_nombre: string | null;
  departamento: string | null;
  epigrafe: string | null;
  titulo: string | null;
  url: string | null;
  url_pdf: string | null;
};

const POR_PAGINA = 50;

async function consultar<T>(ruta: string, contar = false): Promise<{ filas: T[]; total: number | null }> {
  const url = process.env.NEXT_PUBLIC_SUPABASE_URL;
  const clave = process.env.NEXT_PUBLIC_SUPABASE_ANON_KEY;
  if (!url || !clave) {
    throw new Error("Faltan NEXT_PUBLIC_SUPABASE_URL o NEXT_PUBLIC_SUPABASE_ANON_KEY");
  }
  const cabeceras: Record<string, string> = { apikey: clave };
  // Las claves antiguas (JWT) también van en Authorization; las sb_publishable_ no.
  if (!clave.startsWith("sb_")) cabeceras.Authorization = `Bearer ${clave}`;
  if (contar) cabeceras.Prefer = "count=exact";
  const r = await fetch(`${url}/rest/v1/${ruta}`, { headers: cabeceras });
  if (!r.ok) throw new Error(`Supabase ${r.status} en ${ruta.split("?")[0]}`);
  const rango = r.headers.get("content-range"); // "0-49/4123"
  const total = rango?.includes("/") ? Number(rango.split("/")[1]) || null : null;
  return { filas: (await r.json()) as T[], total };
}

export async function ultimaFechaVotaciones(): Promise<string | null> {
  "use cache";
  cacheLife("hours");
  const { filas } = await consultar<{ fecha: string }>("votacion?select=fecha&order=fecha.desc&limit=1");
  return filas[0]?.fecha ?? null;
}

export async function ultimaFechaBoe(): Promise<string | null> {
  "use cache";
  cacheLife("hours");
  const { filas } = await consultar<{ fecha: string }>("disposicion_boe?select=fecha&order=fecha.desc&limit=1");
  return filas[0]?.fecha ?? null;
}

export async function votacionesDeFecha(fecha: string): Promise<Votacion[]> {
  "use cache";
  cacheLife("hours");
  const { filas } = await consultar<Votacion>(
    `votacion?fecha=eq.${encodeURIComponent(fecha)}&order=sesion.asc,numero.asc`,
  );
  return filas;
}

export async function paginaVotaciones(pagina: number): Promise<{ filas: Votacion[]; paginas: number }> {
  "use cache";
  cacheLife("hours");
  const desde = (pagina - 1) * POR_PAGINA;
  const { filas, total } = await consultar<Votacion>(
    `votacion?order=fecha.desc,sesion.desc,numero.desc&offset=${desde}&limit=${POR_PAGINA}`,
    true,
  );
  return { filas, paginas: Math.max(1, Math.ceil((total ?? filas.length) / POR_PAGINA)) };
}

export async function votacion(id: string): Promise<Votacion | null> {
  "use cache";
  cacheLife("hours");
  const { filas } = await consultar<Votacion>(`votacion?id=eq.${encodeURIComponent(id)}`);
  return filas[0] ?? null;
}

export async function votosPorGrupo(id: string): Promise<VotoGrupo[]> {
  "use cache";
  cacheLife("hours");
  const { filas } = await consultar<VotoGrupo>(
    `votacion_por_grupo?votacion_id=eq.${encodeURIComponent(id)}&order=siglas.asc`,
  );
  return filas;
}

export async function votosDiputados(id: string): Promise<Voto[]> {
  "use cache";
  cacheLife("hours");
  const { filas } = await consultar<Voto>(
    `voto?votacion_id=eq.${encodeURIComponent(id)}&select=diputado_id,sentido,grupo_id,asiento,diputado(nombre)&order=diputado_id.asc`,
  );
  return filas;
}

export async function disposicionesDeFecha(fecha: string): Promise<Disposicion[]> {
  "use cache";
  cacheLife("hours");
  const { filas } = await consultar<Disposicion>(
    `disposicion_boe?fecha=eq.${encodeURIComponent(fecha)}&order=seccion.asc,id_boe.asc`,
  );
  return filas;
}

/** Día anterior (o siguiente) con BOE cargado, para navegar entre sumarios. */
export async function fechaBoeVecina(fecha: string, sentido: "anterior" | "siguiente"): Promise<string | null> {
  "use cache";
  cacheLife("hours");
  const [op, orden] = sentido === "anterior" ? ["lt", "desc"] : ["gt", "asc"];
  const { filas } = await consultar<{ fecha: string }>(
    `disposicion_boe?select=fecha&fecha=${op}.${encodeURIComponent(fecha)}&order=fecha.${orden}&limit=1`,
  );
  return filas[0]?.fecha ?? null;
}

// --------------------------------------------------------------------------
// Estructura del Estado (migración 0003). Son pocas filas: se lee todo de una vez.
// --------------------------------------------------------------------------

type Fundamento = { norma_id: string; articulo: string; apartado: string | null; cita: string };

export type Institucion = Fundamento & {
  id: string;
  nombre: string;
  tipo: string;
  poder: "legislativo" | "ejecutivo" | "judicial" | null;
  ambito: string;
  padre_id: string | null;
  orden: number | null;
  capa: number;
};
export type Funcion = Fundamento & { id: string; institucion_id: string; etiqueta: string };
export type Relacion = Fundamento & { id: string; origen_id: string; destino_id: string; tipo: string; etiqueta: string };
export type Cargo = Fundamento & { id: string; institucion_id: string; nombre: string; plazas: number | null };
export type Precepto = { norma_id: string; articulo: string; titulo: string | null; texto: string; url: string };
export type Norma = { id: string; titulo: string; rango: string | null; url: string };

export type Mandato = {
  id: string;
  persona_id: string;
  cargo_id: string;
  denominacion: string | null;
  desde: string | null;
  hasta: string | null;
  en_funciones: boolean;
  propuesto_por: string | null;
  fuente_nombramiento: string | null;
  fuente_cese: string | null;
  persona: { nombre: string } | null;
};

export type Estructura = {
  mandatos: Mandato[];
  instituciones: Institucion[];
  funciones: Funcion[];
  relaciones: Relacion[];
  cargos: Cargo[];
  preceptos: Precepto[];
  normas: Norma[];
};

export async function estructura(): Promise<Estructura> {
  "use cache";
  cacheLife("hours");
  const [instituciones, funciones, relaciones, cargos, preceptos, normas] = await Promise.all([
    consultar<Institucion>("institucion?order=capa.asc,orden.asc"),
    consultar<Funcion>("funcion?order=id.asc"),
    consultar<Relacion>("relacion?order=id.asc"),
    consultar<Cargo>("cargo?order=id.asc"),
    consultar<Precepto>("precepto?select=norma_id,articulo,titulo,texto,url"),
    consultar<Norma>("norma?select=id,titulo,rango,url"),
  ]);
  // La capa 2 necesita la migración 0005; sin ella, el mapa funciona sin titulares.
  const mandatos = await consultar<Mandato>("mandato?select=*,persona(nombre)&order=desde.asc")
    .then((r) => r.filas)
    .catch(() => [] as Mandato[]);
  return {
    mandatos,
    instituciones: instituciones.filas,
    funciones: funciones.filas,
    relaciones: relaciones.filas,
    cargos: cargos.filas,
    preceptos: preceptos.filas,
    normas: normas.filas,
  };
}
