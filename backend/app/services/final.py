"""布展终版领域服务：字段、状态和动作来自业务配置，数据处理骨架由基类复用。"""
from __future__ import annotations

from app.services.base import BaseModuleService


class FinalService(BaseModuleService):
    MODULE = "final"
    ENTITY = "布展终版"
    OPERATION_TERM = "发布终版"
    ACTION_HOLD = {'action': '发布终版', 'source': 'change', 'match_field': '生效版本', 'source_status': '待确认', 'message': '本版还有待确认的变更单，请先签收变更。'}
    LIST_FIELDS = ["采用方案", "电力版本", "导视版本", "生效日期", "登记编号", "负责人", "生效版本", "备注说明"]
    REQUIRED_FIELDS = ["采用方案", "电力版本", "导视版本"]
    STATUS_ORDER = ["草稿", "待确认", "已确认", "已撤回"]
    ACTION_RULES = {"发布终版": "已确认", "提交确认": "待确认", "撤回记录": "已撤回"}
    NEGATIVE_ACTIONS = ["撤回记录"]
