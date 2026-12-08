"""业务路由汇总：各模块共用一套资源路由，由领域服务完成分派。

注册顺序很重要：专用路由（dock / business）在前，通用资源路由在后，
否则 ``/api/{module}/{entry_id}``（entry_id 声明为 int）会抢先匹配
``/api/dock/occupancy``、``/api/business/change-hold-final`` 这类两段路径。
"""
from __future__ import annotations

from app.routers import business, dock, resource

ROUTERS = [dock, business, resource]
