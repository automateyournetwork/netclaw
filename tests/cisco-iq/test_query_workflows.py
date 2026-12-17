"""Spec 214 (issue #392): query workflows in the cisco-iq skill.

Offline: checks the skill text and every request example against field names extracted from the
published Cisco IQ OpenAPI specs (tests/cisco-iq/fixtures/openapi-fields.json, fetched 2026-12-16).
"""
import json
import re
import unittest
from pathlib import Path

from common import ROOT, cisco_iq

SKILL_DIR = ROOT / "workspace/skills/cisco-iq"
SKILL = (SKILL_DIR / "SKILL.md").read_text()
REFS = {p.name: p.read_text() for p in sorted((SKILL_DIR / "references").glob("*.md"))}
FIELDS = json.loads((Path(__file__).parent / "fixtures/openapi-fields.json").read_text())
ALL_TEXT = SKILL + "\n".join(REFS.values())

CEL_WORDS = {"null", "true", "false", "in", "exists", "all", "contains", "icontains", "startsWith",
             "istartsWith", "endsWith", "iendsWith", "size"}


def entity_name(schema_name):
    """asset.PhysicalAsset -> asset.physicalAsset (the URN entity name)."""
    ns, name = schema_name.split(".", 1)
    return ns + "." + name[0].lower() + name[1:]


def related(entity, field):
    targets = FIELDS["relationships"].get(entity, {}).get(field)
    return [entity_name(t) for t in targets] if targets else None


def field_table():
    """Rows of the field table in references/query-workflows.md -> {(entity, field): status}."""
    rows = {}
    for line in REFS["query-workflows.md"].splitlines():
        m = re.match(r"^\| (`[^|]+`(?:, `[^|]+`)*) \| (.+?) \| (.+?) \|$", line)
        if not m:
            continue
        entities = re.findall(r"`([^`]+)`", m[1])
        fields = re.findall(r"`([^`]+)`", m[2])
        for e in entities:
            for f in fields:
                rows[(e, f)] = m[3].strip()
    return rows


def json_examples():
    # tool-errors.md quotes the guide's deliberately invalid request (spec 215); it is not a workflow example.
    for name, text in [("SKILL.md", SKILL), *((n, t) for n, t in REFS.items() if n != "tool-errors.md")]:
        for block in re.findall(r"```json\n(.*?)```", text, re.S):
            yield name, json.loads(block)


def filter_paths(expr):
    """Field paths named by a CEL filter (string literals and backtick keys removed)."""
    expr = re.sub(r"'[^']*'|\"[^\"]*\"", "''", expr)
    expr = re.sub(r"`[^`]*`", "", expr)
    lambdas = dict(re.findall(r"([A-Za-z_][\w.]*)\.(?:exists|all)\(\s*([A-Za-z_]\w*)\s*,", expr))
    var_to_rel = {v: k for k, v in lambdas.items()}
    out = []
    for tok in re.findall(r"[A-Za-z_][\w]*(?:\.[A-Za-z_][\w]*)*", expr):
        parts = [p for p in tok.split(".") if p not in CEL_WORDS]
        if not parts or parts[0] in var_to_rel and len(parts) == 1:
            continue
        if parts[0] in var_to_rel:          # lambda variable: resolve to the collection
            parts = var_to_rel[parts[0]].split(".") + parts[1:]
        out.append(parts)
    return out


