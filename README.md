# 🎙 Voice AI Assistant — Планировщик досуга Алматы

Голосовой AI-ассистент, который помогает планировать досуг в Алматы.
Пользователь говорит голосом — ассистент ищет актуальные мероприятия в реальном времени и отвечает голосом.

---

## 🏗 Архитектура

```
Frontend (UI)          Backend (FastAPI)              External (Web)
─────────────          ─────────────────              ──────────────
   User
    │ voice
    ▼
 Microphone ──audio──► ASR (Whisper)
                            │ text
                            ▼
                       LangChain Agent ──MCP──► Playwright Browser
                         + GPT-4o      ◄─events─     │
                            │ answer             sxodim.com
                            ▼                   ticketon.kz
                       TTS (ElevenLabs)         kino.kz
                            │ audio
                            ▼
 Speaker    ◄─audio─── Response
 Chat UI (text) ◄──────────┘
```

**Полный флоу:**
1. Пользователь нажимает кнопку и говорит в микрофон.
2. Аудио отправляется на бекенд → **Whisper** транскрибирует речь в текст.
3. Текст передаётся **LangChain агенту** (GPT-4o).
4. Агент использует **MCP Playwright** для поиска мероприятий на sxodim.com, ticketon.kz, kino.kz.
5. Агент формирует текстовый ответ с конкретными рекомендациями.
6. Ответ озвучивается через **ElevenLabs TTS** и воспроизводится пользователю.

---

## 📁 Структура репозитория

```
audio-ai/
├── backend/                  ← FastAPI сервер (Python)
│   ├── app/
│   │   ├── main.py           ← FastAPI приложение, CORS, роутеры
│   │   ├── core/
│   │   │   └── config.py     ← Настройки через pydantic-settings (.env)
│   │   ├── services/
│   │   │   ├── asr.py        ← OpenAI Whisper: аудио → текст
│   │   │   ├── tts.py        ← ElevenLabs: текст → MP3 аудио (стриминг)
│   │   │   └── agent.py      ← LangChain + MCP Playwright агент
│   │   └── api/
│   │       └── routes/
│   │           ├── health.py ← GET /api/v1/health
│   │           └── voice.py  ← POST /transcribe, /synthesize, /process
│   │                            WS   /ws
│   ├── requirements.txt
│   ├── .env.example          ← Шаблон переменных окружения
│   └── .gitignore
├── frontend/                 ← React/Vue интерфейс (фронтенд команда)
└── README.md
```

---

## 🛠 Технологический стек

| Компонент | Технология |
|-----------|-----------|
| **ASR** (речь → текст) | OpenAI Whisper API (`whisper-1`) |
| **LLM** (агент) | GPT-4o через LangChain + LangGraph |
| **Web-поиск** | MCP Playwright (`@playwright/mcp`) |
| **TTS** (текст → речь) | ElevenLabs (`eleven_multilingual_v2`) |
| **Backend** | Python 3.11+, FastAPI, Uvicorn |
| **WebSocket** | FastAPI WebSocket (бонус: реалтайм) |

---

## ⚙️ Требования

