import os
import shutil
from medperf import config
from medperf.exceptions import ExecutionError, InvalidArgumentError
import pytest

from medperf.tests.mocks.dataset import TestDataset
from medperf.commands.dataset.import_dataset import ImportDataset
from medperf.utils import get_folders_hash
import yaml

PATCH_IMPORT = "medperf.commands.dataset.import_dataset.{}"


@pytest.fixture
def dataset():
    dset = TestDataset(id=None, state="DEVELOPMENT")
    return dset


@pytest.fixture
def import_dataset(mocker, dataset):
    mocker.patch(PATCH_IMPORT.format("Dataset.get"), return_value=dataset)
    dataclass = ImportDataset("", "", None)
    return dataclass


def test_import_fails_if_input_path_not_provided_for_development_datasets(
    import_dataset,
):

    # Act & Assert
    with pytest.raises(InvalidArgumentError):
        import_dataset.validate_input()


def test_import_fails_if_input_path_does_not_exist(import_dataset):

    # Arrange
    import_dataset.input_path = "/test.gz"

    # Act & Assert
    with pytest.raises(InvalidArgumentError):
        import_dataset.validate_input()


def test_import_fails_if_input_path_is_not_a_file(import_dataset):

    # Arrange
    import_dataset.input_path = "/testfolder"
    os.makedirs(import_dataset.input_path)

    # Act & Assert
    with pytest.raises(InvalidArgumentError):
        import_dataset.validate_input()


def test_import_fails_if_raw_data_path_is_not_provided(import_dataset, fs):

    # Arrange
    import_dataset.input_path = "/test.gz"
    fs.create_file(import_dataset.input_path)
    import_dataset.raw_data_path = None

    # Act & Assert
    with pytest.raises(InvalidArgumentError):
        import_dataset.validate_input()


def test_import_fails_if_raw_data_path_exist_and_not_empty(import_dataset, fs):

    # Arrange
    import_dataset.input_path = "/test.gz"
    fs.create_file(import_dataset.input_path)
    import_dataset.raw_data_path = "/test"
    os.makedirs(import_dataset.raw_data_path)
    fs.create_file(os.path.join(import_dataset.raw_data_path, "test"))

    # Act & Assert
    with pytest.raises(InvalidArgumentError):
        import_dataset.validate_input()


def test_import_fails_if_raw_data_path_is_a_file(import_dataset, fs):

    # Arrange
    import_dataset.input_path = "/test.gz"
    fs.create_file(import_dataset.input_path)

    import_dataset.raw_data_path = "/test.file"
    fs.create_file(import_dataset.raw_data_path)

    # Act & Assert
    with pytest.raises(InvalidArgumentError):
        import_dataset.validate_input()


def test_import_dataset_with_non_tar_file(import_dataset, fs):

    # Arrange
    import_dataset.input_path = "/testfile"
    fs.create_file(import_dataset.input_path)

    # Act & Assert
    with pytest.raises(ExecutionError):
        import_dataset.untar_files()


def test_import_fails_if_archive_config_does_not_exist(import_dataset):

    # Arrange
    import_dataset.tarfiles = "/some_empty_folder"
    os.makedirs(import_dataset.tarfiles)

    # Act & Assert
    with pytest.raises(
        ExecutionError, match="Dataset archive is invalid, config file doesn't exist"
    ):
        import_dataset.validate()


def test_import_fails_if_archive_config_has_no_dataset_key(mocker, fs, import_dataset):

    # Arrange
    import_dataset.tarfiles = "/some_empty_folder"
    os.makedirs(import_dataset.tarfiles)
    config_file = os.path.join(import_dataset.tarfiles, config.archive_config_filename)
    contents = yaml.dump({})
    fs.create_file(config_file, contents=contents)

    # Act & Assert
    with pytest.raises(
        InvalidArgumentError, match="Invalid archive config: dataset key not found"
    ):
        import_dataset.validate()


def test_import_fails_if_archive_config_has_no_server_key(mocker, fs, import_dataset):

    # Arrange
    import_dataset.tarfiles = "/some_empty_folder"
    os.makedirs(import_dataset.tarfiles)
    config_file = os.path.join(import_dataset.tarfiles, config.archive_config_filename)
    contents = yaml.dump({"dataset": 1})
    fs.create_file(config_file, contents=contents)

    # Act & Assert
    with pytest.raises(
        InvalidArgumentError, match="Invalid archive config: server key not found"
    ):
        import_dataset.validate()


