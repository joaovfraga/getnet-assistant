import { Activity, ListChecks, MessageSquare } from "lucide-react";
import { ThemeToggle } from "@/components/ThemeToggle";
import { cn } from "@/lib/utils";

function NavTab({ active, onClick, icon, children }) {
  return (
    <button
      type="button"
      onClick={onClick}
      aria-current={active ? "page" : undefined}
      className={cn(
        "flex items-center gap-2 rounded-md px-3 py-2 text-sm font-medium focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring",
        active
          ? "bg-primary text-primary-foreground"
          : "text-muted-foreground hover:bg-accent hover:text-foreground",
      )}
    >
      {icon}
      {children}
    </button>
  );
}

export function Shell({ tab, onTab, controls, children }) {
  return (
    <div className="flex h-screen min-h-0 bg-background">
      <aside className="flex w-[284px] shrink-0 flex-col border-r border-border bg-surface">
        <div className="scroll-thin flex min-h-0 flex-1 flex-col gap-5 overflow-y-auto p-4">
          <div className="flex items-baseline px-1 pt-1 select-none">
            <span className="font-mono text-[15px] font-semibold tracking-tight text-foreground">
              GETNET
            </span>
            <span className="font-mono text-[15px] text-muted-foreground">/agent-studio</span>
          </div>

          <nav className="flex flex-col gap-1" aria-label="Studio sections">
            <NavTab
              active={tab === "playground"}
              onClick={() => onTab("playground")}
              icon={<MessageSquare className="size-4" aria-hidden />}
            >
              Playground
            </NavTab>
            <NavTab
              active={tab === "scenarios"}
              onClick={() => onTab("scenarios")}
              icon={<ListChecks className="size-4" aria-hidden />}
            >
              Scenarios
            </NavTab>
            <NavTab
              active={tab === "evals"}
              onClick={() => onTab("evals")}
              icon={<Activity className="size-4" aria-hidden />}
            >
              Evals &amp; Observability
            </NavTab>
          </nav>

          {controls}
        </div>

        <div className="shrink-0 px-4 pb-4 pt-2">
          <ThemeToggle />
        </div>
      </aside>

      <div className="flex min-h-0 flex-1 flex-col">
        <div className="flex min-h-0 flex-1 flex-col">{children}</div>
      </div>
    </div>
  );
}
