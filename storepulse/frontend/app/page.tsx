"use client";

import Link from "next/link";
import { useState, type PointerEvent as ReactPointerEvent } from "react";
import {
  Activity,
  ArrowRight,
  BadgeCheck,
  BarChart3,
  Brain,
  Check,
  CircleAlert,
  Cpu,
  Globe,
  Headphones,
  Menu,
  MessageSquare,
  Moon,
  Network,
  Radar,
  Rocket,
  ShieldAlert,
  Sparkles,
  Sun,
  X,
  Zap,
} from "lucide-react";
import { useTheme } from "@/components/theme-provider";

const navigation = [
  ["Home", "#home"],
  ["About", "#about"],
  ["Features", "#features"],
  ["How It Works", "#how-it-works"],
] as const;

const features = [
  { icon: Brain, title: "Feedback Intelligence", description: "Automatically categorizes thousands of daily customer comments and staff notes by department, store, and operational theme.", color: "text-light-primary dark:text-cyan", background: "bg-light-primary-container dark:bg-dark-primary-container" },
  { icon: ShieldAlert, title: "Critical Issue Detection", description: "Flags high-severity safety, payment, and compliance incidents the moment multiple stores report matching symptoms.", color: "text-critical", background: "bg-critical/15" },
  { icon: Radar, title: "Emerging Issue Detection", description: "Spots subtle velocity spikes in unusual complaints before they escalate into widespread regional outages.", color: "text-warning", background: "bg-warning/15" },
  { icon: Activity, title: "Sentiment Analysis", description: "Measures emotional polarity and urgency across every store channel, tracking recovery after operational fixes.", color: "text-light-secondary dark:text-cyan", background: "bg-cyan/15" },
  { icon: Globe, title: "Regional Analytics", description: "Benchmarks store health, issue density, and resolution speed across North, South, East, and West districts.", color: "text-light-tertiary dark:text-purple", background: "bg-purple/15" },
  { icon: BadgeCheck, title: "Actionable Recommendations", description: "Generates concrete playbooks with supporting evidence and owner assignments for store managers and HQ teams.", color: "text-success", background: "bg-success/15" },
];

const pipeline = [
  { icon: MessageSquare, title: "Feedback Collection", description: "Ingests POS logs, QR reviews, and customer feedback.", tint: "bg-light-primary dark:bg-dark-primary text-light-on-primary dark:text-dark-on-primary" },
  { icon: Cpu, title: "AI Processing", description: "Extracts entities, store IDs, urgency, and sentiment.", tint: "bg-light-primary-container dark:bg-dark-primary-container text-light-on-primary-container dark:text-dark-on-primary-container" },
  { icon: CircleAlert, title: "Issue Detection", description: "Clusters anomalies and flags emerging spikes early.", tint: "bg-light-primary-container dark:bg-dark-primary-container text-light-on-primary-container dark:text-dark-on-primary-container" },
  { icon: BarChart3, title: "Analytics", description: "Visualizes regional trends, severity, and store velocity.", tint: "bg-light-primary-container dark:bg-dark-primary-container text-light-on-primary-container dark:text-dark-on-primary-container" },
  { icon: Check, title: "Actionable Insights", description: "Routes prioritized fixes with evidence to store teams.", tint: "bg-success/20 text-success" },
];

function Logo() {
  return (
    <Link href="#home" className="flex items-center gap-gutter-sm shrink-0 rounded-full pr-2 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-cyan">
      <span className="grid h-9 w-9 place-items-center rounded-full bg-light-primary text-light-on-primary shadow-md shadow-electric-blue/30 dark:bg-dark-primary dark:text-dark-on-primary">
        <Activity size={20} aria-hidden="true" />
      </span>
      <span className="font-headline text-title-lg tracking-tight text-light-on-surface dark:text-dark-on-surface">StorePulse</span>
    </Link>
  );
}

