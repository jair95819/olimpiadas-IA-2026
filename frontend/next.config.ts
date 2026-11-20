import type { NextConfig } from 'next'

// Las banderas y el material de marca casi no cambian: el navegador las guarda una semana en vez de preguntar en cada visita.
const UNA_SEMANA = 'public, max-age=604800, stale-while-revalidate=86400'

const nextConfig: NextConfig = {
  // La página se llamó /fixture: el enlace viejo sigue llevando al cronograma.
  async redirects() {
    return [{ source: '/fixture', destination: '/cronograma', permanent: true }]
  },
  async headers() {
    return ['/banderas/:archivo*', '/brand/:archivo*'].map((source) => ({
      source,
      headers: [{ key: 'Cache-Control', value: UNA_SEMANA }],
    }))
  },
}

export default nextConfig
