import { useCallback, useEffect, useRef, useState, type CSSProperties } from 'react'
import { AnimatePresence, motion } from 'framer-motion'

type VoiceState = 'ready' | 'listening' | 'processing' | 'speaking'
type Language = 'hi' | 'en' | 'hi-en'
type Message = { role: 'user' | 'assistant'; content: string }

const API_BASE_URL = (import.meta.env.VITE_API_BASE_URL || 'http://localhost:8000/api/v1').replace(/\/$/, '')
const suggestions = [
  { icon: '₹', title: 'Medicine prices', prompt: 'Paracetamol ka price batao' },
  { icon: '✚', title: 'Generic alternatives', prompt: 'Generic medicines suggest karo' },
  { icon: '⌖', title: 'Nearby pharmacies', prompt: 'Mere paas Jan Aushadhi store find karo' },
]

function MicIcon() {
  return <svg viewBox="0 0 24 24" aria-hidden="true"><rect x="9" y="2.5" width="6" height="12" rx="3" /><path d="M5.5 11.5a6.5 6.5 0 0 0 13 0M12 18v3.5M8.5 21.5h7" /></svg>
}

function App() {
  const [voiceState, setVoiceState] = useState<VoiceState>('ready')
  const [selectedLanguage, setSelectedLanguage] = useState<Language>('hi')
  const [transcript, setTranscript] = useState('')
  const [messages, setMessages] = useState<Message[]>([])
  const [notice, setNotice] = useState('')
  const [sessionActive, setSessionActive] = useState(false)
  const [showSettings, setShowSettings] = useState(false)
  const sessionActiveRef = useRef(false)
  const historyRef = useRef<Message[]>([])
  const recorderRef = useRef<MediaRecorder | null>(null)
  const streamRef = useRef<MediaStream | null>(null)
  const audioContextRef = useRef<AudioContext | null>(null)
  const animationFrameRef = useRef<number | null>(null)
  const audioRef = useRef<HTMLAudioElement | null>(null)
  const abortRef = useRef<AbortController | null>(null)
  const processAudioRef = useRef<((blob: Blob, mimeType: string, runId: number) => Promise<void>) | null>(null)
  const speechDetectedRef = useRef(false)
  const silenceStartedRef = useRef<number | null>(null)
  const recordingStartedRef = useRef(0)
  const generationRef = useRef(0)
  const selectedLanguageRef = useRef(selectedLanguage)

  useEffect(() => { selectedLanguageRef.current = selectedLanguage }, [selectedLanguage])

  const pushMessage = useCallback((message: Message) => {
    historyRef.current = [...historyRef.current, message]
    setMessages(historyRef.current)
  }, [])

  const stopRecording = useCallback((submit: boolean) => {
    if (animationFrameRef.current !== null) cancelAnimationFrame(animationFrameRef.current)
    animationFrameRef.current = null
    const recorder = recorderRef.current
    recorderRef.current = null
    if (recorder && recorder.state !== 'inactive') {
      if (!submit) recorder.onstop = null
      recorder.stop()
    }
    streamRef.current?.getTracks().forEach((track) => track.stop())
    streamRef.current = null
    const context = audioContextRef.current
    audioContextRef.current = null
    if (context && context.state !== 'closed') void context.close()
  }, [])

  const endSession = useCallback((message = 'Voice session ended.') => {
    generationRef.current += 1
    sessionActiveRef.current = false
    setSessionActive(false)
    abortRef.current?.abort()
    abortRef.current = null
    stopRecording(false)
    if (audioRef.current) {
      audioRef.current.pause()
      audioRef.current.removeAttribute('src')
      audioRef.current = null
    }
    setVoiceState('ready')
    setNotice(message)
  }, [stopRecording])

  const startListening = useCallback(async () => {
    if (!sessionActiveRef.current) return
    const runId = generationRef.current
    setNotice('')
    try {
      if (!navigator.mediaDevices?.getUserMedia || !window.MediaRecorder) {
        throw new Error('This browser does not support microphone audio capture. Try a current version of Chrome or Edge.')
      }
      const stream = await navigator.mediaDevices.getUserMedia({ audio: { echoCancellation: true, noiseSuppression: true, autoGainControl: true } })
      if (!sessionActiveRef.current || runId !== generationRef.current) {
        stream.getTracks().forEach((track) => track.stop())
        return
      }
      streamRef.current = stream
      const context = new AudioContext()
      audioContextRef.current = context
      await context.resume()
      const source = context.createMediaStreamSource(stream)
      const analyser = context.createAnalyser()
      analyser.fftSize = 1024
      source.connect(analyser)

      const mimeType = MediaRecorder.isTypeSupported('audio/webm;codecs=opus') ? 'audio/webm;codecs=opus' : undefined
      const recorder = new MediaRecorder(stream, mimeType ? { mimeType } : undefined)
      const chunks: BlobPart[] = []
      recorderRef.current = recorder
      speechDetectedRef.current = false
      silenceStartedRef.current = null
      recordingStartedRef.current = performance.now()
      recorder.ondataavailable = (event) => { if (event.data.size > 0) chunks.push(event.data) }
      recorder.onerror = () => {
        stopRecording(false)
        if (sessionActiveRef.current) {
          setNotice('Microphone recording failed. Please check your microphone and try again.')
          setVoiceState('ready')
          sessionActiveRef.current = false
          setSessionActive(false)
        }
      }
      recorder.onstop = () => {
        const blob = new Blob(chunks, { type: recorder.mimeType || 'audio/webm' })
        if (sessionActiveRef.current && runId === generationRef.current && processAudioRef.current) {
          void processAudioRef.current(blob, recorder.mimeType || blob.type, runId)
        }
      }
      recorder.start(250)
      setVoiceState('listening')

      const samples = new Float32Array(analyser.fftSize)
      const monitor = () => {
        if (recorderRef.current !== recorder || recorder.state !== 'recording') return
        analyser.getFloatTimeDomainData(samples)
        let energy = 0
        for (const sample of samples) energy += sample * sample
        const rms = Math.sqrt(energy / samples.length)
        const now = performance.now()
        if (rms > 0.025) {
          speechDetectedRef.current = true
          silenceStartedRef.current = null
        } else if (speechDetectedRef.current) {
          silenceStartedRef.current ??= now
          if (now - silenceStartedRef.current > 1100 || now - recordingStartedRef.current > 15000) {
            setVoiceState('processing')
            stopRecording(true)
            return
          }
        }
        if (now - recordingStartedRef.current > 15000) {
          setVoiceState('processing')
          stopRecording(true)
          return
        }
        animationFrameRef.current = requestAnimationFrame(monitor)
      }
      animationFrameRef.current = requestAnimationFrame(monitor)
    } catch (error) {
      const denied = error instanceof DOMException && error.name === 'NotAllowedError'
      setNotice(denied ? 'Microphone permission was denied. Allow microphone access in your browser settings and try again.' : error instanceof Error ? error.message : 'Could not start microphone capture.')
      sessionActiveRef.current = false
      setSessionActive(false)
      stopRecording(false)
      setVoiceState('ready')
    }
  }, [stopRecording])

  const speak = useCallback(async (text: string, runId: number, endAfterPlayback = false) => {
    setVoiceState('speaking')
    try {
      const response = await fetch(`${API_BASE_URL}/voice/synthesize`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ text, language: selectedLanguageRef.current }),
        signal: abortRef.current?.signal,
      })
      const payload = await response.json()
      if (!response.ok || !payload.audio_base64) throw new Error(payload.detail || payload.error || 'Speech synthesis failed.')
      if (!sessionActiveRef.current || runId !== generationRef.current) return
      const audio = new Audio(`data:audio/mpeg;base64,${payload.audio_base64}`)
      audioRef.current = audio
      await new Promise<void>((resolve, reject) => {
        audio.onended = () => resolve()
        audio.onpause = () => resolve()
        audio.onerror = () => reject(new Error('Audio playback failed.'))
        void audio.play().catch(reject)
      })
      if (audioRef.current === audio) audioRef.current = null
      if (!sessionActiveRef.current || runId !== generationRef.current) return
      if (endAfterPlayback) endSession()
      else await startListening()
    } catch (error) {
      if (error instanceof DOMException && error.name === 'AbortError') return
      setNotice(error instanceof Error ? error.message : 'Could not play the assistant response.')
      if (sessionActiveRef.current && runId === generationRef.current) {
        if (endAfterPlayback) endSession('Voice session ended.')
        else await startListening()
      }
    }
  }, [endSession, startListening])

  const processAudio = useCallback(async (blob: Blob, mimeType: string, runId: number) => {
    if (blob.size < 1000) {
      if (sessionActiveRef.current && runId === generationRef.current) {
        setNotice('I did not catch that. Please speak a little closer to the microphone.')
        await startListening()
      }
      return
    }
    const controller = new AbortController()
    abortRef.current = controller
    try {
      const audioData = await blobToBase64(blob)
      const sttResponse = await fetch(`${API_BASE_URL}/voice/transcribe`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ audio_data: audioData, mime_type: mimeType.split(';')[0], language: selectedLanguageRef.current }),
        signal: controller.signal,
      })
      const sttPayload = await sttResponse.json()
      if (!sttResponse.ok) throw new Error(sttPayload.detail || 'Speech recognition failed.')
      const recognized = String(sttPayload.transcript || '').trim()
      if (!recognized) throw new Error('I did not catch any speech. Please try again.')
      setTranscript(recognized)
      pushMessage({ role: 'user', content: recognized })
      const shouldEnd = /\b(stop|end (the )?session|goodbye|exit)\b|बंद कर|बस करो|रुक जाओ|रोक दो|बातचीत खत्म/i.test(recognized)
      if (shouldEnd) {
        const acknowledgment = 'The voice session is ending.'
        pushMessage({ role: 'assistant', content: acknowledgment })
        await speak(acknowledgment, runId, true)
        return
      }

      const priorHistory = historyRef.current.slice(0, -1)
      if (priorHistory.at(-1)?.role === 'user') priorHistory.pop()
      const chatResponse = await fetch(`${API_BASE_URL}/conversation/chat`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({
          message: recognized,
          language: selectedLanguageRef.current,
          conversation_history: priorHistory.map(({ role, content }) => ({ role, content })),
        }),
        signal: controller.signal,
      })
      const chatPayload = await chatResponse.json()
      if (!chatResponse.ok) throw new Error(chatPayload.detail || 'The assistant could not process your request.')
      const answer = String(chatPayload.response || '').trim()
      if (!answer) throw new Error('The assistant returned an empty response.')
      pushMessage({ role: 'assistant', content: answer })
      await speak(answer, runId)
    } catch (error) {
      if (error instanceof DOMException && error.name === 'AbortError') return
      setNotice(error instanceof Error ? error.message : 'The voice request failed. Please try again.')
      if (sessionActiveRef.current && runId === generationRef.current) await startListening()
    } finally {
      if (abortRef.current === controller) abortRef.current = null
    }
  }, [pushMessage, speak, startListening])

  useEffect(() => { processAudioRef.current = processAudio }, [processAudio])

  const handleMic = async () => {
    if (voiceState === 'speaking' && sessionActiveRef.current) {
      generationRef.current += 1
      audioRef.current?.pause()
      audioRef.current = null
      await startListening()
      return
    }
    if (sessionActiveRef.current) {
      endSession()
      return
    }
    historyRef.current = []
    setMessages([])
    setTranscript('')
    setNotice('')
    generationRef.current += 1
    sessionActiveRef.current = true
    setSessionActive(true)
    await startListening()
  }

  useEffect(() => {
    const onOffline = () => {
      sessionActiveRef.current = false
      setSessionActive(false)
      abortRef.current?.abort()
      stopRecording(false)
      setVoiceState('ready')
      setNotice('Network disconnected. Reconnect, then tap the microphone to continue.')
    }
    const onOnline = () => setNotice('')
    window.addEventListener('offline', onOffline)
    window.addEventListener('online', onOnline)
    return () => {
      window.removeEventListener('offline', onOffline)
      window.removeEventListener('online', onOnline)
      generationRef.current += 1
      sessionActiveRef.current = false
      abortRef.current?.abort()
      stopRecording(false)
      audioRef.current?.pause()
    }
  }, [stopRecording])

  const status = {
    ready: sessionActive ? 'Session ended' : 'Ready when you are',
    listening: 'I’m listening…',
    processing: 'Understanding your request…',
    speaking: 'MedSathi is speaking…',
  }[voiceState]

  return (
    <main className="page-shell">
      <section className="app-frame" aria-label="MedSathi voice assistant">
        <header className="topbar">
          <a className="brand" href="/" aria-label="MedSathi home">
            <span className="brand-mark"><svg viewBox="0 0 24 24" aria-hidden="true"><path d="M12 3v18M3 12h18" /><path d="M7 7h10v10H7z" opacity=".25" /></svg></span>
            <span className="brand-copy"><strong>MedSathi</strong><small>YOUR HEALTH COMPANION</small></span>
          </a>
          <div className="header-actions">
            <label className="language-select" aria-label="Choose language">
              <span className="globe-icon">◎</span>
              <select value={selectedLanguage} onChange={(e) => setSelectedLanguage(e.target.value as Language)}>
                <option value="hi">हिन्दी</option><option value="en">English</option><option value="hi-en">Hinglish</option>
              </select><span className="chevron">⌄</span>
            </label>
            <button className="icon-button" onClick={() => setShowSettings((v) => !v)} aria-label="Settings"><svg viewBox="0 0 24 24" aria-hidden="true"><circle cx="12" cy="12" r="3" /><path d="M19.4 15a1.7 1.7 0 0 0 .3 1.9l.1.1-1.8 1.8-.1-.1a1.7 1.7 0 0 0-1.9-.3 1.7 1.7 0 0 0-1 1.5v.2h-2.6v-.2a1.7 1.7 0 0 0-1-1.5 1.7 1.7 0 0 0-1.9.3l-.1.1-1.8-1.8.1-.1a1.7 1.7 0 0 0 .3-1.9 1.7 1.7 0 0 0-1.5-1H6.2v-2.6h.2a1.7 1.7 0 0 0 1.5-1 1.7 1.7 0 0 0-.3-1.9l-.1-.1 1.8-1.8.1.1a1.7 1.7 0 0 0 1.9.3 1.7 1.7 0 0 0 1-1.5v-.2h2.6v.2a1.7 1.7 0 0 0 1 1.5 1.7 1.7 0 0 0 1.9.3l.1-.1 1.8 1.8-.1.1a1.7 1.7 0 0 0-.3 1.9 1.7 1.7 0 0 0 1.5 1h.2v2.6h-.2a1.7 1.7 0 0 0-1.5 1Z" /></svg></button>
          </div>
        </header>

        <div className="screen-content">
          <section className="intro">
            <span className="eyebrow"><span className="eyebrow-dot" /> YOUR PERSONAL HEALTH ASSISTANT</span>
            <h1>Healthcare starts<br /><em>with a conversation.</em></h1>
            <p>Ask about medicines, compare prices and find nearby pharmacies — just by speaking.</p>
          </section>

          <section className={`voice-panel ${voiceState}`} aria-live="polite">
            <div className="voice-orbit">
              <AnimatePresence>{voiceState === 'listening' && [0, 1, 2].map((ring) => <motion.span className="pulse-ring" key={ring} initial={{ opacity: .55, scale: .85 }} animate={{ opacity: 0, scale: 1.65 }} exit={{ opacity: 0 }} transition={{ duration: 2.1, repeat: Infinity, delay: ring * .55 }} />)}</AnimatePresence>
              <motion.button className="mic-button" onClick={handleMic} whileTap={{ scale: .95 }} animate={voiceState === 'listening' ? { scale: [1, 1.045, 1] } : { scale: 1 }} transition={{ duration: 1.3, repeat: voiceState === 'listening' ? Infinity : 0 }} aria-label={voiceState === 'speaking' ? 'Interrupt MedSathi' : sessionActive ? 'End voice session' : 'Start voice session'}>
                <MicIcon />
              </motion.button>
            </div>
            <div className="voice-status"><span className={`status-indicator ${voiceState}`} /><strong>{status}</strong></div>
            <p className="voice-hint">{sessionActive ? voiceState === 'speaking' ? 'Tap to interrupt. Say “stop listening” to end.' : 'Speak naturally. Tap the microphone to end the session.' : 'Tap once to start a continuous voice conversation'}</p>
            <div className="waveform" aria-hidden="true">{Array.from({ length: 25 }, (_, i) => <span key={i} style={{ '--bar': `${8 + ((i * 17) % 23)}px` } as CSSProperties} />)}</div>
            {transcript && <div className="transcript"><small>LAST RECOGNIZED SPEECH</small><span>{transcript}</span></div>}
            {notice && <p className="voice-notice" role="alert">{notice}</p>}
          </section>

          <section className="suggestions">
            <div className="section-heading"><span>NOT SURE WHERE TO START?</span><small>TRY ASKING</small></div>
            <div className="suggestion-list">{suggestions.map((item) => <div className="suggestion-card" key={item.title}><span className="suggestion-icon">{item.icon}</span><span className="suggestion-text"><strong>{item.title}</strong><small>{item.prompt}</small></span><span className="suggestion-arrow">↗</span></div>)}</div>
          </section>

          <section className="conversation">
            <div className="conversation-title"><span>Conversation</span><span className={`session-pill ${sessionActive ? 'active' : ''}`}><i />{sessionActive ? 'VOICE SESSION ACTIVE' : messages.length ? 'SESSION COMPLETE' : 'NEW SESSION'}</span></div>
            {messages.length ? <div className="conversation-messages">{messages.map((message, index) => <article key={`${index}-${message.role}`} className={`message ${message.role}`}><small>{message.role === 'user' ? 'YOU' : 'MEDSATHI'}</small><span>{message.content}</span></article>)}</div> : <div className="conversation-empty"><span className="conversation-icon"><svg viewBox="0 0 24 24" aria-hidden="true"><path d="M5 5.5h14v10H10l-5 3v-13Z" /><path d="M8.5 9h7M8.5 12h4" /></svg></span><span>Your conversation will appear here.</span></div>}
          </section>
        </div>

        <footer className="app-footer"><div className="language-line"><span>हिन्दी</span><b>·</b><span>English</span><b>·</b><span>Hinglish</span></div><div className="privacy-line"><span className="shield">✓</span> Your conversations are private</div></footer>
        <AnimatePresence>{showSettings && <motion.div className="settings-popover" initial={{ opacity: 0, y: 6 }} animate={{ opacity: 1, y: 0 }} exit={{ opacity: 0, y: 6 }}><strong>Preferences</strong><p>Choose the language you’d like MedSathi to speak.</p><div className="settings-options">{(['hi', 'en', 'hi-en'] as Language[]).map((lang) => <button key={lang} className={selectedLanguage === lang ? 'selected' : ''} onClick={() => { setSelectedLanguage(lang); setShowSettings(false) }}>{lang === 'hi' ? 'हिन्दी' : lang === 'en' ? 'English' : 'Hinglish'}</button>)}</div></motion.div>}</AnimatePresence>
      </section>
    </main>
  )
}

async function blobToBase64(blob: Blob): Promise<string> {
  return new Promise((resolve, reject) => {
    const reader = new FileReader()
    reader.onloadend = () => {
      const dataUrl = String(reader.result || '')
      const comma = dataUrl.indexOf(',')
      if (comma < 0) reject(new Error('Could not read the microphone recording.'))
      else resolve(dataUrl.slice(comma + 1))
    }
    reader.onerror = () => reject(new Error('Could not read the microphone recording.'))
    reader.readAsDataURL(blob)
  })
}

export default App
