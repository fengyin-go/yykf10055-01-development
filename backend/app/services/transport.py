"""物流排期领域服务：字段、状态和动作来自业务配置，数据处理骨架由基类复用。"""
from __future__ import annotations

from app.services.base import BaseModuleService


class TransportService(BaseModuleService):
    MODULE = "transport"
    ENTITY = "物流单"
    OPERATION_TERM = "确认排期"
    ACTION_HOLD = None
    LIST_FIELDS = ["承运公司", "到达时间", "卸货区域", "车辆型号", "登记编号", "负责人", "生效版本", "备注说明"]
    REQUIRED_FIELDS = ["承运公司", "到达时间", "卸货区域"]
    STATUS_ORDER = ["草稿", "待确认", "已确认", "已撤回"]
    ACTION_RULES = {"确认排期": "已确认", "提交确认": "待确认", "撤回记录": "已撤回"}
    NEGATIVE_ACTIONS = ["撤回记录"]

    def match_unloading_zones(self, booth_id: int) -> dict:
        """物流排期 → 卸货区域匹配：查找能服务于指定展位的卸货区域。"""
        from app.store import store
        booth = store.find("booth", booth_id)
        if not booth:
            return {"ok": False, "error": f"展位 {booth_id} 不存在"}
        booth_code = booth.get("展位编号", "")
        transports = store.rows(self.MODULE)
        zones = list({t.get("卸货区域") for t in transports if t.get("卸货区域")})
        return {
            "ok": True,
            "booth_code": booth_code,
            "available_zones": zones,
            "zone_count": len(zones),
            "transports": [t for t in transports if t.get("卸货区域", "") in zones[:3]],
        }
