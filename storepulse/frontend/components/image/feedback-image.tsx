"use client";

export function FeedbackImage({
  url,
  alt = "Attached feedback photo",
  compact = false,
}: {
  url?: string | null;
  alt?: string;
  compact?: boolean;
}) {
  if (!url) return null;
  return (
    <a
      href={url}
      target="_blank"
      rel="noreferrer"
      className="mt-2 inline-block overflow-hidden rounded-md border border-light-outline bg-light-surface-container-low transition hover:opacity-90 dark:border-dark-outline dark:bg-dark-surface-container-low"
      title="Open full-size photo"
    >
      {/* eslint-disable-next-line @next/next/no-img-element */}
      <img
        src={url}
        alt={alt}
        loading="lazy"
        className={
          compact
            ? "h-16 w-16 object-cover"
            : "max-h-56 w-auto max-w-full object-contain"
        }
      />
    </a>
  );
}
