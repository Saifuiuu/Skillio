# Next.js & Frontend Security Upgrade Report

**Worktree:** `D:\MY PROJECTS\Skillio\Skillio-next-security`  
**Branch:** `fix/nextjs-security-upgrade` (created from commit `0c0f5a5`)  
**Date:** 2026-12-25  
**Isolation Guarantee:** The main checkout (`D:\MY PROJECTS\Skillio\Skillio`, branch `feature/google-oauth-password-management`, 24 git status entries) and all uncommitted authentication changes remain completely untouched. No `--force`, no commit, and no merge were performed.

---

## 1. Before / After Vulnerability Summary

| Stage | Critical | High | Moderate | Low | Total | Prod Only (`--omit=dev`) |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| **Baseline (`next@16.4.3`)** | 1 | 0 | 13 | 0 | **14** | 1 critical, 6 moderate (7) |
| **After Next.js `16.4.6` upgrade** | 1 | 0 | 12 | 0 | **13** | 1 critical, 6 moderate (7) |
| **After non-breaking `npm audit fix`** | **0** | **0** | **0** | **0** | **0** | **0** |

---

## 2. Phase 1 — Next.js Security Advisories (`16.4.3` → `16.4.6`)

All **7** advisories affecting `next@16.4.3` were **moderate** and fixed in **`>=16.4.5`**:

