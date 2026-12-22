#!/usr/bin/env node
// ============================================================================
// Instalador multiplataforma (Linux / macOS / Windows) de:
//   - OpenCode CLI
//   - Proveedor OpenRouter (API key oculta, config V2)
//   - Equipo de 13 agentes de BruceOfficeV1.0
//   - OpenCode Pixel Office (plugin + app + servidor local)
//
// Reglas de seguridad:
//   - La API key nunca se imprime, no se pasa por argv y no se escribe en logs.
//   - Los archivos con credenciales se escriben de forma atómica con permisos 0600.
//   - Los cambios globales requieren confirmación explícita (salvo --yes).
//   - --dry-run no escribe ni instala nada.
// ============================================================================
import fs from "node:fs";
import os from "node:os";
import path from "node:path";
import http from "node:http";
import readline from "node:readline";
import { spawn, spawnSync } from "node:child_process";
import { fileURLToPath } from "node:url";

export const INSTALLER_VERSION = "1.3.0";
export const DEFAULT_OPENCODE_CONFIG_SCHEMA = "https://opencode.ai/config.json";
export const DEFAULT_AGENT = "operations-director";
export const DEFAULT_MODEL = "openrouter/openrouter/free";
export const DEFAULT_PIXEL_PORT = 5100;
export const OPENCODE_PACKAGE = "@opencode/cli";
export const PIXEL_PACKAGE = "opencode-pixel-office";

const IS_WIN = process.platform === "win32";
const NPM_CMD = IS_WIN ? "npm.cmd" : "npm";
const MIN_KEY_LENGTH = 20;

// ----------------------------------------------------------------------------
// Utilidades generales
// ----------------------------------------------------------------------------
export function parsePort(value, fallback = DEFAULT_PIXEL_PORT) {
  if (value === undefined || value === null || value === "") return fallback;
  const n = Number(value);
  if (!Number.isInteger(n) || n < 1 || n > 65535) {
    throw new Error(`Puerto inválido: ${value} (debe ser un entero entre 1 y 65535)`);
  }
  return n;
}

function timestampUtc() {
  return new Date().toISOString().replace(/[:.]/g, "-");
}

function sleep(ms) {
  return new Promise((resolve) => setTimeout(resolve, ms));
}

export function ensureDir(dir, mode = 0o700) {
  fs.mkdirSync(dir, { recursive: true, mode });
}

export function atomicWriteFile(filePath, data, mode = 0o600) {
  const dir = path.dirname(filePath);
  ensureDir(dir, 0o700);
  const tmp = path.join(
    dir,
    `.${path.basename(filePath)}.tmp-${process.pid}-${Date.now()}-${Math.random().toString(16).slice(2)}`
  );
  let fd;
  try {
    fd = fs.openSync(tmp, "wx", mode);
    fs.writeFileSync(fd, data);
    fs.fsyncSync(fd);
    fs.closeSync(fd);
    fd = undefined;
    fs.chmodSync(tmp, mode);
    fs.renameSync(tmp, filePath);
  } catch (err) {
    if (fd !== undefined) {
      try {
        fs.closeSync(fd);
      } catch {}
    }
    try {
      fs.unlinkSync(tmp);
    } catch {}
    throw err;
  }
}

function backupFile(filePath, backupPath, mode = 0o600) {
  ensureDir(path.dirname(backupPath), 0o700);
  fs.copyFileSync(filePath, backupPath);
  try {
    fs.chmodSync(backupPath, mode);
  } catch {}
}

function readJsonFile(filePath) {
  let raw;
  try {
    raw = fs.readFileSync(filePath, "utf8");
  } catch (err) {
    throw new Error(`No se pudo leer ${filePath}: ${err.message}`);
  }
  try {
    return JSON.parse(raw.replace(/^\uFEFF/, ""));
  } catch (err) {
    throw new Error(`JSON inválido en ${filePath}: ${err.message}`);
  }
}

function formatCommandOutput(result) {
  const text = [result.stderr, result.stdout].filter(Boolean).join("\n").trim();
  if (!text) return "";
  return text.length > 1200 ? `${text.slice(0, 1200)}…` : text;
}

// ----------------------------------------------------------------------------
// Argumentos
// ----------------------------------------------------------------------------
const BOOLEAN_FLAGS = new Map([
  ["--yes", "yes"],
  ["-y", "yes"],
  ["--dry-run", "dryRun"],
  ["--skip-opencode", "skipOpencode"],
  ["--skip-key", "skipKey"],
  ["--ask-key", "askKey"],
  ["--key-stdin", "keyStdin"],
  ["--skip-pixel-office", "skipPixelOffice"],
  ["--skip-agents", "skipAgents"],
  ["--no-seed", "noSeed"],
  ["--no-start", "noStart"],
  ["--no-open", "noOpen"],
  ["--force-default-agent", "forceDefaultAgent"],
  ["--force-pixel", "forcePixel"],
  ["--json", "json"],
  ["--help", "help"],
  ["-h", "help"],
  ["--version", "version"],
  ["-v", "version"],
]);

const VALUE_FLAGS = new Map([
  ["--repo-dir", "repoDir"],
  ["--config", "config"],
  ["--agents-dir", "agentsDir"],
  ["--port", "port"],
  ["--key-file", "keyFile"],
  ["--pixel-version", "pixelVersion"],
  ["--opencode-bin", "opencodeBin"],
]);

const COMMANDS = new Set(["install", "start", "stop", "status", "help", "version"]);

export function parseArgs(argv = []) {
  const options = {
    yes: false,
    dryRun: false,
    skipOpencode: false,
    skipKey: false,
    askKey: false,
    keyStdin: false,
    skipPixelOffice: false,
    skipAgents: false,
    noSeed: false,
    noStart: false,
    noOpen: false,
    forceDefaultAgent: false,
    forcePixel: false,
    json: false,
    help: false,
    version: false,
    repoDir: null,
    config: null,
    agentsDir: null,
    port: null,
    keyFile: null,
    pixelVersion: null,
    opencodeBin: null,
  };

  let command = null;
  const positional = [];
  const args = [...argv];

  while (args.length > 0) {
    let arg = args.shift();
    if (arg === "--") {
      positional.push(...args);
      break;
    }
    let inlineValue = null;
    if (arg.startsWith("--") && arg.includes("=")) {
      const idx = arg.indexOf("=");
      inlineValue = arg.slice(idx + 1);
      arg = arg.slice(0, idx);
    }
    if (BOOLEAN_FLAGS.has(arg)) {
      if (inlineValue !== null) throw new Error(`La opción ${arg} no acepta valor`);
      options[BOOLEAN_FLAGS.get(arg)] = true;
      continue;
    }
    if (VALUE_FLAGS.has(arg)) {
      const key = VALUE_FLAGS.get(arg);
      const value = inlineValue !== null ? inlineValue : args.shift();
      if (value === undefined || value === "") throw new Error(`Falta el valor de ${arg}`);
      options[key] = value;
      continue;
    }
    if (arg.startsWith("-")) throw new Error(`Opción desconocida: ${arg}`);
    positional.push(arg);
  }

  if (positional.length > 0) {
    command = positional.shift();
    if (!COMMANDS.has(command)) {
      throw new Error(`Comando desconocido: ${command} (usa --help)`);
    }
    if (positional.length > 0) {
      throw new Error(`Argumento posicional inesperado: ${positional[0]}`);
    }
  }
  if (!command) command = "install";
  if (options.help) command = "help";
  if (options.version) command = "version";
  if (options.port !== null) options.port = parsePort(options.port);
  if (options.pixelVersion !== null && !/^[0-9A-Za-z][0-9A-Za-z.+-]*$/.test(options.pixelVersion)) {
    throw new Error("Versión de Pixel Office inválida (usa p. ej. latest o 1.2.2)");
  }
  return { command, options };
}

