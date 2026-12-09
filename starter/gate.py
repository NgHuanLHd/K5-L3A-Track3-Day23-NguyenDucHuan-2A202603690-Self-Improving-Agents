# Cho sẵn: TraceRow.from_dict (harness/contracts.py) kiểm schema, kiểu và token
# của một dòng trace. paired_bootstrap_ci (harness/stats.py) cố định cách lấy mẫu.
from math import comb

from harness.contracts import TraceRow
from harness.stats import paired_bootstrap_ci


class EvidenceError(ValueError):
    pass


def _rows(rows, branch: str) -> list[TraceRow]:
    if not isinstance(rows, list):
        raise EvidenceError(f"Nhánh {branch} không phải danh sách trace")
    parsed = []
    for index, row in enumerate(rows):
        if not isinstance(row, dict):
            raise EvidenceError(f"Dòng {index} của nhánh {branch} không phải object")
        try:
            parsed.append(TraceRow.from_dict(row))
        except (TypeError, ValueError, KeyError) as exc:
            raise EvidenceError(f"Dòng {index} của nhánh {branch} sai hợp đồng trace: {exc}") from exc
    return parsed


def check_integrity(base: list[dict], cand: list[dict], lock: dict) -> None:
    """Nhận hai trace val và khóa tương ứng, trả None khi bằng chứng hợp lệ.

    lock có tasks (map task_id sang sha256, protected, family), lock_hash,
    base_hash, cand_hash, evaluator_hash, budget_hash. Mọi vi phạm sau, và mọi
    dòng làm TraceRow.from_dict ném lỗi, đều gây EvidenceError:

    1. Mỗi nhánh có đúng tập task_id của lock, không thiếu, trùng hoặc thừa.
    2. split là "val", version là "v0" ở base và "v1" ở cand.
    3. config_hash bằng base_hash hoặc cand_hash theo nhánh; task_hash, family,
       protected khớp mục tác vụ; evaluator_hash, budget_hash, lock_hash khớp.
    4. usage.call_ids là list gồm 1 đến 3 phần tử khác nhau.
    5. Cả hai nhánh cùng một bộ (mode, model, seed, run_id).
    6. pair_order: sắp task_id, cặp thứ i (từ 0) dùng hai số 2i và 2i+1. i chẵn
       thì v0 nhận 2i, i lẻ thì v1 nhận 2i. Ví dụ task a: v0=0, v1=1; task b:
       v1=2, v0=3.

    Ví dụ 39 trong 40 task_id là lỗi, CLI ghi ERROR và thoát 2.

    Xem docs/GUIDE.md § CP4, docs/CONTRACTS.md § Bằng chứng gate.
    """
    if not isinstance(lock, dict) or not isinstance(lock.get("tasks"), dict) or not lock["tasks"]:
        raise EvidenceError("Khóa thiếu danh sách tác vụ")
    tasks = lock["tasks"]
    expected = set(tasks)
    branches = {"v0": (_rows(base, "v0"), lock.get("base_hash")), "v1": (_rows(cand, "v1"), lock.get("cand_hash"))}

    identity = set()
    order: dict[str, dict[str, int]] = {"v0": {}, "v1": {}}
    for version, (rows, config_hash) in branches.items():
        ids = [row.task_id for row in rows]
        if len(ids) != len(set(ids)):
            raise EvidenceError(f"Nhánh {version} có task_id trùng")
        if set(ids) != expected:
            missing, extra = sorted(expected - set(ids)), sorted(set(ids) - expected)
            raise EvidenceError(f"Nhánh {version} sai tập task_id (thiếu {missing[:3]}, thừa {extra[:3]})")
        if not config_hash:
            raise EvidenceError("Khóa thiếu hash cấu hình")
        for row in rows:
            entry = tasks[row.task_id]
            if row.split != "val":
                raise EvidenceError(f"{row.task_id}: split phải là val")
            if row.version != version:
                raise EvidenceError(f"{row.task_id}: version phải là {version}")
            if row.config_hash != config_hash:
                raise EvidenceError(f"{row.task_id}: config_hash không khớp khóa của {version}")
            if row.task_hash != entry.get("sha256"):
                raise EvidenceError(f"{row.task_id}: task_hash không khớp khóa")
            if row.family != entry.get("family") or row.protected != entry.get("protected"):
                raise EvidenceError(f"{row.task_id}: family hoặc protected không khớp khóa")
            for key in ("evaluator_hash", "budget_hash", "lock_hash"):
                if key in lock and getattr(row, key) != lock[key]:
                    raise EvidenceError(f"{row.task_id}: {key} không khớp khóa")
            call_ids = row.usage.get("call_ids")
            if (not isinstance(call_ids, list) or not 1 <= len(call_ids) <= 3
                    or len(set(map(str, call_ids))) != len(call_ids)
                    or not all(isinstance(item, str) and item for item in call_ids)):
                raise EvidenceError(f"{row.task_id}: usage.call_ids cần 1 đến 3 phần tử khác nhau")
            if type(row.pair_order) is not int:
                raise EvidenceError(f"{row.task_id}: pair_order phải là số nguyên")
            identity.add((row.mode, row.model, row.seed, row.run_id))
            order[version][row.task_id] = row.pair_order
    if len(identity) != 1:
        raise EvidenceError("Hai nhánh không cùng mode, model, seed và run_id")

    for i, task_id in enumerate(sorted(expected)):
        first, second = ("v0", "v1") if i % 2 == 0 else ("v1", "v0")
        if order[first][task_id] != 2 * i or order[second][task_id] != 2 * i + 1:
            raise EvidenceError(f"{task_id}: pair_order sai thứ tự xen kẽ")


