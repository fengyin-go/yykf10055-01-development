"""布展日报领域服务：字段、状态和动作来自业务配置，数据处理骨架由基类复用。"""
from __future__ import annotations

from app.services.base import BaseModuleService


class ReportService(BaseModuleService):
    MODULE = "report"
    ENTITY = "日报"
    OPERATION_TERM = "提交日报"
    ACTION_HOLD = None
    LIST_FIELDS = ["日报日期", "完成事项", "待办事项", "风险提示", "登记编号", "负责人", "生效版本", "备注说明"]
    REQUIRED_FIELDS = ["日报日期", "完成事项", "待办事项"]
    STATUS_ORDER = ["草稿", "待确认", "已确认", "已撤回"]
    ACTION_RULES = {"提交日报": "已确认", "提交确认": "待确认", "撤回记录": "已撤回"}
    NEGATIVE_ACTIONS = ["撤回记录"]

    def aggregate_daily(self, date: str = "") -> dict:
        """布展日报 → 汇总当日事项：收集所有模块在指定日期的状态。"""
        from app.store import store
        module_names = store.module_names()
        items = []
        for name in module_names:
            rows = store.rows(name)
            for r in rows:
                for field in r:
                    if "日期" in field or "时间" in field or "时刻" in field:
                        val = str(r.get(field, ""))
                        if date and date in val:
                            items.append({"module": name, "id": r["id"], "field": field, "value": val, "status": r.get("status", "")})
                            break
        return {
            "ok": True,
            "date": date or "所有日期",
            "item_count": len(items),
            "items": items[:50],
        }
