from rest_framework.permissions import BasePermission
from .models import EvaluationExperiment, ExperimentResult


class IsAdmin(BasePermission):
    def has_permission(self, request, view):
        return request.user.is_superuser


class IsExperimentOwner(BasePermission):
    def get_object(self, pk):
        try:
            return EvaluationExperiment.objects.get(pk=pk)
        except EvaluationExperiment.DoesNotExist:
            return None

    def has_permission(self, request, view):
        if request.method == "POST":
            pk = request.data.get("evaluation_experiment", None)
        else:
            pk = view.kwargs.get("pk", None)
        if not pk:
            return False
        experiment = self.get_object(pk)
        if not experiment:
            return False
        if experiment.owner.id == request.user.id:
            return True
        else:
            return False


class IsResultOwner(BasePermission):
    def get_object(self, pk):
        try:
            return ExperimentResult.objects.get(pk=pk)
        except ExperimentResult.DoesNotExist:
            return None

    def has_permission(self, request, view):
        pk = view.kwargs.get("pk", None)
        if not pk:
            return False
        result = self.get_object(pk)
        if not result:
            return False
        if result.owner.id == request.user.id:
            return True
        else:
            return False
