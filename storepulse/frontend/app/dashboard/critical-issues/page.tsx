import { Suspense } from "react";
import FeedbackScreen from "../feedback/feedback-client";
export const instant = false;
export default function Critical() {
  return (
    <Suspense fallback={<p>Loading incidents…</p>}>
      <FeedbackScreen />
    </Suspense>
  );
}
