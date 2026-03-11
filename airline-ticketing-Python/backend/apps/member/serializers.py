from __future__ import annotations

from rest_framework import serializers

from apps.member.models import Passenger, PassengerType


class SendCodeSerializer(serializers.Serializer):
    mobile = serializers.CharField(max_length=32)


class LoginSerializer(serializers.Serializer):
    mobile = serializers.CharField(max_length=32)
    code = serializers.CharField(max_length=16)


class PassengerSaveSerializer(serializers.ModelSerializer):
    id = serializers.IntegerField(required=False, allow_null=True)
    passenger_type = serializers.ChoiceField(choices=PassengerType.choices, required=False)

    class Meta:
        model = Passenger
        fields = ["id", "name", "id_card", "passenger_type"]


class PassengerRespSerializer(serializers.ModelSerializer):
    class Meta:
        model = Passenger
        fields = ["id", "name", "id_card", "passenger_type"]
