import React, { FormEvent, useEffect, useState } from 'react'
import { Spending } from './creative'

type Channel = {
  id: string; name: string; niche: string; tone: string; audience: string; experiment: string;
  cadence_per_week: number; monthly_micro_usd: number; layout: string; palette: string[];
}
type Routine = { channel: string; interval_seconds: number; enabled: number; next_due: number }
type Experiment = {
  run_id: string; channel: string; variant: string; experimental: boolean; cohort: number;
  mean_views: number; mean_watch_seconds: number; next_experiment: string;
  observation: { source: string; window_days: number }; proposals: Record<string, string>
}
type Api = <T>(path: string, body?: unknown) => Promise<T>
type Planning = {style: {version: string; composition: string; lighting: string; rhythm: string; sound: string};
  estimate: {textual_ceiling_micro_usd: number; audiovisual_micro_usd: number; providers: string[]; premium_requires_approval: boolean}}

const newChannel = {
  id: 'novo-canal', name: 'Novo canal', niche: 'Ciência', audience: 'Público geral',
  language: 'pt-BR', tone: 'Curioso e preciso', voice: 'auto', width: 1080,
  duration: [14, 55], cadence_per_week: 3, palette: ['102437', '39E0C3', 'B5D5F8'],
  font: 'Arial', layout: 'orbit', restrictions: ['Distinguir hipótese de observação.'],
  experiment: 'Comparar hooks em pergunta e em afirmação.',
  monthly_micro_usd: 2000000, min_score: 70, feeds: ['nasa'],
}

