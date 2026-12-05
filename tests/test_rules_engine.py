import unittest
from datetime import date

from colih_hourglass.rules_engine import (
    Member,
    RulesConfig,
    SpacingConfig,
    build_history_index,
    canonical_hourglass_uid,
    eligible_for_category,
    filter_members_for_rules,
    is_elder_or_ministerial_servant,
    is_sister,
    suggest_week,
    spacing_ok,
)
from colih_hourglass.schedule_parse import apply4_requires_male_student


def m(mid: str, uid: int, name: str, sex: str | None, **kwargs) -> Member:
    return Member(id=mid, hourglass_user_id=uid, display_name=name, sex=sex, **kwargs)


class TestSisterRules(unittest.TestCase):
    def test_sisters_only_apply_slots(self):
        rules = RulesConfig()
        brothers = [m("b1", 1, "João", "Male"), m("b2", 2, "Pedro", "Male")]
        sisters = [m("s1", 3, "Maria", "Female"), m("s2", 4, "Ana", "Female")]
        pool = eligible_for_category(brothers + sisters, "apply1", None, rules)
        self.assertTrue(all(is_sister(x) for x in pool))
        self.assertEqual({x.display_name for x in pool}, {"Maria", "Ana"})

    def test_apply4_males_only_when_configured(self):
        rules = RulesConfig(males_only_categories={"apply4"})
        members = [m("b1", 1, "João", "Male"), m("s1", 3, "Maria", "Female")]
        pool = eligible_for_category(members, "apply4", None, rules)
        self.assertEqual({x.display_name for x in pool}, {"João"})

    def test_female_preference_never_assigns_brother_apply1(self):
        rules = RulesConfig()
        members = [
            m("b1", 1, "Chagas", "Male", privileges={"apply"}),
            m("s1", 3, "Maria", "Female", privileges={"apply"}),
        ]
        suggestions = suggest_week(
            target_week=date(2026, 10, 26),
            members=members,
            history=[],
            rules=rules,
            eligible_by_category={},
            categories=["apply1"],
        )
        self.assertEqual(suggestions[0]["display_name"], "Maria")
        self.assertNotEqual(suggestions[0].get("hourglass_user_id"), 1)

    def test_female_preference_picks_sister_with_higher_count_over_brother(self):
        rules = RulesConfig()
        members = [
            m("b1", 1, "Brother", "Male", privileges={"apply"}),
            m("s2", 4, "Ana", "Female", privileges={"apply"}),
            m("s1", 3, "Maria", "Female", privileges={"apply"}),
        ]
        history = [
            {
                "member_id": "s1",
                "hourglass_user_id": 3,
                "week_date": "2026-09-01",
                "role_category": "apply1",
            },
        ]
        suggestions = suggest_week(
            target_week=date(2026, 10, 26),
            members=members,
            history=history,
            rules=rules,
            eligible_by_category={},
            categories=["apply1"],
        )
        self.assertEqual(suggestions[0]["member_id"], "s2")


class TestSpacing(unittest.TestCase):
    def test_same_role_spacing_blocks(self):
        rules = RulesConfig(spacing=SpacingConfig(same_role_min_weeks=3, sister_fm_min_weeks=3))
        member = m("s1", 10, "Maria", "Female")
        last_role = {10: {"apply1": date(2026, 10, 5)}}
        ok, reason = spacing_ok(
            member,
            "apply1",
            date(2026, 10, 19),
            last_role,
            {},
            rules,
        )
        self.assertFalse(ok)
        self.assertIn("espaçamento", reason)

    def test_spacing_allows_after_min_weeks(self):
        rules = RulesConfig(spacing=SpacingConfig(same_role_min_weeks=2))
        member = m("s1", 10, "Maria", "Female")
        last_role = {10: {"chairman": date(2026, 10, 5)}}
        ok, _ = spacing_ok(member, "chairman", date(2026, 10, 19), last_role, {}, rules)
        self.assertTrue(ok)


class TestFairRotation(unittest.TestCase):
    def test_picks_lowest_count(self):
        rules = RulesConfig()
        members = [
            m("a", 1, "Alice", "Female"),
            m("b", 2, "Beatriz", "Female"),
        ]
        history = [
            {
                "member_id": "a",
                "hourglass_user_id": 1,
                "week_date": "2026-09-01",
                "role_category": "apply1",
            },
            {
                "member_id": "a",
                "hourglass_user_id": 1,
                "week_date": "2026-09-08",
                "role_category": "apply1",
            },
        ]
        suggestions = suggest_week(
            target_week=date(2026, 10, 26),
            members=members,
            history=history,
            rules=rules,
            eligible_by_category={},
            categories=["apply1"],
        )
        self.assertEqual(suggestions[0]["member_id"], "b")

    def test_no_duplicate_same_week_student_assistant(self):
        rules = RulesConfig()
        members = [
            m("a", 1, "Alice", "Female"),
            m("b", 2, "Beatriz", "Female"),
        ]
        suggestions = suggest_week(
            target_week=date(2026, 10, 26),
            members=members,
            history=[],
            rules=rules,
            eligible_by_category={},
            categories=["apply1", "apply1_assistant"],
        )
        ids = [s["member_id"] for s in suggestions if s.get("member_id")]
        self.assertEqual(len(ids), len(set(ids)))


