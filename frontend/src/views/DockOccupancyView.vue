<template>
  <section class="page dock-page" data-testid="dock-page">
    <header class="page-head">
      <div>
        <h2>卸货口占用视图</h2>
        <p class="page-desc">
          按场馆与时段核对每个卸货口的进车安排：从物流排期可查北2 08:20–08:40 的预约运单，
          北馆预约不占用南馆同名卸货口；调度员签出卸货进场联、暂停撞口卸货口、办理改派，
          门岗凭联在进场时序核销车辆并记录实际到口时间与原卸货口。
        </p>
      </div>
      <div class="page-actions">
        <button class="btn" data-testid="back-transport" type="button" @click="goTransport">
          返回物流排期
        </button>
        <button class="btn ghost" data-testid="reset-scenario" type="button" :disabled="busy" @click="resetScenario">
          复位验收场景
        </button>
      </div>
    </header>

    <div class="stat-row">
      <article v-for="item in stats" :key="item.label" class="stat-card">
        <span class="stat-label">{{ item.label }}</span>
        <strong class="stat-value">{{ item.value }}</strong>
      </article>
    </div>

    <form class="filter-bar dock-filter" @submit.prevent="runQuery">
      <label class="filter-item">
        <span>排班日期</span>
        <input v-model="query.date" type="date" data-testid="dock-filter-date" />
      </label>
      <label class="filter-item">
        <span>场馆</span>
        <select v-model="query.hall" data-testid="dock-filter-hall">
          <option value="">全部场馆</option>
          <option value="北馆">北馆</option>
          <option value="南馆">南馆</option>
        </select>
      </label>
      <label class="filter-item">
        <span>卸货口</span>
        <select v-model="query.dock" data-testid="dock-filter-dock">
          <option value="">全部卸货口</option>
          <option v-for="dock in dockOptions" :key="dock.id" :value="dock.口名称">
            {{ dock.口名称 }}（{{ dock.状态 }}）
          </option>
        </select>
      </label>
      <label class="filter-item">
        <span>开始时间</span>
        <input v-model="query.start" type="time" data-testid="dock-filter-start" />
      </label>
      <label class="filter-item">
        <span>结束时间</span>
        <input v-model="query.end" type="time" data-testid="dock-filter-end" />
      </label>
      <button class="btn primary" data-testid="dock-occ-query" type="submit">查询占用</button>
      <button class="btn ghost" data-testid="dock-reset-filter" type="button" @click="resetQuery">重置条件</button>
    </form>

    <p v-if="notice" class="dock-notice" :class="notice.type" data-testid="dock-message" role="status">
      {{ notice.text }}
    </p>
    <p v-else-if="loading" class="dock-hint" role="status">正在读取卸货口占用…</p>

    <section class="dock-section">
      <h3>时段占用（按馆 / 口 / 时段）</h3>
      <div class="table-scroll">
        <table class="data-table" data-testid="occ-table">
          <thead>
            <tr>
              <th>场馆</th>
              <th>卸货口</th>
              <th>时段</th>
              <th>口状态 / 冲突</th>
              <th>名额（已用 / 容量）</th>
              <th>占用运单 / 进场联</th>
              <th>调度操作</th>
            </tr>
          </thead>
          <tbody>
            <tr
              v-for="block in occupancy.blocks"
              :key="`${block.dock_id}-${block.start}-${block.end}`"
              :data-testid="`occ-block-${block.dock_id}-${block.start.replace(':', '')}`"
              :data-dock="block.dock"
            >
              <td>{{ block.hall }}</td>
              <td><strong>{{ block.dock }}</strong></td>
              <td class="nowrap">{{ block.start }}–{{ block.end }}</td>
              <td>
                <span class="badge" :class="block.dock_status === '暂停' ? 'badge-off' : 'badge-on'">
                  {{ block.dock_status }}
                </span>
                <span v-if="block.conflict" class="badge badge-conflict" data-testid="occ-conflict">撞口</span>
              </td>
              <td class="nowrap">
                {{ block.used }} / {{ block.capacity ?? '—' }}
                <span v-if="block.remaining !== null" class="muted">（余 {{ block.remaining }}）</span>
              </td>
              <td>
                <div
                  v-for="occ in block.occupants"
                  :key="`${occ.kind}-${occ.permit_id ?? occ.transport_id}-${occ.登记编号 ?? occ.permit_no}`"
                  class="occ-chip"
                  :data-testid="`occ-occupant-${occ.transport_id ?? occ.permit_id}`"
                >
                  <span class="chip-role">{{ occ.角色 }}</span>
                  <span class="chip-no">{{ occ.登记编号 || occ.permit_no }}</span>
                  <span class="chip-meta">
                    {{ occ.source }} · {{ occ.status }}
                    <template v-if="occ.原卸货口 && occ.原卸货口 !== block.dock"> · 原口{{ occ.原卸货口 }}</template>
                  </span>
                </div>
              </td>
              <td class="row-actions">
                <button
                  v-if="block.dock_status !== '暂停'"
                  class="link danger"
                  :data-testid="`suspend-dock-${block.dock_id}`"
                  type="button"
                  @click="suspendBlock(block)"
                >
                  暂停{{ block.dock }}
                </button>
                <button
                  v-else
                  class="link"
                  :data-testid="`resume-dock-${block.dock_id}`"
                  type="button"
                  @click="resumeBlock(block)"
                >
                  恢复{{ block.dock }}
                </button>
              </td>
            </tr>
            <tr v-if="!occupancy.blocks.length">
              <td colspan="7" class="empty-state">当前条件下没有时段占用记录，可调整场馆 / 卸货口 / 时段后重新查询。</td>
            </tr>
          </tbody>
        </table>
      </div>
    </section>

    <div class="dock-ops-grid">
      <section class="dock-card">
        <h3>签出卸货进场联</h3>
        <label class="create-field">
          <span>选择物流运单</span>
          <select v-model="signTransportId" data-testid="sign-transport-select">
            <option value="">— 不关联运单（手工填写口 / 时段）—</option>
            <option v-for="row in transports" :key="String(row.id)" :value="String(row.id)">
              {{ transportLabel(row) }}
            </option>
          </select>
        </label>
        <label class="create-field">
          <span>卸货口（留空则按运单排期）</span>
          <select v-model="signDock" data-testid="sign-dock-select">
            <option value="">按运单排期</option>
            <option v-for="dock in state.docks" :key="dock.id" :value="dock.口名称">
              {{ dock.场馆 }} · {{ dock.口名称 }}（{{ dock.状态 }}）
            </option>
          </select>
        </label>
        <div class="field-row">
          <label class="create-field">
            <span>日期</span>
            <input v-model="signDate" type="date" data-testid="sign-date" />
          </label>
          <label class="create-field">
            <span>开始</span>
            <input v-model="signStart" type="time" data-testid="sign-start" />
          </label>
          <label class="create-field">
            <span>结束</span>
            <input v-model="signEnd" type="time" data-testid="sign-end" />
          </label>
        </div>
        <button class="btn primary" data-testid="sign-permit" type="button" :disabled="busy" @click="submitSign">
          签出卸货进场联
        </button>
      </section>

      <section class="dock-card">
        <h3>调度改派（实际办理，名额不重复发放）</h3>
        <label class="create-field">
          <span>改派对象（运单 / 已签联）</span>
          <select v-model="reassignSource" data-testid="reassign-source">
            <option value="">— 请选择甲车 / 乙车或原联 —</option>
            <option v-for="opt in reassignOptions" :key="opt.value" :value="opt.value">{{ opt.label }}</option>
          </select>
        </label>
        <div class="field-row">
          <label class="create-field">
            <span>目标卸货口</span>
            <select v-model="reassignTargetDock" data-testid="reassign-target-dock">
              <option v-for="dock in state.docks" :key="dock.id" :value="dock.口名称">
                {{ dock.场馆 }} · {{ dock.口名称 }}（{{ dock.状态 }}）
              </option>
            </select>
          </label>
          <label class="create-field">
            <span>目标日期</span>
            <input v-model="reassignDate" type="date" data-testid="reassign-date" />
          </label>
        </div>
        <div class="field-row">
          <label class="create-field">
            <span>目标开始</span>
            <input v-model="reassignStart" type="time" data-testid="reassign-start" />
          </label>
          <label class="create-field">
            <span>目标结束</span>
            <input v-model="reassignEnd" type="time" data-testid="reassign-end" />
          </label>
        </div>
        <label class="create-field inline-check">
          <input v-model="cancelSource" type="checkbox" data-testid="reassign-cancel-source" />
          <span>原联需要取消才能停口时，同事务取消来源原联（乙凭改派凭据重新入场）</span>
        </label>
        <label class="create-field">
          <span>改派原因</span>
          <input v-model="reassignReason" data-testid="reassign-reason" placeholder="撞口 / 停口处置" />
        </label>
        <button class="btn primary" data-testid="reassign-submit" type="button" :disabled="busy" @click="submitReassign">
          办理改派并签发凭据
        </button>
      </section>
    </div>

    <section class="dock-section">
      <div class="section-head">
        <h3>卸货进场联与门岗核销（进场时序）</h3>
        <label class="verify-time-label">
          实际到口时间
          <input v-model="verifyTime" type="time" data-testid="verify-time" title="留空取服务器当前时间" />
        </label>
      </div>
      <div class="table-scroll">
        <table class="data-table" data-testid="permit-table">
          <thead>
            <tr>
              <th>联号 / 凭据号</th>
              <th>类型</th>
              <th>车辆对象</th>
              <th>原卸货口 → 核销口</th>
              <th>时段</th>
              <th>状态</th>
              <th>实际到口</th>
              <th>门岗操作</th>
            </tr>
          </thead>
          <tbody>
            <tr
              v-for="permit in state.permits"
              :key="permit.id"
              :data-testid="`permit-row-${permit.id}`"
              :data-status="permit.状态"
            >
              <td class="mono">{{ permit.联号 }}</td>
              <td>
                <span class="badge" :class="permit.凭据类型 === '改派凭据' ? 'badge-reassign' : 'badge-permit'">
                  {{ permit.凭据类型 }}
                </span>
              </td>
              <td>
                {{ permit.角色 }}
                <br />
                <span class="muted">{{ permit.登记编号 }} · {{ permit.车辆 }}</span>
              </td>
              <td class="nowrap">{{ permit.原卸货口 ?? permit.卸货口 }} → {{ permit.卸货口 }}</td>
              <td class="nowrap">{{ permit.日期 }} {{ permit.时段开始 }}–{{ permit.时段结束 }}</td>
              <td><span class="badge" :class="permitBadgeClass(permit.状态)">{{ permit.状态 }}</span></td>
              <td class="nowrap">{{ permit.实际到口时间 || '—' }}</td>
              <td class="row-actions">
                <button class="link" :data-testid="`accept-permit-${permit.id}`" type="button" @click="acceptPermit(permit)">
                  入口受理
                </button>
                <button class="link" :data-testid="`verify-permit-${permit.id}`" type="button" @click="verifyPermit(permit)">
                  到口核销
                </button>
                <button
                  v-if="permit.状态 === '已签出' || permit.状态 === '入口已受理'"
                  class="link danger"
                  :data-testid="`cancel-permit-${permit.id}`"
                  type="button"
                  @click="cancelPermit(permit)"
                >
                  取消原联
                </button>
              </td>
            </tr>
            <tr v-if="!state.permits.length">
              <td colspan="8" class="empty-state">暂无卸货进场联，可在上方为物流运单签出。</td>
            </tr>
          </tbody>
        </table>
      </div>
    </section>

    <section class="dock-section">
      <h3>实际到口记录（一张联仅一条，丢包重试不重复）</h3>
      <div class="table-scroll">
        <table class="data-table" data-testid="arrival-table">
          <thead>
            <tr>
              <th>记录号</th>
              <th>联号</th>
              <th>车辆</th>
              <th>运单编号</th>
              <th>原卸货口</th>
              <th>实际卸货口</th>
              <th>实际到口时间</th>
              <th>核销时间 / 岗口</th>
            </tr>
          </thead>
          <tbody>
            <tr v-for="arrival in state.arrivals" :key="arrival.id" :data-testid="`arrival-row-${arrival.id}`">
              <td>#{{ arrival.id }}</td>
              <td class="mono">{{ arrival.联号 }}</td>
              <td>{{ arrival.角色 }}（{{ arrival.车辆 }}）</td>
              <td>{{ arrival.登记编号 }}</td>
              <td><strong>{{ arrival.原卸货口 }}</strong></td>
              <td>{{ arrival.实际卸货口 }}</td>
              <td class="nowrap">{{ arrival.实际到口时间 }}</td>
              <td class="nowrap">
                {{ arrival.核销时间 }}
                <br />
                <span class="muted">{{ arrival.核销岗 }} · {{ arrival.操作员 }}</span>
              </td>
            </tr>
            <tr v-if="!state.arrivals.length">
              <td colspan="8" class="empty-state">尚无到口核销记录。</td>
            </tr>
          </tbody>
        </table>
      </div>
    </section>

    <section class="dock-section">
      <h3>改派凭据台账</h3>
      <div class="table-scroll">
        <table class="data-table" data-testid="reassign-table">
          <thead>
            <tr>
              <th>凭据号</th>
              <th>车辆</th>
              <th>原安排</th>
              <th>改派目标</th>
              <th>状态</th>
              <th>办理人 / 时间</th>
              <th>原因</th>
            </tr>
          </thead>
          <tbody>
            <tr v-for="item in state.reassignments" :key="item.id" :data-testid="`reassign-row-${item.id}`">
              <td class="mono">{{ item.凭据号 }}</td>
              <td>{{ item.角色 }}（{{ item.登记编号 }}）</td>
              <td class="nowrap">
                {{ item.原场馆 }}{{ item.原卸货口 }} {{ item.原时段开始 }}–{{ item.原时段结束 }}
              </td>
              <td class="nowrap">
                {{ item.目标场馆 }}{{ item.目标卸货口 }} {{ item.目标日期 }}
                {{ item.目标时段开始 }}–{{ item.目标时段结束 }}
              </td>
              <td><span class="badge badge-on">{{ item.状态 }}</span></td>
              <td class="nowrap">{{ item.办理人 }}<br /><span class="muted">{{ item.办理时间 }}</span></td>
              <td>{{ item.原因 }}</td>
            </tr>
            <tr v-if="!state.reassignments.length">
              <td colspan="7" class="empty-state">暂无改派凭据。</td>
            </tr>
          </tbody>
        </table>
      </div>
    </section>

    <section class="dock-section">
      <h3>调度事件流</h3>
      <ul class="event-list" data-testid="dock-events">
        <li v-for="event in state.events" :key="event.id" :data-testid="`event-${event.id}`">
          <span class="event-time">{{ event.时间 }}</span>
          <span class="badge badge-event">{{ event.类型 }}</span>
          <span class="event-target">{{ event.对象 }}</span>
          <span class="event-detail">{{ event.明细 }}</span>
        </li>
        <li v-if="!state.events.length" class="empty-state">暂无事件。</li>
      </ul>
    </section>
  </section>