class SkillTextTests(unittest.TestCase):
    def test_describe_first_rule(self):
        s = SKILL.lower()
        self.assertIn("## describe first (rule)", s)
        self.assertIn("before the first `query` against an entity", s)
        self.assertIn("never guess a field name", s)
        self.assertIn("validation_failed", s)

    def test_paging_rule_requires_following_after_until_null(self):
        s = SKILL
        self.assertRegex(s, r"explicit `max` of 100 or less")
        self.assertIn("repeat until `after` is `null`", s)
        self.assertIn("stable `orderby`", s)
        self.assertIn("silently missing unless you page", s)
        self.assertIn("first page only", s)

    def test_null_severity_caveat(self):
        # Spec 224 (#443): a requested severity filter is not widened; nulls are counted separately.
        self.assertIn("count `severity == null` separately", SKILL)
        self.assertIn("nullable", SKILL)

    def test_three_state_coverage_and_no_all_clear(self):
        s = SKILL
        for state in ("**A. Assessed**", "**B. Not found or not visible**", "**C. Incomplete**"):
            self.assertIn(state, s)
        self.assertIn("not proof of absence", s)
        self.assertRegex(s, r"Never report an empty result as \"no vulnerabilities\", \"not affected\" or \"all clear\"")

    def test_vulnerability_and_advisory_workflows_present(self):
        w = REFS["query-workflows.md"]
        self.assertIn("## W2. Vulnerability findings on approved devices", w)
        self.assertIn("## W3. Advisories, field notices and end-of-life", w)
        self.assertIn("The CVE is **not** on the finding", w)
        for step in ("`system.procedureDef`", "`system.securityAdvisoryProcedureDetails`",
                     "`product.securityAdvisory`", "`vulnerabilities[].cve`"):
            self.assertIn(step, w)
        self.assertIn("references/query-workflows.md", SKILL)
        self.assertIn("references/query-language.md", SKILL)

    def test_live_status_is_honest(self):
        self.assertIn("Mock-tested, not live-validated", SKILL)
        self.assertIn("Mock-tested, not live-validated", REFS["query-workflows.md"])

    def test_skill_size_kept_small(self):
        # Detail lives in references/ (percepxion-oob pattern); keep the always-loaded file short.
        self.assertLess(len(SKILL.encode()), 12000)


class PolicyForWorkflowsTests(unittest.TestCase):
    def test_workflow_tools_are_allowlisted_and_mutate_is_not(self):
        p = cisco_iq.load_policy()
        used = set(re.findall(r"`(discover|describe|query|mutate)`", ALL_TEXT))
        reads = used - {"mutate"}
        c = cisco_iq.classify(sorted(used), p)
        self.assertEqual(set(c["allowed"]), reads)
        self.assertEqual(c["denied"], ["mutate"])
        self.assertEqual(reads, {"discover", "describe", "query"})

    def test_mutate_is_only_mentioned_as_forbidden(self):
        for line in ALL_TEXT.splitlines():
            if "`mutate`" in line:
                self.assertRegex(line.lower(), r"never|denied|changes data|not call", line)


