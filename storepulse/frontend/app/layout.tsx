import type { Metadata } from "next";
import { ThemeProvider } from "@/components/theme-provider";
import "./globals.css";
import { SessionGuard } from "@/components/session-guard";

export const metadata: Metadata = {
  title: "StorePulse — Voice of Store Intelligence",
  description: "Turn every store voice into intelligent action with real-time retail feedback intelligence.",
};

export default function RootLayout({ children }: LayoutProps<"/">) {
  return (
    <html lang="en" data-scroll-behavior="smooth" className="dark h-full" suppressHydrationWarning>
      <body className="min-h-full flex flex-col bg-light-surface text-light-on-surface dark:bg-dark-surface dark:text-dark-on-surface">
        <ThemeProvider><SessionGuard />{children}</ThemeProvider>
      </body>
    </html>
  );
}
