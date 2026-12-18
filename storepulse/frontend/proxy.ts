import { NextRequest, NextResponse } from "next/server";
import { homeFor } from "@/lib/portals";
import { createServerClient } from "@supabase/ssr";

export async function proxy(request: NextRequest) {
  let response = NextResponse.next({ request: { headers: request.headers } });
  const url = process.env.NEXT_PUBLIC_SUPABASE_URL;
  const key = process.env.NEXT_PUBLIC_SUPABASE_PUBLISHABLE_KEY;

  const path = request.nextUrl.pathname;
  if (path === "/auth/callback") return response;
  if (!url || !key)
    return NextResponse.redirect(new URL("/login", request.url));

  const supabase = createServerClient(url, key, {
    cookies: {
      getAll: () => request.cookies.getAll(),
      setAll(cookiesToSet) {
        cookiesToSet.forEach(({ name, value }) =>
          request.cookies.set(name, value),
        );
        response = NextResponse.next({ request });
        cookiesToSet.forEach(({ name, value, options }) => {
          response.cookies.set(name, value, options);
        });
      },
    },
  });

  const { data, error } = await supabase.auth.getUser();
  const user = error ? null : data.user;
  const redirect = (target: string) => {
    const result = NextResponse.redirect(new URL(target, request.url));
    for (const cookie of response.cookies.getAll()) result.cookies.set(cookie);
    return result;
  };
  if (!user) return redirect("/login");
  const { data: profile } = await supabase
    .from("profiles")
    .select("role,account_status,store_id")
    .eq("id", user.id)
    .maybeSingle();
  if (!profile) return redirect("/login?error=profile");
  if (profile.account_status !== "active") {
    const portal =
      profile.role === "admin"
        ? "owner"
        : profile.role === "staff"
          ? "staff"
          : profile.role === "customer" || profile.role === "user"
            ? "customer"
            : "manager";
    const waiting = new URL("/login/" + portal, request.url);
    waiting.searchParams.set(
      "status",
      profile.account_status === "pending" ? "pending" : "rejected",
    );
    const denied = NextResponse.rewrite(waiting, {
      status: 403,
      headers: { "Cache-Control": "private, no-store" },
    });
    for (const cookie of response.cookies.getAll()) denied.cookies.set(cookie);
    return denied;
  }
  if (["manager", "staff"].includes(profile.role) && !profile.store_id?.trim())
    return redirect("/login/" + profile.role + "?error=store");
  const home = homeFor(profile.role);
  if (path === "/dashboard/submit-feedback")
    return redirect(
      home === "/dashboard" && profile.role === "manager"
        ? "/dashboard/verification?submit=1"
        : home,
    );
  if (
    (path.startsWith("/dashboard/verification") ||
      path.startsWith("/dashboard/team")) &&
    profile.role !== "manager"
  )
    return redirect(home);
  if (
    path !== home &&
    !(home === "/dashboard" && path.startsWith("/dashboard/")) &&
    !(profile.role === "admin" && (path === "/owner" || path.startsWith("/dashboard/")))
  )
    return redirect(home);
  return response;
}

export const config = {
  matcher: [
    "/owner/:path*",
    "/dashboard/:path*",
    "/customer/:path*",
    "/staff/:path*",
  ],
};
