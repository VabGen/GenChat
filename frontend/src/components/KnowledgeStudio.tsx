import {
  Archive,
  BookOpen,
  CheckCircle2,
  Database,
  FileCheck2,
  FolderPlus,
  Loader2,
  Lock,
  Sparkles,
  Trash2,
  Upload,
} from "lucide-react";
import { AnimatePresence, motion } from "motion/react";
import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import {
  archiveKnowledgeDocument,
  createKnowledgeCollection,
  deleteKnowledgeCollection,
  deleteKnowledgeDocument,
  fetchKnowledgeCollections,
  fetchKnowledgeDocuments,
  uploadKnowledgeDocument,
} from "../api/knowledge";
import type {
  KnowledgeCollection,
  KnowledgeDocument,
  KnowledgeDomainType,
} from "../types/knowledge";

const DOMAIN_META: Record<
  KnowledgeDomainType,
  { label: string; badge: string; hint: string }
> = {
  tnpa: {
    label: "Нормативные акты и регламенты",
    badge: "Нормы · Регламенты",
    hint: "НПА и законы, стандарты (СТБ/ГОСТ/ТКП), внутренние приказы, положения и инструкции",
  },
  style_exemplar: {
    label: "Шаблоны и образцы писем",
    badge: "Стиль · Образцы",
    hint: "Утверждённые исходящие письма для воспроизведения фирменного тона, структуры и формата Word",
  },
  reference: {
    label: "Справочники и реестры",
    badge: "Факты · Справочники",
    hint: "Перечни ПО, спецификации, реестры подразделений и ответы на типовые вопросы (FAQ)",
  },
};

const ALLOWED_EXTENSIONS = [".docx", ".pdf", ".txt"];

