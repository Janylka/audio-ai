import { useState, useRef, useEffect, useCallback } from 'react'
import './App.css'

const API_BASE = '/api/v1/voice'

function App() {
  const [messages, setMessages] = useState([])
  const [isRecording, setIsRecording] = useState(false)
  const [isProcessing, setIsProcessing] = useState(false)
  const [processingStep, setProcessingStep] = useState('')
  const [timer, setTimer] = useState(0)
  const [error, setError] = useState(null)
  const [useWebSocket, setUseWebSocket] = useState(false)
  const [wsConnected, setWsConnected] = useState(false)

  const mediaRecorderRef = useRef(null)
  const audioChunksRef = useRef([])
  const timerRef = useRef(null)
  const chatEndRef = useRef(null)
  const wsRef = useRef(null)
  const wsAudioChunksRef = useRef([])

  // Auto-scroll chat
  useEffect(() => {
    chatEndRef.current?.scrollIntoView({ behavior: 'smooth' })
  }, [messages, isProcessing])

  // Clear error after 5s
  useEffect(() => {
    if (error) {
      const t = setTimeout(() => setError(null), 5000)
      return () => clearTimeout(t)
    }
  }, [error])

  // WebSocket connection
  const connectWs = useCallback(() => {
    if (wsRef.current?.readyState === WebSocket.OPEN) return

    const protocol = window.location.protocol === 'https:' ? 'wss:' : 'ws:'
    const ws = new WebSocket(`${protocol}//${window.location.host}${API_BASE}/ws`)

    ws.onopen = () => {
      setWsConnected(true)
    }

    ws.onclose = () => {
      setWsConnected(false)
      wsRef.current = null
    }

    ws.onerror = () => {
      setError('WebSocket connection failed')
      setWsConnected(false)
    }

    ws.onmessage = (event) => {
      if (event.data instanceof Blob) {
        // Binary audio chunk
        wsAudioChunksRef.current.push(event.data)
        return
      }

      try {
        const data = JSON.parse(event.data)

        if (data.type === 'transcript') {
          setMessages(prev => [...prev, { role: 'user', text: data.text }])
          setProcessingStep('Ищу мероприятия...')
        }

        if (data.type === 'response') {
          setProcessingStep('Озвучиваю ответ...')
          wsAudioChunksRef.current = []

          setMessages(prev => [...prev, { role: 'assistant', text: data.text }])
        }

        if (data.type === 'audio_end') {
          // Combine audio chunks and create URL
          if (wsAudioChunksRef.current.length > 0) {
            const audioBlob = new Blob(wsAudioChunksRef.current, { type: 'audio/mpeg' })
            const audioUrl = URL.createObjectURL(audioBlob)

            setMessages(prev => {
              const updated = [...prev]
              const lastAssistant = updated.findLastIndex(m => m.role === 'assistant')
              if (lastAssistant !== -1) {
                updated[lastAssistant] = { ...updated[lastAssistant], audioUrl }
              }
              return updated
            })

            // Auto-play
            const audio = new Audio(audioUrl)
            audio.play().catch(() => {})

            wsAudioChunksRef.current = []
          }

          setIsProcessing(false)
          setProcessingStep('')
        }

        if (data.type === 'error') {
          setError(data.detail)
          setIsProcessing(false)
          setProcessingStep('')
        }
      } catch {
        // ignore non-JSON
      }
    }

    wsRef.current = ws
  }, [])

  // Connect/disconnect WS on toggle
  useEffect(() => {
    if (useWebSocket) {
      connectWs()
    } else {
      wsRef.current?.close()
      wsRef.current = null
      setWsConnected(false)
    }
    return () => {
      wsRef.current?.close()
    }
  }, [useWebSocket, connectWs])

  // ─── Recording ───
  const startRecording = async () => {
    try {
      const stream = await navigator.mediaDevices.getUserMedia({ audio: true })
      audioChunksRef.current = []

      const mimeType = MediaRecorder.isTypeSupported('audio/webm;codecs=opus')
        ? 'audio/webm;codecs=opus'
        : 'audio/webm'

      const recorder = new MediaRecorder(stream, { mimeType })

      recorder.ondataavailable = (e) => {
        if (e.data.size > 0) {
          audioChunksRef.current.push(e.data)

          // Send chunks over WebSocket in real-time
          if (useWebSocket && wsRef.current?.readyState === WebSocket.OPEN) {
            e.data.arrayBuffer().then(buf => {
              wsRef.current?.send(buf)
            })
          }
        }
      }

      recorder.onstop = () => {
        stream.getTracks().forEach(t => t.stop())
        clearInterval(timerRef.current)
        setIsRecording(false)
        setTimer(0)

        if (useWebSocket && wsRef.current?.readyState === WebSocket.OPEN) {
          // Signal end of recording
          wsRef.current.send('END')
          setIsProcessing(true)
          setProcessingStep('Распознаю речь...')
        } else {
          // HTTP mode
          const blob = new Blob(audioChunksRef.current, { type: mimeType })
          processAudioHTTP(blob)
        }
      }

      recorder.start(250) // 250ms chunks for WS streaming
      mediaRecorderRef.current = recorder
      setIsRecording(true)
      setTimer(0)

      timerRef.current = setInterval(() => {
        setTimer(prev => prev + 1)
      }, 1000)
    } catch {
      setError('Нет доступа к микрофону. Разрешите доступ в настройках браузера.')
    }
  }

  const stopRecording = () => {
    if (mediaRecorderRef.current?.state === 'recording') {
      mediaRecorderRef.current.stop()
    }
  }

  const handleMicClick = () => {
    if (isRecording) {
      stopRecording()
    } else {
      startRecording()
    }
  }

  // ─── HTTP full pipeline ───
  const processAudioHTTP = async (blob) => {
    setIsProcessing(true)
    setProcessingStep('Распознаю речь...')

    const formData = new FormData()
    formData.append('audio', blob, 'recording.webm')

    try {
      const res = await fetch(`${API_BASE}/process`, {
        method: 'POST',
        body: formData,
      })

      if (!res.ok) {
        const errData = await res.json().catch(() => ({}))
        throw new Error(errData.detail || `Ошибка сервера (${res.status})`)
      }

      const data = await res.json()

      // Add user message (transcript)
      setMessages(prev => [...prev, { role: 'user', text: data.transcript }])

      // Add assistant response
      const audioUrl = data.audio_base64
        ? `data:audio/mpeg;base64,${data.audio_base64}`
        : null

      setMessages(prev => [...prev, {
        role: 'assistant',
        text: data.response,
        audioUrl,
      }])

      // Auto-play audio
      if (audioUrl) {
        const audio = new Audio(audioUrl)
        audio.play().catch(() => {})
      }
    } catch (err) {
      setError(err.message || 'Ошибка соединения с сервером')
    } finally {
      setIsProcessing(false)
      setProcessingStep('')
    }
  }

  // ─── Helpers ───
  const formatTime = (s) => {
    const m = String(Math.floor(s / 60)).padStart(2, '0')
    const sec = String(s % 60).padStart(2, '0')
    return `${m}:${sec}`
  }

  return (
    <div className="app">
      {/* Header */}
      <div className="header">
        <h1>Voice AI Assistant</h1>
        <p>Планировщик досуга Алматы</p>
      </div>

      {/* Chat */}
      <div className="chat-area">
        {messages.length === 0 && !isProcessing && (
          <div className="welcome">
            <div className="welcome-icon">🎙</div>
            <h2>Привет! Я помогу спланировать досуг</h2>
            <p>
              Нажмите на микрофон и спросите голосом о мероприятиях,
              кино или развлечениях в Алматы
            </p>
            <div className="suggestions">
              <span className="suggestion-chip">Куда сходить вечером?</span>
              <span className="suggestion-chip">Какие концерты сегодня?</span>
              <span className="suggestion-chip">Что в кино?</span>
            </div>
          </div>
        )}

        {messages.map((msg, i) => (
          <div key={i} className={`message ${msg.role}`}>
            <div className="message-label">
              {msg.role === 'user' ? 'Вы' : 'Ассистент'}
            </div>
            <div className="message-bubble">
              {msg.text}
            </div>
            {msg.audioUrl && (
              <div className="message-audio">
                <audio controls src={msg.audioUrl} />
              </div>
            )}
          </div>
        ))}

        {isProcessing && (
          <div className="typing-indicator">
            <div className="typing-dots">
              <span></span>
              <span></span>
              <span></span>
            </div>
            <span className="typing-text">{processingStep}</span>
          </div>
        )}

        <div ref={chatEndRef} />
      </div>

      {/* Input bar */}
      <div className="input-bar">
        <div className="mode-toggle">
          <label>
            <input
              type="checkbox"
              className="toggle-switch"
              checked={useWebSocket}
              onChange={(e) => setUseWebSocket(e.target.checked)}
              disabled={isRecording || isProcessing}
            />
            <span>WS</span>
          </label>
          {useWebSocket && (
            <span className={`status-dot ${wsConnected ? 'connected' : ''}`} />
          )}
        </div>

        {isRecording && (
          <span className="timer">{formatTime(timer)}</span>
        )}

        <button
          className={`mic-btn ${isRecording ? 'recording' : ''}`}
          onClick={handleMicClick}
          disabled={isProcessing}
          title={isRecording ? 'Остановить запись' : 'Начать запись'}
        >
          {isRecording ? '⏹' : '🎙'}
        </button>
      </div>

      {/* Error toast */}
      {error && <div className="error-toast">{error}</div>}
    </div>
  )
}

export default App
