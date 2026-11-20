SHELL := /bin/bash
.DEFAULT_GOAL := help

# Django y docker compose leen .env por su cuenta; aquí no se carga.
PY := .venv/bin/python
DB_DEMO := sports_demo
PSQL := docker compose exec -T db sh -c 'psql -U "$$POSTGRES_USER" -d postgres -c "$$0"'

.PHONY: help setup db db-stop migrate migrations superuser back front dev test test-front typecheck build check demo-db demo seed exportar-seed subir-base bajar-base restaurar-base

help: ## Muestra esta ayuda
	@grep -E '^[a-zA-Z_-]+:.*## ' $(MAKEFILE_LIST) | awk 'BEGIN {FS = ":.*## "} {printf "  \033[32m%-12s\033[0m %s\n", $$1, $$2}'

# --- instalación -------------------------------------------------------------

setup: ## Crea .venv e instala dependencias del backend y del frontend
	test -d .venv || python3 -m venv .venv
	$(PY) -m pip install -q -r requirements.txt
	cd frontend && npm install
	@test -f .env || echo "Falta .env: copia .env.example a .env y ajusta los valores."

# --- base de datos -----------------------------------------------------------

db: ## Levanta Postgres (Docker) y espera a que esté listo
	docker compose up -d --wait db

db-stop: ## Detiene Postgres (los datos se conservan)
	docker compose stop db

migrate: db ## Aplica las migraciones
	$(PY) manage.py migrate

migrations: ## Genera migraciones nuevas a partir de los modelos
	$(PY) manage.py makemigrations

superuser: migrate ## Crea un usuario para entrar al admin
	$(PY) manage.py createsuperuser

# --- ejecución ---------------------------------------------------------------

back: ## Backend: API y admin en http://localhost:8000 (admin en /admin/)
	$(PY) manage.py runserver

front: ## Frontend: Livescore en http://localhost:3000
	cd frontend && npm run dev

dev: migrate ## Backend y frontend a la vez (Ctrl+C detiene los dos)
	$(MAKE) -j2 back front

# --- revisión ----------------------------------------------------------------

test: db ## Tests del backend
	$(PY) manage.py test

test-front: ## Tests de la lógica del frontend (llaves de la eliminatoria)
	cd frontend && npm test

typecheck: ## Tipos del frontend
	cd frontend && npm run typecheck

build: ## Compila el frontend para producción
	cd frontend && npm run build

check: db ## Revisión completa: chequeo de Django, tests, tests del frontend, tipos y compilación
	$(PY) manage.py check
	$(PY) manage.py test
	$(MAKE) test-front typecheck build

# --- demo --------------------------------------------------------------------

demo-db: db ## Recrea la base de demo (sports_demo) con un torneo de prueba
	@# La base de demo se borra: nunca puede ser la base real de .env.
	@! grep -qE '^POSTGRES_DB=$(DB_DEMO)$$' .env || { echo "POSTGRES_DB en .env es $(DB_DEMO): no se borra."; exit 1; }
	$(PSQL) "DROP DATABASE IF EXISTS $(DB_DEMO) WITH (FORCE)"
	$(PSQL) "CREATE DATABASE $(DB_DEMO)"
	POSTGRES_DB=$(DB_DEMO) $(PY) manage.py migrate -v 0
	POSTGRES_DB=$(DB_DEMO) $(PY) manage.py cargar_demo

demo: demo-db ## Levanta backend y frontend sobre la base de demo (tu base real no se toca)
	POSTGRES_DB=$(DB_DEMO) $(MAKE) -j2 back front

# --- seed: el torneo antes de empezar, versionado en torneo/fixtures/seed.json ----------------------------------

seed: migrate ## Carga el seed en tu base si está vacía (nunca pisa datos)
	$(PY) manage.py cargar_seed

exportar-seed: db ## Guarda tu base actual como seed (solo estructura; se niega si ya hay partidos jugados)
	$(PY) manage.py exportar_seed

# --- Render (despliegue; ver DESPLIEGUE.md) ----------------------------------
# DESTINO y ORIGEN son la «External Database URL» de la base en Render (con sslmode=require).
# Usan las herramientas de Postgres 17 del contenedor local, la misma versión que render.yaml.

subir-base: db ## Copia tu base local a Render, REEMPLAZANDO la de allá: make subir-base DESTINO='<url>' CONFIRMO=si
	@test -n "$(DESTINO)" || { echo "Falta DESTINO: la External Database URL de Render."; exit 1; }
	@test "$(CONFIRMO)" = "si" || { echo "Esto REEMPLAZA todo lo que haya en la base de Render con tu base local. Repite con CONFIRMO=si."; exit 1; }
	docker compose exec -T db sh -c 'pg_dump -U "$$POSTGRES_USER" -d "$$POSTGRES_DB" -Fc --no-owner --no-acl' \
		| docker compose exec -T db pg_restore --no-owner --no-acl --clean --if-exists -d "$(DESTINO)"

bajar-base: db ## Respaldo de la base de Render en backups/: make bajar-base ORIGEN='<url>'
	@test -n "$(ORIGEN)" || { echo "Falta ORIGEN: la External Database URL de Render."; exit 1; }
	@mkdir -p backups
	@f=backups/render-$$(date +%Y%m%d-%H%M).dump; \
		docker compose exec -T db pg_dump -Fc --no-owner --no-acl "$(ORIGEN)" > $$f || { rm -f $$f; echo "No se pudo bajar la base."; exit 1; }; \
		ls -lh $$f

restaurar-base: db ## Restaura un respaldo en una base local NUEVA (no toca la tuya): make restaurar-base ARCHIVO=backups/x.dump BASE=olimpiadas_evento
	@test -f "$(ARCHIVO)" || { echo "Falta ARCHIVO: el respaldo de bajar-base."; exit 1; }
	@test -n "$(BASE)" || { echo "Falta BASE: el nombre de la base nueva."; exit 1; }
	docker compose exec -T db sh -c 'createdb -U "$$POSTGRES_USER" "$$0"' $(BASE)
	docker compose exec -T db sh -c 'pg_restore -U "$$POSTGRES_USER" --no-owner --no-acl -d "$$0"' $(BASE) < $(ARCHIVO)
	@echo "Listo: pon POSTGRES_DB=$(BASE) en .env para verla."
