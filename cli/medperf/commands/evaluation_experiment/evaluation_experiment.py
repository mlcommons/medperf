import typer
from typing import Optional

import medperf.config as config
from medperf.decorators import clean_except
from medperf.entities.evaluation_experiment import EvaluationExperiment
from medperf.entities.experiment_result import ExperimentResult
from medperf.commands.list import EntityList
from medperf.commands.view import EntityView
from medperf.commands.evaluation_experiment.submit import SubmitEvaluationExperiment
from medperf.commands.evaluation_experiment.run import EvaluationExperimentExecution
import medperf.help_texts as help_texts

app = typer.Typer()


@app.command("ls")
@clean_except
def list(
    unregistered: bool = typer.Option(
        False, "--unregistered", help=help_texts.EvaluationExperiment.ls_unregistered
    ),
    mine: bool = typer.Option(
        False, "--mine", help=help_texts.EvaluationExperiment.ls_mine
    ),
    name: str = typer.Option(None, "--name", help=help_texts.Common.name_filter),
    owner: int = typer.Option(None, "--owner", help=help_texts.Common.owner_filter),
    is_valid: bool = typer.Option(
        None, "--valid/--invalid", help=help_texts.Common.valid_filter
    ),
):
    """List evaluation experiments"""
    EntityList.run(
        EvaluationExperiment,
        fields=["UID", "Name", "Description", "Registered"],
        unregistered=unregistered,
        mine_only=mine,
        name=name,
        owner=owner,
        is_valid=is_valid,
    )


@app.command("submit")
@clean_except
def submit(
    name: str = typer.Option(
        ..., "--name", "-n", help=help_texts.EvaluationExperiment.name
    ),
    description: str = typer.Option(
        "", "--description", "-d", help=help_texts.EvaluationExperiment.description
    ),
):
    """Submits a new evaluation experiment to the platform"""
    experiment_info = {
        "name": name,
        "description": description,
    }
    SubmitEvaluationExperiment.run(experiment_info)
    config.ui.print("✅ Done!")


@app.command("run")
@clean_except
def run(
    experiment_uid: int = typer.Option(
        ..., "--experiment", "-e", help=help_texts.EvaluationExperiment.uid
    ),
    data_uid: int = typer.Option(
        ..., "--data_uid", "-d", help=help_texts.EvaluationExperiment.data_uid
    ),
    model_uid: int = typer.Option(
        ..., "--model_uid", "-m", help=help_texts.EvaluationExperiment.model_uid
    ),
    evaluator_uid: int = typer.Option(
        ...,
        "--evaluator-container",
        "-c",
        help=help_texts.EvaluationExperiment.evaluator_container,
    ),
    ignore_model_errors: bool = typer.Option(
        False,
        "--ignore-model-errors",
        help=help_texts.Common.ignore_model_errors,
    ),
):
    """Runs a model and a metrics container on a public dataset within an evaluation experiment"""
    result = EvaluationExperimentExecution.run(
        experiment_uid,
        data_uid,
        model_uid,
        evaluator_uid,
        ignore_model_errors=ignore_model_errors,
    )
    config.ui.print(f"Result UID: {result.id}")
    config.ui.print("✅ Done!")


@app.command("results")
@clean_except
def results(
    experiment_uid: int = typer.Option(
        None, "--experiment", "-e", help=help_texts.EvaluationExperiment.uid
    ),
    mine: bool = typer.Option(
        False, "--mine", help=help_texts.EvaluationExperiment.results_mine
    ),
    model: int = typer.Option(
        None, "--model", "-m", help=help_texts.Result.model_filter
    ),
    dataset: int = typer.Option(
        None, "--dataset", "-d", help=help_texts.Result.dataset_filter
    ),
):
    """List evaluation experiments results"""
    EntityList.run(
        ExperimentResult,
        fields=[
            "UID",
            "Evaluation Experiment",
            "Model",
            "Dataset",
            "Metrics Container",
            "Finalized",
        ],
        mine_only=mine,
        evaluation_experiment=experiment_uid,
        model=model,
        dataset=dataset,
    )


@app.command("view")
@clean_except
def view(
    entity_id: Optional[int] = typer.Argument(
        None, help=help_texts.EvaluationExperiment.id
    ),
    format: str = typer.Option(
        "yaml",
        "-f",
        "--format",
        help=help_texts.Common.format,
    ),
    unregistered: bool = typer.Option(
        False,
        "--unregistered",
        help=help_texts.EvaluationExperiment.view_unregistered,
    ),
    mine: bool = typer.Option(
        False,
        "--mine",
        help=help_texts.EvaluationExperiment.view_mine,
    ),
    output: str = typer.Option(
        None,
        "--output",
        "-o",
        help=help_texts.Common.output,
    ),
):
    """Displays the information of one or more evaluation experiments"""
    EntityView.run(entity_id, EvaluationExperiment, format, unregistered, mine, output)
