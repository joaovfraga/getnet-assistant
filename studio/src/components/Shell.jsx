import { MessageSquare } from "lucide-react";
import { ThemeToggle } from "@/components/ThemeToggle";
import { cn } from "@/lib/utils";

function NavTab({ active, onClick, icon, children }) {
  return (
    <button
      type="button"
      onClick={onClick}
      aria-current={active ? "page" : undefined}
      className={cn(
        "flex items-center gap-2 rounded-md px-3 py-2 text-sm font-medium transition-colors focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring focus-visible:ring-offset-2 focus-visible:ring-offset-surface",
        active
          ? "bg-brand text-brand-foreground"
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
      <aside className="flex w-[284px] shrink-0 flex-col gap-5 border-r border-border bg-surface p-4">
        <div className="flex items-baseline gap-2 px-1 pt-1 select-none">
          <span className="font-mono text-[15px] font-semibold tracking-tight text-foreground">
            Getnet
          </span>
          <span className="font-mono text-[15px] text-muted-foreground">Agent Studio</span>
        </div>

        <nav className="flex flex-col gap-1" aria-label="Studio sections">
          <NavTab
            active={tab === "playground"}
            onClick={() => onTab("playground")}
            icon={<MessageSquare className="size-4" aria-hidden />}
          >
            Playground
          </NavTab>
        </nav>

        {controls}

        <div className="flex-1" />
        <ThemeToggle />
      </aside>

      <div className="flex min-h-0 flex-1 flex-col">
        <div className="flex min-h-0 flex-1 flex-col">{children}</div>
      </div>
    </div>
  );
}
