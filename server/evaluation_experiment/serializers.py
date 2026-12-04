from django.utils import timezone
from rest_framework import serializers

from .models import EvaluationExperiment, ExperimentResult


class EvaluationExperimentSerializer(serializers.ModelSerializer):
    class Meta:
        model = EvaluationExperiment
        fields = "__all__"
        read_only_fields = ["owner"]


class ExperimentResultSerializer(serializers.ModelSerializer):
    class Meta:
        model = ExperimentResult
        fields = "__all__"
        read_only_fields = ["owner", "finalized_at", "finalized"]

    def validate(self, data):
        dataset = data["dataset"]
        if not dataset.is_public:
            raise serializers.ValidationError(
                "Evaluation experiments can only run on public datasets"
            )
        if dataset.state != "OPERATION":
            raise serializers.ValidationError("Dataset must be operational")
        return data


class ExperimentResultDetailSerializer(serializers.ModelSerializer):
    class Meta:
        model = ExperimentResult
        fields = "__all__"
        read_only_fields = [
            "owner",
            "finalized_at",
            "finalized",
            "evaluation_experiment",
            "dataset",
            "model",
            "data_evaluator_mlcube",
        ]

    def validate(self, data):
        if self.instance.finalized:
            raise serializers.ValidationError(
                "User cannot update a result object after it's been finalized."
            )
        return data

    def update(self, instance, validated_data):
        if "results" in validated_data:
            validated_data["finalized"] = True
            validated_data["finalized_at"] = timezone.now()
        return super().update(instance, validated_data)