class FieldVerificationTests(unittest.TestCase):
    """Issue #392: no invented field names."""

    def setUp(self):
        self.table = field_table()
        self.assertGreater(len(self.table), 50)

    def test_verified_rows_exist_in_published_schema(self):
        for (entity, field), status in self.table.items():
            if status != "verified":
                self.assertIn("confirm via describe", status, (entity, field))
                continue
            known = FIELDS["entities"].get(entity)
            if known is None:   # nested detail types carry their fields under relationships
                known = list(FIELDS["relationships"].get(entity, {}))
            self.assertIn(field, known, f"{entity}.{field} is marked verified but is not in the schema")

    def test_listed_entities_are_listable(self):
        for _, example in json_examples():
            self.assertTrue(example["from"].startswith("entity:"))
            self.assertIn(example["from"][len("entity:"):], FIELDS["listable_entities"])

    def test_query_members_are_schema_members(self):
        members = set(FIELDS["types"]["system.QueryRequest"])
        expand_members = set(FIELDS["types"]["system.ExpandRelationship"])
        for _, example in json_examples():
            self.assertTrue(set(example) <= members, set(example) - members)
            self.assertLessEqual(example.get("max", 0), 100)
            self.assertIn("orderby", example)
            stack = [example.get("expand") or {}]
            while stack:
                for alias, entry in stack.pop().items():
                    self.assertTrue(set(entry) <= expand_members, set(entry) - expand_members)
                    self.assertLessEqual(entry.get("max", 1), 100)
                    stack.append(entry.get("expand") or {})

    def check_field(self, entity, field, where):
        if (entity, field) in self.table:
            return
        self.fail(f"{where}: {entity}.{field} is used in an example but not in the field table")

    def test_every_example_field_is_in_the_table(self):
        for name, ex in json_examples():
            root = ex["from"][len("entity:"):]
            for f in ex.get("select") or []:
                self.check_field(root, f, name)
            for term in (ex.get("orderby") or "").split(","):
                self.check_field(root, term.split()[0], name)
            for path in filter_paths(ex.get("filter") or ""):
                if len(path) == 1:
                    self.check_field(root, path[0], name)
                elif (root, ".".join(path)) in self.table:
                    continue          # a traversal explicitly listed (e.g. asset.id, confirm via describe)
                else:
                    targets = related(root, path[0])
                    self.assertIsNotNone(targets, f"{name}: {root}.{path[0]} is not a relationship")
                    for t in targets:
                        self.check_field(t, path[1], name)

            def walk(entity, expand):
                for alias, entry in (expand or {}).items():
                    rel = entry.get("relationship") or alias
                    self.check_field(entity, rel, name)
                    targets = related(entity, rel)
                    self.assertIsNotNone(targets, f"{name}: {entity}.{rel} is not a published relationship")
                    for t in targets:
                        for f in entry.get("select") or []:
                            self.check_field(t, f, name)
                        walk(t, entry.get("expand"))
            walk(root, ex.get("expand"))

    def test_all_expansions_are_selected_at_every_level(self):
        import copy

        def check(query, path=()):
            parent = query
            for part in path:
                parent = parent["expand"][part]
            for alias in parent.get("expand", {}):
                with self.subTest(path=path, alias=alias):
                    self.assertIn(alias, parent.get("select", []))
                    broken = copy.deepcopy(query)
                    node = broken
                    for part in path:
                        node = node["expand"][part]
                    node["select"].remove(alias)
                    self.assertTrue(any("expand_not_selected" in p for p in cisco_iq.lint_query(broken)))
                check(query, (*path, alias))

        for name, example in json_examples():
            with self.subTest(name=name, root=example["from"]):
                check(example)
                self.assertEqual(cisco_iq.lint_query(example), [])

    def test_checker_rejects_invented_fields(self):
        with self.assertRaises(AssertionError):
            self.check_field("assessment.finding", "name", "self-test")       # doc example field, not in schema
        with self.assertRaises(AssertionError):
            self.check_field("asset.virtualAsset", "model", "self-test")      # physical only
        self.assertEqual(filter_paths("(asset.id == 'x' || asset.id == 'y') && result == 'FAIL' && "
                                      "tags.`cisco.assessment.securityAdvisories` == 'true'"),
                         [["asset", "id"], ["asset", "id"], ["result"], ["tags"]])
        self.assertEqual(filter_paths("coverages.exists(c, c.status == 'ACTIVE')"),
                         [["coverages"], ["coverages", "status"]])
        self.assertEqual(filter_paths("hostname.istartsWith('rtr-')"), [["hostname"]])
        n = sum(1 for _ in json_examples())
        self.assertGreaterEqual(n, 5)

    def test_enum_values_used_are_published(self):
        enums = FIELDS["enums"]
        for _, ex in json_examples():
            flt = ex.get("filter") or ""
            for value in re.findall(r"result == '([A-Z_]+)'", flt):
                self.assertIn(value, enums["assessment.FindingResult"])
            for value in re.findall(r"severity == '([A-Z_]+)'", flt):
                self.assertIn(value, enums["assessment.FindingSeverity"])
        for value in ("ACTIVE", "EXPIRED", "OVERDUE", "SIGNED", "TERMINATED"):
            self.assertIn(value, enums["asset.CoverageStatus"])
        for value in ("MATCHED", "NO_VERSION", "UNMATCHED", "UNRESOLVED"):
            self.assertIn(value, enums["asset.SoftwareLifecycleResolution"])
        self.assertIn("INTERIM", enums["product.AdvisoryStatus"])

    def test_cve_chain_is_published(self):
        rel = FIELDS["relationships"]
        self.assertEqual(rel["assessment.finding"]["procedure"], ["system.ProcedureDef"])
        self.assertIn("system.securityAdvisoryProcedureDetails", FIELDS["procedure_detail_types"])
        self.assertEqual(rel["system.securityAdvisoryProcedureDetails"]["securityAdvisory"], ["product.SecurityAdvisory"])
        self.assertEqual(rel["product.securityAdvisory"]["vulnerabilities"], ["product.AdvisoryVulnerability"])
        self.assertIn("cve", FIELDS["entities"]["product.advisoryVulnerability"])
        self.assertNotIn("cve", FIELDS["entities"]["assessment.finding"])
        # The guide's browsing example uses status/name on findings; the schema has result/title.
        self.assertNotIn("status", FIELDS["entities"]["assessment.finding"])
        self.assertNotIn("name", FIELDS["entities"]["assessment.finding"])

    def test_fixture_records_its_sources(self):
        self.assertEqual(FIELDS["fetched"], "2026-12-16")
        for name in ("assessment", "asset", "product", "system", "iam"):
            self.assertRegex(FIELDS["files"][name]["sha256"], r"^[0-9a-f]{64}$")
            self.assertIn(f"iq-{name}.openapi-en.yaml", FIELDS["files"][name]["url"])


if __name__ == "__main__":
    unittest.main()
