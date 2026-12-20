import type { Agent } from "./useOfficeState";

// Mapa de visualización id/rol -> etiqueta en español.
// No modifica ids ni datos: solo cómo se pinta cada agente en la oficina.

export type OfficeZoneKey =
  | "direccion"
  | "operaciones"
  | "ciberseguridad"
  | "desarrollo"
  | "sistemas"
  | "datos"
  | "reportes"
  | "prompts";

export const OFFICE_ZONES: Record<OfficeZoneKey, { label: string; detail: string }> = {
  direccion: { label: "Dirección", detail: "Admin. General" },
  operaciones: { label: "Operaciones Red Team", detail: "Pentester · Ing. Social (OSINT)" },
  ciberseguridad: { label: "Ciberseguridad", detail: "Muro de controles" },
  desarrollo: { label: "Desarrollo", detail: "Mesa de código" },
  sistemas: { label: "Sistemas", detail: "Rack de servidores" },
  datos: { label: "B. de Datos", detail: "Archivo y bóveda" },
  reportes: { label: "Reportes", detail: "Mesa de informes" },
  prompts: { label: "Prompts", detail: "Biblioteca" },
};

type RoleDef = {
  key: string;
  label: string;
  zone: OfficeZoneKey;
  aliases: string[];
};

const ROLE_DEFS: RoleDef[] = [
  { key: "admin-general", label: "Admin. General", zone: "direccion", aliases: ["admingeneral", "admingene", "admin"] },
  { key: "sys-engineer", label: "Sistemas", zone: "sistemas", aliases: ["sysengineer", "sysengine", "syseng", "sistemas", "sistema"] },
  { key: "sec-engineer", label: "Ciberseguridad", zone: "ciberseguridad", aliases: ["secengineer", "seceng", "ciberseguridad", "seguridad"] },
  { key: "pentester", label: "Pentester", zone: "operaciones", aliases: ["pentester", "pentest", "redteam"] },
  { key: "db-engineer", label: "B. de Datos", zone: "datos", aliases: ["dbengineer", "dbenginee", "dbengine", "basededatos", "datos"] },
  { key: "dev-engineer", label: "Desarrollo", zone: "desarrollo", aliases: ["devengineer", "devengine", "deveng", "desarrollo", "developerengineer"] },
  { key: "soceng-engineer", label: "Ing. Social", zone: "operaciones", aliases: ["socengengineer", "soceng", "socialengineer", "ingenierosocial"] },
  { key: "report-engineer", label: "Reportes", zone: "reportes", aliases: ["reportengineer", "reporteng", "reportes", "reporte"] },
  { key: "prompt-engineer", label: "Prompts", zone: "prompts", aliases: ["promptengineer", "prompteng", "prompts", "prompt"] },
  { key: "verifier", label: "Verificador", zone: "ciberseguridad", aliases: ["verifier", "verificador", "verificar"] },
  { key: "explore", label: "Explorador", zone: "operaciones", aliases: ["explore", "explorador", "explorer"] },
  { key: "coder", label: "Código", zone: "desarrollo", aliases: ["coder", "codigo", "code"] },
  { key: "fable", label: "Consultor", zone: "direccion", aliases: ["fable", "consultor"] },
  { key: "general", label: "General", zone: "direccion", aliases: ["general"] },
];

const stripAccents = (value: string) =>
  value.normalize("NFD").replace(/[\u0300-\u036f]/g, "");

const compact = (value?: string) =>
  stripAccents(value || "").toLowerCase().replace(/[^a-z0-9]+/g, "");

const lastSegment = (value?: string) => {
  const text = (value || "").trim();
  if (!text) return "";
  const parts = text.split(":");
  return parts[parts.length - 1] || text;
};

const candidateValues = (agent: Agent): string[] => [
  agent.role || "",
  lastSegment(agent.name),
  agent.name || "",
  lastSegment(agent.id),
  agent.id || "",
  lastSegment(agent.alias),
  agent.alias || "",
];

