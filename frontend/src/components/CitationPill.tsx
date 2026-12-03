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
      className="inline-flex items-center gap-1 mx-0.5 px-1.5 py-0.5 rounded-md border border-teal-200 bg-teal-50/90 text-teal-800 hover:bg-teal-100 hover:border-teal-300 focus:outline-none focus:ring-2 focus:ring-teal-500/40 font-mono text-[11px] font-medium align-baseline transition-colors cursor-pointer"
    >
      <span>{display}</span>
      <ArrowUpRight className="w-3 h-3 text-teal-600 shrink-0" />
    </button>
  );
}
