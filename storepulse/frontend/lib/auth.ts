export const PROFILE_CHANGED_EVENT = "storepulse-profile-change";

export type Profile = {
  name: string;
  email: string;
  role: string;
};

export const defaultProfile: Profile = {
  name: "",
  email: "",
  role: "",
};

export async function signInWithPassword(email: string, password: string) {
  const { createClient } = await import("@/lib/supabase/client");
  return createClient().auth.signInWithPassword({ email, password });
}

export async function sendPasswordReset(email: string, next = "/dashboard") {
  const { createClient } = await import("@/lib/supabase/client");
  return createClient().auth.resetPasswordForEmail(email, {
    redirectTo: `${window.location.origin}/auth/callback?next=${encodeURIComponent(next)}`,
  });
}

export async function signInWithGoogle(next = "/dashboard") {
  const { createClient } = await import("@/lib/supabase/client");
  const redirectUrl = `${window.location.origin}/auth/callback?next=${encodeURIComponent(next)}`;
  return createClient().auth.signInWithOAuth({
    provider: "google",
    options: {
      redirectTo: redirectUrl,
      queryParams: { prompt: "select_account" },
    },
  });
}

export async function signOut() {
  const { createClient } = await import("@/lib/supabase/client");
  const { dashboardCache } = await import("@/lib/api/read-cache");
  dashboardCache.reset();
  const {error}=await createClient().auth.signOut({scope:"local"});
  if(error) throw error;
  window.dispatchEvent(new Event(PROFILE_CHANGED_EVENT));
}

export async function getBrowserSession() {
  const { createClient } = await import("@/lib/supabase/client");
  const { data, error } = await createClient().auth.getSession();
  return { session: data.session, error };
}

export function readProfile(): Profile {
  return defaultProfile;
}

export function saveProfile() {
  window.dispatchEvent(new Event(PROFILE_CHANGED_EVENT));
}
