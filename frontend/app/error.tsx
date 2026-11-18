'use client'

export default function Error({ retry }: { error: unknown; retry: () => void }) {
  return (
    <div className="aviso">
      <p>No se pudieron cargar los datos. Puede ser un corte momentáneo.</p>
      <button onClick={() => retry()}>Reintentar</button>
    </div>
  )
}
