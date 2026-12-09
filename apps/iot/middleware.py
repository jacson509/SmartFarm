from django.conf import settings
from django.http import HttpResponseForbidden, JsonResponse
from django.shortcuts import redirect

from apps.iot.transport import request_mode


class ProtectedProfile:
    public = {
        "accounts:login", "accounts:logout", "accounts:token-create",
        "accounts:current-user", "accounts:token-revoke",
        "iot:health", "iot:pair", "iot:heartbeat", "iot:measurements", "iot:next", "iot:ack",
        "iot:ota-offer", "iot:ota-image", "iot:ota-progress",
        "iot:manual", "iot:access-renew", "iot:access-revoke", "iot:devices", "iot:device-add", "iot:device-detail",
        "iot:device-manage", "iot:device-command",
    }

    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        return self.get_response(request)

    def process_view(self, request, view, args, kwargs):
        if not settings.SMARTFARM_PROTECTED:
            return None
        api = request.path.startswith("/api/")
        if request_mode(request) is None:
            if api:
                return JsonResponse({"detail": "Connexion HTTPS requise."}, status=403)
            return HttpResponseForbidden("Connexion HTTPS requise.")
        route = request.resolver_match.view_name
        if route in self.public or request.user.is_superuser:
            return None
        if api:
            return JsonResponse({"detail": "Accès non autorisé."}, status=403)
        return redirect("iot:devices")


def profile_context(request):
    return {"protected_profile": settings.SMARTFARM_PROTECTED}
