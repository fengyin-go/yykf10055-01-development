"""导视系统领域服务：字段、状态和动作来自业务配置，数据处理骨架由基类复用。"""
from __future__ import annotations

from app.services.base import BaseModuleService


class SignageService(BaseModuleService):
    MODULE = "signage"
    ENTITY = "导视牌"
    OPERATION_TERM = "确认导视"
    ACTION_HOLD = None
    LIST_FIELDS = ["牌体编号", "指向区域", "安装位置", "制作状态", "登记编号", "负责人", "生效版本", "备注说明"]
    REQUIRED_FIELDS = ["牌体编号", "指向区域", "安装位置"]
    STATUS_ORDER = ["草稿", "待确认", "已确认", "已撤回"]
    ACTION_RULES = {"确认导视": "已确认", "提交确认": "待确认", "撤回记录": "已撤回"}
    NEGATIVE_ACTIONS = ["撤回记录"]
