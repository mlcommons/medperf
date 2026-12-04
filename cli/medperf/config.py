from ._version import __version__
from pathlib import Path
from os import getenv

BASE_DIR = Path(__file__).resolve().parent.parent.parent

major_version, minor_version, patch_version = __version__.split(".")

# MedPerf server
server = "https://api.medperf.org"
certificate = None

local_server = "https://localhost:8000"
local_certificate = str(BASE_DIR / "server" / "cert.crt")

comms = "REST"

# Auth config
auth = None  # This will be overwritten by the globally initialized auth class object
auth_class = "Auth0"

auth_domain = "auth.medperf.org"
auth_dev_domain = "dev-5xl8y6uuc2hig2ly.us.auth0.com"

auth_jwks_url = f"https://{auth_domain}/.well-known/jwks.json"
auth_dev_jwks_url = f"https://{auth_dev_domain}/.well-known/jwks.json"

auth_idtoken_issuer = f"https://{auth_domain}/"
auth_dev_idtoken_issuer = f"https://{auth_dev_domain}/"

auth_client_id = "vFtfndViDFd0BeMdMKBgsKA9aV9BDtrY"
auth_dev_client_id = "PSe6pJzYJ9ZmLuLPagHEDh6W44fv9nat"

auth_audience = "https://api.medperf.org/"
auth_dev_audience = "https://localhost-dev/"

auth_jwks_cache_ttl = 600  # fetch jwks every 10 mins. Default value in auth0 python SDK

token_expiration_leeway = 10  # Refresh tokens 10 seconds before expiration
refresh_token_expiration_leeway = (
    10  # Logout users 10 seconds before absolute token expiration.
)
token_absolute_expiry = 2592000  # Refresh token absolute expiration time (seconds). This value is set on auth0's configuration
access_token_storage_id = "medperf_access_token"
refresh_token_storage_id = "medperf_refresh_token"

local_tokens_path = BASE_DIR / "mock_tokens" / "tokens.json"

# Certificate Authority
certificate_authority_id = 1
certificate_authority_fingerprint = (
    "2134ad46f56c61c4342eed48067c6a57bd59125bce033ca09389654b9f4446c1"
)
dev_certificate_authority_id = 1
dev_certificate_authority_fingerprint = "fingerprint"

# Storage config
config_storage = getenv("MEDPERF_CONFIG_STORAGE", None)
if config_storage is not None:
    # This is only for development purposes
    config_storage = Path(config_storage)
else:
    config_storage = Path.home().resolve() / ".medperf_config"

logs_storage = Path.home().resolve() / ".medperf_logs"
config_path = str(config_storage / "config.yaml")
auth_jwks_file = str(config_storage / ".jwks")
creds_folder = str(config_storage / ".tokens")
tokens_db = str(config_storage / ".tokens_db")
pki_assets = str(config_storage / ".pki_assets")
container_keys_dir = str(config_storage / ".container_keys")
cc_artifacts_dir = str(config_storage / ".cc_artifacts")
webui_host_props = str(config_storage / ".webui_host_props")
webui_db = str(config_storage / ".webui_db")

# TODO: should we change this?
safe_root = ""  # Base path to accept input paths from user.

hashed_files_folder = ".hashed_files"  # store files by hashes
images_folder = ".images"  # converted singularity images
trash_folder = ".trash"
tmp_folder = ".tmp"
demo_datasets_folder = "demo"
decrypted_files_folder = ".decrypted_files"

benchmarks_folder = "benchmarks"
cubes_folder = "cubes"
datasets_folder = "data"
experiments_logs_folder = "experiments_logs"
executions_folder = "executions"
predictions_folder = "predictions"
script_result_folder = "script_results"
tests_folder = "tests"
training_folder = "training"
aggregators_folder = "aggregators"
cas_folder = "cas"
training_events_folder = "training_events"
certificates_folder = "certificates"
dashboards_folder = "dashboards"
assets_folder = "assets"
models_folder = "models"
evaluation_experiments_folder = "evaluation_experiments"
experiment_results_folder = "experiment_results"

default_base_storage = str(Path.home().resolve() / ".medperf")

