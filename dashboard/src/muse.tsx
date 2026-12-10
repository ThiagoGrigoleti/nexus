import React, { FormEvent, useEffect, useState } from 'react'

type Api = <T>(path: string, body?: unknown) => Promise<T>
type Clip = {artifact_id: string, kind: 'video' | 'image', sha256: string, licensing: string}
type Creative = {id: string, state: string, artifacts: {id: string, step: string}[]}
type Job = {id: string, state: string, error: string | null, brief: {
  schema_version: string, job_id: string, operation_id: string, campaign_id: string, deadline: string
}, result: {artifacts: Clip[]} | null, review: {actor: string} | null, renders: Creative[],
feedback: {actor: string, decision: string, notes: string, rating?: number, revision_job_id?: string}[]}
type Intake = {digest: string, original: {
  nexus_import: {project: string}, conceitos: Record<string, unknown>[], fontes: Record<string, unknown>[]
}, assets: {reference: string, available: boolean, request: string | null}[], ranking: {
  product: string, screening_score: number, emerging_confirmed: boolean, verified: Record<string, unknown>,
  hypotheses: Record<string, unknown>, needs_verification: string[]
}[]}
type Status = {transport: string, directory_ready: boolean, jobs: Job[], imports: Intake[],
  quota: {remaining_tokens: number | null, percent_used: number | null, source: string, actor: string, checked_at: string} | null}
type Upload = {name: string, digest: string}

const labels: Record<string, string> = {pending: 'Pendente', processing: 'Em andamento',
  completed: 'Concluído', expired: 'Prazo encerrado', failed: 'Falhou', queued: 'Na fila', running: 'Renderizando'}

function JsonInput({label, onLoad, disabled}: {
  label: string, onLoad: (data: unknown) => Promise<void>, disabled: boolean
}) {
  return <label>{label}<input type="file" accept=".json,application/json" disabled={disabled} onChange={event => {
    const input = event.currentTarget
    const file = input.files?.[0]
    input.value = ''
    if (file) void onLoad(file)
  }} /></label>
}

