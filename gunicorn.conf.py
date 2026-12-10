# Configuracao do gunicorn (servidor do Render). O gunicorn le este arquivo sozinho.
# Tempo maior porque o banco (Neon) fica longe do servidor e a importacao demora.
timeout = 120
graceful_timeout = 30