storage = {
    "decrypted_files_folder": {
        "base": default_base_storage,
        "name": decrypted_files_folder,
    },
    "images_folder": {
        "base": default_base_storage,
        "name": images_folder,
    },
    "hashed_files_folder": {
        "base": default_base_storage,
        "name": hashed_files_folder,
    },
    "trash_folder": {
        "base": default_base_storage,
        "name": trash_folder,
    },
    "tmp_folder": {
        "base": default_base_storage,
        "name": tmp_folder,
    },
    "demo_datasets_folder": {
        "base": default_base_storage,
        "name": demo_datasets_folder,
    },
    "benchmarks_folder": {
        "base": default_base_storage,
        "name": benchmarks_folder,
    },
    "cubes_folder": {
        "base": default_base_storage,
        "name": cubes_folder,
    },
    "datasets_folder": {
        "base": default_base_storage,
        "name": datasets_folder,
    },
    "experiments_logs_folder": {
        "base": default_base_storage,
        "name": experiments_logs_folder,
    },
    "executions_folder": {
        "base": default_base_storage,
        "name": executions_folder,
    },
    "predictions_folder": {
        "base": default_base_storage,
        "name": predictions_folder,
    },
    "script_result_folder": {
        "base": default_base_storage,
        "name": script_result_folder,
    },
    "tests_folder": {
        "base": default_base_storage,
        "name": tests_folder,
    },
    "training_folder": {
        "base": default_base_storage,
        "name": training_folder,
    },
    "aggregators_folder": {
        "base": default_base_storage,
        "name": aggregators_folder,
    },
    "cas_folder": {
        "base": default_base_storage,
        "name": cas_folder,
    },
    "training_events_folder": {
        "base": default_base_storage,
        "name": training_events_folder,
    },
    "certificates_folder": {
        "base": default_base_storage,
        "name": certificates_folder,
    },
    "dashboards_folder": {
        "base": default_base_storage,
        "name": dashboards_folder,
    },
    "assets_folder": {
        "base": default_base_storage,
        "name": assets_folder,
    },
    "models_folder": {
        "base": default_base_storage,
        "name": models_folder,
    },
    "evaluation_experiments_folder": {
        "base": default_base_storage,
        "name": evaluation_experiments_folder,
    },
    "experiment_results_folder": {
        "base": default_base_storage,
        "name": experiment_results_folder,
    },
}

root_folders = [
    "decrypted_files_folder",
    "images_folder",
    "hashed_files_folder",
    "trash_folder",
    "tmp_folder",
    "demo_datasets_folder",
]
server_folders = [
    "benchmarks_folder",
    "cubes_folder",
    "datasets_folder",
    "experiments_logs_folder",
    "executions_folder",
    "predictions_folder",
    "script_result_folder",
    "tests_folder",
    "training_folder",
    "aggregators_folder",
    "cas_folder",
    "training_events_folder",
    "certificates_folder",
    "dashboards_folder",
    "assets_folder",
    "models_folder",
    "evaluation_experiments_folder",
    "experiment_results_folder",
]

# MedPerf filenames conventions
results_info_file = "result-info.yaml"
benchmarks_filename = "benchmark.yaml"
test_report_file = "test_report.yaml"
reg_file = "registration-info.yaml"
agg_file = "agg-info.yaml"
ca_file = "ca-info.yaml"
training_event_file = "event.yaml"
cube_metadata_filename = "mlcube-meta.yaml"
certificate_metadata_filename = "certificate-info.yaml"
encrypted_key_metadata_filename = "encrypted_key_meta.yaml"
asset_metadata_filename = "asset-info.yaml"
model_metadata_filename = "model-info.yaml"
asset_files_folder = "asset_files"
log_file = "medperf.log"
webui_log_file = "medperf_webui.log"
data_monitor_log_file = "medperf_data_monitor.log"
log_package_file = "medperf_logs.tar.gz"
tarball_filename = "tmp.tar.gz"
demo_dset_paths_file = "paths.yaml"
mlcube_cache_file = ".cache_metadata.yaml"
training_exps_filename = "training-info.yaml"
evaluation_experiment_file = "evaluation-experiment-info.yaml"
experiment_result_info_file = "experiment-result-info.yaml"
participants_list_filename = "cols.yaml"
training_exp_plan_filename = "plan.yaml"
training_exp_status_filename = "status.yaml"
training_report_file = "report.yaml"
training_report_folder = "report"
training_out_agg_logs = "agg_logs"
training_out_col_logs = "col_logs"
training_out_weights = "weights"
ca_cert_folder = "ca_cert"
ca_config_file = "ca_config.json"
agg_config_file = "aggregator_config.yaml"
report_file = "report.yaml"
metadata_folder = "metadata"
statistics_filename = "statistics.yaml"
dataset_raw_paths_file = "raw.yaml"
ready_flag_file = ".ready"
asset_local_archive_info_file = "archive_info.yaml"
partial_flag = ".partial"
executed_flag = ".executed"
results_filename = "results.yaml"
local_metrics_outputs = "local_outputs"

# MLCube assets conventions
cube_filename = "container_config.yaml"
params_filename = "parameters.yaml"
additional_path = "additional_files"
private_key_file = "key.key"
certificate_file = "crt.crt"
ca_certificate_file = "root.crt"
container_key_file = "container.key"

