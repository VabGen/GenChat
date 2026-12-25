# Системный паспорт проекта GenChat (Enterprise AI Context Platform & СЭД Assistant)

## 1. Назначение и архитектура
- **Цель:** Интеллектуальный корпоративный AI-ассистент с управляемой Базой Знаний, гибридным поиском (Hybrid RAG + GraphRAG + KAG), генерацией ответов на входящие письма в стиле организации, сборкой чистовых документов Word (`.docx`) по стандартам (СТБ 6.38-2016 / ГОСТ) и эталонам, а также сквозной авторизацией и MCP-интеграцией со СЭД.
- **Архитектура (Clean / Onion Architecture):**
  - `src/genchat/domain/` — чистые доменные сущности (`dataclass`), исключения, ACL-политики (`AclPolicy`, `AccessContext`), `DocumentStyleProfile`. Не зависит от фреймворков.
  - `src/genchat/application/` — контракты (`interfaces/`), сценарии (`attachments/`, `chat/`, `knowledge/`).
  - `src/genchat/infrastructure/` — `ai/` (`DeepChatAgent`, `tools.py`, `ingestion.py`, `router.py`, `evaluator.py`), `persistence/` (SQLAlchemy 2.1 async + PostgreSQL 18 + pgvector), `storage/` (`LocalFileStorage`, `DocumentTextExtractor`, `DocxStyleExtractor`, `DocxDocumentBuilder`), `mcp/` (`SedMcpToolkitProvider`), `auth/` (`SedAuthService`).
  - `src/genchat/api/` — FastAPI (`dependencies.py`, `schemas.py`, `v1/chat.py`, `v1/attachments.py`, `v1/knowledge.py`, `v1/auth.py`).
  - `frontend/` — React 19 + TypeScript + Vite + Tailwind CSS v4 + `motion/react` (Apple HIG: Liquid Glass, Spring Physics).

## 2. Технологический стек и инфраструктура
- **Python 3.14**, менеджер пакетов **`uv`**, линтер **`ruff`** (`uvx ruff check --fix . && uvx ruff format .`), проверка типов **`basedpyright`**.
- **Backend:** FastAPI, `deepagents` (LangGraph), `langchain-openai`, `mcp`, `langchain-mcp-adapters`, `sqlalchemy[asyncio]`, `psycopg[binary]`, `pgvector`, `alembic`, `pymupdf` (`fitz`), `python-docx`, `httpx`.
- **БД:** PostgreSQL 18 + `pgvector` (4096 dim под `Qwen/Qwen3-Embedding-8B`) + GIN FTS (`russian`).
- **Локальные LLM (OpenAI-compatible endpoint):**
  - Генеративная + Vision OCR: `Qwen/Qwen3.6-35B-A3B` (удаление блоков `<think>...</think>`, внутренние вызовы маркируются тегом `tags=["internal_llm"]` чтобы не засорять поток).
  - Эмбеддинги: `Qwen/Qwen3-Embedding-8B` (размерность `4096`).
- **Переменные окружения (`.env`):**
  - `SED_BASE_URL` — базовый URL СЭД (локально `http://127.0.0.1:8098`, стенд `https://edo.iba`).
  - `SED_MCP_ENABLED` — флаг включения MCP-клиента СЭД (`true`/`false`).
  - `SED_MCP_URL` — URL MCP-сервера СЭД в режиме Streamable HTTP (`http://127.0.0`).
  - `SED_MCP_TIMEOUT_SEC` — таймаут MCP-запросов (`15.0`).

## 3. Структура ключевых файлов проекта

