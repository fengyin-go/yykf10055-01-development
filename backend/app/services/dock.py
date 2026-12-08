"""卸货口占用视图、卸货进场联、门岗到口核销与改派领域服务。

业务不变量（对应 S11 验收场景）：

1. 卸货口身份按「场馆 + 口编号」区分：北馆北2 的预约不会计入南馆2号同名口；
2. 暂停的卸货口不再接收新的卸货进场联；已获入口受理的原联仍可完成到口核销；
3. 时段名额按 ``(日期, 卸货口, 时段)`` 原子计数，名额检查与改派签发在同一个
   ``BEGIN IMMEDIATE`` 写事务内完成，同一份名额不可能发给甲、乙两车两次；
4. 一张卸货进场联最多产生一条实际到口记录：核销重试幂等；已取消的联不得入场。
"""
from __future__ import annotations

import re
from copy import deepcopy
from datetime import datetime
from typing import Any

from app.seed import SEED_ROWS
from app.store import store

WORK_MODULE = "dock_work"
TRANSPORT_MODULE = "transport"
SCENARIO_DATE = "2026-12-08"

DOCK_ENABLED = "启用"
DOCK_SUSPENDED = "暂停"
DOCK_STATUSES = (DOCK_ENABLED, DOCK_SUSPENDED)

PERMIT_SIGNED = "已签出"
PERMIT_ACCEPTED = "入口已受理"
PERMIT_VERIFIED = "到口已核销"
PERMIT_CANCELED = "已取消"
PERMIT_STATUSES = (
    PERMIT_SIGNED,
    PERMIT_ACCEPTED,
    PERMIT_VERIFIED,
    PERMIT_CANCELED,
)
ACTIVE_PERMIT_STATUSES = {PERMIT_SIGNED, PERMIT_ACCEPTED, PERMIT_VERIFIED}

HALL_ALIASES = {
    "北": "北馆",
    "北馆": "北馆",
    "北区": "北馆",
    "北馆区": "北馆",
    "南": "南馆",
    "南馆": "南馆",
    "南区": "南馆",
    "南馆区": "南馆",
}
HALL_ORDER = {"北馆": 0, "南馆": 1}


# ---------------------------------------------------------------------------
# 时间与标识工具
# ---------------------------------------------------------------------------

def to_minutes(value: Any) -> int | None:
    """把 ``08:20`` / ``08:20:30`` / ISO 时间解析为当天分钟数。"""
    if value is None:
        return None
    text = str(value).strip()
    if not text:
        return None
    if "T" in text or (" " in text and ":" in text):
        try:
            dt = datetime.fromisoformat(text.replace("/", "-"))
            return dt.hour * 60 + dt.minute
        except ValueError:
            pass
    match = re.match(r"^(\d{1,2})[:：](\d{2})(?::\d{2})?$", text)
    if match:
        return int(match.group(1)) * 60 + int(match.group(2))
    compact = re.match(r"^(\d{2})(\d{2})$", text)
    if compact:
        return int(compact.group(1)) * 60 + int(compact.group(2))
    return None


def hm(minutes: int) -> str:
    return f"{minutes // 60:02d}:{minutes % 60:02d}"


def normalize_hall(value: Any) -> str | None:
    if value is None:
        return None
    text = str(value).strip()
    if not text:
        return None
    return HALL_ALIASES.get(text, text if text.endswith("馆") else f"{text}馆")


def normalize_slot(start: Any, end: Any) -> tuple[str | None, str | None]:
    s_min = to_minutes(start)
    e_min = to_minutes(end)
    return (hm(s_min) if s_min is not None else None,
            hm(e_min) if e_min is not None else None)


def intervals_overlap(a_start: str | None, a_end: str | None,
                      b_start: str | None, b_end: str | None) -> bool:
    as_, ae = to_minutes(a_start), to_minutes(a_end)
    bs, be = to_minutes(b_start), to_minutes(b_end)
    if None in (as_, ae, bs, be):
        return False
    return as_ < be and bs < ae


def now_text() -> str:
    return datetime.now().strftime("%Y-%m-%d %H:%M:%S")


def now_hm() -> str:
    return datetime.now().strftime("%H:%M")


def compact_date(date_text: str) -> str:
    return re.sub(r"\D", "", str(date_text or SCENARIO_DATE))[:8]


def ok_result(message: str, **payload: Any) -> dict[str, Any]:
    return {"ok": True, "message": message, **payload}


def fail_result(message: str, code: str | None = None, **payload: Any) -> dict[str, Any]:
    result: dict[str, Any] = {"ok": False, "message": message}
    if code:
        result["code"] = code
    result.update(payload)
    return result


# ---------------------------------------------------------------------------
# 领域服务
# ---------------------------------------------------------------------------

