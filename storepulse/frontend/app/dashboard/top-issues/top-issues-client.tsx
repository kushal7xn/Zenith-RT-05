"use client";

import { Heading, Live } from "@/components/dashboard/dashboard-data-page";
import { Ranking } from "@/components/dashboard/insights";
import type { Breakdown } from "@/lib/api/dashboard";

export default function TopIssuesClient() {
  return (
    <>
      <Heading title="Top 5 issues" />
      <Live<Breakdown> path="breakdown" label="Issue rankings">
        {(data) => <Ranking issues={data.issues} />}
      </Live>
    </>
  );
}
