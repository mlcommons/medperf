import os
import pytest
from medperf.exceptions import CleanExit, InvalidEntityError
from medperf.commands.dataset.submit_public import PublicDataCreation
from medperf.entities.dataset import Dataset

PATCH_SUBMIT = "medperf.commands.dataset.submit_public.{}"
URL = "https://test.test/public.tar.gz"
TARBALL_HASH = "tarball_hash"
FOLDERS_HASH = "folders_hash"
PUBLIC_FOLDER = "/tmp/public"


@pytest.fixture
def creation(comms, ui):
    return PublicDataCreation(URL, "name", "description", "location", False)


def create_public_folder(fs, paths_file=True):
    fs.create_dir(os.path.join(PUBLIC_FOLDER, "data"))
    fs.create_dir(os.path.join(PUBLIC_FOLDER, "labels"))
    if paths_file:
        fs.create_file(
            os.path.join(PUBLIC_FOLDER, "paths.yaml"),
            contents="data_path: data\nlabels_path: labels\n",
        )


def test_calculate_hashes_sets_tarball_and_folders_hashes(mocker, creation, fs):
    # Arrange
    create_public_folder(fs)
    mocker.patch(
        PATCH_SUBMIT.format("resources.get_public_dataset"),
        return_value=(PUBLIC_FOLDER, TARBALL_HASH),
    )
    hash_spy = mocker.patch(
        PATCH_SUBMIT.format("get_folders_hash"), return_value=FOLDERS_HASH
    )

    # Act
    creation.calculate_hashes()

    # Assert
    assert creation.tarball_hash == TARBALL_HASH
    assert creation.generated_uid == FOLDERS_HASH
    hash_spy.assert_called_once_with(
        [os.path.join(PUBLIC_FOLDER, "data"), os.path.join(PUBLIC_FOLDER, "labels")]
    )


def test_calculate_hashes_deletes_downloaded_data(mocker, creation, fs):
    # Arrange
    create_public_folder(fs)
    mocker.patch(
        PATCH_SUBMIT.format("resources.get_public_dataset"),
        return_value=(PUBLIC_FOLDER, TARBALL_HASH),
    )
    mocker.patch(PATCH_SUBMIT.format("get_folders_hash"), return_value=FOLDERS_HASH)

    # Act
    creation.calculate_hashes()

    # Assert
    assert not os.path.exists(PUBLIC_FOLDER)


def test_calculate_hashes_fails_without_paths_file(mocker, creation, fs):
    # Arrange
    create_public_folder(fs, paths_file=False)
    mocker.patch(
        PATCH_SUBMIT.format("resources.get_public_dataset"),
        return_value=(PUBLIC_FOLDER, TARBALL_HASH),
    )

    # Act & Assert
    with pytest.raises(InvalidEntityError):
        creation.calculate_hashes()


@pytest.mark.parametrize(
    "paths_contents",
    [
        "data_path: data\n",
        "- data\n- labels\n",
        "data_path: ../outside\nlabels_path: labels\n",
        "data_path: /tmp/outside\nlabels_path: labels\n",
        "data_path: .\nlabels_path: labels\n",
        "data_path: data\nlabels_path: data\n",
        "data_path: data\nlabels_path: data/labels\n",
    ],
)
def test_calculate_hashes_fails_for_invalid_paths_and_deletes_data(
    mocker, creation, fs, paths_contents
):
    # Arrange
    create_public_folder(fs, paths_file=False)
    fs.create_dir(os.path.join(PUBLIC_FOLDER, "data", "labels"))
    fs.create_dir("/tmp/outside")
    fs.create_file(os.path.join(PUBLIC_FOLDER, "paths.yaml"), contents=paths_contents)
    mocker.patch(
        PATCH_SUBMIT.format("resources.get_public_dataset"),
        return_value=(PUBLIC_FOLDER, TARBALL_HASH),
    )

    # Act & Assert
    with pytest.raises(InvalidEntityError):
        creation.calculate_hashes()
    assert not os.path.exists(PUBLIC_FOLDER)
    assert os.path.exists("/tmp/outside")


def test_create_dataset_object_creates_operational_public_dataset(creation):
    # Arrange
    creation.tarball_hash = TARBALL_HASH
    creation.generated_uid = FOLDERS_HASH

    # Act
    creation.create_dataset_object()

    # Assert
    dataset = creation.dataset
    assert dataset.is_public
    assert dataset.tarball_url == URL
    assert dataset.tarball_hash == TARBALL_HASH
    assert dataset.generated_uid == FOLDERS_HASH
    assert dataset.input_data_hash == FOLDERS_HASH
    assert dataset.data_preparation_mlcube is None
    assert dataset.state == "OPERATION"
    assert dataset.submitted_as_prepared


@pytest.mark.parametrize("approved", [True, False])
def test_upload_uploads_only_if_approved(mocker, creation, approved):
    # Arrange
    creation.tarball_hash = TARBALL_HASH
    creation.generated_uid = FOLDERS_HASH
    creation.create_dataset_object()
    mocker.patch(PATCH_SUBMIT.format("approval_prompt"), return_value=approved)
    upload_spy = mocker.patch.object(Dataset, "upload", return_value={})

    # Act & Assert
    if approved:
        creation.upload()
        upload_spy.assert_called_once()
    else:
        with pytest.raises(CleanExit):
            creation.upload()
        upload_spy.assert_not_called()
