"""搭建团队领域服务：字段、状态和动作来自业务配置，数据处理骨架由基类复用。"""
from __future__ import annotations

from app.services.base import BaseModuleService


class ContractorService(BaseModuleService):
    MODULE = "contractor"
    ENTITY = "搭建方"
    OPERATION_TERM = "确认团队"
    ACTION_HOLD = None
    LIST_FIELDS = ["团队名称", "资质编号", "负责区域", "入场时间", "登记编号", "负责人", "生效版本", "备注说明"]
    REQUIRED_FIELDS = ["团队名称", "资质编号", "负责区域"]
    STATUS_ORDER = ["草稿", "待确认", "已确认", "已撤回"]
    ACTION_RULES = {"确认团队": "已确认", "提交确认": "待确认", "撤回记录": "已撤回"}
    NEGATIVE_ACTIONS = ["撤回记录"]

    def generate_inspections(self, team_id: int) -> dict:
        """搭建团队完成 → 生成验收项：根据团队负责区域创建对应验收单。"""
        from app.store import store
        team = store.find(self.MODULE, team_id)
        if not team:
            return {"ok": False, "error": f"搭建团队 {team_id} 不存在"}
        area = team.get("负责区域", "")
        inspects = store.rows("inspect")
        existing = [i for i in inspects if area.casefold() in (i.get("验收项目", "").casefold())]
        items = [
            f"区域{area}钢结构验收",
            f"区域{area}电气安全验收",
            f"区域{area}消防通道验收",
        ]
        return {
            "ok": True,
            "team_name": team.get("团队名称"),
            "area": area,
            "suggested_items": items,
            "existing_inspections": len(existing),
        }
