"""电力配置领域服务：字段、状态和动作来自业务配置，数据处理骨架由基类复用。"""
from __future__ import annotations

from app.services.base import BaseModuleService


class ElectricService(BaseModuleService):
    MODULE = "electric"
    ENTITY = "电力配置"
    OPERATION_TERM = "确认供电"
    ACTION_HOLD = None
    LIST_FIELDS = ["配电箱编号", "额定功率", "接入展位", "负责人姓名", "登记编号", "负责人", "生效版本", "备注说明"]
    REQUIRED_FIELDS = ["配电箱编号", "额定功率", "接入展位"]
    STATUS_ORDER = ["草稿", "待确认", "已确认", "已撤回"]
    ACTION_RULES = {"确认供电": "已确认", "提交确认": "待确认", "撤回记录": "已撤回"}
    NEGATIVE_ACTIONS = ["撤回记录"]

    def booth_power_limits(self) -> dict:
        """电力配置 → 展位用电限制：汇总每个展位的配电信息。"""
        from app.store import store
        electrics = store.rows(self.MODULE)
        booth_power = {}
        for e in electrics:
            booth_id = e.get("接入展位", "未分配")
            if booth_id not in booth_power:
                booth_power[booth_id] = {"power_configs": [], "total_power": "0"}
            booth_power[booth_id]["power_configs"].append(e.get("配电箱编号"))
            booth_power[booth_id]["total_power"] = e.get("额定功率", "0")
        return {
            "ok": True,
            "total_configs": len(electrics),
            "booth_power_map": booth_power,
        }
