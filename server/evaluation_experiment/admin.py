from django.contrib import admin

from .models import EvaluationExperiment, ExperimentResult


class EvaluationExperimentAdmin(admin.ModelAdmin):
    list_display = [field.name for field in EvaluationExperiment._meta.fields]


class ExperimentResultAdmin(admin.ModelAdmin):
    list_display = [field.name for field in ExperimentResult._meta.fields]


admin.site.register(EvaluationExperiment, EvaluationExperimentAdmin)
admin.site.register(ExperimentResult, ExperimentResultAdmin)
