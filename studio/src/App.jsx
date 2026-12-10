import { useState } from "react";
import { Shell } from "@/components/Shell";

// UI scaffold only: the Studio's tabs and data come from spec 005.
export default function App() {
  const [tab, setTab] = useState("playground");

  return (
    <Shell tab={tab} onTab={setTab}>
      <div className="flex flex-1 items-center justify-center p-8 text-sm text-muted-foreground">
        UI scaffold. The Studio is specified in spec 005.
      </div>
    </Shell>
  );
}
