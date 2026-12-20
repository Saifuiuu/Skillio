"use client";

import { useState, type FormEvent } from "react";
import { inputClass } from "@/components/AuthCard";
import { Button } from "@/components/ui/button";
import { SurfaceCard } from "@/components/ui/SurfaceCard";
import type { AggregationSource } from "@/lib/api";
import { PROVIDER_HELPERS, validateManualSource } from "./helpers";

const EMPTY_SOURCE: AggregationSource = {
  provider: "greenhouse",
  board: "",
  company_name: "",
};

export default function ManualRunForm({
  running,
  onStart,
}: {
  running: boolean;
  onStart: (source: AggregationSource) => Promise<void>;
}) {
  const [source, setSource] = useState<AggregationSource>(EMPTY_SOURCE);
  const [fieldErrors, setFieldErrors] = useState<{
    board?: string;
    company_name?: string;
  }>({});

  const providerMeta = PROVIDER_HELPERS[source.provider];

  async function handleSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const errors = validateManualSource(source);
    if (errors.board || errors.company_name) {
      setFieldErrors(errors);
      return;
    }
    setFieldErrors({});
    await onStart({
      provider: source.provider,
      board: source.board.trim(),
      company_name: source.company_name.trim(),
    });
  }

  return (
    <SurfaceCard>
      <form onSubmit={handleSubmit} noValidate className="space-y-4">
        <div>
          <h2 className="font-semibold text-foreground">Run a source adapter</h2>
          <p className="mt-1 text-sm text-muted-foreground">
            Configured company sources run automatically at startup and at 01:00,
            07:00, 13:00 and 21:00 Asia/Karachi. Use this form to trigger an
            additional manual run.
          </p>
        </div>

        <div className="grid gap-4 sm:grid-cols-3">
          <label className="space-y-1.5 text-sm font-medium text-foreground">
            <span>Provider</span>
            <select
              className={inputClass}
              value={source.provider}
              onChange={(event) => {
                setSource({
                  ...source,
                  provider: event.target.value as AggregationSource["provider"],
                });
              }}
            >
              {(Object.keys(PROVIDER_HELPERS) as AggregationSource["provider"][]).map(
                (key) => (
                  <option key={key} value={key}>
                    {PROVIDER_HELPERS[key].label}
                  </option>
                )
              )}
            </select>
          </label>

          <label className="space-y-1.5 text-sm font-medium text-foreground">
            <span>Board/site identifier</span>
            <input
              className={inputClass}
              value={source.board}
              maxLength={100}
              placeholder={providerMeta.placeholder}
              aria-invalid={Boolean(fieldErrors.board)}
              onChange={(event) => {
                const next = event.target.value;
                setSource({ ...source, board: next });
                if (fieldErrors.board) {
                  setFieldErrors((prev) => ({ ...prev, board: undefined }));
                }
              }}
            />
            {fieldErrors.board ? (
              <span role="alert" className="block text-xs font-normal text-destructive">
                {fieldErrors.board}
              </span>
            ) : (
              <span className="block text-xs font-normal text-muted-foreground">
                {providerMeta.helper}
              </span>
            )}
          </label>

          <label className="space-y-1.5 text-sm font-medium text-foreground">
            <span>Company name</span>
            <input
              className={inputClass}
              value={source.company_name}
              maxLength={200}
              placeholder="Acme Corp"
              aria-invalid={Boolean(fieldErrors.company_name)}
              onChange={(event) => {
                setSource({ ...source, company_name: event.target.value });
                if (fieldErrors.company_name) {
                  setFieldErrors((prev) => ({ ...prev, company_name: undefined }));
                }
              }}
            />
            {fieldErrors.company_name && (
              <span role="alert" className="block text-xs font-normal text-destructive">
                {fieldErrors.company_name}
              </span>
            )}
          </label>
        </div>

        <Button type="submit" variant="brand" loading={running}>
          Start aggregation
        </Button>
      </form>
    </SurfaceCard>
  );
}
