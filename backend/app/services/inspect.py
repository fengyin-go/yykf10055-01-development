"""验收记录领域服务：字段、状态和动作来自业务配置，数据处理骨架由基类复用。"""
from __future__ import annotations

from app.services.base import BaseModuleService


class InspectService(BaseModuleService):
    MODULE = "inspect"
    ENTITY = "验收单"
    OPERATION_TERM = "确认验收"
    ACTION_HOLD = None
    LIST_FIELDS = ["验收项目", "验收标准", "验收结果", "验收人员", "登记编号", "负责人", "生效版本", "备注说明"]
    REQUIRED_FIELDS = ["验收项目", "验收标准", "验收结果"]
    STATUS_ORDER = ["草稿", "待确认", "已确认", "已撤回"]
    ACTION_RULES = {"确认验收": "已确认", "提交确认": "待确认", "撤回记录": "已撤回"}
    NEGATIVE_ACTIONS = ["撤回记录"]
