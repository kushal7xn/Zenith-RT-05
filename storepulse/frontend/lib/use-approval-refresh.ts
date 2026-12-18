import { useEffect, useState } from "react";

// Schedule the next read after the previous one settles, even on slow connections.
export function useApprovalRefresh(
  saving: string,
  load: (signal: AbortSignal) => Promise<void>,
) {
  const [revision, refresh] = useState(0);
  useEffect(() => {
    if (saving) return;
    const controller = new AbortController();
    let timer: ReturnType<typeof setTimeout> | undefined;
    let busy = false;
    async function run() {
      if (busy || controller.signal.aborted) return;
      clearTimeout(timer);
      busy = true;
      try {
        await load(controller.signal);
      } finally {
        busy = false;
        if (!controller.signal.aborted) timer = setTimeout(run, 5000);
      }
    }
    void run();
    window.addEventListener("focus", run);
    return () => {
      window.removeEventListener("focus", run);
      clearTimeout(timer);
      controller.abort();
    };
  }, [revision, saving, load]);
  return () => refresh((n) => n + 1);
}
