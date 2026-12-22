import assert from "node:assert/strict";
import test from "node:test";

process.env.BRIDGE_API_KEY = "test-bridge-key-0123456789abcdef0123456789";
process.env.OPENCODE_AGENT = "operations-director";

const bridge = await import("../openwebui-opencode-bridge.mjs");
const KEY = process.env.BRIDGE_API_KEY;
const ALLOWED_ORIGIN = "http://127.0.0.1:8090";

async function withServer(fn) {
  const server = bridge.createServer();
  await new Promise((resolve) => server.listen(0, "127.0.0.1", resolve));
  const { port } = server.address();
  const base = `http://127.0.0.1:${port}`;
  try {
    return await fn(base);
  } finally {
    await new Promise((resolve) => server.close(resolve));
  }
}

function authHeaders(extra = {}) {
  return { Authorization: `Bearer ${KEY}`, ...extra };
}

test("helpers: textOf, estimateTokens, modelName y conversationKey", () => {
  assert.equal(bridge.textOf("hola"), "hola");
  assert.equal(
    bridge.textOf([{ type: "text", text: "a" }, "b", { text: "c" }, null]),
    "abc",
  );
  assert.equal(bridge.textOf({}), "");
  assert.equal(bridge.estimateTokens("12345678"), 2);
  assert.equal(bridge.estimateTokens(""), 1);
  assert.equal(bridge.modelName("otro-modelo"), "otro-modelo");
  assert.equal(bridge.modelName(undefined), "operations-director");

  const messages = [
    { role: "user", content: "primero" },
    { role: "assistant", content: "respuesta" },
  ];
  const withHeader = bridge.conversationKey(
    { headers: { "x-openwebui-chat-id": "chat-42" } },
    { user: "u1" },
    messages,
  );
  assert.equal(withHeader, "chat:chat-42");

  const fallbackA = bridge.conversationKey(
    { headers: {} },
    { user: "u1" },
    messages,
  );
  const fallbackB = bridge.conversationKey(
    { headers: {} },
    { user: "u1" },
    messages,
  );
  const fallbackOther = bridge.conversationKey(
    { headers: {} },
    { user: "u2" },
    messages,
  );
  assert.match(fallbackA, /^hash:[0-9a-f]{32}$/);
  assert.equal(fallbackA, fallbackB);
  assert.notEqual(fallbackA, fallbackOther);
});

test("GET /health no requiere API key", async () => {
  await withServer(async (base) => {
    const res = await fetch(`${base}/health`);
    assert.equal(res.status, 200);
    assert.deepEqual(await res.json(), { status: "ok" });
  });
});

test("endpoints /v1 exigen API key válida", async () => {
  await withServer(async (base) => {
    const noKey = await fetch(`${base}/v1/models`);
    assert.equal(noKey.status, 401);
    assert.equal((await noKey.json()).error.type, "authentication_error");

    const wrongKey = await fetch(`${base}/v1/models`, {
      headers: { Authorization: "Bearer clave-incorrecta" },
    });
    assert.equal(wrongKey.status, 401);
  });
});

test("GET /v1/models expone el agente configurado", async () => {
  await withServer(async (base) => {
    const res = await fetch(`${base}/v1/models`, { headers: authHeaders() });
    assert.equal(res.status, 200);
    const body = await res.json();
    assert.equal(body.object, "list");
    assert.equal(body.data[0].id, "operations-director");

    const one = await fetch(`${base}/v1/models/operations-director`, {
      headers: authHeaders(),
    });
    assert.equal(one.status, 200);
    assert.equal((await one.json()).id, "operations-director");

    const missing = await fetch(`${base}/v1/models/otro`, {
      headers: authHeaders(),
    });
    assert.equal(missing.status, 404);
    assert.equal((await missing.json()).error.message, "Model not found");
  });
});

test("CORS solo refleja orígenes permitidos", async () => {
  await withServer(async (base) => {
    const allowed = await fetch(`${base}/health`, {
      method: "OPTIONS",
      headers: { Origin: ALLOWED_ORIGIN },
    });
    assert.equal(allowed.status, 204);
    assert.equal(
      allowed.headers.get("access-control-allow-origin"),
      ALLOWED_ORIGIN,
    );
    assert.match(
      allowed.headers.get("access-control-allow-headers") || "",
      /Authorization/,
    );

    const denied = await fetch(`${base}/health`, {
      method: "OPTIONS",
      headers: { Origin: "http://evil.example" },
    });
    assert.equal(denied.status, 204);
    assert.equal(denied.headers.get("access-control-allow-origin"), null);
  });
});

test("POST /v1/chat/completions valida el payload sin llamar a OpenCode", async () => {
  await withServer(async (base) => {
    const invalidJson = await fetch(`${base}/v1/chat/completions`, {
      method: "POST",
      headers: authHeaders({ "Content-Type": "application/json" }),
      body: "{no-es-json",
    });
    assert.equal(invalidJson.status, 400);
    assert.match((await invalidJson.json()).error.message, /JSON inválido/);

    const noUser = await fetch(`${base}/v1/chat/completions`, {
      method: "POST",
      headers: authHeaders({ "Content-Type": "application/json" }),
      body: JSON.stringify({ messages: [{ role: "assistant", content: "hola" }] }),
    });
    assert.equal(noUser.status, 400);
    assert.equal((await noUser.json()).error.message, "No hay mensaje de usuario");

    const emptyUser = await fetch(`${base}/v1/chat/completions`, {
      method: "POST",
      headers: authHeaders({ "Content-Type": "application/json" }),
      body: JSON.stringify({ messages: [{ role: "user", content: "   " }] }),
    });
    assert.equal(emptyUser.status, 400);
    assert.equal((await emptyUser.json()).error.message, "El mensaje de usuario está vacío");
  });
});

test("endpoint desconocido devuelve 404 y sin auth devuelve 401", async () => {
  await withServer(async (base) => {
    const res = await fetch(`${base}/v1/no-existe`, { headers: authHeaders() });
    assert.equal(res.status, 404);
    assert.equal((await res.json()).error.message, "Endpoint no encontrado");

    const unauth = await fetch(`${base}/v1/no-existe`);
    assert.equal(unauth.status, 401);
  });
});

test("createServer rechaza API key ausente o con espacios", async () => {
  const original = process.env.BRIDGE_API_KEY;
  try {
    process.env.BRIDGE_API_KEY = "corta con espacios";
    const mod = await import("../openwebui-opencode-bridge.mjs?invalid-key=1");
    assert.throws(() => mod.createServer(), /BRIDGE_API_KEY/);
  } finally {
    process.env.BRIDGE_API_KEY = original;
  }
});
