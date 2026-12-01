import type { Metadata } from "next";
import Link from "next/link";
import "./globals.css";

export const metadata: Metadata = {
  title: { default: "Sobre el Papel · Dataset", template: "%s · Sobre el Papel · Dataset" },
  description:
    "Datos abiertos sobre la actividad política en España: votaciones del Congreso y BOE, siempre con enlace a la fuente oficial.",
};

export default function RootLayout({ children }: LayoutProps<"/">) {
  return (
    <html lang="es">
      <body>
        <header className="cabecera">
          <Link href="/" className="marca">
            Sobre el Papel <span>· Dataset</span>
          </Link>
          <nav>
            <Link href="/votaciones">Votaciones</Link>
            <Link href="/estado">Estado</Link>
            <Link href="/boe">BOE</Link>
            <Link href="/metodologia">Metodología</Link>
          </nav>
        </header>
        <main>{children}</main>
        <footer className="pie">
          Datos del <a href="https://www.boe.es/datosabiertos/">BOE</a> y del{" "}
          <a href="https://www.congreso.es/es/opendata">Congreso de los Diputados</a>, sin modificar su contenido.
          Datos bajo <a href="https://creativecommons.org/licenses/by/4.0/deed.es">CC BY 4.0</a>; código en{" "}
          <a href="https://github.com/jrdj1/sobre-el-papel-dataset">GitHub</a> (MIT).
        </footer>
      </body>
    </html>
  );
}
