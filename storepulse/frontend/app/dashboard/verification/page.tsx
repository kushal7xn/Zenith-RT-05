import { Suspense } from "react";
import { PortalPage } from "@/components/workflow/portal";
export const instant = false;
export default function Verification() {
  return (
    <Suspense fallback={<p>Loading verification…</p>}>
      <PortalPage portal="manager" />
    </Suspense>
  );
}
