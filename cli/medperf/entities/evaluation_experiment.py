import medperf.config as config
from medperf.entities.interface import Entity
from medperf.entities.schemas import EvaluationExperimentSchema
from medperf.account_management import get_medperf_user_data
from medperf.entities.utils import handle_validation_error


class EvaluationExperiment(Entity):
    """
    Class representing an Evaluation Experiment

    An evaluation experiment groups evaluations of models on public
    datasets. Unlike benchmarks, it has no associations: its owner
    picks a public dataset, a model and a metrics container for each run.
    """

    @staticmethod
    def get_type():
        return "evaluation experiment"

    @staticmethod
    def get_storage_path():
        return config.evaluation_experiments_folder

    @staticmethod
    def get_comms_retriever():
        return config.comms.get_evaluation_experiment

    @staticmethod
    def get_metadata_filename():
        return config.evaluation_experiment_file

    @staticmethod
    def get_comms_uploader():
        return config.comms.upload_evaluation_experiment

    @staticmethod
    def get_comms_counter():
        return config.comms.get_evaluation_experiments_count

    @handle_validation_error
    def __init__(self, **kwargs):
        """Creates a new evaluation experiment instance"""
        self._model = EvaluationExperimentSchema(**kwargs)
        super().__init__()
        self.description = self._model.description
        self.metadata = self._model.metadata
        self.user_metadata = self._model.user_metadata

    @property
    def local_id(self):
        return self.name

    @staticmethod
    def remote_prefilter(filters: dict) -> callable:
        """Applies filtering logic that must be done before retrieving remote entities

        Args:
            filters (dict): filters to apply

        Returns:
            callable: A function for retrieving remote entities with the applied prefilters
        """
        comms_fn = config.comms.get_evaluation_experiments
        if "owner" in filters and filters["owner"] == get_medperf_user_data()["id"]:
            comms_fn = config.comms.get_user_evaluation_experiments
        return comms_fn

    def display_dict(self):
        return {
            "UID": self.identifier,
            "Name": self.name,
            "Description": self.description,
            "Created At": self.created_at,
            "Registered": self.is_registered,
        }