### Backend (`src/genchat/`)
- `main.py` — фабрика FastAPI, `lifespan` (инициализирует `db_manager`, `file_storage`, `generative_model`, `embedding_model`, `sed_auth_service`, `docx_builder`, `sed_mcp_provider`, `DeepChatAgent`), точка входа `uv run genchat` (на Windows использует `asyncio.SelectorEventLoop`).
- `config/settings.py` — `Settings(BaseSettings)` с полями БД, хранилища, vLLM, `sed_base_url`, `sed_mcp_enabled`, `sed_mcp_url`, `sed_mcp_timeout_sec`, `auth_cookie_name`, `auth_session_ttl_sec`.
- `domain/knowledge/collections.py` — `AccessContext`, `AclPolicy`, `DocumentStyleProfile`, `KnowledgeCollection`, `KnowledgeDocument` (`domain_type`: `"tnpa" | "style_exemplar" | "reference"`, `status`: `"draft" | "active" | "deprecated" | "archived"`).
- `domain/knowledge/entities.py` — `ContextualChunk`, `KnowledgeEntity`, `KnowledgeRelation`, `LogicalRule`, `HybridKnowledgeContext`.
- `infrastructure/auth/sed_auth_service.py` — `SedAuthService`: BFF-авторизация через `POST {SED_BASE_URL}/auth/basic`, автоматическое обновление протухшего JWT через `POST {SED_BASE_URL}/auth/refresh-token`, сохранение сессий в `data/uploads/.sed_sessions.json`.
- `infrastructure/mcp/sed_client.py` — `SedMcpToolkitProvider`: подключение к MCP-серверу СЭД через `MultiServerMCPClient` (транспорт `streamable_http`), проброс `Authorization: Bearer <token>`, `X-User-Id`, `X-Department-Ids`, `X-User-Roles` и перехват `except* (httpx.HTTPError, McpError, OSError, TimeoutError)` для Graceful Degradation.
- `infrastructure/persistence/knowledge_models.py` & `corporate_knowledge_repository.py` — ORM и репозиторий БЗ с ACL на уровне SQL, сроками действия документов и извлечением `DocumentStyleProfile`.
- `infrastructure/storage/style_extractor.py` & `docx_builder.py` — `DocxStyleExtractor` (извлечение стилей из `.docx`) и `DocxDocumentBuilder` (сборка `.docx` по `DocumentStyleProfile` с отсечением служебной карточки источников).
- `infrastructure/ai/agent.py` & `tools.py` — `DeepChatAgent` и набор инструментов:
  1. `search_knowledge_base` — гибридный поиск по файлам текущей сессии;
  2. `read_full_document` — чтение полного текста прикреплённых файлов;
  3. `search_corporate_knowledge` — поиск по активным документам корпоративной БЗ с ACL;
  4. `prepare_correspondence_reply` — двухпоточный подбор норм БЗ + образцов писем + `DocumentStyleProfile`;
  5. `create_word_document` — сборка `.docx`, сохранение в `LocalFileStorage` + `AttachmentRepository`, возврат ссылки `/api/v1/attachments/{id}/download`;
  6. Динамические MCP-инструменты СЭД (например, `checkStock` и др. из `SedMcpToolkitProvider`).
- `api/dependencies.py` — DI-фабрики; `get_current_user_id` и `get_current_access_context` автоматически извлекают профиль и подразделения из `HttpOnly` cookie `genchat_session` (либо откатываются на `"local-user"` в гостевом режиме).
- `api/v1/` — `auth.py` (`/me`, `/login`, `/logout`), `chat.py` (`/stream`, `/sessions`, `/export/docx`), `attachments.py` (загрузка + `GET /{id}/download`), `knowledge.py` (`/collections`, `/documents`).

