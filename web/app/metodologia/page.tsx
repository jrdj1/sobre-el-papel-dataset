import type { Metadata } from "next";

export const metadata: Metadata = { title: "Metodología" };

export default function Metodologia() {
  return (
    <>
      <h1>Metodología</h1>
      <p className="sub">Cómo se obtienen los datos y qué límites tienen.</p>

      <h2>Principios</h2>
      <ul>
        <li><b>Solo fuentes oficiales.</b> Cada registro guarda la URL de la que sale.</li>
        <li><b>Neutral.</b> El dataset describe qué se votó y qué se publicó. No valora ni aplica ninguna línea editorial.</li>
        <li><b>Fiel al original.</b> No se corrigen ni se reinterpretan los datos. Lo que la fuente no publica se marca como no disponible, nunca se estima.</li>
        <li><b>Sin datos personales.</b> Solo información pública del cargo: nombre, grupo y voto.</li>
        <li><b>Reproducible.</b> Todo puede regenerarse ejecutando los scripts del repositorio contra las fuentes.</li>
      </ul>

      <h2>Fuentes</h2>
      <ul>
        <li>
          <b>BOE:</b> API oficial de datos abiertos (<a href="https://www.boe.es/datosabiertos/">boe.es/datosabiertos</a>),
          un sumario por día. Los domingos no hay publicación.
        </li>
        <li>
          <b>Congreso de los Diputados:</b> página de votaciones de <a href="https://www.congreso.es/es/opendata">Open Data</a>.
          Cada votación electrónica enlaza un JSON con el voto de cada diputado.
        </li>
      </ul>

      <h2>Particularidades de las votaciones</h2>
      <ul>
        <li>
          Las votaciones <b>públicas por llamamiento</b> no tienen JSON: el Congreso solo publica los totales, y el voto de cada
          diputado está en el Diario de Sesiones. Aparecen con el desglose como no disponible.
        </li>
        <li>Las votaciones <b>separadas por puntos</b> se guardan como una votación por punto.</li>
        <li>
          La indicación de <b>mayoría absoluta</b> (176 votos, p. ej. en leyes orgánicas) se deduce del texto de la votación y es
          orientativa.
        </li>
        <li>
          Los diputados se identifican por legislatura y nombre (<code>XV-Apellidos, Nombre</code>), porque los JSON del Congreso
          no traen un identificador propio.
        </li>
      </ul>

      <h2>Actualización</h2>
      <p>
        Un proceso automático descarga cada mañana (de lunes a sábado) el BOE y las votaciones del día anterior y del actual, guarda
        los JSON en el repositorio y los carga en la base de datos. Esta web se regenera cada pocas horas.
      </p>

      <h2>Licencia y código</h2>
      <p>
        Datos bajo <a href="https://creativecommons.org/licenses/by/4.0/deed.es">CC BY 4.0</a>; código bajo licencia MIT en{" "}
        <a href="https://github.com/jrdj1/sobre-el-papel-dataset">github.com/jrdj1/sobre-el-papel-dataset</a>. Los organismos de
        origen no avalan ni patrocinan este proyecto.
      </p>
    </>
  );
}