class TestAliasAndBans(unittest.TestCase):
    def test_alias_history_merges_onto_canonical_member(self):
        rules = RulesConfig(hourglass_id_aliases={"842476": 3040773})
        canon = m("canon", 3040773, "Adriana Souza", "Female")
        dupe = m("dupe", 842476, "Adriana", "Female")
        members = filter_members_for_rules([canon, dupe], rules)
        self.assertEqual([x.hourglass_user_id for x in members], [3040773])
        history = [
            {
                "member_id": "dupe",
                "hourglass_user_id": 842476,
                "week_date": "2026-01-01",
                "role_category": "chairman",
            },
            {
                "member_id": "canon",
                "hourglass_user_id": 3040773,
                "week_date": "2026-01-08",
                "role_category": "chairman",
            },
        ]
        members_by_uid = {canon.hourglass_user_id: canon}
        counts, last_role, _ = build_history_index(
            history, rules=rules, members_by_uid=members_by_uid
        )
        self.assertEqual(counts["chairman"]["canon"], 2)
        self.assertEqual(last_role[3040773]["chairman"].isoformat(), "2026-01-08")
        self.assertEqual(canonical_hourglass_uid(842476, rules), 3040773)

    def test_category_ban_excludes_spiritual_gems(self):
        rules = RulesConfig(category_bans_by_uid={"3040773": ["spiritual_gems"]})
        adriana = m("a1", 3040773, "Adriana Souza", "Female", privileges={"gems"})
        other = m("b1", 99, "Outra", "Female", privileges={"gems"})
        pool = eligible_for_category([adriana, other], "spiritual_gems", None, rules)
        self.assertEqual({x.display_name for x in pool}, {"Outra"})
        pool_chair = eligible_for_category([adriana, other], "chairman", None, rules)
        self.assertEqual(len(pool_chair), 2)

    def test_suggest_week_never_picks_banned_category(self):
        rules = RulesConfig(category_bans_by_uid={"42": ["auxiliary_counselor"]})
        members = [
            m("only", 42, "Benicio", "Male", metadata={"elder": True}),
            m("alt", 43, "Outro", "Male", metadata={"elder": True}),
        ]
        suggestions = suggest_week(
            target_week=date(2026, 10, 26),
            members=members,
            history=[],
            rules=rules,
            eligible_by_category={},
            categories=["auxiliary_counselor"],
        )
        self.assertEqual(suggestions[0]["hourglass_user_id"], 43)


class TestApply4Discourse(unittest.TestCase):
    def test_stutalk_requires_male(self):
        week = {
            "fm": [
                {"type": "initcall"},
                {"type": "rv"},
                {"type": "study"},
                {"type": "stutalk", "title": "6. Discurso"},
            ]
        }
        self.assertTrue(apply4_requires_male_student(week))

    def test_dialogue_apply4_allows_sisters(self):
        week = {
            "fm": [
                {"type": "initcall"},
                {"type": "rv"},
                {"type": "study"},
                {"type": "initcall"},
            ]
        }
        self.assertFalse(apply4_requires_male_student(week))

    def test_missing_week_defaults_male_only(self):
        self.assertTrue(apply4_requires_male_student(None))


class TestElderMsOnly(unittest.TestCase):
    def test_gems_requires_elder_or_ms_privilege(self):
        rules = RulesConfig()
        publisher = m("p1", 1, "Pub", "Male", privileges={"apply"})
        ms = m("ms1", 2, "Servo", "Male", privileges={"gems"})
        pool = eligible_for_category([publisher, ms], "spiritual_gems", None, rules)
        self.assertEqual({x.id for x in pool}, {"ms1"})

    def test_auxiliary_counselor_metadata_elder(self):
        rules = RulesConfig()
        elder = m("e1", 1, "Ancião", "Male", metadata={"elder": True})
        pub = m("p1", 2, "Pub", "Male")
        self.assertTrue(is_elder_or_ministerial_servant(elder, category="auxiliary_counselor"))
        pool = eligible_for_category([elder, pub], "auxiliary_counselor", None, rules)
        self.assertEqual(len(pool), 1)


class TestHistoryIndex(unittest.TestCase):
    def test_counts_per_category(self):
        history = [
            {"member_id": "x", "hourglass_user_id": 5, "week_date": "2026-01-01", "role_category": "chairman"},
            {"member_id": "x", "hourglass_user_id": 5, "week_date": "2026-01-08", "role_category": "chairman"},
        ]
        counts, _, _ = build_history_index(history)
        self.assertEqual(counts["chairman"]["x"], 2)


if __name__ == "__main__":
    unittest.main()
