"use client";

import { useId, useState } from "react";
import { ChevronDown, ChevronUp, HelpCircle } from "lucide-react";
import { SUPPORTED_PROVIDERS } from "./linkDetector";

export default function IdentifierHelp() {
  const [open, setOpen] = useState(false);
  const panelId = useId();

  return (
    <div className="border-t border-border/60 pt-3">
      <button
        type="button"
        aria-expanded={open}
        aria-controls={panelId}
        onClick={() => setOpen((v) => !v)}
        className="inline-flex cursor-pointer items-center gap-1.5 rounded px-1 py-0.5 text-xs font-medium text-brand hover:underline focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring"
      >
        <HelpCircle className="size-3.5" aria-hidden />
        <span>How do I find the identifier?</span>
        {open ? (
          <ChevronUp className="size-3.5" aria-hidden />
        ) : (
          <ChevronDown className="size-3.5" aria-hidden />
        )}
      </button>

      {open && (
        <div
          id={panelId}
          className="mt-3 space-y-3 rounded-2xl border border-border bg-muted/40 p-4 text-xs text-muted-foreground"
        >
          <ol className="list-decimal space-y-1 pl-4 text-foreground">
            <li>Open the company&apos;s careers page.</li>
            <li>Click any job&apos;s Apply or View job link.</li>
            <li>Copy the link from the address bar and paste it above.</li>
          </ol>

          <div className="overflow-x-auto rounded-xl border border-border bg-card">
            <table className="w-full min-w-[380px] text-left text-xs">
              <thead className="border-b border-border bg-muted/50 text-foreground">
                <tr>
                  <th className="px-3 py-2 font-semibold">Provider</th>
                  <th className="px-3 py-2 font-semibold">Example link</th>
                  <th className="px-3 py-2 font-semibold">Identifier</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-border/60">
                {SUPPORTED_PROVIDERS.map((item) => (
                  <tr key={item.provider}>
                    <td className="px-3 py-2 font-medium text-foreground">
                      {item.label}
                    </td>
                    <td className="px-3 py-2 font-mono text-[11px] break-all">
                      {item.exampleUrl}
                    </td>
                    <td className="px-3 py-2 font-mono text-[11px] font-medium text-foreground">
                      {item.identifier}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>

          <p className="text-muted-foreground">
            Only public job boards are fetched. Sites whose robots.txt disallows
            access are skipped automatically.
          </p>
        </div>
      )}
    </div>
  );
}
