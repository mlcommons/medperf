from django.http import Http404
from rest_framework.generics import GenericAPIView
from rest_framework.response import Response
from rest_framework import status
from drf_spectacular.utils import extend_schema

from .models import EvaluationExperiment, ExperimentResult
from .serializers import (
    EvaluationExperimentSerializer,
    ExperimentResultSerializer,
    ExperimentResultDetailSerializer,
)
from .permissions import IsAdmin, IsExperimentOwner, IsResultOwner
from utils.list_mixins import SearchableOrderingListMixin


class EvaluationExperimentList(SearchableOrderingListMixin, GenericAPIView):
    serializer_class = EvaluationExperimentSerializer
    queryset = ""
    filterset_fields = ("name", "owner", "is_valid")

    @extend_schema(operation_id="evaluation_experiments_retrieve_all")
    def get(self, request, format=None):
        """
        List all evaluation experiments
        """
        experiments = EvaluationExperiment.objects.all()
        experiments = self.filter_queryset(experiments)
        experiments = self.paginate_queryset(experiments)
        serializer = EvaluationExperimentSerializer(experiments, many=True)
        return self.get_paginated_response(serializer.data)

    def post(self, request, format=None):
        """
        Create a new evaluation experiment
        """
        serializer = EvaluationExperimentSerializer(data=request.data)
        if serializer.is_valid():
            serializer.save(owner=request.user)
            return Response(serializer.data, status=status.HTTP_201_CREATED)
        return Response(serializer.errors, status=status.HTTP_400_BAD_REQUEST)


class EvaluationExperimentDetail(GenericAPIView):
    serializer_class = EvaluationExperimentSerializer
    queryset = ""

    def get_permissions(self):
        if self.request.method == "PUT":
            self.permission_classes = [IsAdmin | IsExperimentOwner]
        elif self.request.method == "DELETE":
            self.permission_classes = [IsAdmin]
        return super(self.__class__, self).get_permissions()

    def get_object(self, pk):
        try:
            return EvaluationExperiment.objects.get(pk=pk)
        except EvaluationExperiment.DoesNotExist:
            raise Http404

    def get(self, request, pk, format=None):
        """
        Retrieve an evaluation experiment instance.
        """
        experiment = self.get_object(pk)
        serializer = EvaluationExperimentSerializer(experiment)
        return Response(serializer.data)

    def put(self, request, pk, format=None):
        """
        Update an evaluation experiment instance.
        """
        experiment = self.get_object(pk)
        serializer = EvaluationExperimentSerializer(
            experiment, data=request.data, partial=True
        )
        if serializer.is_valid():
            serializer.save()
            return Response(serializer.data)
        return Response(serializer.errors, status=status.HTTP_400_BAD_REQUEST)

    def delete(self, request, pk, format=None):
        """
        Delete an evaluation experiment instance.
        """
        experiment = self.get_object(pk)
        experiment.delete()
        return Response(status=status.HTTP_204_NO_CONTENT)


class EvaluationExperimentResultList(GenericAPIView):
    serializer_class = ExperimentResultSerializer
    queryset = ""
    filterset_fields = (
        "owner",
        "dataset",
        "model",
        "data_evaluator_mlcube",
        "is_valid",
    )

    def get_object(self, pk):
        try:
            return EvaluationExperiment.objects.get(pk=pk)
        except EvaluationExperiment.DoesNotExist:
            raise Http404

    def get(self, request, pk, format=None):
        """
        Retrieve results of an evaluation experiment instance.
        """
        experiment = self.get_object(pk)
        results = experiment.results.all()
        results = self.filter_queryset(results)
        results = self.paginate_queryset(results)
        serializer = ExperimentResultSerializer(results, many=True)
        return self.get_paginated_response(serializer.data)


class ExperimentResultList(GenericAPIView):
    serializer_class = ExperimentResultSerializer
    queryset = ""
    filterset_fields = (
        "name",
        "owner",
        "evaluation_experiment",
        "dataset",
        "model",
        "data_evaluator_mlcube",
        "is_valid",
    )

    def get_permissions(self):
        if self.request.method == "POST":
            self.permission_classes = [IsAdmin | IsExperimentOwner]
        return super(self.__class__, self).get_permissions()

    @extend_schema(operation_id="experiment_results_retrieve_all")
    def get(self, request, format=None):
        """
        List all evaluation experiments results
        """
        results = ExperimentResult.objects.all()
        results = self.filter_queryset(results)
        results = self.paginate_queryset(results)
        serializer = ExperimentResultSerializer(results, many=True)
        return self.get_paginated_response(serializer.data)

    def post(self, request, format=None):
        """
        Creates a new evaluation experiment result
        """
        serializer = ExperimentResultSerializer(data=request.data)
        if serializer.is_valid():
            serializer.save(owner=request.user)
            return Response(serializer.data, status=status.HTTP_201_CREATED)
        return Response(serializer.errors, status=status.HTTP_400_BAD_REQUEST)


class ExperimentResultDetail(GenericAPIView):
    serializer_class = ExperimentResultDetailSerializer
    queryset = ""

    def get_permissions(self):
        if self.request.method == "PUT":
            self.permission_classes = [IsAdmin | IsResultOwner]
        elif self.request.method == "DELETE":
            self.permission_classes = [IsAdmin]
        return super(self.__class__, self).get_permissions()

    def get_object(self, pk):
        try:
            return ExperimentResult.objects.get(pk=pk)
        except ExperimentResult.DoesNotExist:
            raise Http404

    def get(self, request, pk, format=None):
        """
        Retrieve an evaluation experiment result instance.
        """
        result = self.get_object(pk)
        serializer = ExperimentResultDetailSerializer(result)
        return Response(serializer.data)

    def put(self, request, pk, format=None):
        """
        Update an evaluation experiment result instance.
        """
        result = self.get_object(pk)
        serializer = ExperimentResultDetailSerializer(
            result, data=request.data, partial=True
        )
        if serializer.is_valid():
            serializer.save()
            return Response(serializer.data)
        return Response(serializer.errors, status=status.HTTP_400_BAD_REQUEST)

    def delete(self, request, pk, format=None):
        """
        Delete an evaluation experiment result instance.
        """
        result = self.get_object(pk)
        result.delete()
        return Response(status=status.HTTP_204_NO_CONTENT)
