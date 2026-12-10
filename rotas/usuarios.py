"""Cadastro de usuarios (somente administradores)."""

from flask import Blueprint, flash, redirect, render_template, request, session, url_for
from werkzeug.security import generate_password_hash

from extensions import db
from models import User
from oficina.seguranca import admin_required

bp = Blueprint("usuarios", __name__)

PERFIS = {"user": "Usuário", "admin": "Administrador"}


@bp.route("/usuarios")
@admin_required
def index():
    return render_template("usuarios/index.html", usuarios=User.query.order_by(User.username).all(), perfis=PERFIS)


@bp.route("/usuarios/novo", methods=["GET", "POST"])
@admin_required
def novo():
    if request.method == "POST":
        username = request.form.get("username", "").strip()
        password = request.form.get("password", "")
        role = request.form.get("role", "user")

        erro = None
        if not username or not password:
            erro = "Informe usuário e senha."
        elif role not in PERFIS:
            erro = "Selecione um perfil válido."
        elif User.query.filter_by(username=username).first():
            erro = f"Já existe um usuário com o login {username}."
        if erro:
            flash(erro, "danger")
            return render_template("usuarios/novo.html", perfis=PERFIS, username=username, role=role)

        db.session.add(User(username=username, password=generate_password_hash(password), role=role))
        db.session.commit()
        flash(f"Usuário {username} criado.", "success")
        return redirect(url_for("usuarios.index"))

    return render_template("usuarios/novo.html", perfis=PERFIS, username="", role="user")


@bp.route("/usuarios/excluir/<int:id>", methods=["POST"])
@admin_required
def excluir(id):
    usuario = db.get_or_404(User, id)
    if usuario.username == "admin":
        flash("O usuário admin não pode ser excluído.", "danger")
    elif usuario.id == session.get("user_id"):
        flash("Você não pode excluir o usuário com que está logado.", "danger")
    else:
        db.session.delete(usuario)
        db.session.commit()
        flash(f"Usuário {usuario.username} excluído.", "success")
    return redirect(url_for("usuarios.index"))
