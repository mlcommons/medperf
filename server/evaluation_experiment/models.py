from django.db import models
from django.contrib.auth import get_user_model

User = get_user_model()


class EvaluationExperiment(models.Model):
    name = models.CharField(max_length=128, unique=True)
    description = models.CharField(max_length=256, blank=True)
    owner = models.ForeignKey(User, on_delete=models.PROTECT)
    is_valid = models.BooleanField(default=True)
    metadata = models.JSONField(default=dict, blank=True, null=True)
    user_metadata = models.JSONField(default=dict, blank=True, null=True)
    created_at = models.DateTimeField(auto_now_add=True)
    modified_at = models.DateTimeField(auto_now=True)

    def __str__(self):
        return self.name

    class Meta:
        ordering = ["modified_at"]


class ExperimentResult(models.Model):
    name = models.CharField(max_length=128, blank=True)
    owner = models.ForeignKey(User, on_delete=models.PROTECT)
    evaluation_experiment = models.ForeignKey(
        EvaluationExperiment, on_delete=models.CASCADE, related_name="results"
    )
    dataset = models.ForeignKey(
        "dataset.Dataset", on_delete=models.PROTECT, related_name="experiment_results"
    )
    model = models.ForeignKey(
        "model.Model", on_delete=models.PROTECT, related_name="experiment_results"
    )
    data_evaluator_mlcube = models.ForeignKey(
        "mlcube.MlCube", on_delete=models.PROTECT, related_name="experiment_results"
    )
    results = models.JSONField(default=dict)
    finalized = models.BooleanField(default=False)
    metadata = models.JSONField(default=dict)
    user_metadata = models.JSONField(default=dict)
    is_valid = models.BooleanField(default=True)
    model_report = models.JSONField(default=dict, blank=True, null=True)
    evaluation_report = models.JSONField(default=dict, blank=True, null=True)
    finalized_at = models.DateTimeField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    modified_at = models.DateTimeField(auto_now=True)

    def __str__(self):
        return self.name

    class Meta:
        ordering = ["modified_at"]
