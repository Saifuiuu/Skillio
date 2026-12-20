"use client";

import { useId, useState, type FormEvent } from "react";
import { CheckCircle2, AlertCircle } from "lucide-react";
import { inputClass } from "@/components/AuthCard";
import { Button } from "@/components/ui/button";
import { SurfaceCard } from "@/components/ui/SurfaceCard";
import { Tabs, type TabItem } from "@/components/ui/Tabs";
import type { AggregationSource } from "@/lib/api";
import { PROVIDER_HELPERS, validateManualSource } from "./helpers";
import IdentifierHelp from "./IdentifierHelp";
import {
  SUPPORTED_BOARDS_TEXT,
  detectJobBoardLink,
  suggestCompanyName,
} from "./linkDetector";
import ManualSourceFields from "./ManualSourceFields";

type InputMode = "link" | "manual";

const MODE_TABS: TabItem<InputMode>[] = [
  { value: "link", label: "Paste careers page link" },
  { value: "manual", label: "Enter details manually" },
];

const EMPTY_SOURCE: AggregationSource = {
  provider: "greenhouse",
  board: "",
  company_name: "",
};

const EXAMPLE_LINK = "https://jobs.lever.co/acme";

export default function ManualRunForm({
  running,
  onStart,
}: {
  running: boolean;
  onStart: (source: AggregationSource) => Promise<void>;
}) {
  const [mode, setMode] = useState<InputMode>("link");
  const [linkInput, setLinkInput] = useState("");
  const [source, setSource] = useState<AggregationSource>(EMPTY_SOURCE);
  const [companyEditedManually, setCompanyEditedManually] = useState(false);
  const [extractedNotice, setExtractedNotice] = useState(false);
  const [submittedOnce, setSubmittedOnce] = useState(false);

  const linkId = useId();
  const linkDescId = useId();
  const providerId = useId();
  const boardId = useId();
  const boardDescId = useId();
  const companyId = useId();
  const companyDescId = useId();

  const detectedFromLink = detectJobBoardLink(linkInput);
  const trimmedLink = linkInput.trim();
  const linkRequiredError =
    mode === "link" && submittedOnce && !trimmedLink
      ? "Paste a careers page link to continue."
      : undefined;
  const unrecognizedLink =
    mode === "link" && Boolean(trimmedLink) && !detectedFromLink;

  const manualErrors = validateManualSource(source);
  const isValid =
    !manualErrors.board &&
    !manualErrors.company_name &&
    (mode === "manual" || Boolean(trimmedLink));

  const showBoardError =
    Boolean(manualErrors.board) && (submittedOnce || Boolean(source.board));
  const showCompanyError =
    Boolean(manualErrors.company_name) && submittedOnce;

  function applyDetected(
    provider: AggregationSource["provider"],
    board: string
  ) {
    setSource((prev) => ({
      provider,
      board,
      company_name: companyEditedManually
        ? prev.company_name
        : suggestCompanyName(board),
    }));
  }

  function handleLinkChange(value: string) {
    setLinkInput(value);
    setExtractedNotice(false);
    const detected = detectJobBoardLink(value);
    if (detected) {
      applyDetected(detected.provider, detected.board);
    } else if (!value.trim()) {
      setSource((prev) => ({
        ...prev,
        board: "",
        company_name: companyEditedManually ? prev.company_name : "",
      }));
    }
  }

  function handleBoardChange(value: string) {
    const detected = detectJobBoardLink(value);
    if (detected && (value.includes("/") || /http/i.test(value) || value.includes("."))) {
      applyDetected(detected.provider, detected.board);
      setExtractedNotice(true);
      return;
    }
    setExtractedNotice(false);
    setSource((prev) => ({
      ...prev,
      board: value,
      company_name: companyEditedManually
        ? prev.company_name
        : suggestCompanyName(value),
    }));
  }

  function handleFillExample() {
    setSubmittedOnce(false);
    setCompanyEditedManually(false);
    setExtractedNotice(false);
    setLinkInput(EXAMPLE_LINK);
    setSource({
      provider: "lever",
      board: "acme",
      company_name: "Acme",
    });
  }

  async function handleSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    setSubmittedOnce(true);
    if (!isValid || running) return;
    await onStart({
      provider: source.provider,
      board: source.board.trim(),
      company_name: source.company_name.trim(),
    });
  }

  const providerLabel = PROVIDER_HELPERS[source.provider].label;

  return (
    <SurfaceCard>
      <form onSubmit={handleSubmit} noValidate className="space-y-5">
        <div className="flex flex-wrap items-start justify-between gap-3">
          <div>
            <h2 className="font-semibold text-foreground">Run a source adapter</h2>
            <p className="mt-1 text-sm text-muted-foreground">
              Configured company sources run automatically at startup and at
              01:00, 07:00, 13:00 and 21:00 Asia/Karachi. Use this form to run
              an extra check for one job board.
            </p>
          </div>
          <Button
            type="button"
            variant="outline"
            size="sm"
            onClick={handleFillExample}
          >
            Fill example
          </Button>
        </div>

        <div className="overflow-x-auto max-w-full pb-1">
          <Tabs
            items={MODE_TABS}
            value={mode}
            onChange={(nextMode) => {
              setMode(nextMode);
              setSubmittedOnce(false);
            }}
            aria-label="Job board input mode"
          />
        </div>

        {mode === "link" && (
          <div className="space-y-4">
            <div className="space-y-1.5 text-sm font-medium text-foreground">
              <label htmlFor={linkId}>Careers page link</label>
              <input
                id={linkId}
                type="url"
                className={inputClass}
                value={linkInput}
                placeholder="https://jobs.lever.co/acme"
                aria-invalid={Boolean(linkRequiredError || unrecognizedLink)}
                aria-describedby={linkDescId}
                onChange={(event) => handleLinkChange(event.target.value)}
              />

              {linkRequiredError ? (
                <p
                  id={linkDescId}
                  role="alert"
                  className="text-xs font-normal text-destructive"
                >
                  {linkRequiredError}
                </p>
              ) : detectedFromLink ? (
                <p
                  id={linkDescId}
                  role="status"
                  className="inline-flex flex-wrap items-center gap-1.5 text-xs font-medium text-emerald-700 dark:text-emerald-300"
                >
                  <CheckCircle2 className="size-3.5 shrink-0" aria-hidden />
                  <span>
                    Detected: {PROVIDER_HELPERS[detectedFromLink.provider].label} ·
                    identifier: <span className="font-mono">{detectedFromLink.board}</span>
                    {(source.provider !== detectedFromLink.provider ||
                      source.board.trim() !== detectedFromLink.board) && (
                      <span className="font-normal text-muted-foreground">
                        {" "}
                        (using edited values below)
                      </span>
                    )}
                  </span>
                </p>
              ) : unrecognizedLink ? (
                <div
                  id={linkDescId}
                  role="alert"
                  className="flex flex-wrap items-start gap-2 rounded-xl border border-amber-500/25 bg-amber-500/10 p-3 text-xs font-normal text-amber-900 dark:text-amber-200"
                >
                  <AlertCircle className="mt-0.5 size-4 shrink-0" aria-hidden />
                  <div className="space-y-2">
                    <p>
                      We couldn&apos;t detect a supported job board in this link.
                      Supported boards: {SUPPORTED_BOARDS_TEXT}. If this company
                      uses another system, ask the dev team to add it.
                    </p>
                    <Button
                      type="button"
                      variant="outline"
                      size="sm"
                      onClick={() => setMode("manual")}
                    >
                      Enter details manually
                    </Button>
                  </div>
                </div>
              ) : (
                <p
                  id={linkDescId}
                  className="text-xs font-normal text-muted-foreground"
                >
                  Paste a public job board or job listing link (e.g. Lever,
                  Greenhouse, Ashby, Workable, Recruitee, or SmartRecruiters).
                </p>
              )}
            </div>

            {detectedFromLink && (
              <ManualSourceFields
                source={source}
                providerId={providerId}
                boardId={boardId}
                boardDescId={boardDescId}
                companyId={companyId}
                companyDescId={companyDescId}
                boardError={showBoardError ? manualErrors.board : undefined}
                companyError={showCompanyError ? manualErrors.company_name : undefined}
                extractedNotice={false}
                onProviderChange={(provider) =>
                  setSource((prev) => ({ ...prev, provider }))
                }
                onBoardChange={handleBoardChange}
                onCompanyChange={(value) => {
                  setCompanyEditedManually(true);
                  setSource((prev) => ({ ...prev, company_name: value }));
                }}
              />
            )}
          </div>
        )}

        {mode === "manual" && (
          <ManualSourceFields
            source={source}
            providerId={providerId}
            boardId={boardId}
            boardDescId={boardDescId}
            companyId={companyId}
            companyDescId={companyDescId}
            boardError={showBoardError ? manualErrors.board : undefined}
            companyError={showCompanyError ? manualErrors.company_name : undefined}
            extractedNotice={extractedNotice}
            onProviderChange={(provider) => {
              setExtractedNotice(false);
              setSource((prev) => ({ ...prev, provider }));
            }}
            onBoardChange={handleBoardChange}
            onCompanyChange={(value) => {
              setCompanyEditedManually(true);
              setSource((prev) => ({ ...prev, company_name: value }));
            }}
          />
        )}

        {isValid && (
          <p className="rounded-xl border border-border bg-muted/40 px-3 py-2 text-xs text-foreground">
            This will fetch public job listings from{" "}
            <span className="font-semibold">{providerLabel}</span> board{" "}
            <span className="font-mono font-semibold">
              &apos;{source.board.trim()}&apos;
            </span>{" "}
            and save them as{" "}
            <span className="font-semibold">{source.company_name.trim()}</span>.
          </p>
        )}

        <div className="flex flex-wrap items-center gap-3">
          <Button
            type="submit"
            variant="brand"
            loading={running}
            disabled={!isValid || running}
          >
            Start aggregation
          </Button>
        </div>

        <IdentifierHelp />
      </form>
    </SurfaceCard>
  );
}
