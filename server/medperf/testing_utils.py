from rest_framework.test import APIClient
from django.contrib.auth import get_user_model
from django.conf import settings
from cryptography.hazmat.primitives.asymmetric import rsa
from cryptography.hazmat.backends import default_backend
from time import time
import jwt


def generate_key_pair():
    private_key = rsa.generate_private_key(
        public_exponent=65537, key_size=4096, backend=default_backend()
    )
    public_key = private_key.public_key()
    return private_key, public_key


PRIVATE_KEY, PUBLIC_KEY = generate_key_pair()


def generate_test_jwt(username):
    payload = {
        "https://medperf.org/email": f"{username}@example.com",
        "iss": "https://localhost:8000/",
        "sub": username,
        "aud": "https://localhost-unittests/",
        "iat": int(time()),
        "exp": int(time()) + 3600,
    }
    token = jwt.encode(payload, PRIVATE_KEY, algorithm="RS256")
    return token


def create_user(username):
    token = generate_test_jwt(username)
    client = APIClient()
    client.credentials(HTTP_AUTHORIZATION="Bearer " + token)
    response = client.get("/api/" + settings.SERVER_API_VERSION + "/me/")
    return token, response.data


def set_user_as_admin(user_id):
    UserModel = get_user_model()
    user_obj = UserModel.objects.get(id=user_id)
    user_obj.is_staff = True
    user_obj.is_superuser = True
    user_obj.save()


def setup_api_admin(username):
    token, user_info = create_user(username)
    user_id = user_info["id"]
    set_user_as_admin(user_id)
    return token


def mock_mlcube(**kwargs):
    data = {
        "name": "testmlcube",
        "container_config": {"key": "value"},
        "parameters_config": {},
        "image_hash": "string",
        "additional_files_tarball_url": "string",
        "additional_files_tarball_hash": "string",
        "state": "DEVELOPMENT",
        "is_valid": True,
        "metadata": {"key": "value"},
        "user_metadata": {"key2": "value2"},
    }

    for key, val in kwargs.items():
        if key not in data:
            raise ValueError(f"Invalid argument: {key}")
        data[key] = val

    return data


def mock_dataset(data_preparation_mlcube, **kwargs):
    data = {
        "name": "dataset",
        "description": "dataset-sample",
        "location": "string",
        "input_data_hash": "string",
        "generated_uid": "string",
        "split_seed": 0,
        "data_preparation_mlcube": data_preparation_mlcube,
        "is_valid": True,
        "submitted_as_prepared": False,
        "state": "DEVELOPMENT",
        "generated_metadata": {"key": "value"},
        "user_metadata": {"key2": "value2"},
        "report": {"key3": "value3"},
    }

    for key, val in kwargs.items():
        if key not in data:
            raise ValueError(f"Invalid argument: {key}")
        data[key] = val

    return data


def mock_public_dataset(**kwargs):
    data = mock_dataset(
        data_preparation_mlcube=None,
        submitted_as_prepared=True,
        report={},
    )
    data.update(
        {
            "is_public": True,
            "tarball_url": "https://test.test/public_dataset.tar.gz",
            "tarball_hash": "string",
        }
    )

    for key, val in kwargs.items():
        if key not in data:
            raise ValueError(f"Invalid argument: {key}")
        data[key] = val

    return data


def mock_evaluation_experiment(**kwargs):
    data = {
        "name": "evaluation_experiment",
        "description": "evaluation-experiment-sample",
        "is_valid": True,
        "metadata": {"key": "value"},
        "user_metadata": {"key2": "value2"},
    }

    for key, val in kwargs.items():
        if key not in data:
            raise ValueError(f"Invalid argument: {key}")
        data[key] = val

    return data


def mock_experiment_result(
    evaluation_experiment, dataset, model, data_evaluator_mlcube, **kwargs
):
    data = {
        "name": "experiment_result",
        "evaluation_experiment": evaluation_experiment,
        "dataset": dataset,
        "model": model,
        "data_evaluator_mlcube": data_evaluator_mlcube,
        "metadata": {"key": "value"},
        "user_metadata": {"key2": "value2"},
    }

    for key, val in kwargs.items():
        if key not in data:
            raise ValueError(f"Invalid argument: {key}")
        data[key] = val

    return data


def mock_benchmark(
    data_preparation_mlcube,
    reference_model,
    data_evaluator_mlcube,
    **kwargs,
):
    data = {
        "name": "string",
        "description": "string",
        "docs_url": "string",
        "demo_dataset_tarball_url": "string",
        "demo_dataset_tarball_hash": "string",
        "demo_dataset_generated_uid": "string",
        "data_preparation_mlcube": data_preparation_mlcube,
        "reference_model": reference_model,
        "data_evaluator_mlcube": data_evaluator_mlcube,
        "metadata": {"key": "value"},
        "state": "DEVELOPMENT",
        "is_valid": True,
        "is_active": True,
        "dataset_auto_approval_allow_list": [],
        "dataset_auto_approval_mode": "NEVER",
        "model_auto_approval_allow_list": [],
        "model_auto_approval_mode": "NEVER",
        "committee_member_emails": [],
    }

    for key, val in kwargs.items():
        if key not in data:
            raise ValueError(f"Invalid argument: {key}")
        data[key] = val

    return data


