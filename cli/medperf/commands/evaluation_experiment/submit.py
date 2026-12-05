import medperf.config as config
from medperf.entities.evaluation_experiment import EvaluationExperiment


class SubmitEvaluationExperiment:
    @classmethod
    def run(cls, experiment_info: dict):
        """Submits a new evaluation experiment to the medperf platform
        Args:
            experiment_info (dict): evaluation experiment information
                expected keys:
                    name (str): evaluation experiment name
                    description (str): evaluation experiment description
        """
        ui = config.ui
        submission = cls(experiment_info)

        with ui.interactive():
            ui.text = "Submitting Evaluation Experiment to MedPerf"
            updated_body = submission.submit()
        ui.print("Uploaded")
        submission.write(updated_body)
        return submission.experiment.id

    def __init__(self, experiment_info: dict):
        self.experiment = EvaluationExperiment(**experiment_info)

    def submit(self):
        updated_body = self.experiment.upload()
        return updated_body

    def write(self, updated_body):
        self.experiment = EvaluationExperiment(**updated_body)
        self.experiment.write()