| Advisory | Severity | Affected Range | Title |
| --- | --- | --- | --- |
| [GHSA-mfr8-8qww-v76h](https://github.com/advisories/GHSA-mfr8-8qww-v76h) | Moderate | `>=16.3.0 <=16.4.4` | Information disclosure across root params when a `'use cache'` function is called through `unstable_cache()` |
| [GHSA-vc7v-qv4w-wrv8](https://github.com/advisories/GHSA-vc7v-qv4w-wrv8) | Moderate | `>=16.2.0 <=16.4.4` | Cache leak across root param values in nested `'use cache'` functions via delayed inner stream metadata |
| [GHSA-7qx7-33qx-rqx2](https://github.com/advisories/GHSA-7qx7-33qx-rqx2) | Moderate | `>=16.0.0 <=16.4.4` | SVG rejection bypass in the image optimization |
| [GHSA-f3mh-rxg3-f5g2](https://github.com/advisories/GHSA-f3mh-rxg3-f5g2) | Moderate | `>=16.0.0 <=16.4.4` | HttpOnly cookie exposure through internal response header on Next.js Edge runtime routes |
| [GHSA-pc58-hwjq-p385](https://github.com/advisories/GHSA-pc58-hwjq-p385) | Moderate | `>=16.0.0 <=16.4.4` | Cross-client response injection and disclosure in self-hosted Next.js applications forwarding fetched responses |
| [GHSA-rhh4-g77r-r9qj](https://github.com/advisories/GHSA-rhh4-g77r-r9qj) | Moderate | `>=16.0.0 <=16.4.4` | Cross-user cache disclosure and poisoning in Next.js `use cache` with binary arguments |
| [GHSA-vvgp-ww4w-46vf](https://github.com/advisories/GHSA-vvgp-ww4w-46vf) | Moderate | `>=16.4.0 <=16.4.4` | Cache poisoning of shared fallback shells in Cache Components via request-supplied placeholder route params |

**Selected version:** **`next@16.4.6`** and **`eslint-config-next@16.4.6`** (latest patch in `16.4.x`, **0 advisories**, matching peer deps; `16.5.3` also exists as an optional minor release).

---

## 3. Phase 2 — Remaining 13 Vulnerabilities (Investigation & Root Causes)

All 13 remaining entries traced back to **4 root advisory packages**:

| Root Package (Severity) | Advisories | Dependency Paths | Exploitability in Skillio | Fixed Version |
| --- | --- | --- | --- | --- |
| **`cross-spawn@7.0.6`** (**Critical** + 2 High) | `GHSA-ghv9-86vm-4v8m` (critical, `<7.1.0`), `GHSA-m6qr-m48x-3xhh` (high, `<7.1.0`), `GHSA-w3gc-668g-rf8f` (high, `<7.1.1`) | `eslint@9.39.5 → cross-spawn`; `shadcn@4.23.0 → execa@9.6.1 → cross-spawn`; `shadcn@4.23.0 → @dotenvx/dotenvx@1.75.1 → execa@5.1.1 → cross-spawn` | **Not reachable from Skillio runtime HTTP/browser requests.** Flagged in `--omit=dev` only because `shadcn` CLI is listed in `dependencies` instead of `devDependencies`. **Dev/CI risk on Windows** if CLI tools receive untrusted arguments or batch paths. | **`7.1.2`** (non-breaking minor) |
| **`minimatch@10.2.6`** (Moderate × 2, cascades to 9 entries) | `GHSA-g3hv-75wg-m249` (`<11.0.1`), `GHSA-c859-jr93-m5j4` (`<=11.0.7`) | (1) `eslint-config-next@16.4.6 → typescript-eslint@8.72.1 → @typescript-eslint/typescript-estree@8.72.1 → minimatch`; (2) `shadcn@4.23.0 → ts-morph@26.0.0 → @ts-morph/common@0.27.0 → minimatch` | **Low / Dev & CLI only.** Never exposed to user-supplied glob patterns at runtime. | **`11.0.23`** via `typescript-eslint@8.77.0` and `shadcn@4.24.1` (`ts-morph@28.0.0` → `@ts-morph/common@0.29.1`) |
| **`postcss-selector-parser@7.1.7`** (Moderate) | `GHSA-67xj-gfww-g738` (`<7.1.8`) | `shadcn@4.23.0 → postcss-selector-parser` | **Low / CLI only.** Never parses untrusted end-user CSS. | **`7.2.1`** (non-breaking minor) |
| **`semver@6.3.1` & `7.8.5`** (Moderate) | `GHSA-rfgr-cjwv-66j6` (`<6.3.2`, `<7.8.6`) | `next@16.4.6 → sharp@0.35.5 → semver@7.8.5`; `eslint-config-next → eslint-plugin-import / resolve / eslint-plugin-react / is-bun-module / typescript-eslint`; `shadcn → @babel/* / conf` | **Very low.** Parses trusted package semver ranges at build/lint/CLI time only. | **`6.3.2` & `7.8.6`** (non-breaking patches) |

### Full List of the 13 Resolved Audit Entries
1. `cross-spawn` (critical — root advisory)
2. `minimatch` (moderate — root advisory)
3. `postcss-selector-parser` (moderate — root advisory)
4. `semver` (moderate — root advisory)
5. `@ts-morph/common` (moderate — via `minimatch`)
6. `ts-morph` (moderate — via `@ts-morph/common`)
7. `shadcn` (moderate — direct dep, via `ts-morph`)
8. `@typescript-eslint/typescript-estree` (moderate — via `minimatch`)
9. `@typescript-eslint/parser` (moderate — via `@typescript-eslint/typescript-estree`)
10. `@typescript-eslint/utils` (moderate — via `@typescript-eslint/typescript-estree`)
11. `@typescript-eslint/type-utils` (moderate — via `@typescript-eslint/typescript-estree`, `utils`)
12. `@typescript-eslint/eslint-plugin` (moderate — via `@typescript-eslint/type-utils`, `utils`)
13. `typescript-eslint` (moderate — via `@typescript-eslint/*`)

---

## 4. Exact Changes Made (Non-Breaking Only)

No `--force` was used. No breaking changes were made to `package.json`.

### `frontend/package.json` (`+2 / -2`)
| Package | Before | After |
| --- | --- | --- |
| `next` | `16.4.3` | **`16.4.6`** |
| `eslint-config-next` | `16.4.3` | **`16.4.6`** |
| `react`, `react-dom`, `shadcn` (`^4.23.0`), `tailwindcss`, `eslint`, `typescript` | unchanged | unchanged |

### Key Lockfile Resolutions (`frontend/package-lock.json`, `+352 / -377` vs `0c0f5a5`)
- `cross-spawn`: `7.0.6` → **`7.1.2`**
- `semver`: `6.3.1` → **`6.3.2`**, `7.8.5` → **`7.8.6`**
- `postcss-selector-parser`: `7.1.7` → **`7.2.1`**
- `minimatch`: `10.2.6` → **`11.0.23`**
- `typescript-eslint` & `@typescript-eslint/*`: `8.72.1` → **`8.77.0`**
- `shadcn`: `4.23.0` → **`4.24.1`** (`ts-morph` `26.0.0` → `28.0.0`, `@ts-morph/common` `0.27.0` → `0.29.1`)
- Plus transitive patch/minor updates included automatically by `npm audit fix` inside `shadcn` and `@typescript-eslint` trees (e.g., `undici`, `systeminformation`, `socks`, `ip-address`, `ignore`, `brace-expansion`, `@babel/*`).
- Zero `overrides` added.

*(Optional follow-up recommendation: move `shadcn` from `dependencies` to `devDependencies` in a separate chore PR since it is a code-generation CLI, not a runtime dependency.)*

---

## 5. Verification Results (in Isolated Worktree)

| Check | Exit Code | Result |
| --- | ---: | --- |
| `npm audit` | `0` | **`found 0 vulnerabilities`** |
| `npm audit --omit=dev` | `0` | **`found 0 vulnerabilities`** |
| `npm run lint` | `0` | `0 errors, 6 warnings` (all 6 pre-existing unused `_userId` / `_email` destructuring in `employer/company/page.tsx` and `profile/page.tsx`) |
| `npx tsc --noEmit` | `0` | Clean — zero type errors |
| `npm run build` | `0` | `Next.js 16.4.6 (Turbopack)` — first-run success, compiled in `1204ms`, no `SecurityFatalError`, `28/28` routes generated |
| Frontend automated tests | N/A | `frontend/package.json` has no test runner/scripts (`dev`, `build`, `start`, `lint` only) |

---

## 6. Safe Integration Steps

1. **Keep authentication changes separate:** Review and commit `feature/google-oauth-password-management` from `D:\MY PROJECTS\Skillio\Skillio` and open its PR to `dev`.
2. **Commit & PR this security upgrade separately:**
   ```powershell
   cd "D:\MY PROJECTS\Skillio\Skillio-next-security"
   git add frontend/package.json frontend/package-lock.json NEXTJS_SECURITY_UPGRADE_REPORT.md
   git commit -m "chore(frontend): upgrade Next.js to 16.4.6 and resolve npm audit vulnerabilities"
   git push -u origin fix/nextjs-security-upgrade
   ```
   Open a PR from `fix/nextjs-security-upgrade` → `dev`.
3. **Zero file overlap:** This branch modifies only `frontend/package.json` and `frontend/package-lock.json` (plus this report), which the authentication branch does not touch.
4. **Post-merge verification:** After both PRs merge into `dev`, run `npm ci` (or `npm install`) in `frontend/`, then re-run `npm audit`, `npm run lint`, `npx tsc --noEmit`, and `npm run build` against the combined codebase (including `/set-password`).
5. **Cleanup:**
   ```powershell
   cd "D:\MY PROJECTS\Skillio\Skillio"
   git worktree remove "D:\MY PROJECTS\Skillio\Skillio-next-security"
   ```
