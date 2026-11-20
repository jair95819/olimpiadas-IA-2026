"""Mesa de Control: la pantalla de alineación de un partido."""

from django.urls import reverse

from torneo import gestion
from torneo.models import Jugador, VerificacionAlineacion

from .base import MesaBase


class AlineacionPantallaTests(MesaBase):
    def formulario(self, **extra):
        datos = {f'a-j{j.id}': rol for j, rol in ((self.a1, 'titular'), (self.a2, 'suplente'), (self.b1, 'titular'))}
        return self.client.post(reverse('panel:alineacion', args=[self.propio.pk]), {**datos, **extra}, follow=True)

    def test_ya_no_se_verifica_a_mano(self):
        r = self.formulario(verificar='A')  # el botón «Guardar y verificar» ya no existe
        self.assertContains(r, 'Alineación guardada')
        self.assertFalse(VerificacionAlineacion.objects.exists())
        self.assertNotContains(self.client.get(reverse('panel:alineacion', args=[self.propio.pk])), 'Guardar y verificar')
        r = self.client.post(self.accion, {'accion': 'verificar', 'lado': 'A'}, follow=True)
        self.assertContains(r, 'Acción desconocida')
        self.assertFalse(VerificacionAlineacion.objects.exists())

    def test_guardar_avisa_de_los_convocados_sin_dni_ni_codigo(self):
        self.a1.dni = '70000001'
        self.a1.save()
        r = self.formulario()
        (aviso,) = [str(m) for m in r.context['messages'] if m.level_tag == 'warning']
        self.assertIn('Sin DNI ni código registrado', aviso)
        self.assertIn('Ana Dos', aviso)  # A2 no tiene ninguno
        self.assertIn('Beto Uno', aviso)
        self.assertNotIn('Ana Uno', aviso)  # A1 sí

    def test_un_jugador_validado_se_ve_marcado_y_bloqueado(self):
        Jugador.objects.filter(pk=self.a1.pk).update(dni='70000001')
        gestion.escanear(self.propio, '70000001', self.mesa)
        r = self.client.get(reverse('panel:alineacion', args=[self.propio.pk]))
        self.assertContains(r, '✓ Validado')
        self.assertContains(r, f'<select name="a-j{self.a1.id}" disabled')
        self.assertContains(r, f'<select name="a-j{self.a2.id}"')  # el otro sigue libre
        self.assertNotContains(r, f'<select name="a-j{self.a2.id}" disabled')

    def test_la_pantalla_del_partido_y_la_lista_muestran_el_estado(self):
        gestion.verificar(self.propio, self.a, self.mesa)
        r = self.client.get(self.url)
        # La validada es el nombre con un check verde a su derecha (sin la frase); la otra, el nombre con «Sin validar»
        self.assertContains(r, 'aria-label="Alineación validada"', count=1)
        self.assertNotContains(r, ': alineación')  # ni «País: alineación validada» ni «…sin validar»
        self.assertContains(r, 'Sin validar', count=1)
        self.assertContains(self.client.get(reverse('panel:mesa')), 'Alineaciones 1/2 validadas')

    def test_la_validacion_muestra_el_check_junto_al_nombre_y_no_la_frase(self):
        gestion.verificar(self.propio, self.a, self.mesa)
        r = self.client.get(reverse('panel:validacion', args=[self.propio.pk]))
        self.assertContains(r, 'aria-label="Alineación validada"', count=1)
        self.assertNotContains(r, 'Lista para jugar')
        self.assertContains(r, 'Reabrir alineación')  # el botón sigue

    def test_un_inhabilitado_se_ve_marcado_y_no_se_puede_elegir(self):
        lesionado = Jugador.objects.create(equipo=self.a, nombre='Lesionado Tres', dorsal=3, habilitado=False)
        r = self.client.get(reverse('panel:alineacion', args=[self.propio.pk]))
        self.assertContains(r, 'Inhabilitado')
        self.assertContains(r, f'name="a-j{lesionado.id}"')
        self.assertContains(r, f'<select name="a-j{lesionado.id}" disabled')