class DockService:
    MODULE = WORK_MODULE

    # ---- 读取与解析 -------------------------------------------------------

    def _doc(self) -> dict[str, Any]:
        rows = store.rows(WORK_MODULE)
        if not rows:
            raise RuntimeError("卸货口领域数据未初始化")
        return rows[0]

    def state(self) -> dict[str, Any]:
        doc = self._doc()
        return ok_result(
            "卸货口领域状态",
            scenario_date=doc.get("scenario_date", SCENARIO_DATE),
            docks=deepcopy(doc.get("docks", [])),
            quotas=deepcopy(doc.get("quotas", [])),
            permits=deepcopy(doc.get("permits", [])),
            arrivals=deepcopy(doc.get("arrivals", [])),
            reassignments=deepcopy(doc.get("reassignments", [])),
            events=list(reversed(deepcopy(doc.get("events", [])))),
        )

    def list_docks(self, hall: str | None = None) -> dict[str, Any]:
        doc = self._doc()
        norm_hall = normalize_hall(hall) if hall else None
        docks = doc.get("docks", [])
        if norm_hall:
            docks = [d for d in docks if d.get("场馆") == norm_hall]
        return ok_result("卸货口列表", docks=deepcopy(docks), total=len(docks))

    def _resolve_dock(self, doc: dict[str, Any], key: Any,
                      hall: str | None = None) -> dict[str, Any] | None:
        """按 id / 口名称（北2）/ 口编号（2，可结合场馆）解析卸货口。"""
        if key is None or str(key).strip() == "":
            return None
        raw = str(key).strip()
        docks = doc.get("docks", [])
        norm_hall = normalize_hall(hall) if hall else None

        if raw.isdigit():
            by_id = next((d for d in docks if int(d.get("id", -1)) == int(raw)), None)
            if by_id is not None:
                return by_id

        by_name = [d for d in docks if d.get("口名称") == raw]
        if norm_hall:
            hall_scoped = [d for d in by_name if d.get("场馆") == norm_hall]
            if hall_scoped:
                return hall_scoped[0]
        if len(by_name) == 1:
            return by_name[0]

        by_code = [d for d in docks if str(d.get("口编号", "")) == raw]
        if norm_hall:
            hall_scoped = [d for d in by_code if d.get("场馆") == norm_hall]
            if hall_scoped:
                return hall_scoped[0]
        if len(by_code) == 1:
            return by_code[0]

        # 兼容「北2号口」「2号口」这类写法
        stripped = re.sub(r"号?卸货口?$|号口$", "", raw)
        if stripped != raw:
            return self._resolve_dock(doc, stripped, hall=hall)
        return None

    def _find_permit(self, doc: dict[str, Any], key: Any) -> dict[str, Any] | None:
        if key is None:
            return None
        raw = str(key).strip()
        if raw.isdigit():
            found = next((p for p in doc.get("permits", []) if int(p.get("id", -1)) == int(raw)), None)
            if found:
                return found
        return next((p for p in doc.get("permits", []) if p.get("联号") == raw), None)

    def _find_quota(self, doc: dict[str, Any], date: str, dock_id: int,
                    start: str | None, end: str | None) -> dict[str, Any] | None:
        return next(
            (q for q in doc.get("quotas", [])
             if q.get("日期") == date and int(q.get("dock_id", -1)) == int(dock_id)
             and q.get("时段开始") == start and q.get("时段结束") == end),
            None,
        )

    # ---- 占用视图：把物流排期运单与进场联统一成占用条目 -------------------

    def _transport_slot(self, row: dict[str, Any]) -> dict[str, Any] | None:
        start = row.get("时段开始")
        end = row.get("时段结束")
        arrival = str(row.get("到达时间") or "")
        if not start and " " in arrival:
            start = arrival.split(" ", 1)[1][:5]
        start_s, end_s = normalize_slot(start, end)
        if not start_s or not end_s:
            return None
        date = row.get("排班日期") or (arrival[:10] if len(arrival) >= 10 else SCENARIO_DATE)
        area = str(row.get("卸货区域") or "").strip()
        hall = normalize_hall(row.get("场馆")) or (
            "北馆" if area.startswith("北") else "南馆" if area.startswith("南") else None
        )
        code = str(row.get("卸货口编号") or "").strip()
        if not code:
            match = re.match(r"^[南北]?\s*(\d+)", area)
            if match:
                code = match.group(1)
        label = area if area else (f"{hall[0]}{code}" if hall and code else None)
        return {
            "date": str(date), "hall": hall, "code": code or None,
            "label": label, "start": start_s, "end": end_s,
        }

    def _transport_entry(self, row: dict[str, Any], doc: dict[str, Any]) -> dict[str, Any] | None:
        slot = self._transport_slot(row)
        if slot is None:
            return None
        dock = None
        if slot["label"]:
            dock = self._resolve_dock(doc, slot["label"], hall=slot["hall"])
        if dock is None and slot["code"] and slot["hall"]:
            dock = next(
                (d for d in doc["docks"]
                 if d.get("场馆") == slot["hall"] and str(d.get("口编号")) == slot["code"]),
                None,
            )
        moved = bool(row.get("占用有效", True) is False) or str(
            row.get("改派状态") or ""
        ).startswith("已改派")
        active = (not moved) and str(row.get("status")) != "已撤回"
        role = row.get("业务角色") or row.get("承运公司") or f"运单{row.get('id')}"
        return {
            "kind": "schedule",
            "source": "物流排期",
            "transport_id": row.get("id"),
            "permit_id": None,
            "permit_no": None,
            "凭据类型": None,
            "登记编号": row.get("登记编号"),
            "角色": role,
            "承运公司": row.get("承运公司"),
            "车辆": row.get("车辆型号") or row.get("车牌号码"),
            "date": slot["date"],
            "hall": dock.get("场馆") if dock else slot["hall"],
            "dock": dock.get("口名称") if dock else slot["label"],
            "dock_id": dock.get("id") if dock else None,
            "dock_code": dock.get("口编号") if dock else slot["code"],
            "start": slot["start"],
            "end": slot["end"],
            "status": row.get("status"),
            "active": active,
            "原卸货口": None,
        }

    def _permit_entry(self, permit: dict[str, Any]) -> dict[str, Any]:
        return {
            "kind": "permit",
            "source": "卸货进场联",
            "transport_id": permit.get("运单id"),
            "permit_id": permit.get("id"),
            "permit_no": permit.get("联号"),
            "凭据类型": permit.get("凭据类型"),
            "登记编号": permit.get("登记编号"),
            "角色": permit.get("角色") or permit.get("承运公司") or permit.get("联号"),
            "承运公司": permit.get("承运公司"),
            "车辆": permit.get("车辆") or permit.get("车牌号码"),
            "date": permit.get("日期"),
            "hall": permit.get("场馆"),
            "dock": permit.get("卸货口"),
            "dock_id": permit.get("dock_id"),
            "dock_code": permit.get("口编号"),
            "start": permit.get("时段开始"),
            "end": permit.get("时段结束"),
            "status": permit.get("状态"),
            "active": permit.get("状态") in ACTIVE_PERMIT_STATUSES,
            "原卸货口": permit.get("原卸货口"),
        }

    def _all_entries(self, doc: dict[str, Any]) -> list[dict[str, Any]]:
        entries = [
            entry
            for row in store.rows(TRANSPORT_MODULE)
            if (entry := self._transport_entry(row, doc)) is not None
        ]
        entries.extend(self._permit_entry(p) for p in doc.get("permits", []))
        return entries

    def _active_allocations(self, doc: dict[str, Any],
                             transport_rows: list[dict[str, Any]],
                             date: str, dock_id: int,
                             start: str, end: str) -> list[dict[str, Any]]:
        result: list[dict[str, Any]] = []
        for row in transport_rows:
            entry = self._transport_entry(row, doc)
            if (entry and entry["active"] and entry["date"] == date
                    and entry["dock_id"] == dock_id
                    and entry["start"] == start and entry["end"] == end):
                result.append(entry)
        for permit in doc.get("permits", []):
            entry = self._permit_entry(permit)
            if (entry["active"] and entry["date"] == date
                    and entry["dock_id"] == dock_id
                    and entry["start"] == start and entry["end"] == end):
                result.append(entry)
        return result

    def occupancy(self, *, date: str | None = None, hall: str | None = None,
                  dock: str | None = None, start: str | None = None,
                  end: str | None = None,
                  include_inactive: bool = False) -> dict[str, Any]:
        doc = self._doc()
        query_date = date or doc.get("scenario_date", SCENARIO_DATE)
        norm_hall = normalize_hall(hall) if hall else None
        dock_obj = self._resolve_dock(doc, dock, hall=norm_hall) if dock else None
        unknown_dock = bool(dock and dock_obj is None)
        q_start = to_minutes(start) if start else None
        q_end = to_minutes(end) if end else None

        entries = self._all_entries(doc)
        entries = [e for e in entries if e.get("date") == query_date]
        if norm_hall:
            entries = [e for e in entries if e.get("hall") == norm_hall]
        if dock_obj is not None:
            entries = [e for e in entries if e.get("dock_id") == dock_obj["id"]]
        elif unknown_dock:
            entries = []
        if q_start is not None and q_end is not None:
            entries = [
                e for e in entries
                if intervals_overlap(e.get("start"), e.get("end"),
                                     hm(q_start), hm(q_end))
            ]
        if not include_inactive:
            entries = [e for e in entries if e["active"]]

        # 按「日期 + 卸货口 + 精确时段」聚合成占用块（视图的一行/一个车道块）。
        groups: dict[tuple[Any, ...], list[dict[str, Any]]] = {}
        for entry in entries:
            key = (entry["date"], entry["dock_id"], entry["start"], entry["end"])
            groups.setdefault(key, []).append(entry)

        blocks: list[dict[str, Any]] = []
        for (b_date, b_dock_id, b_start, b_end), occupants in groups.items():
            dock_row = next((d for d in doc["docks"] if d["id"] == b_dock_id), None)
            quota = self._find_quota(doc, b_date, b_dock_id, b_start, b_end) if dock_row else None
            used = len(self._active_allocations(
                doc, store.rows(TRANSPORT_MODULE), b_date, b_dock_id, b_start, b_end))
            capacity = quota.get("容量") if quota else None
            # 撞口判定：同口同日时段相交的活跃业务按「运单/角色」去重后超过一笔。
            same_dock = [
                e for e in self._all_entries(doc)
                if e["active"] and e["date"] == b_date
                and e["dock_id"] == b_dock_id
                and intervals_overlap(e["start"], e["end"], b_start, b_end)
            ]
            business_keys = {
                e.get("transport_id") or f"role:{e.get('角色')}" for e in same_dock
            }
            conflict = len(business_keys) > 1
            blocks.append({
                "date": b_date,
                "hall": dock_row["场馆"] if dock_row else None,
                "dock": dock_row["口名称"] if dock_row else None,
                "dock_id": b_dock_id,
                "dock_status": dock_row.get("状态") if dock_row else None,
                "start": b_start,
                "end": b_end,
                "capacity": capacity,
                "used": used,
                "remaining": (capacity - used) if capacity is not None else None,
                "conflict": bool(conflict),
                "business_count": len(business_keys),
                "occupants": sorted(occupants, key=lambda e: (e["kind"] != "schedule", e["transport_id"] or 0)),
            })

        hall_rank = lambda b: HALL_ORDER.get(b["hall"], 9)
        blocks.sort(key=lambda b: (hall_rank(b), b["dock_id"] or 0, b["start"] or ""))
        flat = [e for b in blocks for e in b["occupants"]]
        return ok_result(
            "卸货口占用视图",
            query={"date": query_date, "hall": norm_hall,
                   "dock": dock_obj["口名称"] if dock_obj else dock,
                   "start": normalize_slot(start, end)[0] if start else None,
                   "end": normalize_slot(start, end)[1] if end else None,
                   "unknown_dock": unknown_dock},
            date=query_date,
            total=len(flat),
            items=flat,
            blocks=blocks,
        )

    # ---- 事件流 -----------------------------------------------------------

    def _add_event(self, doc: dict[str, Any], event_type: str, target: str,
                   detail: str, operator: str = "调度员",
                   gate: str | None = None) -> None:
        doc["seq"]["event"] = int(doc["seq"].get("event", 0)) + 1
        doc["events"].append({
            "id": doc["seq"]["event"],
            "时间": now_text(),
            "类型": event_type,
            "对象": target,
            "操作员": operator,
            "岗口": gate,
            "明细": detail,
        })

    # ---- 暂停 / 恢复卸货口 ------------------------------------------------

    def set_dock_status(self, key: Any, status: str,
                        values: dict[str, Any] | None = None) -> dict[str, Any]:
        values = values or {}
        with store.edit(WORK_MODULE) as records:
            doc = records[0]
            dock = self._resolve_dock(doc, key, hall=values.get("hall"))
            if dock is None:
                return fail_result(f"卸货口「{key}」不存在")
            if dock.get("状态") == status:
                return ok_result(
                    f"卸货口「{dock['口名称']}」已是{status}状态",
                    idempotent=True, dock=deepcopy(dock),
                )
            dock["状态"] = status
            operator = values.get("operator") or "调度员·林岚"
            if status == DOCK_SUSPENDED:
                detail = (f"调度员暂停{dock['口名称']}：暂停期间不再接收新的卸货进场联；"
                         f"已受理原联的到口核销仍可继续。原因：{values.get('reason') or '撞口处置'}")
                self._add_event(doc, "暂停卸货口", dock["口名称"], detail, operator,
                                gate=f"{dock['口名称']}岗")
                message = f"卸货口「{dock['口名称']}」已暂停使用，不再接收新的卸货联"
            else:
                self._add_event(doc, "恢复卸货口", dock["口名称"],
                                f"卸货口「{dock['口名称']}」恢复接收卸货进场联。", operator)
                message = f"卸货口「{dock['口名称']}」已恢复使用"
            return ok_result(message, dock=deepcopy(dock))

    # ---- 签出卸货进场联 ---------------------------------------------------

    def _find_transport(self, values: dict[str, Any]) -> dict[str, Any] | None:
        rows = store.rows(TRANSPORT_MODULE)
        if values.get("transport_id") is not None:
            try:
                tid = int(values["transport_id"])
            except (TypeError, ValueError):
                tid = None
            if tid is not None:
                return next((r for r in rows if int(r.get("id", -1)) == tid), None)
        for field in ("transport_no", "登记编号"):
            if values.get(field):
                token = str(values[field]).strip()
                found = next((r for r in rows if str(r.get("登记编号", "")) == token), None)
                if found:
                    return found
        role = values.get("role") or values.get("业务角色")
        if role:
            token = str(role).strip()
            return next(
                (r for r in rows
                 if token in str(r.get("业务角色", ""))
                 or token in str(r.get("备注说明", ""))
                 or token in str(r.get("承运公司", ""))),
                None,
            )
        return None

    def _capacity_message(self, doc: dict[str, Any], transport_rows: list[dict[str, Any]],
                           date: str, dock: dict[str, Any],
                           start: str, end: str) -> str | None:
        quota = self._find_quota(doc, date, dock["id"], start, end)
        if quota is None:
            return None
        used = len(self._active_allocations(
            doc, transport_rows, date, dock["id"], start, end))
        capacity = int(quota["容量"])
        if used >= capacity:
            return (f"「{dock['口名称']}」{date} {start}-{end} 名额已满"
                    f"（容量 {capacity}、已占 {used}、剩余 {capacity - used}），"
                    f"同一份名额不能重复发放")
        return None

    def sign_permit(self, values: dict[str, Any]) -> dict[str, Any]:
        with store.edit(WORK_MODULE) as records:
            doc = records[0]
            transport = self._find_transport(values)
            slot = self._transport_slot(transport) if transport else None

            date = values.get("date") or values.get("日期") or (slot or {}).get("date") or SCENARIO_DATE
            start_s, end_s = normalize_slot(
                values.get("start") or values.get("时段开始") or (slot or {}).get("start"),
                values.get("end") or values.get("时段结束") or (slot or {}).get("end"),
            )
            if not start_s or not end_s:
                return fail_result("签出卸货进场联需要时段（start/end，HH:MM）")

            dock_key = (values.get("dock") or values.get("卸货口")
                        or (transport or {}).get("卸货区域")
                        or (slot or {}).get("label"))
            hall = values.get("hall") or values.get("场馆") or (slot or {}).get("hall")
            dock = self._resolve_dock(doc, dock_key, hall=hall)
            if dock is None:
                return fail_result(f"卸货口「{dock_key}」不存在，请先登记卸货口")
            if dock["状态"] == DOCK_SUSPENDED:
                return fail_result(
                    f"卸货口「{dock['口名称']}」已暂停使用，暂停期间不再接收新的卸货进场联",
                    code="DOCK_SUSPENDED", dock=deepcopy(dock))

            # 同一运单在同一口同时段已有有效联：幂等返回，不重复签出。
            for existing in doc.get("permits", []):
                if (existing.get("运单id") == (transport or {}).get("id")
                        and existing.get("dock_id") == dock["id"]
                        and existing.get("日期") == date
                        and existing.get("时段开始") == start_s
                        and existing.get("时段结束") == end_s
                        and existing.get("状态") in ACTIVE_PERMIT_STATUSES):
                    return ok_result(
                        f"该运单已有有效卸货进场联 {existing['联号']}（{existing['状态']}），不重复签出",
                        idempotent=True, permit=deepcopy(existing))

            transport_rows = store.rows(TRANSPORT_MODULE)
            full = self._capacity_message(doc, transport_rows, date, dock, start_s, end_s)
            if full:
                return fail_result(full, code="SLOT_FULL")
            quota = self._find_quota(doc, date, dock["id"], start_s, end_s)
            if quota is None:
                clashes = [
                    e for e in self._active_allocations(
                        doc, transport_rows, date, dock["id"], start_s, end_s)
                    if intervals_overlap(e["start"], e["end"], start_s, end_s)
                ]
                if clashes:
                    names = "、".join(str(e.get("角色")) for e in clashes)
                    return fail_result(
                        f"「{dock['口名称']}」{date} {start_s}-{end_s} 与 {names} 的进车安排撞口，"
                        f"不能签出同一时段的新联", code="DOCK_CONFLICT")

            doc["seq"]["permit"] = int(doc["seq"].get("permit", 0)) + 1
            pid = doc["seq"]["permit"]
            permit_no = values.get("联号") or f"XHL-{compact_date(date)}-{pid:04d}"
            role = values.get("role") or values.get("业务角色") or (
                transport.get("业务角色") if transport else None) or values.get("carrier") or "临时候车"
            permit = {
                "id": pid,
                "联号": permit_no,
                "凭据类型": "卸货进场联（原联）",
                "运单id": transport.get("id") if transport else values.get("transport_id"),
                "登记编号": (transport or {}).get("登记编号") or values.get("登记编号"),
                "角色": role,
                "承运公司": (transport or {}).get("承运公司") or values.get("carrier"),
                "车辆": ((transport or {}).get("车辆型号") or values.get("vehicle")),
                "车牌号码": (transport or {}).get("车牌号码") or values.get("车牌号码"),
                "日期": date,
                "场馆": dock["场馆"],
                "dock_id": dock["id"],
                "卸货口": dock["口名称"],
                "口编号": dock["口编号"],
                "原卸货口": dock["口名称"],
                "时段开始": start_s,
                "时段结束": end_s,
                "状态": PERMIT_SIGNED,
                "签出时间": now_text(),
                "到口请求时间": None,
                "受理时间": None,
                "受理岗": None,
                "受理操作员": None,
                "实际到口时间": None,
                "核销时间": None,
                "核销岗": None,
                "arrival_id": None,
                "来源联号": None,
                "备注": values.get("remark") or "调度员签出",
            }
            doc["permits"].append(permit)
            self._add_event(
                doc, "签出卸货进场联", permit_no,
                f"为{role}签出{dock['场馆']}{dock['口名称']} {date} {start_s}-{end_s} 卸货进场联",
                values.get("operator") or "调度员·林岚")
            return ok_result(
                f"卸货进场联 {permit_no} 已签出：{role} → {dock['场馆']}{dock['口名称']} "
                f"{start_s}-{end_s}",
                permit=deepcopy(permit))

    # ---- 入口受理 / 到口核销 / 取消 --------------------------------------

    def accept_permit(self, key: Any, values: dict[str, Any] | None = None) -> dict[str, Any]:
        values = values or {}
        with store.edit(WORK_MODULE) as records:
            doc = records[0]
            permit = self._find_permit(doc, key)
            if permit is None:
                return fail_result(f"卸货进场联「{key}」不存在")
            if permit["状态"] == PERMIT_CANCELED:
                return fail_result(f"联 {permit['联号']} 已取消，不能受理到口请求",
                                   code="PERMIT_CANCELED", permit=deepcopy(permit))
            if permit["状态"] == PERMIT_ACCEPTED:
                return ok_result(
                    f"联 {permit['联号']}（{permit.get('角色')}）的到口请求已获"
                    f"{permit.get('卸货口')}入口受理，无需重复受理",
                    idempotent=True, permit=deepcopy(permit))
            if permit["状态"] == PERMIT_VERIFIED:
                return ok_result(f"联 {permit['联号']} 已完成到口核销",
                                 idempotent=True, permit=deepcopy(permit))
            permit["状态"] = PERMIT_ACCEPTED
            permit["受理时间"] = now_text()
            permit["受理岗"] = values.get("gate") or f"{permit.get('卸货口')}入口"
            permit["受理操作员"] = values.get("operator") or "门岗·吴入"
            if values.get("request_time"):
                permit["到口请求时间"] = str(values["request_time"])
            self._add_event(
                doc, "入口受理", permit["联号"],
                f"{permit.get('角色')}到口请求获{permit.get('卸货口')}入口受理，等待{permit.get('卸货口')}岗到口核销",
                permit["受理操作员"], gate=permit["受理岗"])
            return ok_result(
                f"联 {permit['联号']} 的到口请求已获{permit['卸货口']}入口受理",
                permit=deepcopy(permit))

    def _arrival_for_permit(self, doc: dict[str, Any], permit: dict[str, Any]) -> dict[str, Any] | None:
        return next(
            (a for a in doc.get("arrivals", [])
             if a.get("permit_id") == permit.get("id") or a.get("联号") == permit.get("联号")),
            None,
        )

    def verify_permit(self, key: Any, values: dict[str, Any] | None = None) -> dict[str, Any]:
        values = values or {}
        with store.edit(WORK_MODULE) as records:
            doc = records[0]
            permit = self._find_permit(doc, key)
            if permit is None:
                return fail_result(f"卸货进场联「{key}」不存在")
            if permit["状态"] == PERMIT_CANCELED:
                return fail_result(
                    f"卸货进场联 {permit['联号']} 已取消：丢包后重试原联也不能凭已取消的联入场",
                    code="PERMIT_CANCELED", permit=deepcopy(permit))
            existing = self._arrival_for_permit(doc, permit)
            if permit["状态"] == PERMIT_VERIFIED or existing is not None:
                arrival = existing or next(
                    (a for a in doc["arrivals"] if a.get("id") == permit.get("arrival_id")), None)
                return ok_result(
                    f"联 {permit['联号']}（{permit.get('角色')}）已完成到口核销，"
                    f"实际到口记录唯一（记录号 {arrival['id'] if arrival else permit.get('arrival_id')}），"
                    f"丢包重试不重复登记",
                    idempotent=True, arrival=deepcopy(arrival) if arrival else None,
                    permit=deepcopy(permit))

            # 时序上先入口受理、再到口核销；若调用方直接核销已签出联，补记受理环节。
            if permit["状态"] == PERMIT_SIGNED:
                permit["状态"] = PERMIT_ACCEPTED
                permit["受理时间"] = now_text()
                permit["受理岗"] = f"{permit.get('卸货口')}入口"
                permit["受理操作员"] = values.get("operator") or "门岗"

            actual_raw = values.get("actual_time") or values.get("实际到口时间")
            actual_min = to_minutes(actual_raw) if actual_raw else None
            actual_time = hm(actual_min) if actual_min is not None else now_hm()
            verify_time = now_text()
            gate = values.get("gate") or f"{permit.get('卸货口')}岗"
            operator = values.get("operator") or f"{permit.get('卸货口')}岗核验员"

            doc["seq"]["arrival"] = int(doc["seq"].get("arrival", 0)) + 1
            arrival_id = doc["seq"]["arrival"]
            original_dock = permit.get("原卸货口") or permit.get("卸货口")
            arrival = {
                "id": arrival_id,
                "联号": permit["联号"],
                "permit_id": permit["id"],
                "凭据类型": permit.get("凭据类型"),
                "运单id": permit.get("运单id"),
                "登记编号": permit.get("登记编号"),
                "角色": permit.get("角色"),
                "承运公司": permit.get("承运公司"),
                "车辆": permit.get("车辆"),
                "车牌号码": permit.get("车牌号码"),
                "日期": permit.get("日期"),
                "场馆": permit.get("场馆"),
                "实际卸货口": permit.get("卸货口"),
                "原卸货口": original_dock,
                "时段开始": permit.get("时段开始"),
                "时段结束": permit.get("时段结束"),
                "原时段开始": permit.get("原时段开始") or permit.get("时段开始"),
                "原时段结束": permit.get("原时段结束") or permit.get("时段结束"),
                "实际到口时间": actual_time,
                "核销时间": verify_time,
                "核销岗": gate,
                "操作员": operator,
                "来源": "进场时序·卸货进场联核销",
                "幂等键": permit["联号"],
            }
            doc["arrivals"].append(arrival)
            permit["状态"] = PERMIT_VERIFIED
            permit["arrival_id"] = arrival_id
            permit["实际到口时间"] = actual_time
            permit["核销时间"] = verify_time
            permit["核销岗"] = gate
            self._add_event(
                doc, "到口核销", permit["联号"],
                f"门岗凭卸货进场联核销{permit.get('角色')}车辆：实际到口 {actual_time}，"
                f"实际口 {permit.get('卸货口')}，原卸货口 {original_dock}，登记到口记录 #{arrival_id}",
                operator, gate=gate)
            return ok_result(
                f"已凭联 {permit['联号']} 核销{permit.get('角色')}车辆：实际到口时间 {actual_time}，"
                f"原卸货口 {original_dock}，到口记录 #{arrival_id}（唯一）",
                arrival=deepcopy(arrival), permit=deepcopy(permit))

    def cancel_permit(self, key: Any, values: dict[str, Any] | None = None) -> dict[str, Any]:
        values = values or {}
        with store.edit(WORK_MODULE) as records:
            doc = records[0]
            permit = self._find_permit(doc, key)
            if permit is None:
                return fail_result(f"卸货进场联「{key}」不存在")
            if permit["状态"] == PERMIT_CANCELED:
                return ok_result(f"联 {permit['联号']} 已是取消状态",
                                 idempotent=True, permit=deepcopy(permit))
            if permit["状态"] == PERMIT_VERIFIED or self._arrival_for_permit(doc, permit):
                return fail_result(
                    f"联 {permit['联号']} 已到口核销并保留实际到口记录，不能取消",
                    code="PERMIT_VERIFIED", permit=deepcopy(permit))
            permit["状态"] = PERMIT_CANCELED
            permit["取消时间"] = now_text()
            permit["取消原因"] = values.get("reason") or "停口/撞口处置需要取消原联"
            self._add_event(
                doc, "取消卸货进场联", permit["联号"],
                f"取消{permit.get('角色')}原联 {permit['联号']}：{permit['取消原因']}；"
                f"该联不得再用于门岗入场，需凭改派凭据重新入场",
                values.get("operator") or "调度员·林岚")
            return ok_result(
                f"原联 {permit['联号']} 已取消，不能再凭其入场；请用改派凭据安排重新入场",
                permit=deepcopy(permit))

    def list_arrivals(self, role: str | None = None,
                      permit_key: str | None = None) -> dict[str, Any]:
        doc = self._doc()
        arrivals = deepcopy(doc.get("arrivals", []))
        if role:
            arrivals = [a for a in arrivals if str(role) in str(a.get("角色", ""))]
        if permit_key:
            permit = self._find_permit(doc, permit_key)
            no = permit["联号"] if permit else str(permit_key)
            arrivals = [a for a in arrivals if a.get("联号") == no or a.get("permit_id") == (
                permit and permit.get("id"))]
        return ok_result("实际到口记录", arrivals=arrivals, total=len(arrivals))

    # ---- 改派（原子名额发放 + 改派凭据） ----------------------------------

    def reassign(self, values: dict[str, Any]) -> dict[str, Any]:
        with store.edit_many([WORK_MODULE, TRANSPORT_MODULE]) as snapshots:
            doc = snapshots[WORK_MODULE][0]
            transport_rows = snapshots[TRANSPORT_MODULE]

            source_permit: dict[str, Any] | None = None
            permit_key = (values.get("permit_id") or values.get("permit_key")
                          or values.get("联号") or values.get("permit_no"))
            if permit_key:
                source_permit = self._find_permit(doc, permit_key)
                if source_permit is None:
                    return fail_result(f"原卸货进场联「{permit_key}」不存在")

            transport: dict[str, Any] | None = None
            if values.get("transport_id") is not None:
                try:
                    tid = int(values["transport_id"])
                except (TypeError, ValueError):
                    tid = None
                transport = next((r for r in transport_rows if int(r.get("id", -1)) == tid), None)
            if transport is None:
                for field in ("transport_no", "登记编号"):
                    if values.get(field):
                        token = str(values[field]).strip()
                        transport = next(
                            (r for r in transport_rows if str(r.get("登记编号", "")) == token), None)
                        if transport:
                            break
            if transport is None:
                role_token = values.get("role") or values.get("业务角色")
                if role_token:
                    token = str(role_token).strip()
                    transport = next(
                        (r for r in transport_rows
                         if token in str(r.get("业务角色", ""))
                         or token in str(r.get("备注说明", ""))),
                        None)
            if transport is None and source_permit is not None:
                transport = next(
                    (r for r in transport_rows if r.get("id") == source_permit.get("运单id")), None)
            if transport is None:
                return fail_result(
                    "无法确定改派对象：请提供 transport_id、role（甲车/乙车）或原联号")

            src_slot = self._transport_slot(transport) or {}
            src_dock = self._resolve_dock(
                doc, transport.get("卸货区域") or src_slot.get("label"),
                hall=transport.get("场馆") or src_slot.get("hall"))
            src_date = str(transport.get("排班日期")
                           or (source_permit or {}).get("日期")
                           or doc.get("scenario_date", SCENARIO_DATE))
            src_start = transport.get("时段开始") or (source_permit or {}).get("时段开始")
            src_end = transport.get("时段结束") or (source_permit or {}).get("时段结束")
            src_start_s, src_end_s = normalize_slot(src_start, src_end)
            src_label = (src_dock["口名称"] if src_dock else transport.get("卸货区域")
                          or (source_permit or {}).get("卸货口"))
            src_hall = ((src_dock["场馆"] if src_dock else transport.get("场馆"))
                        or (source_permit or {}).get("场馆"))
            role = (transport.get("业务角色") or values.get("role")
                    or values.get("业务角色")
                    or (source_permit or {}).get("角色") or "临时候车")

            target_key = (values.get("target_dock") or values.get("dock")
                          or values.get("目标卸货口"))
            target_hall = values.get("target_hall") or values.get("hall") or values.get("目标场馆")
            target_dock = self._resolve_dock(doc, target_key, hall=target_hall)
            if target_dock is None:
                return fail_result(f"目标卸货口「{target_key}」不存在")
            if target_dock["状态"] == DOCK_SUSPENDED:
                return fail_result(
                    f"目标卸货口「{target_dock['口名称']}」已暂停使用，不能改派过去",
                    code="DOCK_SUSPENDED")

            date = str(values.get("date") or values.get("日期") or src_date)
            start_s, end_s = normalize_slot(
                values.get("start") or values.get("target_start") or src_start_s,
                values.get("end") or values.get("target_end") or src_end_s)
            if not start_s or not end_s:
                return fail_result("改派目标时段不完整：需要 start/end（HH:MM）")

            # 同一运单重复提交同一改派：返回已签发凭据，不重复占名额。
            existing_ra = next(
                (r for r in doc.get("reassignments", [])
                 if r.get("运单id") == transport.get("id")
                 and int(r.get("目标dock_id", -1)) == target_dock["id"]
                 and r.get("目标日期") == date
                 and r.get("目标时段开始") == start_s
                 and r.get("目标时段结束") == end_s
                 and r.get("状态") == "已办理"),
                None)
            if existing_ra is not None:
                cred = self._find_permit(doc, existing_ra.get("凭据permit_id"))
                return ok_result(
                    f"{role} 至 {target_dock['口名称']} {start_s}-{end_s} 的改派已办理，"
                    f"凭据 {existing_ra['凭据号']} 可继续使用，不重复发放名额",
                    idempotent=True, reassignment=deepcopy(existing_ra),
                    permit=deepcopy(cred) if cred else None)

            # ---- 原子名额检查（事务内、写锁保护） ----
            allocations = self._active_allocations(
                doc, transport_rows, date, target_dock["id"], start_s, end_s)
            quota = self._find_quota(doc, date, target_dock["id"], start_s, end_s)
            used = len(allocations)
            if quota is not None and used >= int(quota["容量"]):
                return fail_result(
                    f"「{target_dock['口名称']}」{date} {start_s}-{end_s} 名额已满"
                    f"（容量 {quota['容量']}、已占 {used}、剩余 "
                    f"{int(quota['容量']) - used}）：北1同一份名额不能在{role}与另一辆车之间发两次",
                    code="SLOT_FULL",
                    quota={"date": date, "dock": target_dock["口名称"],
                           "start": start_s, "end": end_s,
                           "capacity": int(quota["容量"]), "used": used,
                           "remaining": int(quota["容量"]) - used})
            if quota is None:
                clashes = [e for e in allocations
                           if intervals_overlap(e["start"], e["end"], start_s, end_s)]
                if clashes:
                    names = "、".join(str(e.get("角色")) for e in clashes)
                    return fail_result(
                        f"「{target_dock['口名称']}」{date} {start_s}-{end_s} 与 {names} 撞口，"
                        f"不能改派", code="DOCK_CONFLICT")

            # 停口分支：调用方要求先取消原联时，在同一事务内取消，保证不会双证入场。
            cancel_source = bool(values.get("cancel_source") or values.get("cancel_original"))
            if (cancel_source and source_permit is not None
                    and source_permit.get("状态") in ACTIVE_PERMIT_STATUSES):
                source_permit["状态"] = PERMIT_CANCELED
                source_permit["取消时间"] = now_text()
                source_permit["取消原因"] = "改派停口：原联取消，凭改派凭据重新入场"

            doc["seq"]["reassignment"] = int(doc["seq"].get("reassignment", 0)) + 1
            rid = doc["seq"]["reassignment"]
            ra_no = f"GP-{compact_date(date)}-{rid:03d}"
            operator = values.get("operator") or "调度员·林岚"
            reason = values.get("reason") or "北2撞口/暂停，调度改派"

            doc["seq"]["permit"] = int(doc["seq"].get("permit", 0)) + 1
            pid = doc["seq"]["permit"]

            reassignment = {
                "id": rid,
                "凭据号": ra_no,
                "类型": "改派凭据",
                "状态": "已办理",
                "运单id": transport.get("id"),
                "登记编号": transport.get("登记编号"),
                "角色": role,
                "承运公司": transport.get("承运公司"),
                "车辆": transport.get("车辆型号"),
                "来源联号": source_permit["联号"] if source_permit else None,
                "原场馆": src_hall,
                "原卸货口": src_label,
                "原日期": src_date,
                "原时段开始": src_start_s,
                "原时段结束": src_end_s,
                "目标场馆": target_dock["场馆"],
                "目标卸货口": target_dock["口名称"],
                "目标dock_id": target_dock["id"],
                "目标日期": date,
                "目标时段开始": start_s,
                "目标时段结束": end_s,
                "办理人": operator,
                "办理时间": now_text(),
                "原因": reason,
                "凭据permit_id": pid,
            }
            credential = {
                "id": pid,
                "联号": ra_no,
                "凭据类型": "改派凭据",
                "运单id": transport.get("id"),
                "登记编号": transport.get("登记编号"),
                "角色": role,
                "承运公司": transport.get("承运公司"),
                "车辆": transport.get("车辆型号"),
                "车牌号码": transport.get("车牌号码"),
                "日期": date,
                "场馆": target_dock["场馆"],
                "dock_id": target_dock["id"],
                "卸货口": target_dock["口名称"],
                "口编号": target_dock["口编号"],
                "原卸货口": src_label,
                "原时段开始": src_start_s,
                "原时段结束": src_end_s,
                "时段开始": start_s,
                "时段结束": end_s,
                "状态": PERMIT_SIGNED,
                "签出时间": now_text(),
                "到口请求时间": None,
                "受理时间": None,
                "受理岗": None,
                "受理操作员": None,
                "实际到口时间": None,
                "核销时间": None,
                "核销岗": None,
                "arrival_id": None,
                "来源联号": source_permit["联号"] if source_permit else None,
                "改派凭据号": ra_no,
                "备注": reason,
            }
            doc["reassignments"].append(reassignment)
            doc["permits"].append(credential)

            # 运单排期同步标记为已改派：占用视图不再把旧口旧时段算作有效占用。
            transport["占用有效"] = False
            transport["改派状态"] = f"已改派至{target_dock['口名称']} {start_s}-{end_s}（凭据 {ra_no}）"
            transport["改派凭据号"] = ra_no

            remaining = (int(quota["容量"]) - used - 1) if quota is not None else None
            self._add_event(
                doc, "办理改派", ra_no,
                f"实际为{role}办理改派：{src_hall}{src_label} {src_start_s}-{src_end_s} → "
                f"{target_dock['场馆']}{target_dock['口名称']} {date} {start_s}-{end_s}，"
                f"签发可继续办理的改派凭据 {ra_no}；目标时段剩余名额 {remaining}",
                operator)
            return ok_result(
                f"已实际为{role}办理改派：{src_label} {src_start_s}-{src_end_s} → "
                f"{target_dock['口名称']} {start_s}-{end_s}，改派凭据 {ra_no} 已可用于入口受理与到口核销"
                f"（{target_dock['口名称']}该时段剩余名额 {remaining}）",
                reassignment=deepcopy(reassignment), permit=deepcopy(credential),
                quota={"date": date, "dock": target_dock["口名称"], "start": start_s,
                       "end": end_s, "capacity": int(quota["容量"]) if quota else None,
                       "used": used + 1, "remaining": remaining})

    # ---- 场景复位（验收脚本/演示用） --------------------------------------

    def reset_scenario(self) -> dict[str, Any]:
        with store.edit_many([WORK_MODULE, TRANSPORT_MODULE]) as snapshots:
            seed_doc = deepcopy(SEED_ROWS[WORK_MODULE][0])
            snapshots[WORK_MODULE][:] = [seed_doc]
            seed_scenario = [r for r in SEED_ROWS[TRANSPORT_MODULE] if int(r["id"]) in (4, 5, 6, 7)]
            rows = snapshots[TRANSPORT_MODULE]
            kept = [r for r in rows if int(r.get("id", 0)) not in (4, 5, 6, 7)]
            rows[:] = kept + deepcopy(seed_scenario)
            rows.sort(key=lambda r: int(r.get("id", 0)))
        return ok_result("卸货口场景已复位到初始验收状态")


dock_service = DockService()
