from whitenoise.storage import CompressedManifestStaticFilesStorage


class EstaticosVersionados(CompressedManifestStaticFilesStorage):
    """Estáticos de producción: comprimidos y con una huella en el nombre (`panel.3f2a1c.js`), así el navegador los guarda
    para siempre y cuando un archivo cambia pide el nuevo.

    - Los módulos JS del panel se importan entre sí (`import './avisos.js'`): con `support_js_module_import_aggregation`
      esos `import` apuntan a la versión con huella, y un cambio en un módulo invalida también al que lo importa.
    - Sin `collectstatic` (desarrollo, tests) o con una ruta que no existe se devuelve el nombre de siempre: una imagen
      rota no debe tumbar la página.
    """

    support_js_module_import_aggregation = True

    def stored_name(self, name):
        try:
            return super().stored_name(name)
        except ValueError:
            return name
