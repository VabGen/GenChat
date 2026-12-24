# Системный паспорт проекта GenChat (Enterprise AI Context Platform)

## 1. Назначение и архитектура
- **Цель:** Интеллектуальный корпоративный AI-ассистент с управляемой Базой Знаний, гибридным поиском (Hybrid RAG + GraphRAG + KAG), генерацией ответов на входящие письма в стиле организации и сборкой чистовых документов Word (`.docx`) по стандартам (СТБ 6.38-2016 / ГОСТ) и эталонам. Готов к последующему встраиванию в СЭД как виджет (Micro-Frontend).
- **Архитектура (Clean / Onion Architecture):**
  - `src/genchat/domain/` — чистые доменные сущности (`dataclass`), исключения, ACL-политики (`AclPolicy`, `AccessContext`), `DocumentStyleProfile`. Не зависит от фреймворков.
  - `src/genchat/application/` — контракты (`interfaces/`), сценарии (`attachments/`, `chat/`, `knowledge/`).
  - `src/genchat/infrastructure/` — `ai/` (`DeepChatAgent`, `tools.py`, `ingestion.py`, `router.py`, `evaluator.py`), `persistence/` (SQLAlchemy 2.1 async + PostgreSQL 18 + pgvector), `storage/` (`LocalFileStorage`, `DocumentTextExtractor`, `DocxStyleExtractor`, `DocxDocumentBuilder`).
  - `src/genchat/api/` — FastAPI (`dependencies.py`, `schemas.py`, `v1/chat.py`, `v1/attachments.py`, `v1/knowledge.py`).
  - `frontend/` — React 19 + TypeScript + Vite + Tailwind CSS v4 + `motion/react` (Apple HIG: Liquid Glass, Spring Physics).

## 2. Технологический стек и инфраструктура
- **Python 3.14**, менеджер пакетов **`uv`**, линтер **`ruff`** (`uvx ruff check --fix . && uvx ruff format .`).
- **Backend:** FastAPI, `deepagents` (LangGraph), `langchain-openai`, `sqlalchemy[asyncio]`, `psycopg[binary]`, `pgvector`, `alembic`, `pymupdf` (`fitz`), `python-docx`.
- **БД:** PostgreSQL 18 + `pgvector` (4096 dim под `Qwen/Qwen3-Embedding-8B`) + GIN FTS (`russian`).
- **Локальные LLM (OpenAI-compatible endpoint):**
  - Генеративная + Vision OCR: `Qwen/Qwen3.6-35B-A3B` (удаление блоков `<think>...</think>`, внутренние вызовы маркируются тегом `tags=["internal_llm"]` чтобы не засорять поток).
  - Эмбеддинги: `Qwen/Qwen3-Embedding-8B` (размерность `4096`).

## 3. Структура ключевых файлов проекта

### Backend (`src/genchat/`)
- `main.py` — фабрика FastAPI, `lifespan` (инициализирует `db_manager`, `file_storage`, `generative_model`, `embedding_model`, `docx_builder`, `DeepChatAgent`), точка входа `uv run genchat` (на Windows использует `asyncio.SelectorEventLoop`).
- `domain/knowledge/collections.py` — `AccessContext`, `AclPolicy`, `DocumentStyleProfile`, `KnowledgeCollection`, `KnowledgeDocument` (`domain_type`: `"tnpa" | "style_exemplar" | "reference"`, `status`: `"draft" | "active" | "deprecated" | "archived"`).
- `domain/knowledge/entities.py` — `ContextualChunk`, `KnowledgeEntity`, `KnowledgeRelation`, `LogicalRule`, `HybridKnowledgeContext` (поддерживают как `attachment_id`, так и `collection_id` + `knowledge_document_id` + `source_citation`).
- `infrastructure/persistence/knowledge_models.py` — ORM-таблицы `knowledge_collections`, `knowledge_documents`, `knowledge_chunks`, `knowledge_entities`, `knowledge_relations`, `knowledge_logical_rules`.
- `infrastructure/persistence/corporate_knowledge_repository.py` — `SqlAlchemyCorporateKnowledgeRepository`: ACL-фильтрация на уровне SQL до RRF-поиска, проверка срока действия (`effective_from`/`effective_to`), извлечение `DocumentStyleProfile`.
- `infrastructure/storage/style_extractor.py` — `DocxStyleExtractor`: читает физические стили `.docx` (шрифт, кегль, интервал, поля в мм) + речевой профиль через LLM.
- `infrastructure/storage/docx_builder.py` — `DocxDocumentBuilder`: преобразует Markdown-ответ в `_StructuredDocxSchema` (отсекая служебную «Карточку обоснования») и рендерит `.docx` через `python-docx` с полями, шрифтами и таблицей подписи без рамок.
- `infrastructure/ai/tools.py` — инструменты `DeepChatAgent`:
  1. `search_knowledge_base` — гибридный поиск по файлам текущей сессии;
  2. `read_full_document` — чтение полного текста прикреплённых файлов;
  3. `search_corporate_knowledge` — поиск по активным документам корпоративной БЗ с ACL;
  4. `prepare_correspondence_reply` — двухпоточный подбор норм БЗ + образцов писем + `DocumentStyleProfile`;
  5. `create_word_document` — сборка `.docx`, сохранение в `LocalFileStorage` + `AttachmentRepository`, возврат ссылки `/api/v1/attachments/{id}/download`.