</template>

<script setup lang="ts">
import { computed, onMounted, ref } from 'vue'
import { useRouter } from 'vue-router'

import { listEntries } from '@/api/backend-service'
import {
  acceptDockPermit,
  cancelDockPermit,
  fetchDockOccupancy,
  fetchDockState,
  reassignDock,
  resetDockScenario,
  resumeDock,
  signDockPermit,
  suspendDock,
  verifyDockPermit,
  type DockActionResult,
  type DockPermit,
  type DockState,
  type OccupancyResult,
  type OccBlock,
} from '@/api/dock-service'
import type { EntryRow } from '@/data/types'

const SCENARIO_DATE = '2026-12-08'

const router = useRouter()
const loading = ref(false)
const busy = ref(false)
const notice = ref<{ type: 'ok' | 'err'; text: string } | null>(null)

const query = ref({
  date: SCENARIO_DATE,
  hall: '北馆',
  dock: '北2',
  start: '08:20',
  end: '08:40',
})

const occupancy = ref<OccupancyResult>({
  ok: true,
  date: SCENARIO_DATE,
  total: 0,
  items: [],
  blocks: [],
})
const dockState = ref<DockState>({
  ok: true,
  scenario_date: SCENARIO_DATE,
  docks: [],
  quotas: [],
  permits: [],
  arrivals: [],
  reassignments: [],
  events: [],
})
// 模板里沿用 state 命名。
const state = dockState

