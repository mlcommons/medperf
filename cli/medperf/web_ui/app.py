from importlib import resources
import yaml
from pathlib import Path
import logging
from medperf.logging.utils import log_machine_details

import typer
from starlette.middleware.base import BaseHTTPMiddleware
from fastapi import FastAPI, HTTPException, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse, RedirectResponse
from fastapi.staticfiles import StaticFiles

from medperf import config
from medperf.decorators import clean_except
from medperf.web_ui.common import custom_exception_handler
from medperf.utils import print_webui_props
from medperf.web_ui.datasets import router as datasets_router
from medperf.web_ui.benchmarks.routes import router as benchmarks_router
from medperf.web_ui.containers.routes import router as containers_router
from medperf.web_ui.models.routes import router as models_router
from medperf.web_ui.assets.routes import router as assets_router
from medperf.web_ui.schemas import WebUITask
from medperf.web_ui.history import WebUIHistoryStore
from medperf.web_ui.training.routes import router as training_router
from medperf.web_ui.evaluations.routes import router as evaluations_router
from medperf.web_ui.aggregators.routes import router as aggregators_router
from medperf.web_ui.yaml_fetch.routes import router as yaml_fetch_router
from medperf.web_ui.api.routes import router as api_router
from medperf.web_ui.security_check import router as login_router
from medperf.web_ui.events import router as events_router
from medperf.web_ui.medperf_login import router as medperf_login
from medperf.web_ui.settings import router as settings_router
from medperf.web_ui.support import router as support_router
from medperf.web_ui.auth import wrap_openapi, NotAuthenticatedException, security_token
import medperf.help_texts as help_texts

JS_VERSION = "1.0.3"

UI_MODE_COOKIE = "medperf-mode"
UI_MODE_TRAINING = "training"
UI_MODE_EVALUATION = "evaluation"


class NavModeMiddleware(BaseHTTPMiddleware):
    """Set request.app.state.ui_mode from cookie so templates and routes can use it."""

    async def dispatch(self, request, call_next):
        request.app.state.ui_mode = request.cookies.get(
            UI_MODE_COOKIE, UI_MODE_EVALUATION
        )
        if request.app.state.ui_mode not in (UI_MODE_EVALUATION, UI_MODE_TRAINING):
            request.app.state.ui_mode = UI_MODE_EVALUATION
        return await call_next(request)


web_app = FastAPI()

web_app.add_middleware(NavModeMiddleware)

web_app.include_router(datasets_router, prefix="/datasets")
web_app.include_router(benchmarks_router, prefix="/benchmarks")
web_app.include_router(containers_router, prefix="/containers")
web_app.include_router(models_router, prefix="/models")
web_app.include_router(assets_router, prefix="/assets")
web_app.include_router(training_router, prefix="/training")
web_app.include_router(evaluations_router, prefix="/evaluations")
web_app.include_router(aggregators_router, prefix="/aggregators")
web_app.include_router(yaml_fetch_router)
web_app.include_router(api_router, prefix="/api")
web_app.include_router(login_router)
web_app.include_router(events_router)
web_app.include_router(medperf_login)
web_app.include_router(settings_router, prefix="/settings")
web_app.include_router(support_router, prefix="/api/support")

static_folder_path = Path(resources.files("medperf.web_ui")) / "static"

web_app.mount(
    f"/static/v{JS_VERSION}", StaticFiles(directory=static_folder_path), name="static"
)

web_app.add_exception_handler(Exception, custom_exception_handler)

web_app.openapi = wrap_openapi(web_app)