// ----------------------------------------------------------------------------
// Rutas
// ----------------------------------------------------------------------------
export function getPaths({ home = os.homedir(), configPath = null } = {}) {
  const configDir = path.join(home, ".config", "opencode");
  const resolvedConfig = configPath
    ? path.resolve(configPath)
    : path.join(configDir, "opencode.json");
  const agentsDir = path.join(home, ".config", "opencode", "agents");
  const opencodeDir = path.join(home, ".opencode");
  const pluginsDir = path.join(opencodeDir, "plugins");
  const pixelAppDir = path.join(opencodeDir, "pixel-office");
  return {
    home,
    configDir,
    configPath: resolvedConfig,
    agentsDir,
    opencodeDir,
    pluginsDir,
    pixelAppDir,
    pixelPluginPath: path.join(pluginsDir, "pixel-office.js"),
    pixelPidPath: path.join(pixelAppDir, "pixel-office.pid"),
    pixelLogPath: path.join(pixelAppDir, "pixel-office.log"),
    pixelConfigPath: path.join(pixelAppDir, "config.json"),
    opencodeJsoncPath: path.join(home, ".config", "opencode", "opencode.jsonc"),
  };
}

export function resolvePixelPort({ paths = null, explicitPort = null, env = process.env } = {}) {
  if (explicitPort !== null && explicitPort !== undefined) return parsePort(explicitPort);
  if (env.PIXEL_OFFICE_PORT) return parsePort(env.PIXEL_OFFICE_PORT);
  if (paths?.pixelConfigPath && fs.existsSync(paths.pixelConfigPath)) {
    try {
      const cfg = readJsonFile(paths.pixelConfigPath);
      if (cfg && cfg.port !== undefined && cfg.port !== null) return parsePort(cfg.port);
    } catch {}
  }
  return DEFAULT_PIXEL_PORT;
}

// ----------------------------------------------------------------------------
// API key de OpenRouter
// ----------------------------------------------------------------------------
export function validateOpenRouterKey(raw) {
  if (typeof raw !== "string") return { key: "", error: "API key vacía" };
  const key = raw.trim();
  if (!key) return { key: "", error: "API key vacía" };
  if (/[\s\u0000-\u001f\u007f]/.test(key)) {
    return { key: "", error: "La API key contiene espacios o caracteres de control" };
  }
  if (key.length < MIN_KEY_LENGTH) {
    return {
      key: "",
      error: `La API key es demasiado corta (${key.length} < ${MIN_KEY_LENGTH})`,
    };
  }
  return { key, error: null };
}

export function getExistingOpenRouterKey(config) {
  if (!config || typeof config !== "object") return { key: null, source: null };
  const v2 = config?.providers?.openrouter?.settings?.apiKey;
  if (typeof v2 === "string" && v2.trim()) return { key: v2.trim(), source: "providers" };
  const legacy = config?.provider?.openrouter?.options?.apiKey;
  if (typeof legacy === "string" && legacy.trim()) return { key: legacy.trim(), source: "legacy" };
  return { key: null, source: null };
}

export function readKeyFile(filePath) {
  let content;
  try {
    content = fs.readFileSync(filePath, "utf8");
  } catch (err) {
    throw new Error(`No se pudo leer el archivo de API key: ${err.message}`);
  }
  const line = content
    .split(/\r?\n/)
    .map((s) => s.trim())
    .find(Boolean);
  const result = validateOpenRouterKey(line || "");
  if (result.error) throw new Error(`API key inválida en archivo: ${result.error}`);
  return result.key;
}

async function readAllStdin() {
  const chunks = [];
  for await (const chunk of process.stdin) chunks.push(chunk);
  return Buffer.concat(chunks.map((c) => (Buffer.isBuffer(c) ? c : Buffer.from(c)))).toString("utf8");
}

export async function promptHidden(question) {
  const stdin = process.stdin;
  const stdout = process.stdout;
  if (!stdin.isTTY) {
    const raw = await readAllStdin();
    return (raw.split(/\r?\n/).find((s) => s.trim()) || "").trim();
  }
  return new Promise((resolve, reject) => {
    readline.emitKeypressEvents(stdin);
    stdin.setRawMode(true);
    stdin.resume();
    let value = "";
    let finished = false;
    const cleanup = () => {
      if (finished) return;
      finished = true;
      stdin.removeListener("keypress", onKeypress);
      try {
        stdin.setRawMode(false);
      } catch {}
      stdin.pause();
    };
    const onKeypress = (str, key = {}) => {
      if (key.ctrl && key.name === "c") {
        cleanup();
        stdout.write("\n");
        reject(new Error("Cancelado por el usuario"));
        return;
      }
      if (key.name === "return" || key.name === "enter") {
        cleanup();
        stdout.write("\n");
        resolve(value);
        return;
      }
      if (key.name === "backspace") {
        if (value.length > 0) {
          value = value.slice(0, -1);
          stdout.write("\b \b");
        }
        return;
      }
      if (str && !key.ctrl && !key.meta && !key.name?.startsWith("escape")) {
        const printable = str.replace(/[\u0000-\u001f\u007f]/g, "");
        if (printable) {
          value += printable;
          stdout.write("*".repeat(printable.length));
        }
      }
    };
    stdout.write(question);
    stdin.on("keypress", onKeypress);
  });
}

function askYesNo(question) {
  return new Promise((resolve) => {
    const rl = readline.createInterface({ input: process.stdin, output: process.stdout });
    rl.question(question, (answer) => {
      rl.close();
      resolve(/^(y|yes|s|si|sí)$/i.test(answer.trim()));
    });
  });
}

async function resolveApiKey({ options, existingKey, existingSource, dryRun, interactive }) {
  if (options.skipKey) {
    return { action: "skip", key: null, warning: null };
  }
  if (options.keyFile) {
    const key = readKeyFile(options.keyFile);
    return { action: "replace", key, warning: null };
  }
  if (options.keyStdin) {
    if (dryRun) return { action: "stdin", key: null, warning: null };
    if (process.stdin.isTTY) {
      throw new Error("--key-stdin requiere que la entrada estándar sea un pipe");
    }
    const raw = await readAllStdin();
    const result = validateOpenRouterKey(raw);
    if (result.error) throw new Error(`API key inválida por stdin: ${result.error}`);
    return { action: "replace", key: result.key, warning: null };
  }
  const envKey = process.env.OPENROUTER_API_KEY;
  if (envKey !== undefined && envKey !== "") {
    const result = validateOpenRouterKey(envKey);
    if (result.error) throw new Error(`OPENROUTER_API_KEY inválida: ${result.error}`);
    return { action: "replace", key: result.key, warning: null };
  }
  if (existingKey && !options.askKey) {
    return { action: "keep", key: existingKey, source: existingSource, warning: null };
  }
  if (dryRun) {
    return { action: "prompt", key: null, warning: null };
  }
  if (interactive) {
    const raw = await promptHidden(
      existingKey
        ? "Nueva API key de OpenRouter (Enter para conservar la actual, no se muestra): "
        : "API key de OpenRouter (no se muestra): "
    );
    if (!raw.trim()) {
      if (existingKey) {
        return { action: "keep", key: existingKey, source: existingSource, warning: null };
      }
      return {
        action: "missing",
        key: null,
        warning: "Sin API key de OpenRouter; podrás configurarla después con /connect o reejecutando el instalador.",
      };
    }
    const result = validateOpenRouterKey(raw);
    if (result.error) throw new Error(result.error);
    return { action: "replace", key: result.key, warning: null };
  }
  return {
    action: "missing",
    key: null,
    warning: "Sin terminal interactiva ni OPENROUTER_API_KEY; no se configuró la API key.",
  };
}

