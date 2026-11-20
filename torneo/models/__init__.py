"""Modelos del torneo, repartidos por tema. Todo se importa desde aquí (`from torneo.models import Partido`), como siempre.

- `catalogo`: géneros, países, ciclos y disciplinas.
- `equipos`: equipos y jugadores (con sus inhabilitaciones).
- `partidos`: fases y partidos.
- `alineaciones`: alineación, verificación y cambios enviados.
"""

from .alineaciones import Alineacion, CambioEnviado, VerificacionAlineacion
from .catalogo import Ciclo, Disciplina, Genero, Pais
from .equipos import Equipo, Jugador, MotivoInhabilitacion
from .partidos import FaseGrupo, Partido

__all__ = [
    'Alineacion', 'CambioEnviado', 'Ciclo', 'Disciplina', 'Equipo', 'FaseGrupo', 'Genero', 'Jugador', 'MotivoInhabilitacion',
    'Pais', 'Partido', 'VerificacionAlineacion',
]
