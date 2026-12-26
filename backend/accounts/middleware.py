"""
Minimal request-level audit hook. This intentionally does NOT try to log
every GET request (too noisy); it only stamps the request with the
client IP so views/serializers can attach it to explicit AuditLog writes
via `request._audit_ip`. Fine-grained logging (e.g. "violation reviewed")
happens explicitly in the relevant view, not here.
"""


class AuditLogMiddleware:
    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        request._audit_ip = self._get_client_ip(request)
        return self.get_response(request)

    @staticmethod
    def _get_client_ip(request):
        forwarded_for = request.META.get("HTTP_X_FORWARDED_FOR")
        if forwarded_for:
            return forwarded_for.split(",")[0].strip()
        return request.META.get("REMOTE_ADDR")
