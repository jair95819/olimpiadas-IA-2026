from django.db import migrations, models

# Las banderas dejan de ser enlaces externos (Wikimedia, un sitio de fotos de stock) y pasan a ser archivos propios de
# frontend/public/banderas/. Los 8 países con enlace se pasan a su archivo; un enlace de otro país no tiene archivo y se limpia.
ARCHIVO_DE = {
    'Portugal': 'banderas/portugal.webp',
    'Inglaterra': 'banderas/inglaterra.webp',
    'Brasil': 'banderas/brasil.webp',
    'Francia': 'banderas/francia.webp',
    'Japón': 'banderas/japon.webp',
    'España': 'banderas/espana.webp',
    'México': 'banderas/mexico.webp',
    'Bélgica': 'banderas/belgica.webp',
}


def enlaces_a_archivos(apps, schema_editor):
    Pais = apps.get_model('torneo', 'Pais')
    for pais in Pais.objects.all():
        pais.bandera = ARCHIVO_DE.get(pais.nombre, '') if pais.bandera else ''
        pais.save(update_fields=['bandera'])


class Migration(migrations.Migration):

    dependencies = [
        ('torneo', '0009_inhabilitacion_por_mesa'),
    ]

    operations = [
        migrations.RenameField(model_name='pais', old_name='bandera_url', new_name='bandera'),
        migrations.RunPython(enlaces_a_archivos, migrations.RunPython.noop),
        migrations.AlterField(
            model_name='pais',
            name='bandera',
            field=models.CharField(
                blank=True, max_length=100,
                help_text='Archivo de la bandera, como banderas/peru.webp. Los archivos viven en frontend/public/banderas/ (ver frontend/assets/README.md); sin bandera se ven las tres primeras letras.',
            ),
        ),
    ]
