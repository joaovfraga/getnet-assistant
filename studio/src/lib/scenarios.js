// Guided scenarios (US3, data-model §8, contracts/studio.md §3). The list lives in the Studio's
// own code; tests/unit/test_studio_scenarios.py checks the challenge messages against the golden set.
import scenarios from "@/data/scenarios.json";

export const SCENARIOS = scenarios;

// Filter values, in display order, with their labels
export const CAPABILITIES = [
  { tag: "knowledge", label: "Knowledge base" },
  { tag: "web_search", label: "Web search" },
  { tag: "merchant_data", label: "Merchant data" },
  { tag: "multi_agent", label: "Multi-agent" },
  { tag: "history", label: "History" },
  { tag: "handoff", label: "Handoff" },
  { tag: "security", label: "Security" },
  { tag: "isolation", label: "Customer isolation" },
  { tag: "language", label: "Language" },
  { tag: "unknown_account", label: "Unknown account" },
];

const LABELS = Object.fromEntries(CAPABILITIES.map((c) => [c.tag, c.label]));

export function capabilityLabel(tag) {
  return LABELS[tag] ?? tag;
}

/** Scenarios showing `capability` (all when empty), Recommended first, otherwise in file order. */
export function filterScenarios(capability, list = SCENARIOS) {
  const shown = capability ? list.filter((s) => s.capabilities.includes(capability)) : list;
  return [...shown.filter((s) => s.recommended), ...shown.filter((s) => !s.recommended)];
}

export function findScenario(id, list = SCENARIOS) {
  return list.find((s) => s.id === id) ?? null;
}

/**
 * The next message of the conversation's scenario (data-model §6, `scenario.nextIndex`):
 * `{ scenario, index, total, message }`, or null when there is no scenario or its messages are
 * exhausted.
 */
export function nextSuggestion(conversation, list = SCENARIOS) {
  const ref = conversation?.scenario;
  if (!ref) return null;
  const scenario = findScenario(ref.id, list);
  if (!scenario) return null;
  const message = scenario.messages[ref.nextIndex];
  if (message === undefined) return null;
  return { scenario, index: ref.nextIndex, total: scenario.messages.length, message };
}
