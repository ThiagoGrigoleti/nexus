import React, { FormEvent, useEffect, useState } from 'react'
import { createRoot } from 'react-dom/client'
import { ChannelWorkspace } from './channels'
import { AutonomousPanel } from './autonomous'
import { Spending } from './creative'
import { MusePanel } from './muse'
import { DocFactoryPanel } from './doc_factory'
import './style.css'

type Budget = { limit_micro_usd: number, spent_micro_usd: number, reserved_micro_usd: number }
type Operation = { name: string, paused: boolean, agents: {name: string, role: string}[], workflows: string[], budget: Budget }
type Run = { id: string, operation: string, workflow: string, state: string, cursor: number, generation: number, created: number }
type Artifact = {id: string, step: string, version: number, files: string[], data: Record<string, unknown>}
type Detail = Run & { input: Record<string, unknown>, steps: string[], artifacts: Artifact[],
  charges: {agent: string, provider: string, model: string, amount: number, cost_basis: string,
    input_tokens: number | null, output_tokens: number | null}[],
  events: {kind: string, detail: Record<string, unknown>, created: number}[] }
type Usage = { operation: string, provider: string, model: string, status: string, calls: number, amount: number,
  input_tokens: number | null, output_tokens: number | null }
type Overview = { operations: Operation[], budget: Budget, kill_switch: boolean, runs: Run[],
  publisher: string, counts: Record<string, number>, usage: Usage[], editorial_enabled?: boolean, autonomy_enabled?: boolean }
type Analytics = {run_id: string, cohort: number, mean_views: number, mean_watch_seconds: number,
  window_days: number, next_experiment: string, observation: { source: string }}

const names: Record<string, string> = { media_factory: 'Media Factory', editorial_notes: 'Notas editoriais',
  short: 'Short vertical', organize: 'Organizar notas', queued: 'Na fila', running: 'Em execução',
  approval: 'Em aprovação', paused: 'Pausada', completed: 'Concluída', failed: 'Falhou',
  cancelled: 'Cancelada', rejected: 'Rejeitada', started: 'Etapa iniciada', checkpoint: 'Checkpoint',
  approval_requested: 'Aprovação solicitada', approved: 'Aprovada', rerun: 'Reexecução solicitada',
  cancel: 'Cancelamento solicitado', pause: 'Pausa solicitada', resume: 'Retomada',
  research: 'Pesquisa', brief: 'Briefing', script: 'Roteiro', review: 'Revisão',
  storyboard: 'Storyboard', assets: 'Elementos visuais', narration: 'Narração', subtitles: 'Legendas',
  render: 'Renderização', qa: 'QA técnico', publishing_queue: 'Fila de publicação',
  analytics: 'Analytics', strategy_feedback: 'Estratégia', organize_notes: 'Organizar notas',
  intelligent_short: 'Short com pesquisa', creative_short: 'Short criativo A/B', creative_probe: 'Qualificação de inferência',
  autonomous_short: 'Short autônomo', discover: 'Descoberta de pautas', select: 'Seleção editorial', operation_report: 'Relatório operacional',
  direction: 'Direção criativa', contact_sheet: 'Contact sheet A/B', comparison: 'Comparativo JSON',
  asset_manifest: 'Proveniência dos assets', plan_input: 'Perfil editorial', diagnose: 'Diagnóstico',
  editorial_retry: 'Regeneração solicitada', editorial_blocked: 'Revisão necessária',
  video: 'Vídeo MP4', video_spec: 'VideoSpec', export_manifest: 'Manifesto de exportação' }
const label = (value: string) => names[value] ?? value
const usd = (value: number) => new Intl.NumberFormat('en-US', {style: 'currency', currency: 'USD', maximumFractionDigits: 6}).format(value / 1e6)
const date = (value: number) => new Date(value * 1000).toLocaleString('pt-BR', {dateStyle: 'short', timeStyle: 'short'})
const artifactLink = (run: string, id: string, key: string) => `/api/runs/${run}/artifacts/${id}/${encodeURIComponent(key)}`

async function api<T>(path: string, body?: unknown): Promise<T> {
  const res = await fetch('/api' + path, body === undefined ? undefined : {
    method: 'POST', headers: {'Content-Type': 'application/json'}, body: JSON.stringify(body)
  })
  const result = await res.json()
  if (!res.ok) throw new Error(typeof result.detail === 'string' ? result.detail : JSON.stringify(result.detail))
  return result
}

