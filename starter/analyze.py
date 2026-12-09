import json
from dataclasses import dataclass, field


class SplitError(ValueError):
    pass


@dataclass
class Cluster:
    key: str
    task_ids: list[str]
    evidence: list[dict]
    hypothesis: str = ""
    split: str = "dev"


def _require_dev(row) -> None:
    if not isinstance(row, dict) or row.get("split") != "dev":
        split = row.get("split") if isinstance(row, dict) else None
        raise SplitError(f"Chỉ nhận trace dev, gặp split={split!r}")


def load_dev_trace(path: str) -> list[dict]:
    """Đọc tệp UTF-8 JSONL tại path, trả danh sách object theo thứ tự tệp.

    Bỏ dòng trắng, tệp rỗng cho danh sách rỗng. Một dòng thiếu split hoặc
    có split khác dev làm hỏng cả lượt đọc và gây SplitError. Tệp thiếu gây
    OSError, JSON lỗi gây ValueError. Ví dụ 2 dòng dev và 1 dòng trắng cho 2 row.

    Xem docs/GUIDE.md § CP1, docs/CONTRACTS.md § Tác vụ và trace.
    """
    rows: list[dict] = []
    with open(path, encoding="utf-8") as stream:
        for number, line in enumerate(stream, 1):
            if not line.strip():
                continue
            try:
                row = json.loads(line)
            except json.JSONDecodeError as exc:
                raise ValueError(f"JSON lỗi ở dòng {number}: {exc}") from exc
            if not isinstance(row, dict):
                raise ValueError(f"Dòng {number} không phải object JSON")
            _require_dev(row)
            rows.append(row)
    return rows


def _first_tag(row: dict) -> str | None:
    tags = row.get("failed_tags") or []
    if tags:
        return str(tags[0])
    for event in row.get("events") or []:
        if isinstance(event, dict) and event.get("type") == "test_result" and event.get("failed_tags"):
            return str(event["failed_tags"][0])
    return None


def _failing_events(row: dict) -> list[dict]:
    return [event for event in row.get("events") or []
            if isinstance(event, dict) and event.get("type") == "test_result" and event.get("passed") is False]


def cluster_failures(rows: list[dict], min_size: int = 3) -> list[Cluster]:
    """Nhận trace dev và kích thước cụm tối thiểu, trả các Cluster tất định.

    Cụm dùng khóa family:tag đầu tiên, chỉ gồm tác vụ trượt, tính task_id
    duy nhất. Evidence lưu tối thiểu 2 event test_result thật dưới dạng
    {task_id, split, event}. hypothesis ban đầu rỗng. Loại cụm nhỏ hoặc
    thiếu evidence. Từ chối split khác dev bằng SplitError và min_size < 1
    bằng ValueError. Ví dụ 3 tác vụ cùng họ và tag đủ evidence tạo 1 cụm
    với min_size=3, còn 2 tác vụ tạo 0 cụm.

    Xem docs/GUIDE.md § CP1, docs/CONTRACTS.md § Hàm học viên.
    """
    if isinstance(min_size, bool) or not isinstance(min_size, int) or min_size < 1:
        raise ValueError("min_size phải là số nguyên >= 1")
    for row in rows:
        _require_dev(row)

    groups: dict[str, dict[str, list[dict]]] = {}
    for row in rows:
        if row.get("passed") is not False:
            continue
        tag = _first_tag(row)
        if tag is None:
            continue
        key = f"{row.get('family')}:{tag}"
        events = groups.setdefault(key, {}).setdefault(str(row["task_id"]), [])
        events.extend(_failing_events(row))

    clusters: list[Cluster] = []
    for key, tasks in groups.items():
        task_ids = sorted(tasks)
        evidence = [{"task_id": task_id, "split": "dev", "event": dict(event)}
                    for task_id in task_ids for event in tasks[task_id]]
        if len(task_ids) < min_size or len(evidence) < 2:
            continue
        clusters.append(Cluster(key=key, task_ids=task_ids, evidence=evidence))
    clusters.sort(key=lambda item: (-len(item.task_ids), item.key))
    return clusters
