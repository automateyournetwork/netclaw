"""Spec 231. Reproduce #465 using synthetic envelopes, never captured customer records."""
import copy
import json
import unittest

from common import cisco_iq as iq, fixture_home, run


BASE = {"from": "entity:asset.physicalAsset", "filter": "id == 'asset-A'",
        "orderby": "id asc", "max": 2, "select": ["id", "product"],
        "expand": {"product": {"select": ["productId"],
                               "expand": {"hardwareEndOfLifeBulletin": {"select": ["title"]}}}}}
REPAIR = copy.deepcopy(BASE)
REPAIR["expand"]["product"]["select"].append("hardwareEndOfLifeBulletin")
APPROVAL = dict(approved_account="A", bound_account="A", remaining_calls=1, allow_projection_repair=True)
CODE = "query.expand_not_selected"


class QueryBoundary(unittest.TestCase):
    def test_alias_and_grouped_join(self):
        alias = {"p": {"relationship": "product", "select": ["productId"]}}
        self.assertFalse(iq.lint_query(dict(BASE, expand=alias, select=["id", "p"])))
        self.assertTrue(iq.lint_query(dict(BASE, expand=alias)))
        grouped = dict(BASE, expand={"p": {"relationship": "product"}}, apply={"_n": {"fn": "COUNT"}})
        del grouped["select"], grouped["orderby"]
        self.assertFalse(iq.lint_query(grouped))
        self.assertTrue(iq.lint_query(dict(grouped, fieldLabels=[])))

    def test_recursive_bounds_types_and_operators(self):
        self.assertEqual(iq.lint_query(REPAIR), [])
        for bad in ({"range": {}}, {"series": {}}, {"fieldLabels": []}, {"filter": False},
                    {"from": "asset.physicalAsset"}, {"max": True}, {"expand": []}, {"after": 2},
                    {"select": "id,product"}, {"unknown": True}, {"orderby": []}):
            with self.subTest(bad=bad):
                self.assertTrue(iq.lint_query({**REPAIR, **bad}))
        for bad in ({"max": v} for v in (-1, 0, 101, "2", 1.5, True, [])):
            nested = copy.deepcopy(REPAIR)
            nested["expand"]["product"]["expand"]["hardwareEndOfLifeBulletin"].update(bad)
            self.assertTrue(any("max" in p for p in iq.lint_query(nested)), bad)
        for term in ("id .EQ. 'a'", "id == 'a' AND id != 'b'", "NOT x OR y", "id = 'a'"):
            self.assertTrue(any("filter_invalid" in p for p in iq.lint_query(dict(REPAIR, filter=term))))
            nested = copy.deepcopy(REPAIR)
            nested["expand"]["product"]["filter"] = term
            self.assertTrue(iq.lint_query(nested))
        cel = r"""id == 'AND .EQ. OR' && hostname == "NOT \"AND\"" && tags.`OR` == 'true'"""
        self.assertEqual(iq.lint_query(dict(REPAIR, filter=cel)), [])

    def test_reported_codes_synthetic_wire(self):
        for code in (CODE, "restgw.filter_invalid", "NOT_FOUND"):
            payload = {"isError": True, "structuredContent": {"problems": [{"code": code}]}}
            self.assertEqual(iq.parse_tool_error(payload)["code"], code)
            self.assertNotIn(iq.error_action(iq.parse_tool_error(payload))["action"],
                             ("send_suggested_request", "apply_fix"))