const findRoleDef = (agent: Agent): RoleDef | null => {
  const candidates = candidateValues(agent).map(compact).filter(Boolean);

  for (const def of ROLE_DEFS) {
    if (candidates.some((candidate) => def.aliases.includes(candidate))) {
      return def;
    }
  }
  for (const def of ROLE_DEFS) {
    if (
      candidates.some((candidate) =>
        def.aliases.some((alias) => alias.length >= 6 && candidate.startsWith(alias))
      )
    ) {
      return def;
    }
  }
  for (const def of ROLE_DEFS) {
    if (
      candidates.some((candidate) =>
        def.aliases.some((alias) => alias.length >= 6 && candidate.includes(alias))
      )
    ) {
      return def;
    }
  }
  return null;
};

const looksLikeOpaqueId = (value: string) => {
  const compactValue = compact(value);
  return (
    /^ses[0-9a-z]{8,}$/.test(compactValue) ||
    /^[0-9a-f]{12,}$/.test(compactValue) ||
    compactValue.includes("session")
  );
};

const humanize = (value: string) => {
  const segment = lastSegment(value)
    .replace(/^ses[_-][0-9a-z]+[_-]?/i, "")
    .replace(/[-_]+/g, " ")
    .replace(/\s+/g, " ")
    .trim();
  if (!segment || looksLikeOpaqueId(segment) || /^agent\s*\d+$/i.test(segment)) {
    return "";
  }
  return segment
    .split(" ")
    .filter(Boolean)
    .map((word) =>
      /^[A-Z]{2,}$/.test(word)
        ? word
        : word.charAt(0).toUpperCase() + word.slice(1).toLowerCase()
    )
    .join(" ");
};

export const getAgentRoleDef = (agent: Agent) => findRoleDef(agent);

export const getAgentDisplayLabel = (agent: Agent): string => {
  const def = findRoleDef(agent);
  if (def) return def.label;

  for (const candidate of candidateValues(agent)) {
    const label = humanize(candidate);
    if (label) return label;
  }
  return "Agente";
};

export const getAgentRoleKey = (agent: Agent): string => {
  const def = findRoleDef(agent);
  return def ? def.key : `label:${getAgentDisplayLabel(agent).toLowerCase()}`;
};

export const getAgentZoneKey = (agent: Agent): OfficeZoneKey | null =>
  findRoleDef(agent)?.zone ?? null;

export const getAgentZoneLabel = (agent: Agent): string => {
  const zone = getAgentZoneKey(agent);
  return zone ? OFFICE_ZONES[zone].label : "Oficina Red Team";
};

/**
 * Una sola aparición por rol en la oficina: si varias sesiones comparten
 * rol, se representa una vez (la más reciente). Los datos siguen intactos
 * en sesiones/paneles; solo cambia la representación en la sala.
 */
export const dedupeAgentsForOffice = (agents: Agent[]): Agent[] => {
  // Representante estable: el primero observado para cada rol. Cuando ese
  // agente desaparece del estado, el siguiente del mismo rol pasa a salir.
  const byRole = new Map<string, Agent>();

  agents.forEach((agent) => {
    const key = getAgentRoleKey(agent);
    if (!byRole.has(key)) {
      byRole.set(key, agent);
    }
  });

  return Array.from(byRole.values());
};

const STATUS_LABELS: Record<string, string> = {
  idle: "En espera",
  waiting: "En espera",
  working: "En misión",
  work: "En misión",
  running: "En misión",
  busy: "Ocupado",
  active: "Activo",
  thinking: "Pensando",
  planning: "Planificando",
  error: "Error",
  failed: "Error",
  retry: "Reintentando",
  completed: "Completado",
  done: "Completado",
  pending: "Pendiente",
  online: "En línea",
  offline: "Sin conexión",
  connected: "Conectado",
  disconnected: "Desconectado",
};

export const translateStatus = (status?: string, fallback = "En espera"): string => {
  const raw = (status || "").trim();
  if (!raw) return fallback;
  const key = stripAccents(raw).toLowerCase();
  return STATUS_LABELS[key] || raw;
};

export const translateStatusUpper = (status?: string, fallback = "EN ESPERA"): string =>
  translateStatus(status, fallback).toUpperCase();
