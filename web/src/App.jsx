import React, { useEffect, useState, useRef } from 'react'

export default function App() {
  const [status, setStatus] = useState('disconnected')
  const [logs, setLogs] = useState([])
  const [transcripts, setTranscripts] = useState([])
  const wsRef = useRef(null)

  useEffect(() => {
    const ws = new WebSocket('ws://localhost:5000/ui')
    wsRef.current = ws

    ws.onopen = () => setStatus('connected')
    ws.onclose = () => setStatus('closed')
    ws.onerror = () => setStatus('error')

    ws.onmessage = (e) => {
      try {
        const data = JSON.parse(e.data)
        if (data.type === 'deepgram' || data.type === 'agent_event') {
          setTranscripts((t) => [data].concat(t).slice(0, 200))
        } else if (data.type === 'log' || data.type === 'twilio' || data.type === 'status' || data.type === 'error') {
          setLogs((l) => [data].concat(l).slice(0, 500))
        } else if (data.type === 'config') {
          setLogs((l) => [{ type: 'info', message: 'config received' }, ...l])
        }
      } catch (err) {
        console.error('Invalid message', err)
      }
    }

    return () => ws.close()
  }, [])

  const getConfig = () => {
    wsRef.current && wsRef.current.send(JSON.stringify({ action: 'get_config' }))
  }

  const updateConfig = () => {
    const cfg = { /* put updated config here */ }
    wsRef.current && wsRef.current.send(JSON.stringify({ action: 'update_config', config: cfg }))
  }

  return (
    <div className="app">
      <header>
        <h1>Voice Agents UI</h1>
        <div className="status">Status: <strong>{status}</strong></div>
        <div className="controls">
          <button onClick={getConfig}>Get config</button>
          <button onClick={updateConfig}>Update config</button>
        </div>
      </header>

      <main>
        <section className="left">
          <h2>Transcripts</h2>
          <div className="list">
            {transcripts.map((t, i) => (
              <div key={i} className="item">
                <pre>{JSON.stringify(t, null, 2)}</pre>
              </div>
            ))}
          </div>
        </section>

        <section className="right">
          <h2>Logs</h2>
          <div className="list">
            {logs.map((l, i) => (
              <div key={i} className="item small">
                <pre>{JSON.stringify(l)}</pre>
              </div>
            ))}
          </div>
        </section>
      </main>

    </div>
  )
}
