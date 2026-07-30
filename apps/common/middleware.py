import uuid

from .logging import bind_request_id, reset_request_id

REQUEST_ID_HEADER = "X-Request-ID"
_MAX_INCOMING_ID_LENGTH = 128


class RequestIDMiddleware:
    """Gives every request a correlation id: reuses an inbound X-Request-ID
    header if the caller sent one (so a request can be traced end-to-end
    across services), otherwise generates a uuid4. Echoed back on the
    response and stamped onto every log line emitted while handling the
    request — see apps/common/logging.py.
    """

    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        incoming = request.META.get("HTTP_X_REQUEST_ID", "").strip()
        request_id = incoming[:_MAX_INCOMING_ID_LENGTH] or str(uuid.uuid4())

        request.request_id = request_id
        token = bind_request_id(request_id)
        try:
            response = self.get_response(request)
        finally:
            reset_request_id(token)

        response[REQUEST_ID_HEADER] = request_id
        return response
