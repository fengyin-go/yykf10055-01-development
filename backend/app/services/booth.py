"""展位分配领域服务：字段、状态和动作来自业务配置，数据处理骨架由基类复用。"""
from __future__ import annotations

from app.services.base import BaseModuleService


class BoothService(BaseModuleService):
    MODULE = "booth"
    ENTITY = "展位"
    OPERATION_TERM = "确认分配"
    ACTION_HOLD = None
    LIST_FIELDS = ["展位编号", "展商名称", "展品类别", "面积需求", "登记编号", "负责人", "生效版本", "备注说明"]
    REQUIRED_FIELDS = ["展位编号", "展商名称", "展品类别"]
    STATUS_ORDER = ["草稿", "待确认", "已确认", "已撤回"]
    ACTION_RULES = {"确认分配": "已确认", "提交确认": "待确认", "撤回记录": "已撤回"}
    NEGATIVE_ACTIONS = ["撤回记录"]

    def compute_materials(self, booth_id: int) -> dict:
        """展位分配 → 物料需求计算：根据展位编号反查所需物料。"""
        from app.store import store
        booth = store.find(self.MODULE, booth_id)
        if not booth:
            return {"ok": False, "error": f"展位 {booth_id} 不存在"}
        materials = store.rows("material")
        booth_code = booth.get("展位编号", "")
        related = [m for m in materials if m.get("所属展位", "").casefold() == booth_code.casefold()]
        return {
            "ok": True,
            "booth_id": booth_id,
            "booth_code": booth_code,
            "area": booth.get("面积需求"),
            "material_count": len(related),
            "materials": related,
            "quantity_total": sum(int(m.get("所需数量", 0)) for m in related),
        }

    def check_power_limits(self, booth_id: int) -> dict:
        """展位 → 电力配置查询：获取该展位的供电限制。"""
        from app.store import store
        booth = store.find(self.MODULE, booth_id)
        if not booth:
            return {"ok": False, "error": f"展位 {booth_id} 不存在"}
        booth_code = booth.get("展位编号", "")
        electrics = store.rows("electric")
        related = [e for e in electrics if e.get("接入展位", "").casefold() == booth_code.casefold()]
        return {
            "ok": True,
            "booth_code": booth_code,
            "power_configs": related,
            "total_power_configs": len(related),
        }
