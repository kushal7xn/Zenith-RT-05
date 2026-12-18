"use client";

import { useEffect } from "react";
import Link from "next/link";
import { AlertTriangle, RefreshCw } from "lucide-react";
import { Button } from "@/components/ui/button";

export default function AppError({ error, reset }: { error: Error & { digest?: string }; reset: () => void }) {
  useEffect(() => {
    console.error("StorePulse page failed to render.", error);
  }, [error]);

  return (
    <main className="error-page">
      <div className="error-card">
        <span className="error-icon"><AlertTriangle size={21} /></span>
        <p className="eyebrow">STOREPULSE</p>
        <h1>This page couldn’t load</h1>
        <p>Something went wrong while opening this page. You can try again or return to the StorePulse home page.</p>
        {error.digest && <small className="error-reference">Reference: {error.digest}</small>}
        <div className="error-actions"><Button onClick={reset}><RefreshCw size={15} /> Try again</Button><Link className="button button-secondary" href="/">Back to home</Link></div>
      </div>
    </main>
  );
}
