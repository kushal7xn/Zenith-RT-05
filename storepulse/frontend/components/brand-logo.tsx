import Link from "next/link";
import { AudioLines } from "lucide-react";

export function BrandLogo({ light = false }: { light?: boolean }) {
  return (
    <Link href="/" className={`brand ${light ? "brand-light" : ""}`} aria-label="StorePulse home">
      <span className="brand-mark"><AudioLines size={21} strokeWidth={2.5} /></span>
      <span>store<span className="brand-accent">pulse</span></span>
    </Link>
  );
}
