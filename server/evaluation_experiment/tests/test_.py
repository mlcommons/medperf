from rest_framework import status

from medperf.tests import MedPerfTest


class EvaluationExperimentTest(MedPerfTest):
    def setUp(self):
        super(EvaluationExperimentTest, self).setUp()
        # setup users
        exp_owner = "exp_owner"
        other_user = "other_user"
        self.create_user(exp_owner)
        self.create_user(other_user)

        # setup globals
        self.exp_owner = exp_owner
        self.other_user = other_user
        self.url = self.api_prefix + "/evaluation_experiments/"
        self.results_url = self.url + "results/"
        self.set_credentials(exp_owner)

    def create_experiment(self, **kwargs):
        experiment = self.mock_evaluation_experiment(**kwargs)
        response = self.client.post(self.url, experiment, format="json")
        self.assertEqual(response.status_code, status.HTTP_201_CREATED)
        return response.data

    def create_result_components(self, public=True):
        """Creates a dataset, a model and a metrics container"""
        if public:
            dataset = self.mock_public_dataset()
        else:
            prep = self.create_mlcube(self.mock_mlcube(name="prep")).data
            dataset = self.mock_dataset(data_preparation_mlcube=prep["id"])
        dataset = self.create_dataset(dataset).data
        model = self.create_model(
            self.mock_model(name="model", container_config={"model": "model"})
        ).data
        evaluator = self.create_mlcube(
            self.mock_mlcube(name="eval", container_config={"eval": "eval"})
        ).data
        return dataset["id"], model["id"], evaluator["id"]


class EvaluationExperimentListTest(EvaluationExperimentTest):
    """Test module for /evaluation_experiments/"""

    def test_created_experiment_fields_are_saved_as_expected(self):
        # Arrange
        experiment = self.mock_evaluation_experiment()

        # Act
        response = self.client.post(self.url, experiment, format="json")

        # Assert
        self.assertEqual(response.status_code, status.HTTP_201_CREATED)
        for k, v in experiment.items():
            self.assertEqual(response.data[k], v, f"Unexpected value for {k}")

    def test_experiment_name_is_unique(self):
        # Arrange
        self.create_experiment()

        # Act
        response = self.client.post(
            self.url, self.mock_evaluation_experiment(), format="json"
        )

        # Assert
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)

    def test_all_users_can_list_experiments(self):
        # Arrange
        experiment = self.create_experiment()
        self.set_credentials(self.other_user)

        # Act
        response = self.client.get(self.url)

        # Assert
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(response.data["results"][0]["id"], experiment["id"])

    def test_only_owner_can_update_experiment(self):
        # Arrange
        experiment = self.create_experiment()
        url = f"{self.url}{experiment['id']}/"

        # Act
        self.set_credentials(self.other_user)
        other_response = self.client.put(url, {"description": "x"}, format="json")
        self.set_credentials(self.exp_owner)
        owner_response = self.client.put(url, {"description": "y"}, format="json")

        # Assert
        self.assertEqual(other_response.status_code, status.HTTP_403_FORBIDDEN)
        self.assertEqual(owner_response.status_code, status.HTTP_200_OK)
        self.assertEqual(owner_response.data["description"], "y")


class ExperimentResultTest(EvaluationExperimentTest):
    """Test module for /evaluation_experiments/results/"""

    def test_owner_can_create_result_on_public_dataset(self):
        # Arrange
        experiment = self.create_experiment()
        dataset, model, evaluator = self.create_result_components()
        result = self.mock_experiment_result(
            experiment["id"], dataset, model, evaluator
        )

        # Act
        response = self.client.post(self.results_url, result, format="json")

        # Assert
        self.assertEqual(response.status_code, status.HTTP_201_CREATED)
        self.assertFalse(response.data["finalized"])

    def test_other_users_cannot_create_results(self):
        # Arrange
        experiment = self.create_experiment()
        dataset, model, evaluator = self.create_result_components()
        result = self.mock_experiment_result(
            experiment["id"], dataset, model, evaluator
        )
        self.set_credentials(self.other_user)

        # Act
        response = self.client.post(self.results_url, result, format="json")

        # Assert
        self.assertEqual(response.status_code, status.HTTP_403_FORBIDDEN)

    def test_result_cannot_be_created_on_non_public_dataset(self):
        # Arrange
        experiment = self.create_experiment()
        dataset, model, evaluator = self.create_result_components(public=False)
        result = self.mock_experiment_result(
            experiment["id"], dataset, model, evaluator
        )

        # Act
        response = self.client.post(self.results_url, result, format="json")

        # Assert
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)

    def test_submitting_results_finalizes_the_result(self):
        # Arrange
        experiment = self.create_experiment()
        dataset, model, evaluator = self.create_result_components()
        result = self.mock_experiment_result(
            experiment["id"], dataset, model, evaluator
        )
        result = self.client.post(self.results_url, result, format="json").data
        url = f"{self.results_url}{result['id']}/"

        # Act
        response = self.client.put(url, {"results": {"acc": 1}}, format="json")
        second_response = self.client.put(
            url, {"results": {"acc": 2}}, format="json"
        )

        # Assert
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertTrue(response.data["finalized"])
        self.assertIsNotNone(response.data["finalized_at"])
        self.assertEqual(second_response.status_code, status.HTTP_400_BAD_REQUEST)

    def test_all_users_can_see_experiment_results(self):
        # Arrange
        experiment = self.create_experiment()
        dataset, model, evaluator = self.create_result_components()
        result = self.mock_experiment_result(
            experiment["id"], dataset, model, evaluator
        )
        result = self.client.post(self.results_url, result, format="json").data
        self.set_credentials(self.other_user)

        # Act
        detail_response = self.client.get(f"{self.results_url}{result['id']}/")
        list_response = self.client.get(f"{self.url}{experiment['id']}/results/")

        # Assert
        self.assertEqual(detail_response.status_code, status.HTTP_200_OK)
        self.assertEqual(list_response.status_code, status.HTTP_200_OK)
        self.assertEqual(list_response.data["results"][0]["id"], result["id"])

    def test_other_users_cannot_update_results(self):
        # Arrange
        experiment = self.create_experiment()
        dataset, model, evaluator = self.create_result_components()
        result = self.mock_experiment_result(
            experiment["id"], dataset, model, evaluator
        )
        result = self.client.post(self.results_url, result, format="json").data
        self.set_credentials(self.other_user)

        # Act
        response = self.client.put(
            f"{self.results_url}{result['id']}/",
            {"results": {"acc": 1}},
            format="json",
        )

        # Assert
        self.assertEqual(response.status_code, status.HTTP_403_FORBIDDEN)

    def test_experiment_results_can_be_filtered_by_model(self):
        # Arrange
        experiment = self.create_experiment()
        dataset, model, evaluator = self.create_result_components()
        other_model = self.create_model(
            self.mock_model(name="other", container_config={"other": "other"})
        ).data
        for model_id in [model, other_model["id"]]:
            result = self.mock_experiment_result(
                experiment["id"], dataset, model_id, evaluator
            )
            self.client.post(self.results_url, result, format="json")

        # Act
        response = self.client.get(
            f"{self.url}{experiment['id']}/results/", {"model": model}
        )

        # Assert
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(len(response.data["results"]), 1)
        self.assertEqual(response.data["results"][0]["model"], model)
