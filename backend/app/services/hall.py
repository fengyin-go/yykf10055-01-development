"""展厅划分领域服务：字段、状态和动作来自业务配置，数据处理骨架由基类复用。"""
from __future__ import annotations

from app.services.base import BaseModuleService


class HallService(BaseModuleService):
    MODULE = "hall"
    ENTITY = "展厅"
    OPERATION_TERM = "确认展厅"
    ACTION_HOLD = None
    LIST_FIELDS = ["展厅编号", "面积平米", "展位数量", "区域类型", "登记编号", "负责人", "生效版本", "备注说明"]
    REQUIRED_FIELDS = ["展厅编号", "面积平米", "展位数量"]
    STATUS_ORDER = ["草稿", "待确认", "已确认", "已撤回"]
    ACTION_RULES = {"确认展厅": "已确认", "提交确认": "待确认", "撤回记录": "已撤回"}
    NEGATIVE_ACTIONS = ["撤回记录"]
