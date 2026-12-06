import os
import string

from django.conf import settings
from django.contrib import messages
from django.contrib.auth import authenticate, get_user_model, login
from django.contrib.auth.decorators import login_required
from django.contrib.auth.models import Permission
from django.contrib.auth.views import LoginView
from django.core.management import call_command
from django.db import DatabaseError, connections
from django.shortcuts import get_object_or_404, redirect, render

from . import backup as bk
from .config import db_path, load_config, save_config
from .forms import SetupForm, UserForm
from .perm_defs import ACTIONS, MODULES
from .permissions import perm_required
from .treasury import treasury_balance

User = get_user_model()


def _has_users():
    try:
        return User.objects.exists()
    except DatabaseError:
        return False


def _switch_database(cfg):
    """Point the running process at the data file chosen during setup."""
    name = str(db_path(cfg))
    connections.close_all()
    settings.DATABASES["default"]["NAME"] = name
    connections["default"].settings_dict["NAME"] = name


def _drives():
    return [f"{d}:\\" for d in string.ascii_uppercase if os.path.exists(f"{d}:\\")]


def setup(request):
    cfg = load_config()
    if cfg.get("data_dir") and db_path(cfg).exists() and _has_users():
        return redirect("login")
    form = SetupForm(request.POST or None)
    if request.method == "POST" and form.is_valid():
        d = form.cleaned_data
        cfg.update(data_dir=d["data_dir"], backup_dir=d["backup_dir"])
        save_config(cfg)
        _switch_database(cfg)
        call_command("migrate", interactive=False, verbosity=0)
        User.objects.create_superuser(username=d["username"], password=d["password"],
                                      first_name=d["full_name"])
        login(request, authenticate(request, username=d["username"], password=d["password"]))
        if d["data_dir"][:3].upper() == d["backup_dir"][:3].upper():
            messages.warning(request, "النسخة الاحتياطية على نفس القرص بتاع البيانات. الأفضل تختار قرص تاني.")
        messages.success(request, "تم تجهيز النظام. أهلاً بك في نيروتك.")
        return redirect("dashboard")
    return render(request, "setup.html", {"form": form, "drives": _drives()})


class NeroLoginView(LoginView):
    template_name = "login.html"
    redirect_authenticated_user = True

    def dispatch(self, request, *args, **kwargs):
        if not _has_users():
            return redirect("setup")
        return super().dispatch(request, *args, **kwargs)


@login_required
def dashboard(request):
    last = bk.list_backups()[:1]
    return render(request, "dashboard.html", {
        "user_count": User.objects.count(),
        "cfg": load_config(),
        "last_backup": last[0] if last else None,
        "show_balance": request.user.has_perm("core.treasury_view"),
        "balance": treasury_balance() if request.user.has_perm("core.treasury_view") else None,
    })


@perm_required("users_view")
def users_list(request):
    return render(request, "users.html", {"users": User.objects.order_by("username")})


@perm_required("users_add")
def user_create(request):
    return _user_form(request, None)


@perm_required("users_change")
def user_edit(request, pk):
    return _user_form(request, get_object_or_404(User, pk=pk))


def _user_form(request, obj):
    initial = {"is_active": True}
    if obj:
        initial = {"username": obj.username, "full_name": obj.first_name,
                   "is_admin": obj.is_superuser, "is_active": obj.is_active}
    form = UserForm(request.POST or None, initial=initial, user_obj=obj)
    if request.method == "POST":
        selected = set(request.POST.getlist("perms"))
    elif obj:
        selected = set(obj.user_permissions.filter(content_type__app_label="core")
                       .values_list("codename", flat=True))
    else:
        selected = set()

    if request.method == "POST" and form.is_valid():
        d = form.cleaned_data
        obj = obj or User(username=d["username"])
        obj.username = d["username"]
        obj.first_name = d["full_name"]
        obj.is_superuser = obj.is_staff = d["is_admin"]
        obj.is_active = d["is_active"]
        if obj.pk and obj.pk == request.user.pk:  # never lock yourself out
            obj.is_superuser = obj.is_staff = obj.is_active = True
        if d["password"]:
            obj.set_password(d["password"])
        obj.save()
        obj.user_permissions.set(Permission.objects.filter(
            content_type__app_label="core", codename__in=selected))
        messages.success(request, "تم حفظ المستخدم.")
        return redirect("users")

    rows = [{"label": ml, "cells": [{"code": f"{m}_{a}", "label": al, "checked": f"{m}_{a}" in selected}
                                    for a, al in ACTIONS]} for m, ml in MODULES]
    return render(request, "user_form.html", {"form": form, "obj": obj, "rows": rows, "actions": ACTIONS})


@perm_required("settings_view")
def backups(request):
    if request.method == "POST":
        if not request.user.has_perm("core.settings_change"):
            return render(request, "403.html", status=403)
        try:
            path = bk.make_backup()
            messages.success(request, f"تم إنشاء النسخة: {path.name}" if path else "مفيش بيانات للنسخ.")
        except OSError as exc:
            messages.error(request, f"فشل النسخ الاحتياطي: {exc}")
        return redirect("backups")
    return render(request, "backups.html", {"cfg": load_config(), "files": bk.list_backups()[:20]})
