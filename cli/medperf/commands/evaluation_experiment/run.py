from medperf import config
from medperf.account_management import get_medperf_user_data
from medperf.commands.execution.execution_flow import ExecutionFlow
from medperf.entities.cube import Cube
from medperf.entities.dataset import Dataset
from medperf.entities.evaluation_experiment import EvaluationExperiment
from medperf.entities.experiment_result import ExperimentResult
from medperf.entities.model import Model
from medperf.exceptions import InvalidArgumentError


class EvaluationExperimentExecution:
    @classmethod
    def run(
        cls,
        experiment_uid: int,
        data_uid: int,
        model_uid: int,
        evaluator_uid: int,
        ignore_model_errors=False,
    ) -> ExperimentResult:
        """Runs a model and a metrics container on a public dataset within an
        evaluation experiment, and uploads the obtained results.

        Args:
            experiment_uid (int): UID of the evaluation experiment
            data_uid (int): UID of the public dataset
            model_uid (int): UID of the model to evaluate
            evaluator_uid (int): UID of the metrics container
        """
        execution = cls(
            experiment_uid, data_uid, model_uid, evaluator_uid, ignore_model_errors
        )
        with execution.ui.interactive():
            execution.prepare()
        execution.validate()
        with execution.ui.interactive():
            execution.download_evaluator()
            execution.download_data()
        execution.create_result()
        with execution.ui.interactive():
            execution.run_experiment()
        execution.submit_results()
        return execution.result

    def __init__(
        self,
        experiment_uid: int,
        data_uid: int,
        model_uid: int,
        evaluator_uid: int,
        ignore_model_errors=False,
    ):
        self.experiment_uid = experiment_uid
        self.data_uid = data_uid
        self.model_uid = model_uid
        self.evaluator_uid = evaluator_uid
        self.ignore_model_errors = ignore_model_errors
        self.ui = config.ui

    def prepare(self):
        self.experiment = EvaluationExperiment.get(self.experiment_uid)
        self.ui.print(f"Evaluation Experiment: {self.experiment.name}")
        self.dataset = Dataset.get(self.data_uid)
        self.model = Model.get(self.model_uid)
        self.evaluator = Cube.get(self.evaluator_uid)

    def validate(self):
        user_id = get_medperf_user_data()["id"]
        if self.experiment.owner != user_id:
            raise InvalidArgumentError(
                "Only the evaluation experiment owner can run evaluations in it."
            )

        if not self.dataset.is_public:
            raise InvalidArgumentError(
                "Evaluation experiments can only run on public datasets."
            )

        if not self.dataset.is_operational():
            raise InvalidArgumentError("The provided dataset is not operational.")

        if self.model.requires_cc() and self.model.owner != user_id:
            raise InvalidArgumentError(
                "Models that require confidential computing are not supported"
                " in evaluation experiments yet."
            )

        # Decryption keys are only shared through benchmark associations
        if self.model.is_encrypted():
            raise InvalidArgumentError(
                "Encrypted models are not supported in evaluation experiments yet."
            )

        if self.evaluator.is_encrypted():
            raise InvalidArgumentError(
                "Encrypted metrics containers are not supported"
                " in evaluation experiments yet."
            )

    def download_evaluator(self):
        self.ui.text = f"Retrieving Metrics container '{self.evaluator.name}'"
        self.evaluator.download_run_files()
        self.ui.print(f"> Metrics Container '{self.evaluator.name}' download complete")

    def download_data(self):
        self.ui.text = f"Downloading public dataset '{self.dataset.name}'"
        self.dataset.download_public_data()
        self.ui.print(f"> Public dataset '{self.dataset.name}' is ready")

    def create_result(self):
        result = ExperimentResult(
            name=self.__result_name(),
            evaluation_experiment=self.experiment_uid,
            dataset=self.data_uid,
            model=self.model_uid,
            data_evaluator_mlcube=self.evaluator_uid,
        )
        updated_result_dict = result.upload()
        self.result = ExperimentResult(**updated_result_dict)
        self.result.write()

    def __result_name(self):
        return (
            f"x{self.experiment_uid}m{self.model_uid}"
            f"d{self.data_uid}e{self.evaluator_uid}"
        )

    def run_experiment(self):
        self.ui.text = f"Retrieving model '{self.model.name}'"
        execution_summary = ExecutionFlow.run(
            benchmark_id=None,
            dataset=self.dataset,
            model=self.model,
            evaluator=self.evaluator,
            execution=self.result,
            ignore_model_errors=self.ignore_model_errors,
        )
        self.results = execution_summary["results"]
        self.partial = execution_summary["partial"]
        self.result.mark_as_executed()
        self.result.save_results(self.results)

    def submit_results(self):
        body = {
            "results": self.results,
            "metadata": {**self.result.metadata, "partial": self.partial},
        }
        config.comms.update_experiment_result(self.result.id, body)
        # this will do a .write with the new dictionary
        self.result = ExperimentResult.get(self.result.id)
