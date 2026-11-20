# Despliegue

Livescore en Vercel y backend (Django + Postgres) en Render, ambos gratis. Aquí van los pasos y los límites del plan gratis de Render.

## 1. Render (backend + base)

1. Sube a GitHub la rama `main` con `render.yaml` en la raíz.
2. En Render: **New → Blueprint**, elige el repo y la rama `main`. Render lee `render.yaml` y crea la base (`olimpiadas-db`) y el servicio (`olimpiadas-api`).
3. Te pide cuatro valores (no se guardan en el repo):
   - `ADMIN_USERNAME` y `ADMIN_PASSWORD`: el Administrador, que se crea solo en el primer arranque si no existe. Elige una contraseña larga.
   - `LIVESCORE_URL` y `CORS_ALLOWED_ORIGINS`: la dirección del Livescore en Vercel (`https://tu-proyecto.vercel.app`, sin « / » al final).
4. **Apply**. El primer build tarda unos minutos. Cuando diga *Live*, la dirección del servicio (`https://olimpiadas-api….onrender.com`) responde en `/healthz/` con «ok» y el panel entra por `/panel/entrar/`.

## 2. Vercel (Livescore)

En el proyecto de Vercel: **Settings → Environment Variables → `API_URL`** = la dirección del servicio de Render (sin « / » al final) y **Redeploy**.

## 3. Que no se duerma

El servicio gratis duerme tras 15 minutos sin tráfico y despertarlo tarda cerca de un minuto. Un monitor externo que pida `https://…onrender.com/healthz/` cada 5 minutos lo mantiene despierto: sirve UptimeRobot o cron-job.org (gratis, cuenta propia). `/healthz/` responde «ok» sin tocar la base.

Un servicio encendido todo el mes gasta unas 720 de las 750 horas gratis del espacio de trabajo: **no crees otro servicio gratis en el mismo espacio** o Render suspende los dos al acabarse las horas.

## 4. Los datos: el seed

El torneo (países, ciclos, deportes, equipos, fases y partidos programados) vive en el repo como **seed**: `torneo/fixtures/seed.json`. Al arrancar, el servicio lo carga solo **si la base está vacía** (`cargar_seed`); si ya hay datos no hace nada, nunca pisa.

- **No lleva** jugadores (DNI y códigos de estudiante no se suben al repo), alineaciones ni usuarios. Los jugadores los registran los capitanes o el Administrador en el sitio en vivo; la Mesa y los Capitanes se crean en el admin (Usuarios → grupo; el Capitán, desde la ficha del usuario). Las cuentas de prueba de tu base local no viajan.
- Cambió algo de la estructura (un horario, una sede, un equipo)? Corrígelo en tu base local, corre `make exportar-seed` (se niega si ya hay partidos jugados), revisa el diff de `seed.json` y súbelo. En una base de Render que ya tiene datos el seed no se vuelve a aplicar: ahí edita desde el admin, o borra la base y créala de nuevo.
- `make seed` hace lo mismo en una base local vacía.

Alternativa para copiar **toda** tu base local, usuarios incluidos, a una base de Render ya creada: copia su **Connect → External Database URL** y corre `make subir-base DESTINO='<esa url>' CONFIRMO=si`. **Reemplaza** todo lo que haya allá, así que úsalo antes del evento, no durante.

## 5. Después del evento

La base gratis **caduca a los 30 días de crearla** (hay 14 de gracia para pasarla a un plan de pago, y luego se borra) y no tiene backups. El mismo día del evento:

- `make bajar-base ORIGEN='<external url>'` deja un respaldo en `backups/` (no se sube a git: lleva datos reales).
- `make restaurar-base ARCHIVO=backups/<archivo>.dump BASE=olimpiadas_evento` lo restaura en una base local nueva sin tocar la tuya; para verla, `POSTGRES_DB=olimpiadas_evento` en `.env`.

## Límites del plan gratis que conviene recordar

- Sin terminal ni comandos previos al despliegue: por eso `migrate` y la creación del Administrador corren al arrancar.
- Render puede reiniciar el servicio en cualquier momento (hasta un minuto de espera). El disco es temporal: no se guarda nada en archivos (todo va a Postgres).
- Los cambios en `main` se despliegan solos (`autoDeployTrigger: commit`). Para congelar el sitio durante el evento, pon el despliegue automático en *Off* en el panel de Render.
