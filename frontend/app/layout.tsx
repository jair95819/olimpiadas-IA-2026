import type { Metadata, Viewport } from 'next'
import localFont from 'next/font/local'
import Image from 'next/image'
import Link from 'next/link'
import type { ReactNode } from 'react'
import { Navegacion } from '@/components/navegacion/Navegacion'
import './estilos'

// Títulos del póster: Extenda 30 Deca (Canva, sin licencia web). Anton la sustituye; si hay licencia, se cambia aquí.
const titulos = localFont({ src: './fonts/Anton-latin.woff2', weight: '400', variable: '--fuente-titulo', display: 'swap' })
const texto = localFont({ src: './fonts/Montserrat-latin.woff2', weight: '100 900', variable: '--fuente-texto', display: 'swap' })

export const metadata: Metadata = {
  title: 'Olimpiadas 2026',
  description: 'Resultados, cronograma y posiciones en vivo de las Olimpiadas Ingeniería Ambiental 2026.',
}

export const viewport: Viewport = { themeColor: '#0f2f0a' }

// Los datos cambian durante los partidos: nada se guarda en caché ni se genera de antemano.
export const dynamic = 'force-dynamic'

export default function RootLayout({ children }: { children: ReactNode }) {
  return (
    <html lang="es" className={`${titulos.variable} ${texto.variable}`}>
      <body>
        <header className="barra">
          <div className="contenedor">
            <Link href="/" className="marca" aria-label="Olimpiadas 2026, inicio">
              <Image src="/brand/logo-transparente.png" alt="" width={44} height={45} priority />
              <span>Olimpiadas<br />2026</span>
            </Link>
            <Navegacion />
          </div>
        </header>
        <main className="contenedor">{children}</main>
      </body>
    </html>
  )
}
