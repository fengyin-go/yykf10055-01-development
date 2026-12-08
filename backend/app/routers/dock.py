"""卸货口占用视图与卸货进场联工作流接口。

路由全部以 /api/dock 开头，并且在路由汇总中先于通用资源路由注册：
通用路由的 ``/api/{module}/{entry_id}``（entry_id 为 int）不会吞掉
``/api/dock/occupancy`` 这类两段式业务路径。
"""
from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Body, Query

from app.services.dock import dock_service

router = APIRouter(tags=["卸货口占用与卸货进场联"])


@router.get("/api/dock")
def dock_state() -> dict[str, Any]:
    """领域全量状态：卸货口、名额、进场联、到口记录、改派凭据、事件流。"""
    return dock_service.state()


@router.get("/api/dock/occupancy")
def dock_occupancy(
    date: str | None = Query(default=None, description="排班日期 YYYY-MM-DD，默认场景日"),
    hall: str | None = Query(default=None, description="场馆：北馆/南馆"),
    dock: str | None = Query(default=None, description="卸货口：北1/北2/南1/南2 或口编号"),
    start: str | None = Query(default=None, description="查询时段起点 HH:MM"),
    end: str | None = Query(default=None, description="查询时段终点 HH:MM"),
    include_inactive: bool = Query(default=False, description="是否包含已改派/已取消占用"),
) -> dict[str, Any]:
    """按馆、口、时段查询占用：返回时段块与块内运单/进场联。"""
    return dock_service.occupancy(
        date=date, hall=hall, dock=dock, start=start, end=end,
        include_inactive=include_inactive)


# 扁平别名，便于验收脚本以直观路径访问同一视图。
@router.get("/api/dock-occupancy")
def dock_occupancy_alias(
    date: str | None = Query(default=None),
    hall: str | None = Query(default=None),
    dock: str | None = Query(default=None),
    start: str | None = Query(default=None),
    end: str | None = Query(default=None),
) -> dict[str, Any]:
    return dock_service.occupancy(date=date, hall=hall, dock=dock, start=start, end=end)


@router.get("/api/transport/dock-occupancy")
def transport_dock_occupancy(
    date: str | None = Query(default=None),
    hall: str | None = Query(default=None),
    dock: str | None = Query(default=None),
    start: str | None = Query(default=None),
    end: str | None = Query(default=None),
) -> dict[str, Any]:
    """从物流排期进入的卸货口占用视图（同一份领域数据）。"""
    return dock_service.occupancy(date=date, hall=hall, dock=dock, start=start, end=end)


@router.get("/api/dock/docks")
def list_docks(hall: str | None = Query(default=None)) -> dict[str, Any]:
    return dock_service.list_docks(hall=hall)


@router.get("/api/dock/permits")
def list_permits(status: str | None = Query(default=None)) -> dict[str, Any]:
    state = dock_service.state()
    permits = state["permits"]
    if status:
        permits = [p for p in permits if p.get("状态") == status]
    return {"ok": True, "message": "卸货进场联列表", "total": len(permits), "items": permits}


@router.get("/api/dock/arrivals")
def list_arrivals(
    role: str | None = Query(default=None),
    permit: str | None = Query(default=None),
) -> dict[str, Any]:
    return dock_service.list_arrivals(role=role, permit_key=permit)


@router.get("/api/dock/reassignments")
def list_reassignments() -> dict[str, Any]:
    state = dock_service.state()
    items = state["reassignments"]
    return {"ok": True, "message": "改派凭据列表", "total": len(items), "items": items}


@router.get("/api/dock/events")
def list_events() -> dict[str, Any]:
    state = dock_service.state()
    return {"ok": True, "message": "卸货调度事件流", "total": len(state["events"]),
            "items": state["events"]}


@router.post("/api/dock/reset")
def reset_scenario() -> dict[str, Any]:
    """把 S11 场景数据恢复到初始验收状态（验收/演示用）。"""
    return dock_service.reset_scenario()


@router.post("/api/dock/docks/{key}/suspend")
def suspend_dock(key: str, payload: dict[str, Any] = Body(default_factory=dict)) -> dict[str, Any]:
    return dock_service.set_dock_status(key, "暂停", payload)


@router.post("/api/dock/docks/{key}/resume")
def resume_dock(key: str, payload: dict[str, Any] = Body(default_factory=dict)) -> dict[str, Any]:
    return dock_service.set_dock_status(key, "启用", payload)


@router.post("/api/dock/permits/sign")
def sign_permit(payload: dict[str, Any] = Body(default_factory=dict)) -> dict[str, Any]:
    """签出卸货进场联（可由运单 id / 角色 / 登记编号派生，也可显式给口和时段）。"""
    return dock_service.sign_permit(payload)


@router.post("/api/dock/permits/{key}/accept")
def accept_permit(key: str, payload: dict[str, Any] = Body(default_factory=dict)) -> dict[str, Any]:
    """北 2 入口受理车辆到口请求。"""
    return dock_service.accept_permit(key, payload)


@router.post("/api/dock/permits/{key}/verify")
def verify_permit(key: str, payload: dict[str, Any] = Body(default_factory=dict)) -> dict[str, Any]:
    """门岗在进场时序凭联到口核销：记录实际到口时间与原卸货口；重试幂等。"""
    return dock_service.verify_permit(key, payload)


@router.post("/api/dock/permits/{key}/cancel")
def cancel_permit(key: str, payload: dict[str, Any] = Body(default_factory=dict)) -> dict[str, Any]:
    """取消原联；已核销联不可取消，已取消联不可再入场。"""
    return dock_service.cancel_permit(key, payload)


@router.post("/api/dock/reassign")
def reassign(payload: dict[str, Any] = Body(default_factory=dict)) -> dict[str, Any]:
    """实际办理改派：原子占用目标时段唯一名额，签发可继续办理的改派凭据。"""
    return dock_service.reassign(payload)