// ----------------------------------------------------------------------------
// Configuración de OpenCode (V2: providers.<id>.settings.apiKey)
// ----------------------------------------------------------------------------
export function mergeOpenRouterConfig(existing, { apiKey = null, forceDefaultAgent = false, manageKey = true } = {}) {
  const config = existing == null ? {} : JSON.parse(JSON.stringify(existing));
  if (typeof config !== "object" || Array.isArray(config)) {
    throw new Error("La configuración de OpenCode debe ser un objeto JSON");
  }
  if (!config.$schema) config.$schema = DEFAULT_OPENCODE_CONFIG_SCHEMA;

  let migratedLegacy = false;
  const warnings = [];

  if (manageKey) {
    let legacyKey = null;
    let legacySettings = {};
    const legacyProviders =
      config.provider && typeof config.provider === "object" && !Array.isArray(config.provider)
        ? config.provider
        : null;
    const legacy = legacyProviders?.openrouter;
    if (legacy && typeof legacy === "object" && !Array.isArray(legacy)) {
      migratedLegacy = true;
      const legacyOptions =
        legacy.options && typeof legacy.options === "object" && !Array.isArray(legacy.options)
          ? legacy.options
          : {};
      if (typeof legacyOptions.apiKey === "string" && legacyOptions.apiKey.trim()) {
        legacyKey = legacyOptions.apiKey.trim();
      }
      for (const [k, v] of Object.entries(legacyOptions)) {
        if (k !== "apiKey") legacySettings[k] = v;
      }
      if (typeof legacy.name === "string") legacySettings.__legacyName = legacy.name;
      if (typeof legacy.env?.length === "number" || Array.isArray(legacy.env)) {
        legacySettings.__legacyEnv = legacy.env;
      }
      if (legacy.models && typeof legacy.models === "object") {
        warnings.push("Se omitieron definiciones legacy provider.openrouter.models; revisa el catálogo de OpenRouter.");
      }
      delete legacyProviders.openrouter;
      if (Object.keys(legacyProviders).length === 0) delete config.provider;
    }

    const existingProviders =
      config.providers && typeof config.providers === "object" && !Array.isArray(config.providers)
        ? config.providers
        : {};
    const existingOpenRouter =
      existingProviders.openrouter &&
      typeof existingProviders.openrouter === "object" &&
      !Array.isArray(existingProviders.openrouter)
        ? existingProviders.openrouter
        : {};
    const existingSettings =
      existingOpenRouter.settings &&
      typeof existingOpenRouter.settings === "object" &&
      !Array.isArray(existingOpenRouter.settings)
        ? existingOpenRouter.settings
        : {};

    const mergedSettings = { ...existingSettings };
    for (const [k, v] of Object.entries(legacySettings)) {
      if (k === "__legacyName") continue;
      if (k === "__legacyEnv") continue;
      if (!(k in mergedSettings)) mergedSettings[k] = v;
    }
    const chosenKey =
      apiKey ||
      (typeof mergedSettings.apiKey === "string" && mergedSettings.apiKey.trim()) ||
      legacyKey;
    if (chosenKey) mergedSettings.apiKey = chosenKey;

    if (Object.keys(mergedSettings).length > 0 || Object.keys(existingOpenRouter).length > 0) {
      const nextOpenRouter = { ...existingOpenRouter, settings: mergedSettings };
      config.providers = { ...existingProviders, openrouter: nextOpenRouter };
    } else if (Object.keys(existingProviders).length > 0) {
      config.providers = existingProviders;
    }
  }

  if (!config.default_agent || forceDefaultAgent) config.default_agent = DEFAULT_AGENT;
  if (!config.model) config.model = DEFAULT_MODEL;

  return { config, migratedLegacy, warnings };
}

export function writeConfigIfChanged(configPath, nextConfig, { timestamp = timestampUtc(), dryRun = false } = {}) {
  let existingText = null;
  let existingConfig = null;
  if (fs.existsSync(configPath)) {
    existingText = fs.readFileSync(configPath, "utf8");
    try {
      existingConfig = JSON.parse(existingText.replace(/^\uFEFF/, ""));
    } catch (err) {
      throw new Error(`JSON inválido en ${configPath}: ${err.message}`);
    }
  }
  const nextText = `${JSON.stringify(nextConfig, null, 2)}\n`;
  const unchanged =
    existingText !== null && JSON.stringify(existingConfig) === JSON.stringify(nextConfig);
  if (unchanged) return { changed: false, backupPath: null };
  if (dryRun) return { changed: true, backupPath: null };
  let backupPath = null;
  if (fs.existsSync(configPath)) {
    backupPath = `${configPath}.bak.${timestamp}`;
    backupFile(configPath, backupPath, 0o600);
  }
  atomicWriteFile(configPath, nextText, 0o600);
  return { changed: true, backupPath };
}

// ----------------------------------------------------------------------------
// Agentes
// ----------------------------------------------------------------------------
function validateAgentMarkdown(name, content) {
  if (!/^[a-z0-9][a-z0-9_-]*\.md$/i.test(name)) {
    throw new Error(`Nombre de agente no permitido: ${name}`);
  }
  const trimmed = content.replace(/^\uFEFF/, "").trimStart();
  if (!trimmed.startsWith("---")) {
    throw new Error(`Agente sin front-matter YAML: ${name}`);
  }
  const end = trimmed.indexOf("\n---", 3);
  if (end < 0) throw new Error(`Front-matter incompleto en ${name}`);
  const front = trimmed.slice(3, end);
  if (!/^\s*description\s*:/m.test(front) || !/^\s*mode\s*:/m.test(front)) {
    throw new Error(`Front-matter sin description/mode en ${name}`);
  }
}

export function listAgentFiles(sourceDir) {
  if (!fs.existsSync(sourceDir)) throw new Error(`No existe el directorio de agentes: ${sourceDir}`);
  const entries = fs
    .readdirSync(sourceDir, { withFileTypes: true })
    .filter((e) => e.isFile() && e.name.toLowerCase().endsWith(".md"))
    .map((e) => e.name)
    .sort();
  if (entries.length === 0) throw new Error(`No se encontraron agentes .md en ${sourceDir}`);
  return entries;
}

export function listAgentNames(sourceDir) {
  const names = listAgentFiles(sourceDir).map((file) => file.replace(/\.md$/i, ""));
  const priority = ["operations-director"];
  return names.sort((a, b) => {
    const ia = priority.indexOf(a);
    const ib = priority.indexOf(b);
    if (ia >= 0 || ib >= 0) return (ia < 0 ? 99 : ia) - (ib < 0 ? 99 : ib);
    return a.localeCompare(b);
  });
}

export function syncAgents({
  sourceDir,
  destDir,
  backupBaseDir = null,
  timestamp = timestampUtc(),
  dryRun = false,
}) {
  const files = listAgentFiles(sourceDir);
  const entries = [];
  const backupDir = backupBaseDir || path.join(path.dirname(destDir), `agents-backup-${timestamp}`);
  let copied = 0;
  let unchanged = 0;
  let backupNeeded = false;

  if (!dryRun) ensureDir(destDir, 0o700);

  for (const name of files) {
    const sourcePath = path.join(sourceDir, name);
    const destPath = path.join(destDir, name);
    const content = fs.readFileSync(sourcePath);
    validateAgentMarkdown(name, content.toString("utf8"));
    let existing = null;
    if (fs.existsSync(destPath)) {
      const st = fs.lstatSync(destPath);
      if (!st.isFile()) throw new Error(`Destino de agente no es un archivo regular: ${destPath}`);
      existing = fs.readFileSync(destPath);
      if (existing.equals(content)) {
        unchanged += 1;
        entries.push({ name, action: "unchanged" });
        continue;
      }
      backupNeeded = true;
    }
    if (!dryRun) {
      if (existing) {
        ensureDir(backupDir, 0o700);
        atomicWriteFile(path.join(backupDir, name), existing, 0o600);
      }
      atomicWriteFile(destPath, content, 0o644);
    }
    copied += 1;
    entries.push({ name, action: existing ? "updated" : "new" });
  }

  return {
    total: files.length,
    copied,
    unchanged,
    backupDir: backupNeeded ? backupDir : null,
    entries,
  };
}

