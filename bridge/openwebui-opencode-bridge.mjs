#!/usr/bin/env node
/**
 * Puente OpenAI-compatible entre OpenWebUI y el agente `operations-director` de OpenCode.
 *
 * Expone:
 *   GET  /health
 *   GET  /v1/models
 *   POST /v1/chat/completions   (soporta stream=true y false)
 *
 * OpenWebUI ya está configurado con:
 *   OPENAI_API_BASE_URL=http://localhost:5050/v1
 *   OPENAI_API_KEY=<inyectada por entorno>
 */

import http from "node:http";
import os from "node:os";
import fs from "node:fs";
import path from "node:path";
import crypto from "node:crypto";
import { execFileSync } from "node:child_process";
import { fileURLToPath } from "node:url";

const SCRIPT_DIR = path.dirname(fileURLToPath(import.meta.url));
const DEFAULT_DIRECTORY = path.resolve(SCRIPT_DIR, "..");

const PORT = Number(process.env.BRIDGE_PORT || 5050);
const HOST = process.env.BRIDGE_HOST || "127.0.0.1";
const BRIDGE_API_KEY = (process.env.BRIDGE_API_KEY || "").trim();

function validateApiKey(key) {
  if (!key || key.length < 32 || key.length > 512 || /\s/.test(key)) {
    throw new Error("BRIDGE_API_KEY requerida: 32-512 caracteres, sin espacios");
  }
}

const CORS_ORIGINS = new Set(
  (process.env.BRIDGE_CORS_ORIGINS === undefined
    ? "http://127.0.0.1:8090,http://localhost:8090"
    : process.env.BRIDGE_CORS_ORIGINS)
    .split(",")
    .map((s) => s.trim())
    .filter(Boolean),
);
const AGENT = process.env.OPENCODE_AGENT || "operations-director";
const MODEL_PROVIDER = process.env.OPENCODE_MODEL_PROVIDER || "openrouter";
const MODEL_ID = process.env.OPENCODE_MODEL_ID || "z-ai/glm-5.3:free";
const DIRECTORY = process.env.OPENCODE_DIRECTORY || DEFAULT_DIRECTORY;
const CLI =
  process.env.OPENCODE_CLI || "/opt/OpenCode/resources/opencode-cli";
const SERVICE_JSON =
  process.env.OPENCODE_SERVICE_JSON ||
  path.join(process.env.HOME || os.homedir(), ".config/opencode/service.json");
const SESSIONS_FILE =
  process.env.SESSIONS_FILE ||
  path.join(DIRECTORY, "config/openwebui-sessions.json");
const WAIT_TIMEOUT_MS = Number(process.env.WAIT_TIMEOUT_MS || 600000);
const ANSWER_RETRIES = Number(process.env.ANSWER_RETRIES || 20);

let baseURL = process.env.OPENCODE_BASE_URL || null;
let password = process.env.OPENCODE_PASSWORD || null;

function log(...args) {
  console.log(new Date().toISOString(), ...args);
}

function loadPassword() {
  if (password) return password;
  try {
    const j = JSON.parse(fs.readFileSync(SERVICE_JSON, "utf8"));
    if (j.password) password = j.password;
  } catch (err) {
    log("WARN no se pudo leer service.json:", err.message);
  }
  if (!password) throw new Error("No se encontró la contraseña de OpenCode");
  return password;
}

function discoverBaseURL() {
  if (baseURL) return baseURL;
  try {
    const out = execFileSync(CLI, ["service", "status"], {
      encoding: "utf8",
      timeout: 5000,
    }).trim();
    const m = out.match(/https?:\/\/[^\s]+/);
    if (m) baseURL = m[0].replace(/\/+$/, "");
  } catch (err) {
    log("WARN no se pudo consultar 'opencode service status':", err.message);
  }
  if (!baseURL) baseURL = "http://127.0.0.1:49374";
  return baseURL;
}

function resetConnection() {
  baseURL = null;
  password = null;
}

function authHeader() {
  return (
    "Basic " +
    Buffer.from(`opencode:${loadPassword()}`, "utf8").toString("base64")
  );
}

