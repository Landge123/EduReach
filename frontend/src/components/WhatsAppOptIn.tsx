import { useEffect, useState } from 'react'
import { api } from '../lib/api'

interface Channel {
  id: string
  name: string
  channel_type: string
  is_active: boolean
}

export default function WhatsAppOptIn({ value, onChange }: {
  value: string
  onChange: (id: string) => void
}) {
  const [channels, setChannels] = useState<Channel[] | null>(null)
  const [failed, setFailed] = useState(false)
  useEffect(() => {
    const controller = new AbortController()
    api.get<Channel[]>('/api/v1/channels/', { signal: controller.signal }).then(({ data }) => {
      if (controller.signal.aborted) return
      const active = data.filter(c => c.is_active && c.channel_type.toLowerCase() === 'whatsapp')
      setChannels(active)
      onChange(active.length === 1 ? active[0].id : '')
    }).catch(() => {
      if (!controller.signal.aborted) {
        onChange('')
        setFailed(true)
      }
    })
    return () => controller.abort()
  }, [onChange])

  if (failed) return <p role="alert">Could not load WhatsApp channels. Saving will skip consent.</p>
  if (!channels) return <p>Loading WhatsApp channels…</p>
  if (!channels.length) return <p className="form-hint">No active WhatsApp channel. Consent will be skipped.</p>
  return (
    <label>WhatsApp opt-in
      <select value={value} onChange={event => onChange(event.target.value)}>
        <option value="">Skip consent</option>
        {channels.map(c => <option key={c.id} value={c.id}>Record opt-in for {c.name}</option>)}
      </select>
      {value && <span className="form-hint">By saving, I confirm that each new phone contact already opted in to WhatsApp messages from this channel.</span>}
    </label>
  )
}
