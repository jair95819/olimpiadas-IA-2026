"""El seed: el torneo antes de empezar (países, ciclos, deportes, equipos, fases y partidos programados), versionado en el repo.

Qué entra y qué no:
- Entra solo la estructura. **No entran** los jugadores (llevan DNI y código de estudiante: datos personales que no se suben al repo),
  ni las alineaciones y cambios, ni los usuarios y sus contraseñas (el Administrador sale de ADMIN_USERNAME y ADMIN_PASSWORD; Mesa y
  Capitanes se crean en el admin del sitio en vivo).
- Es el torneo sin jugar: `exportar_seed` se niega si hay partidos que ya empezaron.
"""

from pathlib import Path

from .models import Ciclo, Disciplina, Equipo, FaseGrupo, Pais, Partido

RUTA = Path(__file__).resolve().parent / 'fixtures' / 'seed.json'

# En el orden en que se cargan: cada modelo después de aquellos a los que apunta.
MODELOS = (Pais, Ciclo, Disciplina, FaseGrupo, Equipo, Partido)
