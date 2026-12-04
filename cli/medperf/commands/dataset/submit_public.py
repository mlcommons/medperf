import medperf.config as config
from medperf.entities.dataset import Dataset
from medperf.comms.entity_resources import resources
from medperf.utils import approval_prompt, dict_pretty_print, get_folders_hash, remove_path
from medperf.exceptions import CleanExit, InvalidEntityError


class PublicDataCreation:
    @classmethod
    def run(
        cls,
        url: str,
        name: str,
        description: str = None,
        location: str = None,
        approved: bool = False,
    ):
        creation = cls(url, name, description, location, approved)
        with creation.ui.interactive():
            creation.ui.text = "Downloading public dataset"
            creation.calculate_hashes()
        creation.ui.print("> Public dataset download and hashing complete")
        creation.create_dataset_object()
        updated_dataset_dict = creation.upload()
        creation.write(updated_dataset_dict)

        return updated_dataset_dict["id"]

    def __init__(
        self,
        url: str,
        name: str,
        description: str,
        location: str,
        approved: bool,
    ):
        self.ui = config.ui
        self.url = url
        self.name = name
        self.description = description
        self.location = location
        self.approved = approved

    def calculate_hashes(self):
        """Downloads the public dataset to calculate its tarball hash and its
        contents hash. The downloaded data is then deleted."""
        try:
            public_data_folder, tarball_hash = resources.get_public_dataset(self.url)
        except InvalidEntityError as e:
            raise InvalidEntityError(f"Public dataset {self.url}: {e}")
        try:
            data_path, labels_path = Dataset.read_public_data_paths(public_data_folder)
            self.tarball_hash = tarball_hash
            self.generated_uid = get_folders_hash([data_path, labels_path])
        finally:
            remove_path(public_data_folder)

    def create_dataset_object(self):
        self.dataset = Dataset(
            name=self.name,
            description=self.description,
            location=self.location,
            data_preparation_mlcube=None,
            is_public=True,
            tarball_url=self.url,
            tarball_hash=self.tarball_hash,
            input_data_hash=self.generated_uid,
            generated_uid=self.generated_uid,
            split_seed=0,
            generated_metadata={},
            state="OPERATION",
            submitted_as_prepared=True,
        )

    def upload(self):
        submission_dict = self.dataset.todict()
        dict_pretty_print(submission_dict)
        msg = "Do you approve the registration of the presented data to MedPerf? [Y/n] "
        warning = (
            "This dataset will be registered as public: anyone will be able to"
            + " download it from the provided URL and run evaluations on it."
        )
        self.ui.print_warning(warning)
        self.approved = self.approved or approval_prompt(msg)

        if self.approved:
            updated_body = self.dataset.upload()
            return updated_body

        raise CleanExit("Dataset submission operation cancelled")

    def write(self, updated_dataset_dict):
        dataset = Dataset(**updated_dataset_dict)
        dataset.write()
