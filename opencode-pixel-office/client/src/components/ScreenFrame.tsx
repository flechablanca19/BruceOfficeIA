import { PixiScene } from "../PixiScene";
import { BossBox } from "./BossBox";
import type { Agent, Interaction, SessionInfo, TodoSummary } from "../useOfficeState";
import {
  OFFICE_ZONES,
  getAgentDisplayLabel,
  getAgentZoneKey,
  type OfficeZoneKey,
} from "../displayLabels";

type ScreenFrameProps = {
  bossMessageText: string;
  bossStatus: string;
  agents: Agent[];
  interactions: Interaction[];
  sessions: SessionInfo[];
  activeSessionId: string | null;
  lastTodoSummary: TodoSummary | null;
  selectedAgentId: string | null;
  onSelectAgent: (id: string | null) => void;
  activeTab?: "opencode" | "claude";
};

const ScreenFrame = ({
  bossMessageText,
  bossStatus,
  agents,
  interactions,
  sessions,
  activeSessionId,
  lastTodoSummary,
  selectedAgentId,
  onSelectAgent,
  activeTab,
}: ScreenFrameProps) => {
  const peopleByZone = new Map<OfficeZoneKey | "otros", Set<string>>();
  agents.forEach((agent) => {
    const zone = getAgentZoneKey(agent) ?? "otros";
    const people = peopleByZone.get(zone) ?? new Set<string>();
    people.add(getAgentDisplayLabel(agent));
    peopleByZone.set(zone, people);
  });

  const zoneChips: { key: string; text: string }[] = (Object.keys(OFFICE_ZONES) as OfficeZoneKey[]).map((zoneKey) => {
    const zone = OFFICE_ZONES[zoneKey];
    const people = Array.from(peopleByZone.get(zoneKey) ?? []);
    return {
      key: zoneKey,
      text: people.length > 0 ? `${zone.label} · ${people.join(", ")}` : `${zone.label} · ${zone.detail}`,
    };
  });
  const otros = Array.from(peopleByZone.get("otros") ?? []);
  if (otros.length > 0) {
    zoneChips.push({ key: "otros", text: `Oficina Red Team · ${otros.join(", ")}` });
  }

  return (
    <div className="flex flex-col gap-4">
      <BossBox message={bossMessageText} status={bossStatus} />
      <div className="pixi-wrapper">
        <div className="w-full flex justify-center bg-[#101615] rounded-lg overflow-hidden">
          <PixiScene
            agents={agents}
            interactions={interactions}
            sessions={sessions}
            activeSessionId={activeSessionId}
            lastTodoSummary={lastTodoSummary}
            selectedAgentId={selectedAgentId}
            onSelectAgent={onSelectAgent}
            activeTab={activeTab}
          />
        </div>
      </div>
      <div className="zone-legend" aria-label="Zonas de la oficina Red Team">
        <span className="zone-legend-title">Zonas de la oficina</span>
        {zoneChips.map((chip) => (
          <span className="zone-chip" key={chip.key}>
            <span className="zone-led" aria-hidden="true" />
            {chip.text}
          </span>
        ))}
      </div>
    </div>
  );
};

export { ScreenFrame };
