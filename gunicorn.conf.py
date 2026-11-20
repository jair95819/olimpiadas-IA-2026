# Gunicorn (producción). Render pone PORT; el plan gratis tiene 512 MB y 0,1 CPU: pocos procesos y varios hilos.
import os

bind = f"0.0.0.0:{os.environ.get('PORT', '8000')}"
workers = int(os.environ.get('WEB_CONCURRENCY', 2))
threads = int(os.environ.get('GUNICORN_THREADS', 4))
timeout = 60
accesslog = '-'
