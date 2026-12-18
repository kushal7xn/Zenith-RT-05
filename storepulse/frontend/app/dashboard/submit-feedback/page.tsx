import { redirect } from "next/navigation";

// The proxy routes each signed-in user to their own submission form.
export default function SubmissionAlias() {
  redirect("/customer");
}