async function ocOnce(method, endpoint, body, timeout = 120000) {
  const controller = new AbortController();
  const timer = setTimeout(() => controller.abort(), timeout);
  try {
    const res = await fetch(discoverBaseURL() + endpoint, {
      method,
      headers: {
        Authorization: authHeader(),
        "Content-Type": "application/json",
      },
      body: body === undefined ? undefined : JSON.stringify(body),
      signal: controller.signal,
    });
    const text = await res.text();
    if (res.status === 401) {
      const e = new Error("OpenCode 401 Unauthorized");
      e.code = "AUTH";
      throw e;
    }
    if (!res.ok) {
      const e = new Error(
        `OpenCode ${res.status} ${method} ${endpoint}: ${text.slice(0, 800)}`,
      );
      e.status = res.status;
      throw e;
    }
    return text ? JSON.parse(text) : null;
  } finally {
    clearTimeout(timer);
  }
}

async function oc(method, endpoint, body, timeout = 120000) {
  try {
    return await ocOnce(method, endpoint, body, timeout);
  } catch (err) {
    const code = err.code || err.cause?.code;
    const unreachable =
      code === "ECONNREFUSED" ||
      code === "ECONNRESET" ||
      code === "ENOTFOUND" ||
      code === "EHOSTUNREACH" ||
      err.message === "fetch failed";
    if (err.code === "AUTH" || unreachable) {
      log("Reconectando con OpenCode…", err.code || code || err.message);
      resetConnection();
      return await ocOnce(method, endpoint, body, timeout);
    }
    throw err;
  }
}

function readBody(req) {
  return new Promise((resolve, reject) => {
    let data = "";
    req.on("data", (c) => {
      data += c;
      if (data.length > 25 * 1024 * 1024) {
        reject(new Error("Body demasiado grande"));
        req.destroy();
      }
    });
    req.on("end", () => resolve(data));
    req.on("error", reject);
  });
}

function textOf(content) {
  if (typeof content === "string") return content;
  if (Array.isArray(content)) {
    return content
      .map((p) => {
        if (typeof p === "string") return p;
        if (p && typeof p.text === "string") return p.text;
        return "";
      })
      .join("");
  }
  return "";
}

function loadSessions() {
  try {
    return JSON.parse(fs.readFileSync(SESSIONS_FILE, "utf8"));
  } catch {
    return {};
  }
}

function saveSessions(map) {
  const entries = Object.entries(map)
    .sort((a, b) => (b[1].updated || 0) - (a[1].updated || 0))
    .slice(0, 200);
  const trimmed = Object.fromEntries(entries);
  fs.mkdirSync(path.dirname(SESSIONS_FILE), { recursive: true });
  fs.writeFileSync(SESSIONS_FILE, JSON.stringify(trimmed, null, 2), "utf8");
  try {
    fs.chmodSync(SESSIONS_FILE, 0o600);
  } catch {}
}

function conversationKey(req, body, messages) {
  const header =
    req.headers["x-openwebui-chat-id"] ||
    req.headers["x-chat-id"] ||
    req.headers["x-conversation-id"];
  if (header) return `chat:${header}`;
  const firstUser =
    messages.find((m) => m.role === "user")?.content || "";
  const user = body.user || "openwebui";
  return (
    "hash:" +
    crypto
      .createHash("sha256")
      .update(`${user}|${textOf(firstUser)}`)
      .digest("hex")
      .slice(0, 32)
  );
}

async function createSession(title) {
  const r = await oc("POST", "/api/session", {
    title: title || `OpenWebUI · ${new Date().toISOString()}`,
    agent: AGENT,
    model: { providerID: MODEL_PROVIDER, id: MODEL_ID },
    location: { directory: DIRECTORY },
  });
  return r.data.id;
}

async function sendPrompt(sessionID, text) {
  const r = await oc("POST", `/api/session/${sessionID}/prompt`, { text });
  return r.data;
}

async function waitSession(sessionID) {
  await oc(
    "POST",
    `/api/experimental/session/${sessionID}/wait`,
    undefined,
    WAIT_TIMEOUT_MS,
  );
}

async function fetchAnswer(sessionID, since) {
  let lastError = null;
  for (let attempt = 0; attempt < ANSWER_RETRIES; attempt++) {
    const r = await oc(
      "GET",
      `/api/session/${sessionID}/message?limit=50&order=desc`,
    );
    const assistants = (r.data || []).filter(
      (m) => m.type === "assistant" && (m.time?.created || 0) >= since - 1500,
    );
    for (const a of assistants) {
      const text = (a.content || [])
        .filter((c) => c.type === "text" && c.text)
        .map((c) => c.text)
        .join("");
      if (text.trim()) return text;
      if (a.error) {
        lastError = a.error;
      }
    }
    await new Promise((resolve) => setTimeout(resolve, 500));
  }
  if (lastError) {
    throw new Error(`El agente terminó con error: ${JSON.stringify(lastError)}`);
  }
  throw new Error("El agente no devolvió texto en el tiempo esperado");
}

