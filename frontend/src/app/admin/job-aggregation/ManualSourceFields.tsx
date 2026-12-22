"use client";

import { ExternalLink } from "lucide-react";
import { inputClass } from "@/components/AuthCard";
import type { AggregationSource } from "@/lib/api";
import { PROVIDER_HELPERS } from "./helpers";
import { getPublicBoardUrl } from "./linkDetector";

export default function ManualSourceFields({
  source,
  providerId,
  boardId,
  boardDescId,
  companyId,
  companyDescId,
  boardError,
  companyError,
  extractedNotice,
  onProviderChange,
  onBoardChange,
  onCompanyChange,
}: {
  source: AggregationSource;
  providerId: string;
  boardId: string;
  boardDescId: string;
  companyId: string;
  companyDescId: string;
  boardError?: string;
  companyError?: string;
  extractedNotice: boolean;
  onProviderChange: (provider: AggregationSource["provider"]) => void;
  onBoardChange: (value: string) => void;
  onCompanyChange: (value: string) => void;
}) {
  const providerMeta = PROVIDER_HELPERS[source.provider];
  const publicBoardUrl = getPublicBoardUrl(source.provider, source.board);

  return (
    <div className="space-y-3">
      <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-3">
        <div className="space-y-1.5 text-sm font-medium text-foreground">
          <label htmlFor={providerId}>Provider</label>
          <select
            id={providerId}
            className={inputClass}
            value={source.provider}
            onChange={(event) =>
              onProviderChange(
                event.target.value as AggregationSource["provider"]
              )
            }
          >
            {(
              Object.keys(PROVIDER_HELPERS) as AggregationSource["provider"][]
            ).map((key) => (
              <option key={key} value={key}>
                {PROVIDER_HELPERS[key].label}
              </option>
            ))}
          </select>
        </div>

        <div className="space-y-1.5 text-sm font-medium text-foreground">
          <label htmlFor={boardId}>Board identifier</label>
          <input
            id={boardId}
            className={inputClass}
            value={source.board}
            maxLength={100}
            placeholder={providerMeta.placeholder}
            aria-invalid={Boolean(boardError)}
            aria-describedby={boardDescId}
            onChange={(event) => onBoardChange(event.target.value)}
          />
          {boardError ? (
            <p
              id={boardDescId}
              role="alert"
              className="text-xs font-normal text-destructive"
            >
              {boardError}
            </p>
          ) : extractedNotice ? (
            <p
              id={boardDescId}
              role="status"
              className="text-xs font-normal text-emerald-700 dark:text-emerald-300"
            >
              We extracted the identifier from your link.
            </p>
          ) : (
            <p
              id={boardDescId}
              className="text-xs font-normal text-muted-foreground"
            >
              {providerMeta.helper}
            </p>
          )}
        </div>

        <div className="space-y-1.5 text-sm font-medium text-foreground">
          <label htmlFor={companyId}>Company name</label>
          <input
            id={companyId}
            className={inputClass}
            value={source.company_name}
            maxLength={200}
            placeholder="Acme"
            aria-invalid={Boolean(companyError)}
            aria-describedby={companyError ? companyDescId : undefined}
            onChange={(event) => onCompanyChange(event.target.value)}
          />
          {companyError && (
            <p
              id={companyDescId}
              role="alert"
              className="text-xs font-normal text-destructive"
            >
              {companyError}
            </p>
          )}
        </div>
      </div>

      {publicBoardUrl && (
        <div>
          <a
            href={publicBoardUrl}
            target="_blank"
            rel="noopener noreferrer"
            className="inline-flex items-center gap-1.5 rounded text-xs font-medium text-brand hover:underline focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring"
          >
            <span>Open board in new tab</span>
            <ExternalLink className="size-3.5" aria-hidden />
          </a>
        </div>
      )}
    </div>
  );
}
