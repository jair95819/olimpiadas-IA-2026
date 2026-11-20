"""Dónde están los estilos y los scripts del panel (un archivo por tema, en `static/panel/css/` y `static/panel/js/`) y cómo leerlos juntos: los tests
comprueban piezas de CSS y de JS sin importar en qué archivo quedó cada una."""

from pathlib import Path

CARPETA = Path(__file__).resolve().parent / 'static' / 'panel'


def archivos(tipo):
    """Los archivos `.css` o `.js` del panel, en el orden en que se cargan (los CSS llevan número delante)."""
    return sorted((CARPETA / tipo).glob(f'*.{tipo}'))


def css_del_panel():
    return '\n'.join(p.read_text() for p in archivos('css'))


def js_del_panel():
    return '\n'.join(p.read_text() for p in archivos('js'))
