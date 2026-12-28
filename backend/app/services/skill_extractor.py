"""Pure keyword-based skill extractor for scraped/aggregated job text.

Uses a curated skill list with strict word-boundary regexes and reuses
app.services.matching.normalize_skill so aliases merge identically with
platform skills. No embeddings, no LLM calls, no DB or HTTP access.
"""

from __future__ import annotations

import re
from dataclasses import dataclass

from app.services.matching import normalize_skill

# Token boundary classes that treat +, #, ., and _ as part of identifiers
# so "C++" != "C", "C#" != "C", "Node.js" does not match bare "js", and
# "JavaScript" does not match "Java".
_LB = r"(?<![A-Za-z0-9_.+#])"
_LA = r"(?![A-Za-z0-9_+#])"


@dataclass(frozen=True)
class _SkillPattern:
    canonical: str
    pattern: re.Pattern[str]


def _p(canonical_input: str, regex: str, *, case_sensitive: bool = False) -> _SkillPattern:
    flags = 0 if case_sensitive else re.IGNORECASE
    return _SkillPattern(
        canonical=normalize_skill(canonical_input),
        pattern=re.compile(regex, flags),
    )


def _kw(canonical_input: str, *terms: str) -> _SkillPattern:
    escaped = "|".join(re.escape(t) for t in terms)
    return _p(canonical_input, rf"{_LB}(?:{escaped}){_LA}")


