import { Database } from "lucide-react";

export function DataUnavailable({
  subject,
  available = false,
  detail,
}: {
  subject: string;
  available?: boolean;
  detail?: string;
}) {
  return (
    <section
      aria-label={`${subject} data availability`}
      className="flex min-h-[300px] w-full items-center justify-center rounded-lg border border-light-outline bg-light-surface-container p-gutter-lg dark:border-dark-outline dark:bg-dark-surface-container"
    >
      <div className="flex max-w-lg flex-col items-center gap-gutter-sm text-center" role="status">
        <Database size={24} className="text-light-primary dark:text-cyan" aria-hidden="true" />
        <h2 className="font-headline text-title-lg text-light-on-surface dark:text-dark-on-surface">{available ? `Live ${subject} connected` : `No live ${subject} available`}</h2>
        <p className="font-body text-body-md text-light-on-surface-variant dark:text-dark-on-surface-variant">
          {detail ?? "The backend and database are not connected. This page will show real data after the integration is provided. No sample values are displayed."}
        </p>
      </div>
    </section>
  );
}