function App() {
  const [data, setData] = useState<Overview>()
  const [analytics, setAnalytics] = useState<Analytics[]>([])
  const [detail, setDetail] = useState<Detail>()
  const [selected, setSelected] = useState('')
  const [tab, setTab] = useState('Execuções')
  const [error, setError] = useState('')
  const [pending, setPending] = useState(false)
  const [newRun, setNewRun] = useState(false)
  const [operation, setOperation] = useState('media_factory')
  const [actor, setActor] = useState('')
  const [replay, setReplay] = useState('')
  const [draftKey, setDraftKey] = useState(() => crypto.randomUUID())

  useEffect(() => {
    let active = true
    const refresh = async () => {
      try {
        const [overview, metrics, run] = await Promise.all([
          api<Overview>('/overview'), api<Analytics[]>('/analytics'),
          selected ? api<Detail>('/runs/' + selected) : undefined
        ])
        if (active) {
          setData(overview)
          setAnalytics(metrics)
          setDetail(run)
        }
      } catch (e) {
        if (active) setError(e instanceof Error ? e.message : 'Falha na conexão')
      }
    }
    void refresh()
    const id = window.setInterval(refresh, 1800)
    return () => { active = false; window.clearInterval(id) }
  }, [selected])

  async function act(action: () => Promise<unknown>) {
    setError('')
    setPending(true)
    try {
      await action()
    } catch (e) {
      setError(e instanceof Error ? e.message : 'Falha na operação')
    } finally {
      setPending(false)
    }
  }

  function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    const form = new FormData(event.currentTarget)
    void act(async () => {
      const media = operation === 'media_factory'
      const localDate = String(form.get('due') || '')
      const result = await api<{id: string}>('/runs', {operation, workflow: media ? 'short' : 'organize',
        idempotency: draftKey, due_at: localDate ? new Date(localDate).toISOString() : null,
        input: media ? {topic: form.get('topic'), summary: form.get('text')} : {notes: form.get('text')}})
      setDraftKey(crypto.randomUUID())
      setSelected(result.id)
      setNewRun(false)
    })
  }

  const control = (action: string, step?: string) =>
    act(() => api('/runs/' + selected + '/control', {action, step}))
  const approve = (decision: string) => detail && act(() => api('/runs/' + selected + '/approval',
    {actor, decision, generation: detail.generation, cursor: detail.cursor}))
  const counts = data?.counts ?? {}
  const video = detail?.artifacts.filter(artifact => artifact.step === 'render').at(-1)
  const limit = data?.budget.limit_micro_usd ?? 0
  const spent = data?.budget.spent_micro_usd ?? 0
  const reserved = data?.budget.reserved_micro_usd ?? 0

  return <div className="shell">
    <aside className="sidebar">
      <div className="brand"><span className="mark" aria-hidden>✦</span> NEXUS</div>
      <nav aria-label="Seções">
        {['Execuções', 'Fábrica', ...(data?.editorial_enabled === false ? [] : ['Canais', 'Muse']), ...(data?.autonomy_enabled ? ['Autonomia'] : []), 'Operações', 'Analytics'].map(item =>
          <button key={item} className={tab === item ? 'active' : ''} onClick={() => setTab(item)}>{item}</button>)}
      </nav>
      <div className="side-status"><span/> {data?.publisher === 'youtube' ? 'YouTube ativo' : 'Publicação simulada'}</div>
    </aside>
    <main>
      <header>
        <div><h1>{tab}</h1><p>{tab === 'Execuções' ? 'Acompanhe filas, checkpoints e aprovações.' :
          tab === 'Fábrica' ? 'Biblioteca Beyond Default, QA, fila de revisão, tendências e execuções SQLite.' :
          tab === 'Operações' ? 'Gerencie agentes, operações e consumo.' : tab === 'Canais' ?
          'Configure perfis, produção em lote e rotinas experimentais.' : tab === 'Muse' ?
          'Acompanhe briefs, clipes e montagens comerciais.' : 'Compare resultados em janelas de sete dias.'}</p></div>
        <button className="primary" onClick={() => {setTab('Execuções'); setNewRun(!newRun)}}>{newRun && tab === 'Execuções' ? 'Fechar formulário' : '+ Nova execução'}</button>
      </header>
      {error && <div className="error" role="alert">{error} <button onClick={() => setError('')}>Fechar</button></div>}
      {data?.kill_switch && <div role="status" className="error">Parada de emergência ativa. <button onClick={() => act(() => api('/kill-switch', {active: false}))}>Desativar parada</button></div>}
      {tab === 'Fábrica' && <DocFactoryPanel api={api} />}
      {tab === 'Canais' && <ChannelWorkspace api={api} onRun={id => {setSelected(id); setTab('Execuções')}} />}
      {tab === 'Muse' && <MusePanel api={api} />}
      {tab === 'Autonomia' && <AutonomousPanel api={api} onRun={id => {setSelected(id); setTab('Execuções')}} />}
      {tab === 'Execuções' && <>
        <section className="stats" aria-label="Resumo">
          <article><span>Na fila</span><strong>{counts.queued ?? 0}</strong><small>{counts.running ?? 0} em execução</small></article>
          <article><span>Em aprovação</span><strong>{counts.approval ?? 0}</strong><small>{counts.completed ?? 0} concluídas</small></article>
          <article><span>Orçamento mensal</span><strong>{usd(spent)}</strong><small>{usd(reserved)} reservado · {usd(limit)} de limite</small></article>
        </section>
        {newRun && <form className="panel form" onSubmit={submit}>
          <h2>Nova execução</h2>
          <label>Operação<select value={operation} onChange={event => setOperation(event.target.value)}>
            <option value="media_factory">Media Factory</option><option value="editorial_notes">Notas editoriais</option>
          </select></label>
          {operation === 'media_factory' && <label>Tema<input name="topic" maxLength={100} required /></label>}
          <label>{operation === 'media_factory' ? 'Resumo editorial' : 'Notas'}<textarea name="text" minLength={3}
            maxLength={operation === 'media_factory' ? 800 : 8000} rows={3} required /></label>
          <label>Iniciar em (opcional)<input type="datetime-local" name="due" /></label>
          <button className="primary" disabled={pending}>Adicionar à fila</button>
        </form>}
        <div className={selected ? 'workspace divided' : 'workspace'}>
          <section className="panel list">
            <h2>Histórico de execuções</h2>
            <div className="table-scroll"><table><thead><tr><th>Operação</th><th>Estado</th><th>Criação</th></tr></thead>
            <tbody>{data?.runs.map(run => <tr key={run.id} className={selected === run.id ? 'row-active' : ''}>
              <td><button className="row-link" onClick={() => {setSelected(run.id); setReplay('')}}>{label(run.operation)}<small>{label(run.workflow)}</small></button></td>
              <td><span className={'pill ' + run.state}>{label(run.state)}</span></td><td>{date(run.created)}</td>
            </tr>)}</tbody></table></div>
            {data?.runs.length === 0 && <p className="empty">Nenhuma execução na fila ou no histórico.</p>}
          </section>
          {selected && <section className="panel detail" aria-label="Detalhes da execução">
            <div className="section-heading"><h2>{detail ? String(detail.input.topic ?? label(detail.operation)) : 'Carregando'}</h2>
              <button onClick={() => setSelected('')} aria-label="Fechar detalhes">×</button></div>
            {detail?.id === selected && <>
              <div className="actions">
                {detail.state === 'queued' && <button disabled={pending} onClick={() => control('pause')}>Pausar</button>}
                {detail.state === 'paused' && <button disabled={pending} onClick={() => control('resume')}>Retomar</button>}
                {['running', 'queued', 'paused', 'approval'].includes(detail.state) && <button disabled={pending} onClick={() => control('cancel')}>Cancelar</button>}
                {['completed', 'failed', 'rejected', 'paused', 'cancelled'].includes(detail.state) &&
                  <><select aria-label="Etapa inicial para reexecutar" value={replay} onChange={e => setReplay(e.target.value)}>
                    <option value="">Reexecutar etapa…</option>{detail.steps.slice(0, detail.cursor + 1).map(step =>
                      <option key={step} value={step}>{label(step)}</option>)}</select>
                    <button disabled={pending || !replay} onClick={() => control('rerun', replay)}>Reexecutar</button></>}
              </div>
              <ol className="steps" aria-label="Etapas">{detail.steps.map((step, i) => <li key={step}
                className={i < detail.cursor ? 'done' : i === detail.cursor ? 'current' : ''}>{label(step)}</li>)}</ol>
              {video && (video.files.includes('baseline') ? <div className="comparison-grid">
                {(['baseline', 'video'] as const).map((key, index) => <figure key={key}><figcaption>{index === 0 ? 'A · Motor V2' : 'B · Direção V3'}</figcaption>
                  <video controls preload="metadata" src={artifactLink(selected, video.id, key)} /></figure>)}
              </div> : <video key={video.id} controls preload="metadata" src={artifactLink(selected, video.id, 'video')} />)}
              {['creative_short', 'autonomous_short'].includes(detail.workflow) && <>
                {detail.artifacts.filter(a => a.step === 'qa').at(-1)?.files.includes('contact_sheet') && (() => {
                  const qa = detail.artifacts.filter(a => a.step === 'qa').at(-1)!
                  return <figure className="creative-sheet"><img src={artifactLink(selected, qa.id, 'contact_sheet')} alt="Amostras de frames para revisão" />
                    <figcaption>Anti-slop · {String(qa.data.rubric)} · {qa.data.passed ? 'Verificações automáticas aprovadas' : 'Revisão necessária'}</figcaption></figure>
                })()}
                {detail.workflow === 'creative_short' && <Spending api={api} run={selected} />}
              </>}
              {detail.artifacts.filter(a => a.step === 'qa').at(-1)?.files.some(key => key.startsWith('frame_')) &&
                <div className="sample-frames">{detail.artifacts.filter(a => a.step === 'qa').at(-1)?.files
                  .filter(key => key.startsWith('frame_')).map((key, i) => {
                    const qa = detail.artifacts.filter(a => a.step === 'qa').at(-1)!
                    return <img key={key} alt={`Frame de QA ${i + 1}`} src={artifactLink(selected, qa.id, key)} loading="lazy" />
                  })}</div>}
              {detail.state === 'approval' && <div className="approval-box">
                <label>Responsável pela revisão<input value={actor} maxLength={100} onChange={e => setActor(e.target.value)} /></label>
                <div className="actions"><button className="primary" disabled={!actor.trim() || pending} onClick={() => approve('approved')}>Aprovar</button>
                  <button disabled={!actor.trim() || pending} onClick={() => approve('rejected')}>Rejeitar</button></div>
              </div>}
              <h3>Artefatos</h3>
              {detail.artifacts.map(a => <details key={a.id}><summary>{a.step === 'approval' ? 'Aprovação' : label(a.step)} · v{a.version}</summary>
                <div className="links">{a.files.map(key => <a key={key} href={artifactLink(selected, a.id, key)} target="_blank" rel="noreferrer">{label(key)}</a>)}</div>
                <pre>{JSON.stringify(a.data, null, 2)}</pre>
              </details>)}
              <h3>Custos desta execução</h3>
              {detail.charges?.length ? <ul className="events">{detail.charges.map((charge, index) => <li key={index}>
                <span>{label(charge.agent)} · {charge.model} · {charge.input_tokens ?? '—'} / {charge.output_tokens ?? '—'} tokens</span>
                <strong>{usd(charge.amount)}</strong><small>{charge.cost_basis}</small></li>)}</ul>
                : <p>US$ 0 registrados.</p>}
              <h3>Eventos</h3>
              <ul className="events">{detail.events.map((event, i) => <li key={i}><time>{date(event.created)}</time>
                <span>{label(event.kind)}{event.detail.step ? ' · ' + label(String(event.detail.step)) : ''}{event.detail.reason ? ' · ' + event.detail.reason : ''}</span></li>)}</ul>
            </>}
          </section>}
        </div>
      </>}
      {tab === 'Operações' && <>
        <div className="operation-grid">{data?.operations.map(op => <section className="panel" key={op.name}>
          <div className="section-heading"><h2>{label(op.name)}</h2>
            <button disabled={pending} onClick={() => act(() => api('/operations/' + op.name + '/pause', {active: !op.paused}))}>{op.paused ? 'Retomar' : 'Pausar'}</button></div>
          <p>{usd(op.budget.spent_micro_usd)} de {usd(op.budget.limit_micro_usd)} no mês</p>
          <ul className="agents">{op.agents.map(agent => <li key={agent.name}><strong>{agent.name}</strong><span>{agent.role}</span></li>)}</ul>
        </section>)}</div>
        <section className="panel"><div className="section-heading"><h2>Consumo por modelo</h2>
          <button className="danger" disabled={pending} onClick={() => act(() => api('/kill-switch', {active: !data?.kill_switch}))}>
            {data?.kill_switch ? 'Desativar parada' : 'Parada de emergência'}</button></div>
          {data?.usage.length ? <div className="table-scroll"><table><thead><tr><th>Operação</th><th>Modelo</th><th>Chamadas</th><th>Tokens entrada / saída</th><th>Valor</th></tr></thead>
            <tbody>{data.usage.map((usage, index) => <tr key={index}><td>{label(usage.operation)}</td><td>{usage.provider} / {usage.model} · {usage.status}</td>
              <td>{usage.calls}</td><td>{usage.input_tokens ?? '—'} / {usage.output_tokens ?? '—'}</td><td>{usd(usage.amount)}</td></tr>)}</tbody></table></div>
          : <p>Nenhuma chamada tarifada registrada neste mês.</p>}
        </section>
      </>}
      {tab === 'Analytics' && <section className="panel"><h2>Resultados da Media Factory</h2>
        {analytics.length ? analytics.map(report => <article className="report" key={report.run_id}>
          <button className="row-link" onClick={() => {setSelected(report.run_id); setTab('Execuções')}}>Abrir execução</button>
          <strong>{report.observation.source === 'synthetic' ? 'Dados simulados' : 'YouTube'} · {report.window_days} dias</strong>
          <p>{report.cohort} vídeo(s) · {report.mean_views} visualizações médias · {report.mean_watch_seconds}s de exibição média</p>
          <p>{report.next_experiment}</p>
        </article>) : <p>Nenhuma janela de desempenho registrada.</p>}
      </section>}
    </main>
  </div>
}

createRoot(document.getElementById('root')!).render(<App />)