function modelName(bodyModel) {
  return bodyModel || AGENT;
}

function openaiError(res, status, message, type = "invalid_request_error") {
  res.writeHead(status, { "Content-Type": "application/json; charset=utf-8" });
  res.end(
    JSON.stringify({
      error: { message, type, param: null, code: null },
    }),
  );
}

function sendJson(res, status, obj) {
  res.writeHead(status, { "Content-Type": "application/json; charset=utf-8" });
  res.end(JSON.stringify(obj));
}

function startSse(res) {
  if (res.headersSent) return;
  res.writeHead(200, {
    "Content-Type": "text/event-stream; charset=utf-8",
    "Cache-Control": "no-cache, no-transform",
    Connection: "keep-alive",
    "X-Accel-Buffering": "no",
  });
  res.flushHeaders?.();
}

function streamAnswer(res, { id, created, model, text }) {
  startSse(res);

  const send = (obj) => {
    if (!res.writableEnded) res.write(`data: ${JSON.stringify(obj)}\n\n`);
  };
  const base = { id, object: "chat.completion.chunk", created, model };
  send({
    ...base,
    choices: [{ index: 0, delta: { role: "assistant" }, finish_reason: null }],
  });

  const chunks = text.match(/[\s\S]{1,80}/g) || [""];
  let i = 0;
  const timer = setInterval(() => {
    if (i >= chunks.length) {
      clearInterval(timer);
      send({
        ...base,
        choices: [{ index: 0, delta: {}, finish_reason: "stop" }],
      });
      res.write("data: [DONE]\n\n");
      res.end();
      return;
    }
    send({
      ...base,
      choices: [
        { index: 0, delta: { content: chunks[i++] }, finish_reason: null },
      ],
    });
  }, 15);
  res.on("close", () => clearInterval(timer));
}

function estimateTokens(text) {
  return Math.max(1, Math.ceil(text.length / 4));
}

async function handleChat(req, res, body) {
  const messages = Array.isArray(body.messages) ? body.messages : [];
  const lastUserIndex = messages.map((m) => m.role).lastIndexOf("user");
  if (lastUserIndex === -1) {
    return openaiError(res, 400, "No hay mensaje de usuario");
  }
  const lastUser = messages[lastUserIndex];
  const promptText = textOf(lastUser.content).trim();
  if (!promptText) {
    return openaiError(res, 400, "El mensaje de usuario está vacío");
  }

  const key = conversationKey(req, body, messages);
  const map = loadSessions();
  let sessionID = map[key]?.sessionID;
  let isNew = false;

  if (!sessionID) {
    sessionID = await createSession(promptText.slice(0, 80));
    isNew = true;
  }

  let textToSend = promptText;
  if (isNew && lastUserIndex > 0) {
    const prior = messages
      .slice(0, lastUserIndex)
      .filter((m) => m.role === "user" || m.role === "assistant")
      .map((m) => `${m.role.toUpperCase()}: ${textOf(m.content)}`)
      .join("\n");
    if (prior.trim()) {
      textToSend =
        `[Contexto previo de esta conversación]\n${prior}\n\n` +
        `[Nuevo mensaje del usuario]\n${promptText}`;
    }
  }

  const started = Date.now();
  const promptMsg = await sendPrompt(sessionID, textToSend);
  const since = promptMsg?.time?.created || started;

  // Mantener viva la conexión SSE mientras el agente trabaja.
  let keepAlive = null;
  if (body.stream) {
    startSse(res);
    keepAlive = setInterval(() => {
      try {
        res.write(": keep-alive\n\n");
      } catch {}
    }, 15000);
  }

  try {
    await waitSession(sessionID);
    const answer = await fetchAnswer(sessionID, since);

    map[key] = { sessionID, updated: Date.now() };
    saveSessions(map);

    const id = "chatcmpl-" + crypto.randomUUID().replace(/-/g, "").slice(0, 24);
    const created = Math.floor(Date.now() / 1000);
    const model = modelName(body.model);

    log(
      `chat ok session=${sessionID} agent=${AGENT} chars=${answer.length} ${Date.now() - started}ms`,
    );

    if (body.stream) {
      if (keepAlive) clearInterval(keepAlive);
      return streamAnswer(res, { id, created, model, text: answer });
    }

    const promptTokens = estimateTokens(promptText);
    const completionTokens = estimateTokens(answer);
    return sendJson(res, 200, {
      id,
      object: "chat.completion",
      created,
      model,
      choices: [
        {
          index: 0,
          message: { role: "assistant", content: answer },
          finish_reason: "stop",
        },
      ],
      usage: {
        prompt_tokens: promptTokens,
        completion_tokens: completionTokens,
        total_tokens: promptTokens + completionTokens,
      },
    });
  } catch (err) {
    if (keepAlive) clearInterval(keepAlive);
    log("chat error:", err.message);
    // Si la sesión ya no existe, olvidar el mapeo para el próximo intento.
    if (err.status === 404) {
      delete map[key];
      saveSessions(map);
    }
    if (res.headersSent) {
      try {
        res.write(
          `data: ${JSON.stringify({ error: { message: err.message } })}\n\n`,
        );
        res.write("data: [DONE]\n\n");
        res.end();
      } catch {}
      return;
    }
    return openaiError(res, 502, err.message, "upstream_error");
  }
}

