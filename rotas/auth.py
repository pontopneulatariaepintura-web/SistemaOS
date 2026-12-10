"""Entrar, sair e trocar a propria senha."""

from flask import Blueprint, flash, redirect, render_template, request, session, url_for
from werkzeug.security import check_password_hash, generate_password_hash

from extensions import db
from models import User
from oficina.seguranca import login_required

bp = Blueprint("auth", __name__)

TAMANHO_MINIMO_SENHA = 4


@bp.route("/login", methods=["GET", "POST"])
def login():
    if "user_id" in session:
        return redirect(url_for("painel.dashboard"))

    if request.method == "POST":
        username = request.form.get("username", "").strip()
        password = request.form.get("password", "")
        usuario = User.query.filter_by(username=username).first()

        if usuario and check_password_hash(usuario.password, password):
            session.clear()
            session.permanent = True
            session["user_id"] = usuario.id
            session["username"] = usuario.username
            session["role"] = usuario.role
            session["lembrar"] = request.form.get("lembrar") == "sim"
            return redirect(url_for("painel.dashboard"))

        flash("Usuário ou senha incorretos.", "danger")
        return render_template("auth/login.html", username=username)

    return render_template("auth/login.html", username="")


@bp.route("/logout")
def logout():
    session.clear()
    flash("Você saiu do sistema.", "info")
    return redirect(url_for("auth.login"))


@bp.route("/alterar_senha", methods=["GET", "POST"])
@login_required
def alterar_senha():
    usuario = db.get_or_404(User, session["user_id"])

    if request.method == "POST":
        atual = request.form.get("senha_atual", "")
        nova = request.form.get("nova_senha", "")
        confirmar = request.form.get("confirmar_senha", "")

        erro = None
        if not check_password_hash(usuario.password, atual):
            erro = "A senha atual está incorreta."
        elif len(nova) < TAMANHO_MINIMO_SENHA:
            erro = f"A nova senha precisa ter pelo menos {TAMANHO_MINIMO_SENHA} caracteres."
        elif nova != confirmar:
            erro = "A confirmação não é igual à nova senha."

        if erro:
            flash(erro, "danger")
            return render_template("auth/alterar_senha.html")

        usuario.password = generate_password_hash(nova)
        db.session.commit()
        flash("Senha alterada.", "success")
        return redirect(url_for("painel.dashboard"))

    return render_template("auth/alterar_senha.html")
