import { Suspense } from "react";
import FeedbackClient from "./feedback-client";

export const instant = false;

export default function FeedbackPage() {
  return <Suspense fallback={<div className="loading-screen" role="status">Loading feedback…</div>}><FeedbackClient /></Suspense>;
}
