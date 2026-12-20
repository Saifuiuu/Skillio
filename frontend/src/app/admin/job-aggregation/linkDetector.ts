import type { AggregationSource } from "@/lib/api";

export type SupportedProvider = AggregationSource["provider"];

export const SUPPORTED_PROVIDERS: {
  provider: SupportedProvider;
  label: string;
  exampleUrl: string;
  identifier: string;
}[] = [
  {
    provider: "greenhouse",
    label: "Greenhouse",
    exampleUrl: "https://boards.greenhouse.io/acme",
    identifier: "acme",
  },
  {
    provider: "lever",
    label: "Lever",
    exampleUrl: "https://jobs.lever.co/acme",
    identifier: "acme",
  },
  {
    provider: "ashby",
    label: "Ashby",
    exampleUrl: "https://jobs.ashbyhq.com/acme",
    identifier: "acme",
  },
  {
    provider: "smartrecruiters",
    label: "SmartRecruiters",
    exampleUrl: "https://jobs.smartrecruiters.com/AcmeCorp",
    identifier: "AcmeCorp",
  },
  {
    provider: "workable",
    label: "Workable",
    exampleUrl: "https://apply.workable.com/acme",
    identifier: "acme",
  },
  {
    provider: "recruitee",
    label: "Recruitee",
    exampleUrl: "https://acme.recruitee.com",
    identifier: "acme",
  },
];

export const SUPPORTED_BOARDS_TEXT = SUPPORTED_PROVIDERS.map(
  (p) => p.label
).join(", ");

const IDENTIFIER_PATTERN = /^[A-Za-z0-9_-]+$/;
const RESERVED_SUBDOMAINS = new Set(["www", "api", "app", "careers", "jobs"]);

export interface DetectedJobBoard {
  provider: SupportedProvider;
  board: string;
}

function cleanSegment(segment?: string): string | null {
  if (!segment) return null;
  let decoded = segment;
  try {
    decoded = decodeURIComponent(segment);
  } catch {
    return null;
  }
  const trimmed = decoded.trim();
  if (!trimmed || !IDENTIFIER_PATTERN.test(trimmed)) return null;
  return trimmed;
}

export function detectJobBoardLink(raw: string): DetectedJobBoard | null {
  const input = raw.trim();
  if (!input) return null;

  let normalizedUrl = input;
  if (!/^[a-zA-Z][a-zA-Z0-9+.-]*:\/\//.test(normalizedUrl)) {
    normalizedUrl = `https://${normalizedUrl}`;
  }

  let parsed: URL;
  try {
    parsed = new URL(normalizedUrl);
  } catch {
    return null;
  }

  if (parsed.protocol !== "https:" && parsed.protocol !== "http:") {
    return null;
  }

  const host = parsed.hostname.toLowerCase();
  const segments = parsed.pathname.split("/").filter(Boolean);

  if (host === "jobs.lever.co") {
    const board = cleanSegment(segments[0]);
    return board ? { provider: "lever", board } : null;
  }
  if (host === "api.lever.co") {
    if (segments[0] === "v0" && segments[1] === "postings") {
      const board = cleanSegment(segments[2]);
      return board ? { provider: "lever", board } : null;
    }
    return null;
  }

  if (host === "boards.greenhouse.io" || host === "job-boards.greenhouse.io") {
    const board = cleanSegment(segments[0]);
    return board ? { provider: "greenhouse", board } : null;
  }
  if (host === "boards-api.greenhouse.io") {
    if (segments[0] === "v1" && segments[1] === "boards") {
      const board = cleanSegment(segments[2]);
      return board ? { provider: "greenhouse", board } : null;
    }
    return null;
  }

  if (host === "jobs.ashbyhq.com") {
    const board = cleanSegment(segments[0]);
    return board ? { provider: "ashby", board } : null;
  }

  if (host === "apply.workable.com") {
    const board = cleanSegment(segments[0]);
    return board ? { provider: "workable", board } : null;
  }

  if (host === "jobs.smartrecruiters.com") {
    const board = cleanSegment(segments[0]);
    return board ? { provider: "smartrecruiters", board } : null;
  }

  if (host.endsWith(".recruitee.com")) {
    const sub = host.slice(0, -".recruitee.com".length);
    if (!sub || sub.includes(".") || RESERVED_SUBDOMAINS.has(sub)) return null;
    const board = cleanSegment(sub);
    return board ? { provider: "recruitee", board } : null;
  }

  return null;
}

export function suggestCompanyName(identifier: string): string {
  const words = identifier
    .trim()
    .replace(/[-_]+/g, " ")
    .split(/\s+/)
    .filter(Boolean);
  return words
    .map((word) => word.charAt(0).toUpperCase() + word.slice(1))
    .join(" ");
}

export function getPublicBoardUrl(
  provider: SupportedProvider,
  identifier: string
): string | null {
  const id = identifier.trim();
  if (!id || !IDENTIFIER_PATTERN.test(id)) return null;
  const encoded = encodeURIComponent(id);

  switch (provider) {
    case "greenhouse":
      return `https://boards.greenhouse.io/${encoded}`;
    case "lever":
      return `https://jobs.lever.co/${encoded}`;
    case "ashby":
      return `https://jobs.ashbyhq.com/${encoded}`;
    case "smartrecruiters":
      return `https://jobs.smartrecruiters.com/${encoded}`;
    case "workable":
      return `https://apply.workable.com/${encoded}`;
    case "recruitee":
      return `https://${encoded}.recruitee.com`;
    default:
      return null;
  }
}
