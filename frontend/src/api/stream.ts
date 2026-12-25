import type { SendMessagePayload, StreamEvent } from "../types/chat";
import { API_BASE_URL, ApiError } from "./client";

export interface StreamOptions {
  payload: SendMessagePayload;
  signal?: AbortSignal;
}

export async function* streamChatCompletion({
  payload,
  signal,
}: StreamOptions): AsyncGenerator<StreamEvent, void, unknown> {
  const response = await fetch(`${API_BASE_URL}/chat/stream`, {
    method: "POST",
    credentials: "include",
    headers: {
      "Content-Type": "application/json",
      Accept: "text/event-stream",
    },
    body: JSON.stringify(payload),
    signal,
  });

  if (!response.ok) {
    let detail = `Ошибка потокового запроса (${response.status})`;
    try {
      const errData = (await response.json()) as { detail?: string };
      if (typeof errData.detail === "string") {
        detail = errData.detail;
      }
    } catch {
      // Игнорируем ошибку парсинга тела ошибки
    }
    throw new ApiError(detail, response.status);
  }

  if (!response.body) {
    throw new ApiError("Сервер вернул пустой поток ответа.", 500);
  }

  const reader = response.body.getReader();
  const decoder = new TextDecoder("utf-8");
  let buffer = "";

  try {
    while (true) {
      const { value, done } = await reader.read();
      if (done) {
        break;
      }

      buffer += decoder.decode(value, { stream: true });

      // SSE-события разделяются двойным переносом строки \n\n
      const frames = buffer.split("\n\n");
      // Последний элемент может быть неполным фреймом — оставляем его в буфере
      buffer = frames.pop() ?? "";

      for (const frame of frames) {
        const line = frame.trim();
        if (!line.startsWith("data:")) {
          continue;
        }

        const jsonStr = line.slice(5).trim();
        if (!jsonStr) {
          continue;
        }

        const parsed = JSON.parse(jsonStr) as StreamEvent;
        yield parsed;
      }
    }

    // Дочитываем остаток буфера после закрытия потока, если он есть
    const trailing = buffer.trim();
    if (trailing.startsWith("data:")) {
      const jsonStr = trailing.slice(5).trim();
      if (jsonStr) {
        yield JSON.parse(jsonStr) as StreamEvent;
      }
    }
  } finally {
    reader.releaseLock();
  }
}
