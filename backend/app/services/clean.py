"""保洁安排领域服务：字段、状态和动作来自业务配置，数据处理骨架由基类复用。"""
from __future__ import annotations

from app.services.base import BaseModuleService


class CleanService(BaseModuleService):
    MODULE = "clean"
    ENTITY = "保洁任务"
    OPERATION_TERM = "确认保洁"
    ACTION_HOLD = None
    LIST_FIELDS = ["执行时段", "责任区域", "清洁标准", "保洁人数", "登记编号", "负责人", "生效版本", "备注说明"]
    REQUIRED_FIELDS = ["执行时段", "责任区域", "清洁标准"]
    STATUS_ORDER = ["草稿", "待确认", "已确认", "已撤回"]
    ACTION_RULES = {"确认保洁": "已确认", "提交确认": "待确认", "撤回记录": "已撤回"}
    NEGATIVE_ACTIONS = ["撤回记录"]
