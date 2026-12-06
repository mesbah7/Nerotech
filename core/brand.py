from django.conf import settings
from django.http import FileResponse, Http404

FILES = {"logo.png": "nero-logo.png", "logo-wide.png": "nero-logo-wide.png"}


def brand(request, name):
    filename = FILES.get(name)
    if filename is None:
        raise Http404
    response = FileResponse(open(settings.BASE_DIR / "assets" / filename, "rb"), content_type="image/png")
    response["Cache-Control"] = "public, max-age=86400"
    return response
