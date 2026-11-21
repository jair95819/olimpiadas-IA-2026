import os
from pathlib import Path

import dj_database_url
from dotenv import load_dotenv

# Build paths inside the project like this: BASE_DIR / 'subdir'.
BASE_DIR = Path(__file__).resolve().parent.parent

load_dotenv(BASE_DIR / '.env')


def env_list(name, default=''):
    return [v.strip() for v in os.environ.get(name, default).split(',') if v.strip()]


# Quick-start development settings - unsuitable for production
# See https://docs.djangoproject.com/en/6.1/howto/deployment/checklist/

# SECURITY WARNING: keep the secret key used in production secret!
SECRET_KEY = os.environ['DJANGO_SECRET_KEY']

# SECURITY WARNING: don't run with debug turned on in production!
DEBUG = os.environ.get('DJANGO_DEBUG', '0') == '1'

ALLOWED_HOSTS = env_list('DJANGO_ALLOWED_HOSTS')
if os.environ.get('RENDER_EXTERNAL_HOSTNAME'):  # Render lo define solo, con la dirección pública del servicio
    ALLOWED_HOSTS.append(os.environ['RENDER_EXTERNAL_HOSTNAME'])
# Orígenes https desde los que se aceptan formularios (solo hace falta con un dominio propio detrás de otro proxy).
CSRF_TRUSTED_ORIGINS = env_list('CSRF_TRUSTED_ORIGINS')


# Application definition

INSTALLED_APPS = [
    'panel',  # antes que el admin: sobrescribe sus plantillas (marca y tema de las Olimpiadas)
    'django.contrib.admin',
    'django.contrib.auth',
    'django.contrib.contenttypes',
    'django.contrib.sessions',
    'django.contrib.messages',
    'django.contrib.staticfiles',
    'rest_framework',
    'corsheaders',
    'torneo',
    'livescore',
]

MIDDLEWARE = [
    'django.middleware.security.SecurityMiddleware',
    'whitenoise.middleware.WhiteNoiseMiddleware',  # sirve los estáticos en producción, sin nginx
    'django.contrib.sessions.middleware.SessionMiddleware',
    'corsheaders.middleware.CorsMiddleware',
    'django.middleware.common.CommonMiddleware',
    'django.middleware.csrf.CsrfViewMiddleware',
    'django.contrib.auth.middleware.AuthenticationMiddleware',
    'django.contrib.messages.middleware.MessageMiddleware',
    'django.middleware.clickjacking.XFrameOptionsMiddleware',
]

ROOT_URLCONF = 'core.urls'

TEMPLATES = [
    {
        'BACKEND': 'django.template.backends.django.DjangoTemplates',
        'DIRS': [],
        'APP_DIRS': True,
        'OPTIONS': {
            'context_processors': [
                'django.template.context_processors.request',
                'django.contrib.auth.context_processors.auth',
                'django.contrib.messages.context_processors.messages',
                'panel.context.rol',
            ],
        },
    },
]

WSGI_APPLICATION = 'core.wsgi.application'


# Database
# https://docs.djangoproject.com/en/6.1/ref/settings/#databases

# En producción (Render) llega una sola dirección en DATABASE_URL; en desarrollo, las POSTGRES_* del .env.
if os.environ.get('DATABASE_URL'):
    DATABASES = {'default': dj_database_url.config(conn_max_age=600, conn_health_checks=True)}
else:
    DATABASES = {
        'default': {
            'ENGINE': 'django.db.backends.postgresql',
            'NAME': os.environ['POSTGRES_DB'],
            'USER': os.environ['POSTGRES_USER'],
            'PASSWORD': os.environ['POSTGRES_PASSWORD'],
            'HOST': os.environ.get('POSTGRES_HOST', 'localhost'),
            'PORT': os.environ.get('POSTGRES_PORT', '5433'),
        }
    }


# Password validation
# https://docs.djangoproject.com/en/6.1/ref/settings/#auth-password-validators

AUTH_PASSWORD_VALIDATORS = [
    {
        'NAME': 'django.contrib.auth.password_validation.UserAttributeSimilarityValidator',
    },
    {
        'NAME': 'django.contrib.auth.password_validation.MinimumLengthValidator',
    },
    {
        'NAME': 'django.contrib.auth.password_validation.CommonPasswordValidator',
    },
    {
        'NAME': 'django.contrib.auth.password_validation.NumericPasswordValidator',
    },
]