def mock_result(benchmark, model, dataset, **kwargs):
    data = {
        "name": "string",
        "benchmark": benchmark,
        "model": model,
        "dataset": dataset,
        "results": {"key": "value"},
        "metadata": {"key2": "value2"},
        "user_metadata": {"key3": "value3"},
        "approval_status": "PENDING",
        "is_valid": True,
        "model_report": {"execution_status": "finished"},
        "evaluator_report": {"execution_status": "finished"},
    }

    for key, val in kwargs.items():
        if key not in data:
            raise ValueError(f"Invalid argument: {key}")
        data[key] = val

    return data


def mock_dataset_association(benchmark, dataset, **kwargs):
    data = {
        "dataset": dataset,
        "benchmark": benchmark,
        "metadata": {"key": "value"},
        "approval_status": "PENDING",
    }

    for key, val in kwargs.items():
        if key not in data:
            raise ValueError(f"Invalid argument: {key}")
        data[key] = val

    return data


def mock_model_association(benchmark, model, **kwargs):
    data = {
        "model": model,
        "benchmark": benchmark,
        "metadata": {"key": "value"},
        "approval_status": "PENDING",
    }

    for key, val in kwargs.items():
        if key not in data:
            raise ValueError(f"Invalid argument: {key}")
        data[key] = val

    return data


def mock_ca(**kwargs):
    """Mock CA object for testing

    Note: Uses mlcube ID 1 for all three mlcubes (client, server, ca).
    This mlcube is created during migrations and is always available.
    """
    data = {
        "name": "test_ca",
        "config": {"key": "value"},
        "client_mlcube": 1,  # Use existing mlcube from migrations
        "server_mlcube": 1,  # Use existing mlcube from migrations
        "ca_mlcube": 1,  # Use existing mlcube from migrations
        "is_valid": True,
        "metadata": {},
    }

    for key, val in kwargs.items():
        if key not in data:
            raise ValueError(f"Invalid argument: {key}")
        data[key] = val

    return data


def mock_certificate(ca, **kwargs):
    """Mock Certificate object for testing

    Args:
        ca: The CA ID (required)
    """
    data = {
        "name": "test_certificate",
        "ca": ca,
        "certificate_content_base64": "dGVzdF9jZXJ0aWZpY2F0ZV9jb250ZW50X2Jhc2U2NA==",
        "is_valid": True,
    }

    for key, val in kwargs.items():
        if key not in data:
            raise ValueError(f"Invalid argument: {key}")
        data[key] = val

    return data


def mock_encrypted_key(certificate, container, **kwargs):
    """Mock EncryptedKey object for testing

    Args:
        certificate: The Certificate ID (required)
        container: The MlCube ID to use as container (required)
    """
    data = {
        "name": "test_key",
        "certificate": certificate,
        "container": container,
        "encrypted_key_base64": "dGVzdF9lbmNyeXB0ZWRfa2V5X2NvbnRlbnQ=",
        "is_valid": True,
        "metadata": {},
    }

    for key, val in kwargs.items():
        if key not in data:
            raise ValueError(f"Invalid argument: {key}")
        data[key] = val

    return data


def mock_model(**kwargs):
    mock_container_obj = mock_mlcube(**kwargs)
    data = {
        "name": mock_container_obj["name"],
        "state": mock_container_obj["state"],
        "is_valid": mock_container_obj["is_valid"],
        "metadata": mock_container_obj["metadata"],
        "user_metadata": mock_container_obj["user_metadata"],
        "container": mock_container_obj,
        "type": "CONTAINER",
    }
    return data


def mock_asset(**kwargs):
    data = {
        "name": "test_asset",
        "asset_hash": "string",
        "asset_url": "string",
        "state": "DEVELOPMENT",
        "is_valid": True,
        "metadata": {"key": "value"},
        "user_metadata": {"key2": "value2"},
    }

    for key, val in kwargs.items():
        if key not in data:
            raise ValueError(f"Invalid argument: {key}")
        data[key] = val

    return data


def mock_asset_model(**kwargs):
    mock_asset_obj = mock_asset(**kwargs)
    data = {
        "name": mock_asset_obj["name"],
        "state": mock_asset_obj["state"],
        "is_valid": mock_asset_obj["is_valid"],
        "metadata": mock_asset_obj["metadata"],
        "user_metadata": mock_asset_obj["user_metadata"],
        "asset": mock_asset_obj,
        "type": "ASSET",
    }
    return data