// ----------------------------------------------------------------------------
// NPM y detección de OpenCode / Pixel Office
// ----------------------------------------------------------------------------
export function runNpm(args, { cwd, timeout = 180000, env = process.env } = {}) {
  const result = spawnSync(NPM_CMD, args, {
    cwd,
    env,
    encoding: "utf8",
    timeout,
    windowsHide: true,
    shell: IS_WIN,
  });
  if (result.error) throw new Error(`No se pudo ejecutar npm: ${result.error.message}`);
  if (result.status !== 0) {
    const detail = formatCommandOutput(result);
    throw new Error(
      `npm ${args.join(" ")} falló (código ${result.status})${detail ? `:\n${detail}` : ""}`
    );
  }
  return (result.stdout || "").trim();
}

export function npmAvailable(env = process.env) {
  const result = spawnSync(NPM_CMD, ["--version"], {
    env,
    encoding: "utf8",
    timeout: 15000,
    windowsHide: true,
    shell: IS_WIN,
  });
  return !result.error && result.status === 0;
}

export function getNpmGlobalRoot(env = process.env) {
  const out = runNpm(["root", "-g"], { env, timeout: 30000 });
  const lines = out.split(/\r?\n/).map((s) => s.trim()).filter(Boolean);
  if (lines.length === 0) throw new Error("npm root -g no devolvió una ruta");
  return lines[lines.length - 1];
}

function isExecutableFile(candidate, platform = process.platform) {
  try {
    const st = fs.statSync(candidate);
    if (!st.isFile()) return false;
    if (platform !== "win32") fs.accessSync(candidate, fs.constants.X_OK);
    return true;
  } catch {
    return false;
  }
}

export function findExecutableOnPath(name, env = process.env, platform = process.platform) {
  const pathVar = env.PATH || env.Path || "";
  const dirs = pathVar.split(path.delimiter).filter(Boolean);
  const names =
    platform === "win32"
      ? [`${name}.exe`, `${name}.cmd`, `${name}.bat`, name]
      : [name];
  for (const dir of dirs) {
    for (const n of names) {
      const candidate = path.join(dir, n);
      if (isExecutableFile(candidate, platform)) return candidate;
    }
  }
  return null;
}

function getBinaryVersion(binPath, { platform = process.platform, env = process.env } = {}) {
  try {
    let result;
    if (platform === "win32" && /\.(cmd|bat)$/i.test(binPath)) {
      result = spawnSync("cmd.exe", ["/d", "/s", "/c", `"${binPath}" --version`], {
        env,
        encoding: "utf8",
        timeout: 5000,
        windowsHide: true,
      });
    } else {
      result = spawnSync(binPath, ["--version"], {
        env,
        encoding: "utf8",
        timeout: 5000,
        windowsHide: true,
      });
    }
    if (result.status === 0) {
      return (result.stdout || "").split(/\r?\n/).map((s) => s.trim()).find(Boolean) || null;
    }
  } catch {}
  return null;
}

export function detectOpencode({
  explicitPath = null,
  env = process.env,
  home = os.homedir(),
  platform = process.platform,
} = {}) {
  const candidates = [];
  if (explicitPath) {
    const resolved = path.resolve(explicitPath);
    if (!fs.existsSync(resolved)) {
      throw new Error(`Binario de OpenCode no encontrado: ${resolved}`);
    }
    candidates.push(resolved);
  }
  if (env.OPENCODE_CLI) candidates.push(env.OPENCODE_CLI);
  const onPath = findExecutableOnPath("opencode", env, platform);
  if (onPath) candidates.push(onPath);
  candidates.push(
    path.join(home, "AppData", "Roaming", "npm", platform === "win32" ? "opencode.cmd" : "opencode"),
    path.join(home, ".opencode", "bin", platform === "win32" ? "opencode.exe" : "opencode"),
    path.join(home, ".local", "bin", platform === "win32" ? "opencode.exe" : "opencode")
  );
  if (platform !== "win32") {
    candidates.push("/opt/OpenCode/resources/opencode-cli");
  }
  const desktopCliRoot = path.join(home, ".config", "ai.opencode.desktop", "cli");
  if (fs.existsSync(desktopCliRoot)) {
    try {
      const versions = fs
        .readdirSync(desktopCliRoot)
        .sort((a, b) => b.localeCompare(a, undefined, { numeric: true }));
      for (const v of versions) {
        candidates.push(
          path.join(
            desktopCliRoot,
            v,
            platform === "win32" ? "opencode-cli.exe" : "opencode-cli"
          )
        );
      }
    } catch {}
  }
  for (const candidate of candidates) {
    if (!candidate) continue;
    if (isExecutableFile(candidate, platform)) {
      return { path: candidate, version: getBinaryVersion(candidate, { platform, env }) };
    }
  }
  return null;
}

export function detectPixelPackage(npmRoot) {
  if (!npmRoot) return null;
  const dir = path.join(npmRoot, PIXEL_PACKAGE);
  const pkgJson = path.join(dir, "package.json");
  if (!fs.existsSync(pkgJson)) return null;
  try {
    const pkg = readJsonFile(pkgJson);
    return { dir, version: pkg.version || "unknown" };
  } catch {
    return null;
  }
}

export function ensurePixelPackage({ pixelVersion = null, force = false, env = process.env } = {}) {
  if (!npmAvailable(env)) {
    throw new Error("npm no está disponible; instala Node.js ≥ 18 con npm antes de continuar.");
  }
  let root = getNpmGlobalRoot(env);
  let pkg = detectPixelPackage(root);
  const requested = pixelVersion || null;
  const needsInstall =
    !pkg ||
    force ||
    (requested && requested !== "latest" && pkg.version !== requested);
  if (needsInstall) {
    const spec = requested ? `${PIXEL_PACKAGE}@${requested}` : PIXEL_PACKAGE;
    runNpm(["install", "-g", spec, "--no-audit", "--no-fund", "--loglevel=error"], { env });
    root = getNpmGlobalRoot(env);
    pkg = detectPixelPackage(root);
  }
  if (!pkg) throw new Error("No se pudo localizar opencode-pixel-office tras instalarlo");
  return pkg;
}

export function ensureOpencodeInstalled({ explicitPath = null, env = process.env, home = os.homedir() } = {}) {
  const current = detectOpencode({ explicitPath, env, home });
  if (current) return { installed: false, ...current };
  if (!npmAvailable(env)) {
    throw new Error(
      "OpenCode no está instalado y npm no está disponible; instala Node.js ≥ 18 con npm o el CLI de OpenCode."
    );
  }
  runNpm(["install", "-g", OPENCODE_PACKAGE, "--no-audit", "--no-fund", "--loglevel=error"], { env });
  const found = detectOpencode({ explicitPath, env, home });
  if (!found) {
    throw new Error(
      "OpenCode se instaló pero no se encontró el binario en PATH; cierra y abre tu terminal o usa --opencode-bin."
    );
  }
  return { installed: true, ...found };
}