const transports = ref<EntryRow[]>([])
const verifyTime = ref('')

const signTransportId = ref('')
const signDock = ref('')
const signDate = ref(SCENARIO_DATE)
const signStart = ref('08:20')
const signEnd = ref('08:40')

const reassignSource = ref('')
const reassignTargetDock = ref('北1')
const reassignDate = ref(SCENARIO_DATE)
const reassignStart = ref('08:20')
const reassignEnd = ref('08:40')
const reassignReason = ref('北2撞口/暂停，调度实际改派北1')
const cancelSource = ref(false)

const dockOptions = computed(() =>
  dockState.value.docks.filter((dock) => !query.value.hall || dock.场馆 === query.value.hall),
)

const reassignOptions = computed(() => {
  const options: { value: string; label: string }[] = []
  for (const row of transports.value) {
    options.push({
      value: `t:${String(row.id)}`,
      label: `运单 ${String(row['业务角色'] || '')} ${String(row['登记编号'] || '')}（${String(row['卸货区域'] || '')} ${String(row['时段开始'] || '')}）`,
    })
  }
  for (const permit of dockState.value.permits) {
    options.push({
      value: `p:${permit.id}`,
      label: `联 ${permit.联号}（${permit.角色 || ''} · ${permit.状态}）`,
    })
  }
  return options
})

