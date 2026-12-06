import json

from django.http import JsonResponse

from . import fsbrowse
from .config import db_path, load_config

LOCAL = {"127.0.0.1", "::1"}


def _allowed(request):
    """Only from the server PC itself, and only during setup/restore or for an administrator."""
    if request.META.get("REMOTE_ADDR") not in LOCAL:
        return False
    cfg = load_config()
    setup_mode = not (cfg.get("data_dir") and db_path(cfg).exists())
    admin = request.user.is_authenticated and request.user.has_perm("core.settings_change")
    return setup_mode or admin


def browse(request):
    if not _allowed(request):
        return JsonResponse({"error": "denied"}, status=403)
    try:
        if request.method == "POST":  # create a folder
            body = json.loads(request.body or "{}")
            return JsonResponse({"path": fsbrowse.make_dir(body.get("path", ""), body.get("name", ""))})
        return JsonResponse(fsbrowse.list_dirs(request.GET.get("path", "")))
    except ValueError as exc:
        return JsonResponse({"error": str(exc)}, status=400)
    except OSError:
        return JsonResponse({"error": "المجلد ده مش متاح للقراءة."}, status=400)