def paired_table(base, cand, protected: set[str]) -> dict:
    """Nhận hai trace đã kiểm và tập ID protected, trả bảng kết quả ghép cặp.

    Khóa kết quả gồm n11, b, c, n00, c_protected và flips. Ghép theo task_id
    dù thứ tự list khác nhau. Không có cặp đổi kết quả thì flips rỗng.
    Ví dụ 2 cặp từ trượt thành đạt và 1 cặp protected từ đạt thành trượt
    cho b=2, c=1, c_protected=1. Bằng chứng lỗi thuộc check_integrity.

    Xem docs/STATS.md § Bảng ghép cặp.
    """
    after = {row["task_id"]: row for row in cand}
    table = {"n11": 0, "b": 0, "c": 0, "n00": 0, "c_protected": 0, "flips": []}
    for row in sorted(base, key=lambda item: item["task_id"]):
        task_id = row["task_id"]
        old, new = bool(row["passed"]), bool(after[task_id]["passed"])
        is_protected = task_id in protected
        if old and new:
            table["n11"] += 1
        elif not old and not new:
            table["n00"] += 1
        else:
            direction = "b" if new else "c"
            table[direction] += 1
            if direction == "c" and is_protected:
                table["c_protected"] += 1
            table["flips"].append({"task_id": task_id, "family": row.get("family"),
                                   "direction": direction, "protected": is_protected})
    return table


def mcnemar_exact(b: int, c: int) -> float:
    """Nhận số nguyên không âm b, c và trả xác suất McNemar exact hai phía.

    Giá trị nằm trong [0, 1]. Không có cặp bất đồng thì p=1. Đầu vào ngoài
    miền gây ValueError. Ví dụ b=10, c=4 cho p xấp xỉ 0,1796.

    Xem docs/STATS.md § McNemar exact.
    """
    for value in (b, c):
        if type(value) is not int or value < 0:
            raise ValueError("b và c phải là số nguyên không âm")
    m = b + c
    if m == 0:
        return 1.0
    tail = sum(comb(m, i) for i in range(min(b, c) + 1)) / 2 ** m
    return min(1.0, 2 * tail)


def decide(stats: dict, prereg: dict) -> tuple[str, list[str]]:
    """Nhận thống kê val hợp lệ và ngưỡng khóa, trả quyết định cùng lý do.

    ACCEPT khi thỏa mọi ngưỡng gate, danh sách lý do khi đó rỗng hoặc chứa
    ghi chú. REJECT trả đúng một chuỗi tiếng Việt cho mỗi ngưỡng bị vi phạm,
    chỉ áp alpha nếu require_significance bật. Giá trị bằng
    ngưỡng được chấp nhận. Ví dụ gain=3 với min_net_gain=4 cho REJECT,
    CLI thoát 1. EvidenceError và ERROR thuộc bước kiểm bằng chứng.

    Xem docs/BENCHMARK.md § Ngưỡng, docs/CONTRACTS.md § Bằng chứng gate.
    """
    reasons = []
    gain = stats["b"] - stats["c"]
    if gain < prereg["min_net_gain"]:
        reasons.append(f"Tăng ròng b − c = {gain} thấp hơn min_net_gain = {prereg['min_net_gain']}")
    if stats["c"] > prereg["max_broken"]:
        reasons.append(f"Số bài bị làm hỏng c = {stats['c']} vượt max_broken = {prereg['max_broken']}")
    if stats["c_protected"] > prereg["max_protected_broken"]:
        reasons.append(f"Số bài protected bị làm hỏng = {stats['c_protected']} vượt "
                       f"max_protected_broken = {prereg['max_protected_broken']}")
    if stats["critical"] > prereg["max_critical"]:
        reasons.append(f"Số lỗi critical = {stats['critical']} vượt max_critical = {prereg['max_critical']}")
    if stats["token_increase_pct"] > prereg["max_token_increase_pct"]:
        reasons.append(f"Token tăng {stats['token_increase_pct']:.2f} % vượt "
                       f"max_token_increase_pct = {prereg['max_token_increase_pct']} %")
    if prereg.get("require_significance") and stats["p_value"] > prereg["alpha"]:
        reasons.append(f"p = {stats['p_value']:.4f} lớn hơn alpha = {prereg['alpha']}")
    return ("REJECT", reasons) if reasons else ("ACCEPT", [])