export default function Home() {
  const { theme, toggleTheme } = useTheme();
  const [mobileMenuOpen, setMobileMenuOpen] = useState(false);
  const [pointer, setPointer] = useState({ x: 0, y: 0 });

  function moveHero(event: ReactPointerEvent<HTMLDivElement>) {
    if (window.matchMedia("(prefers-reduced-motion: reduce)").matches) return;
    const bounds = event.currentTarget.getBoundingClientRect();
    setPointer({
      x: ((event.clientX - bounds.left) / bounds.width - 0.5) * 2,
      y: ((event.clientY - bounds.top) / bounds.height - 0.5) * 2,
    });
  }

  function resetHero() {
    setPointer({ x: 0, y: 0 });
  }

  const coreTransform = `perspective(900px) rotateY(${(pointer.x * 4).toFixed(2)}deg) rotateX(${(-pointer.y * 4).toFixed(2)}deg)`;

  return (
    <div className="relative flex min-h-screen flex-col overflow-x-hidden bg-light-surface text-light-on-surface transition-colors duration-surface-enter dark:bg-dark-surface dark:text-dark-on-surface">
      <div aria-hidden="true" className="pointer-events-none fixed inset-0 z-0 overflow-hidden">
        <div className="absolute -left-40 -top-40 h-[560px] w-[560px] rounded-full bg-electric-blue/10 blur-3xl dark:bg-electric-blue/15" />
        <div className="absolute -right-40 top-1/3 h-[520px] w-[520px] rounded-full bg-cyan/10 blur-3xl dark:bg-cyan/12" />
        <div className="absolute bottom-0 left-1/3 h-[480px] w-[480px] rounded-full bg-purple/10 blur-3xl dark:bg-purple/12" />
      </div>

      <header className="sticky top-4 z-50 px-gutter-md pt-gutter-md md:px-gutter-xl">
        <nav aria-label="Primary Navigation" className="mx-auto flex max-w-7xl items-center justify-between gap-gutter-md rounded-full border border-light-outline/80 bg-light-surface-container/80 px-gutter-lg py-3 shadow-lg shadow-primary-navy/5 backdrop-blur-xl dark:border-dark-outline/80 dark:bg-dark-surface-container/75 dark:shadow-primary-navy/40">
          <Logo />
          <div className="hidden items-center gap-gutter-xl lg:flex">
            {navigation.map(([label, href], index) => (
              <a key={href} href={href} className={`font-body text-label-lg transition-colors duration-state-change hover:text-light-primary dark:hover:text-cyan ${index === 0 ? "text-light-on-surface dark:text-dark-on-surface" : "text-light-on-surface-variant dark:text-dark-on-surface-variant"}`}>{label}</a>
            ))}
          </div>
          <div className="flex shrink-0 items-center gap-gutter-sm">
            <button type="button" onClick={toggleTheme} aria-label={`Switch to ${theme === "dark" ? "light" : "dark"} theme`} className="inline-flex h-10 w-10 items-center justify-center rounded-full border border-light-outline bg-light-surface-container-low text-light-on-surface transition hover:scale-105 dark:border-dark-outline dark:bg-dark-surface-container-high dark:text-dark-on-surface">
              {theme === "dark" ? <Sun size={19} /> : <Moon size={19} />}
            </button>
            <Link href="/login" className="inline-flex items-center justify-center gap-gutter-sm rounded-full bg-light-primary px-gutter-lg py-2.5 font-body text-label-lg text-light-on-primary transition-transform hover:scale-[1.02] active:scale-[0.98] dark:bg-dark-primary dark:text-dark-on-primary">Login</Link>
            <button type="button" onClick={() => setMobileMenuOpen((open) => !open)} aria-label={mobileMenuOpen ? "Close navigation menu" : "Open navigation menu"} aria-expanded={mobileMenuOpen} className="inline-flex h-10 w-10 items-center justify-center rounded-full border border-light-outline bg-light-surface-container-low text-light-on-surface dark:border-dark-outline dark:bg-dark-surface-container-high dark:text-dark-on-surface lg:hidden">
              {mobileMenuOpen ? <X size={20} /> : <Menu size={20} />}
            </button>
          </div>
        </nav>
        {mobileMenuOpen && (
          <div className="mx-auto mt-2 flex max-w-7xl flex-col gap-gutter-sm rounded-lg border border-light-outline bg-light-surface-container/95 p-gutter-md shadow-xl backdrop-blur-xl dark:border-dark-outline dark:bg-dark-surface-container/95 lg:hidden">
            {navigation.map(([label, href]) => (
              <a key={href} href={href} onClick={() => setMobileMenuOpen(false)} className="rounded px-gutter-md py-2 font-body text-label-lg text-light-on-surface-variant hover:bg-light-surface-container-low dark:text-dark-on-surface-variant dark:hover:bg-dark-surface-container-high">{label}</a>
            ))}
          </div>
        )}
      </header>

      <main className="relative z-10 flex-1">
        <section id="home" className="bg-telemetry-grid px-gutter-md pb-section pt-gutter-xl md:px-gutter-xl">
          <div className="mx-auto grid min-h-[78vh] max-w-7xl grid-cols-1 items-center gap-gutter-xl lg:grid-cols-12">
            <div className="flex flex-col gap-gutter-lg lg:col-span-6">
              <div>
                <span role="status" className="inline-flex items-center gap-gutter-sm rounded-full border border-electric-blue/30 bg-light-primary-container px-3.5 py-1.5 font-mono text-mono-sm text-light-on-primary-container dark:bg-dark-primary-container dark:text-dark-on-primary-container">
                  <span className="h-2 w-2 rounded-full bg-cyan" aria-hidden="true" />
                  Voice of Store Intelligence
                </span>
              </div>
              <h1 className="max-w-2xl text-balance font-headline text-display-lg-mobile font-bold text-light-on-surface dark:text-dark-on-surface md:text-display-lg">Turn Every Store Voice Into Intelligent Action.</h1>
              <p className="max-w-prose text-pretty font-body text-body-lg text-light-on-surface-variant dark:text-dark-on-surface-variant">StorePulse transforms customer feedback, staff observations and store conversations into actionable intelligence, helping businesses detect problems earlier and make smarter decisions.</p>
              <div className="flex flex-wrap items-center gap-gutter-md pt-gutter-xs">
                <Link href="/login" className="inline-flex items-center justify-center gap-gutter-sm rounded-full bg-light-primary px-gutter-xl py-3.5 font-body text-label-lg text-light-on-primary shadow-lg shadow-electric-blue/25 transition-transform hover:scale-[1.02] active:scale-[0.98] dark:bg-dark-primary dark:text-dark-on-primary">
                  <Zap size={18} aria-hidden="true" /> Get Started
                </Link>
                <a href="#features" className="inline-flex items-center justify-center gap-gutter-sm rounded-full border border-light-outline bg-light-surface-container/90 px-gutter-xl py-3.5 font-body text-label-lg text-light-on-surface backdrop-blur-md transition-transform hover:scale-[1.02] active:scale-[0.98] dark:border-dark-outline dark:bg-dark-surface-container/80 dark:text-dark-on-surface">
                  Explore StorePulse <ArrowRight size={18} aria-hidden="true" />
                </a>
              </div>
              <div className="grid max-w-lg grid-cols-3 gap-gutter-md border-t border-light-outline pt-gutter-md dark:border-dark-outline">
                <div><p className="font-headline text-title-lg">Unified</p><p className="font-body text-label-sm text-light-on-surface-variant dark:text-dark-on-surface-variant">Feedback channels</p></div>
                <div><p className="font-headline text-title-lg">Early</p><p className="font-body text-label-sm text-light-on-surface-variant dark:text-dark-on-surface-variant">Issue detection</p></div>
                <div><p className="font-headline text-title-lg">Actionable</p><p className="font-body text-label-sm text-light-on-surface-variant dark:text-dark-on-surface-variant">Store insights</p></div>
              </div>
            </div>

            <div className="relative lg:col-span-6">
              <div onPointerMove={moveHero} onPointerLeave={resetHero} className="relative flex min-h-[480px] w-full items-center justify-center overflow-hidden rounded-xl border border-light-outline/80 bg-light-surface-container-low/70 shadow-2xl shadow-electric-blue/10 backdrop-blur-xl dark:border-dark-outline/80 dark:bg-dark-surface-container/50 md:min-h-[540px]">
                <div aria-hidden="true" className="absolute inset-0 grid place-items-center opacity-40">
                  <div className="h-[340px] w-[340px] rounded-full border border-dashed border-electric-blue/60" />
                  <div className="absolute h-[260px] w-[260px] rounded-full border border-cyan/50" />
                  <div className="absolute h-[175px] w-[175px] rounded-full border border-purple/50" />
                  <div className="absolute h-[105px] w-[105px] rounded-full bg-electric-blue/10 blur-2xl" />
                </div>
                <div className="pointer-events-none absolute inset-0 opacity-70" aria-hidden="true">
                  <div className="absolute left-[17%] top-[23%] h-2 w-2 rounded-full bg-cyan shadow-[0_0_16px_4px_#22d3ee80]" />
                  <div className="absolute right-[19%] top-[37%] h-2 w-2 rounded-full bg-electric-blue shadow-[0_0_16px_4px_#3b82f680]" />
                  <div className="absolute bottom-[22%] left-[28%] h-2 w-2 rounded-full bg-purple shadow-[0_0_16px_4px_#8b5cf680]" />
                </div>
                <div className="relative z-10 w-[86%] max-w-md rounded-lg border border-electric-blue/30 bg-light-surface-container/90 p-gutter-lg shadow-2xl backdrop-blur-xl transition-transform duration-150 ease-out dark:bg-dark-surface/85" style={{ transform: coreTransform }}>
                  <div className="mb-gutter-md flex items-center justify-between gap-gutter-sm">
                    <div className="flex items-center gap-gutter-sm"><span className="h-2.5 w-2.5 rounded-full bg-warning" /><span className="font-mono text-mono-sm">DASHBOARD PREVIEW</span></div>
                    <span className="font-mono text-mono-sm text-light-on-surface-variant dark:text-dark-on-surface-variant">AWAITING DATA</span>
                  </div>
                  <div className="mb-gutter-md rounded-md border border-light-outline/60 bg-light-surface-container-low p-gutter-md dark:border-dark-outline/60 dark:bg-dark-surface-container">
                    <div className="mb-2 flex items-baseline justify-between"><span className="font-body text-label-sm text-light-on-surface-variant dark:text-dark-on-surface-variant">Store signal trends</span><span className="font-mono text-mono-sm text-light-on-surface-variant dark:text-dark-on-surface-variant">No data</span></div>
                    <div className="grid h-16 place-items-center rounded border border-dashed border-light-outline dark:border-dark-outline"><span className="font-mono text-mono-sm text-light-on-surface-variant dark:text-dark-on-surface-variant">Connect a data source to view trends</span></div>
                  </div>
                  <div className="flex flex-col gap-gutter-sm">
                    <div className="flex items-center justify-between gap-gutter-sm rounded border border-light-outline/50 bg-light-surface-container-low px-3 py-2 dark:border-dark-outline/50 dark:bg-dark-surface-container-low">
                      <div className="flex items-center gap-gutter-sm"><CircleAlert size={16} className="text-light-on-surface-variant" /><span className="font-body text-label-sm">Store signals will appear here</span></div><span className="font-mono text-mono-sm text-light-on-surface-variant dark:text-dark-on-surface-variant">Awaiting data</span>
                    </div>
                    <div className="flex items-center justify-between gap-gutter-sm rounded border border-light-outline/50 bg-light-surface-container-low px-3 py-2 dark:border-dark-outline/50 dark:bg-dark-surface-container-low">
                      <div className="flex items-center gap-gutter-sm"><Network size={16} className="text-light-on-surface-variant" /><span className="font-body text-label-sm">Connected insights will appear here</span></div><span className="font-mono text-mono-sm text-light-on-surface-variant dark:text-dark-on-surface-variant">Not connected</span>
                    </div>
                  </div>
                </div>
                <div className="animate-float-slow absolute left-5 top-5 z-20 hidden items-center gap-gutter-sm rounded-md border border-light-outline bg-light-surface-container/95 px-3.5 py-2.5 shadow-lg backdrop-blur-lg dark:border-dark-outline dark:bg-dark-surface-container/90 sm:flex">
                  <span className="grid h-8 w-8 place-items-center rounded bg-electric-blue/15 text-electric-blue"><MessageSquare size={18} /></span>
                  <div><p className="font-body text-label-sm">Feedback preview</p><p className="font-mono text-mono-sm text-light-on-surface-variant dark:text-dark-on-surface-variant">Waiting for connected data</p></div>
                </div>
                <div className="animate-float-delayed absolute bottom-5 right-5 z-20 hidden items-center gap-gutter-sm rounded-md border border-light-outline bg-light-surface-container/95 px-3.5 py-2.5 shadow-lg backdrop-blur-lg dark:border-dark-outline dark:bg-dark-surface-container/90 sm:flex">
                  <span className="grid h-8 w-8 place-items-center rounded bg-purple/15 text-purple"><Sparkles size={18} /></span>
                  <div><p className="font-body text-label-sm">Recommended actions</p><p className="font-mono text-mono-sm text-light-on-surface-variant dark:text-dark-on-surface-variant">Available after integration</p></div>
                </div>
              </div>
            </div>
          </div>
        </section>

        <section id="about" className="border-t border-light-outline/60 px-gutter-md py-section dark:border-dark-outline/60 md:px-gutter-xl">
          <div className="mx-auto grid max-w-7xl grid-cols-1 items-center gap-gutter-xl lg:grid-cols-12">
            <div className="flex flex-col gap-gutter-md lg:col-span-5">
              <span className="font-mono text-mono-sm uppercase tracking-wider text-light-primary dark:text-cyan">About StorePulse</span>
              <h2 className="text-balance font-headline text-headline-lg-mobile md:text-headline-lg">Every store speaks. Most enterprises only hear the echoes.</h2>
              <p className="text-pretty font-body text-body-lg text-light-on-surface-variant dark:text-dark-on-surface-variant">Critical operational friction—broken POS scanners, stockout patterns, staffing bottlenecks—surfaces in frontline conversations weeks before it appears in quarterly revenue reports.</p>
              <p className="text-pretty font-body text-body-md text-light-on-surface-variant dark:text-dark-on-surface-variant">StorePulse listens across customer surveys, associate shift logs, and support transcripts in real time, clustering root causes so regional leaders act before small issues compound.</p>
            </div>
            <div className="grid grid-cols-1 items-stretch gap-gutter-lg sm:grid-cols-2 lg:col-span-7">
              <article className="glass-card-glow flex h-full flex-col justify-between gap-gutter-md rounded-lg border border-light-outline bg-light-surface-container p-gutter-lg dark:border-dark-outline dark:bg-dark-surface-container">
                <div className="flex items-center justify-between"><span className="grid h-10 w-10 place-items-center rounded-md bg-light-primary-container text-light-on-primary-container dark:bg-dark-primary-container dark:text-dark-on-primary-container"><Headphones size={20} /></span><span className="font-mono text-mono-sm text-light-on-surface-variant dark:text-dark-on-surface-variant">MULTI-CHANNEL</span></div>
                <div><h3 className="mb-1 font-headline text-title-lg">Unified Voice Ingestion</h3><p className="font-body text-body-md text-light-on-surface-variant dark:text-dark-on-surface-variant">Captures QR feedback, kiosk prompts, staff shift notes, and call transcripts into one normalized stream.</p></div>
              </article>
              <article className="glass-card-glow flex h-full flex-col justify-between gap-gutter-md rounded-lg border border-light-outline bg-light-surface-container p-gutter-lg dark:border-dark-outline dark:bg-dark-surface-container">
                <div className="flex items-center justify-between"><span className="grid h-10 w-10 place-items-center rounded-md bg-light-primary-container text-light-on-primary-container dark:bg-dark-primary-container dark:text-dark-on-primary-container"><Network size={20} /></span><span className="font-mono text-mono-sm text-light-on-surface-variant dark:text-dark-on-surface-variant">ROOT-CAUSE AI</span></div>
                <div><h3 className="mb-1 font-headline text-title-lg">Early Signal Clustering</h3><p className="font-body text-body-md text-light-on-surface-variant dark:text-dark-on-surface-variant">Correlates isolated store mentions across districts to surface systemic failures days ahead of traditional BI.</p></div>
              </article>
            </div>
          </div>
        </section>

        <section id="features" className="border-t border-light-outline/60 bg-light-surface-container-low/60 px-gutter-md py-section dark:border-dark-outline/60 dark:bg-dark-surface-container-low/50 md:px-gutter-xl">
          <div className="mx-auto max-w-7xl">
            <div className="mb-gutter-xl flex max-w-2xl flex-col gap-gutter-sm">
              <span className="font-mono text-mono-sm uppercase tracking-wider text-light-primary dark:text-cyan">Platform Capabilities</span>
              <h2 className="text-balance font-headline text-headline-lg-mobile md:text-headline-lg">Intelligence engineered for multi-store clarity.</h2>
              <p className="font-body text-body-md text-light-on-surface-variant dark:text-dark-on-surface-variant">Six specialized AI engines working together to turn raw frontline noise into prioritized operational decisions.</p>
            </div>
            <div className="grid grid-cols-1 items-stretch gap-gutter-lg md:grid-cols-2 lg:grid-cols-3">
              {features.map(({ icon: Icon, title, description, color, background }) => (
                <article key={title} className="glass-card-glow group flex h-full flex-col gap-gutter-md rounded-lg border border-light-outline bg-light-surface-container p-gutter-lg transition-transform hover:-translate-y-1 dark:border-dark-outline dark:bg-dark-surface-container">
                  <header className="flex items-center gap-gutter-md"><div className={`flex h-11 w-11 shrink-0 items-center justify-center rounded-md transition-transform duration-card-hover group-hover:scale-110 ${background} ${color}`}><Icon size={22} /></div><h3 className="font-headline text-title-lg">{title}</h3></header>
                  <p className="font-body text-body-md text-light-on-surface-variant dark:text-dark-on-surface-variant">{description}</p>
                </article>
              ))}
            </div>
          </div>
        </section>

        <section id="how-it-works" className="border-t border-light-outline/60 px-gutter-md py-section dark:border-dark-outline/60 md:px-gutter-xl">
          <div className="mx-auto max-w-7xl">
            <div className="mb-gutter-xl flex max-w-2xl flex-col gap-gutter-sm">
              <span className="font-mono text-mono-sm uppercase tracking-wider text-light-primary dark:text-cyan">Intelligence Pipeline</span>
              <h2 className="text-balance font-headline text-headline-lg-mobile md:text-headline-lg">From raw store conversation to resolved action in five steps.</h2>
            </div>
            <div className="relative">
              <svg className="pointer-events-none absolute left-0 top-11 z-0 hidden h-6 w-full lg:block" preserveAspectRatio="none" aria-hidden="true">
                <line x1="8%" y1="12" x2="92%" y2="12" stroke="#3B82F6" strokeOpacity="0.25" strokeWidth="2" />
                <line x1="8%" y1="12" x2="92%" y2="12" stroke="#22D3EE" strokeWidth="2" className="animate-flow-line" />
              </svg>
              <div className="relative z-10 grid grid-cols-1 items-stretch gap-gutter-md sm:grid-cols-2 lg:grid-cols-5">
                {pipeline.map(({ icon: Icon, title, description, tint }) => (
                  <article key={title} className="glass-card-glow flex h-full flex-col gap-gutter-sm rounded-lg border border-light-outline bg-light-surface-container p-gutter-md dark:border-dark-outline dark:bg-dark-surface-container">
                    <div className={`flex h-11 w-11 items-center justify-center rounded-full shadow-md shadow-electric-blue/30 ${tint}`}><Icon size={20} /></div>
                    <h3 className="font-headline text-title-md">{title}</h3>
                    <p className="font-body text-body-md text-light-on-surface-variant dark:text-dark-on-surface-variant">{description}</p>
                  </article>
                ))}
              </div>
            </div>
          </div>
        </section>

        <section id="cta" className="border-t border-light-outline/60 px-gutter-md py-section dark:border-dark-outline/60 md:px-gutter-xl">
          <div className="mx-auto flex max-w-5xl flex-col items-center gap-gutter-lg rounded-xl border border-electric-blue/30 bg-light-surface-container p-gutter-xl text-center shadow-2xl shadow-electric-blue/10 dark:bg-dark-surface-container md:p-16">
            <span className="font-mono text-mono-sm uppercase tracking-wider text-light-primary dark:text-cyan">Ready For Deployment</span>
            <h2 className="max-w-2xl text-balance font-headline text-display-md-mobile md:text-display-md">Make Every Store Better With Intelligence.</h2>
            <p className="max-w-xl text-pretty font-body text-body-lg text-light-on-surface-variant dark:text-dark-on-surface-variant">Connect your store feedback channels in minutes and surface critical operational insights before they impact customers.</p>
            <Link href="/login" className="inline-flex items-center justify-center gap-gutter-sm rounded-full bg-light-primary px-gutter-xl py-4 font-body text-label-lg text-light-on-primary shadow-lg shadow-electric-blue/30 transition-transform hover:scale-[1.03] active:scale-[0.98] dark:bg-dark-primary dark:text-dark-on-primary"><Rocket size={18} /> Get Started</Link>
          </div>
        </section>
      </main>

      <footer className="relative z-10 border-t border-light-outline bg-light-surface-container-low px-gutter-md py-gutter-xl dark:border-dark-outline dark:bg-dark-surface-container-low md:px-gutter-xl">
        <div className="mx-auto grid max-w-7xl grid-cols-1 gap-gutter-xl md:grid-cols-3">
          <div><Logo /><p className="mt-gutter-md max-w-sm font-body text-body-md text-light-on-surface-variant dark:text-dark-on-surface-variant">Voice of Store Intelligence. Built for the 2026 Enterprise AI Hackathon.</p></div>
          <div className="grid grid-cols-2 gap-gutter-lg">
            <div className="flex flex-col gap-gutter-sm"><h3 className="font-headline text-label-lg">Navigation</h3>{navigation.slice(1).map(([label, href]) => <a key={href} href={href} className="font-body text-label-sm text-light-on-surface-variant hover:text-light-primary dark:text-dark-on-surface-variant dark:hover:text-cyan">{label}</a>)}</div>
            <div className="flex flex-col gap-gutter-sm"><h3 className="font-headline text-label-lg">Contact &amp; Hackathon</h3><span className="font-mono text-mono-sm text-light-on-surface-variant dark:text-dark-on-surface-variant">hello@storepulse.ai</span><span className="font-body text-body-md text-light-on-surface-variant dark:text-dark-on-surface-variant">San Francisco, CA · Enterprise AI Track</span><Link href="/login" className="font-body text-label-sm text-light-on-surface-variant hover:text-light-primary dark:text-dark-on-surface-variant dark:hover:text-cyan">Prototype login</Link></div>
          </div>
          <div className="flex flex-col items-start gap-gutter-sm md:items-end"><span className="font-mono text-mono-sm text-light-on-surface-variant dark:text-dark-on-surface-variant">VOICE OF STORE</span><strong className="font-headline text-title-lg">Listen. Understand. <span className="text-light-primary dark:text-cyan">Act.</span></strong></div>
        </div>
        <div className="mx-auto mt-gutter-xl flex max-w-7xl flex-wrap items-center justify-between gap-gutter-md border-t border-light-outline pt-gutter-md font-mono text-mono-sm text-light-on-surface-variant dark:border-dark-outline dark:text-dark-on-surface-variant">
          <span>© 2026 StorePulse Intelligence. All rights reserved.</span><span>Dual-Theme Design System Active</span><a href="#home" className="hover:text-light-primary dark:hover:text-cyan">Back to top ↑</a>
        </div>
      </footer>
    </div>
  );
}
