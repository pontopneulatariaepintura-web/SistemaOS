"""Login, permissao de administrador e protecao contra envio de formularios
forjados por outros sites (token CSRF)."""

from functools import wraps
import hmac
import secrets
import time

from flask import flash, redirect, request, session, url_for


def login_required(view):
    @wraps(view)
    def wrapped(*args, **kwargs):
        if "user_id" not in session:
            flash("Faça login para acessar o sistema.", "warning")
            return redirect(url_for("auth.login"))
        return view(*args, **kwargs)

    return wrapped


def admin_required(view):
    @wraps(view)
    def wrapped(*args, **kwargs):
        if "user_id" not in session:
            flash("Faça login para acessar o sistema.", "warning")
            return redirect(url_for("auth.login"))
        if session.get("role") != "admin":
            flash("Essa ação é permitida apenas para administradores.", "danger")
            return redirect(url_for("painel.dashboard"))
        return view(*args, **kwargs)

    return wrapped


# ---------------- CSRF ----------------

def csrf_token():
    token = session.get("_csrf")
    if not token:
        token = secrets.token_urlsafe(32)
        session["_csrf"] = token
    return token


def verificar_csrf():
    """Executado antes de toda requisicao POST."""
    if request.method != "POST":
        return None
    esperado = session.get("_csrf")
    enviado = request.form.get("csrf_token", "")
    if esperado and hmac.compare_digest(esperado, enviado):
        return None
    flash("Sua sessão expirou. Confira os dados e envie de novo.", "warning")
    destino = request.referrer or ""
    if not destino.startswith(request.host_url):  # so volta para paginas do proprio sistema
        destino = url_for("painel.dashboard")
    return redirect(destino)


HORAS_SEM_LEMBRAR = 8


def expirar_sessao_parada():
    """Sem "manter conectado", a sessao cai depois de 8h sem uso."""
    if "user_id" not in session or session.get("lembrar"):
        return None
    agora = int(time.time())
    visto = session.get("visto", agora)
    if agora - visto > HORAS_SEM_LEMBRAR * 3600:
        session.clear()
        return None
    if agora - visto > 60:
        session["visto"] = agora
    elif "visto" not in session:
        session["visto"] = agora
    return None


def registrar_seguranca(app):
    app.before_request(expirar_sessao_parada)
    app.before_request(verificar_csrf)
    app.jinja_env.globals["csrf_token"] = csrf_token
