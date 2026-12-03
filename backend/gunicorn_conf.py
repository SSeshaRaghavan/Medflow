import os

port = os.getenv('PORT', '8000')
bind = f'0.0.0.0:{port}'
workers = int(os.getenv('WEB_CONCURRENCY', '2'))
worker_class = 'sync'
worker_connections = 1000
timeout = 60
keepalive = 2
accesslog = '-'
errorlog = '-'
loglevel = os.getenv('LOG_LEVEL', 'info')
proc_name = 'medflow_gunicorn'
daemon = False
