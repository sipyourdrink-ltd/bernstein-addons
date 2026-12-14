"""Find a small, deterministic set of workflows from local files."""

from __future__ import annotations

import argparse
import json
import re
import shlex
from collections import Counter
from pathlib import Path

from bernstein_org_kit import OrgKitError
from bernstein_org_kit.kit import KIT_ROOT, scenario_rows, show_workflow

# Small task vocabulary, applied to both the query and the catalogue.
_GROUPS = (
    "ai ии בינה",
    "review reviews проверка проверку проверить ביקורת בדיקה",
    "agent agents agentic multiagent multiagents агент агенты агентов мультиагенты סוכן סוכנים",
    "governance oversight управление надзор ממשל פיקוח",
    "news journalism article articles новости новость статья статью статьи журналистика חדשות כתבה מאמר",
    "draft drafting черновик טיוטה",
    "legal law юридический юридические право юристы משפט משפטי",
    "contract contracts договор договора договоры контракт контракты חוזה חוזים",
    "finance financial accounting финансы финансовый бухгалтерия כספים פיננסים חשבונאות",
    "invoice invoices счет счёт счета חשבונית חשבוניות",
    "budget costs spending бюджет расходы תקציב עלויות",
    "privacy конфиденциальность приватность פרטיות",
    "research study studies исследование исследования מחקר מחקרים",
    "education teaching обучение учеба образование חינוך הכשרה",
    "release launch релиз выпуск השקה גרסה",
    "procurement sourcing закупки закупка רכש",
    "audit audits аудит аудита",
    "accessibility accessible a11y доступность доступности доступный נגישות נגיש",
    "localization translation перевод локализация תרגום",
    "mobility vehicle vehicles car cars automotive авто автомобиль автомобили машина машины транспорт רכב מכונית תחבורה",
    "astronomy space астрономия космос אסטרונומיה חלל",
    "galaxy galaxies галактика галактики גלקסיה גלקסיות",
    "stellar star stars звезда звезды звёзды כוכב כוכבים",
    "mathematics math maths математика математики מתמטיקה",
    "proof proofs доказательство доказательства доказать הוכחה הוכחות",
    "physics физика физики פיזיקה",
    "quantum квантовая квантовый квантовые קוונטים קוונטי",
    "medtech medical medicine медицина медтех медицинский רפואה רפואי",
    "bci neurotechnology нейроинтерфейс нейроинтерфейсы нейротехнологии נוירוטכנולוגיה",
)
_ALIASES = {word: group.split()[0] for group in _GROUPS for word in group.split()}


def _words(text: str) -> set[str]:
    return {_ALIASES.get(w, w) for w in re.findall(r"[^\W_]+", text.casefold())}


def _rank(terms: set[str], fields: tuple[str, ...]) -> tuple[frozenset[str], int]:
    """Prefer coverage, then the strongest field for each distinct term."""
    matched: set[str] = set()
    weight = 0
    for value, field in zip((10, 8, 5, 2, 1), fields, strict=True):
        hits = (_words(field) & terms) - matched
        matched.update(hits)
        weight += value * len(hits)
    return frozenset(matched), weight


def _find(args: argparse.Namespace) -> int:
    query = " ".join(args.query).strip().casefold()
    terms = _words(query)
    if not terms or args.limit < 1:
        raise OrgKitError("find needs a word or phrase and a positive --limit")
    workspace = args.workspace
    if workspace is None and Path("org/ORG.md").is_file():
        workspace = Path.cwd()
    root = workspace.resolve() if workspace is not None else KIT_ROOT
    directory = root / "workflows"
    if not directory.is_dir():
        raise OrgKitError(f"missing workflow directory: {directory}")

    # The generic listing helpers fall back to packaged files if a directory
    # or scenario index is absent. Search must stay within the selected kit.
    scenarios: dict[str, list[tuple[str, str]]] = {}
    rows = []
    frequency: Counter[str] = Counter()
    try:
        scenario_file = root / "scenarios.json"
        if scenario_file.is_file() and scenario_file.resolve().is_relative_to(root):
            for item in scenario_rows(root):
                scenarios.setdefault(item.workflow, []).append(
                    (item.title, item.department)
                )
        for path in sorted(directory.glob("*.json")):
            if not path.is_file() or not path.resolve().is_relative_to(root):
                continue
            doc = show_workflow(str(path))
            nodes = doc.data["nodes"]
            roles = sorted({node["role"] for node in nodes.values()})
            brief = doc.data.get("brief", {})
            details = " ".join(brief.values())
            candidates = scenarios.get(doc.name) or [(doc.name.replace("-", " "), "")]
            ranked = [
                (
                    _rank(terms, (doc.name, title, dept, " ".join(roles), details)),
                    title,
                    dept,
                )
                for title, dept in candidates
            ]
            (matched, weight), title, dept = max(
                ranked, key=lambda r: (len(r[0][0]), r[0][1], r[1], r[2])
            )
            if not matched:
                continue
            command = ["bernstein-org-kit", "workflows", "show"]
            if workspace is None:
                # 'workflows show' checks explicit filenames before packaged slugs.
                command.append(str(path) if Path(doc.name).is_file() else doc.name)
            else:
                command.extend([str(path), "--workspace", str(root)])
            row = {
                "name": doc.name,
                "title": title,
                "department": dept,
                "stages": len(nodes),
                "roles": roles,
                "deliverable": brief.get("deliverable"),
                "next": shlex.join(command),
            }
            frequency.update(matched)
            rows.append((matched, weight, row))
    except (AttributeError, KeyError, TypeError, ValueError) as exc:
        raise OrgKitError(f"invalid workflow catalogue in {root}: {exc}") from None

    # Equal coverage and weight favor the rarer terms, then the slug.
    def sort_key(item):
        hits, weight, row = item
        return (
            row["name"] != query,
            -len(hits),
            -weight,
            sum(frequency[w] for w in hits),
            row["name"],
        )

    results = [row for _, _, row in sorted(rows, key=sort_key)[: args.limit]]
    if args.json:
        print(json.dumps(results, indent=2, ensure_ascii=False))
    elif results:
        for index, hit in enumerate(results, 1):
            dept = f" · {hit['department']}" if hit["department"] else ""
            unit = "stage" if hit["stages"] == 1 else "stages"
            print(f"{index}. {hit['name']}{dept} · {hit['stages']} {unit}")
            print(f"   {hit['title']}")
        print(f"\nInspect the first match\n{results[0]['next']}")
    else:
        print("No matching workflows. Try fewer words or a different term.")
    return 0


def register(sub: argparse._SubParsersAction) -> None:
    parser = sub.add_parser(
        "find", help="Find workflows by task, department or role, offline."
    )
    parser.add_argument(
        "query", nargs="+", metavar="QUERY", help="Search words or workflow name."
    )
    parser.add_argument("--workspace", type=Path, help="Search only this workspace.")
    parser.add_argument(
        "--limit", type=int, default=3, metavar="N", help="Maximum results (default 3)."
    )
    parser.add_argument(
        "--json", action="store_true", help="Emit the ranked shortlist as JSON."
    )
    parser.set_defaults(handler=_find)
