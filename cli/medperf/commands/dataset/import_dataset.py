import os
from medperf.entities.dataset import Dataset
from medperf.utils import (
    generate_tmp_path,
    get_folders_hash,
    sanitize_path,
    untar,
    move_folder,
    remove_path,
)
import medperf.config as config
from medperf.exceptions import ExecutionError, InvalidArgumentError
import yaml


class ImportDataset:
    @classmethod
    def run(cls, dataset_id: str, input_path: str, raw_data_path: str):
        import_dataset = cls(dataset_id, input_path, raw_data_path)
        import_dataset.validate_input()
        try:
            import_dataset.untar_files()
            import_dataset.validate()
            import_dataset.process_tarfiles()
        finally:
            # The extracted archive can be as big as the dataset: don't keep
            # it until the process exits (the web UI runs for long)
            import_dataset.remove_extracted_files()

    def __init__(self, dataset_id: str, input_path: str, raw_data_path: str):
        self.dataset_id = dataset_id
        self.input_path = sanitize_path(input_path)
        self.dataset = Dataset.get(self.dataset_id)
        self.raw_data_path = sanitize_path(raw_data_path)
        self.extracted_path = None

    def validate_input(self):
        # The input archive file should exist and be a file
        if not os.path.exists(self.input_path):
            raise InvalidArgumentError(f"File {self.input_path} doesn't exist.")
        if not os.path.isfile(self.input_path):
            raise InvalidArgumentError(f"{self.input_path} is not a file.")

        # raw_data_path should be provided if the imported dataset is in dev
        if self.dataset.state == "DEVELOPMENT" and (
            self.raw_data_path is None
            or os.path.isfile(self.raw_data_path)
            or (os.path.exists(self.raw_data_path) and os.listdir(self.raw_data_path))
        ):
            raise InvalidArgumentError(
                "Output raw data path must be specified and, the directory should be empty or does not exist."
            )

    def untar_files(self):
        self.extracted_path = generate_tmp_path()
        os.makedirs(self.extracted_path, exist_ok=True)
        self.tarfiles = untar(
            self.input_path, remove=False, extract_to=self.extracted_path, safe=True
        )

    def remove_extracted_files(self):
        if self.extracted_path:
            remove_path(self.extracted_path)

    def _archive_folder_path(self, folder_name) -> str:
        """Path of a folder named in the archive config. The name comes from the
        archive, so it must be a plain folder name inside the extracted archive."""
        root = os.path.realpath(self.tarfiles)
        if (
            not isinstance(folder_name, str)
            or folder_name in ("", ".", "..")
            or os.path.basename(folder_name) != folder_name
        ):
            raise InvalidArgumentError(
                f"Invalid archive config: '{folder_name}' is not a folder name"
            )
        path = os.path.realpath(os.path.join(root, folder_name))
        if os.path.dirname(path) != root:
            raise InvalidArgumentError(
                f"Invalid archive config: '{folder_name}' is outside the archive"
            )
        return path

    def _validate_archive_config(self, archive_config):
        archive_dataset_id = archive_config.get("dataset")
        archive_server = archive_config.get("server")
        archive_raw_data = archive_config.get("raw_data")
        archive_raw_labels = archive_config.get("raw_labels")

        if archive_dataset_id is None:
            raise InvalidArgumentError("Invalid archive config: dataset key not found")

        if archive_server is None:
            raise InvalidArgumentError("Invalid archive config: server key not found")

        if self.dataset.state == "DEVELOPMENT" and (
            archive_raw_data is None or archive_raw_labels is None
        ):
            raise InvalidArgumentError(
                "Invalid archive config: raw data keys not found"
            )

        # Check if the dataset's ID being imported matches the one in the archive
        if str(self.dataset_id) != str(archive_dataset_id):
            msg = "The archive dataset is '{}' while specified dataset is '{}'"
            msg = msg.format(archive_dataset_id, self.dataset_id)
            raise InvalidArgumentError(msg)

        # Check if the current profile's server matches the one in the archive
        if archive_server != config.server:
            raise InvalidArgumentError("Dataset export was done for a different server")

    def validate(self):
        # Dataset archive will be invalid if:
        # - yaml file that defines archive folders, doesn't exist in the tar file.
        # - The user is trying to import a local dataset into the server (and vice versa)
        # - The dataset already exists (checking labels and data paths if already exists)
        # - The raw data folders it names are not plain folders of the archive
        # - The prepared data of an operational dataset doesn't match its registered hash
        # It'll also compare the imported dataset and the original dataset (IDs)
        root_archive_folder = self.tarfiles

        # Checking yaml file existance
        archive_config = os.path.join(
            root_archive_folder, config.archive_config_filename
        )
        if not os.path.exists(archive_config):
            raise ExecutionError(
                "Dataset archive is invalid, config file doesn't exist"
            )
        with open(archive_config) as f:
            archive_config = yaml.safe_load(f)

        # validate config
        self._validate_archive_config(archive_config)

        # validate files/folders existence
        archive_prepared_dataset_path = os.path.join(
            root_archive_folder, str(self.dataset_id)
        )
        archive_prepared_dataset_path = sanitize_path(archive_prepared_dataset_path)
        if not os.path.exists(archive_prepared_dataset_path):
            raise ExecutionError("No prepared dataset in archive")

        if os.path.exists(self.dataset.data_path) or os.path.exists(
            self.dataset.labels_path
        ):
            raise ExecutionError(f"Dataset '{self.dataset_id}' already exists locally.")

        archive_raw_data_path = None
        archive_raw_labels_path = None
        if self.dataset.state == "DEVELOPMENT":
            archive_raw_data_path = self._archive_folder_path(archive_config["raw_data"])
            archive_raw_labels_path = self._archive_folder_path(
                archive_config["raw_labels"]
            )
            if not os.path.exists(archive_raw_data_path) or not os.path.exists(
                archive_raw_labels_path
            ):
                raise ExecutionError("No raw data in archive")

        # An operational dataset's prepared data can't change anymore: it must
        # match the hash registered on the server. (A development dataset's data
        # may still change, so there is nothing reliable to compare it to.)
        if self.dataset.state == "OPERATION":
            archive_hash = get_folders_hash(
                [
                    os.path.join(archive_prepared_dataset_path, "data"),
                    os.path.join(archive_prepared_dataset_path, "labels"),
                ]
            )
            if archive_hash != self.dataset.generated_uid:
                raise ExecutionError(
                    "The prepared data in the archive doesn't match the registered"
                    f" dataset '{self.dataset_id}'. The archive may be corrupted or"
                    " be the backup of another dataset."
                )

        self.archive_prepared_dataset_path = archive_prepared_dataset_path
        self.archive_raw_data_path = archive_raw_data_path
        self.archive_raw_labels_path = archive_raw_labels_path

    def _move_raw_data(self) -> list:
        """Move the raw data out of the archive. Returns the created folders."""
        os.makedirs(self.raw_data_path, exist_ok=True)
        new_raw_data_path = os.path.join(
            self.raw_data_path, os.path.basename(self.archive_raw_data_path)
        )
        new_raw_labels_path = os.path.join(
            self.raw_data_path, os.path.basename(self.archive_raw_labels_path)
        )

        same_raw_data_and_labels = os.path.samefile(
            self.archive_raw_data_path, self.archive_raw_labels_path
        )
        moved = []
        try:
            move_folder(self.archive_raw_data_path, new_raw_data_path)
            moved.append(new_raw_data_path)
            if not same_raw_data_and_labels:
                move_folder(self.archive_raw_labels_path, new_raw_labels_path)
                moved.append(new_raw_labels_path)
        except BaseException:
            # The archive still has the data: don't leave half of it behind
            for path in moved:
                remove_path(path)
            raise
        self.new_raw_paths = (new_raw_data_path, new_raw_labels_path)
        return moved

    def _replace_local_dataset(self):
        """Put the prepared dataset of the archive in the dataset storage. The
        local dataset folder is set aside first, and restored on failure."""
        previous_path = None
        if os.path.exists(self.dataset.path):
            previous_path = generate_tmp_path()
            move_folder(self.dataset.path, previous_path)
        try:
            move_folder(self.archive_prepared_dataset_path, self.dataset.path)
        except BaseException:
            # Remove what may have been partially moved
            remove_path(self.dataset.path)
            if previous_path:
                move_folder(previous_path, self.dataset.path)
            raise
        if previous_path:
            remove_path(previous_path)

    def process_tarfiles(self):
        # Moves extracted folders from medperf tmp path into the right destinations.
        # Moves raw data paths only if the dataset is in development.
        # Nothing is left half-imported if a step fails.
        moved_raw_paths = []
        if self.dataset.state == "DEVELOPMENT":
            moved_raw_paths = self._move_raw_data()

        try:
            self._replace_local_dataset()
        except BaseException:
            for path in moved_raw_paths:
                remove_path(path)
            raise

        if self.dataset.state == "OPERATION":
            self.dataset.set_raw_paths("", "")
        else:
            self.dataset.set_raw_paths(*self.new_raw_paths)