CURATED_SKILL_PATTERNS: tuple[_SkillPattern, ...] = (
    # --- Programming Languages ---
    _kw("python", "python"),
    _p(
        "javascript",
        rf"{_LB}(?:javascript|ecmascript|js){_LA}",
    ),
    _kw("typescript", "typescript", "ts"),
    # Negative lookahead avoids "Java Script" matching Java.
    _p("java", rf"{_LB}java(?!\s*script\b){_LA}"),
    _p("c++", r"(?<![A-Za-z0-9_+#])c\+\+(?![A-Za-z0-9_+#])"),
    _p("c#", r"(?<![A-Za-z0-9_+#])(?:c#|c\s+sharp)(?![A-Za-z0-9_+#])"),
    # Standalone C is case-sensitive and requires explicit programming context
    # to avoid matching "Type C", "C-level", "CI/CD", "Objective-C", or prose.
    _p(
        "c",
        r"(?<![A-Za-z0-9_.+#/\-])C(?=(?:\s*/\s*C\+\+|\s*[,/;]\s*(?:C\+\+|C#|Java|Python|Go|Rust|Linux|Embedded)|\s+(?:programming|language|developer|engineer)))",
        case_sensitive=True,
    ),
    # Require "golang" or case-sensitive contextual "Go" to avoid English verb "go".
    _p(
        "go",
        r"(?<![A-Za-z0-9_.+#])golang(?![A-Za-z0-9_+#])",
    ),
    _p(
        "go",
        r"(?<![A-Za-z0-9_.+#])Go(?=(?:\s*[,/;]\s*(?:Python|Java|Rust|Node(?:\.js)?|Docker|Kubernetes|TypeScript|JavaScript|C\+\+)|\s+(?:developer|engineer|language|programming|backend|services?|microservices?|APIs?)))",
        case_sensitive=True,
    ),
    _kw("rust", "rust"),
    _kw("ruby", "ruby"),
    _kw("php", "php"),
    _kw("kotlin", "kotlin"),
    _kw("swift", "swift"),
    _kw("dart", "dart"),
    _kw("scala", "scala"),
    _kw("elixir", "elixir"),
    _kw("perl", "perl"),
    _kw("objective-c", "objective-c", "objective c"),
    _kw("bash", "bash", "shell scripting"),
    _kw("powershell", "powershell"),
    _kw("sql", "sql"),
    # --- .NET Ecosystem ---
    _p(".net", r"(?<![A-Za-z0-9_])(?:\.net(?:\s+core)?|dotnet)(?![A-Za-z0-9_+#])"),
    _p("asp.net", r"(?<![A-Za-z0-9_])asp\.net(?:\s+core|\s+mvc)?(?![A-Za-z0-9_+#])"),
    # --- Frontend & Mobile ---
    # Negative lookahead avoids "React Native" forcing plain "react".
    _p("react", rf"{_LB}react(?:\.js|js)?(?!\s+native\b){_LA}"),
    _kw("react native", "react native"),
    _p("next.js", rf"{_LB}next(?:\.js|js){_LA}"),
    _p("vue", rf"{_LB}vue(?:\.js|js)?{_LA}"),
    _kw("angular", "angular", "angularjs"),
    _kw("svelte", "svelte", "sveltekit"),
    _kw("redux", "redux"),
    _kw("html", "html", "html5"),
    _kw("css", "css", "css3"),
    _kw("tailwindcss", "tailwindcss", "tailwind css", "tailwind"),
    _kw("sass", "sass", "scss"),
    _kw("bootstrap", "bootstrap"),
    _kw("flutter", "flutter"),
    _kw("android", "android"),
    _kw("ios", "ios"),
    # --- Backend & APIs ---
    _p("node.js", rf"{_LB}node(?:\.js|js){_LA}"),
    # Require .js/js suffix so English "express your ideas" does not match.
    _p("express.js", rf"{_LB}express(?:\.js|js){_LA}"),
    _kw("nestjs", "nestjs", "nest.js"),
    _kw("django", "django"),
    _kw("flask", "flask"),
    _kw("fastapi", "fastapi"),
    _kw("spring boot", "spring boot"),
    _kw("rails", "ruby on rails", "rails"),
    _kw("laravel", "laravel"),
    # Require "api/apis" with REST/RESTful so English "rest of the team" never matches.
    _p("rest api", rf"{_LB}(?:restful|rest)\s+apis?{_LA}"),
    _kw("graphql", "graphql"),
    _kw("grpc", "grpc"),
    _kw("sqlalchemy", "sqlalchemy"),
    _kw("prisma", "prisma"),
    _kw("celery", "celery"),
    # --- Databases & Messaging ---
    _kw("postgresql", "postgresql", "postgres"),
    _kw("mysql", "mysql"),
    _kw("sqlite", "sqlite"),
    _kw("mongodb", "mongodb", "mongo"),
    _kw("redis", "redis"),
    _kw("elasticsearch", "elasticsearch"),
    _kw("sql server", "sql server", "mssql"),
    _kw("oracle", "oracle db", "oracle database"),
    _kw("dynamodb", "dynamodb"),
    _kw("firebase", "firebase"),
    _kw("supabase", "supabase"),
    _kw("kafka", "kafka"),
    _kw("rabbitmq", "rabbitmq"),
    # --- Cloud, DevOps & Infrastructure ---
    _kw("aws", "aws", "amazon web services"),
    _kw("azure", "azure", "microsoft azure"),
    _kw("gcp", "gcp", "google cloud", "google cloud platform"),
    _kw("docker", "docker"),
    _kw("kubernetes", "kubernetes", "k8s"),
    _kw("terraform", "terraform"),
    _kw("ansible", "ansible"),
    _kw("jenkins", "jenkins"),
    _kw("github actions", "github actions"),
    _kw("gitlab ci", "gitlab ci", "gitlab ci/cd"),
    _p("ci/cd", r"(?<![A-Za-z0-9_])ci/cd(?![A-Za-z0-9_])"),
    _kw("nginx", "nginx"),
    _kw("linux", "linux"),
    _kw("git", "git"),
    # --- Data, AI & ML ---
    _kw("pandas", "pandas"),
    _kw("numpy", "numpy"),
    _kw("scikit-learn", "scikit-learn", "sklearn"),
    _kw("tensorflow", "tensorflow"),
    _kw("pytorch", "pytorch"),
    _kw("machine learning", "machine learning"),
    _kw("deep learning", "deep learning"),
    _kw("nlp", "nlp", "natural language processing"),
    _kw("apache spark", "apache spark", "pyspark"),
    _kw("airflow", "airflow", "apache airflow"),
    _kw("tableau", "tableau"),
    _kw("power bi", "power bi"),
    # --- QA & Testing ---
    _kw("selenium", "selenium"),
    _kw("cypress", "cypress"),
    _kw("playwright", "playwright"),
    _kw("jest", "jest"),
    _kw("pytest", "pytest"),
    _kw("junit", "junit"),
    _kw("postman", "postman"),
    # --- Security ---
    _kw("owasp", "owasp"),
    _kw("penetration testing", "penetration testing", "pentesting"),
    _kw("siem", "siem"),
)

# Ordered unique canonical skill names exported for documentation/inspection.
CURATED_SKILLS: tuple[str, ...] = tuple(
    dict.fromkeys(spec.canonical for spec in CURATED_SKILL_PATTERNS if spec.canonical)
)


def extract_skills_from_text(*parts: str | None) -> set[str]:
    """Return canonical normalized skills matched in the provided job text parts."""
    text = "\n".join(part for part in parts if part and isinstance(part, str))
    if not text.strip():
        return set()

    found: set[str] = set()
    for spec in CURATED_SKILL_PATTERNS:
        if spec.canonical and spec.pattern.search(text):
            found.add(spec.canonical)
    return found
