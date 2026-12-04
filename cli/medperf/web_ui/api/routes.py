# medperf/web_ui/api/routes.py
import os
from pathlib import Path
from typing import Optional

from fastapi import APIRouter, HTTPException, Form, Depends, Query
from fastapi.responses import JSONResponse

import medperf.config as config
from medperf.exceptions import InvalidArgumentError
from medperf.web_ui.common import check_user_api
from medperf.web_ui.entity_search import search_entities
from medperf.utils import sanitize_path

router = APIRouter()


@router.get("/entity_search", response_class=JSONResponse)
def entity_search(
    entity_type: str = Query(...),
    q: Optional[str] = Query(None),
    mine_only: bool = Query(False),
    container_type: Optional[str] = Query(None),
    limit: int = Query(20, ge=1, le=50),
    offset: int = Query(0, ge=0),
    selected_id: Optional[int] = Query(None),
    ids: Optional[str] = Query(
        None, description="Comma-separated entity IDs to restrict results"
    ),
    current_user: bool = Depends(check_user_api),
):
    allowed_ids = None
    if ids:
        try:
            allowed_ids = [int(item.strip()) for item in ids.split(",") if item.strip()]
        except ValueError:
            raise HTTPException(status_code=400, detail="Invalid ids parameter")

    return search_entities(
        entity_type,
        q=q,
        mine_only=mine_only,
        container_type=container_type,
        limit=limit,
        offset=offset,
        selected_id=selected_id,
        allowed_ids=allowed_ids,
    )


@router.get("/task_history", response_class=JSONResponse)
def get_task_history(current_user: bool = Depends(check_user_api)):
    """Return the most recent finished tasks with their logs, most recent first."""
    return {"tasks": config.ui.get_finished_tasks()}


@router.get("/running_tasks", response_class=JSONResponse)
def get_running_tasks(current_user: bool = Depends(check_user_api)):
    tasks = list(config.running_containers.keys())
    return {"tasks": tasks}


@router.post("/stop_task", response_class=JSONResponse)
def stop_task(
    task_name: str = Form(...),
    current_user: bool = Depends(check_user_api),
):
    wrapper = config.running_containers.get(task_name)
    if wrapper is None:
        raise HTTPException(
            status_code=404, detail=f"No running task named '{task_name}'"
        )
    try:
        wrapper.killpg()
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))
    return {"status": "ok"}


def _list_directory(path: str, with_files: bool):
    """The directories (and files if with_files) inside a path: directories
    first, then files, each sorted by name with hidden ones last."""
    try:
        names = os.listdir(path)
    except PermissionError:
        raise HTTPException(status_code=403, detail="Permission denied")

    folders = []
    files = []
    for name in names:
        item_path = os.path.join(path, name)
        if os.path.isdir(item_path):
            folders.append({"name": name, "path": item_path, "type": "dir"})
        elif with_files:
            files.append({"name": name, "path": item_path, "type": "file"})

    def sort_key(item):
        return (item["name"].startswith("."), item["name"].lower())

    return sorted(folders, key=sort_key) + sorted(files, key=sort_key)


# TODO: close with token and list in documentation
@router.post("/browse", response_class=JSONResponse)
def browse_directory(
    path: str = Form(""),
    with_files: bool = Form(...),
    current_user: bool = Depends(check_user_api),
):
    path = path or str(Path.home())
    base_dir = "/"  # Allow user to put any path
    try:
        full_path = sanitize_path(os.path.join(base_dir, path))
    except InvalidArgumentError:
        raise HTTPException(status_code=400, detail="Invalid path")

    if not os.path.exists(full_path) or not os.path.isdir(full_path):
        raise HTTPException(status_code=404, detail="Directory not found")

    folders = _list_directory(full_path, with_files)

    # Add the parent directory
    parent = os.path.dirname(full_path) if full_path != base_dir else base_dir
    have_parent = full_path != base_dir

    return {
        "folders": folders,
        "parent": parent,
        "have_parent": have_parent,
        "current_folder": os.path.abspath(full_path),
    }
