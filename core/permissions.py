from functools import wraps

from django.contrib.auth.decorators import login_required
from django.shortcuts import render


def perm_required(codename):
    """Login + a specific permission, e.g. perm_required("users_view")."""

    def decorator(view):
        @login_required
        @wraps(view)
        def wrapper(request, *args, **kwargs):
            if not request.user.has_perm(f"core.{codename}"):
                return render(request, "403.html", status=403)
            return view(request, *args, **kwargs)

        return wrapper

    return decorator
