import logging

from drf_spectacular.utils import extend_schema
from rest_framework import status
from rest_framework.generics import GenericAPIView
from rest_framework.response import Response

from .models import EmailValidation
from .serializers import EmailValidationResultSerializer, ValidateEmailRequestSerializer
from .services import validate_email_address

logger = logging.getLogger(__name__)


class ValidateEmailView(GenericAPIView):
    """POST /api/validate/ — synchronous single-address validation.

    Runs the full check pipeline inline (syntax/DNS/SMTP/disposable/free/
    role/catch-all/scoring) and persists the result. Single validations stay
    synchronous by design — see the architecture notes; batch jobs are the
    async path via Celery.
    """

    serializer_class = EmailValidationResultSerializer
    throttle_scope = "validate"

    @extend_schema(
        tags=["Validation"],
        summary="Validate a single email address",
        description=(
            "Runs syntax, DNS, SMTP, disposable/free/role/catch-all checks synchronously "
            "and returns a 0-100 deliverability score. A syntactically invalid address is "
            "a normal result (syntax_valid=false, score=0), not a 400 — only a malformed "
            "request body (missing/blank `email`) is rejected as a client error."
        ),
        request=ValidateEmailRequestSerializer,
        responses={200: EmailValidationResultSerializer},
    )
    def post(self, request, *args, **kwargs):
        request_serializer = ValidateEmailRequestSerializer(data=request.data)
        request_serializer.is_valid(raise_exception=True)
        raw_email = request_serializer.validated_data["email"]

        result = validate_email_address(raw_email)

        instance = EmailValidation.objects.create(
            user=request.user,
            email=result.email,
            domain=result.domain,
            syntax_valid=result.syntax_valid,
            mx_found=result.mx_found,
            smtp_valid=result.smtp_valid,
            smtp_response_code=result.smtp_response_code,
            disposable=result.disposable,
            free_provider=result.free_provider,
            role_account=result.role_account,
            catch_all=result.catch_all,
            spam_trap=result.spam_trap,
            score=result.score,
            status=result.status,
            source=EmailValidation.Source.API,
        )

        response_serializer = self.get_serializer(instance)
        return Response(response_serializer.data, status=status.HTTP_200_OK)
