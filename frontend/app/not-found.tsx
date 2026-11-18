import Link from 'next/link'

export default function NoEncontrado() {
  return (
    <>
      <h1>No encontramos esa página</h1>
      <p><Link href="/">Volver al inicio</Link></p>
    </>
  )
}