const stats = computed(() => [
  { label: '卸货口总数', value: dockState.value.docks.length },
  { label: '暂停卸货口', value: dockState.value.docks.filter((dock) => dock.状态 === '暂停').length },
  { label: '当前时段块', value: occupancy.value.blocks.length },
  { label: '实际到口记录', value: dockState.value.arrivals.length },
])

function errorMessage(error: unknown): string {
  return error instanceof Error ? error.message : '操作失败'
}

function transportLabel(row: EntryRow): string {
  const role = String(row['业务角色'] || '')
  const no = String(row['登记编号'] || row.id)
  const area = String(row['卸货区域'] || '')
  const slot = [row['时段开始'], row['时段结束']].filter((value) => Boolean(value)).join('–')
  return `${role ? `${role} ` : ''}${no}（${area}${slot ? ` ${slot}` : ''}）`
}

function permitBadgeClass(status: string): string {
  if (status === '到口已核销') return 'badge-done'
  if (status === '入口已受理') return 'badge-accepted'
  if (status === '已取消') return 'badge-cancel'
  return 'badge-signed'
}

function goTransport(): void {
  void router.push('/transport')
}

async function refreshOccupancy(): Promise<void> {
  loading.value = true
  try {
    occupancy.value = await fetchDockOccupancy({ ...query.value })
  } catch (error) {
    notice.value = { type: 'err', text: errorMessage(error) }
  } finally {
    loading.value = false
  }
}

