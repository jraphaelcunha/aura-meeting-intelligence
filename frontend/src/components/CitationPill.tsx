"use client";

import { ArrowUpRight } from "lucide-react";
import type { Citation } from "@/lib/types";

interface CitationPillProps {
  citation: Citation;
  label?: string;
  onClick: (citation: Citation) => void;
}

export function CitationPill({ citation, label, onClick }: CitationPillProps) {
  const display =
    label ||
    `[${citation.short_code} @ ${citation.timestamp_label} | ${citation.speaker}]`;

  return (
    <button
      type="button"
      onClick={() => onClick(citation)}
      title={`Jump to ${citation.short_code} at ${citation.timestamp_label} (${citation.speaker})`}
      className="inline-flex items-center gap-1 mx-0.5 px-1.5 py-0.5 rounded-md border border-teal-300/75 bg-teal-50/75 backdrop-blur-sm text-teal-900 shadow-[0_1px_3px_rgba(15,23,42,0.06),inset_0_1px_0_rgba(255,255,255,0.85)] hover:bg-teal-100/85 hover:border-teal-400/80 focus:outline-none focus:ring-2 focus:ring-teal-500/40 font-mono text-[11px] font-medium align-baseline transition-all cursor-pointer"
    >
      <span>{display}</span>
      <ArrowUpRight className="w-3 h-3 text-teal-600 shrink-0" />
    </button>
  );
}
