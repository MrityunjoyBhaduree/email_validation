from rest_framework import serializers

from .models import EmailValidation


class ValidateEmailRequestSerializer(serializers.Serializer):
    # Deliberately CharField, not EmailField: DRF's EmailField would reject
    # malformed input with a 400 before it ever reaches our own syntax
    # checker, but "syntactically invalid" is a normal *result* this API
    # returns (syntax_valid=false, score=0), not a client error. 320 = RFC
    # 5321/5322 max total address length (64 local-part + '@' + 255 domain).
    email = serializers.CharField(max_length=320, allow_blank=False, trim_whitespace=True)


class EmailValidationResultSerializer(serializers.ModelSerializer):
    class Meta:
        model = EmailValidation
        fields = [
            "id",
            "email",
            "domain",
            "syntax_valid",
            "mx_found",
            "smtp_valid",
            "smtp_response_code",
            "disposable",
            "free_provider",
            "role_account",
            "catch_all",
            "spam_trap",
            "score",
            "status",
            "source",
            "created_at",
        ]
        read_only_fields = fields