async function refreshState(): Promise<void> {
  try {
    dockState.value = await fetchDockState()
  } catch (error) {
    notice.value = { type: 'err', text: errorMessage(error) }
  }
}

async function refreshAll(): Promise<void> {
  await Promise.all([refreshOccupancy(), refreshState()])
}

async function runQuery(): Promise<void> {
  notice.value = null
  await refreshOccupancy()
}

function resetQuery(): void {
  query.value = { date: SCENARIO_DATE, hall: '', dock: '', start: '08:00', end: '09:00' }
  void runQuery()
}

async function loadTransports(): Promise<void> {
  try {
    const page = await listEntries('transport')
    transports.value = page.items
  } catch {
    transports.value = []
  }
  const jia = transports.value.find((row) => row['登记编号'] === 'TRAN-20261208-JIA')
  const preferred = jia || transports.value[0]
  if (jia) signTransportId.value = String(jia.id)
  if (preferred) reassignSource.value = `t:${String(preferred.id)}`
}

async function runAction(action: () => Promise<DockActionResult>): Promise<void> {
  busy.value = true
  try {
    const result = await action()
    notice.value = { type: result.ok ? 'ok' : 'err', text: result.message }
    if (result.ok) await refreshAll()
  } catch (error) {
    notice.value = { type: 'err', text: errorMessage(error) }
  } finally {
    busy.value = false
  }
}

