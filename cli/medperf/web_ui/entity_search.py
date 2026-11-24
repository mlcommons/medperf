from typing import List, Optional

from medperf.account_management import get_medperf_user_data
from medperf.entities.aggregator import Aggregator
from medperf.entities.benchmark import Benchmark
from medperf.entities.cube import Cube
from medperf.entities.dataset import Dataset
from medperf.entities.model import Model
from medperf.entities.training_exp import TrainingExp
from medperf.web_ui.utils import get_container_type, normalize_search_query

ENTITY_TYPES = {
    "benchmark": Benchmark,
    "model": Model,
    "container": Cube,
    "aggregator": Aggregator,
    "training": TrainingExp,
    "dataset": Dataset,
    "public-dataset": Dataset,
}

DETAIL_URL_PREFIXES = {
    "benchmark": "/benchmarks",
    "model": "/models",
    "container": "/containers",
    "aggregator": "/aggregators",
    "training": "/training",
    "dataset": "/datasets",
    "public-dataset": "/datasets",
}

# Filters always applied when searching an entity type
ENTITY_TYPE_FILTERS = {
    "public-dataset": {"is_public": True},
}

CONTAINER_TYPE_FILTERS = {
    "data-prep-container",
    "metrics-container",
    "reference-container",
    "non-data-prep-container",
}

CONTAINER_TYPE_LABELS = {
    "data-prep-container": "Data preparation",
    "reference-container": "Reference model",
    "metrics-container": "Metrics",
    "unknown-container": "Unknown",
}

# When results are filtered after being fetched (container type, allowed IDs),
# stop scanning after this many server pages and let the client ask for more.
MAX_SCANNED_PAGES = 5


def _status_text(value) -> str:
    value = getattr(value, "value", value)
    return str(value).replace("_", " ").capitalize() if value else ""


def _entity_details(entity, entity_type: str, my_user_id: Optional[int]) -> list:
    """Short facts about an entity, shown in the picker's info panel."""
    details = []

    def add(label, value):
        if value not in (None, ""):
            details.append({"label": label, "value": str(value)})

    if entity_type == "container":
        add("Type", CONTAINER_TYPE_LABELS.get(get_container_type(entity)))
    elif entity_type == "model":
        add("Type", (entity.type or "").capitalize())
    elif entity_type == "aggregator":
        address = getattr(entity, "address", None)
        port = getattr(entity, "port", None)
        if address is not None and port is not None:
            add("Address", f"{address}:{port}")

    add("Description", getattr(entity, "description", None))
    add("State", _status_text(getattr(entity, "state", None)))
    add("Approval", _status_text(getattr(entity, "approval_status", None)))

    owner = entity.owner
    if owner is not None:
        add("Owner", "You" if owner == my_user_id else f"User {owner}")
    if entity.created_at:
        add("Created", entity.created_at.strftime("%Y-%m-%d"))
    return details


def _entity_option(entity, entity_type: str, my_user_id: Optional[int] = None) -> dict:
    name = entity.name or ""
    label = f"{name} (ID: {entity.id})"
    if entity_type == "aggregator":
        address = getattr(entity, "address", None)
        port = getattr(entity, "port", None)
        if address is not None and port is not None:
            label = f"{name} (ID: {entity.id}) ({address}:{port})"
    return {
        "id": entity.id,
        "name": name,
        "label": label,
        "state": getattr(entity, "state", None),
        "details": _entity_details(entity, entity_type, my_user_id),
        "url": f"{DETAIL_URL_PREFIXES[entity_type]}/ui/display/{entity.id}",
    }


def _filter_container_type(containers: list, container_type: Optional[str]) -> list:
    if not container_type or container_type not in CONTAINER_TYPE_FILTERS:
        return containers

    typed = []
    for container in containers:
        ctype = get_container_type(container)
        if container_type == "non-data-prep-container":
            if ctype != "data-prep-container":
                typed.append(container)
        elif ctype == container_type:
            typed.append(container)
    return typed


def _apply_allowed_ids(items: list, allowed_ids: Optional[List[int]]) -> list:
    if not allowed_ids:
        return items
    allowed = set(allowed_ids)
    return [item for item in items if item.id in allowed]


def search_entities(  # noqa
    entity_type: str,
    *,
    q: Optional[str] = None,
    mine_only: bool = False,
    container_type: Optional[str] = None,
    limit: int = 20,
    offset: int = 0,
    selected_id: Optional[int] = None,
    allowed_ids: Optional[List[int]] = None,
) -> dict:
    """Return one page of entities for a searchable select.

    An empty query lists all the (allowed) entities, ordered by name. The
    response tells the client whether more results exist and the offset to
    request them from, so the list can grow as the user scrolls.
    """
    if entity_type not in ENTITY_TYPES:
        return {"results": [], "error": f"Unknown entity type: {entity_type}"}

    entity_cls = ENTITY_TYPES[entity_type]
    query = normalize_search_query(q)
    limit = max(1, min(limit, 50))
    offset = max(0, offset)
    my_user_id = get_medperf_user_data()["id"]

    if selected_id is not None:
        try:
            entity = entity_cls.get(selected_id)
            if allowed_ids is not None and entity.id not in allowed_ids:
                return {"results": []}
            if entity_type == "public-dataset" and not entity.is_public:
                return {"results": []}
            if entity_type == "container" and container_type:
                filtered = _filter_container_type([entity], container_type)
                if not filtered:
                    return {"results": []}
            return {"results": [_entity_option(entity, entity_type, my_user_id)]}
        except Exception:
            return {"results": []}

    filters = {"ordering": "name"}
    filters.update(ENTITY_TYPE_FILTERS.get(entity_type, {}))
    if query:
        filters["search"] = query
    if mine_only:
        filters["owner"] = my_user_id

    # Some filters are applied here, not by the server: keep fetching pages
    # until a full page of matches is found, the server runs out of entities,
    # or enough pages were scanned for this request.
    def matches(item):
        if not _apply_allowed_ids([item], allowed_ids):
            return False
        if entity_type == "container":
            return bool(_filter_container_type([item], container_type))
        return True

    results = []
    has_more = True
    for _ in range(MAX_SCANNED_PAGES):
        page = entity_cls.all(filters={**filters, "limit": limit, "offset": offset})
        has_more = len(page) == limit
        for index, item in enumerate(page):
            if not matches(item):
                continue
            results.append(item)
            if len(results) == limit:
                # Resume right after the last kept entity next time
                has_more = has_more or index < len(page) - 1
                page = page[: index + 1]
                break
        offset += len(page)

        if len(results) == limit or not has_more:
            break

    return {
        "results": [_entity_option(item, entity_type, my_user_id) for item in results],
        "has_more": has_more,
        "next_offset": offset,
    }