class Corrections(unittest.TestCase):
    @staticmethod
    def action(original=BASE, candidate=REPAIR, **overrides):
        return iq.error_action({"code": CODE, "suggestedRequest": candidate}, original=original,
                               **{**APPROVAL, **overrides})["action"]

    def test_only_equivalent_authorized_repair(self):
        self.assertEqual(self.action(), "send_suggested_request")
        for kw in ({"original": None}, {"approved_account": None}, {"bound_account": "B"},
                   {"allow_projection_repair": False}, {"remaining_calls": None},
                   {"remaining_calls": True}, {"remaining_calls": 0}, {"stop_on_error": True}):
            with self.subTest(kw=kw):
                self.assertNotEqual(self.action(**kw), "send_suggested_request")
        self.assertFalse(iq.suggestion_keeps_scope(None, REPAIR)[0])
        self.assertFalse(iq.suggestion_keeps_scope(BASE, BASE)[0])
        self.assertNotEqual(self.action(dict(BASE, after="c"), dict(REPAIR, after="c")), "send_suggested_request")
        self.assertNotEqual(self.action(dict(BASE, max=1), dict(REPAIR, max=True)), "send_suggested_request")

    def test_no_effective_request_changes(self):
        for change in ({"max": 100}, {"orderby": "id desc"}, {"select": ["id", "product", "hostname"]},
                       {"after": "c"}, {"account": "B"}, {"apply": {}}, {"filter": "id != 'asset-A'"},
                       {"filter": "id == 'asset-A' || true"}, {"filter": "id=='asset-A'"}, {"count": True}):
            with self.subTest(change=change):
                candidate = {**REPAIR, **change}
                self.assertFalse(iq.suggestion_keeps_scope(BASE, candidate)[0])
                self.assertEqual(self.action(candidate=candidate), "review_suggested_request")
        for change in ({"select": ["title", "secret"]}, {"after": "inner"}, {"max": 100},
                       {"filter": "id != 'asset-A'"}, {"orderby": "id desc"}, {"relationship": "other"}):
            nested = copy.deepcopy(REPAIR)
            nested["expand"]["product"]["expand"]["hardwareEndOfLifeBulletin"].update(change)
            self.assertEqual(self.action(candidate=nested), "review_suggested_request")

    def test_patches_and_alternatives_use_the_same_gate(self):
        add = {"op": "add", "path": "/expand/product/select/-", "value": "hardwareEndOfLifeBulletin"}
        for alternative in (False, True):
            for patch in ([add], [add, {"op": "replace", "path": "/filter", "value": "id != 'asset-A'"}],
                          [dict(add, value="secret")], [dict(add, path="/select/9")], [dict(add, op="copy")]):
                fixes = {"alternatives": [patch]} if alternative else {"fix": patch}
                error = {"problems": [{"code": CODE, **fixes}]}
                out = iq.error_action(error, original=BASE, **APPROVAL)
                self.assertEqual(out["action"], "apply_fix" if patch == [add] else "review_suggested_request")
                self.assertEqual(iq.error_action(error)["action"], "review_suggested_request")
        self.assertEqual(BASE["expand"]["product"]["select"], ["productId"])

    def test_forbidden_and_repeat_win(self):
        err = {"code": CODE, "suggestedRequest": REPAIR, "problems": [{"code": CODE, "at": "/expand"}]}
        self.assertNotEqual(iq.error_action(err, [(CODE, "/expand")], BASE, **APPROVAL)["action"],
                            "send_suggested_request")
        err["problems"].append({"code": "FORBIDDEN", "severity": "warning"})
        self.assertEqual(iq.error_action(err, original=BASE, **APPROVAL)["action"], "stop_admin")

    def test_explain_error_cli_requires_actual_request_and_approval_context(self):
        home = fixture_home()
        (home / "err").write_text(json.dumps({"isError": True, "structuredContent": {
            "code": CODE, "suggestedRequest": REPAIR}}))
        (home / "original").write_text(json.dumps(BASE))
        args = ["explain-error", "--file", str(home / "err"), "--request", str(home / "original"), "--json"]
        self.assertEqual(json.loads(run(args).out)["action"], "review_suggested_request")
        approved = ["--approved-account", "A", "--bound-account", "A", "--remaining-calls", "1",
                    "--allow-projection-repair"]
        self.assertEqual(json.loads(run(args + approved).out)["action"], "send_suggested_request")
