import { useState } from "react";
import { Play } from "lucide-react";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { NONEXISTENT_ID, findMerchant } from "@/lib/customers";
import { CAPABILITIES, capabilityLabel, filterScenarios } from "@/lib/scenarios";
import { cn } from "@/lib/utils";
import { useSession } from "@/state/session";

function customerName(id) {
  if (id === NONEXISTENT_ID) return "Account does not exist";
  return findMerchant(id)?.trade_name ?? "unknown account";
}

function Label({ children }) {
  return (
    <div className="font-mono text-[10px] uppercase tracking-[0.14em] text-muted-foreground">
      {children}
    </div>
  );
}

function ScenarioCard({ scenario, onRun }) {
  const titleId = `scenario-${scenario.id}`;
  const [first, ...rest] = scenario.messages;
  return (
    <article
      aria-labelledby={titleId}
      className={cn(
        "flex flex-col gap-3 rounded-lg border bg-background p-4",
        scenario.recommended ? "border-foreground/40 shadow-sm" : "border-border",
      )}
    >
      <div className="flex items-start justify-between gap-3">
        <div className="flex min-w-0 flex-col gap-1.5">
          <div className="flex flex-wrap items-center gap-1.5">
            {scenario.recommended && <Badge variant="solid">Recommended</Badge>}
            {scenario.challenge && <Badge>Challenge scenario</Badge>}
            {scenario.messages.length > 1 && <Badge>{scenario.messages.length} messages</Badge>}
          </div>
          <h2 id={titleId} className="text-[14px] font-semibold leading-snug">
            {scenario.title}
          </h2>
          <div className="font-mono text-[11.5px] text-muted-foreground">
            {scenario.customer} · {customerName(scenario.customer)}
          </div>
        </div>
        <Button
          variant="outline"
          size="sm"
          onClick={() => onRun(scenario)}
          aria-label={`Run ${scenario.title}`}
        >
          <Play aria-hidden />
          Run
        </Button>
      </div>

      <div className="flex flex-col gap-1.5">
        <Label>Message</Label>
        <p className="rounded-md border border-border bg-surface px-3 py-2 text-[13px]">{first}</p>
        {rest.length > 0 && (
          <ol className="flex flex-col gap-1 text-[12.5px] text-muted-foreground" aria-label="Next messages">
            {rest.map((message, i) => (
              <li key={i}>
                <span className="font-mono text-[11px]">then {i + 2}.</span> {message}
              </li>
            ))}
          </ol>
        )}
      </div>

      <div className="flex flex-col gap-1.5">
        <Label>Expected</Label>
        <p className="text-[12.5px] leading-relaxed text-muted-foreground">{scenario.expected}</p>
      </div>

      <div className="mt-auto flex flex-col gap-1.5">
        <Label>Capabilities shown</Label>
        <ul className="flex flex-wrap gap-1.5" aria-label="Capabilities shown">
          {scenario.capabilities.map((tag) => (
            <li key={tag}>
              <Badge variant="outline">{capabilityLabel(tag)}</Badge>
            </li>
          ))}
        </ul>
      </div>
    </article>
  );
}

// Scenarios (US3): curated starting points. Run opens the Playground with the scenario's
// customer in a new conversation and sends its first message (FR-034).
export function Scenarios({ onOpenPlayground }) {
  const { runScenario } = useSession();
  const [capability, setCapability] = useState("");
  const shown = filterScenarios(capability);

  function run(scenario) {
    runScenario(scenario);
    onOpenPlayground?.();
  }

  const filters = [{ tag: "", label: "All" }, ...CAPABILITIES];

  return (
    <div className="flex min-h-0 flex-1 flex-col">
      <header className="border-b border-border px-6 py-4">
        <h1 className="text-[15px] font-semibold">Scenarios</h1>
        <p className="text-[13px] text-muted-foreground">
          Curated examples: pick one and run it in the Playground with the right merchant.
        </p>
      </header>

      <div className="scroll-thin min-h-0 flex-1 overflow-y-auto px-6 py-5">
        <div className="mx-auto flex max-w-5xl flex-col gap-4">
          <p className="text-[13px] text-muted-foreground">
            These are starting points: anything can be asked in the Playground.
          </p>

          <div className="flex flex-wrap gap-1.5" role="group" aria-label="Filter by capability">
            {filters.map(({ tag, label }) => (
              <Button
                key={tag || "all"}
                size="sm"
                variant={capability === tag ? "default" : "outline"}
                aria-pressed={capability === tag}
                onClick={() => setCapability(tag)}
              >
                {label}
              </Button>
            ))}
          </div>

          <p className="text-[12px] text-muted-foreground" aria-live="polite">
            {shown.length === 1 ? "1 scenario" : `${shown.length} scenarios`}
            {capability ? ` showing ${capabilityLabel(capability)}` : ""}
          </p>

          <div className="grid grid-cols-1 gap-3 lg:grid-cols-2">
            {shown.map((scenario) => (
              <ScenarioCard key={scenario.id} scenario={scenario} onRun={run} />
            ))}
          </div>
        </div>
      </div>
    </div>
  );
}
