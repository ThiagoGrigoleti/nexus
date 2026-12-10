import React, { FormEvent, useEffect, useState } from 'react'

type Api = <T>(url: string, body?: unknown) => Promise<T>
type Slot = {channel: string, enabled: boolean, times: string[], language: string}
type Status = {
  schedules: Slot[], providers: Record<string, boolean | number>, roles: Record<string,string[]>, limit: number,
  benchmark: {model:string,task:string,parsed:boolean,rubric_ok:boolean,seconds:number,ledger_micro_usd:number}[],
  alerts: {id:string,state:string,created:number}[]
}

export function AutonomousPanel({api, onRun}: {api: Api, onRun: (id:string) => void}) {
  const [state, setState] = useState<Status>()
  const [channels, setChannels] = useState<{id:string,name:string}[]>([])
  const [channel, setChannel] = useState('tech-science')
  const [language, setLanguage] = useState('pt-BR')
  const [times, setTimes] = useState('09:00, 13:00, 17:00')
  const [enabled, setEnabled] = useState(false)
  const [pending, setPending] = useState(false)
  const [notice, setNotice] = useState('')
  const [error, setError] = useState('')
  async function refresh() {
    const [read, options] = await Promise.all([api<Status>('/autonomous'), api<{id:string,name:string}[]>('/channels')])
    setState(read)
    setChannels(options)
    return read
  }
  function fill(id: string, data?: Status) {
    const record = data?.schedules.find(row=>row.channel===id)
    setLanguage(record?.language ?? 'pt-BR')
    setEnabled(record?.enabled ?? false)
    setTimes(record?.times.join(', ') ?? '09:00, 13:00, 17:00')
  }
  useEffect(() => { void refresh().then(data=>fill(channel,data)).catch(e=>setError(String(e))) }, [])
  async function act(action: () => Promise<void>) {
    setPending(true); setError(''); setNotice('')
    try { await action() } catch (e) {setError(String(e))} finally {setPending(false)}
  }
  function save(event: FormEvent) {
    event.preventDefault()
    void act(async () => {
      await api('/autonomous/' + channel, {enabled,language,times:times.split(',').map(v=>v.trim()).filter(Boolean)})
      await refresh()
      setNotice('Rotina salva.')
    })
  }
  return <>
    {error && <p className="error" role="alert">{error}</p>}
    {notice && <p className="notice" role="status">{notice}</p>}
    <div className="channel-grid">
      <form className="panel form" onSubmit={save}>
        <h2>Rotina diária</h2>
        <p>Até {state?.limit ?? 3} shorts por dia · horário de São Paulo</p>
        <label>Canal<select value={channel} onChange={e=>{setChannel(e.target.value);fill(e.target.value,state)}}>
          {channels.map(c=><option key={c.id} value={c.id}>{c.name}</option>)}
        </select></label>
        <label>Idioma<select value={language} onChange={e=>setLanguage(e.target.value)}>
          <option value="pt-BR">Português</option><option value="en-US">English</option>
        </select></label>
        <label>Horários separados por vírgula<input value={times} onChange={e=>setTimes(e.target.value)} /></label>
        <label className="checkbox"><input type="checkbox" checked={enabled} onChange={e=>setEnabled(e.target.checked)} /> Ativar agenda</label>
        <div className="actions">
          <button className="primary" disabled={pending}>Salvar rotina</button>
          <button disabled={pending} type="button" onClick={()=>void act(async()=>{
            const run = await api<{id:string}>('/autonomous/' + channel + '/enqueue',{language,key:crypto.randomUUID()})
            onRun(run.id)
          })}>Produzir agora</button>
        </div>
      </form>
      <section className="panel">
        <h2>Provedores e roteamento</h2>
        <p>OpenRouter · {state?.providers.openrouter_verified_calls ?? 0} respostas com custo informado</p>
        <p>Voz PT · {state?.providers.voice_pt_configured ? 'Configurada' : 'Indisponível'} · Voz EN · {state?.providers.voice_en_configured ? 'Configurada' : 'Indisponível'}</p>
        <p>Alinhamento acústico · {state?.providers.forced_alignment_configured ? 'Configurado' : 'Indisponível'}</p>
        <ul className="events">{Object.entries(state?.roles ?? {}).map(([role,models])=><li key={role}>
          <span>{role}</span><small>{models.join(', ')}</small>
        </li>)}</ul>
      </section>
    </div>
    <section className="panel">
      <h2>Microbenchmark</h2>
      <div className="table-scroll"><table><thead><tr><th>Modelo</th><th>Tarefa</th><th>Schema</th><th>Rubrica</th><th>Tempo</th><th>USD</th></tr></thead>
        <tbody>{state?.benchmark.map((x,i)=><tr key={i}>
          <td>{x.model}</td><td>{x.task}</td><td>{x.parsed ? 'Válido' : 'Falhou'}</td><td>{x.rubric_ok ? 'Passou' : 'Revisar'}</td>
          <td>{x.seconds.toFixed(2)} s</td><td>{(x.ledger_micro_usd/1e6).toFixed(6)}</td>
        </tr>)}</tbody>
      </table></div>
      <h3>Alertas de execução</h3>
      {state?.alerts.length ? state.alerts.map(e=><button key={e.id} onClick={()=>onRun(e.id)}>Abrir falha · {e.id.slice(0,8)}</button>)
        : <p>Nenhuma execução autônoma em estado de falha.</p>}
    </section>
  </>
}