export function KnowledgeStudio() {
  const [collections, setCollections] = useState<KnowledgeCollection[]>([]);
  const [selectedCollectionId, setSelectedCollectionId] = useState<
    string | null
  >(null);
  const [documents, setDocuments] = useState<KnowledgeDocument[]>([]);
  const [isLoading, setIsLoading] = useState(true);
  const [isUploading, setIsUploading] = useState(false);
  const [error, setError] = useState<string | null>(null);

  // Форма создания коллекции
  const [isCreatingCollection, setIsCreatingCollection] = useState(false);
  const [newColName, setNewColName] = useState("");
  const [newColDomain, setNewColDomain] = useState<KnowledgeDomainType>("tnpa");
  const [newColDesc, setNewColDesc] = useState("");
  const [newColIsPublic, setNewColIsPublic] = useState(true);
  const [newColDepts, setNewColDepts] = useState("");

  // Метаданные загружаемого документа
  const [docNumber, setDocNumber] = useState("");
  const [effectiveFrom, setEffectiveFrom] = useState("");
  const [expandedStyleId, setExpandedStyleId] = useState<string | null>(null);

  const fileInputRef = useRef<HTMLInputElement | null>(null);

  const selectedCollection = useMemo(
    () => collections.find((c) => c.id === selectedCollectionId) ?? null,
    [collections, selectedCollectionId],
  );

  const hasPending = useMemo(
    () => documents.some((d) => d.status === "draft"),
    [documents],
  );

  const loadCollections = useCallback(async () => {
    try {
      const list = await fetchKnowledgeCollections();
      setCollections(list);
      if (list.length > 0) {
        setSelectedCollectionId((prev) => prev ?? list[0].id);
      }
    } catch (err) {
      setError(
        err instanceof Error
          ? err.message
          : "Не удалось загрузить коллекции Базы Знаний.",
      );
    } finally {
      setIsLoading(false);
    }
  }, []);

  const loadDocuments = useCallback(async (collectionId: string) => {
    try {
      const docs = await fetchKnowledgeDocuments({ collectionId });
      setDocuments((prev) => {
        const serverIds = new Set(docs.map((d) => d.id));
        const pendingLocalDrafts = prev.filter(
          (d) => d.status === "draft" && !serverIds.has(d.id),
        );
        return [...pendingLocalDrafts, ...docs];
      });
    } catch (err) {
      setError(
        err instanceof Error
          ? err.message
          : "Не удалось загрузить документы коллекции.",
      );
    }
  }, []);

  useEffect(() => {
    void loadCollections();
  }, [loadCollections]);

  useEffect(() => {
    if (selectedCollectionId) {
      void loadDocuments(selectedCollectionId);
    } else {
      setDocuments([]);
    }
  }, [selectedCollectionId, loadDocuments]);

  useEffect(() => {
    if (!hasPending || !selectedCollectionId) return;

    const timer = setInterval(() => {
      void loadDocuments(selectedCollectionId);
    }, 4000);
    return () => clearInterval(timer);
  }, [hasPending, selectedCollectionId, loadDocuments]);

  const handleCreateCollection = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!newColName.trim()) return;
    setError(null);

    try {
      const created = await createKnowledgeCollection({
        name: newColName.trim(),
        domain_type: newColDomain,
        description: newColDesc.trim(),
        acl: {
          is_public: newColIsPublic,
          allowed_departments: newColDepts
            .split(",")
            .map((d) => d.trim())
            .filter(Boolean),
          allowed_roles: [],
          required_clearance: 0,
        },
      });
      setCollections((prev) => [created, ...prev]);
      setSelectedCollectionId(created.id);
      setIsCreatingCollection(false);
      setNewColName("");
      setNewColDesc("");
      setNewColDepts("");
      setNewColIsPublic(true);
    } catch (err) {
      setError(
        err instanceof Error ? err.message : "Ошибка при создании коллекции.",
      );
    }
  };

  const handleFileUpload = async (e: React.ChangeEvent<HTMLInputElement>) => {
    const file = e.target.files?.[0];
    if (!file || !selectedCollectionId) return;

    const lowerName = file.name.toLowerCase();
    if (!ALLOWED_EXTENSIONS.some((ext) => lowerName.endsWith(ext))) {
      setError(
        `Недопустимый формат файла. Разрешены: ${ALLOWED_EXTENSIONS.join(", ")}`,
      );
      if (fileInputRef.current) fileInputRef.current.value = "";
      return;
    }

    setIsUploading(true);
    setError(null);

    try {
      const draft = await uploadKnowledgeDocument({
        collectionId: selectedCollectionId,
        file,
        docNumber: docNumber.trim() || undefined,
        effectiveFrom: effectiveFrom || undefined,
      });
      setDocuments((prev) => [draft, ...prev]);
      setDocNumber("");
      setEffectiveFrom("");
    } catch (err) {
      setError(
        err instanceof Error ? err.message : "Не удалось загрузить документ.",
      );
    } finally {
      setIsUploading(false);
      if (fileInputRef.current) {
        fileInputRef.current.value = "";
      }
    }
  };

  const handleArchive = async (docId: string) => {
    try {
      const updated = await archiveKnowledgeDocument(docId);
      setDocuments((prev) =>
        prev.map((item) => (item.id === docId ? updated : item)),
      );
    } catch (err) {
      setError(
        err instanceof Error
          ? err.message
          : "Не удалось архивировать документ.",
      );
    }
  };

  const handleDeleteCollection = async (
    e: React.MouseEvent,
    col: KnowledgeCollection,
  ) => {
    e.stopPropagation();
    const confirmed = window.confirm(
      `Удалить коллекцию «${col.name}» вместе со всеми документами и индексами? Это действие необратимо.`,
    );
    if (!confirmed) return;

    setError(null);
    try {
      await deleteKnowledgeCollection(col.id);
      setCollections((prev) => {
        const next = prev.filter((item) => item.id !== col.id);
        if (selectedCollectionId === col.id) {
          setSelectedCollectionId(next[0]?.id ?? null);
        }
        return next;
      });
    } catch (err) {
      setError(
        err instanceof Error ? err.message : "Не удалось удалить коллекцию.",
      );
    }
  };

  const handleDeleteDocument = async (doc: KnowledgeDocument) => {
    const confirmed = window.confirm(
      `Удалить документ «${doc.title || "Без названия"}» из Базы Знаний вместе с его индексами?`,
    );
    if (!confirmed) return;

    setError(null);
    try {
      await deleteKnowledgeDocument(doc.id);
      setDocuments((prev) => prev.filter((item) => item.id !== doc.id));
    } catch (err) {
      setError(
        err instanceof Error ? err.message : "Не удалось удалить документ.",
      );
    }
  };

  return (
    <div className="flex-1 h-full overflow-y-auto px-4 md:px-8 py-6">
      <div className="max-w-5xl mx-auto space-y-6">
        {/* Header */}
        <div className="flex flex-wrap items-center justify-between gap-4">
          <div>
            <h1 className="text-xl font-semibold tracking-tight flex items-center gap-2">
              <Database className="w-5 h-5 text-blue-500" />
              <span>Корпоративная База Знаний</span>
            </h1>
            <p className="text-xs text-neutral-500 dark:text-neutral-400 mt-1">
              Управляемый контекстный слой: НПА, регламенты, инструкции, эталоны
              писем и профили стилей Word (.docx)
            </p>
          </div>

          <button
            type="button"
            onClick={() => setIsCreatingCollection((prev) => !prev)}
            className="inline-flex items-center gap-2 px-4 py-2 rounded-2xl text-xs font-medium bg-blue-600 text-white hover:bg-blue-700 transition-colors cursor-pointer shadow-sm"
          >
            <FolderPlus className="w-4 h-4" />
            <span>Новая коллекция</span>
          </button>
        </div>

        {/* Error */}
        {error && (
          <div className="px-4 py-3 rounded-2xl bg-red-500/12 border border-red-500/25 text-red-700 dark:text-red-300 text-xs">
            {error}
          </div>
        )}

        {/* Create collection form */}
        <AnimatePresence>
          {isCreatingCollection && (
            <motion.form
              initial={{ opacity: 0, y: -10 }}
              animate={{ opacity: 1, y: 0 }}
              exit={{ opacity: 0, y: -10 }}
              transition={{ type: "spring", stiffness: 400, damping: 32 }}
              onSubmit={(e) => void handleCreateCollection(e)}
              className="apple-glass p-5 rounded-3xl space-y-4"
            >
              <h2 className="text-sm font-semibold">
                Создание контура Базы Знаний
              </h2>

              <div className="grid md:grid-cols-2 gap-4">
                <div>
                  <label className="block text-xs font-medium text-neutral-500 mb-1">
                    Название коллекции
                  </label>
                  <input
                    type="text"
                    required
                    value={newColName}
                    onChange={(e) => setNewColName(e.target.value)}
                    placeholder="Например: Инструкции по делопроизводству и ТНПА"
                    className="w-full px-3.5 py-2 rounded-xl text-sm bg-black/4 dark:bg-white/6 border border-black/10 dark:border-white/10 focus:outline-none"
                  />
                </div>

                <div>
                  <label className="block text-xs font-medium text-neutral-500 mb-1">
                    Назначение контура
                  </label>
                  <select
                    value={newColDomain}
                    onChange={(e) =>
                      setNewColDomain(e.target.value as KnowledgeDomainType)
                    }
                    className="w-full px-3.5 py-2 rounded-xl text-sm bg-black/4 dark:bg-white/6 border border-black/10 dark:border-white/10 focus:outline-none"
                  >
                    <option value="tnpa">
                      Нормативные акты и регламенты (НПА, СТБ/ГОСТ, приказы,
                      инструкции)
                    </option>
                    <option value="style_exemplar">
                      Шаблоны и образцы писем (стиль ответов и формат Word)
                    </option>
                    <option value="reference">
                      Справочники, реестры и спецификации
                    </option>
                  </select>
                </div>
              </div>

              <div>
                <label className="block text-xs font-medium text-neutral-500 mb-1">
                  Описание
                </label>
                <input
                  type="text"
                  value={newColDesc}
                  onChange={(e) => setNewColDesc(e.target.value)}
                  placeholder="Кратко опишите, какие документы хранятся в этом разделе"
                  className="w-full px-3.5 py-2 rounded-xl text-sm bg-black/4 dark:bg-white/6 border border-black/10 dark:border-white/10 focus:outline-none"
                />
              </div>

              <div className="flex flex-wrap items-center gap-4">
                <label className="inline-flex items-center gap-2 text-xs cursor-pointer select-none">
                  <input
                    type="checkbox"
                    checked={newColIsPublic}
                    onChange={(e) => setNewColIsPublic(e.target.checked)}
                    className="rounded"
                  />
                  <span>Общедоступная коллекция (для всех сотрудников)</span>
                </label>

                {!newColIsPublic && (
                  <input
                    type="text"
                    value={newColDepts}
                    onChange={(e) => setNewColDepts(e.target.value)}
                    placeholder="Коды отделов через запятую (например: legal, it)"
                    className="flex-1 min-w-60 px-3 py-1.5 rounded-xl text-xs bg-black/4 dark:bg-white/6 border border-black/10 dark:border-white/10 focus:outline-none"
                  />
                )}
              </div>

              <div className="flex justify-end gap-2">
                <button
                  type="button"
                  onClick={() => setIsCreatingCollection(false)}
                  className="px-4 py-1.5 rounded-xl text-xs text-neutral-500 hover:bg-black/5 dark:hover:bg-white/10 cursor-pointer"
                >
                  Отмена
                </button>
                <button
                  type="submit"
                  className="px-4 py-1.5 rounded-xl text-xs font-medium bg-blue-600 text-white hover:bg-blue-700 cursor-pointer"
                >
                  Создать
                </button>
              </div>
            </motion.form>
          )}
        </AnimatePresence>

        {/* Body */}
        {isLoading ? (
          <div className="py-12 text-center text-sm text-neutral-500">
            Загружаю структуру Базы Знаний…
          </div>
        ) : collections.length === 0 ? (
          <div className="apple-glass p-8 rounded-3xl text-center max-w-lg mx-auto">
            <BookOpen className="w-8 h-8 text-blue-500 mx-auto mb-3" />
            <h3 className="text-base font-semibold">
              Коллекций знаний пока нет
            </h3>
            <p className="text-xs text-neutral-500 dark:text-neutral-400 mt-1.5 leading-relaxed">
              Создайте первую коллекцию для нормативных документов (ТНПА,
              инструкций) или эталонов исходящих писем, чтобы ассистент
              составлял ответы в стиле вашей организации.
            </p>
          </div>
        ) : (
          <div className="grid lg:grid-cols-12 gap-6 items-start">
            {/* Список коллекций */}
            <div className="lg:col-span-4 space-y-2.5">
              {collections.map((col) => {
                const isSelected = col.id === selectedCollectionId;
                const meta = DOMAIN_META[col.domain_type];
                return (
                  <div
                    key={col.id}
                    onClick={() => setSelectedCollectionId(col.id)}
                    className={`group w-full text-left p-3.5 rounded-2xl transition-all cursor-pointer border ${
                      isSelected
                        ? "apple-glass border-blue-500/40 shadow-sm"
                        : "bg-black/3 dark:bg-white/4 border-transparent hover:bg-black/6 dark:hover:bg-white/8"
                    }`}
                  >
                    <div className="flex items-center justify-between gap-2 mb-1">
                      <span className="text-[11px] font-medium px-2 py-0.5 rounded-full bg-blue-500/12 text-blue-600 dark:text-blue-400">
                        {meta.badge}
                      </span>
                      <div className="flex items-center gap-1 shrink-0">
                        {!col.acl.is_public && (
                          <Lock className="w-3.5 h-3.5 text-amber-500 shrink-0" />
                        )}
                        <button
                          type="button"
                          aria-label="Удалить коллекцию"
                          onClick={(e) => void handleDeleteCollection(e, col)}
                          title="Удалить коллекцию"
                          className="opacity-0 group-hover:opacity-100 p-1 rounded-lg text-neutral-400 hover:text-red-500 hover:bg-red-500/10 transition-all cursor-pointer"
                        >
                          <Trash2 className="w-3.5 h-3.5" />
                        </button>
                      </div>
                    </div>
                    <p className="text-sm font-semibold truncate">{col.name}</p>
                    {col.description && (
                      <p className="text-xs text-neutral-500 dark:text-neutral-400 line-clamp-2 mt-0.5">
                        {col.description}
                      </p>
                    )}
                  </div>
                );
              })}
            </div>

            {/* Панель коллекции */}
            <div className="lg:col-span-8">
              {selectedCollection && (
                <div className="apple-glass p-5 rounded-3xl space-y-5">
                  {/* Заголовок */}
                  <div className="space-y-1">
                    <div className="flex items-center gap-2 flex-wrap">
                      <h2 className="text-base font-semibold">
                        {selectedCollection.name}
                      </h2>
                      <span className="text-[11px] font-medium px-2 py-0.5 rounded-full bg-blue-500/12 text-blue-600 dark:text-blue-400">
                        {DOMAIN_META[selectedCollection.domain_type].label}
                      </span>
                    </div>
                    <p className="text-xs text-neutral-500 dark:text-neutral-400">
                      {DOMAIN_META[selectedCollection.domain_type].hint}
                    </p>
                  </div>

                  {/* Форма загрузки */}
                  <div className="p-3.5 rounded-2xl bg-black/3 dark:bg-white/4 space-y-3">
                    <p className="text-xs font-medium text-neutral-600 dark:text-neutral-300">
                      Загрузить документ в коллекцию
                    </p>

                    <div className="grid md:grid-cols-2 gap-3">
                      <input
                        type="text"
                        value={docNumber}
                        onChange={(e) => setDocNumber(e.target.value)}
                        placeholder="Номер документа (необязательно)"
                        className="w-full px-3 py-1.5 rounded-xl text-xs bg-white/60 dark:bg-black/20 border border-black/10 dark:border-white/10 focus:outline-none"
                      />
                      <input
                        type="date"
                        value={effectiveFrom}
                        onChange={(e) => setEffectiveFrom(e.target.value)}
                        className="w-full px-3 py-1.5 rounded-xl text-xs bg-white/60 dark:bg-black/20 border border-black/10 dark:border-white/10 focus:outline-none"
                      />
                    </div>

                    <div className="flex items-center gap-2">
                      <input
                        ref={fileInputRef}
                        type="file"
                        accept={ALLOWED_EXTENSIONS.join(",")}
                        onChange={(e) => void handleFileUpload(e)}
                        disabled={isUploading}
                        className="hidden"
                      />
                      <button
                        type="button"
                        disabled={isUploading}
                        onClick={() => fileInputRef.current?.click()}
                        className="inline-flex items-center gap-2 px-3.5 py-1.5 rounded-xl text-xs font-medium bg-blue-600 text-white hover:bg-blue-700 disabled:opacity-50 disabled:cursor-not-allowed cursor-pointer"
                      >
                        {isUploading ? (
                          <>
                            <Loader2 className="w-3.5 h-3.5 animate-spin" />
                            <span>Загрузка…</span>
                          </>
                        ) : (
                          <>
                            <Upload className="w-3.5 h-3.5" />
                            <span>Выбрать файл</span>
                          </>
                        )}
                      </button>
                      <span className="text-[11px] text-neutral-500">
                        {ALLOWED_EXTENSIONS.join(", ")}
                      </span>
                    </div>
                  </div>

                  {/* Список документов */}
                  {documents.length === 0 ? (
                    <div className="py-8 text-center text-xs text-neutral-500">
                      В этой коллекции пока нет документов.
                    </div>
                  ) : (
                    <div className="space-y-2.5">
                      {documents.map((doc) => {
                        const isStyleOpen = expandedStyleId === doc.id;
                        return (
                          <div
                            key={doc.id}
                            className="p-3.5 rounded-2xl bg-black/3 dark:bg-white/4 space-y-2"
                          >
                            <div className="flex items-start justify-between gap-3">
                              <div className="min-w-0">
                                <p className="text-sm font-medium truncate">
                                  {doc.title || "Без названия"}
                                </p>
                                <p className="text-[11px] text-neutral-500 mt-0.5 flex flex-wrap items-center gap-x-1.5">
                                  {doc.doc_number && (
                                    <span>№ {doc.doc_number}</span>
                                  )}
                                  {doc.doc_number && doc.effective_from && (
                                    <span>·</span>
                                  )}
                                  {doc.effective_from && (
                                    <span>с {doc.effective_from}</span>
                                  )}
                                  {doc.version > 1 && (
                                    <>
                                      <span>·</span>
                                      <span>v{doc.version}</span>
                                    </>
                                  )}
                                </p>
                              </div>

                              <div className="flex items-center gap-2 shrink-0">
                                {doc.status === "draft" ? (
                                  <span className="inline-flex items-center gap-1 px-2.5 py-1 rounded-full text-[11px] font-medium bg-amber-500/12 text-amber-600 dark:text-amber-400">
                                    <Loader2 className="w-3 h-3 animate-spin" />
                                    <span>Индексируется…</span>
                                  </span>
                                ) : doc.status === "active" ? (
                                  <span className="inline-flex items-center gap-1 px-2.5 py-1 rounded-full text-[11px] font-medium bg-emerald-500/12 text-emerald-600 dark:text-emerald-400">
                                    <CheckCircle2 className="w-3 h-3" />
                                    <span>Активен</span>
                                  </span>
                                ) : (
                                  <span className="inline-flex items-center gap-1 px-2.5 py-1 rounded-full text-[11px] font-medium bg-neutral-500/12 text-neutral-500">
                                    <span>
                                      {doc.status === "deprecated"
                                        ? "Заменён"
                                        : "Архив"}
                                    </span>
                                  </span>
                                )}

                                {doc.style_profile && (
                                  <button
                                    type="button"
                                    aria-label="Показать профиль стиля Word"
                                    onClick={() =>
                                      setExpandedStyleId(
                                        isStyleOpen ? null : doc.id,
                                      )
                                    }
                                    className="inline-flex items-center gap-1 px-2.5 py-1 rounded-xl text-[11px] font-medium bg-blue-500/12 text-blue-600 dark:text-blue-400 hover:bg-blue-500/20 cursor-pointer"
                                  >
                                    <FileCheck2 className="w-3 h-3" />
                                    <span>Стиль Word</span>
                                  </button>
                                )}

                                {doc.status === "active" && (
                                  <button
                                    type="button"
                                    aria-label="Перевести в архив"
                                    onClick={() => void handleArchive(doc.id)}
                                    title="Перевести в архив"
                                    className="p-1.5 rounded-xl text-neutral-400 hover:text-amber-600 hover:bg-amber-500/10 cursor-pointer"
                                  >
                                    <Archive className="w-3.5 h-3.5" />
                                  </button>
                                )}

                                <button
                                  type="button"
                                  aria-label="Удалить документ"
                                  onClick={() => void handleDeleteDocument(doc)}
                                  title="Удалить документ"
                                  className="p-1.5 rounded-xl text-neutral-400 hover:text-red-500 hover:bg-red-500/10 cursor-pointer"
                                >
                                  <Trash2 className="w-3.5 h-3.5" />
                                </button>
                              </div>
                            </div>

                            {isStyleOpen && doc.style_profile && (
                              <div className="pt-2.5 border-t border-black/5 dark:border-white/8 text-xs text-neutral-600 dark:text-neutral-300 space-y-1.5">
                                <p className="font-medium text-blue-600 dark:text-blue-400 flex items-center gap-1.5">
                                  <Sparkles className="w-3.5 h-3.5" />
                                  <span>
                                    Профиль оформления для ответов и плагина
                                    Word (.docx)
                                  </span>
                                </p>
                                <p>
                                  <strong>Шрифт и поля:</strong>{" "}
                                  {doc.style_profile.font_family},{" "}
                                  {doc.style_profile.font_size_pt} pt, интервал{" "}
                                  {doc.style_profile.line_spacing}, поля
                                  (в/п/н/л):{" "}
                                  {doc.style_profile.margins_mm.join("/")} мм
                                </p>
                                <p>
                                  <strong>Тон документа:</strong>{" "}
                                  {doc.style_profile.tone}
                                </p>
                                {doc.style_profile.header_template && (
                                  <p>
                                    <strong>Шапка:</strong>{" "}
                                    {doc.style_profile.header_template}
                                  </p>
                                )}
                                {doc.style_profile.salutation_pattern && (
                                  <p>
                                    <strong>Обращение:</strong>{" "}
                                    {doc.style_profile.salutation_pattern}
                                  </p>
                                )}
                                {doc.style_profile.signoff_pattern && (
                                  <p>
                                    <strong>Подпись:</strong>{" "}
                                    {doc.style_profile.signoff_pattern}
                                  </p>
                                )}
                                {doc.style_profile.formatting_rules.length >
                                  0 && (
                                  <p>
                                    <strong>Правила:</strong>{" "}
                                    {doc.style_profile.formatting_rules.join(
                                      "; ",
                                    )}
                                  </p>
                                )}
                              </div>
                            )}
                          </div>
                        );
                      })}
                    </div>
                  )}
                </div>
              )}
            </div>
          </div>
        )}
      </div>
    </div>
  );
}