@web_app.on_event("startup")
def startup_event():
    web_app.state.task = WebUITask()
    web_app.state.old_tasks = []  # List of [schemas.WebUITask]
    web_app.state.task_running = False
    web_app.state.MAXLOGMESSAGES = config.webui_max_log_messages

    # {benchmark_id: dict} (checks if mounted and files changed)
    web_app.state.dashboards = {}

    # List of [schemas.Notification] will appear in the notifications tab
    web_app.state.notifications = []

    # Dictionary for tracking auto give access status for each model and benchmark combination
    web_app.state.model_auto_give_access = {}

    # Restore saved notifications and finished tasks. A storage problem must not
    # prevent the web UI from starting, so it only disables the history.
    try:
        config.ui.attach_history_store(WebUIHistoryStore(config.webui_db))
    except Exception as e:
        logging.exception(f"Failed to load the web UI history: {e}")

    # Set default UI mode to evaluation on startup, will be updated by NavModeMiddleware on each request based on cookie
    web_app.state.ui_mode = UI_MODE_EVALUATION
    web_app.state.TRAINING_MODE = UI_MODE_TRAINING
    web_app.state.EVALUATION_MODE = UI_MODE_EVALUATION

    # continue setup logging
    host_props = {**web_app.state.host_props, "security_token": security_token}
    with open(config.webui_host_props, "w") as f:
        yaml.safe_dump(host_props, f)

    # print security token to CLI (avoid logging to file)
    host = host_props["host"]
    port = host_props["port"]
    print_webui_props(host, port, security_token)

    loglevel = config.loglevel.upper()
    logging.getLogger().setLevel(loglevel)
    logging.getLogger("requests").setLevel(loglevel)
    log_machine_details()


@web_app.exception_handler(NotAuthenticatedException)
def not_authenticated_exception_handler(
    request: Request, exc: NotAuthenticatedException
):
    return RedirectResponse(url=exc.redirect_url)


@web_app.exception_handler(HTTPException)
def http_exception_handler(request: Request, exc: HTTPException):
    # Reshape into the {"status", "error"} format for consistency with other error responses,
    # instead of FastAPI's default {"detail": ...} body.
    return JSONResponse(
        status_code=exc.status_code,
        content={"status": "failed", "error": exc.detail},
    )


@web_app.exception_handler(RequestValidationError)
def validation_exception_handler(request: Request, exc: RequestValidationError):
    messages = []
    for error in exc.errors():
        field = ".".join(str(p) for p in error.get("loc", []) if p != "body")
        messages.append(f"{field}: {error['msg']}" if field else error["msg"])
    message = "\n".join(messages) if messages else "Invalid request data."
    return JSONResponse(status_code=422, content={"status": "failed", "error": message})


@web_app.get("/", include_in_schema=False)
def read_root(request: Request):
    if request.app.state.ui_mode == UI_MODE_TRAINING:
        return RedirectResponse(url="/training/ui")
    return RedirectResponse(url="/benchmarks/ui")


@web_app.get("/set_mode", include_in_schema=False)
def set_mode(request: Request, mode: str = "evaluation"):
    """Set nav mode (evaluation | training) via cookie and redirect to the default page for that mode."""
    if mode == UI_MODE_TRAINING:
        response = RedirectResponse(url="/training/ui")
        response.set_cookie(key=UI_MODE_COOKIE, value=UI_MODE_TRAINING, path="/")
    else:
        response = RedirectResponse(url="/benchmarks/ui")
        response.set_cookie(key=UI_MODE_COOKIE, value=UI_MODE_EVALUATION, path="/")
    return response


app = typer.Typer()


@app.command("run")
@clean_except
def run(
    port: int = typer.Option(8100, "--port", help=help_texts.WebUI.port),
):
    """Runs a local web UI"""
    import sys
    import uvicorn
    from uvicorn.main import STARTUP_FAILURE
    from medperf.slurm import cancel_all_jobs

    class Server(uvicorn.Server):
        def handle_exit(self, sig, frame):
            # On Ctrl+C or SIGTERM. Tasks run in worker threads, which the signal
            # doesn't reach, and uvicorn waits for them: cancel their Slurm jobs so
            # they end now instead of being left running on the cluster.
            cancel_all_jobs()
            super().handle_exit(sig, frame)

    host = "127.0.0.1"
    web_app.state.host_props = {"host": host, "port": port}

    server_config = uvicorn.Config(
        web_app,
        host=host,
        port=port,
        log_level=config.loglevel,
    )
    server = Server(server_config)
    server.run()
    # as uvicorn.run() does, e.g. when the port is taken
    if not server.started:
        sys.exit(STARTUP_FAILURE)