export function MusePanel({api}: {api: Api}) {
  const [status, setStatus] = useState<Status>()
  const [error, setError] = useState('')
  const [notice, setNotice] = useState('')
  const [pending, setPending] = useState(false)
  const [selected, setSelected] = useState('')
  const [uploads, setUploads] = useState<Upload[]>([])
  const [decision, setDecision] = useState('evaluation')
  const [attachment, setAttachment] = useState('')
  const [intent, setIntent] = useState('')
  const job = status?.jobs.find(item => item.id === selected)
  const requestError = (cause: unknown) => cause instanceof Error ? cause.message : String(cause)

  useEffect(() => {
    let active = true
    async function refresh() {
      try {
        const data = await api<Status>('/muse')
        if (active) setStatus(data)
      } catch (cause) {
        if (active) setError(requestError(cause))
      }
    }
    void refresh()
    const interval = window.setInterval(refresh, 6000)
    return () => {active = false; window.clearInterval(interval)}
  }, [api])

  async function act(action: () => Promise<unknown>, message: string) {
    setPending(true)
    setError('')
    setNotice('')
    try {
      await action()
      setStatus(await api<Status>('/muse'))
      setNotice(message)
    } catch (cause) {
      setError(requestError(cause))
    } finally {
      setPending(false)
    }
  }

  function load(path: string, message: string) {
    return (file: unknown) => act(async () => {
      if (!(file instanceof File) || file.size > 1_000_000) throw new Error('Selecione um JSON de até 1 MB.')
      await api(path, JSON.parse(await file.text()))
    }, message)
  }

  function upload(files: File[]) {
    void act(async () => {
      for (const file of files) {
        const response = await fetch('/api/muse/media/' + encodeURIComponent(file.name), {
          method: 'POST', headers: {'Content-Type': 'application/octet-stream'}, body: file
        })
        const data = await response.json()
        if (!response.ok) throw new Error(typeof data.detail === 'string' ? data.detail : JSON.stringify(data.detail))
        setUploads(items => [...items.filter(item => item.name !== file.name), {name: file.name, digest: data.digest}])
      }
    }, 'Mídia importada. Use o SHA-256 no manifesto ou na associação Caju.')
  }

  function feedback(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    if (!job) return
    const form = new FormData(event.currentTarget)
    const {schema_version, job_id, operation_id, campaign_id} = job.brief
    void act(() => api('/muse/feedback', {
      schema_version, job_id, operation_id, campaign_id, decision,
      actor: form.get('actor'), notes: form.get('notes'), rating: form.get('rating') ? Number(form.get('rating')) : null,
      revision_job_id: decision === 'revision_requested' ? form.get('revision') : null
    }), 'Feedback registrado.')
  }

  const active = status?.jobs.filter(item => ['pending', 'processing'].includes(item.state)).length ?? 0
  const completed = status?.jobs.filter(item => item.state === 'completed').length ?? 0

  return <div className="workspace">
    {error && <p className="error" role="alert">{error}</p>}
    {notice && <p className="notice" role="status">{notice}</p>}
    <section className="stats">
      <article><span>Jobs ativos</span><strong>{active}</strong></article>
      <article><span>Jobs concluídos</span><strong>{completed}</strong></article>
      <article><span>Consumo da franquia</span>
        <strong>{status?.quota?.percent_used == null ? '—' : status.quota.percent_used + '%'}</strong>
        {status?.quota ? <small>{status.quota.remaining_tokens?.toLocaleString('pt-BR') ?? 'Saldo indisponível'}
          {status.quota.remaining_tokens != null && ' tokens restantes'} · {status.quota.source} · {status.quota.actor}
          {' · '}{new Date(status.quota.checked_at).toLocaleString('pt-BR')}</small> :
          <small>Sem leitura verificada da conta.</small>}
      </article>
    </section>
    <section className="panel">
      <div className="section-heading"><h2>Intercâmbio de arquivos</h2>
        <button disabled={pending} onClick={() => void act(() => api('/muse/poll', {}), 'Pastas verificadas.')}>Verificar pastas</button>
      </div>
      {status && <p>{status.transport === 'google_drive_desktop' ? 'Google Drive para computador' : 'Filesystem local'}
        {' · '}{status.directory_ready ? 'Pasta disponível' : 'Aguardando criação da pasta'}
        {status.transport === 'google_drive_desktop' && ' · Sincronização depende do cliente Google'}</p>}
      <div className="actions">
        <JsonInput label="Exportar brief JSON" onLoad={load('/muse/jobs', 'Brief exportado.')} disabled={pending} />
        <JsonInput label="Importar resultado JSON" onLoad={load('/muse/results', 'Manifesto recebido. Consulte o estado do job.')} disabled={pending} />
        <JsonInput label="Importar pesquisa Caju" onLoad={load('/muse/imports', 'Pesquisa Caju importada.')} disabled={pending} />
        <JsonInput label="Registrar leitura da conta" onLoad={load('/muse/quota', 'Leitura registrada.')} disabled={pending} />
        <label>Importar mídia<input type="file" multiple accept=".mp4,.png,.jpg,.jpeg,.webp,.wav,.mp3" disabled={pending}
          onChange={event => {const files = Array.from(event.currentTarget.files ?? []); event.currentTarget.value = ''; if (files.length) upload(files)}} /></label>
      </div>
      {uploads.length > 0 && <ul className="events">
        {uploads.map(item => <li key={item.name}><a href={'/api/muse/media/' + item.digest}>{item.name}</a>
          <code style={{overflowWrap: 'anywhere'}}>{item.digest}</code></li>)}
      </ul>}
    </section>
    <div className="workspace divided">
      <section className="panel">
        <h2>Jobs por campanha</h2>
        {status?.jobs.length ? <div className="table-scroll"><table>
          <thead><tr><th>Job</th><th>Campanha</th><th>Status</th></tr></thead>
          <tbody>{status.jobs.map(item => <tr key={item.id} className={selected === item.id ? 'row-active' : ''}>
            <td><button className="row-link" onClick={() => {setSelected(item.id); setDecision('evaluation')}}>{item.id}</button></td>
            <td>{item.brief.campaign_id}</td><td><span className={'pill ' + item.state}>{labels[item.state] ?? item.state}</span></td>
          </tr>)}</tbody>
        </table></div> : <p className="empty">Nenhum job exportado.</p>}
      </section>
      <section className="panel">
        {job ? <>
          <div className="section-heading"><h2>{job.id}</h2>
            <a href={'/api/muse/jobs/' + job.id + '/brief'} download={job.id + '.brief.json'}>Baixar brief</a>
          </div>
          <p>Prazo {new Date(job.brief.deadline).toLocaleString('pt-BR')}</p>
          {job.error && <p className="error">{job.error}</p>}
          {job.result?.artifacts.length ? <div className="comparison-grid">{job.result.artifacts.map(clip => <figure key={clip.artifact_id}>
            {clip.kind === 'video' ? <video controls preload="none" src={'/api/muse/media/' + clip.sha256} /> :
              <img style={{maxWidth: '100%'}} src={'/api/muse/media/' + clip.sha256} alt={clip.artifact_id} />}
            <figcaption>{clip.artifact_id} · {clip.licensing === 'internal_only' ? 'Uso interno' : 'Licença declarada pendente'}</figcaption>
          </figure>)}</div> : null}
          {job.state === 'completed' && <>
            <h3>Montagem e direitos</h3>
            <div className="actions">
              <JsonInput label="Registrar revisão e licenças" disabled={pending}
                onLoad={load('/muse/jobs/' + job.id + '/review', 'Revisão registrada.')} />
              <JsonInput label="Enviar plano de montagem" disabled={pending}
                onLoad={load('/muse/render', 'Montagem enfileirada.')} />
            </div>
            {job.review && <p>Revisão de {job.review.actor}</p>}
            {job.renders.map(render => <details key={render.id}>
              <summary>Criativo {render.id.slice(0, 8)} · {labels[render.state] ?? render.state}</summary>
              {render.artifacts.filter(item => item.step === 'render').slice(-1).map(item =>
                <video key={item.id} controls preload="none" src={'/api/runs/' + render.id + '/artifacts/' + item.id + '/video'} />)}
            </details>)}
          </>}
          {['completed', 'failed', 'expired'].includes(job.state) && <details>
            <summary>Avaliação e revisão</summary>
            {job.feedback.map((item, index) => <p key={index}>{item.actor} · {item.rating ? item.rating + '/5 · ' : ''}
              {item.notes}{item.revision_job_id && ' · Revisão ' + item.revision_job_id}</p>)}
            <form className="form" onSubmit={feedback}>
              <label>Ação<select value={decision} onChange={event => setDecision(event.target.value)}>
                <option value="evaluation">Avaliar</option><option value="revision_requested">Pedir revisão</option>
              </select></label>
              <label>Responsável<input name="actor" required maxLength={160} /></label>
              <label>Nota de 1 a 5<input type="number" min="1" max="5" name="rating" /></label>
              {decision === 'revision_requested' && <label>ID do novo job<input required name="revision" pattern="[a-z0-9][a-z0-9_-]{0,63}" /></label>}
              <label>Observações<textarea name="notes" required maxLength={2000} /></label>
              <button className="primary" disabled={pending}>Registrar</button>
            </form>
          </details>}
        </> : <p>Selecione um job para inspecionar o resultado.</p>}
      </section>
    </div>
    {!!status?.imports.length && <section className="panel">
      <h2>Importações Caju</h2>
      {status.imports.map(item => <details key={item.digest}>
        <summary>{item.original.nexus_import.project} · {item.ranking.length} oportunidades</summary>
        {item.ranking.map(row => <div className="report" key={row.product}><strong>{row.product}</strong>
          <small>{row.emerging_confirmed ? 'Crescimento e requisitos de produção confirmados' : 'Triagem com verificações pendentes'}
            {' · Pontuação '}{row.screening_score}</small>
          <details><summary>Métricas oficiais e hipóteses</summary>
            <pre>{JSON.stringify({oficiais: row.verified, hipóteses: row.hypotheses, pendências: row.needs_verification}, null, 2)}</pre>
          </details>
        </div>)}
        {item.assets.map(asset => <div className="report" key={asset.reference}>
          <strong style={{overflowWrap: 'anywhere'}}>{asset.reference}</strong>
          <small>{asset.available ? 'Disponível para referência interna' : asset.request}</small>
          {!asset.available && (intent === asset.reference ? <form className="form" onSubmit={event => {
            event.preventDefault()
            void act(() => api('/muse/imports/' + item.digest + '/assets', {reference: asset.reference, sha256: attachment}),
              'Asset associado à importação.')
          }}>
            <label>SHA-256 do upload<input required value={attachment} onChange={event => setAttachment(event.target.value)} pattern="[0-9a-f]{64}" /></label>
            <button disabled={pending}>Associar mídia</button>
          </form> : <button onClick={() => {setIntent(asset.reference); setAttachment('')}}>Associar upload</button>)}
        </div>)}
      </details>)}
    </section>}
  </div>
}
