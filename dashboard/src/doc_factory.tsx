import React, { useEffect, useState } from 'react'

type EpisodeRow = {
  episode: string
  title: string
  duration_seconds: number | null
  gate_state: string
  lufs: number | null
  asr_similarity: number | null
  publication_authorized: boolean
  declarative: boolean
}

type FactoryOverview = {
  services: { sqlite_ops: boolean; active_locks: number; drive_exchange: boolean }
  costs: { total_usd: number; budget_limit_usd: number }
  episodes: EpisodeRow[]
  runs: { run_id: string; episode_num: string; state: string; checkpoint: string; cost_usd: number; blocker: string | null; updated_at: string }[]
  trends: { id: string; title: string; hook: string; references: number }[]
  distribution_queue: { episode_num: string; platform: string; review_state: string; publication_authorized: number; scheduled_for: string | null; is_fixture: number }[]
  performance_snapshots: { episode_num: string; platform: string; window: string; views: number | null; retention_pct: number | null; is_fixture: number }[]
  blockers: string[]
}

export function DocFactoryPanel({ api }: { api: <T>(path: string, body?: unknown) => Promise<T> }) {
  const [data, setData] = useState<FactoryOverview>()
  const [err, setErr] = useState('')

  useEffect(() => {
    let active = true
    const load = async () => {
      try {
        const res = await api<FactoryOverview>('/doc-factory/overview')
        if (active) setData(res)
      } catch (e) {
        if (active) setErr(e instanceof Error ? e.message : 'Erro ao carregar fábrica')
      }
    }
    void load()
    const id = window.setInterval(load, 4000)
    return () => { active = false; window.clearInterval(id) }
  }, [api])

  if (err) return <div className="error">{err}</div>
  if (!data) return <p className="empty">Carregando fábrica documental…</p>

  return <>
    <section className="stats" aria-label="Status da Fábrica">
      <article><span>Episódios</span><strong>{data.episodes.length}</strong><small>{data.episodes.filter(e => e.declarative).length} declarativos</small></article>
      <article><span>Workers / Locks</span><strong>{data.services.active_locks}</strong><small>SQLite {data.services.sqlite_ops ? 'ativo' : 'pendente'} · Drive {data.services.drive_exchange ? 'OK' : 'offline'}</small></article>
      <article><span>Custo / Cota</span><strong>${data.costs.total_usd.toFixed(2)}</strong><small>Limite: ${data.costs.budget_limit_usd.toFixed(2)} · {data.blockers.length} bloqueios</small></article>
    </section>

    <section className="panel">
      <h2>Biblioteca de Episódios (Beyond Default)</h2>
      <div className="table-scroll"><table>
        <thead><tr><th>Episódio</th><th>Título</th><th>Dur.</th><th>LUFS</th><th>ASR</th><th>Estado QA</th><th>Publicação</th></tr></thead>
        <tbody>{data.episodes.map(ep => <tr key={ep.episode}>
          <td>{ep.episode}{ep.declarative ? ' (JSON)' : ''}</td>
          <td>{ep.title}</td>
          <td>{ep.duration_seconds ? `${ep.duration_seconds}s` : '—'}</td>
          <td>{ep.lufs ?? '—'}</td>
          <td>{ep.asr_similarity ?? '—'}</td>
          <td><span className="pill">{ep.gate_state}</span></td>
          <td>{ep.publication_authorized ? 'Autorizada' : 'Desautorizada'}</td>
        </tr>)}</tbody>
      </table></div>
    </section>

    <div className="workspace divided">
      <section className="panel">
        <h2>Tendências (Trend Radar)</h2>
        <table><thead><tr><th>ID</th><th>Hook</th><th>Refs</th></tr></thead>
        <tbody>{data.trends.map(t => <tr key={t.id}><td>{t.id}</td><td>{t.hook}</td><td>{t.references}</td></tr>)}</tbody></table>
      </section>
      <section className="panel">
        <h2>Fila de Revisão / Calendário</h2>
        {data.distribution_queue.length === 0 ? <p className="empty">Nenhum item na fila de distribuição.</p> :
          <table><thead><tr><th>Ep.</th><th>Plataforma</th><th>Estado</th><th>Agendamento</th></tr></thead>
          <tbody>{data.distribution_queue.map((q, i) => <tr key={i}>
            <td>{q.episode_num}{q.is_fixture ? ' [FIXTURE]' : ''}</td><td>{q.platform}</td><td>{q.review_state}</td><td>{q.scheduled_for ?? '—'}</td>
          </tr>)}</tbody></table>}
      </section>
    </div>

    <div className="workspace divided">
      <section className="panel">
        <h2>Histórico de Execuções (SQLite)</h2>
        {data.runs.length === 0 ? <p className="empty">Nenhuma execução registrada ainda.</p> :
          <table><thead><tr><th>Run</th><th>Ep.</th><th>Estado</th><th>Checkpoint</th></tr></thead>
          <tbody>{data.runs.map(r => <tr key={r.run_id}>
            <td>{r.run_id}</td><td>{r.episode_num}</td><td>{r.state}</td><td>{r.checkpoint}</td>
          </tr>)}</tbody></table>}
      </section>
      <section className="panel">
        <h2>Métricas (24h / 72h / 7d)</h2>
        {data.performance_snapshots.length === 0 ? <p className="empty">Sem snapshots importados.</p> :
          <table><thead><tr><th>Ep.</th><th>Janela</th><th>Views</th><th>Retenção</th></tr></thead>
          <tbody>{data.performance_snapshots.map((s, i) => <tr key={i}>
            <td>{s.episode_num}{s.is_fixture ? ' [FIXTURE]' : ''}</td><td>{s.window}</td><td>{s.views ?? 'null'}</td><td>{s.retention_pct ?? 'null'}</td>
          </tr>)}</tbody></table>}
      </section>
    </div>
  </>
}
