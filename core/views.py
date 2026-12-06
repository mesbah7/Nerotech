import os
import re
import string

from django.conf import settings
from django.contrib import messages
from django.contrib.auth import authenticate, get_user_model, login, logout
from django.contrib.auth.decorators import login_required
from django.contrib.auth.models import Permission
from django.contrib.auth.views import LoginView
from django.core.management import call_command
from django.db import DatabaseError, connections
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse

from . import backup as bk
from .account import code_page, issue_code
from pathlib import Path

from .config import db_path, load_config, save_config
from .forms import RestoreForm, SetupForm, UserForm
from .perm_defs import ACTIONS, MODULES
from .models import RecoveryKey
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


def _write_upload(upload, folder):
    """Save an uploaded file next to the data so SQLite can read it, return its path."""
    tmp = Path(folder) / "restore-upload.tmp"
    with open(tmp, "wb") as fh:
        for chunk in upload.chunks():
            fh.write(chunk)
    return tmp


def setup(request):
    cfg = load_config()
    if cfg.get("data_dir") and db_path(cfg).exists() and _has_users():
        return redirect("login")
    posted = request.method == "POST"
    mode = request.POST.get("mode", "new") if posted else "new"
    initial = {"data_dir": cfg.get("data_dir", ""), "backup_dir": cfg.get("backup_dir", "")}
    form = SetupForm(request.POST, prefix="new") if posted and mode == "new" else SetupForm(prefix="new", initial=initial)
    rform = (RestoreForm(request.POST, request.FILES, prefix="restore") if posted and mode == "restore"
             else RestoreForm(prefix="restore", initial=initial))

    if posted and mode == "new" and form.is_valid():
        d = form.cleaned_data
        cfg.update(data_dir=d["data_dir"], backup_dir=d["backup_dir"])
        save_config(cfg)
        _switch_database(cfg)
        call_command("migrate", interactive=False, verbosity=0)
        user = User.objects.create_superuser(username=d["username"], password=d["password"],
                                             first_name=d["full_name"])
        login(request, authenticate(request, username=d["username"], password=d["password"]))
        if d["data_dir"][:3].upper() == d["backup_dir"][:3].upper():
            messages.warning(request, "النسخة الاحتياطية على نفس القرص بتاع البيانات. الأفضل تختار قرص تاني.")
        return code_page(request, issue_code(user), user.username, "تم تجهيز النظام",
                         reverse("dashboard"), "ادخل للنظام")

    if posted and mode == "restore" and rform.is_valid():
        d = rform.cleaned_data
        tmp = None
        try:
            if d.get("existing"):
                src = Path(d["backup_dir"]) / d["existing"]
            else:
                tmp = src = _write_upload(d["backup_file"], d["data_dir"])
            bk.validate_backup(src)
            cfg.update(data_dir=d["data_dir"], backup_dir=d["backup_dir"])
            save_config(cfg)
            _switch_database(cfg)
            bk.restore_into(src, db_path(cfg))
            call_command("migrate", interactive=False, verbosity=0)
        except bk.RestoreError as exc:
            rform.add_error(None, str(exc))
        else:
            messages.success(request, "تم استرجاع البيانات من النسخة الاحتياطية. سجّل الدخول بحساباتك المعتادة.")
            return redirect("login")
        finally:
            if tmp:
                tmp.unlink(missing_ok=True)

    return render(request, "setup.html", {
        "form": form, "rform": rform, "mode": mode, "drives": _drives(),
        "known": bk.list_backups() if cfg.get("backup_dir") else []})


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
        "has_recovery": RecoveryKey.objects.filter(user=request.user).exists(),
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
        created = obj is None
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
        if created or d["new_code"]:
            return code_page(request, issue_code(obj), obj.username, "رمز الاسترجاع للمستخدم",
                             reverse("users"), "رجوع للمستخدمين")
        messages.success(request, "تم حفظ المستخدم.")
        return redirect("users")

    rows = [{"label": ml, "cells": [{"code": f"{m}_{a}", "label": al, "checked": f"{m}_{a}" in selected}
                                    for a, al in ACTIONS]} for m, ml in MODULES]
    return render(request, "user_form.html", {"form": form, "obj": obj, "rows": rows, "actions": ACTIONS})


@perm_required("settings_view")
def backups(request):
    cfg = load_config()
    if request.method == "POST":
        if not request.user.has_perm("core.settings_change"):
            return render(request, "403.html", status=403)
        if request.POST.get("action") == "restore":
            return _restore_from_page(request, cfg)
        try:
            path = bk.make_backup()
            messages.success(request, f"تم إنشاء النسخة: {path.name}" if path else "مفيش بيانات للنسخ.")
        except OSError as exc:
            messages.error(request, f"فشل النسخ الاحتياطي: {exc}")
        return redirect("backups")
    return render(request, "backups.html", {"cfg": cfg, "files": bk.list_backups()[:20]})


def _restore_from_page(request, cfg):
    tmp = None
    try:
        upload = request.FILES.get("file")
        name = request.POST.get("name", "")
        if upload:
            tmp = src = _write_upload(upload, cfg["data_dir"])
        elif re.fullmatch(r"nerotech-[\w\-]+\.sqlite3", name) and (Path(cfg["backup_dir"]) / name).is_file():
            src = Path(cfg["backup_dir"]) / name
        else:
            raise bk.RestoreError("اختار ملف نسخة احتياطية.")
        bk.validate_backup(src)
        bk.make_backup(prefix="nerotech-before-restore")  # safety copy of what is there now
        connections.close_all()
        bk.restore_into(src, db_path(cfg))
        call_command("migrate", interactive=False, verbosity=0)
    except (bk.RestoreError, OSError) as exc:
        messages.error(request, str(exc) if isinstance(exc, bk.RestoreError) else f"فشل الاسترجاع: {exc}")
        return redirect("backups")
    finally:
        if tmp:
            tmp.unlink(missing_ok=True)
    logout(request)  # the restored accounts may differ from the current session
    messages.success(request, "تم استرجاع البيانات. سجّل الدخول من جديد.")
    return redirect("login")
