"""变更通知领域服务：字段、状态和动作来自业务配置，数据处理骨架由基类复用。"""
from __future__ import annotations

from app.services.base import BaseModuleService


class ChangeService(BaseModuleService):
    MODULE = "change"
    ENTITY = "变更单"
    OPERATION_TERM = "签收变更"
    ACTION_HOLD = None
    LIST_FIELDS = ["变更事项", "影响展位", "生效时间", "签收期限", "登记编号", "负责人", "生效版本", "备注说明"]
    REQUIRED_FIELDS = ["变更事项", "影响展位", "生效时间"]
    STATUS_ORDER = ["草稿", "待确认", "已确认", "已撤回"]
    ACTION_RULES = {"签收变更": "已确认", "提交确认": "待确认", "撤回记录": "已撤回"}
    NEGATIVE_ACTIONS = ["撤回记录"]

    def check_hold_final(self) -> dict:
        """变更签收 → 布展终版 action_hold：列出被未签收变更阻塞的终版版本。"""
        from app.store import store
        changes = store.rows(self.MODULE)
        pending_changes = [c for c in changes if c.get("status") == "待确认"]
        finals = store.rows("final")
        blocked = []
        for final in finals:
            version = final.get("生效版本", "")
            if any(c.get("生效版本", "") == version for c in pending_changes):
                blocked.append({"final_id": final["id"], "version": version, "status": final.get("status")})
        return {
            "ok": True,
            "pending_change_count": len(pending_changes),
            "blocked_finals": blocked,
            "blocked_count": len(blocked),
            "message": "本版还有待确认的变更单，请先签收变更。" if blocked else "所有变更已签收",
        }