// ----------------------------------------------------------------------------
// Pixel Office: instalación OpenCode-only (plugin + app + servidor)
// ----------------------------------------------------------------------------
export function installPixelOfficeApp({
  pkgDir,
  appDir,
  pluginPath,
  port,
  forceDeps = false,
  themeDir = null,
}) {
  const required = [
    path.join(pkgDir, "plugin", "pixel-office.js"),
    path.join(pkgDir, "server", "index.ts"),
    path.join(pkgDir, "client", "dist", "index.html"),
    path.join(pkgDir, "package.json"),
  ];
  for (const f of required) {
    if (!fs.existsSync(f)) throw new Error(`Paquete Pixel Office incompleto: falta ${f}`);
  }
  const pkg = readJsonFile(path.join(pkgDir, "package.json"));
  let previousVersion = null;
  try {
    previousVersion = readJsonFile(path.join(appDir, "package.json")).version || null;
  } catch {}

  ensureDir(appDir, 0o700);
  ensureDir(path.dirname(pluginPath), 0o700);
  atomicWriteFile(pluginPath, fs.readFileSync(path.join(pkgDir, "plugin", "pixel-office.js")), 0o644);
  fs.cpSync(path.join(pkgDir, "server"), path.join(appDir, "server"), {
    recursive: true,
    force: true,
  });
  const destDist = path.join(appDir, "client", "dist");
  fs.rmSync(destDist, { recursive: true, force: true });
  fs.cpSync(path.join(pkgDir, "client", "dist"), destDist, {
    recursive: true,
    force: true,
  });
  let themeApplied = false;
  if (themeDir && fs.existsSync(path.join(themeDir, "index.html"))) {
    fs.cpSync(themeDir, destDist, { recursive: true, force: true });
    themeApplied = true;
  }
  atomicWriteFile(
    path.join(appDir, "package.json"),
    fs.readFileSync(path.join(pkgDir, "package.json")),
    0o644
  );

  const tsxCli = path.join(appDir, "node_modules", "tsx", "dist", "cli.mjs");
  const needsDeps =
    forceDeps || previousVersion !== (pkg.version || null) || !fs.existsSync(tsxCli);
  if (needsDeps) {
    runNpm(["install", "--omit=dev", "--no-package-lock", "--no-audit", "--no-fund", "--loglevel=error"], {
      cwd: appDir,
      timeout: 240000,
    });
    if (!fs.existsSync(tsxCli)) {
      throw new Error("La instalación de dependencias de Pixel Office no generó tsx");
    }
  }

  const pixelConfigPath = path.join(appDir, "config.json");
  let cfg = {};
  if (fs.existsSync(pixelConfigPath)) {
    try {
      const parsed = readJsonFile(pixelConfigPath);
      if (parsed && typeof parsed === "object" && !Array.isArray(parsed)) cfg = parsed;
    } catch {}
  }
  cfg.port = port;
  atomicWriteFile(pixelConfigPath, `${JSON.stringify(cfg, null, 2)}\n`, 0o600);

  return {
    appDir,
    pluginPath,
    version: pkg.version || "unknown",
    installedDeps: needsDeps,
    tsxCli,
    themeApplied,
  };
}

// ----------------------------------------------------------------------------
// Salud del servidor y procesos
// ----------------------------------------------------------------------------
export function isPixelOfficeHealthy(port, host = "127.0.0.1", timeoutMs = 800) {
  return new Promise((resolve) => {
    let settled = false;
    const done = (value) => {
      if (settled) return;
      settled = true;
      resolve(value);
    };
    const req = http.get(
      { host, port, path: "/health", timeout: timeoutMs, headers: { Accept: "application/json" } },
      (res) => {
        let body = "";
        res.setEncoding("utf8");
        res.on("data", (chunk) => {
          if (body.length < 4096) body += chunk;
        });
        res.on("end", () => {
          if (res.statusCode !== 200) return done(false);
          try {
            const parsed = JSON.parse(body);
            done(parsed && parsed.ok === true);
          } catch {
            done(false);
          }
        });
      }
    );
    req.on("timeout", () => {
      req.destroy();
      done(false);
    });
    req.on("error", () => done(false));
  });
}

export async function waitForHealth({
  port,
  host = "127.0.0.1",
  timeoutMs = 15000,
  intervalMs = 250,
  check = isPixelOfficeHealthy,
  isAlive = null,
}) {
  const deadline = Date.now() + timeoutMs;
  while (Date.now() < deadline) {
    if (await check(port, host, Math.min(900, Math.max(200, deadline - Date.now())))) {
      return true;
    }
    if (isAlive && !isAlive()) return false;
    await sleep(intervalMs);
  }
  return false;
}

// ----------------------------------------------------------------------------
// Siembra de agentes en Pixel Office (eventos sintéticos idempotentes)
// ----------------------------------------------------------------------------
export function buildSeedEvent(agentName, { model = "openrouter/free", provider = "openrouter" } = {}) {
  const safeName = String(agentName || "").trim();
  if (!safeName) throw new Error("Nombre de agente vacío para sembrar Pixel Office");
  return {
    type: "message.updated",
    source: "opencode",
    properties: {
      status: "idle",
      info: {
        id: `seed-message-${safeName}`,
        sessionID: `seed-session-${safeName}`,
        agent: safeName,
        role: "assistant",
        model: { providerID: provider, modelID: model },
      },
      message: { role: "assistant", content: "" },
    },
  };
}

export function postOfficeEvent({ host = "127.0.0.1", port, event, timeoutMs = 3000 }) {
  return new Promise((resolve, reject) => {
    const payload = Buffer.from(JSON.stringify(event));
    const req = http.request(
      {
        host,
        port,
        path: "/events",
        method: "POST",
        headers: {
          "Content-Type": "application/json",
          "Content-Length": payload.length,
        },
        timeout: timeoutMs,
      },
      (res) => {
        let body = "";
        res.setEncoding("utf8");
        res.on("data", (chunk) => {
          if (body.length < 1024) body += chunk;
        });
        res.on("end", () => {
          if (res.statusCode >= 200 && res.statusCode < 300) {
            resolve({ status: res.statusCode, body });
          } else {
            reject(new Error(`HTTP ${res.statusCode} al sembrar ${event?.properties?.info?.agent || "agente"}`));
          }
        });
      }
    );
    req.on("timeout", () => {
      req.destroy(new Error("timeout"));
    });
    req.on("error", (err) => reject(err));
    req.end(payload);
  });
}

export async function seedPixelAgents({
  host = "127.0.0.1",
  port,
  agentNames,
  model = "openrouter/free",
  provider = "openrouter",
  timeoutMs = 3000,
}) {
  const names = Array.isArray(agentNames) ? agentNames : [];
  const seeded = [];
  const failed = [];
  for (const name of names) {
    try {
      await postOfficeEvent({
        host,
        port,
        event: buildSeedEvent(name, { model, provider }),
        timeoutMs,
      });
      seeded.push(name);
    } catch (err) {
      failed.push({ agent: name, error: err?.message || String(err) });
    }
  }
  return { seeded, failed };
}

export async function seedOfficeFromRepo({ sourceAgentDir, host, port, noSeed = false }) {
  if (noSeed) return { seeded: [], failed: [], skipped: true };
  let agentNames = [];
  try {
    agentNames = listAgentNames(sourceAgentDir);
  } catch (err) {
    return { seeded: [], failed: [{ agent: "*", error: err.message }], skipped: false };
  }
  const result = await seedPixelAgents({ host, port, agentNames });
  return { ...result, skipped: false };
}

export function isProcessAlive(pid) {
  if (!Number.isInteger(pid) || pid <= 0) return false;
  try {
    process.kill(pid, 0);
    return true;
  } catch (err) {
    return err && err.code === "EPERM";
  }
}

export function readPidFile(pidPath) {
  try {
    const raw = fs.readFileSync(pidPath, "utf8").trim();
    const pid = Number(raw);
    return Number.isInteger(pid) && pid > 0 ? pid : null;
  } catch {
    return null;
  }
}

export function openBrowser(url, { env = process.env, platform = process.platform } = {}) {
  try {
    let cmd;
    let args;
    if (platform === "darwin") {
      cmd = "open";
      args = [url];
    } else if (platform === "win32") {
      cmd = "cmd.exe";
      args = ["/c", "start", "", url];
    } else {
      if (!env.DISPLAY && !env.WAYLAND_DISPLAY) return false;
      if (!findExecutableOnPath("xdg-open", env, platform)) return false;
      cmd = "xdg-open";
      args = [url];
    }
    const child = spawn(cmd, args, { detached: true, stdio: "ignore", windowsHide: true });
    child.on("error", () => {});
    child.unref();
    return true;
  } catch {
    return false;
  }
}