def test_import_fails_if_archive_config_has_no_raw_data_keys(
    mocker, fs, import_dataset
):

    # Arrange
    import_dataset.dataset.state = "DEVELOPMENT"
    import_dataset.tarfiles = "/some_empty_folder"
    os.makedirs(import_dataset.tarfiles)
    config_file = os.path.join(import_dataset.tarfiles, config.archive_config_filename)
    contents = yaml.dump({"dataset": 1, "server": "some_server"})
    fs.create_file(config_file, contents=contents)

    # Act & Assert
    with pytest.raises(
        InvalidArgumentError, match="Invalid archive config: raw data keys not found"
    ):
        import_dataset.validate()


def test_import_fails_if_archive_config_has_incorrect_data_id(
    mocker, fs, import_dataset
):

    # Arrange
    import_dataset.dataset.state = "DEVELOPMENT"
    import_dataset.dataset_id = 2
    import_dataset.tarfiles = "/some_empty_folder"
    os.makedirs(import_dataset.tarfiles)
    config_file = os.path.join(import_dataset.tarfiles, config.archive_config_filename)
    contents = yaml.dump(
        {
            "dataset": 1,
            "server": "some_server",
            "raw_data": "rawdata",
            "raw_labels": "rawlabels",
        }
    )
    fs.create_file(config_file, contents=contents)

    # Act & Assert
    with pytest.raises(
        InvalidArgumentError,
        match="The archive dataset is '1' while specified dataset is '2'",
    ):
        import_dataset.validate()


def test_import_fails_if_archive_config_has_incorrect_server(
    mocker, fs, import_dataset
):

    # Arrange
    import_dataset.dataset.state = "OPERATION"
    import_dataset.dataset_id = 1
    import_dataset.tarfiles = "/some_empty_folder"
    os.makedirs(import_dataset.tarfiles)
    config_file = os.path.join(import_dataset.tarfiles, config.archive_config_filename)
    contents = yaml.dump({"dataset": 1, "server": "some_server_not_like_config.server"})
    fs.create_file(config_file, contents=contents)

    # Act & Assert
    with pytest.raises(
        InvalidArgumentError, match="Dataset export was done for a different server"
    ):
        import_dataset.validate()


def test_import_fails_if_prepared_data_not_found_in_archive(mocker, fs, import_dataset):

    # Arrange
    import_dataset.dataset.state = "OPERATION"
    import_dataset.dataset_id = 1
    import_dataset.tarfiles = "/some_empty_folder"
    os.makedirs(import_dataset.tarfiles)
    config_file = os.path.join(import_dataset.tarfiles, config.archive_config_filename)
    contents = yaml.dump({"dataset": 1, "server": config.server})
    fs.create_file(config_file, contents=contents)

    # Act & Assert
    with pytest.raises(ExecutionError, match="No prepared dataset in archive"):
        import_dataset.validate()


def test_import_fails_if_data_already_exists(mocker, fs, import_dataset):

    # Arrange
    import_dataset.dataset.state = "OPERATION"
    import_dataset.dataset_id = 1
    import_dataset.tarfiles = "/some_empty_folder"
    os.makedirs("/some_empty_folder/1")
    config_file = os.path.join(import_dataset.tarfiles, config.archive_config_filename)
    contents = yaml.dump({"dataset": 1, "server": config.server})
    fs.create_file(config_file, contents=contents)
    os.makedirs(import_dataset.dataset.data_path)
    os.makedirs(import_dataset.dataset.labels_path)

    # Act & Assert
    with pytest.raises(ExecutionError, match="Dataset '1' already exists locally."):
        import_dataset.validate()


def test_import_fails_if_raw_data_not_found_in_archive(mocker, fs, import_dataset):

    # Arrange
    import_dataset.dataset.state = "DEVELOPMENT"
    import_dataset.dataset_id = 1
    import_dataset.tarfiles = "/some_empty_folder"
    os.makedirs("/some_empty_folder/1")
    config_file = os.path.join(import_dataset.tarfiles, config.archive_config_filename)
    contents = yaml.dump(
        {
            "dataset": 1,
            "server": config.server,
            "raw_data": "rawdata",
            "raw_labels": "rawlabels",
        }
    )
    fs.create_file(config_file, contents=contents)

    # Act & Assert
    with pytest.raises(ExecutionError, match="No raw data in archive"):
        import_dataset.validate()


