from django.urls import path
from . import views

app_name = "EvaluationExperiment"

urlpatterns = [
    path("", views.EvaluationExperimentList.as_view()),
    path("<int:pk>/", views.EvaluationExperimentDetail.as_view()),
    path("<int:pk>/results/", views.EvaluationExperimentResultList.as_view()),
    path("results/", views.ExperimentResultList.as_view()),
    path("results/<int:pk>/", views.ExperimentResultDetail.as_view()),
]