function suspendBlock(block: OccBlock): void {
  void runAction(() => suspendDock(block.dock_id, { reason: '调度员暂停撞口卸货口', operator: '调度员·林岚' }))
}

function resumeBlock(block: OccBlock): void {
  void runAction(() => resumeDock(block.dock_id, { operator: '调度员·林岚' }))
}

function acceptPermit(permit: DockPermit): void {
  void runAction(() => acceptDockPermit(permit.id, { operator: '门岗·吴入' }))
}

function verifyPermit(permit: DockPermit): void {
  const body: Record<string, string> = { operator: '北岗核验员' }
  if (verifyTime.value) body.actual_time = verifyTime.value
  void runAction(() => verifyDockPermit(permit.id, body))
}

function cancelPermit(permit: DockPermit): void {
  void runAction(() => cancelDockPermit(permit.id, {
    reason: '原联需要取消才能停口，改用改派凭据安排重新入场',
    operator: '调度员·林岚',
  }))
}

function submitSign(): void {
  const body: Record<string, unknown> = {
    operator: '调度员·林岚',
    date: signDate.value,
    start: signStart.value,
    end: signEnd.value,
  }
  if (signTransportId.value) body.transport_id = Number(signTransportId.value)
  if (signDock.value) body.dock = signDock.value
  void runAction(() => signDockPermit(body))
}

function submitReassign(): void {
  if (!reassignSource.value) {
    notice.value = { type: 'err', text: '请先选择改派对象（甲车 / 乙车运单或原联）' }
    return
  }
  const body: Record<string, unknown> = {
    target_dock: reassignTargetDock.value,
    date: reassignDate.value,
    start: reassignStart.value,
    end: reassignEnd.value,
    reason: reassignReason.value,
    operator: '调度员·林岚',
    cancel_source: cancelSource.value,
  }
  const [kind, id] = reassignSource.value.split(':')
  if (kind === 't') body.transport_id = Number(id)
  else body.permit_id = Number(id)
  void runAction(() => reassignDock(body))
}

function resetScenario(): void {
  void runAction(() => resetDockScenario())
}

onMounted(async () => {
  await loadTransports()
  await refreshAll()
})
</script>

