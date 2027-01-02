"use client";

import type { Match } from "@/lib/api";

export interface MatchBreakdownTableProps {
  match: Match;
}

export default function MatchBreakdownTable({
  match,
}: MatchBreakdownTableProps) {
  const matchedCount = match.matched_skills.length;
  const totalSkills = matchedCount + match.missing_skills.length;
  const skillPercent = Math.max(0, Math.min(100, Math.round(match.skill_overlap * 100)));
  const expPercent = Math.max(0, Math.min(100, Math.round(match.experience_fit * 100)));
  const finalPercent = Math.max(0, Math.min(100, Math.round(match.score)));

  const skillNote =
    totalSkills > 0
      ? `${matchedCount} of ${totalSkills} matched`
      : "No required skills listed";

  let expNote: string;
  if (!match.experience_known) {
    expNote = "Not found in your CV";
  } else {
    const yrs = match.candidate_experience_years ?? 0;
    expNote = `${yrs} yrs (job asks ${match.job_experience_min}–${match.job_experience_max} yrs)`;
  }

  return (
    <div className="border-t border-border/60 pt-4 space-y-2">
      <h4 className="text-sm font-medium text-foreground">Score breakdown</h4>
      <div className="overflow-x-auto rounded-lg border border-border">
        <table className="w-full border-collapse text-left text-sm">
          <thead>
            <tr className="border-b border-border bg-muted/40 text-xs text-muted-foreground">
              <th scope="col" className="px-3 py-2 font-medium">
                Factor
              </th>
              <th scope="col" className="px-3 py-2 font-medium">
                Score
              </th>
              <th scope="col" className="px-3 py-2 font-medium">
                Details
              </th>
            </tr>
          </thead>
          <tbody className="divide-y divide-border/70">
            <tr>
              <td className="px-3 py-2 text-foreground">Skills</td>
              <td className="px-3 py-2 font-medium tabular-nums text-foreground">
                {skillPercent}%
              </td>
              <td className="px-3 py-2 text-xs text-muted-foreground">
                {skillNote}
              </td>
            </tr>
            <tr>
              <td className="px-3 py-2 text-foreground">Experience</td>
              <td className="px-3 py-2 font-medium tabular-nums text-foreground">
                {expPercent}%
              </td>
              <td className="px-3 py-2 text-xs text-muted-foreground">
                {expNote}
              </td>
            </tr>
            <tr>
              <td className="px-3 py-2 text-foreground">Semantic match</td>
              <td className="px-3 py-2 font-medium tabular-nums text-foreground">
                {match.semantic_similarity !== null
                  ? `${(match.semantic_similarity * 100).toFixed(1)}%`
                  : "—"}
              </td>
              <td className="px-3 py-2 text-xs text-muted-foreground">
                {match.semantic_similarity !== null
                  ? "Text similarity with job description"
                  : "Unavailable right now"}
              </td>
            </tr>
            {match.classifier_probability !== null && (
              <tr>
                <td className="px-3 py-2 text-foreground">Model score</td>
                <td className="px-3 py-2 font-medium tabular-nums text-foreground">
                  {(match.classifier_probability * 100).toFixed(1)}%
                </td>
                <td className="px-3 py-2 text-xs text-muted-foreground">
                  Trained model estimate
                </td>
              </tr>
            )}
          </tbody>
          <tfoot>
            <tr className="border-t border-border bg-muted/30">
              <td className="px-3 py-2 font-semibold text-foreground">
                Overall
              </td>
              <td className="px-3 py-2 font-semibold tabular-nums text-foreground">
                {finalPercent}%
              </td>
              <td className="px-3 py-2 text-xs text-muted-foreground">
                Final match score
              </td>
            </tr>
          </tfoot>
        </table>
      </div>
    </div>
  );
}
