import { Suspense } from "react";
import RoleLogin from "../role-login";
export default function LoginPage() {
  return (
    <Suspense fallback={<p>Loading sign in…</p>}>
      <RoleLogin portal="customer" />
    </Suspense>
  );
}
