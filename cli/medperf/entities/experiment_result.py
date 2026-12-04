import os
from medperf.entities.interface import Entity
from medperf.entities.schemas import ExperimentResultSchema
import medperf.config as config
from medperf.account_management import get_medperf_user_data
import yaml
from medperf.entities.utils import handle_validation_error


class ExperimentResult(Entity):
    """
    Class representing an Evaluation Experiment Result

    Experiment results are obtained after running a model and a metrics
    container on a public dataset within an evaluation experiment.
    They contain the components involved in obtaining the metrics, as well
    as the metrics themselves.
    """

    @staticmethod
    def get_type():
        return "experiment result"

    @staticmethod
    def get_storage_path():
        return config.experiment_results_folder

    @staticmethod
    def get_comms_retriever():
        return config.comms.get_experiment_result

    @staticmethod
    def get_metadata_filename():
        return config.experiment_result_info_file

    @staticmethod
    def get_comms_uploader():
        return config.comms.upload_experiment_result

    @staticmethod
    def get_comms_updater():
        return config.comms.update_experiment_result

    @handle_validation_error
    def __init__(self, **kwargs):
        """Creates a new experiment result instance"""
        self._model = ExperimentResultSchema(**kwargs)
        super().__init__()
        self.evaluation_experiment = self._model.evaluation_experiment
        self.model = self._model.model
        self.dataset = self._model.dataset
        self.data_evaluator_mlcube = self._model.data_evaluator_mlcube
        self.results = self._model.results
        self.metadata = self._model.metadata
        self.user_metadata = self._model.user_metadata
        self.model_report = self._model.model_report
        self.evaluation_report = self._model.evaluation_report
        self.finalized = self._model.finalized
        self.finalized_at = self._model.finalized_at

        self._set_helper_attributes()

    def _set_helper_attributes(self):
        self.results_path = os.path.join(self.path, config.results_filename)
        self.local_outputs_path = os.path.join(self.path, config.local_metrics_outputs)
        # Keep the outputs separate from the benchmark executions' outputs
        # since IDs of executions and experiment results may overlap
        self.predictions_path = os.path.join(
            config.predictions_folder, "experiment_results", str(self.id)
        )
        self.script_results_path = os.path.join(
            config.script_result_folder, "experiment_results", str(self.id)
        )

    @property
    def local_id(self):
        return self.name

    def is_executed(self):
        flag_file = os.path.join(self.path, config.executed_flag)
        return os.path.exists(flag_file)

    def mark_as_executed(self):
        flag_file = os.path.join(self.path, config.executed_flag)
        with open(flag_file, "w"):
            pass

    def save_results(self, results):
        with open(self.results_path, "w") as f:
            yaml.safe_dump(results, f)

    def read_results(self):
        if self.finalized:
            return self.results
        if not os.path.exists(self.results_path):
            return {}
        with open(self.results_path) as f:
            results = yaml.safe_load(f)
        return results

    @staticmethod
    def remote_prefilter(filters: dict) -> callable:
        """Applies filtering logic that must be done before retrieving remote entities

        Args:
            filters (dict): filters to apply

        Returns:
            callable: A function for retrieving remote entities with the applied prefilters
        """
        comms_fn = config.comms.get_experiment_results
        if "owner" in filters and filters["owner"] == get_medperf_user_data()["id"]:
            comms_fn = config.comms.get_user_experiment_results
            del filters["owner"]
        elif (
            "evaluation_experiment" in filters
            and filters["evaluation_experiment"] is not None
        ):
            experiment_id = filters["evaluation_experiment"]
            del filters["evaluation_experiment"]

            def get_evaluation_experiment_results(*args, **kwargs):
                return config.comms.get_evaluation_experiment_results(
                    experiment_id, *args, **kwargs
                )

            comms_fn = get_evaluation_experiment_results

        return comms_fn

    def display_dict(self):
        return {
            "UID": self.identifier,
            "Name": self.name,
            "Evaluation Experiment": self.evaluation_experiment,
            "Model": self.model,
            "Dataset": self.dataset,
            "Metrics Container": self.data_evaluator_mlcube,
            "Executed": self.is_executed(),
            "Created At": self.created_at,
            "Registered": self.is_registered,
            "Finalized": self.finalized,
        }
