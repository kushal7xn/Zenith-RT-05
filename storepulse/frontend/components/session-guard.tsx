"use client";
import { useEffect } from "react";
import { createClient } from "@/lib/supabase/client";
import { dashboardCache } from "@/lib/api/read-cache";

export function SessionGuard() {
  useEffect(() => {
    const protectedPage = () =>
      /^\/(owner|customer|staff|dashboard)(\/|$)/.test(location.pathname);
    const restore = (event: PageTransitionEvent) => {
      if (event.persisted && protectedPage()) location.reload();
    };
    let identity: string | undefined;
    const { data } = createClient().auth.onAuthStateChange((event, session) => {
      const changed = identity && identity !== session?.user.id;
      identity = session?.user.id;
      if (event === "SIGNED_OUT" || changed) {
        dashboardCache.reset();
        if (protectedPage()) location.replace("/login");
      }
    });
    window.addEventListener("pageshow", restore);
    return () => {
      data.subscription.unsubscribe();
      window.removeEventListener("pageshow", restore);
    };
  }, []);
  return null;
}
