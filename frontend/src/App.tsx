import { lazy, Suspense, useCallback, useEffect, useRef, useState, type CSSProperties, type FormEvent } from 'react'
import { AnimatePresence, motion } from 'framer-motion'
import { formatDistance, type OrderDraft, type Pharmacy, type UserLocation } from './pharmacyTypes'

const PharmacyMap = lazy(() => import('./PharmacyMap'))

type VoiceState = 'ready' | 'listening' | 'processing' | 'speaking'
type Language = 'hi' | 'en' | 'hi-en'
type Message = { role: 'user' | 'assistant'; content: string }
type PharmacyType = 'GENERIC' | 'PRIVATE' | 'ALL'

const configuredApiBaseUrl = import.meta.env.VITE_API_BASE_URL?.trim()
const API_BASE_URL = (configuredApiBaseUrl || (import.meta.env.DEV ? 'http://localhost:8000/api/v1' : '/api/v1')).replace(/\/$/, '')
const suggestions = [
  { icon: '₹', title: 'Medicine prices', prompt: 'Paracetamol ka price batao' },
  { icon: '✚', title: 'Generic alternatives', prompt: 'Generic medicines suggest karo' },
  { icon: '⌖', title: 'Nearby pharmacies', prompt: 'Mere paas Jan Aushadhi store find karo' },
]

function pharmacyPreference(text: string): Exclude<PharmacyType, 'ALL'> | null {
  const lower = text.toLowerCase()
  if (/jan\s*aushadhi|janaushadhi|pmbjk|generic|jeneric|sasti\s+generic/.test(lower)) return 'GENERIC'
  if (/private|branded|brand\s+wali|company\s+medicine/.test(lower)) return 'PRIVATE'
  return null
}

function orderIntent(text: string): boolean {
  return /\b(order|buy|purchase|mangwana|mangva|kharid|khareed|lene|chahiye)\b|order\s+(?:kar|ki)|order\s+karni/i.test(text.toLowerCase())
}

function pharmacySearchIntent(text: string): boolean {
  return /pharmacy|pharmacies|chemist|medical\s+store|medicine\s+shop|jan\s*aushadhi|janaushadhi|nearby|near\s+me|mere\s+paas|aas\s+paas|dhundh|dhundo|find\s+(?:a\s+)?(?:store|pharmacy)|store\s+find/i.test(text.toLowerCase())
}

function affirmative(text: string): boolean {
  return /^(?:haan|han|ha|yes|yeah|yep|okay|ok|sure|bilkul|ji|theek\s+hai)[.!\s]*$/i.test(text.trim())
}

function selectedOrdinal(text: string, count: number): number | null {
  const lower = text.toLowerCase()
  const groups = [
    /pehli|pahli|पहली|first|1st|number one|option one/,
    /dusri|doosri|दूसरी|second|2nd|number two|option two/,
    /teesri|तीसरी|third|3rd|number three|option three/,
  ]
  const selected = groups.findIndex((pattern) => pattern.test(lower))
  return selected >= 0 && selected < count ? selected : null
}

