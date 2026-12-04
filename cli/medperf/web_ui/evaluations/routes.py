import logging

from fastapi import APIRouter, Depends, Form
from fastapi.responses import HTMLResponse, JSONResponse
from fastapi import Request
from typing import Optional

from medperf.commands.evaluation_experiment.run import EvaluationExperimentExecution
from medperf.commands.evaluation_experiment.submit import SubmitEvaluationExperiment
from medperf.entities.cube import Cube
from medperf.entities.dataset import Dataset
from medperf.entities.evaluation_experiment import EvaluationExperiment
from medperf.entities.experiment_result import ExperimentResult
from medperf.entities.model import Model
from medperf.account_management import get_medperf_user_data
from medperf.web_ui.common import (
    check_user_api,
    UITask,
    templates,
    check_user_ui,
)
from medperf.web_ui.listing import fetch_listing_page

router = APIRouter()
logger = logging.getLogger(__name__)


@router.get("/ui", response_class=HTMLResponse)
def evaluations_ui(
    request: Request,
    mine_only: bool = False,
    page: int = 1,
    page_size: int = 9,
    ordering: str = "created_at_desc",
    search: Optional[str] = None,
    current_user: bool = Depends(check_user_ui),
):
    my_user_id = get_medperf_user_data()["id"]
    experiments, search_query, pagination_context = fetch_listing_page(
        EvaluationExperiment,
        page=page,
        page_size=page_size,
        ordering=ordering,
        mine_only=mine_only,
        my_user_id=my_user_id,
        search=search,
    )

    return templates.TemplateResponse(
        "evaluation/evaluations.html",
        {
            "request": request,
            "experiments": experiments,
            "mine_only": mine_only,
            "search_query": search_query,
            **pagination_context,
        },
    )


def _results_context(experiment_id: int) -> dict:
    """Results of the evaluation experiment (newest first), with the
    datasets, models and metrics containers they were obtained with."""
    results = ExperimentResult.all(filters={"evaluation_experiment": experiment_id})
    results.sort(key=lambda result: result.id, reverse=True)
    for result in results:
        result.results = result.read_results()
    return {
        "results": results,
        "datasets": {
            dataset_id: Dataset.get(dataset_id)
            for dataset_id in {result.dataset for result in results}
        },
        "models": {
            model_id: Model.get(model_id)
            for model_id in {result.model for result in results}
        },
        "evaluators": {
            cube_id: Cube.get(cube_id)
            for cube_id in {result.data_evaluator_mlcube for result in results}
        },
    }


@router.get("/ui/display/{experiment_id}", response_class=HTMLResponse)
def evaluation_detail_ui(
    request: Request,
    experiment_id: int,
    current_user: bool = Depends(check_user_ui),
):
    experiment = EvaluationExperiment.get(experiment_id)
    context = {
        "request": request,
        "entity": experiment,
        "entity_name": experiment.name,
        "is_owner": experiment.owner == get_medperf_user_data()["id"],
        **_results_context(experiment_id),
    }
    return templates.TemplateResponse("evaluation/evaluation_detail.html", context)


@router.get("/register/ui", response_class=HTMLResponse)
def create_evaluation_ui(
    request: Request,
    current_user: bool = Depends(check_user_ui),
):
    return templates.TemplateResponse(
        "evaluation/register_evaluation.html",
        {"request": request},
    )


@router.post("/register", response_class=JSONResponse)
def register_evaluation(
    request: Request,
    name: str = Form(...),
    description: str = Form(""),
    current_user: bool = Depends(check_user_api),
):
    experiment_info = {
        "name": name,
        "description": description,
    }
    experiment_id = None
    with UITask(
        request, "register_evaluation", response={"entity_id": None}
    ) as task:
        experiment_id = SubmitEvaluationExperiment.run(experiment_info)
        task.response["entity_id"] = experiment_id
    task.notify(
        success_message="Evaluation experiment successfully registered!",
        failure_message="Failed to register evaluation experiment",
        url=f"/evaluations/ui/display/{experiment_id}" if experiment_id else "",
    )
    return task.response


@router.post("/run", response_class=JSONResponse)
def run(
    request: Request,
    entity_id: int = Form(...),
    dataset_id: int = Form(...),
    model_id: int = Form(...),
    evaluator_id: int = Form(...),
    current_user: bool = Depends(check_user_api),
):
    with UITask(request, "run_evaluation") as task:
        EvaluationExperimentExecution.run(entity_id, dataset_id, model_id, evaluator_id)
    task.notify(
        success_message="Evaluation ran successfully",
        failure_message="Error during evaluation",
        url=f"/evaluations/ui/display/{entity_id}",
    )
    return task.response
