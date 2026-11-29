# MedSathi — Your Voice & Multimodal AI Healthcare Agent

A premium voice-first AI healthcare agent designed for India. Speak naturally in Hindi, English, or Hinglish to find affordable medicines and make informed healthcare decisions.

## Vision

MedSathi enables users to tap one microphone button, speak naturally, and complete healthcare-related tasks through conversation without touching the screen again.

## Tech Stack

### Frontend
- React 19
- Vite
- TypeScript
- Tailwind CSS
- Framer Motion

### Backend
- Python 3.11+
- FastAPI
- Pydantic
- PostgreSQL
- SQLAlchemy

### AI & Services
- Gemini API (function/tool calling)
- ElevenLabs (text-to-speech)
- Speech-to-text integration
- Geoapify/Google Maps (pharmacy discovery)
- WhatsApp Business Cloud API (ordering)
- Meko (contextual memory layer)

## Project Structure

```
medsathi/
├── frontend/          # React + Vite frontend
├── backend/           # FastAPI backend
│   ├── app/
│   │   ├── api/       # API endpoints
│   │   ├── core/      # Configuration & database
│   │   ├── models/    # Database models
│   │   ├── schemas/   # Pydantic schemas
│   │   └── services/  # Business logic
│   ├── data/          # Medicine catalogue CSV
│   └── tests/         # Unit tests
├── docs/              # Documentation
├── docker-compose.yml # Docker setup
└── .env.example       # Environment variables template
```

## Getting Started

### Prerequisites
- Node.js 18+
- Python 3.11+
- PostgreSQL 14+

### Frontend Setup

```bash
cd frontend
npm install
npm run dev
```

Frontend runs on http://localhost:5173

### Backend Setup

```bash
cd backend
python -m venv venv
source venv/bin/activate  # On Windows: venv\Scripts\activate
pip install -r requirements.txt
```

### Environment Variables

Copy `.env.example` to `.env` and fill in your API keys:

```bash
cp .env.example .env
```

Required API keys:
- `GEMINI_API_KEY` - Google Gemini API for AI agent
- `ELEVENLABS_API_KEY` - ElevenLabs for text-to-speech
- `GEOAPIFY_API_KEY` - Geoapify for pharmacy discovery
- `WHATSAPP_API_KEY` - WhatsApp Business API
- `WHATSAPP_PHONE_NUMBER_ID` - WhatsApp phone number ID
- `MEKO_API_KEY` - Meko context engine (optional)
- `MEKO_DATAPACK_ID` - Meko datapack ID (optional)

### Database Setup

The backend uses PostgreSQL. Configure your database URL in `.env`:

```
DATABASE_URL=postgresql+asyncpg://user:password@localhost:5432/medsathi
```

### Medicine Catalogue Ingestion

The MedEasy catalogue CSV is included in `backend/data/MedEasy_catalogue_500_complete.csv`.

To ingest the medicine catalogue into the database:

1. Start the backend server:
```bash
cd backend
uvicorn main:app --reload
```

2. Call the ingestion endpoint:
```bash
curl -X POST http://localhost:8000/api/v1/medicine/ingest
```

This will validate and import all 508 medicine records.

### Running the Backend

```bash
cd backend
uvicorn main:app --reload
```

Backend runs on http://localhost:8000

API documentation: http://localhost:8000/docs

## API Endpoints

### Medicine
- `POST /api/v1/medicine/search` - Search medicines by name or active salt
- `GET /api/v1/medicine/{medicine_id}` - Get medicine details by ID
- `POST /api/v1/medicine/compare` - Compare prices of multiple medicines
- `POST /api/v1/medicine/ingest` - Ingest medicine catalogue CSV

### Conversation
- `POST /api/v1/conversation/chat` - Process user message with Gemini AI

### Voice
- `POST /api/v1/voice/transcribe` - Transcribe audio to text
- `POST /api/v1/voice/synthesize` - Convert text to speech

### Health
- `GET /health` - Health check with service status

## Core Features

### Voice-First Interface
- Large circular microphone button
- Animated audio waveform
- Listening, processing, and speaking indicators
- Live transcription display
- Conversation history

### AI Agent Tools
1. Medicine identification
2. Generic and branded medicine identification
3. Medicine catalogue search
4. Price comparison
5. Savings calculation
6. Verified medicine information retrieval
7. Pharmacy discovery
8. WhatsApp order request generation

### Multilingual Support
- Hindi
- English
- Hinglish

### Medicine Catalogue
- 508 medicines from MedEasy catalogue
- Brand name and active salt search
- Strength and dosage form extraction
- Generic vs private price comparison
- Jan Aushadhi and Dava India pricing

## Design System

Colors:
- Primary: #1677F9
- Dark Blue: #124DA6
- Background: #F5F9FF
- White: #FFFFFF
- Text: #14243A
- Secondary: #64748B
- Borders: #E2EAF5

## Docker Setup

```bash
docker-compose up -d
```

## Development Roadmap

- **Milestone 1**: ✅ Initialize codebase, design system, voice-first UI
- **Milestone 2**: ✅ Speech recognition, Gemini integration, TTS
- **Milestone 3**: ✅ Medicine research, price comparison, medical info
- **Milestone 4**: ✅ Pharmacy discovery, WhatsApp ordering
- **Milestone 5**: ✅ E2E testing, Docker setup, production build

## Testing

Run unit tests:

```bash
cd backend
pytest tests/
```

## License

Proprietary - All rights reserved