<style scoped>
.dock-filter select,
.dock-card select,
.verify-time-label input {
  font: inherit;
  border: 1px solid #9eafa4;
  border-radius: 6px;
  padding: 8px;
  background: #fff;
}
.dock-hint { color: var(--muted); font-size: 13px; }
.dock-notice {
  margin: 8px 0 12px;
  padding: 10px 14px;
  border-radius: 8px;
  font-size: 13px;
  border: 1px solid var(--border);
  background: #fff;
}
.dock-notice.ok { color: #16533a; background: #e7f4ec; border-color: #bfe0cc; }
.dock-notice.err { color: #b42318; background: #fdeceb; border-color: #f3c2bd; }
.dock-section {
  background: transparent;
  margin: 18px 0;
}
.dock-section h3 {
  font-size: 16px;
  margin: 0 0 10px;
  color: #192e27;
}
.section-head {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 12px;
  flex-wrap: wrap;
}
.verify-time-label {
  display: inline-flex;
  align-items: center;
  gap: 8px;
  font-size: 13px;
  color: var(--muted);
}
.verify-time-label input { min-height: 36px; }
.dock-ops-grid {
  display: grid;
  grid-template-columns: repeat(auto-fit, minmax(340px, 1fr));
  gap: 14px;
  margin: 18px 0;
}
.dock-card {
  background: #fff;
  border: 1px solid var(--border);
  border-radius: 10px;
  padding: 16px;
}
.dock-card h3 { margin-top: 0; }
.dock-card .create-field select,
.dock-card .create-field input { width: 100%; }
.field-row {
  display: grid;
  grid-template-columns: repeat(3, minmax(0, 1fr));
  gap: 10px;
}
.inline-check {
  display: flex;
  align-items: flex-start;
  gap: 8px;
  font-size: 12px;
  color: var(--muted);
  line-height: 1.5;
}
.inline-check input { margin-top: 3px; }
.badge {
  display: inline-block;
  padding: 2px 8px;
  border-radius: 999px;
  font-size: 12px;
  line-height: 1.6;
  white-space: nowrap;
  border: 1px solid transparent;
}
.badge-on { background: #e7f4ec; color: #16533a; border-color: #bfe0cc; }
.badge-off { background: #fdeceb; color: #b42318; border-color: #f3c2bd; }
.badge-conflict { background: #fff4e5; color: #9a5b06; border-color: #f5d29a; margin-left: 4px; }
.badge-permit { background: #e8f0fe; color: #1f4fb0; border-color: #c4d6f7; }
.badge-reassign { background: #f3e8ff; color: #6b21a8; border-color: #ddc6f7; }
.badge-signed { background: #eef2f7; color: #475569; border-color: #d5dde8; }
.badge-accepted { background: #e0f2fe; color: #075985; border-color: #bae6fd; }
.badge-done { background: #dcfce7; color: #166534; border-color: #a7f3d0; }
.badge-cancel { background: #fee2e2; color: #991b1b; border-color: #fecaca; }
.badge-event { background: #e6ede7; color: #344e40; border-color: #cfdbd5; }
.occ-chip {
  display: flex;
  flex-wrap: wrap;
  align-items: baseline;
  gap: 6px;
  padding: 4px 0;
  border-bottom: 1px dashed #e6ebe7;
  font-size: 12px;
}
.occ-chip:last-child { border-bottom: none; }
.chip-role { font-weight: 700; color: #192e27; }
.chip-no { font-family: 'IBM Plex Mono', monospace; color: #344e40; }
.chip-meta { color: var(--muted); }
.muted { color: var(--muted); font-size: 12px; }
.mono { font-family: 'IBM Plex Mono', ui-monospace, monospace; font-size: 12px; }
.nowrap { white-space: nowrap; }
.link.danger { color: #b42318; }
.event-list {
  list-style: none;
  margin: 0;
  padding: 0;
  background: #fff;
  border: 1px solid var(--border);
  border-radius: 10px;
}
.event-list li {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: 10px;
  padding: 9px 14px;
  border-bottom: 1px solid #eef2ef;
  font-size: 13px;
}
.event-list li:last-child { border-bottom: none; }
.event-time { font-family: 'IBM Plex Mono', monospace; color: var(--muted); font-size: 12px; }
.event-target { font-weight: 700; }
.event-detail { color: #344e40; flex: 1 1 320px; }
@media (max-width: 720px) {
  .field-row { grid-template-columns: 1fr; }
  .dock-ops-grid { grid-template-columns: 1fr; }
}
</style>
