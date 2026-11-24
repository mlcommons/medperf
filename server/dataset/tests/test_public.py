from rest_framework import status

from medperf.tests import MedPerfTest


class PublicDatasetTest(MedPerfTest):
    def setUp(self):
        super(PublicDatasetTest, self).setUp()
        # setup users
        data_owner = "data_owner"
        other_user = "other_user"
        self.create_user(data_owner)
        self.create_user(other_user)

        # setup globals
        self.data_owner = data_owner
        self.other_user = other_user
        self.url = self.api_prefix + "/datasets/"
        self.set_credentials(data_owner)

    def test_public_dataset_is_created_as_operational(self):
        # Arrange
        testdataset = self.mock_public_dataset()

        # Act
        response = self.client.post(self.url, testdataset, format="json")

        # Assert
        self.assertEqual(response.status_code, status.HTTP_201_CREATED)
        self.assertEqual(response.data["state"], "OPERATION")
        self.assertTrue(response.data["is_public"])
        self.assertIsNone(response.data["data_preparation_mlcube"])

    def test_public_dataset_requires_tarball_url_and_hash(self):
        for field in ["tarball_url", "tarball_hash"]:
            # Arrange
            testdataset = self.mock_public_dataset(**{field: ""})

            # Act
            response = self.client.post(self.url, testdataset, format="json")

            # Assert
            self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)

    def test_public_dataset_cannot_have_prep_mlcube(self):
        # Arrange
        prep = self.create_mlcube(self.mock_mlcube(name="prep")).data
        testdataset = self.mock_public_dataset(data_preparation_mlcube=prep["id"])

        # Act
        response = self.client.post(self.url, testdataset, format="json")

        # Assert
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)

    def test_public_dataset_must_be_submitted_as_prepared(self):
        # Arrange
        testdataset = self.mock_public_dataset(submitted_as_prepared=False)

        # Act
        response = self.client.post(self.url, testdataset, format="json")

        # Assert
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)

    def test_public_dataset_with_same_generated_uid_is_rejected(self):
        # Arrange
        testdataset = self.mock_public_dataset()
        self.create_dataset(testdataset)
        testdataset = self.mock_public_dataset(name="other")

        # Act
        response = self.client.post(self.url, testdataset, format="json")

        # Assert
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)

    def test_regular_dataset_requires_prep_mlcube(self):
        # Arrange
        testdataset = self.mock_dataset(data_preparation_mlcube=None)

        # Act
        response = self.client.post(self.url, testdataset, format="json")

        # Assert
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)

    def test_regular_dataset_cannot_have_tarball_url(self):
        # Arrange
        prep = self.create_mlcube(self.mock_mlcube(name="prep")).data
        testdataset = self.mock_dataset(data_preparation_mlcube=prep["id"])
        testdataset["tarball_url"] = "https://test.test/data.tar.gz"

        # Act
        response = self.client.post(self.url, testdataset, format="json")

        # Assert
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)

    def test_other_users_can_retrieve_public_dataset(self):
        # Arrange
        dataset = self.create_dataset(self.mock_public_dataset()).data
        self.set_credentials(self.other_user)

        # Act
        response = self.client.get(f"{self.url}{dataset['id']}/")

        # Assert
        self.assertEqual(response.status_code, status.HTTP_200_OK)

    def test_datasets_can_be_filtered_by_is_public(self):
        # Arrange
        prep = self.create_mlcube(self.mock_mlcube(name="prep")).data
        self.create_dataset(self.mock_dataset(data_preparation_mlcube=prep["id"]))
        public_dataset = self.create_dataset(self.mock_public_dataset()).data

        # Act
        response = self.client.get(self.url, {"is_public": True})

        # Assert
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        ids = [dataset["id"] for dataset in response.data["results"]]
        self.assertEqual(ids, [public_dataset["id"]])

    def test_public_dataset_fields_cannot_be_updated(self):
        # Arrange
        dataset = self.create_dataset(self.mock_public_dataset()).data
        url = f"{self.url}{dataset['id']}/"

        # Act
        self.client.put(url, {"tarball_url": "https://new.url"}, format="json")
        response = self.client.get(url)

        # Assert
        self.assertEqual(response.data["tarball_url"], dataset["tarball_url"])

    def test_public_dataset_cannot_be_associated_with_a_benchmark(self):
        # Arrange
        dataset = self.create_dataset(self.mock_public_dataset()).data
        _, _, _, benchmark = self.shortcut_create_benchmark(
            self.other_user, self.other_user, self.other_user, self.other_user
        )
        association = self.mock_dataset_association(benchmark["id"], dataset["id"])

        # Act
        response = self.client.post(
            self.api_prefix + "/datasets/benchmarks/", association, format="json"
        )

        # Assert
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
