"""展会登记领域服务：字段、状态和动作来自业务配置，数据处理骨架由基类复用。"""
from __future__ import annotations

from app.services.base import BaseModuleService


class ExpoService(BaseModuleService):
    MODULE = "expo"
    ENTITY = "展会"
    OPERATION_TERM = "提交展会"
    ACTION_HOLD = None
    LIST_FIELDS = ["展会名称", "场馆地址", "开展日期", "展期天数", "登记编号", "负责人", "生效版本", "备注说明"]
    REQUIRED_FIELDS = ["展会名称", "场馆地址", "开展日期"]
    STATUS_ORDER = ["草稿", "待确认", "已确认", "已撤回"]
    ACTION_RULES = {"提交展会": "已确认", "提交确认": "待确认", "撤回记录": "已撤回"}
    NEGATIVE_ACTIONS = ["撤回记录"]
