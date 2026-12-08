/** 卸货口占用视图 / 卸货进场联工作流 API 封装。 */
import { request } from './client'

export interface DockInfo {
  id: number
  场馆: string
  口编号: string
  口名称: string
  状态: string
  说明?: string
}

export interface DockQuota {
  id: number
  日期: string
  dock_id: number
  场馆: string
  卸货口: string
  时段开始: string
  时段结束: string
  容量: number
  备注?: string
}

export interface DockPermit {
  id: number
  联号: string
  凭据类型: string
  运单id?: number | null
  登记编号?: string
  角色?: string
  承运公司?: string
  车辆?: string
  车牌号码?: string
  日期?: string
  场馆?: string
  dock_id?: number
  卸货口?: string
  口编号?: string
  原卸货口?: string
  时段开始?: string
  时段结束?: string
  状态: string
  签出时间?: string | null
  到口请求时间?: string | null
  受理时间?: string | null
  受理岗?: string | null
  受理操作员?: string | null
  实际到口时间?: string | null
  核销时间?: string | null
  核销岗?: string | null
  arrival_id?: number | null
  来源联号?: string | null
  改派凭据号?: string
  取消时间?: string | null
  取消原因?: string
  备注?: string
  [key: string]: unknown
}

export interface DockArrival {
  id: number
  联号: string
  permit_id?: number
  凭据类型?: string
  运单id?: number | null
  登记编号?: string
  角色?: string
  承运公司?: string
  车辆?: string
  日期?: string
  场馆?: string
  实际卸货口?: string
  原卸货口?: string
  时段开始?: string
  时段结束?: string
  实际到口时间?: string
  核销时间?: string
  核销岗?: string
  操作员?: string
  来源?: string
  [key: string]: unknown
}

export interface DockReassignment {
  id: number
  凭据号: string
  类型: string
  状态: string
  运单id?: number
  登记编号?: string
  角色?: string
  来源联号?: string | null
  原场馆?: string
  原卸货口?: string
  原时段开始?: string
  原时段结束?: string
  目标场馆?: string
  目标卸货口?: string
  目标dock_id?: number
  目标日期?: string
  目标时段开始?: string
  目标时段结束?: string
  办理人?: string
  办理时间?: string
  原因?: string
  凭据permit_id?: number
}

export interface DockEvent {
  id: number
  时间: string
  类型: string
  对象: string
  操作员?: string
  岗口?: string | null
  明细: string
}

export interface OccOccupant {
  kind: 'schedule' | 'permit'
  source: string
  transport_id?: number | null
  permit_id?: number | null
  permit_no?: string | null
  凭据类型?: string | null
  登记编号?: string
  角色?: string
  承运公司?: string
  车辆?: string
  date?: string
  hall?: string
  dock?: string
  dock_id?: number | null
  dock_code?: string
  start?: string
  end?: string
  status?: string
  active: boolean
  原卸货口?: string | null
}

export interface OccBlock {
  date: string
  hall: string
  dock: string
  dock_id: number
  dock_status: string
  start: string
  end: string
  capacity: number | null
  used: number
  remaining: number | null
  conflict: boolean
  business_count: number
  occupants: OccOccupant[]
}

export interface OccupancyResult {
  ok: boolean
  message?: string
  date: string
  total: number
  items: OccOccupant[]
  blocks: OccBlock[]
  query?: Record<string, unknown>
}

export interface DockState {
  ok: boolean
  message?: string
  scenario_date: string
  docks: DockInfo[]
  quotas: DockQuota[]
  permits: DockPermit[]
  arrivals: DockArrival[]
  reassignments: DockReassignment[]
  events: DockEvent[]
}

export interface DockActionResult {
  ok: boolean
  message: string
  code?: string
  idempotent?: boolean
  dock?: DockInfo
  permit?: DockPermit
  arrival?: DockArrival
  reassignment?: DockReassignment
  quota?: {
    date?: string
    dock?: string
    start?: string
    end?: string
    capacity?: number | null
    used?: number
    remaining?: number | null
  }
}

export interface OccupancyQuery {
  date?: string
  hall?: string
  dock?: string
  start?: string
  end?: string
}

async function dockRequest<T>(path: string, init?: RequestInit): Promise<T> {
  const response = await request(path, init)
  let payload: unknown = null
  try {
    payload = await response.json()
  } catch {
    throw new Error(`接口返回 ${response.status}，响应无法解析`)
  }
  if (!response.ok) {
    const message = (payload as { message?: string })?.message || `接口返回 ${response.status}`
    throw new Error(message)
  }
  return payload as T
}

function post(path: string, body: Record<string, unknown> = {}): Promise<DockActionResult> {
  return dockRequest<DockActionResult>(path, {
    method: 'POST',
    body: JSON.stringify(body),
  })
}

export function fetchDockOccupancy(query: OccupancyQuery): Promise<OccupancyResult> {
  const params = new URLSearchParams()
  for (const [key, value] of Object.entries(query)) {
    if (value !== undefined && value !== null && `${value}` !== '') {
      params.set(key, `${value}`)
    }
  }
  return dockRequest<OccupancyResult>(`/api/dock/occupancy?${params.toString()}`)
}

export function fetchDockState(): Promise<DockState> {
  return dockRequest<DockState>('/api/dock')
}

export function signDockPermit(body: Record<string, unknown>): Promise<DockActionResult> {
  return post('/api/dock/permits/sign', body)
}

export function acceptDockPermit(key: string | number, body: Record<string, unknown> = {}): Promise<DockActionResult> {
  return post(`/api/dock/permits/${encodeURIComponent(String(key))}/accept`, body)
}

export function verifyDockPermit(key: string | number, body: Record<string, unknown> = {}): Promise<DockActionResult> {
  return post(`/api/dock/permits/${encodeURIComponent(String(key))}/verify`, body)
}

export function cancelDockPermit(key: string | number, body: Record<string, unknown> = {}): Promise<DockActionResult> {
  return post(`/api/dock/permits/${encodeURIComponent(String(key))}/cancel`, body)
}

export function suspendDock(key: string | number, body: Record<string, unknown> = {}): Promise<DockActionResult> {
  return post(`/api/dock/docks/${encodeURIComponent(String(key))}/suspend`, body)
}

export function resumeDock(key: string | number, body: Record<string, unknown> = {}): Promise<DockActionResult> {
  return post(`/api/dock/docks/${encodeURIComponent(String(key))}/resume`, body)
}

export function reassignDock(body: Record<string, unknown>): Promise<DockActionResult> {
  return post('/api/dock/reassign', body)
}

export function resetDockScenario(): Promise<DockActionResult> {
  return post('/api/dock/reset')
}
