import { NextRequest, NextResponse } from "next/server";
import { createClient } from "@/lib/supabase/server";
import { destinations, matches, type Portal } from "@/lib/portals";

export async function GET(request: NextRequest) {
  const code = request.nextUrl.searchParams.get("code");
  const next = request.nextUrl.searchParams.get("next");
  const portal = (Object.keys(destinations) as Portal[]).find(
    (p) => destinations[p] === next,
  );
  const redirect = (path: string) =>
    NextResponse.redirect(new URL(path, request.url));
  if (!portal || !code) return redirect("/login?error=auth");
  const client = await createClient();
  const { data, error } = await client.auth.exchangeCodeForSession(code);
  if (error || !data.user) return redirect("/login/" + portal + "?error=auth");
  const { data: profile } = await client
    .from("profiles")
    .select("role,account_status")
    .eq("id", data.user.id)
    .maybeSingle();
  if (!profile || !matches(portal, profile.role)) {
    await client.auth.signOut({ scope: "local" });
    return redirect(
      "/login/" + portal + "?error=" + (profile ? "role" : "auth"),
    );
  }
  if (profile.account_status !== "active") {
    await client.auth.signOut({ scope: "local" });
    return redirect(
      "/login/" +
        portal +
        "?status=" +
        (profile.account_status === "pending" ? "pending" : "rejected"),
    );
  }
  return redirect(destinations[portal]);
}
