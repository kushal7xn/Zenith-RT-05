import Link from "next/link";
import {
  Activity,
  ArrowRight,
  MessageSquare,
  ClipboardList,
  ShieldCheck,
  Crown,
} from "lucide-react";

const portals = [
  {
    role: "customer",
    name: "Customer",
    description: "Send feedback and follow your requests.",
    icon: MessageSquare,
  },
  {
    role: "staff",
    name: "Store staff",
    description: "Track store issues and report fixes.",
    icon: ClipboardList,
  },
  {
    role: "manager",
    name: "Manager",
    description: "Review analytics and verify resolutions.",
    icon: ShieldCheck,
  },
  {
    role: "owner",
    name: "Company Owner",
    description: "Review manager requests and store assignments.",
    icon: Crown,
  },
];

export default function Login() {
  return (
    <main className="bg-telemetry-grid flex min-h-screen items-center justify-center bg-light-surface p-5 font-body text-light-on-surface dark:bg-dark-surface dark:text-dark-on-surface">
      <div className="w-full max-w-xl">
        <Link
          href="/"
          className="inline-flex items-center gap-2 font-headline text-title-lg"
        >
          <Activity className="text-light-primary dark:text-cyan" />
          StorePulse
        </Link>
        <h1 className="mt-8 font-headline text-headline-lg">
          Choose your workspace
        </h1>
        <p className="mb-6 mt-2 text-light-on-surface-variant dark:text-dark-on-surface-variant">
          Sign in with the role assigned to your account.
        </p>
        <div className="grid gap-3">
          {portals.map(({ role, name, description, icon: Icon }) => (
            <Link
              key={role}
              href={"/login/" + role}
              className="group flex items-center gap-4 rounded-lg border border-light-outline bg-light-surface-container p-5 transition-colors hover:border-electric-blue dark:border-dark-outline dark:bg-dark-surface-container dark:hover:border-cyan"
            >
              <span className="rounded-lg bg-electric-blue/10 p-3 text-light-primary dark:text-cyan">
                <Icon />
              </span>
              <span className="flex-1">
                <strong className="font-headline text-title-lg">{name}</strong>
                <span className="block text-sm text-light-on-surface-variant dark:text-dark-on-surface-variant">
                  {description}
                </span>
              </span>
              <ArrowRight className="transition-transform group-hover:translate-x-1" />
            </Link>
          ))}
        </div>
      </div>
    </main>
  );
}