- **Python** 3.11+
- **Node.js** 18+ (для MCP Playwright)
- Аккаунты и API ключи:
  - [OpenAI](https://platform.openai.com/api-keys) — Whisper + GPT-4o
  - [ElevenLabs](https://elevenlabs.io/app/settings/api-keys) — TTS

---

## 🚀 Установка и запуск

### 1. Клонировать репозиторий

```bash
git clone https://github.com/Janylka/audio-ai.git
cd audio-ai
```

### 2. Установить MCP Playwright (Node.js)

```bash
npm install -g @playwright/mcp
npx playwright install chromium
```

### 3. Настроить бекенд

```bash
cd backend

# Создать виртуальное окружение
python -m venv .venv
source .venv/bin/activate      # Linux/macOS
# .venv\Scripts\activate       # Windows

# Установить зависимости
pip install -r requirements.txt

# Создать файл с ключами
cp .env.example .env
```

### 4. Заполнить `.env`

```env
OPENAI_API_KEY=sk-...          # OpenAI API ключ
ELEVENLABS_API_KEY=...         # ElevenLabs API ключ
ELEVENLABS_VOICE_ID=21m00Tcm4TlvDq8ikWAM   # ID голоса (можно поменять)
```

### 5. Запустить сервер

```bash
uvicorn app.main:app --reload --host 0.0.0.0 --port 8000
```

Открой в браузере: [http://localhost:8000/docs](http://localhost:8000/docs)

---

## 📡 API Reference

### `GET /api/v1/health`
Проверка работоспособности сервера.

```json
{ "status": "ok", "version": "1.0.0" }
```

---

### `POST /api/v1/voice/transcribe`
Транскрибирует аудиофайл в текст (Whisper).

**Request:** `multipart/form-data`
- `audio` — аудиофайл (webm, mp3, wav, ogg, m4a)

**Response:**
```json
{ "transcript": "Привет! Куда можно сходить сегодня вечером?" }
```

---

### `POST /api/v1/voice/synthesize`
Синтезирует текст в речь (ElevenLabs). Возвращает стриминговый MP3.

**Request:** `application/json`
```json
{ "text": "Сегодня вечером в 19:00 есть стендап на Абая!" }
```

**Response:** `audio/mpeg` stream

---

### `POST /api/v1/voice/process`
**Полный пайплайн:** аудио → транскрипция → агент (веб-поиск) → речь.

**Request:** `multipart/form-data`
- `audio` — аудиофайл с вопросом пользователя

**Response:**
```json
{
  "transcript": "Куда сходить на концерт в Алматы?",
  "response": "Сегодня в 20:00 джазовый концерт в Консерватории, билеты от 3000₸...",
  "audio_base64": "<base64 MP3>"
}
```

> Воспроизведение в браузере:
> ```js
> const audio = new Audio(`data:audio/mpeg;base64,${data.audio_base64}`);
> audio.play();
> ```

---

### `WS /api/v1/voice/ws`
WebSocket для реалтайм-режима (бонус).

**Протокол клиент → сервер:**
- Бинарные фреймы: чанки аудио
- Текстовый фрейм `"END"`: конец записи

**Протокол сервер → клиент:**
```json
{ "type": "transcript", "text": "..." }   // после ASR
{ "type": "response",   "text": "..." }   // после агента
// бинарные MP3 чанки (TTS стриминг)
{ "type": "audio_end" }                   // TTS завершён
{ "type": "error",      "detail": "..." } // при ошибке
```

---

## 🌐 Целевые сайты агента

Агент автоматически выбирает сайты на основе запроса:

| Сайт | Тип мероприятий |
|------|----------------|
| [sxodim.com/almaty](https://sxodim.com/almaty) | Концерты, выставки, театр, стендап |
| [ticketon.kz](https://ticketon.kz) | Билеты на мероприятия |
| [kino.kz](https://kino.kz) | Кинорепертуар в Алматы |

---

## 👥 Командная работа (Git workflow)

```bash
# Создать ветку для своей задачи
git checkout -b feature/backend-asr

# Коммитить с понятными сообщениями
git add .
git commit -m "feat: add OpenAI Whisper ASR service"

# Пуш и Pull Request
git push origin feature/backend-asr
# Создать PR на GitHub → review → merge в main
```

**Ветки:**
- `main` — стабильная версия
- `feature/backend-*` — бекенд задачи
- `feature/frontend-*` — фронтенд задачи

---

## 🔧 Переменные окружения

| Переменная | Обязательна | Описание |
|-----------|-------------|---------|
| `OPENAI_API_KEY` | ✅ | OpenAI API ключ |
| `ELEVENLABS_API_KEY` | ✅ | ElevenLabs API ключ |
| `ELEVENLABS_VOICE_ID` | — | ID голоса (по умолчанию Rachel) |
| `ELEVENLABS_MODEL_ID` | — | TTS модель (по умолчанию `eleven_multilingual_v2`) |
| `WHISPER_MODEL` | — | Whisper модель (по умолчанию `whisper-1`) |
| `LLM_MODEL` | — | LLM модель (по умолчанию `gpt-4o`) |
| `CORS_ORIGINS` | — | Разрешённые Origins фронтенда |
| `DEBUG` | — | Режим отладки (по умолчанию `false`) |
| `LOG_LEVEL` | — | Уровень логов (по умолчанию `INFO`) |

---

## ⭐ Бонус: реалтайм режим

Реализован WebSocket эндпоинт `/api/v1/voice/ws` для:
- **Real-time ASR**: аудиочанки → транскрипция без ожидания конца записи
- **Streaming TTS**: MP3 чанки начинают воспроизводиться ещё до завершения генерации

---

*Проект выполнен в рамках учебного семинара по AI-разработке.*
