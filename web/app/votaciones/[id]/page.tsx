import Link from "next/link";
import { notFound } from "next/navigation";
import { Suspense } from "react";
import { votacion, votosDiputados, votosPorGrupo } from "@/lib/datos";
import { METODO, SENTIDO, fechaLarga } from "@/lib/formato";

async function Detalle({ params }: { params: PageProps<"/votaciones/[id]">["params"] }) {
  const { id } = await params;
  const v = await votacion(decodeURIComponent(id));
  if (!v) notFound();
  const [grupos, votos] = v.desglose_disponible
    ? await Promise.all([votosPorGrupo(v.id), votosDiputados(v.id)])
    : [[], []];

  return (
    <>
      <p className="sub">
        <Link href="/votaciones">Votaciones</Link> · {fechaLarga(v.fecha)} · Sesión {v.sesion}, votación {v.numero}
      </p>
      <h1>{v.titulo || "(sin título en la fuente)"}</h1>
      {v.punto && <p className="meta">{v.punto}</p>}
      <p>
        {v.resultado && (
          <span className={`etiqueta ${v.resultado}`}>{v.resultado === "aprobada" ? "Aprobada" : "Rechazada"}</span>
        )}
        <span className="etiqueta">{METODO[v.metodo]}</span>
        {v.mayoria === "absoluta" && <span className="etiqueta">Requiere mayoría absoluta (176)</span>}
        {v.asentimiento && <span className="etiqueta">Por asentimiento</span>}
        {v.expediente && <span className="etiqueta">Expte. {v.expediente}</span>}
      </p>

      <div className="totales">
        <div className="total"><b className="s-si">{v.a_favor ?? "–"}</b><span>A favor</span></div>
        <div className="total"><b className="s-no">{v.en_contra ?? "–"}</b><span>En contra</span></div>
        <div className="total"><b className="s-abstencion">{v.abstenciones ?? "–"}</b><span>Abstenciones</span></div>
        <div className="total"><b className="s-no_vota">{v.no_votan ?? "–"}</b><span>No votan</span></div>
        <div className="total"><b>{v.presentes ?? "–"}</b><span>Presentes</span></div>
      </div>

      {!v.desglose_disponible && (
        <div className="aviso">
          El Congreso no publica el voto de cada diputado para esta votación
          {v.metodo === "llamamiento" ? " (votación pública por llamamiento: el detalle está en el Diario de Sesiones)" : ""}.
          Solo se muestran los totales; el desglose figura como no disponible.
        </div>
      )}

      {grupos.length > 0 && (
        <>
          <h2>Voto por grupo</h2>
          <div className="tabla-envoltorio">
            <table>
              <thead>
                <tr><th>Grupo</th><th className="n">Sí</th><th className="n">No</th><th className="n">Abst.</th><th className="n">No vota</th></tr>
              </thead>
              <tbody>
                {grupos.map((g) => (
                  <tr key={g.grupo_id}>
                    <td>{g.siglas}</td>
                    <td className="n s-si">{g.si}</td>
                    <td className="n s-no">{g.no}</td>
                    <td className="n s-abstencion">{g.abstencion}</td>
                    <td className="n s-no_vota">{g.no_vota}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </>
      )}

      {votos.length > 0 && (
        <>
          <h2>Voto de cada diputado ({votos.length})</h2>
          <div className="tabla-envoltorio">
            <table>
              <thead>
                <tr><th>Diputado</th><th>Grupo</th><th>Voto</th></tr>
              </thead>
              <tbody>
                {votos.map((x) => (
                  <tr key={x.diputado_id}>
                    <td>{x.diputado?.nombre ?? x.diputado_id}</td>
                    <td>{x.grupo_id?.replace(/^[^-]+-/, "") ?? "–"}</td>
                    <td className={`s-${x.sentido}`}>{SENTIDO[x.sentido]}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </>
      )}

      <h2>Fuentes</h2>
      <ul className="fuentes">
        {v.url && <li><a href={v.url}>{v.url}</a></li>}
        {v.url_detalle && <li><a href={v.url_detalle}>{v.url_detalle}</a></li>}
        {v.url_grafico && <li><a href={v.url_grafico}>{v.url_grafico}</a></li>}
      </ul>
    </>
  );
}

export default function PaginaVotacion(props: PageProps<"/votaciones/[id]">) {
  return (
    <Suspense fallback={<p>Cargando…</p>}>
      <Detalle params={props.params} />
    </Suspense>
  );
}
