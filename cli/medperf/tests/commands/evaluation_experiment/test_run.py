import pytest
from unittest.mock import MagicMock
from medperf.exceptions import InvalidArgumentError
from medperf.commands.evaluation_experiment.run import EvaluationExperimentExecution
from medperf.entities.evaluation_experiment import EvaluationExperiment
from medperf.entities.experiment_result import ExperimentResult
from medperf.tests.mocks.cube import TestCube
from medperf.tests.mocks.dataset import TestDataset

PATCH_RUN = "medperf.commands.evaluation_experiment.run.{}"
USER_ID = 1
OTHER_USER_ID = 2


def public_dataset(**kwargs):
    defaults = {
        "id": 1,
        "data_preparation_mlcube": None,
        "is_public": True,
        "tarball_url": "https://test.test/public.tar.gz",
        "tarball_hash": "tarball_hash",
        "submitted_as_prepared": True,
    }
    defaults.update(kwargs)
    return TestDataset(**defaults)


def mock_model(requires_cc=False, owner=OTHER_USER_ID, encrypted=False):
    model = MagicMock()
    model.name = "model"
    model.owner = owner
    model.requires_cc.return_value = requires_cc
    model.is_encrypted.return_value = encrypted
    return model


@pytest.fixture
def execution(mocker, comms, ui):
    mocker.patch(PATCH_RUN.format("get_medperf_user_data"), return_value={"id": USER_ID})
    execution = EvaluationExperimentExecution(1, 1, 1, 3)
    execution.experiment = EvaluationExperiment(id=1, name="exp", owner=USER_ID)
    execution.dataset = public_dataset()
    execution.model = mock_model()
    execution.evaluator = TestCube(id=3)
    mocker.patch.object(execution.evaluator, "is_encrypted", return_value=False)
    return execution


def test_validate_passes_for_owner_public_dataset_and_regular_model(execution):
    execution.validate()


def test_validate_fails_if_user_is_not_experiment_owner(execution):
    # Arrange
    execution.experiment = EvaluationExperiment(id=1, name="exp", owner=OTHER_USER_ID)

    # Act & Assert
    with pytest.raises(InvalidArgumentError):
        execution.validate()


def test_validate_fails_for_non_public_dataset(execution):
    # Arrange
    execution.dataset = TestDataset()

    # Act & Assert
    with pytest.raises(InvalidArgumentError):
        execution.validate()


def test_validate_fails_for_non_operational_dataset(execution):
    # Arrange
    execution.dataset = public_dataset(state="DEVELOPMENT")

    # Act & Assert
    with pytest.raises(InvalidArgumentError):
        execution.validate()


@pytest.mark.parametrize("owner", [USER_ID, OTHER_USER_ID])
def test_validate_fails_for_cc_models_of_other_users(execution, owner):
    # Arrange
    execution.model = mock_model(requires_cc=True, owner=owner)

    # Act & Assert
    if owner == USER_ID:
        execution.validate()
    else:
        with pytest.raises(InvalidArgumentError):
            execution.validate()


@pytest.mark.parametrize("owner", [USER_ID, OTHER_USER_ID])
def test_validate_fails_for_encrypted_models(execution, owner):
    # Arrange
    execution.model = mock_model(owner=owner, encrypted=True)

    # Act & Assert
    with pytest.raises(InvalidArgumentError):
        execution.validate()


def test_validate_fails_for_encrypted_metrics_containers(mocker, execution):
    # Arrange
    mocker.patch.object(execution.evaluator, "is_encrypted", return_value=True)

    # Act & Assert
    with pytest.raises(InvalidArgumentError):
        execution.validate()


def test_validate_runs_before_downloading_anything(mocker, execution):
    # Arrange
    execution.experiment = EvaluationExperiment(id=1, name="exp", owner=OTHER_USER_ID)

    def prepare(self):
        self.__dict__.update(execution.__dict__)

    mocker.patch.object(EvaluationExperimentExecution, "prepare", prepare)
    evaluator_spy = mocker.patch.object(
        EvaluationExperimentExecution, "download_evaluator"
    )
    data_spy = mocker.patch.object(EvaluationExperimentExecution, "download_data")

    # Act
    with pytest.raises(InvalidArgumentError):
        EvaluationExperimentExecution.run(1, 1, 1, 3)

    # Assert
    evaluator_spy.assert_not_called()
    data_spy.assert_not_called()


def test_create_result_uploads_result_with_selected_components(mocker, execution, fs):
    # Arrange
    upload_spy = mocker.patch.object(
        ExperimentResult,
        "upload",
        autospec=True,
        side_effect=lambda result: {**result.todict(), "id": 5},
    )

    # Act
    execution.create_result()

    # Assert
    upload_spy.assert_called_once()
    assert execution.result.id == 5
    assert execution.result.evaluation_experiment == 1
    assert execution.result.dataset == 1
    assert execution.result.model == 1
    assert execution.result.data_evaluator_mlcube == 3


def test_run_experiment_runs_execution_flow_without_benchmark(mocker, execution, fs):
    # Arrange
    execution.result = ExperimentResult(
        id=5,
        name="result",
        evaluation_experiment=1,
        dataset=1,
        model=1,
        data_evaluator_mlcube=3,
    )
    execution.result.write()
    results = {"acc": 1}
    flow_spy = mocker.patch(
        PATCH_RUN.format("ExecutionFlow.run"),
        return_value={"results": results, "partial": False},
    )

    # Act
    execution.run_experiment()

    # Assert
    flow_spy.assert_called_once_with(
        benchmark_id=None,
        dataset=execution.dataset,
        model=execution.model,
        evaluator=execution.evaluator,
        execution=execution.result,
        ignore_model_errors=False,
    )
    assert execution.result.is_executed()
    assert execution.result.read_results() == results


def test_submit_results_finalizes_the_result(mocker, execution, comms):
    # Arrange
    execution.result = ExperimentResult(
        id=5,
        name="result",
        evaluation_experiment=1,
        dataset=1,
        model=1,
        data_evaluator_mlcube=3,
    )
    execution.results = {"acc": 1}
    execution.partial = False
    mocker.patch(PATCH_RUN.format("ExperimentResult.get"))

    # Act
    execution.submit_results()

    # Assert
    comms.update_experiment_result.assert_called_once_with(
        5, {"results": {"acc": 1}, "metadata": {"partial": False}}
    )
