from django.shortcuts import redirect

from .config import db_path, load_config


class SetupRequiredMiddleware:
    """Send every request to the setup wizard until a data folder exists."""

    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        if not request.path.startswith(("/setup/", "/brand/")):
            cfg = load_config()
            if not (cfg.get("data_dir") and db_path(cfg).exists()):
                return redirect("setup")
        return self.get_response(request)
