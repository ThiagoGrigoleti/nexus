import React, { FormEvent, useEffect, useState } from 'react'
type Api = <T>(path: string, body?: unknown) => Promise<T>
type Order = { id: string; run_id: string; scene: number; model: string; ceiling: number; state: string }
type Model = { id: string; durations: number[] }
type Spend = { orders: Order[]; models: Model[]; monthly_micro_usd: number; video_micro_usd: number }

export function Spending({api, run}: {api: Api; run?: string}) {
  const [state, setState] = useState<Spend>()
  const [actor, setActor] = useState('')
  const [error, setError] = useState('')
  const [working, setWorking] = useState(false)
  async function refresh() { setState(await api<Spend>('/audiovisual-spend')) }
  useEffect(() => { void refresh().catch(() => undefined) }, [run])
  async function act(action: () => Promise<unknown>) {
    setWorking(true); setError('')
    try { await action(); await refresh() }
    catch (problem) { setError(String(problem)) }
    finally { setWorking(false) }
  }
  function quote(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    const fields = new FormData(event.currentTarget)
    void act(() => api('/audiovisual-spend', {run_id: run, scene: Number(fields.get('scene')), model: fields.get('model'),
      seconds: Number(fields.get('seconds')), prompt: fields.get('prompt')}))
  }
  if (!state) return null
  const orders = state.orders.filter(order => !run || order.run_id === run)
  return <details className="spend-panel">
    <summary>Orçamento e aprovações audiovisuais</summary>
    <p>Teto mensal US$ {(state.monthly_micro_usd / 1e6).toFixed(2)} · US$ {(state.video_micro_usd / 1e6).toFixed(2)} por vídeo</p>
    {state.models.length === 0 && <p>Higgsfield REST sem catálogo habilitado para produção paga.</p>}
    {error && <p className="error" role="alert">{error}</p>}
    {run && state.models.length > 0 && <form onSubmit={quote} className="form">
      <label>Cena<input name="scene" type="number" min={0} max={2} defaultValue={1} required /></label>
      <label>Modelo<select name="model">{state.models.map(model => <option key={model.id} value={model.id}>{model.id}</option>)}</select></label>
      <label>Duração em segundos<input name="seconds" type="number" min={1} max={30} required /></label>
      <label>Direção para o plano sintético<textarea name="prompt" minLength={15} maxLength={1000} required rows={3} /></label>
      <button type="submit" disabled={working}>Estimar plano</button>
    </form>}
    {orders.some(order => order.state === 'quoted') && <label>Responsável<input value={actor} onChange={event => setActor(event.target.value)} /></label>}
    <ul className="events">{orders.map(order => <li key={order.id}>
      <span>{order.model} · cena {order.scene + 1} · US$ {(order.ceiling / 1e6).toFixed(4)} · {order.state}</span>
      {order.state === 'quoted' && <button disabled={!actor.trim() || working} onClick={() => void act(() =>
        api('/audiovisual-spend/' + order.id + '/approval', {actor, ceiling_micro_usd: order.ceiling}))}>Aprovar teto</button>}
    </li>)}</ul>
  </details>
}