# Internationalization
# https://docs.djangoproject.com/en/6.1/topics/i18n/

LANGUAGE_CODE = 'es-pe'

TIME_ZONE = 'America/Lima'

USE_I18N = True
LOCALE_PATHS = [BASE_DIR / 'locale']  # textos del admin que Django deja sin traducir

USE_TZ = True


# Static files (CSS, JavaScript, Images)
# https://docs.djangoproject.com/en/6.1/howto/static-files/

STATIC_URL = 'static/'
# `collectstatic` junta aquí los estáticos de todo el proyecto (con versión en el nombre) y WhiteNoise los sirve.
STATIC_ROOT = BASE_DIR / 'staticfiles'
STORAGES = {
    'default': {'BACKEND': 'django.core.files.storage.FileSystemStorage'},
    'staticfiles': {'BACKEND': 'core.storage.EstaticosVersionados'},
}

# El panel y el admin usan los mismos fondos, fuentes y logo que el Livescore: se sirven desde donde ya viven,
# sin copiarlos. Quedan en /static/fonts/, /static/brand/ y /static/banderas/.
STATICFILES_DIRS = [
    ('fonts', BASE_DIR / 'frontend' / 'app' / 'fonts'),
    ('brand', BASE_DIR / 'frontend' / 'public' / 'brand'),
    ('banderas', BASE_DIR / 'frontend' / 'public' / 'banderas'),
]


# Acceso: un solo login (/panel/entrar/) para los tres roles; cada uno cae en su pantalla.

AUTHENTICATION_BACKENDS = ['panel.backends.UsuarioOCorreoBackend']  # usuario o correo
LOGIN_URL = 'panel:entrar'
LOGIN_REDIRECT_URL = 'panel:inicio'
LOGOUT_REDIRECT_URL = 'panel:entrar'


# Email
# https://docs.djangoproject.com/en/6.1/topics/email/#topic-email-configuration

MAILERS = {
    'default': {
        'BACKEND': 'django.core.mail.backends.console.EmailBackend',
    },
}


# Django REST framework
# Acceso cerrado por defecto: solo staff. Los endpoints públicos del Livescore
# declaran AllowAny de forma explícita y son de solo lectura.

REST_FRAMEWORK = {
    'DEFAULT_PERMISSION_CLASSES': ['rest_framework.permissions.IsAdminUser'],
    'DEFAULT_AUTHENTICATION_CLASSES': ['rest_framework.authentication.SessionAuthentication'],
    'DEFAULT_RENDERER_CLASSES': ['rest_framework.renderers.JSONRenderer'],
}


# Caché de la API pública del Livescore. Todos los espectadores piden lo mismo cada pocos segundos: una copia de
# API_CACHE_SEGUNDOS por dirección ahorra la base y el cálculo de posiciones y estadísticas (0 = sin caché).
# En memoria de cada proceso (sin Redis): con 2 procesos, cada respuesta se calcula como mucho 2 veces por ventana.

API_CACHE_SEGUNDOS = int(os.environ.get('API_CACHE_SEGUNDOS', 2))
CACHES = {
    'default': {
        'BACKEND': 'django.core.cache.backends.locmem.LocMemCache',
        'OPTIONS': {'MAX_ENTRIES': 1000},
    },
}


# Dirección pública del Livescore: el panel del capitán enlaza ahí al cartel de llaves. Vacío = sin enlace.

LIVESCORE_URL = os.environ.get('LIVESCORE_URL', '').rstrip('/')


# En producción (DEBUG apagado) la conexión llega por el proxy de Render, que ya terminó el https.
if not DEBUG:
    SECURE_PROXY_SSL_HEADER = ('HTTP_X_FORWARDED_PROTO', 'https')
    SESSION_COOKIE_SECURE = True
    CSRF_COOKIE_SECURE = True
    SECURE_HSTS_SECONDS = 3600  # subir a un año cuando el sitio lleve tiempo estable con https


# CORS: solo el frontend del Livescore puede llamar a la API desde el navegador.

CORS_ALLOWED_ORIGINS = env_list('CORS_ALLOWED_ORIGINS')
CORS_URLS_REGEX = r'^/api/livescore/.*$'
CORS_ALLOW_METHODS = ['GET', 'HEAD', 'OPTIONS']