export function ChannelWorkspace({ api, onRun }: { api: Api; onRun: (id: string) => void }) {
  const [channels, setChannels] = useState<Channel[]>([])
  const [routines, setRoutines] = useState<Routine[]>([])
  const [experiments, setExperiments] = useState<Experiment[]>([])
  const [selected, setSelected] = useState('')
  const [profile, setProfile] = useState('')
  const [topics, setTopics] = useState('')
  const [preset, setPreset] = useState('economy')
  const [planning, setPlanning] = useState<Planning>()
  const [creativeSupported, setCreativeSupported] = useState(false)
  const [hours, setHours] = useState(24)
  const [due, setDue] = useState('')
  const [message, setMessage] = useState('')
  const [error, setError] = useState('')
  const [pending, setPending] = useState(false)
  const [batchKey, setBatchKey] = useState(() => crypto.randomUUID())

  async function reload() {
    const [profiles, routineList, observations] = await Promise.all([
      api<Channel[]>('/channels'), api<Routine[]>('/routines'), api<Experiment[]>('/experiments')
    ])
    setChannels(profiles)
    setRoutines(routineList)
    setExperiments(observations)
    setSelected(current => current || profiles[0]?.id || '')
  }

  useEffect(() => {
    void reload().catch(problem => setError(String(problem)))
  }, [])

  useEffect(() => {
    if (!selected) return
    let active = true
    setPlanning(undefined)
    void api<Planning>('/creative/' + selected + '?preset=' + preset).then(value => {
      if (active) {setPlanning(value); setCreativeSupported(true)}
    }).catch(() => undefined)
    return () => {active = false}
  }, [selected, preset])

  async function submit(action: () => Promise<void>) {
    setError('')
    setMessage('')
    setPending(true)
    try { await action() }
    catch (problem) { setError(problem instanceof Error ? problem.message : String(problem)) }
    finally { setPending(false) }
  }

  function produce(event: FormEvent) {
    event.preventDefault()
    void submit(async () => {
      const sequence = topics.split('\n').map(value => value.trim()).filter(Boolean)
      if (sequence.length > 12) throw new Error('Use até 12 pautas por lote.')
      const payload = (sequence.length ? sequence : ['']).map((topic, index) => ({
        channel: selected, topic, idempotency: batchKey + '-' + index,
        preset: planning ? preset : undefined,
        due_at: due ? new Date(due).toISOString() : null,
      }))
      const queued = await api<{ ids: string[] }>('/production', { items: payload })
      setBatchKey(crypto.randomUUID())
      setTopics('')
      onRun(queued.ids[0])
    })
  }

  const activeRoutine = routines.find(routine => routine.channel === selected)
  return <>
    {error && <div className="error" role="alert">{error}</div>}
    {message && <p role="status" className="notice">{message}</p>}
    <div className="channel-grid">
      {channels.map(channel => <article key={channel.id} className="panel channel-card">
        <div className="palette" aria-hidden>{channel.palette.map((color, index) =>
          <span key={index} style={{ background: '#' + color }} />)}</div>
        <h2>{channel.name}</h2><p>{channel.niche}</p>
        <p>{channel.audience}</p>
        <div className="section-heading">
          <small>{channel.cadence_per_week} pautas por semana · teto US$ {(channel.monthly_micro_usd / 1e6).toFixed(2)}</small>
          <button onClick={() => {setProfile(JSON.stringify(channel, null, 2)); setSelected(channel.id)}}>Editar</button>
        </div>
      </article>)}
    </div>
    <div className="channel-grid">
      <form className="panel form" onSubmit={produce}>
        <h2>Produção em lote</h2>
        <label>Canal<select value={selected} onChange={event => setSelected(event.target.value)}>
          {channels.map(channel => <option key={channel.id} value={channel.id}>{channel.name}</option>)}
        </select></label>
        {planning && <>
          <label>Preset<select value={preset} onChange={event => setPreset(event.target.value)}>
            <option value="economy">Economy</option><option value="balanced">Balanced</option><option value="cinematic">Cinematic</option>
          </select></label>
          <p>Por vídeo · texto até US$ {(planning.estimate.textual_ceiling_micro_usd / 1e6).toFixed(2)}
            {' · '} audiovisual base US$ {(planning.estimate.audiovisual_micro_usd / 1e6).toFixed(2)}</p>
          {planning.estimate.premium_requires_approval && <small>Planos premium exigem orçamento e aprovação próprios.</small>}
          <details><summary>StyleBible · {planning.style.version}</summary>
            <p>{planning.style.composition}</p><p>{planning.style.lighting}</p>
            <p>{planning.style.rhythm}</p><p>{planning.style.sound}</p>
            <small>Provedores previstos: {planning.estimate.providers.join(', ')}</small>
          </details>
        </>}
        <label>Pautas, uma por linha<textarea rows={3} value={topics} onChange={event => setTopics(event.target.value)} /></label>
        <small>Deixe o campo vazio para descobrir uma pauta pelo feed.</small>
        <label>Agendar início (opcional)<input type="datetime-local" value={due} onChange={event => setDue(event.target.value)} /></label>
        <button className="primary" disabled={pending || !selected || (creativeSupported && !planning)}>Enfileirar produção</button>
      </form>
      <section className="panel form">
        <h2>Rotina do canal selecionado</h2>
        {activeRoutine?.enabled ? <p>Ativa a cada {activeRoutine.interval_seconds / 3600}h. Próximo horário em {new Date(activeRoutine.next_due * 1000).toLocaleString('pt-BR')}.</p> : <p>Rotina pausada.</p>}
        <label>Intervalo em horas<input type="number" value={hours} min={8} max={168} onChange={event => setHours(Number(event.target.value))} /></label>
        <div className="actions">
          <button disabled={pending || !selected || hours < 8 || hours > 168} onClick={() => void submit(async () => {
            await api('/routines/' + selected, { interval_hours: hours, enabled: true }); await reload(); setMessage('Rotina salva.')
          })}>Salvar e ativar</button>
          {Boolean(activeRoutine?.enabled) && <button disabled={pending} onClick={() => void submit(async () => {
            await api('/routines/' + selected, { interval_hours: (activeRoutine?.interval_seconds ?? 86400) / 3600, enabled: false });
            await reload(); setMessage('Rotina pausada.')
          })}>Pausar rotina</button>}
        </div>
      </section>
    </div>
    <form className="panel form" onSubmit={event => {
      event.preventDefault()
      void submit(async () => { const saved = await api<Channel>('/channels', JSON.parse(profile)); setSelected(saved.id); setProfile(''); await reload(); setMessage('Perfil salvo.') })
    }}>
      <div className="section-heading"><h2>Configuração de perfil</h2><button type="button" onClick={() => setProfile(JSON.stringify(newChannel, null, 2))}>Novo canal</button></div>
      {profile && <><label>Perfil em JSON<textarea rows={15} value={profile} onChange={event => setProfile(event.target.value)} required /></label>
        <button className="primary" disabled={pending}>Salvar perfil</button></>}
    </form>
    <section className="panel"><Spending api={api} /><h2>Experimentos</h2>
      {experiments.length === 0 && <p>Nenhum experimento registrado.</p>}
      {experiments.map(result => <article className="report" key={result.run_id}>
        <button className="row-link" onClick={() => onRun(result.run_id)}>{channels.find(c => c.id === result.channel)?.name ?? result.channel}</button>
        <p>{result.observation.source === 'synthetic' ? 'Métricas simuladas' : 'YouTube'} · {result.observation.window_days} dias · {result.cohort} vídeo(s) · {result.mean_views} visualizações médias</p>
        <p>{result.next_experiment}</p>
        <details><summary>Propostas do Director</summary><ul>{Object.entries(result.proposals).map(([key, value]) => <li key={key}>{value}</li>)}</ul></details>
      </article>)}
    </section>
  </>
}

