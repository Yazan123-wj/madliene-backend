from rest_framework import serializers

from apps.inquiries.models import Inquiry

MAX_DETAILS = 12
MAX_DETAIL_KEY = 40
MAX_DETAIL_VALUE = 500


class InquiryCreateSerializer(serializers.ModelSerializer):
    class Meta:
        model = Inquiry
        fields = ["kind", "full_name", "email", "phone", "company", "city", "message", "details"]
        extra_kwargs = {"message": {"max_length": 4000}}

    def validate_email(self, value):
        return value.lower()

    def validate_details(self, value):
        if not isinstance(value, dict):
            raise serializers.ValidationError("Details must be a set of named answers.")
        if len(value) > MAX_DETAILS:
            raise serializers.ValidationError("Too many answers were sent.")
        cleaned = {}
        for key, answer in value.items():
            if not isinstance(key, str) or not isinstance(answer, str):
                raise serializers.ValidationError("Each answer must be text.")
            key = key.strip()
            answer = answer.strip()
            if not key or len(key) > MAX_DETAIL_KEY or len(answer) > MAX_DETAIL_VALUE:
                raise serializers.ValidationError("One of the answers is too long.")
            if answer:
                cleaned[key] = answer
        return cleaned


class InquirySerializer(serializers.ModelSerializer):
    class Meta:
        model = Inquiry
        fields = [
            "id",
            "kind",
            "full_name",
            "email",
            "phone",
            "company",
            "city",
            "message",
            "details",
            "status",
            "created_at",
        ]