# requests
default_page_size = 32  # This number was chosen arbitrarily
ddl_stream_chunk_size = 10 * 1024 * 1024  # 10MB. This number was chosen arbitrarily
ddl_max_redownload_attempts = 3
wait_before_sending_reports = 30  # In seconds

# Container config
gpus = None
shm_size = None
platform = "docker"
prepare_timeout = None
sanity_check_timeout = None
statistics_timeout = None
infer_timeout = None
evaluate_timeout = None
container_loglevel = None
mlcube_configure_timeout = None
mlcube_inspect_timeout = None

# Launcher config: where the container command is executed.
# "local" runs it as a child process (default). "slurm" submits it as a Slurm
# batch job and waits for it (singularity/apptainer platform only).
launcher = "local"
slurm_partition = None
slurm_account = None
slurm_time = None  # Slurm time format, e.g. "02:00:00" or "1-00:00:00"
slurm_cpus_per_task = None
slurm_mem = None  # e.g. "64G"
slurm_gres = None  # e.g. "gpu:4"
slurm_extra_args = None  # extra sbatch options, e.g. "--qos=normal"
slurm_setup_commands = None  # shell lines run in the job before the container
slurm_jobs_dir = None  # defaults to <logs_storage>/slurm_jobs
slurm_node_arch = None  # compute nodes' CPU architecture; defaults to this node's
slurm_poll_interval = 30  # seconds between job status checks
slurm_accounting_grace = 300  # seconds to tolerate a job missing from squeue/sacct
slurm_command_timeout = 60  # seconds before a squeue/sacct/sbatch call is abandoned
slurm_api_relay = False  # relay the containers' HTTPS connections through MedPerf
slurm_jobs_dirname = "slurm_jobs"

# Other
loglevel = "debug"
logs_backup_count = 100
cleanup = True
ui = "CLI"
webui = "WEBUI"

# WebUI-related config
webui_max_log_messages = 200  # Max nb of messages that will appear in LogPanel in WebUI
webui_max_chunk_age = 2.0  # Max 2 seconds as age of a chunk
webui_max_chunk_length = 20  # Max 20 events in a chunk
webui_max_chunk_size = 64 * 1024  # Max 64 Bytes as chunk size
webui_max_saved_notifications = 50  # Max nb of notifications kept in the WebUI database
webui_max_saved_tasks = 10  # Max nb of finished tasks kept in the WebUI database
# Recipients of the "Get support" email drafts (if empty, the user fills them in)
webui_support_emails = ["mohammad.kassem@mlcommons.org", "hasan.kassem@mlcommons.org"]


default_profile_name = "default"
testauth_profile_name = "testauth"
test_profile_name = "local"
credentials_keyword = "credentials"

inline_parameters = [
    "loglevel",
    "prepare_timeout",
    "sanity_check_timeout",
    "statistics_timeout",
    "infer_timeout",
    "evaluate_timeout",
    "platform",
    "gpus",
    "shm_size",
    "cleanup",
    "container_loglevel",
    "launcher",
    "slurm_partition",
    "slurm_account",
    "slurm_time",
    "slurm_cpus_per_task",
    "slurm_mem",
    "slurm_gres",
    "slurm_extra_args",
    "slurm_setup_commands",
    "slurm_jobs_dir",
    "slurm_node_arch",
    "slurm_poll_interval",
    "slurm_accounting_grace",
    "slurm_api_relay",
]
configurable_parameters = [
    "loglevel",
    "prepare_timeout",
    "sanity_check_timeout",
    "statistics_timeout",
    "infer_timeout",
    "evaluate_timeout",
    "platform",
    "gpus",
    "cleanup",
    "container_loglevel",
    "launcher",
    "slurm_partition",
    "slurm_account",
    "slurm_time",
    "slurm_cpus_per_task",
    "slurm_mem",
    "slurm_gres",
    "slurm_extra_args",
    "slurm_setup_commands",
    "slurm_jobs_dir",
    "slurm_node_arch",
    "slurm_poll_interval",
    "slurm_accounting_grace",
    "slurm_api_relay",
    "server",
    "certificate",
    "auth_class",
    "auth_domain",
    "auth_jwks_url",
    "auth_idtoken_issuer",
    "auth_client_id",
    "auth_audience",
    "certificate_authority_id",
    "certificate_authority_fingerprint",
]

templates = {
    "data_preparator": "templates/data_preparator_container",
    "model": "templates/model_container",
    "evaluator": "templates/evaluator_container",
    "gandlf": "templates/gandlf_container",
}

# Temporary paths to cleanup
tmp_paths = []
sensitive_tmp_paths = []

# Data Import/Export config
archive_config_filename = "config.yaml"

# Running containers processes
running_containers = {}