function createServer() {
  validateApiKey(BRIDGE_API_KEY);
  return http.createServer(async (req, res) => {
  const origin = req.headers.origin;
  if (origin && CORS_ORIGINS.has(origin)) {
    res.setHeader("Access-Control-Allow-Origin", origin);
    res.setHeader("Vary", "Origin");
    res.setHeader(
      "Access-Control-Allow-Headers",
      "Authorization, Content-Type, X-OpenWebUI-Chat-Id",
    );
    res.setHeader("Access-Control-Allow-Methods", "GET, POST, OPTIONS");
  }

  if (req.method === "OPTIONS") {
    res.writeHead(204);
    return res.end();
  }

  const url = new URL(req.url, `http://${req.headers.host || "localhost"}`);

  if (url.pathname === "/health") {
    return sendJson(res, 200, { status: "ok" });
  }

  const auth = (req.headers.authorization || "").replace(/^Bearer\s+/i, "").trim();
  const authBuf = Buffer.from(auth, "utf8");
  const keyBuf = Buffer.from(BRIDGE_API_KEY, "utf8");
  const authOk =
    authBuf.length === keyBuf.length &&
    crypto.timingSafeEqual(authBuf, keyBuf);
  if (!authOk) {
    return openaiError(res, 401, "Invalid API key", "authentication_error");
  }

  if (req.method === "GET" && url.pathname === "/v1/models") {
    return sendJson(res, 200, {
      object: "list",
      data: [
        {
          id: AGENT,
          object: "model",
          created: Math.floor(Date.now() / 1000),
          owned_by: "opencode",
        },
      ],
    });
  }

  if (
    req.method === "GET" &&
    url.pathname.startsWith("/v1/models/")
  ) {
    const id = decodeURIComponent(url.pathname.slice("/v1/models/".length));
    if (id !== AGENT) {
      return openaiError(res, 404, "Model not found");
    }
    return sendJson(res, 200, {
      id: AGENT,
      object: "model",
      created: Math.floor(Date.now() / 1000),
      owned_by: "opencode",
    });
  }

  if (req.method === "POST" && url.pathname === "/v1/chat/completions") {
    let body;
    try {
      body = JSON.parse(await readBody(req));
    } catch (err) {
      return openaiError(res, 400, `JSON inválido: ${err.message}`);
    }
    try {
      return await handleChat(req, res, body);
    } catch (err) {
      log("handler error:", err.message);
      return openaiError(res, 500, err.message, "server_error");
    }
  }

  return openaiError(res, 404, "Endpoint no encontrado");
  });
}

function start() {
  const server = createServer();
  server.listen(PORT, HOST, () => {
    log(`Bridge OpenWebUI ↔ OpenCode escuchando en http://${HOST}:${PORT}`);
    log(`Agente: ${AGENT} | Modelo: ${MODEL_PROVIDER}/${MODEL_ID}`);
    log(`Directorio: ${DIRECTORY}`);
    try {
      log(`OpenCode: ${discoverBaseURL()}`);
    } catch (err) {
      log("WARN OpenCode no disponible al arrancar:", err.message);
    }
  });
  process.on("SIGTERM", () => server.close(() => process.exit(0)));
  process.on("SIGINT", () => server.close(() => process.exit(0)));
  return server;
}

function isMainModule() {
  const entry = process.env.pm_exec_path || process.argv[1];
  return (
    Boolean(entry) &&
    path.resolve(entry) === fileURLToPath(import.meta.url)
  );
}

if (isMainModule()) {
  try {
    start();
  } catch (err) {
    console.error(err.message);
    process.exit(1);
  }
}

export {
  createServer,
  start,
  textOf,
  conversationKey,
  modelName,
  estimateTokens,
  openaiError,
  sendJson,
};
