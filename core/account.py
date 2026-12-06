"""Password reset with a recovery code, and the "my account" page."""
from datetime import timedelta

from django.contrib import messages
from django.contrib.auth import get_user_model, update_session_auth_hash
from django.contrib.auth.decorators import login_required
from django.contrib.auth.hashers import check_password, make_password
from django.shortcuts import redirect, render
from django.urls import reverse
from django.utils import timezone

from .forms import ChangePasswordForm, ResetForm
from .models import RecoveryKey
from .recovery import LOCK_MINUTES, MAX_FAILS, new_code, normalize

User = get_user_model()
GENERIC_FAIL = "اسم المستخدم أو رمز الاسترجاع غير صحيح."


def issue_code(user):
    """Create (or replace) the user's recovery code. The plain code is returned once only."""
    code = new_code()
    RecoveryKey.objects.update_or_create(user=user, defaults={
        "code_hash": make_password(normalize(code)), "failed": 0, "locked_until": None,
        "created_at": timezone.now()})
    return code


def code_page(request, code, username, title, next_url, next_label):
    return render(request, "recovery_code.html", {
        "code": code, "username": username, "title": title, "next": next_url, "next_label": next_label,
        "layout": "layout_app.html" if request.user.is_authenticated else "layout_plain.html"})


def try_reset(username, code, new_password):
    """-> (new recovery code, None) on success or (None, error message)."""
    user = User.objects.filter(username__iexact=username.strip(), is_active=True).first()
    key = RecoveryKey.objects.filter(user=user).first() if user else None
    if key is None:
        return None, GENERIC_FAIL
    now = timezone.now()
    if key.locked_until and key.locked_until > now:
        minutes = int((key.locked_until - now).total_seconds() // 60) + 1
        return None, f"المحاولات اتوقفت مؤقتاً. حاول بعد {minutes} دقيقة."
    if not check_password(normalize(code), key.code_hash):
        key.failed += 1
        if key.failed >= MAX_FAILS:
            key.failed, key.locked_until = 0, now + timedelta(minutes=LOCK_MINUTES)
        key.save(update_fields=["failed", "locked_until"])
        return None, GENERIC_FAIL
    user.set_password(new_password)
    user.save(update_fields=["password"])
    return issue_code(user), None  # the used code is replaced right away


def password_reset(request):
    form = ResetForm(request.POST or None)
    if request.method == "POST" and form.is_valid():
        d = form.cleaned_data
        code, error = try_reset(d["username"], d["code"], d["password"])
        if error:
            form.add_error(None, error)
        else:
            return code_page(request, code, d["username"].strip(), "تم تغيير كلمة المرور",
                             reverse("login"), "تسجيل الدخول")
    return render(request, "reset.html", {"form": form})


@login_required
def account(request):
    form = ChangePasswordForm(request.user)
    if request.method == "POST":
        if request.POST.get("action") == "code":
            code = issue_code(request.user)
            return code_page(request, code, request.user.username, "رمز الاسترجاع الجديد",
                             reverse("account"), "رجوع")
        form = ChangePasswordForm(request.user, request.POST)
        if form.is_valid():
            request.user.set_password(form.cleaned_data["new"])
            request.user.save(update_fields=["password"])
            update_session_auth_hash(request, request.user)  # keep this session signed in
            messages.success(request, "تم تغيير كلمة المرور.")
            return redirect("account")
    return render(request, "account.html", {
        "form": form, "has_code": RecoveryKey.objects.filter(user=request.user).exists()})