export async function startPixelOffice({
  appDir,
  port = DEFAULT_PIXEL_PORT,
  host = "127.0.0.1",
  pidPath = path.join(appDir, "pixel-office.pid"),
  logPath = path.join(appDir, "pixel-office.log"),
  open = false,
  waitMs = 15000,
}) {
  const url = `http://${host}:${port}/`;
  if (await isPixelOfficeHealthy(port, host, 1000)) {
    if (open) openBrowser(url);
    return { started: false, alreadyRunning: true, url, pid: readPidFile(pidPath) };
  }
  const tsxCli = path.join(appDir, "node_modules", "tsx", "dist", "cli.mjs");
  const serverEntry = path.join(appDir, "server", "index.ts");
  if (!fs.existsSync(tsxCli) || !fs.existsSync(serverEntry)) {
    throw new Error(
      `Pixel Office no está instalado en ${appDir}; ejecuta primero 'node scripts/install_office.mjs install'.`
    );
  }
  const existingPid = readPidFile(pidPath);
  if (existingPid && isProcessAlive(existingPid)) {
    throw new Error(
      `Existe un proceso Pixel Office (PID ${existingPid}) pero no responde en ${url}; deténlo con 'stop' o revísalo.`
    );
  }
  if (existingPid) {
    try {
      fs.unlinkSync(pidPath);
    } catch {}
  }

  ensureDir(appDir, 0o700);
  const logFd = fs.openSync(logPath, "a", 0o600);
  try {
    fs.chmodSync(logPath, 0o600);
  } catch {}
  let child;
  try {
    child = spawn(process.execPath, [tsxCli, "server/index.ts"], {
      cwd: appDir,
      env: { ...process.env, PORT: String(port), PIXEL_OFFICE_HOST: host, HOST: host },
      detached: true,
      stdio: ["ignore", logFd, logFd],
      windowsHide: true,
    });
  } finally {
    try {
      fs.closeSync(logFd);
    } catch {}
  }
  let spawnError = null;
  child.once("error", (err) => {
    spawnError = err;
  });
  const pid = child.pid;
  if (!pid) {
    throw new Error(`No se pudo lanzar Pixel Office (revisa ${logPath})`);
  }
  child.unref();
  atomicWriteFile(pidPath, `${pid}\n`, 0o600);

  const healthy = await waitForHealth({
    port,
    host,
    timeoutMs: waitMs,
    isAlive: () => !spawnError && isProcessAlive(pid),
  });
  if (!healthy) {
    try {
      process.kill(pid, "SIGTERM");
    } catch {}
    try {
      fs.unlinkSync(pidPath);
    } catch {}
    const detail = spawnError ? ` (${spawnError.message})` : "";
    throw new Error(
      `Pixel Office no respondió en ${url} tras ${waitMs} ms${detail}; revisa ${logPath}`
    );
  }
  if (open) openBrowser(url);
  return { started: true, alreadyRunning: false, url, pid };
}

export async function stopPixelOffice({
  pidPath,
  port = DEFAULT_PIXEL_PORT,
  host = "127.0.0.1",
  waitMs = 5000,
}) {
  const pid = readPidFile(pidPath);
  if (!pid) {
    const running = await isPixelOfficeHealthy(port, host, 500);
    return { stopped: false, running, reason: running ? "sin PID registrado" : null };
  }
  if (!isProcessAlive(pid)) {
    try {
      fs.unlinkSync(pidPath);
    } catch {}
    return { stopped: false, running: false, reason: "PID obsoleto" };
  }
  try {
    process.kill(pid, "SIGTERM");
  } catch {}
  const deadline = Date.now() + waitMs;
  while (Date.now() < deadline && isProcessAlive(pid)) await sleep(150);
  if (isProcessAlive(pid)) {
    try {
      process.kill(pid, "SIGKILL");
    } catch {}
    const deadline2 = Date.now() + 1500;
    while (Date.now() < deadline2 && isProcessAlive(pid)) await sleep(100);
  }
  try {
    fs.unlinkSync(pidPath);
  } catch {}
  return { stopped: !isProcessAlive(pid), running: isProcessAlive(pid), pid };
}

// ----------------------------------------------------------------------------
// Estado y plan
// ----------------------------------------------------------------------------
export function collectStatus({ paths, env = process.env, home = os.homedir(), opencodeBin = null } = {}) {
  let configExists = false;
  let keyState = "missing";
  try {
    if (fs.existsSync(paths.configPath)) {
      configExists = true;
      const cfg = readJsonFile(paths.configPath);
      const existing = getExistingOpenRouterKey(cfg);
      keyState = existing.source === "providers" ? "configured" : existing.source === "legacy" ? "legacy" : "missing";
    }
  } catch {
    keyState = "invalid-config";
  }
  let agents = [];
  try {
    agents = fs
      .readdirSync(paths.agentsDir, { withFileTypes: true })
      .filter((e) => e.isFile() && e.name.endsWith(".md"))
      .map((e) => e.name.replace(/\.md$/, ""))
      .sort();
  } catch {}
  let opencode = null;
  try {
    opencode = detectOpencode({ explicitPath: opencodeBin, env, home });
  } catch {}
  let pixelPkg = null;
  let npmRoot = null;
  try {
    npmRoot = getNpmGlobalRoot(env);
    pixelPkg = detectPixelPackage(npmRoot);
  } catch {}
  const pluginInstalled = fs.existsSync(paths.pixelPluginPath);
  const appInstalled = fs.existsSync(path.join(paths.pixelAppDir, "server", "index.ts"));
  const pid = readPidFile(paths.pixelPidPath);
  const running = isProcessAlive(pid);
  const port = resolvePixelPort({ paths, env });
  const host = env.PIXEL_OFFICE_HOST || "127.0.0.1";
  return {
    platform: process.platform,
    arch: process.arch,
    node: process.version,
    configPath: paths.configPath,
    configExists,
    openrouterKey: keyState,
    agentsDir: paths.agentsDir,
    agents,
    opencode,
    pixelOffice: {
      npmRoot,
      packageDir: pixelPkg?.dir || null,
      packageVersion: pixelPkg?.version || null,
      appDir: paths.pixelAppDir,
      appInstalled,
      pluginPath: paths.pixelPluginPath,
      pluginInstalled,
      pid: pid || null,
      running,
      port,
      host,
      url: `http://${host}:${port}/`,
    },
  };
}

function printHelp() {
  console.log(`BruceOfficeV1.0 — instalador OpenCode + OpenRouter + Pixel Office v${INSTALLER_VERSION}

Uso:
  node scripts/install_office.mjs [install] [opciones]
  node scripts/install_office.mjs start  [--port N] [--no-open] [--opencode-bin PATH]
  node scripts/install_office.mjs stop
  node scripts/install_office.mjs status [--json]
  node scripts/install_office.mjs --help | --version

Opciones de install:
  --repo-dir <dir>         Directorio del repo (por defecto: raíz del script)
  --config <path>          Ruta de ~/.config/opencode/opencode.json
  --agents-dir <dir>       Destino de los agentes (por defecto ~/.config/opencode/agents)
  --port <n>               Puerto de Pixel Office (por defecto 5100 o PIXEL_OFFICE_PORT)
  --yes, -y                No pedir confirmación
  --dry-run                Mostrar el plan sin escribir ni instalar nada
  --skip-opencode          No instalar OpenCode CLI
  --opencode-bin <path>    Binario de OpenCode a usar/detectar
  --skip-key               No configurar ni migrar la API key de OpenRouter
  --ask-key                Pedir API key aunque ya exista una configurada
  --key-file <path>        Leer API key desde archivo (no se imprime)
  --key-stdin              Leer API key desde stdin (pipe, no se imprime)
  --skip-agents            No copiar los agentes a la configuración global
  --skip-pixel-office      No instalar ni arrancar Pixel Office
  --no-seed                No sembrar los agentes en Pixel Office (POST /events)
  --no-start               Instalar Pixel Office sin arrancar el servidor
  --no-open                No abrir el navegador
  --force-pixel            Reinstalar dependencias de la app Pixel Office
  --force-default-agent    Fijar operations-director como default_agent
  --pixel-version <ver>    Versión de ${PIXEL_PACKAGE} (por defecto latest)

Variables de entorno:
  OPENROUTER_API_KEY       API key de OpenRouter (nunca se imprime)
  OPENCODE_CONFIG          Ruta alternativa de opencode.json
  PIXEL_OFFICE_PORT        Puerto del dashboard (5100)
  PIXEL_OFFICE_HOST        Interfaz de escucha (127.0.0.1)
`);
}

