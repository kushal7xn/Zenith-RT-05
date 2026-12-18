"use client";

import { Box, Live, muted } from "@/components/dashboard/dashboard-data-page";
import { useTheme } from "@/components/theme-provider";

export default function ProfileScreen() {
  const { theme, setTheme } = useTheme();

  return (
    <>
      <header className="flex flex-col gap-1">
        <span className="font-mono text-mono-sm uppercase tracking-wider text-light-primary dark:text-cyan">
          Account Settings
        </span>
        <h2 className="font-headline text-headline-lg-mobile text-light-on-surface dark:text-dark-on-surface md:text-headline-lg">
          Profile &amp; Preferences
        </h2>
        <p className="font-body text-body-md text-light-on-surface-variant dark:text-dark-on-surface-variant">
          Your signed-in StorePulse account and browser preferences.
        </p>
      </header>

      <Live<{
        full_name: string | null;
        email: string | null;
        role: string;
        id: string;
        created_at: string;
        updated_at: string;
      }>
        path="profile"
        label="Account information"
      >
        {(profile) => (
          <Box title={profile.full_name || profile.email || "Account"}>
            <dl className="grid gap-5 sm:grid-cols-2">
              {Object.entries({
                Email: profile.email,
                Role: profile.role,
                "Account ID": profile.id,
                "Member since": new Date(
                  profile.created_at,
                ).toLocaleDateString(),
                "Last updated": new Date(profile.updated_at).toLocaleString(),
              }).map(([name, value]) => (
                <div key={name}>
                  <dt className={muted}>{name}</dt>
                  <dd className="mt-1 break-all font-medium">
                    {value || "Not provided"}
                  </dd>
                </div>
              ))}
            </dl>
          </Box>
        )}
      </Live>

      <section className="flex flex-col gap-gutter-sm rounded-lg border border-light-outline bg-light-surface-container p-gutter-lg dark:border-dark-outline dark:bg-dark-surface-container">
        <label
          htmlFor="pref-theme-select"
          className="font-headline text-title-lg"
        >
          Interface Theme
        </label>
        <p className="font-body text-body-sm text-light-on-surface-variant dark:text-dark-on-surface-variant">
          This display preference is stored in this browser and does not use
          backend data.
        </p>
        <select
          id="pref-theme-select"
          value={theme}
          onChange={(event) =>
            setTheme(event.target.value === "light" ? "light" : "dark")
          }
          className="w-full max-w-sm rounded-md border border-light-outline bg-light-surface-container-low px-3.5 py-2.5 font-body text-body-md focus:outline-none focus-visible:ring-2 focus-visible:ring-cyan dark:border-dark-outline dark:bg-dark-surface-container-low"
        >
          <option value="dark">Midnight Navy (Dark Mode)</option>
          <option value="light">Alabaster Crisp (Light Mode)</option>
        </select>
      </section>
    </>
  );
}
