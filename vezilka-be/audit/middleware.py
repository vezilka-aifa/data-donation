import uuid


class RequestIdMiddleware:
    """Attach a per-request UUID to `request.audit_request_id`.

    If the request comes in with an `X-Request-ID` header (e.g. set by a
    front-end proxy or load balancer), we propagate it. Otherwise we
    generate a fresh `uuid4().hex`. The same value is echoed back on the
    response so clients can correlate a server-side trace with what they
    saw in the browser.
    """

    REQUEST_HEADER = "HTTP_X_REQUEST_ID"
    RESPONSE_HEADER = "X-Request-ID"

    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        rid = request.META.get(self.REQUEST_HEADER) or uuid.uuid4().hex
        request.audit_request_id = rid
        response = self.get_response(request)
        # Defensive: some flows (e.g. StreamingResponse already started)
        # may not allow header mutation; ignore silently in that case.
        try:
            response[self.RESPONSE_HEADER] = rid
        except Exception:
            pass
        return response