def _extracted_archive(fs, import_dataset, archive_config, folders=()):
    """Create an extracted archive of dataset 1 with the given config keys and folders."""
    import_dataset.dataset_id = 1
    import_dataset.tarfiles = "/extracted"
    fs.create_file("/extracted/1/data/file", contents="prepared")
    for folder in folders:
        fs.create_file(os.path.join("/extracted", folder, "file"), contents=folder)
    contents = yaml.dump({"dataset": 1, "server": config.server, **archive_config})
    fs.create_file(
        os.path.join("/extracted", config.archive_config_filename), contents=contents
    )


@pytest.mark.parametrize("folder_name", ["/home/user/documents", "../documents", "a/b", ".."])
def test_import_fails_if_archive_config_raw_folder_is_not_a_folder_name(
    fs, import_dataset, folder_name
):

    # Arrange
    import_dataset.dataset.state = "DEVELOPMENT"
    _extracted_archive(
        fs, import_dataset, {"raw_data": folder_name, "raw_labels": "rawlabels"}, ["rawlabels"]
    )

    # Act & Assert
    with pytest.raises(InvalidArgumentError, match="is not a folder name"):
        import_dataset.validate()


def test_import_fails_if_archive_config_raw_folder_links_outside_archive(
    fs, import_dataset
):

    # Arrange
    import_dataset.dataset.state = "DEVELOPMENT"
    _extracted_archive(
        fs, import_dataset, {"raw_data": "rawdata", "raw_labels": "rawdata"}
    )
    os.makedirs("/home/user/documents")
    fs.create_symlink("/extracted/rawdata", "/home/user/documents")

    # Act & Assert
    with pytest.raises(InvalidArgumentError, match="is outside the archive"):
        import_dataset.validate()


def test_import_fails_if_operational_prepared_data_does_not_match_hash(
    fs, import_dataset
):

    # Arrange
    import_dataset.dataset.state = "OPERATION"
    import_dataset.dataset.generated_uid = "hash_of_another_dataset"
    _extracted_archive(fs, import_dataset, {})

    # Act & Assert
    with pytest.raises(ExecutionError, match="doesn't match the registered dataset"):
        import_dataset.validate()


def test_import_accepts_operational_prepared_data_matching_hash(fs, import_dataset):

    # Arrange
    import_dataset.dataset.state = "OPERATION"
    _extracted_archive(fs, import_dataset, {})
    import_dataset.dataset.generated_uid = get_folders_hash(
        ["/extracted/1/data", "/extracted/1/labels"]
    )

    # Act
    import_dataset.validate()

    # Assert
    assert import_dataset.archive_prepared_dataset_path == "/extracted/1"


def test_import_restores_local_dataset_if_moving_prepared_data_fails(
    mocker, fs, import_dataset
):

    # Arrange
    import_dataset.dataset.state = "DEVELOPMENT"
    import_dataset.raw_data_path = "/new_raw"
    _extracted_archive(
        fs,
        import_dataset,
        {"raw_data": "rawdata", "raw_labels": "rawlabels"},
        ["rawdata", "rawlabels"],
    )
    import_dataset.validate()
    local_file = os.path.join(import_dataset.dataset.path, "registration-info.yaml")
    fs.create_file(local_file)

    real_move = shutil.move

    def failing_move(src, dest):
        if src == import_dataset.archive_prepared_dataset_path:
            raise OSError("No space left on device")
        real_move(src, dest)

    mocker.patch(PATCH_IMPORT.format("move_folder"), side_effect=failing_move)

    # Act
    with pytest.raises(OSError):
        import_dataset.process_tarfiles()

    # Assert
    assert os.path.exists(local_file)
    assert not os.path.exists("/new_raw/rawdata")
    assert not os.path.exists("/new_raw/rawlabels")


def test_import_removes_extracted_files_if_it_fails(mocker, fs, import_dataset):

    # Arrange
    def fake_untar(self):
        self.extracted_path = "/extracted"
        fs.create_file("/extracted/1/data/file")

    mocker.patch.object(ImportDataset, "validate_input")
    mocker.patch.object(ImportDataset, "untar_files", autospec=True, side_effect=fake_untar)
    mocker.patch.object(ImportDataset, "validate", side_effect=ExecutionError("invalid"))

    # Act
    with pytest.raises(ExecutionError):
        ImportDataset.run("1", "/archive.gz", None)

    # Assert
    assert not os.path.exists("/extracted")