// ----------------------------------------------------------------------------
// Comandos
// ----------------------------------------------------------------------------
async function runStatus({ options, paths }) {
  const status = collectStatus({
    paths,
    env: process.env,
    home: os.homedir(),
    opencodeBin: options.opencodeBin,
  });
  if (options.json) {
    console.log(JSON.stringify(status, null, 2));
    return 0;
  }
  const p = status.pixelOffice;
  console.log(`Sistema:        ${status.platform} ${status.arch} — Node ${status.node}`);
  console.log(`Config OpenCode: ${status.configPath} (${status.configExists ? "existe" : "ausente"})`);
  console.log(`OpenRouter key:  ${status.openrouterKey}`);
  console.log(`Agentes:         ${status.agents.length} en ${status.agentsDir}`);
  console.log(
    `OpenCode:        ${status.opencode ? `${status.opencode.path}${status.opencode.version ? ` (${status.opencode.version})` : ""}` : "no detectado"}`
  );
  console.log(
    `Pixel Office:    paquete=${p.packageVersion || "no instalado"}; app=${p.appInstalled ? "sí" : "no"}; plugin=${p.pluginInstalled ? "sí" : "no"}; servidor=${p.running ? `PID ${p.pid}` : "detenido"}; ${p.url}`
  );
  return 0;
}

async function runStart({ options, paths }) {
  const port = resolvePixelPort({ paths, explicitPort: options.port });
  const host = process.env.PIXEL_OFFICE_HOST || "127.0.0.1";
  const result = await startPixelOffice({
    appDir: paths.pixelAppDir,
    port,
    host,
    pidPath: paths.pixelPidPath,
    logPath: paths.pixelLogPath,
    open: !options.noOpen,
  });
  if (result.alreadyRunning) {
    console.log(`Pixel Office ya estaba activo en ${result.url}`);
  } else {
    console.log(`Pixel Office iniciado (PID ${result.pid}) en ${result.url}`);
    console.log(`Log: ${paths.pixelLogPath}`);
  }
  if (!options.noSeed) {
    const scriptDir = path.dirname(fileURLToPath(import.meta.url));
    const sourceAgentDir = path.join(scriptDir, "..", "agents");
    const seed = await seedOfficeFromRepo({ sourceAgentDir, host, port });
    if (seed.seeded.length > 0) {
      console.log(`Agentes sembrados en Pixel Office: ${seed.seeded.length} (${seed.seeded.join(", ")})`);
    }
    if (seed.failed.length > 0) {
      console.log(`[WARN] No se pudieron sembrar ${seed.failed.length} agente(s): ${seed.failed[0].error}`);
    }
  }
  return 0;
}

async function runStop({ paths }) {
  const port = resolvePixelPort({ paths });
  const host = process.env.PIXEL_OFFICE_HOST || "127.0.0.1";
  const result = await stopPixelOffice({ pidPath: paths.pixelPidPath, port, host });
  if (result.stopped) {
    console.log(`Pixel Office detenido (PID ${result.pid}).`);
  } else if (result.running) {
    console.log(`Pixel Office sigue activo${result.reason ? ` (${result.reason})` : ""}; detenlo manualmente.`);
    return 1;
  } else {
    console.log("Pixel Office no estaba en ejecución.");
  }
  return 0;
}