### Frontend (`frontend/src/`)
- `App.tsx` — корневой компонент с вкладками `activeTab: "chat" | "knowledge"`, загрузкой `fetchAuthState()`, модалками `ProfileModal` и `SettingsModal`.
- `components/Sidebar.tsx` — боковая панель со списком сессий, Segmented Control («Диалоги» / «База знаний») и нижним блоком профиля (аватарка с инициалами или «Гость», всплывающий Popover «Профиль» / «Настройки»).
- `components/ProfileModal.tsx` & `SettingsModal.tsx` — вход в СЭД по логину/паролю, карточка сотрудника с кнопкой выхода, настройки темы.
- `components/KnowledgeStudio.tsx` — управление коллекциями («Нормативные акты и регламенты», «Шаблоны и образцы писем», «Справочники и реестры»), загрузка документов, просмотр «Стиль Word», архивация.
- `components/MessageList.tsx` — рендер ответов, аккордеон рассуждений `ThinkingAccordion`, кнопки «Копировать», «Word (.docx)» и «Повторить».
- `api/auth.ts`, `api/client.ts`, `api/stream.ts`, `api/knowledge.ts` — все `fetch`-запросы выполняются с `credentials: "include"`.
- `hooks/useChat.ts` — SSE-стриминг, статусы инструментов (включая MCP СЭД) и `loadSessions`.

## 4. Правила разработки и взаимодействия (строго соблюдать)
1. **Выдавать код полными, цельными файлами без сокращений, пропусков и разрывов** — никаких `...` или фрагментов с обрезанными отступами.
2. **Строгое соответствие `ruff` и `basedpyright`:**
   - Не использовать слепой `except Exception:` (правило `BLE001`) — указывать конкретные типы исключений или `except*` для `ExceptionGroup`.
   - Использовать `Annotated[..., Query(...)]` / `Cookie(...)` / `Depends(...)` в параметрах FastAPI (правило `B008`).
   - Не использовать `return` внутри блоков `except*`.
   - Соблюдать алфавитную сортировку импортов и синтаксис Python 3.14.
3. **На фронтенде:** придерживаться стиля Apple HIG (Liquid Glass, Spring Physics), использовать `credentials: "include"` во всех HTTP-запросах к `/api/v1/...`.

## 5. Текущий статус и следующие этапы
- **Готово и проверено:**
  - Чат с SSE-стримингом и Vision OCR (`Qwen 3.6`), 5-столповый Hybrid RAG/GraphRAG/KAG, корпоративная База Знаний с ACL и версионированием (`KnowledgeStudio`).
  - Генерация и скачивание чистовых файлов Word (`.docx`) по стилям и стандартам из БЗ (кнопкой под сообщением и по команде агенту `create_word_document`).
  - BFF-авторизация через СЭД (`/auth/basic` + автообновление через `/auth/refresh-token`), профиль сотрудника в боковой панели, модальные окна входа/профиля/настроек.
  - Интеграция с MCP-сервером СЭД (`Streamable HTTP`) со сквозным пробросом `Bearer`-токена и ACL сотрудника.
- **Следующие этапы на выбор:**
  1. **Входящий MCP-сервер GenChat (`/mcp`)** (Streamable HTTP), чтобы сама СЭД могла вызывать инструменты GenChat (автогенерация проекта ответа на входящее письмо, сборка `.docx`, поиск по регламентам).
  2. **Встраивание в СЭД (Micro-Frontend / Widget):** компактный режим виджета (`?embed=1` без лишних панелей), протокол `window.postMessage` для автоматического проброса карточки входящего документа из СЭД в чат и SSO-вход по токену СЭД.
  3. **Тонкая настройка вёрстки `.docx`** по СТБ 6.38-2016 (угловой штамп организации, регистрационный индекс и дата, колонтитулы).
  4. **Автотесты (`pytest` + `vitest`) и Production Docker** (`Dockerfile`, `docker-compose.yml` и конфигурация Nginx).



«Изучи системный паспорт проекта GenChat в PROJECT_CONTEXT.md. Соблюдай все правила разработки (выдавай код только полными цельными файлами без разрывов, учитывай правила ruff и basedpyright). Мы завершили BFF-авторизацию и MCP-клиент СЭД. Переходим к следующему этапу: [укажите нужный этап — например, входящий MCP-сервер GenChat /mcp для СЭД / встраивание виджета в СЭД / вёрстка .docx / автотесты и Docker]».