- `api/v1/knowledge.py` — REST API `/api/v1/knowledge` (`GET/POST /collections`, `GET/POST /documents`, `PATCH /documents/{id}/archive`).
- `api/v1/chat.py` — SSE-стриминг `/api/v1/chat/stream` с heartbeat, сессии, экспорт `/api/v1/chat/export/docx`.
- `api/v1/attachments.py` — загрузка вложений и скачивание `GET /api/v1/attachments/{attachment_id}/download`.

### Frontend (`frontend/src/`)
- `App.tsx` — корневой компонент с переключателем вкладок `activeTab: "chat" | "knowledge"`.
- `components/Sidebar.tsx` — левая панель со списком сессий и Apple HIG Segmented Control («Диалоги» / «База знаний»).
- `components/KnowledgeStudio.tsx` — управление коллекциями («Нормативные акты и регламенты», «Шаблоны и образцы писем», «Справочники и реестры»), загрузка документов, просмотр извлечённого `DocumentStyleProfile` («Стиль Word»), архивация.
- `components/MessageList.tsx` — рендер сообщений, аккордеон рассуждений `ThinkingAccordion`, кнопки «Копировать», «Word (.docx)» (`exportMessageToDocx`) и «Повторить».
- `hooks/useChat.ts` — управление SSE-потоком, статусами инструментов и вложениями.

## 4. Правила взаимодействия в новом диалоге (обязательно для ИИ)
1. **Выдавать код полными, цельными файлами без сокращений и разрывов**, чтобы исключить поломку отступов при копировании.
2. Учитывать строгие правила `ruff` (сортировка импортов, `Annotated[..., Query(...)]` вместо `Query()` в дефолтах, Python 3.14 синтаксис).
3. На фронтенде придерживаться минималистичного стиля Apple HIG (Liquid Glass, без визуального шума).

## 5. Текущий статус и следующие этапы
- **Готово:** Чат с SSE и Vision OCR, 5-столповый Hybrid RAG/GraphRAG/KAG, корпоративная База Знаний с ACL и версионированием, `KnowledgeStudio`, генерация и скачивание `.docx` по стилям БЗ (как по кнопке под сообщением, так и по команде агенту).
- **Следующие этапы на выбор:**
  1. **Тонкая настройка вёрстки `.docx`** (угловой штамп, регистрационные реквизиты, колонтитулы по СТБ 6.38-2016).
  2. **Встраивание в СЭД (Micro-Frontend / Widget):** режим `?embed=1`, `window.postMessage`-мост для карточки входящего письма и JWT-авторизация.
  3. **Автотесты и Production Docker:** `pytest`, `vitest`, `Dockerfile`, `docker-compose.yml` и Nginx.





«Изучи системный паспорт проекта GenChat в PROJECT_CONTEXT.md. Мы проверили скачивание .docx в живом тесте. Выдавай код всегда полными файлами без разрывов. Переходим к следующему этапу: [укажите нужный этап — например, настройка вёрстки .docx / интеграция в СЭД / автотесты и Docker]».


«Продолжаем разработку проекта GenChat по прикреплённому паспорту. Всегда выдавай полные файлы целиком без разрывов. Переходим к следующему этапу: [укажите нужный этап — настройка вёрстки Word / интеграция в СЭД / автотесты и Docker]».