async function runInstall({ options, paths }) {
  const scriptDir = path.dirname(fileURLToPath(import.meta.url));
  const repoDir = path.resolve(options.repoDir || process.env.BRUCE_REPO_DIR || path.dirname(scriptDir));
  const sourceAgentsDir = path.join(repoDir, "agents");
  if (!fs.existsSync(sourceAgentsDir)) {
    throw new Error(`No se encontró ${sourceAgentsDir}; ejecuta el instalador desde el repositorio.`);
  }
  if (paths.configPath.endsWith(".jsonc")) {
    throw new Error(
      "Este instalador edita opencode.json (JSON estándar), no opencode.jsonc. Indica --config con una ruta .json."
    );
  }
  if (!fs.existsSync(paths.configPath) && fs.existsSync(paths.opencodeJsoncPath)) {
    throw new Error(
      `Existe ${paths.opencodeJsoncPath} y no ${paths.configPath}. Convierte a JSON o indica --config para evitar conflictos.`
    );
  }

  let existingConfig = null;
  if (fs.existsSync(paths.configPath)) {
    existingConfig = readJsonFile(paths.configPath);
  }
  const existingKeyInfo = getExistingOpenRouterKey(existingConfig);

  const dryRun = options.dryRun;
  const interactive = Boolean(process.stdin.isTTY && process.stdout.isTTY);
  const keyInfo = await resolveApiKey({
    options,
    existingKey: existingKeyInfo.key,
    existingSource: existingKeyInfo.source,
    dryRun,
    interactive,
  });

  // Plan de agentes (sin escribir)
  const agentPlan = options.skipAgents
    ? null
    : syncAgents({
        sourceDir: sourceAgentsDir,
        destDir: paths.agentsDir,
        dryRun: true,
      });

  // Detección previa
  let opencodeInfo = null;
  try {
    opencodeInfo = detectOpencode({
      explicitPath: options.opencodeBin,
      env: process.env,
      home: os.homedir(),
    });
  } catch (err) {
    throw err;
  }
  const needOpenCode = !opencodeInfo && !options.skipOpencode;
  const npmOk = npmAvailable();
  if ((needOpenCode || !options.skipPixelOffice) && !npmOk) {
    throw new Error("npm no está disponible; instala Node.js ≥ 18 (con npm) antes de continuar.");
  }

  let pixelPkg = null;
  let pixelNpmRoot = null;
  if (!options.skipPixelOffice) {
    try {
      pixelNpmRoot = getNpmGlobalRoot();
      pixelPkg = detectPixelPackage(pixelNpmRoot);
    } catch {}
  }
  const pixelAppInstalled = fs.existsSync(path.join(paths.pixelAppDir, "server", "index.ts"));
  const pixelNeedPackage =
    !options.skipPixelOffice &&
    (!pixelPkg ||
      options.forcePixel ||
      (options.pixelVersion && options.pixelVersion !== "latest" && pixelPkg.version !== options.pixelVersion));

  const port = resolvePixelPort({ paths, explicitPort: options.port });
  const host = process.env.PIXEL_OFFICE_HOST || "127.0.0.1";

  // Plan visible (sin secretos)
  console.log(`Plan de instalación (${process.platform} ${process.arch}, Node ${process.version})`);
  console.log(`  Repositorio:   ${repoDir}`);
  if (opencodeInfo) {
    console.log(
      `  OpenCode:      ya instalado${opencodeInfo.version ? ` (${opencodeInfo.version})` : ""} — ${opencodeInfo.path}`
    );
  } else if (options.skipOpencode) {
    console.log("  OpenCode:      instalación omitida (--skip-opencode)");
  } else {
    console.log(`  OpenCode:      se instalará con npm (${OPENCODE_PACKAGE})`);
  }
  const keyPlanText = {
    skip: "sin cambios (--skip-key)",
    keep: "se conserva la API key existente (oculta)",
    replace: "se configurará/actualizará la API key (oculta)",
    stdin: "se leerá la API key por stdin (oculta)",
    prompt: "se solicitará la API key por teclado (oculta)",
    missing: "sin API key (se podrá configurar después)",
  }[keyInfo.action];
  console.log(`  OpenRouter:    ${keyPlanText}`);
  console.log(
    `  Config:        ${paths.configPath}${fs.existsSync(paths.configPath) ? " (se respaldará si cambia)" : " (se creará con permisos 0600)"}`
  );
  if (options.skipAgents) {
    console.log("  Agentes:       sincronización omitida (--skip-agents)");
  } else {
    const newCount = agentPlan.entries.filter((e) => e.action === "new").length;
    const updCount = agentPlan.entries.filter((e) => e.action === "updated").length;
    console.log(
      `  Agentes:       ${agentPlan.total} en total (${newCount} nuevos, ${updCount} actualizados, ${agentPlan.unchanged} sin cambios) → ${paths.agentsDir}`
    );
    if (agentPlan.backupDir) console.log(`  Respaldo:      ${agentPlan.backupDir}`);
  }
  if (options.skipPixelOffice) {
    console.log("  Pixel Office:  omitido (--skip-pixel-office)");
  } else {
    const pkgText = pixelNeedPackage
      ? `se instalará ${PIXEL_PACKAGE}${options.pixelVersion ? `@${options.pixelVersion}` : ""} (npm global)`
      : `paquete ${PIXEL_PACKAGE} ${pixelPkg.version} ya disponible`;
    console.log(
      `  Pixel Office:  ${pkgText}; app=${pixelAppInstalled ? "actualizar" : "instalar"} en ${paths.pixelAppDir}; plugin=${paths.pixelPluginPath}; puerto=${host}:${port}; arranque=${options.noStart ? "no" : "sí"}; siembra=${options.noStart || options.noSeed ? "no" : `sí (${agentPlan?.total ?? listAgentFiles(sourceAgentsDir).length} agentes)`}`
    );
  }
  if (keyInfo.warning && !dryRun) console.log(`  Aviso:         ${keyInfo.warning}`);

  if (dryRun) {
    console.log("\n[dry-run] Sin cambios aplicados.");
    return 0;
  }

  if (!options.yes) {
    if (!interactive) {
      throw new Error("Se requiere --yes en entornos no interactivos para aplicar cambios.");
    }
    const ok = await askYesNo("\n¿Aplicar el plan? [y/N] ");
    if (!ok) {
      console.log("Cancelado sin cambios.");
      return 0;
    }
  }

  // 1) OpenCode CLI
  let opencodeResult = null;
  if (needOpenCode) {
    opencodeResult = ensureOpencodeInstalled({
      explicitPath: options.opencodeBin,
      env: process.env,
      home: os.homedir(),
    });
    console.log(`[OK] OpenCode instalado: ${opencodeResult.path}`);
  }

  // 2) Configuración OpenCode + OpenRouter
  const manageKey = keyInfo.action !== "skip";
  const merged = mergeOpenRouterConfig(existingConfig, {
    apiKey: keyInfo.key,
    forceDefaultAgent: options.forceDefaultAgent,
    manageKey,
  });
  const writeResult = writeConfigIfChanged(paths.configPath, merged.config);
  if (writeResult.changed) {
    console.log(`[OK] Configuración actualizada: ${paths.configPath}`);
    if (writeResult.backupPath) console.log(`     Respaldo: ${writeResult.backupPath}`);
  } else {
    console.log(`[OK] Configuración sin cambios: ${paths.configPath}`);
  }
  if (merged.migratedLegacy) {
    console.log("[OK] Configuración legacy de OpenRouter migrada a providers.openrouter.settings");
  }
  for (const w of merged.warnings) console.log(`[WARN] ${w}`);
  if (keyInfo.warning) console.log(`[WARN] ${keyInfo.warning}`);

  // 3) Agentes
  let agentsResult = null;
  if (!options.skipAgents) {
    agentsResult = syncAgents({
      sourceDir: sourceAgentsDir,
      destDir: paths.agentsDir,
    });
    console.log(
      `[OK] Agentes: ${agentsResult.copied} copiados/actualizados, ${agentsResult.unchanged} sin cambios → ${paths.agentsDir}`
    );
    if (agentsResult.backupDir) console.log(`     Respaldo de agentes: ${agentsResult.backupDir}`);
  }

  // 4) Pixel Office
  let pixelResult = null;
  let pixelStart = null;
  if (!options.skipPixelOffice) {
    const pkg = ensurePixelPackage({
      pixelVersion: options.pixelVersion,
      force: options.forcePixel,
      env: process.env,
    });
    console.log(`[OK] Paquete Pixel Office ${pkg.version}: ${pkg.dir}`);
    pixelResult = installPixelOfficeApp({
      pkgDir: pkg.dir,
      appDir: paths.pixelAppDir,
      pluginPath: paths.pixelPluginPath,
      port,
      forceDeps: options.forcePixel,
      themeDir: path.join(repoDir, "pixel-office-theme", "dist"),
    });
    console.log(`[OK] Pixel Office instalado (OpenCode-only): plugin ${paths.pixelPluginPath}`);
    console.log(`     App: ${paths.pixelAppDir}`);
    if (pixelResult.themeApplied) {
      console.log("     Tema: Cyberpunk 2077 (Night City) aplicado");
    } else {
      console.log("     Tema: Cyberpunk 2077 no encontrado; se usa el tema base del paquete");
    }
    if (!options.noStart) {
      pixelStart = await startPixelOffice({
        appDir: paths.pixelAppDir,
        port,
        host,
        pidPath: paths.pixelPidPath,
        logPath: paths.pixelLogPath,
        open: !options.noOpen,
      });
      if (pixelStart.alreadyRunning) {
        console.log(`[OK] Pixel Office ya estaba activo en ${pixelStart.url}`);
      } else {
        console.log(`[OK] Pixel Office iniciado (PID ${pixelStart.pid}) en ${pixelStart.url}`);
        console.log(`     Log: ${paths.pixelLogPath}`);
      }
      if (!options.noSeed) {
        const seed = await seedOfficeFromRepo({
          sourceAgentDir: sourceAgentsDir,
          host,
          port,
        });
        if (seed.seeded.length > 0) {
          console.log(`[OK] ${seed.seeded.length} agentes sembrados en Pixel Office`);
        }
        if (seed.failed.length > 0) {
          console.log(`[WARN] No se pudieron sembrar ${seed.failed.length} agente(s): ${seed.failed[0].error}`);
        }
      }
    } else {
      console.log("[INFO] Pixel Office instalado sin arrancar (--no-start).");
    }
  }

  console.log("\nInstalación completada.");
  console.log(`  Dashboard: ${pixelStart?.url || `http://${host}:${port}/`}`);
  console.log(`  Agentes:   ${paths.agentsDir}`);
  if (opencodeResult || opencodeInfo) {
    const oc = opencodeResult || opencodeInfo;
    console.log(`  OpenCode:  ${oc.path}`);
  } else {
    console.log("  OpenCode:  instálalo o añade el binario al PATH (--opencode-bin).");
  }
  if (keyInfo.action === "missing") {
    console.log("  OpenRouter: sin API key; ejecuta de nuevo el instalador o usa /connect en OpenCode.");
  }
  if (paths.configPath && fs.existsSync(paths.configPath)) {
    try {
      const cfg = readJsonFile(paths.configPath);
      const state = getExistingOpenRouterKey(cfg);
      if (state.source === "legacy") {
        console.log("  Nota: la API key sigue en formato legacy porque se usó --skip-key.");
      }
    } catch {}
  }
  console.log("  Gestión:   node scripts/install_office.mjs status | start | stop");
  return 0;
}

export async function main(argv = process.argv.slice(2)) {
  const { command, options } = parseArgs(argv);
  if (command === "help") {
    printHelp();
    return 0;
  }
  if (command === "version") {
    console.log(`install_office.mjs v${INSTALLER_VERSION}`);
    return 0;
  }
  const configPath = options.config || process.env.OPENCODE_CONFIG || null;
  const paths = getPaths({ home: os.homedir(), configPath });
  if (options.agentsDir) paths.agentsDir = path.resolve(options.agentsDir);

  if (command === "status") return runStatus({ options, paths });
  if (command === "start") return runStart({ options, paths });
  if (command === "stop") return runStop({ options, paths });
  return runInstall({ options, paths });
}

const isEntryPoint =
  process.argv[1] && path.resolve(process.argv[1]) === fileURLToPath(import.meta.url);

if (isEntryPoint) {
  main()
    .then((code) => {
      process.exitCode = code ?? 0;
    })
    .catch((err) => {
      console.error(`[ERROR] ${err?.message || err}`);
      process.exitCode = 1;
    });
}
