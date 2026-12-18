export const destinations = {
  customer: "/customer",
  staff: "/staff",
  manager: "/dashboard",
  owner: "/owner",
} as const;
export type Portal = keyof typeof destinations;
export function matches(portal: Portal, role: string) {
  return (
    (portal === "owner" ? role === "admin" : role === portal) ||
    (portal === "customer" && role === "user")
  );
}
export function homeFor(role: string) {
  const portal = (Object.keys(destinations) as Portal[]).find((p) =>
    matches(p, role),
  );
  return portal ? destinations[portal] : "/login";
}
