from typing import List
from urllib.parse import urlencode
import requests
import logging

from medperf.enums import Status
import medperf.config as config
from medperf.comms.interface import Comms
from medperf.utils import sanitize_json, log_response_error, format_errors_dict
from medperf.exceptions import (
    CommunicationError,
    CommunicationRetrievalError,
    CommunicationRequestError,
)


class REST(Comms):
    def __init__(self, source: str):
        self.server_url = self.parse_url(source)
        self.cert = config.certificate
        if self.cert is None:
            # No certificate provided, default to normal verification
            self.cert = True

    @classmethod
    def parse_url(cls, url: str) -> str:
        """Parse the source URL so that it can be used by the comms implementation.
        It should handle protocols and versioning to be able to communicate with the API.

        Args:
            url (str): base URL

        Returns:
            str: parsed URL with protocol and version
        """
        url_sections = url.split("://")
        api_path = f"/api/v{config.major_version}"
        # Remove protocol if passed
        if len(url_sections) > 1:
            url = "".join(url_sections[1:])

        return f"https://{url}{api_path}"

    def __auth_get(self, url, **kwargs):
        return self.__auth_req(url, requests.get, **kwargs)

    def __auth_post(self, url, **kwargs):
        return self.__auth_req(url, requests.post, **kwargs)

    def __auth_put(self, url, **kwargs):
        return self.__auth_req(url, requests.put, **kwargs)

    def __auth_req(self, url, req_func, **kwargs):
        token = config.auth.access_token
        return self.__req(
            url, req_func, headers={"Authorization": f"Bearer {token}"}, **kwargs
        )

    def __req(self, url, req_func, **kwargs):
        logging.debug(f"Calling {req_func}: {url}")
        if "json" in kwargs:
            logging.debug(f"Passing JSON contents: {kwargs['json']}")
            kwargs["json"] = sanitize_json(kwargs["json"])
        try:
            return req_func(url, verify=self.cert, **kwargs)
        except requests.exceptions.SSLError as e:
            logging.error(f"Couldn't connect to {self.server_url}: {e}")
            raise CommunicationError(
                "Couldn't connect to server through HTTPS. If running locally, "
                "remember to provide the server certificate through --certificate"
            )

    def __get_count(self, url, filters={}, error_msg="") -> int:
        filters = dict(filters)
        filters.update({"is_valid": True, "limit": 1, "offset": 0})

        query_str = urlencode(filters)
        paginated_url = f"{url}?{query_str}"

        res = self.__auth_get(paginated_url)
        if res.status_code != 200:
            log_response_error(res)
            details = format_errors_dict(res.json())
            raise CommunicationRetrievalError(f"{error_msg}: {details}")

        return res.json()["count"]

    def __get_list(
        self,
        url,
        num_elements=None,
        page_size=config.default_page_size,
        offset=0,
        binary_reduction=False,
        filters={},
        error_msg: str = "",
    ):
        """Retrieves a list of elements from a URL by iterating over pages until num_elements is obtained.
        If num_elements is None, then iterates until all elements have been retrieved.
        If binary_reduction is enabled, errors are assumed to be related to response size. In that case,
        the page_size is reduced by half until a successful response is obtained or until page_size can't be
        reduced anymore.

        Args:
            url (str): The url to retrieve elements from
            num_elements (int, optional): The desired number of elements to be retrieved. Defaults to None.
            page_size (int, optional): Starting page size. Defaults to config.default_page_size.
            start_limit (int, optional): The starting position for element retrieval. Defaults to 0.
            binary_reduction (bool, optional): Wether to handle errors by halfing the page size. Defaults to False.

        Returns:
            List[dict]: A list of dictionaries representing the retrieved elements.
        """

        filters = dict(filters)
        if filters.get("limit", None) is not None:
            page_size = filters["limit"]
            num_elements = filters["limit"]

        if filters.get("offset", None) is not None:
            offset = filters["offset"]

        el_list = []
        filters.update({"is_valid": True})
        if num_elements is None:
            num_elements = float("inf")

        while len(el_list) < num_elements:
            filters.update({"limit": page_size, "offset": offset})
            query_str = urlencode(filters)
            paginated_url = f"{url}?{query_str}"
            res = self.__auth_get(paginated_url)
            if res.status_code != 200:
                if not binary_reduction:
                    log_response_error(res)
                    details = format_errors_dict(res.json())
                    raise CommunicationRetrievalError(f"{error_msg}: {details}")

                log_response_error(res, warn=True)
                details = format_errors_dict(res.json())
                if page_size <= 1:
                    logging.debug(
                        "Could not retrieve list. Minimum page size achieved without success"
                    )
                    raise CommunicationRetrievalError(f"{error_msg}: {details}")
                page_size = page_size // 2
                continue
            else:
                data = res.json()
                el_list += data["results"]
                offset += len(data["results"])
                if data["next"] is None:
                    break

        if isinstance(num_elements, int):
            return el_list[:num_elements]
        return el_list

    def __get(self, url: str, error_msg: str) -> dict:
        """self.__auth_get with error handling"""
        res = self.__auth_get(url)
        if res.status_code != 200:
            log_response_error(res)
            details = format_errors_dict(res.json())
            raise CommunicationRetrievalError(f"{error_msg}: {details}")
        return res.json()

    def __post(self, url: str, json: dict, error_msg: str) -> int:
        """self.__auth_post with error handling"""
        res = self.__auth_post(url, json=json)
        if res.status_code != 201:
            log_response_error(res)
            details = format_errors_dict(res.json())
            raise CommunicationRetrievalError(f"{error_msg}: {details}")
        return res.json()

    def __put(self, url: str, json: dict, error_msg: str):
        """self.__auth_put with error handling"""
        res = self.__auth_put(url, json=json)
        if res.status_code != 200:
            log_response_error(res)
            details = format_errors_dict(res.json())
            raise CommunicationRequestError(f"{error_msg}: {details}")

    def get_current_user(self):
        """Retrieve the currently-authenticated user information"""
        url = f"{self.server_url}/me/"
        error_msg = "Could not get current user"
        return self.__get(url, error_msg)

    # get object
    def get_user(self, user_id: int) -> dict:
        """Retrieves the specified user. This will only return if
        the current user has permission to view the requested user,
        either by being himself, an admin or an owner of a data preparation
        mlcube used by the requested user

        Args:
            user_id (int): User UID

        Returns:
            dict: Requested user information
        """
        url = f"{self.server_url}/users/{user_id}/"
        error_msg = "Could not retrieve user"
        return self.__get(url, error_msg)

    def get_benchmark(self, benchmark_uid: int) -> dict:
        """Retrieves the benchmark specification file from the server

        Args:
            benchmark_uid (int): uid for the desired benchmark

        Returns:
            dict: benchmark specification
        """
        url = f"{self.server_url}/benchmarks/{benchmark_uid}"
        error_msg = "Could not retrieve benchmark"
        return self.__get(url, error_msg)

    def get_cube_metadata(self, cube_uid: int) -> dict:
        """Retrieves metadata about the specified cube

        Args:
            cube_uid (int): UID of the desired cube.

        Returns:
            dict: Dictionary containing url and hashes for the cube files
        """
        url = f"{self.server_url}/mlcubes/{cube_uid}/"
        error_msg = "Could not retrieve mlcube"
        return self.__get(url, error_msg)

    def get_dataset(self, dset_uid: int) -> dict:
        """Retrieves a specific dataset

        Args:
            dset_uid (int): Dataset UID

        Returns:
            dict: Dataset metadata
        """
        url = f"{self.server_url}/datasets/{dset_uid}/"
        error_msg = "Could not retrieve dataset"
        return self.__get(url, error_msg)

    def get_execution(self, execution_uid: int) -> dict:
        """Retrieves a specific execution data

        Args:
            execution_uid (int): Execution UID

        Returns:
            dict: Execution metadata
        """
        url = f"{self.server_url}/results/{execution_uid}/"
        error_msg = "Could not retrieve execution"
        return self.__get(url, error_msg)

    def get_training_exp(self, training_exp_id: int) -> dict:
        """Retrieves the training_exp specification file from the server

        Args:
            training_exp_id (int): uid for the desired training_exp

        Returns:
            dict: training_exp specification
        """
        url = f"{self.server_url}/training/{training_exp_id}/"
        error_msg = "Could not retrieve training experiment"
        return self.__get(url, error_msg)

    def get_evaluation_experiment(self, experiment_id: int) -> dict:
        """Retrieves an evaluation experiment

        Args:
            experiment_id (int): Evaluation experiment UID

        Returns:
            dict: Evaluation experiment metadata
        """
        url = f"{self.server_url}/evaluation_experiments/{experiment_id}/"
        error_msg = "Could not retrieve evaluation experiment"
        return self.__get(url, error_msg)

    def get_experiment_result(self, result_id: int) -> dict:
        """Retrieves an evaluation experiment result

        Args:
            result_id (int): Experiment result UID

        Returns:
            dict: Experiment result metadata
        """
        url = f"{self.server_url}/evaluation_experiments/results/{result_id}/"
        error_msg = "Could not retrieve experiment result"
        return self.__get(url, error_msg)

    def get_aggregator(self, aggregator_id: int) -> dict:
        """Retrieves the aggregator specification file from the server

        Args:
            benchmark_uid (int): uid for the desired benchmark

        Returns:
            dict: benchmark specification
        """
        url = f"{self.server_url}/aggregators/{aggregator_id}"
        error_msg = "Could not retrieve aggregator"
        return self.__get(url, error_msg)

    def get_ca(self, ca_id: int) -> dict:
        """Retrieves the aggregator specification file from the server

        Args:
            benchmark_uid (int): uid for the desired benchmark

        Returns:
            dict: benchmark specification
        """
        url = f"{self.server_url}/cas/{ca_id}"
        error_msg = "Could not retrieve ca"
        return self.__get(url, error_msg)

    def get_encrypted_key(self, key_id: int) -> dict:
        url = f"{self.server_url}/encrypted_keys/{key_id}"
        error_msg = "Could not retrieve Encrypted Key"
        return self.__get(url, error_msg)

    def get_certificate(self, certificate_id: int) -> dict:
        url = f"{self.server_url}/certificates/{certificate_id}"
        error_msg = "Could not retrieve Certificate"
        return self.__get(url, error_msg)

    def get_training_event(self, event_id: int) -> dict:
        """Retrieves the aggregator specification file from the server

        Args:
            benchmark_uid (int): uid for the desired benchmark

        Returns:
            dict: benchmark specification
        """
        url = f"{self.server_url}/training/events/{event_id}"
        error_msg = "Could not retrieve training event"
        return self.__get(url, error_msg)

    def get_asset(self, asset_uid: int) -> dict:
        """Retrieves a specific asset

        Args:
            asset_uid (int): Asset UID

        Returns:
            dict: Asset metadata
        """
        url = f"{self.server_url}/assets/{asset_uid}/"
        error_msg = "Could not retrieve asset"
        return self.__get(url, error_msg)

    def get_model(self, model_uid: int) -> dict:
        """Retrieves a specific model

        Args:
            model_uid (int): Model UID

        Returns:
            dict: Model metadata
        """
        url = f"{self.server_url}/models/{model_uid}/"
        error_msg = "Could not retrieve model"
        return self.__get(url, error_msg)

    # get object of an object
    def get_experiment_event(self, training_exp_id: int) -> dict:
        """Retrieves the training experiment's event object from the server

        Args:
            training_exp_id (int): uid for the training experiment

        Returns:
            dict: event specification
        """
        url = f"{self.server_url}/training/{training_exp_id}/event/"
        error_msg = "Could not retrieve training experiment event"
        return self.__get(url, error_msg)

    def get_experiment_aggregator(self, training_exp_id: int) -> dict:
        """Retrieves the training experiment's aggregator object from the server

        Args:
            training_exp_id (int): uid for the training experiment

        Returns:
            dict: aggregator specification
        """
        url = f"{self.server_url}/training/{training_exp_id}/aggregator/"
        error_msg = "Could not retrieve training experiment aggregator"
        return self.__get(url, error_msg)

    def get_container_model(self, container_id: int) -> dict:
        """Retrieves the model for the given container ID

        Args:
            container_id (int): Container (MlCube) ID

        Returns:
            dict: Model metadata
        """
        url = f"{self.server_url}/mlcubes/{container_id}/model/"
        error_msg = f"Could not retrieve model for container {container_id}"
        return self.__get(url, error_msg)

    def get_asset_model(self, asset_id: int) -> dict:
        """Retrieves the model for the given asset ID

        Args:
            asset_id (int): Asset ID

        Returns:
            dict: Model metadata
        """
        url = f"{self.server_url}/assets/{asset_id}/model/"
        error_msg = f"Could not retrieve model for asset {asset_id}"
        return self.__get(url, error_msg)

    # get list
    def get_benchmarks(self, filters=dict()) -> List[dict]:
        """Retrieves all benchmarks in the platform.

        Returns:
            List[dict]: all benchmarks information.
        """
        url = f"{self.server_url}/benchmarks/"
        error_msg = "Could not retrieve benchmarks"
        return self.__get_list(url, filters=filters, error_msg=error_msg)

    def get_cubes(self, filters=dict()) -> List[dict]:
        """Retrieves all MLCubes in the platform

        Returns:
            List[dict]: List containing the data of all MLCubes
        """
        url = f"{self.server_url}/mlcubes/"
        error_msg = "Could not retrieve mlcubes"
        return self.__get_list(url, filters=filters, error_msg=error_msg)

    def get_datasets(self, filters=dict()) -> List[dict]:
        """Retrieves all datasets in the platform

        Returns:
            List[dict]: List of data from all datasets
        """
        url = f"{self.server_url}/datasets/"
        error_msg = "Could not retrieve datasets"
        return self.__get_list(url, filters=filters, error_msg=error_msg)

    def get_executions(self, filters=dict()) -> List[dict]:
        """Retrieves all executions

        Returns:
            List[dict]: List of executions
        """
        url = f"{self.server_url}/results/"
        error_msg = "Could not retrieve executions"
        return self.__get_list(url, filters=filters, error_msg=error_msg)

    def get_training_exps(self, filters=dict()) -> List[dict]:
        """Retrieves all training_exps

        Returns:
            List[dict]: List of training_exps
        """
        url = f"{self.server_url}/training/"
        error_msg = "Could not retrieve training experiments"
        return self.__get_list(url, filters=filters, error_msg=error_msg)

    def get_evaluation_experiments(self, filters=dict()) -> List[dict]:
        """Retrieves all evaluation experiments

        Returns:
            List[dict]: List of evaluation experiments
        """
        url = f"{self.server_url}/evaluation_experiments/"
        error_msg = "Could not retrieve evaluation experiments"
        return self.__get_list(url, filters=filters, error_msg=error_msg)

    def get_experiment_results(self, filters=dict()) -> List[dict]:
        """Retrieves all evaluation experiments results

        Returns:
            List[dict]: List of experiment results
        """
        url = f"{self.server_url}/evaluation_experiments/results/"
        error_msg = "Could not retrieve experiment results"
        return self.__get_list(url, filters=filters, error_msg=error_msg)

    def get_aggregators(self, filters=dict()) -> List[dict]:
        """Retrieves all aggregators

        Returns:
            List[dict]: List of aggregators
        """
        url = f"{self.server_url}/aggregators/"
        error_msg = "Could not retrieve aggregators"
        return self.__get_list(url, filters=filters, error_msg=error_msg)

    def get_aggregator_training_experiments(
        self, aggregator_id: int, filters=dict()
    ) -> List[dict]:
        """Retrieves training experiments that have the given aggregator set.

        Args:
            aggregator_id (int): Aggregator UID

        Returns:
            List[dict]: List of training experiment data
        """
        url = f"{self.server_url}/aggregators/{aggregator_id}/training_experiments/"
        error_msg = "Could not retrieve training experiments for aggregator"
        return self.__get_list(url, filters=filters, error_msg=error_msg)

    def get_cas(self, filters=dict()) -> List[dict]:
        """Retrieves all cas

        Returns:
            List[dict]: List of cas
        """
        url = f"{self.server_url}/cas/"
        error_msg = "Could not retrieve cas"
        return self.__get_list(url, filters=filters, error_msg=error_msg)

    def get_training_events(self, filters=dict()) -> List[dict]:
        """Retrieves all training events

        Returns:
            List[dict]: List of training events
        """
        url = f"{self.server_url}/training/events/"
        error_msg = "Could not retrieve training events"
        return self.__get_list(url, filters=filters, error_msg=error_msg)

    def get_certificates(self, filters=dict()) -> List[dict]:
        """Retrieves all certificates

        Returns:
            List[dict]: List of certificates
        """
        url = f"{self.server_url}/certificates/"
        error_msg = "Could not retrieve certificates"
        return self.__get_list(url, filters=filters, error_msg=error_msg)

    def get_encrypted_keys(self, filters=dict()) -> List[dict]:
        """Retrieves all encrypted keys

        Returns:
            List[dict]: List of encrypted keys
        """
        url = f"{self.server_url}/encrypted_keys/"
        error_msg = "Could not retrieve encrypted keys"
        return self.__get_list(url, filters=filters, error_msg=error_msg)

    def get_assets(self, filters=dict()) -> List[dict]:
        """Retrieves all assets in the platform

        Returns:
            List[dict]: List of data from all assets
        """
        url = f"{self.server_url}/assets/"
        error_msg = "Could not retrieve assets"
        return self.__get_list(url, filters=filters, error_msg=error_msg)

    def get_models(self, filters=dict()) -> List[dict]:
        """Retrieves all models in the platform

        Returns:
            List[dict]: List of data from all models
        """
        url = f"{self.server_url}/models/"
        error_msg = "Could not retrieve models"
        return self.__get_list(url, filters=filters, error_msg=error_msg)

    # get user list
    def get_user_cubes(self, filters=dict()) -> List[dict]:
        """Retrieves metadata from all cubes registered by the user

        Returns:
            List[dict]: List of dictionaries containing the mlcubes registration information
        """
        url = f"{self.server_url}/me/mlcubes/"
        error_msg = "Could not retrieve user mlcubes"
        return self.__get_list(url, filters=filters, error_msg=error_msg)

    def get_user_datasets(self, filters=dict()) -> dict:
        """Retrieves all datasets registered by the user

        Returns:
            dict: dictionary with the contents of each dataset registration query
        """
        url = f"{self.server_url}/me/datasets/"
        error_msg = "Could not retrieve user datasets"
        return self.__get_list(url, filters=filters, error_msg=error_msg)

    def get_user_benchmarks(self, filters=dict()) -> List[dict]:
        """Retrieves all benchmarks created by the user

        Returns:
            List[dict]: Benchmarks data
        """
        url = f"{self.server_url}/me/benchmarks/"
        error_msg = "Could not retrieve user benchmarks"
        return self.__get_list(url, filters=filters, error_msg=error_msg)

    def get_user_executions(self, filters=dict()) -> dict:
        """Retrieves all executions registered by the user

        Returns:
            dict: dictionary with the contents of each execution registration query
        """
        url = f"{self.server_url}/me/results/"
        error_msg = "Could not retrieve user executions"
        return self.__get_list(url, filters=filters, error_msg=error_msg)

    def get_user_training_exps(self, filters=dict()) -> dict:
        """Retrieves all training_exps registered by the user

        Returns:
            dict: dictionary with the contents of each result registration query
        """
        url = f"{self.server_url}/me/training/"
        error_msg = "Could not retrieve user training experiments"
        return self.__get_list(url, filters=filters, error_msg=error_msg)

    def get_user_evaluation_experiments(self, filters=dict()) -> List[dict]:
        """Retrieves all evaluation experiments owned by the user

        Returns:
            List[dict]: List of evaluation experiments
        """
        url = f"{self.server_url}/me/evaluation_experiments/"
        error_msg = "Could not retrieve user evaluation experiments"
        return self.__get_list(url, filters=filters, error_msg=error_msg)

    def get_user_experiment_results(self, filters=dict()) -> List[dict]:
        """Retrieves all evaluation experiments results of the user

        Returns:
            List[dict]: List of experiment results
        """
        url = f"{self.server_url}/me/experiment_results/"
        error_msg = "Could not retrieve user experiment results"
        return self.__get_list(url, filters=filters, error_msg=error_msg)

    def get_user_aggregators(self, filters=dict()) -> dict:
        """Retrieves all aggregators registered by the user

        Returns:
            dict: dictionary with the contents of each result registration query
        """
        url = f"{self.server_url}/me/aggregators/"
        error_msg = "Could not retrieve user aggregators"
        return self.__get_list(url, filters=filters, error_msg=error_msg)

    def get_user_cas(self, filters=dict()) -> dict:
        """Retrieves all cas registered by the user

        Returns:
            dict: dictionary with the contents of each result registration query
        """
        url = f"{self.server_url}/me/cas/"
        error_msg = "Could not retrieve user cas"
        return self.__get_list(url, filters=filters, error_msg=error_msg)

    def get_user_encrypted_keys(self, filters=dict()) -> dict:
        url = f"{self.server_url}/me/encrypted_keys/"
        error_msg = "Could not retrieve user Encrypted Keys"
        return self.__get_list(url, filters=filters, error_msg=error_msg)

    def get_user_assets(self, filters=dict()) -> List[dict]:
        """Retrieves all assets registered by the user

        Returns:
            List[dict]: List of dictionaries containing the assets registration information
        """
        url = f"{self.server_url}/me/assets/"
        error_msg = "Could not retrieve user assets"
        return self.__get_list(url, filters=filters, error_msg=error_msg)

    def get_user_models(self, filters=dict()) -> List[dict]:
        """Retrieves all models registered by the user

        Returns:
            List[dict]: List of dictionaries containing the models registration information
        """
        url = f"{self.server_url}/me/models/"
        error_msg = "Could not retrieve user models"
        return self.__get_list(url, filters=filters, error_msg=error_msg)

    def get_user_certificates(self, filters=dict()) -> dict:
        """Retrieves all certificates owned by the user

        Returns:
            dict: dictionary with the contents of each result registration query
        """
        url = f"{self.server_url}/me/certificates/"
        error_msg = "Could not retrieve user certificates"
        return self.__get_list(url, filters=filters, error_msg=error_msg)

    def get_user_training_events(self, filters=dict()) -> dict:
        """Retrieves all training events registered by the user

        Returns:
            dict: dictionary with the contents of each result registration query
        """
        url = f"{self.server_url}/me/training/events/"
        error_msg = "Could not retrieve user training events"
        return self.__get_list(url, filters=filters, error_msg=error_msg)

    # get user associations list
    def get_user_benchmarks_datasets_associations(self, filters=dict()) -> List[dict]:
        """Get all dataset associations related to the current user

        Returns:
            List[dict]: List containing all associations information
        """
        url = f"{self.server_url}/me/datasets/associations/"
        error_msg = "Could not retrieve user datasets benchmark associations"
        return self.__get_list(url, filters=filters, error_msg=error_msg)

    def get_user_benchmarks_models_associations(self, filters=dict()) -> List[dict]:
        """Get all model associations related to the current user

        Returns:
            List[dict]: List containing all associations information
        """
        url = f"{self.server_url}/me/models/associations/"
        error_msg = "Could not retrieve user models benchmark associations"
        return self.__get_list(url, filters=filters, error_msg=error_msg)

    def get_user_training_datasets_associations(self, filters=dict()) -> List[dict]:
        """Get all training dataset associations related to the current user

        Returns:
            List[dict]: List containing all associations information
        """
        url = f"{self.server_url}/me/datasets/training_associations/"
        error_msg = "Could not retrieve user datasets training associations"
        return self.__get_list(url, filters=filters, error_msg=error_msg)

    # upload
    def upload_benchmark(self, benchmark_dict: dict) -> int:
        """Uploads a new benchmark to the server.

        Args:
            benchmark_dict (dict): benchmark_data to be uploaded

        Returns:
            int: UID of newly created benchmark
        """
        url = f"{self.server_url}/benchmarks/"
        error_msg = "could not upload benchmark"
        return self.__post(url, json=benchmark_dict, error_msg=error_msg)

    def upload_mlcube(self, mlcube_body: dict) -> int:
        """Uploads an MLCube instance to the platform

        Args:
            mlcube_body (dict): Dictionary containing all the relevant data for creating mlcubes

        Returns:
            int: id of the created mlcube instance on the platform
        """
        url = f"{self.server_url}/mlcubes/"
        error_msg = "could not upload mlcube"
        return self.__post(url, json=mlcube_body, error_msg=error_msg)

    def upload_dataset(self, reg_dict: dict) -> int:
        """Uploads registration data to the server, under the sha name of the file.

        Args:
            reg_dict (dict): Dictionary containing registration information.

        Returns:
            int: id of the created dataset registration.
        """
        url = f"{self.server_url}/datasets/"
        error_msg = "could not upload dataset"
        return self.__post(url, json=reg_dict, error_msg=error_msg)

    def upload_execution(self, executions_dict: dict) -> int:
        """Uploads execution to the server.

        Args:
            executions_dict (dict): Dictionary containing executions information.

        Returns:
            dict: generated executions entry
        """
        url = f"{self.server_url}/results/"
        error_msg = "could not upload execution"
        return self.__post(url, json=executions_dict, error_msg=error_msg)

    def update_execution(self, execution_id: int, data: dict) -> dict:
        """Updates an execution object
        Args:
            execution_id (int): Execution ID
            data (dict): Execution data. Can be a partial update
        Returns:
            dict: Updated description of the execution
        """
        url = f"{self.server_url}/results/{execution_id}/"
        error_msg = "Could not update execution"
        return self.__put(url, json=data, error_msg=error_msg)

    def upload_training_exp(self, training_exp_dict: dict) -> int:
        """Uploads a new training_exp to the server.

        Args:
            training_exp_dict (dict): training_exp to be uploaded

        Returns:
            dict: newly created training_exp
        """
        url = f"{self.server_url}/training/"
        error_msg = "could not upload training experiment"
        return self.__post(url, json=training_exp_dict, error_msg=error_msg)

    def upload_evaluation_experiment(self, experiment_dict: dict) -> dict:
        """Uploads a new evaluation experiment to the server.

        Args:
            experiment_dict (dict): evaluation experiment to be uploaded

        Returns:
            dict: newly created evaluation experiment
        """
        url = f"{self.server_url}/evaluation_experiments/"
        error_msg = "could not upload evaluation experiment"
        return self.__post(url, json=experiment_dict, error_msg=error_msg)

    def upload_experiment_result(self, result_dict: dict) -> dict:
        """Uploads a new evaluation experiment result to the server.

        Args:
            result_dict (dict): experiment result to be uploaded

        Returns:
            dict: newly created experiment result
        """
        url = f"{self.server_url}/evaluation_experiments/results/"
        error_msg = "could not upload experiment result"
        return self.__post(url, json=result_dict, error_msg=error_msg)

    def update_experiment_result(self, result_id: int, data: dict):
        """Updates an evaluation experiment result

        Args:
            result_id (int): Experiment result ID
            data (dict): Experiment result data. Can be a partial update
        """
        url = f"{self.server_url}/evaluation_experiments/results/{result_id}/"
        error_msg = "Could not update experiment result"
        return self.__put(url, json=data, error_msg=error_msg)

    def upload_aggregator(self, aggregator_dict: dict) -> int:
        """Uploads a new aggregator to the server.

        Args:
            benchmark_dict (dict): benchmark_data to be uploaded

        Returns:
            int: UID of newly created benchmark
        """
        url = f"{self.server_url}/aggregators/"
        error_msg = "could not upload aggregator"
        return self.__post(url, json=aggregator_dict, error_msg=error_msg)

    def upload_ca(self, ca_dict: dict) -> int:
        """Uploads a new ca to the server.

        Args:
            benchmark_dict (dict): benchmark_data to be uploaded

        Returns:
            int: UID of newly created benchmark
        """
        url = f"{self.server_url}/cas/"
        error_msg = "could not upload ca"
        return self.__post(url, json=ca_dict, error_msg=error_msg)

    def upload_encrypted_key(self, key_dict) -> int:
        """Uploads a new Encrypted Key to the server."""
        return self.upload_many_encrypted_keys([key_dict])

    def upload_many_encrypted_keys(self, key_dict_list: list[dict]):
        """Uploads a list of Encrypted Keys"""
        url = f"{self.server_url}/encrypted_keys/bulk/"
        error_msg = "could not upload Encrypted Keys"
        return self.__post(url, json=key_dict_list, error_msg=error_msg)

    def upload_training_event(self, trainnig_event_dict: dict) -> int:
        """Uploads a new training event to the server.

        Args:
            benchmark_dict (dict): benchmark_data to be uploaded

        Returns:
            int: UID of newly created benchmark
        """
        url = f"{self.server_url}/training/events/"
        error_msg = "could not upload training event"
        return self.__post(url, json=trainnig_event_dict, error_msg=error_msg)

    def upload_asset(self, asset_dict: dict) -> int:
        """Uploads a new asset to the platform

        Args:
            asset_dict (dict): Dictionary containing asset data

        Returns:
            int: id of the created asset instance
        """
        url = f"{self.server_url}/assets/"
        error_msg = "could not upload asset"
        return self.__post(url, json=asset_dict, error_msg=error_msg)

    def upload_model(self, model_dict: dict) -> int:
        """Uploads a new model to the platform

        Args:
            model_dict (dict): Dictionary containing model data

        Returns:
            int: id of the created model instance
        """
        url = f"{self.server_url}/models/"
        error_msg = "could not upload model"
        return self.__post(url, json=model_dict, error_msg=error_msg)

    def upload_certificate(self, certificate_dict: dict) -> int:
        """Uploads a new training event to the server.

        Args:
            certificate_dict (dict): certificate data to be uploaded

        Returns:
            int: UID of newly created benchmark
        """
        url = f"{self.server_url}/certificates/"
        error_msg = "could not upload certificate"
        return self.__post(url, json=certificate_dict, error_msg=error_msg)

    # Association creation
    def associate_benchmark_dataset(
        self, data_uid: int, benchmark_uid: int, metadata: dict = {}
    ):
        """Create a Dataset Benchmark association

        Args:
            data_uid (int): Registered dataset UID
            benchmark_uid (int): Benchmark UID
            metadata (dict, optional): Additional metadata. Defaults to {}.
        """
        url = f"{self.server_url}/datasets/benchmarks/"
        data = {
            "dataset": data_uid,
            "benchmark": benchmark_uid,
            "approval_status": Status.PENDING.value,
            "metadata": metadata,
        }
        error_msg = "Could not associate dataset to benchmark"
        return self.__post(url, json=data, error_msg=error_msg)

    def associate_benchmark_model(
        self, model_uid: int, benchmark_uid: int, metadata: dict = {}
    ):
        """Create a Model-Benchmark association

        Args:
            model_uid (int): Model UID
            benchmark_uid (int): Benchmark UID
            metadata (dict, optional): Additional metadata. Defaults to {}.
        """
        url = f"{self.server_url}/models/benchmarks/"
        data = {
            "approval_status": Status.PENDING.value,
            "model": model_uid,
            "benchmark": benchmark_uid,
            "metadata": metadata,
        }
        error_msg = "Could not associate model to benchmark"
        return self.__post(url, json=data, error_msg=error_msg)

    def associate_training_dataset(self, data_uid: int, training_exp_id: int):
        """Create a Dataset experiment association

        Args:
            data_uid (int): Registered dataset UID
            benchmark_uid (int): Benchmark UID
            metadata (dict, optional): Additional metadata. Defaults to {}.
        """
        url = f"{self.server_url}/datasets/training/"
        data = {
            "dataset": data_uid,
            "training_exp": training_exp_id,
            "approval_status": Status.PENDING.value,
        }
        error_msg = "Could not associate dataset to training_exp"
        return self.__post(url, json=data, error_msg=error_msg)

    # updates associations
    def update_benchmark_dataset_association(
        self, benchmark_uid: int, dataset_uid: int, data: str
    ):
        """Approves a dataset association

        Args:
            dataset_uid (int): Dataset UID
            benchmark_uid (int): Benchmark UID
            status (str): Approval status to set for the association
        """
        url = f"{self.server_url}/datasets/{dataset_uid}/benchmarks/{benchmark_uid}/"
        error_msg = f"Could not update association: dataset {dataset_uid}, benchmark {benchmark_uid}"
        self.__put(url, json=data, error_msg=error_msg)

    def update_benchmark_model_association(
        self, benchmark_uid: int, model_uid: int, data: dict
    ):
        """Approves a model association

        Args:
            model_uid (int): Model UID
            benchmark_uid (int): Benchmark UID
            status (str): Approval status to set for the association
        """
        url = f"{self.server_url}/models/{model_uid}/benchmarks/{benchmark_uid}/"
        error_msg = f"Could not update association: model {model_uid}, benchmark {benchmark_uid}"
        self.__put(url, json=data, error_msg=error_msg)

    def update_training_dataset_association(
        self, training_exp_id: int, dataset_uid: int, data: dict
    ):
        """Approves a training dataset association

        Args:
            dataset_uid (int): Dataset UID
            benchmark_uid (int): Benchmark UID
            status (str): Approval status to set for the association
        """
        url = f"{self.server_url}/datasets/{dataset_uid}/training/{training_exp_id}/"
        error_msg = (
            "Could not approve association: dataset"
            f"{dataset_uid}, training_exp {training_exp_id}"
        )
        self.__put(url, json=data, error_msg=error_msg)

    # update objects
    def update_dataset(self, dataset_id: int, data: dict):
        url = f"{self.server_url}/datasets/{dataset_id}/"
        error_msg = "Could not update dataset"
        return self.__put(url, json=data, error_msg=error_msg)

    def update_training_exp(self, training_exp_id: int, data: dict):
        url = f"{self.server_url}/training/{training_exp_id}/"
        error_msg = "Could not update training experiment"
        return self.__put(url, json=data, error_msg=error_msg)

    def update_training_event(self, training_event_id: int, data: dict):
        url = f"{self.server_url}/training/events/{training_event_id}/"
        error_msg = "Could not update training event"
        return self.__put(url, json=data, error_msg=error_msg)

    def update_benchmark(self, benchmark_id: int, data: dict):
        url = f"{self.server_url}/benchmarks/{benchmark_id}/"
        error_msg = "Could not update benchmark"
        return self.__put(url, json=data, error_msg=error_msg)

    def update_certificate(self, certificate_id: int, data: dict):
        url = f"{self.server_url}/certificates/{certificate_id}/"
        error_msg = "Could not update certificate"
        return self.__put(url, json=data, error_msg=error_msg)

    def update_encrypted_key(self, key_id: int, data: dict):
        return self.update_many_encrypted_keys([{**data, "id": key_id}])

    def update_many_encrypted_keys(self, data: list[dict]):
        url = f"{self.server_url}/encrypted_keys/bulk/"
        error_msg = "Could not update encrypted keys"
        return self.__put(url, json=data, error_msg=error_msg)

    def update_asset(self, asset_id: int, data: dict):
        url = f"{self.server_url}/assets/{asset_id}/"
        error_msg = "Could not update asset"
        return self.__put(url, json=data, error_msg=error_msg)

    def update_model(self, model_id: int, data: dict):
        url = f"{self.server_url}/models/{model_id}/"
        error_msg = "Could not update model"
        return self.__put(url, json=data, error_msg=error_msg)

    def update_user(self, user_id: int, data: dict):
        url = f"{self.server_url}/users/{user_id}/"
        error_msg = "Could not update user"
        return self.__put(url, json=data, error_msg=error_msg)

    # misc
    def get_user_metadata(self, user_id: int) -> dict:
        """Retrieves a specific user's metadata

        Args:
            user_id (int): User ID

        Returns:
            dict: User metadata
        """
        url = f"{self.server_url}/users/{user_id}/metadata/"
        error_msg = "Could not retrieve user metadata"
        return self.__get(url, error_msg)

    def get_benchmark_executions(self, benchmark_id: int, filters=dict()) -> dict:
        """Retrieves all executions for a given benchmark

        Args:
            benchmark_id (int): benchmark ID to retrieve executions from

        Returns:
            dict: dictionary with the contents of each execution in the specified benchmark
        """
        url = f"{self.server_url}/benchmarks/{benchmark_id}/results/"
        error_msg = "Could not get benchmark executions"
        return self.__get_list(url, filters=filters, error_msg=error_msg)

    def get_evaluation_experiment_results(
        self, experiment_id: int, filters=dict()
    ) -> List[dict]:
        """Retrieves all results of a given evaluation experiment

        Args:
            experiment_id (int): evaluation experiment ID to retrieve results from

        Returns:
            List[dict]: List of experiment results
        """
        url = f"{self.server_url}/evaluation_experiments/{experiment_id}/results/"
        error_msg = "Could not get evaluation experiment results"
        return self.__get_list(url, filters=filters, error_msg=error_msg)

    def get_mlcube_datasets(self, mlcube_id: int, filters=dict()) -> dict:
        """Retrieves all datasets that have the specified mlcube as the prep mlcube

        Args:
            mlcube_id (int): mlcube ID to retrieve datasets from

        Returns:
            dict: dictionary with the contents of each dataset
        """
        url = f"{self.server_url}/mlcubes/{mlcube_id}/datasets/"
        error_msg = "Could not get mlcube datasets"
        return self.__get_list(url, filters=filters, error_msg=error_msg)

    def get_training_datasets_associations(
        self, training_exp_id: int, filters=dict()
    ) -> dict:
        """Retrieves all datasets for a given training_exp

        Args:
            benchmark_id (int): benchmark ID to retrieve results from

        Returns:
            dict: dictionary with the contents of each result in the specified benchmark
        """
        url = f"{self.server_url}/training/{training_exp_id}/datasets/"
        error_msg = "Could not get training experiment datasets associations"
        return self.__get_list(url, filters=filters, error_msg=error_msg)

    def get_benchmark_models_associations(
        self, benchmark_uid: int, filters=dict()
    ) -> List[int]:
        """Retrieves all the model associations of a benchmark.

        Args:
            benchmark_uid (int): UID of the desired benchmark

        Returns:
            list[int]: List of benchmark model associations
        """
        url = f"{self.server_url}/benchmarks/{benchmark_uid}/models/"
        error_msg = "Could not get benchmark models associations"
        return self.__get_list(url, filters=filters, error_msg=error_msg)

    def get_benchmark_datasets_associations(
        self, benchmark_uid: int, filters=dict()
    ) -> List[int]:
        """Retrieves all the dataset associations of a benchmark.

        Args:
            benchmark_uid (int): UID of the desired benchmark

        Returns:
            list[int]: List of benchmark dataset associations
        """
        url = f"{self.server_url}/benchmarks/{benchmark_uid}/datasets/"
        error_msg = "Could not get benchmark datasets associations"
        return self.__get_list(url, filters=filters, error_msg=error_msg)

    def get_training_datasets_with_users(
        self, training_exp_id: int, filters=dict()
    ) -> dict:
        """Retrieves all datasets for a given training_exp and their owner information

        Args:
            training_exp_id (int): training exp ID

        Returns:
            dict: dictionary with the contents of dataset IDs and owner info
        """
        url = f"{self.server_url}/training/{training_exp_id}/participants_info/"
        error_msg = "Could not get training experiment participants info"
        return self.__get_list(url, filters=filters, error_msg=error_msg)

    def get_training_datasets_certificates(
        self, training_exp_id: int, filters=dict()
    ) -> List[dict]:
        """Retrieves certificates of Data Owners associated with a given training experiment"""
        url = f"{self.server_url}/training/{training_exp_id}/datasets_certificates/"
        error_msg = f"Could not retrieve certificates from Training Experiment {training_exp_id}"
        return self.__get_list(url=url, filters=filters, error_msg=error_msg)

    def get_benchmark_datasets_with_users(
        self, benchmark_id: int, filters=dict()
    ) -> dict:
        """Retrieves all datasets for a given benchmark and their owner information

        Args:
            benchmark_id (int): benchmark ID

        Returns:
            dict: dictionary with the contents of dataset IDs and owner info
        """
        url = f"{self.server_url}/benchmarks/{benchmark_id}/participants_info/"
        error_msg = "Could not get benchmark participants info"
        return self.__get_list(url, filters=filters, error_msg=error_msg)

    def get_benchmark_datasets_certificates(
        self, benchmark_id: int, filters=dict()
    ) -> List[dict]:
        """Retrieves certificates of Data Owners associated with a given benchmark"""
        url = f"{self.server_url}/benchmarks/{benchmark_id}/datasets_certificates/"
        error_msg = f"Could not retrieve certificates from Benchmark {benchmark_id}"
        return self.__get_list(url=url, filters=filters, error_msg=error_msg)

    def get_certificate_encrypted_keys(
        self, certificate_id: int, filters=dict()
    ) -> List[dict]:
        """Retrieves encrypted keys associated with a certificate"""
        url = f"{self.server_url}/certificates/{certificate_id}/encrypted_keys/"
        error_msg = f"Could not retrieve encrypted keys of certificate {certificate_id}"
        return self.__get_list(url=url, filters=filters, error_msg=error_msg)

    def get_model_benchmarks_associations(
        self, model_uid: int, filters=dict()
    ) -> List[int]:
        """Retrieves all the benchmark associations of a model.

        Args:
            model_uid (int): UID of the desired model

        Returns:
            list[int]: List of benchmark model associations
        """
        url = f"{self.server_url}/models/{model_uid}/benchmarks/"
        error_msg = "Could not get model benchmarks associations"
        return self.__get_list(url, filters=filters, error_msg=error_msg)

    def get_dataset_benchmarks_associations(
        self, dataset_uid: int, filters=dict()
    ) -> List[int]:
        """Retrieves all the benchmark associations of a dataset.

        Args:
            dataset_uid (int): UID of the desired dataset

        Returns:
            list[int]: List of benchmark dataset associations
        """
        url = f"{self.server_url}/datasets/{dataset_uid}/benchmarks/"
        error_msg = "Could not get dataset benchmarks associations"
        return self.__get_list(url, filters=filters, error_msg=error_msg)

    def get_benchmarks_count(self, filters=dict(), is_owner=False) -> int:
        """Retrieves the count of benchmarks in the platform.

        Returns:
            int: count of all benchmarks.
        """
        if is_owner:
            url = f"{self.server_url}/me/benchmarks/"
        else:
            url = f"{self.server_url}/benchmarks/"
        error_msg = "Could not retrieve benchmarks count"
        return self.__get_count(url, filters=filters, error_msg=error_msg)

    def get_cubes_count(self, filters=dict(), is_owner=False) -> int:
        """Retrieves the count of MLCubes in the platform.

        Returns:
            int: count of all MLCubes.
        """
        if is_owner:
            url = f"{self.server_url}/me/mlcubes/"
        else:
            url = f"{self.server_url}/mlcubes/"
        error_msg = "Could not retrieve mlcubes count"
        return self.__get_count(url, filters=filters, error_msg=error_msg)

    def get_datasets_count(self, filters=dict(), is_owner=False) -> int:
        """Retrieves the count of datasets in the platform.

        Returns:
            int: count of all datasets.
        """
        if is_owner:
            url = f"{self.server_url}/me/datasets/"
        else:
            url = f"{self.server_url}/datasets/"
        error_msg = "Could not retrieve datasets count"
        return self.__get_count(url, filters=filters, error_msg=error_msg)

    def get_models_count(self, filters=dict(), is_owner=False) -> int:
        """Retrieves the count of models in the platform.

        Returns:
            int: count of all models.
        """
        if is_owner:
            url = f"{self.server_url}/me/models/"
        else:
            url = f"{self.server_url}/models/"
        error_msg = "Could not retrieve models count"
        return self.__get_count(url, filters=filters, error_msg=error_msg)

    def get_aggregators_count(self, filters=dict(), is_owner=False) -> int:
        """Retrieves the count of aggregators in the platform.

        Returns:
            int: count of all aggregators.
        """
        if is_owner:
            url = f"{self.server_url}/me/aggregators/"
        else:
            url = f"{self.server_url}/aggregators/"
        error_msg = "Could not retrieve aggregators count"
        return self.__get_count(url, filters=filters, error_msg=error_msg)

    def get_experiments_count(self, filters=dict(), is_owner=False) -> int:
        """Retrieves the count of training experiments in the platform.

        Returns:
            int: count of all training experiments.
        """
        if is_owner:
            url = f"{self.server_url}/me/training/"
        else:
            url = f"{self.server_url}/training/"
        error_msg = "Could not retrieve training experiments count"
        return self.__get_count(url, filters=filters, error_msg=error_msg)

    def get_evaluation_experiments_count(self, filters=dict(), is_owner=False) -> int:
        """Retrieves the count of evaluation experiments in the platform.

        Returns:
            int: count of all evaluation experiments.
        """
        if is_owner:
            url = f"{self.server_url}/me/evaluation_experiments/"
        else:
            url = f"{self.server_url}/evaluation_experiments/"
        error_msg = "Could not retrieve evaluation experiments count"
        return self.__get_count(url, filters=filters, error_msg=error_msg)
