# 展会布展调度台

展会策划师编排展厅布局，协调展商入驻、物料进场和撤展时序，各环节签收后按统一布展计划执行。

界面使用 Vue 3 + Vite + TypeScript，服务使用 FastAPI（Python）。
两边各自独立启动，前端 dev server 已关掉自动打开页面，启动后按终端打印的地址手工打开。

## 目录结构

```text
.
├── frontend/                 Vue 3 + Vite + TypeScript 前端
│   ├── src/views/WorkbenchView.vue|tsx  全部模块共享工作台
│   ├── src/data/modules.ts              18个业务模块配置
│   ├── src/api/              统一请求封装
│   └── vite.config.ts        dev server 配置（open: false）
├── backend/                  FastAPI（Python） 后端
│   ├── app/routers/resource.py  通用查询/导出/登记/动作接口
│   ├── app/services/<key>.py    每个模块独立领域逻辑
│   ├── app/services/base.py     共享服务骨架
│   └── app/store.py          内存数据仓库与示例数据
├── .gitignore
└── docker-compose.yml
```

## 启动

### 后端

```bash
cd backend
python3 -m venv .venv && .venv/bin/pip install -r requirements.txt
./run.sh
```

健康检查：`curl http://127.0.0.1:8000/api/health`

### 前端

```bash
cd frontend
npm ci
npm run dev
```

前端默认监听 `http://127.0.0.1:5173/`，dev server 不会自动打开浏览器，
需要自己访问。`/api` 由 vite 代理到后端 `http://127.0.0.1:8000`。

## 业务模块

| 模块 | 目录 | 业务对象 | 主要字段 |
| --- | --- | --- | --- |
| 展会登记 | `expo` | 展会 | 展会名称、场馆地址、开展日期 |
| 展厅划分 | `hall` | 展厅 | 展厅编号、面积平米、展位数量 |
| 展位分配 | `booth` | 展位 | 展位编号、展商名称、展品类别 |
| 物料清单 | `material` | 物料 | 物料名称、规格型号、所需数量 |
| 物流排期 | `transport` | 物流单 | 承运公司、到达时间、卸货区域 |
| 搭建团队 | `contractor` | 搭建方 | 团队名称、资质编号、负责区域 |
| 电力配置 | `electric` | 电力配置 | 配电箱编号、额定功率、接入展位 |
| 网络布线 | `network` | 网络节点 | 节点编号、带宽兆、覆盖展位 |
| 导视系统 | `signage` | 导视牌 | 牌体编号、指向区域、安装位置 |
| 安保排班 | `security` | 安保班次 | 班次时间、巡逻区域、安保人数 |
| 保洁安排 | `clean` | 保洁任务 | 执行时段、责任区域、清洁标准 |
| 进场时序 | `movein` | 进场计划 | 进场日期、展位编号、进场时段 |
| 撤展安排 | `moveout` | 撤展计划 | 撤展日期、展位编号、撤展时段 |
| 签到手环 | `checkin` | 签到记录 | 人员姓名、所属单位、签到时间 |
| 变更通知 | `change` | 变更单 | 变更事项、影响展位、生效时间 |
| 进度看板 | `progress` | 进度节点 | 节点名称、计划完成、实际状态 |
| 验收记录 | `inspect` | 验收单 | 验收项目、验收标准、验收结果 |
| 策展交接 | `handover` | 交接单 | 交出人员、接班策划、遗留事项 |
| 布展终版 | `final` | 布展终版 | 采用方案、电力版本、导视版本 |
| 布展日报 | `report` | 日报 | 日报日期、完成事项、待办事项 |

## 卸货口占用视图与卸货进场联（S11）

物流排期新增按「场馆 + 卸货口 + 时段」核对占用的专用视图，前端入口为左侧导航「卸货口占用」
（路由 `/dock-occupancy`），物流排期页右上角也有「卸货口占用视图」按钮。视图默认展示
固定验收场景日 `2026-12-08`：北馆北2（`北2`）`08:20–08:40` 被甲车运单
`TRAN-20261208-JIA` 预约，乙车 `TRAN-20261208-YI` 同口同时段撞口，其卸货进场联
`XHL-20261208-B2-YI` 已获北2入口受理、尚未到口核销；北馆北1 该时段名额容量 2、
丙车已占 1（仅剩 1 个名额）；南馆南2 同时段有丁车预约，与北馆北2 同编号但馆别不同，
占用严格按 `(场馆, 口编号)` 隔离，互不串占。

后端领域逻辑集中在 `backend/app/services/dock.py`，路由在 `backend/app/routers/dock.py`
（先于通用资源路由注册，避免 `/api/dock/occupancy` 被 `/{module}/{entry_id}` 吞掉），
状态存于 `dock_work` 模块的聚合文档（卸货口、时段名额、进场联、实际到口记录、改派凭据、事件流），
改派同时在一个 `BEGIN IMMEDIATE` 多模块事务内更新聚合文档与 `transport` 运单改派标记。

主要接口（均返回 `{ ok, message, ... }`，业务拒绝为 HTTP 200 + `ok:false`）：

| 接口 | 说明 |
| --- | --- |
| `GET /api/dock/occupancy?hall=&dock=&start=&end=&date=` | 按馆/口/时段查占用块与运单、进场联；别名 `/api/dock-occupancy`、`/api/transport/dock-occupancy` |
| `GET /api/dock` | 卸货口、名额、联、到口记录、改派凭据、事件流全量状态 |
| `POST /api/dock/permits/sign` | 签出卸货进场联（可按 `transport_id`/`role`/登记编号 派生）；暂停口拒签 |
| `POST /api/dock/permits/{联号或id}/accept` | 入口受理到口请求（幂等） |
| `POST /api/dock/permits/{联号或id}/verify` | 门岗到口核销，记录实际到口时间与原卸货口；已核销重试幂等、只保留一条到口记录；已取消联拒绝入场 |
| `POST /api/dock/permits/{联号或id}/cancel` | 取消原联；已核销联不可取消 |
| `POST /api/dock/docks/{北2或id}/suspend` / `resume` | 暂停/恢复卸货口；暂停口不再接收新联，但已受理原联仍可核销 |
| `POST /api/dock/reassign` | 实际办理改派并签发 `GP-` 改派凭据；事务内原子校验时段名额，同一份名额不会发给两车两次；支持 `cancel_source` 同事务取消原联 |
| `GET /api/dock/arrivals` / `/reassignments` / `/events` | 到口记录、改派台账、事件流 |
| `POST /api/dock/reset` | 复位 S11 验收场景（验收/演示用） |

关键不变量：暂停只拦新联、不拦已受理联的核销；北1 最后一个名额由改派事务串行发放，
并发抢名额恰好一笔成功；乙车无论走「原联核销」还是「取消原联 + 改派凭据重新入场」，
都只产生一条实际到口记录，且记录始终保留 `原卸货口=北2`；已取消联的重试核销一律拒绝。

## 约定

- 全部模块共享`frontend/src/views/WorkbenchView.vue|tsx`和一套资源路由。
- 各模块的校验和状态流转位于对应的服务文件中。
- 列表接口统一返回 `{ items, total, page, size }`，动作接口统一返回 `{ ok, message }`。
- 状态流转只允许在 `app/services` 里改，路由层不做业务判断。
