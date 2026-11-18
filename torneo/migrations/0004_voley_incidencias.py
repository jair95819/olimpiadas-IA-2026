from django.db import migrations


def agregar_incidencias(apps, schema_editor):
    """El detalle de vóley ahora lleva `incidencias` (tarjetas, cambios, tiempos): los partidos que ya existen la reciben vacía."""
    Partido = apps.get_model('torneo', 'Partido')
    for p in Partido.objects.filter(fase_grupo__disciplina__tipo='voley'):
        if p.detalle and 'walkover' not in p.detalle and 'incidencias' not in p.detalle:
            Partido.objects.filter(pk=p.pk).update(detalle={**p.detalle, 'incidencias': []})


def quitar_incidencias(apps, schema_editor):
    Partido = apps.get_model('torneo', 'Partido')
    for p in Partido.objects.filter(fase_grupo__disciplina__tipo='voley'):
        if 'incidencias' in p.detalle:
            Partido.objects.filter(pk=p.pk).update(detalle={k: v for k, v in p.detalle.items() if k != 'incidencias'})


class Migration(migrations.Migration):

    dependencies = [
        ('torneo', '0003_alineacion'),
    ]

    operations = [
        migrations.RunPython(agregar_incidencias, quitar_incidencias),
    ]