function makeOrderDraft(text: string, preferred: Exclude<PharmacyType, 'ALL'>): OrderDraft {
  const strength = text.match(/\b\d+(?:\.\d+)?\s*(?:mg|mcg|g)\b/i)?.[0]
  const dosageForm = text.match(/\b(tablets?|tabs?|capsules?|syrup|drops?|injection|cream|gel)\b/i)?.[0]
  const quantity = text.match(/\b\d+\s*(?:strip|strips|tablet|tablets|capsule|capsules|bottle|bottles|pack|packs)\b/i)?.[0]
  let medicineName = text
    .replace(/^(?:mujhe|please|i\s+want\s+to|i\s+would\s+like\s+to|can\s+you)\s+/i, '')
    .replace(/\b(?:order\s+karni\s+hai|order\s+karna\s+hai|mangwana\s+hai|mangva\s+do|order|buy|purchase)\b.*$/i, '')
    .replace(/\b(?:generic|jeneric|private|branded|jan\s*aushadhi|janaushadhi|pmbjk)(?:\s+wali)?\b/ig, '')
    .replace(/\s+/g, ' ')
    .trim()
  if (!medicineName) medicineName = text.trim()
  if (strength && medicineName.toLowerCase().endsWith(strength.toLowerCase())) {
    medicineName = medicineName.slice(0, -strength.length).trim()
  }
  return { medicine_name: medicineName.slice(0, 120), strength, dosage_form: dosageForm, quantity, preferred_category: preferred }
}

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
  const [userLocation, setUserLocation] = useState<UserLocation | null>(null)
  const [locationFallback, setLocationFallback] = useState(false)
  const [manualAddress, setManualAddress] = useState('')
  const [locationBusy, setLocationBusy] = useState(false)
  const [pharmacies, setPharmacies] = useState<Pharmacy[]>([])
  const [pharmacyStageActive, setPharmacyStageActive] = useState(false)
  const [pharmacyType, setPharmacyType] = useState<PharmacyType>('ALL')
  const [searchRadius, setSearchRadius] = useState(5)
  const [selectedPharmacy, setSelectedPharmacy] = useState<Pharmacy | null>(null)
  const [awaitingOrderConfirmation, setAwaitingOrderConfirmation] = useState(false)
  const [whatsappUrl, setWhatsappUrl] = useState('')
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
  const userLocationRef = useRef<UserLocation | null>(null)
  const pharmaciesRef = useRef<Pharmacy[]>([])
  const selectedPharmacyRef = useRef<Pharmacy | null>(null)
  const awaitingOrderConfirmationRef = useRef(false)
  const orderDraftRef = useRef<OrderDraft | null>(null)
  const pendingOrderTextRef = useRef('')
  const pharmacyIntentRef = useRef(false)
  const pendingLocationMessageRef = useRef('')

  useEffect(() => { selectedLanguageRef.current = selectedLanguage }, [selectedLanguage])

  const pushMessage = useCallback((message: Message) => {
    historyRef.current = [...historyRef.current, message]
    setMessages(historyRef.current)
  }, [])

  const saveLocation = useCallback((location: UserLocation | null) => {
    userLocationRef.current = location
    setUserLocation(location)
  }, [])

  const savePharmacies = useCallback((items: Pharmacy[]) => {
    pharmaciesRef.current = items
    setPharmacies(items)
  }, [])

  const saveSelectedPharmacy = useCallback((pharmacy: Pharmacy | null) => {
    selectedPharmacyRef.current = pharmacy
    setSelectedPharmacy(pharmacy)
  }, [])

  const setAwaitingConfirmation = useCallback((value: boolean) => {
    awaitingOrderConfirmationRef.current = value
    setAwaitingOrderConfirmation(value)
  }, [])

  const requestBrowserLocation = useCallback(() => new Promise<UserLocation>((resolve, reject) => {
    if (!navigator.geolocation) {
      reject(new Error('This browser does not support location. Enter a nearby address or PIN code instead.'))
      return
    }
    navigator.geolocation.getCurrentPosition(
      ({ coords }) => resolve({ latitude: coords.latitude, longitude: coords.longitude, source: 'browser' }),
      (error) => reject(new Error(error.code === error.PERMISSION_DENIED
        ? 'Location permission was denied. Enter a nearby address or PIN code to continue.'
        : 'Your location is unavailable. Enter a nearby address or PIN code to continue.')),
      { enableHighAccuracy: true, timeout: 12_000, maximumAge: 0 },
    )
  }), [])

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

  const sendConversation = useCallback(async (message: string, runId: number, location = userLocationRef.current) => {
    const controller = new AbortController()
    abortRef.current = controller
    try {
      const response = await fetch(`${API_BASE_URL}/conversation/chat`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({
          message,
          language: selectedLanguageRef.current,
          conversation_history: historyRef.current.slice(0, -1).map(({ role, content }) => ({ role, content })),
          ...(location ? { location } : {}),
          available_pharmacies: pharmaciesRef.current,
          user_confirmed_order: false,
        }),
        signal: controller.signal,
      })
      const payload = await response.json()
      if (!response.ok) throw new Error(payload.detail || 'The assistant could not process your request.')

      for (const call of payload.function_calls || []) {
        if (call.function === 'find_nearby_pharmacies') {
          setPharmacyStageActive(true)
          if (call.result?.success) {
            const results = Array.isArray(call.result.pharmacies) ? call.result.pharmacies as Pharmacy[] : []
            savePharmacies(results)
            setSearchRadius(Number(call.result.search_radius_km) || 5)
            setSelectedPharmacy(null)
            setAwaitingConfirmation(false)
            setWhatsappUrl('')
          } else if (call.result?.message) setNotice(String(call.result.message))
        }
        if (call.function === 'get_pharmacy_details' && call.result?.success && call.result.pharmacy) {
          const previous = pharmaciesRef.current.find((item) => item.pharmacy_id === call.result.pharmacy.pharmacy_id)
          saveSelectedPharmacy({ ...previous, ...call.result.pharmacy, distance_meters: call.result.pharmacy.distance_meters ?? previous?.distance_meters ?? null } as Pharmacy)
          if (orderDraftRef.current && call.result.pharmacy.phone) setAwaitingConfirmation(true)
        }
        if (call.function === 'prepare_whatsapp_order' && call.result?.whatsapp_url) setWhatsappUrl(call.result.whatsapp_url)
      }

      const answer = String(payload.response || '').trim()
      if (!answer) throw new Error('The assistant returned an empty response.')
      setLocationFallback(false)
      pendingLocationMessageRef.current = ''
      pushMessage({ role: 'assistant', content: answer })
      await speak(answer, runId)
    } catch (error) {
      if (error instanceof DOMException && error.name === 'AbortError') return
      const message = error instanceof Error ? error.message : 'MedSathi is temporarily unavailable. Please try again later.'
      setNotice(message)
      pushMessage({ role: 'assistant', content: message })
      if (sessionActiveRef.current && runId === generationRef.current) await speak(message, runId)
    } finally {
      if (abortRef.current === controller) abortRef.current = null
    }
  }, [pushMessage, savePharmacies, saveSelectedPharmacy, setAwaitingConfirmation, speak])

  const selectPharmacy = useCallback(async (item: Pharmacy, runId = generationRef.current) => {
    try {
      const response = await fetch(`${API_BASE_URL}/pharmacy/${encodeURIComponent(item.pharmacy_id)}`)
      const details = await response.json()
      if (!response.ok) throw new Error(details.detail || 'Could not verify this pharmacy with Geoapify.')
      const pharmacy = { ...item, ...details, distance_meters: details.distance_meters ?? item.distance_meters }
      saveSelectedPharmacy(pharmacy)
      setWhatsappUrl('')
      const draft = orderDraftRef.current
      const hasPhone = Boolean(pharmacy.phone)
      const detailText = [
        `${pharmacy.name}, ${pharmacy.category_label}.`,
        pharmacy.address || 'The provider did not include an address.',
        pharmacy.distance_meters === null ? 'Distance is unavailable.' : `It is ${formatDistance(pharmacy.distance_meters)} away in a straight line.`,
        hasPhone ? `Provider-supplied contact number: ${pharmacy.phone}.` : 'No provider-supplied phone number is available.',
        draft && hasPhone ? 'Would you like me to open a WhatsApp order request for you?' : draft ? 'You can choose another pharmacy or open directions; this pharmacy has no usable WhatsApp number.' : '',
      ].filter(Boolean).join(' ')
      setAwaitingConfirmation(Boolean(draft && hasPhone))
      pushMessage({ role: 'assistant', content: detailText })
      if (sessionActiveRef.current) await speak(detailText, runId)
    } catch (error) {
      const message = error instanceof Error ? error.message : 'Could not retrieve pharmacy details.'
      setNotice(message)
      if (sessionActiveRef.current) {
        pushMessage({ role: 'assistant', content: message })
        await speak(message, runId)
      }
    }
  }, [pushMessage, saveSelectedPharmacy, setAwaitingConfirmation, speak])

  const prepareWhatsApp = useCallback(async (runId: number) => {
    const selected = selectedPharmacyRef.current
    const draft = orderDraftRef.current
    if (!selected || !draft) return false
    try {
      const response = await fetch(`${API_BASE_URL}/orders/prepare-whatsapp`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ pharmacy_id: selected.pharmacy_id, ...draft, confirmed: true }),
      })
      const result = await response.json()
      if (!response.ok) throw new Error(result.detail || 'Could not prepare a WhatsApp request.')
      if (!result.ready || !result.whatsapp_url) {
        setAwaitingConfirmation(false)
        const message = result.message || 'This pharmacy has no provider-supplied WhatsApp-compatible number. Choose another pharmacy or directions.'
        pushMessage({ role: 'assistant', content: message })
        await speak(message, runId)
        return true
      }
      setWhatsappUrl(result.whatsapp_url)
      setAwaitingConfirmation(false)
      const message = 'The WhatsApp chat is ready with your order request. Review the details and press Send yourself.'
      pushMessage({ role: 'assistant', content: message })
      const opened = window.open(result.whatsapp_url, '_blank')
      if (opened) opened.opener = null
      else {
        setNotice('Opening WhatsApp with a prefilled draft. Review the message and press Send yourself.')
        window.location.assign(result.whatsapp_url)
      }
      await speak(message, runId)
      return true
    } catch (error) {
      const message = error instanceof Error ? error.message : 'Could not prepare a WhatsApp request.'
      setNotice(message)
      pushMessage({ role: 'assistant', content: message })
      await speak(message, runId)
      return true
    }
  }, [pushMessage, setAwaitingConfirmation, speak])

  const searchAtRadius = useCallback(async (radiusKm: number) => {
    const location = userLocationRef.current
    if (!location) return
    setLocationBusy(true)
    try {
      const response = await fetch(`${API_BASE_URL}/location/nearby`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ ...location, pharmacy_type: pharmacyType, radius_km: radiusKm }),
      })
      const data = await response.json()
      if (!response.ok) throw new Error(data.detail || 'Could not search nearby pharmacies.')
      savePharmacies(data.pharmacies || [])
      setSearchRadius(data.search_radius_km || radiusKm)
      setNotice(data.pharmacies?.length ? '' : 'No matching pharmacies were found in this area. Try another location or category.')
    } catch (error) {
      setNotice(error instanceof Error ? error.message : 'Could not search nearby pharmacies.')
    } finally {
      setLocationBusy(false)
    }
  }, [pharmacyType, savePharmacies])

  const submitManualLocation = async (event: FormEvent<HTMLFormElement>) => {
    event.preventDefault()
    if (manualAddress.trim().length < 3) return
    setLocationBusy(true)
    setNotice('')
    try {
      const response = await fetch(`${API_BASE_URL}/location/geocode`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ address: manualAddress.trim() }),
      })
      const result = await response.json()
      if (!response.ok) throw new Error(result.detail || 'Could not find that address. Try a nearby landmark or PIN code.')
      const location: UserLocation = {
        latitude: result.latitude,
        longitude: result.longitude,
        source: 'manual',
        formatted_address: result.formatted_address,
      }
      saveLocation(location)
      setLocationFallback(false)
      setManualAddress('')
      const pending = pendingLocationMessageRef.current
      if (pending) await sendConversation(pending, generationRef.current, location)
      else setNotice(`Using ${location.formatted_address}`)
    } catch (error) {
      setNotice(error instanceof Error ? error.message : 'Could not look up that address.')
    } finally {
      setLocationBusy(false)
    }
  }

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

      if (awaitingOrderConfirmationRef.current && affirmative(recognized)) {
        await prepareWhatsApp(runId)
        return
      }
      if (awaitingOrderConfirmationRef.current && /^(?:no|nope|nah|nahi|mat|not now)[.!\s]*$/i.test(recognized.trim())) {
        setAwaitingConfirmation(false)
        const response = 'The WhatsApp request was not prepared. You can choose another pharmacy or open directions.'
        pushMessage({ role: 'assistant', content: response })
        await speak(response, runId)
        return
      }
      const ordinal = selectedOrdinal(recognized, pharmaciesRef.current.length)
      if (ordinal !== null && pharmaciesRef.current[ordinal]) {
        await selectPharmacy(pharmaciesRef.current[ordinal], runId)
        return
      }

      const preference = pharmacyPreference(recognized)
      const isOrder = orderIntent(recognized)
      const directSearch = pharmacySearchIntent(recognized) && !isOrder
      if (isOrder) {
        pharmacyIntentRef.current = true
        pendingOrderTextRef.current = recognized
      }
      if (directSearch) pharmacyIntentRef.current = true
      if (preference) {
        setPharmacyType(preference)
        if (isOrder && !pendingOrderTextRef.current) pendingOrderTextRef.current = recognized
        if (pharmacyIntentRef.current && pendingOrderTextRef.current) {
          orderDraftRef.current = makeOrderDraft(pendingOrderTextRef.current, preference)
        }
      }

      const needsLocation = (isOrder && Boolean(preference))
        || (pharmacyIntentRef.current && Boolean(preference) && !isOrder && !directSearch)
        || directSearch
      let location = userLocationRef.current
      if (needsLocation) setPharmacyStageActive(true)
      if (needsLocation && !location) {
        try {
          location = await requestBrowserLocation()
          saveLocation(location)
          setLocationFallback(false)
        } catch (error) {
          pendingLocationMessageRef.current = recognized
          setLocationFallback(true)
          setNotice(error instanceof Error ? error.message : 'Location is unavailable. Enter a nearby address or PIN code to continue.')
          await startListening()
          return
        }
      }
      await sendConversation(recognized, runId, location)
    } catch (error) {
      if (error instanceof DOMException && error.name === 'AbortError') return
      setNotice(error instanceof Error ? error.message : 'The voice request failed. Please try again.')
      if (sessionActiveRef.current && runId === generationRef.current) await startListening()
    } finally {
      if (abortRef.current === controller) abortRef.current = null
    }
  }, [prepareWhatsApp, pushMessage, requestBrowserLocation, saveLocation, selectPharmacy, sendConversation, setAwaitingConfirmation, setPharmacyType, speak, startListening])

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
    saveLocation(null)
    savePharmacies([])
    setPharmacyStageActive(false)
    saveSelectedPharmacy(null)
    orderDraftRef.current = null
    pendingOrderTextRef.current = ''
    pharmacyIntentRef.current = false
    pendingLocationMessageRef.current = ''
    setLocationFallback(false)
    setAwaitingConfirmation(false)
    setWhatsappUrl('')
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

          {locationFallback && <section className="location-fallback" aria-labelledby="manual-location-title">
            <div className="pharmacy-section-heading"><span className="pharmacy-heading-icon">⌖</span><div><strong id="manual-location-title">Share a nearby location</strong><small>Browser location wasn’t available. Enter an address, landmark or PIN code instead.</small></div></div>
            <form className="manual-location-form" onSubmit={submitManualLocation}>
              <label htmlFor="manual-location">Nearby address or PIN code</label>
              <div className="manual-location-controls"><input id="manual-location" value={manualAddress} onChange={(event) => setManualAddress(event.target.value)} placeholder="e.g. Connaught Place, New Delhi" autoComplete="street-address" /><button type="submit" disabled={locationBusy || manualAddress.trim().length < 3}>{locationBusy ? 'Looking…' : 'Use this location'}</button></div>
              <small>We’ll use the location only after you submit it. It is not saved to your profile.</small>
            </form>
          </section>}

          <section className="suggestions">
            <div className="section-heading"><span>NOT SURE WHERE TO START?</span><small>TRY ASKING</small></div>
            <div className="suggestion-list">{suggestions.map((item) => <div className="suggestion-card" key={item.title}><span className="suggestion-icon">{item.icon}</span><span className="suggestion-text"><strong>{item.title}</strong><small>{item.prompt}</small></span><span className="suggestion-arrow">↗</span></div>)}</div>
          </section>

          {pharmacyStageActive && <section className="pharmacy-discovery" aria-labelledby="pharmacy-results-title">
            <div className="pharmacy-section-heading"><span className="pharmacy-heading-icon">⌖</span><div><strong id="pharmacy-results-title">Nearby pharmacies</strong><small>{userLocation?.formatted_address || (userLocation?.source === 'browser' ? 'Using your browser-shared location' : 'Waiting for a permitted location')}</small></div></div>
            {userLocation && <div className="pharmacy-map-toolbar"><span>{pharmacies.length ? `${pharmacies.length} provider result${pharmacies.length === 1 ? '' : 's'} · within ${searchRadius} km` : 'Results are shown only when Geoapify returns them.'}</span><div><button type="button" onClick={() => void searchAtRadius(5)} disabled={locationBusy}>{locationBusy ? 'Searching…' : '5 km'}</button><button type="button" onClick={() => void searchAtRadius(10)} disabled={locationBusy}>{locationBusy ? 'Searching…' : '10 km'}</button></div></div>}
            {userLocation && pharmacies.length > 0 && <Suspense fallback={<div className="pharmacy-map-loading">Loading map…</div>}><PharmacyMap location={userLocation} pharmacies={pharmacies} selectedId={selectedPharmacy?.pharmacy_id} onSelect={(pharmacy) => void selectPharmacy(pharmacy)} /></Suspense>}
            {pharmacies.length > 0 ? <div className="pharmacy-results-list">{pharmacies.map((pharmacy, index) => <article className={`pharmacy-result ${selectedPharmacy?.pharmacy_id === pharmacy.pharmacy_id ? 'selected' : ''}`} key={pharmacy.pharmacy_id}>
              <button className="pharmacy-result-main" type="button" onClick={() => void selectPharmacy(pharmacy)}><span className={`pharmacy-number ${pharmacy.category === 'PRIVATE' ? 'private' : 'generic'}`}>{index + 1}</span><span><strong>{pharmacy.name}</strong><small>{pharmacy.category_label} · {formatDistance(pharmacy.distance_meters)}</small><small>{pharmacy.address || 'Address not provided by the map provider'}</small></span></button>
              <div className="pharmacy-result-actions"><button type="button" onClick={() => void selectPharmacy(pharmacy)}>Details</button><a href={pharmacy.directions_url} target="_blank" rel="noreferrer">Directions</a>{pharmacy.phone && <a href={`tel:${pharmacy.phone.replace(/[^\d+]/g, '')}`}>Call</a>}</div>
            </article>)}</div> : userLocation && <div className="pharmacy-empty-state">No provider results are loaded yet. Try another search radius or location.</div>}
            {selectedPharmacy && <article className="selected-pharmacy-card" aria-live="polite">
              <div><span className={`pharmacy-type-pill ${selectedPharmacy.category === 'PRIVATE' ? 'private' : 'generic'}`}>{selectedPharmacy.category_label}</span><h3>{selectedPharmacy.name}</h3><p>{selectedPharmacy.address || 'Address not provided by the map provider'}</p><p>{formatDistance(selectedPharmacy.distance_meters)} · {selectedPharmacy.source}</p>{selectedPharmacy.phone ? <p>Provider-supplied phone: {selectedPharmacy.phone}</p> : <p>No provider-supplied phone number. You can still view directions.</p>}</div>
              <div className="selected-pharmacy-actions"><a className="secondary-action" href={selectedPharmacy.directions_url} target="_blank" rel="noreferrer">Open directions</a>{selectedPharmacy.phone && <a className="secondary-action" href={`tel:${selectedPharmacy.phone.replace(/[^\d+]/g, '')}`}>Call pharmacy</a>}{awaitingOrderConfirmation && <small>Say “haan” to prepare the WhatsApp request. No message is sent automatically.</small>}{whatsappUrl && <a className="whatsapp-action" href={whatsappUrl} target="_blank" rel="noreferrer">Open WhatsApp</a>}</div>
            </article>}
          </section>}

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
