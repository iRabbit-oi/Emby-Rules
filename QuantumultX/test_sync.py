"""Use dummy data only. Never load a device profile in CI."""
import copy
import json
import unittest
from pathlib import Path

from merge import merge, validate
from watch import compare, snapshot

ROOT = Path(__file__).resolve().parent
OLD = "https://ddgksf2013.top/filter/old.list"
NEW = "https://ddgksf2013.top/filter/new.list"
RULE = OLD + ", tag=自选, force-policy=Emby节点, enabled=false, opt-parser=true, inserted-resource=true"
BASE = ("\ufeff[general]\r\n[server_remote]\r\nhttps://example.invalid/private, tag=private\r\n"
        "[policy]\r\nstatic=Emby节点, direct\r\n[filter_remote]\r\n" + RULE +
        "\r\n# " + RULE + "\r\n[rewrite_remote]\r\n" + RULE +
        "\r\n[filter_local]\r\nfinal, direct\r\n[mitm]\r\n# example only\r\n")
ONE = {"section": "filter_remote", "old": OLD, "new": NEW, "old_parser": True, "new_parser": False}


def apply(text=BASE, **kwargs):
    patch = dict(ONE, **kwargs)
    return merge(text.encode(), {"schema": 1, "fixes": [patch]})


class SyncTests(unittest.TestCase):
    def test_manifest(self):
        validate(json.loads((ROOT / "fixes.json").read_text()))
        data = json.loads((ROOT / "baseline.json").read_text())
        self.assertEqual(compare(data, data), [])
        changed = copy.deepcopy(data)
        changed["checksums"]["dns"] = "0" * 64
        self.assertIn("dns", compare(data, changed)[0])

    def test_preserve(self):
        out, n = apply()
        self.assertEqual(n, 1)
        expected = BASE.replace(OLD, NEW, 1).replace("opt-parser=true", "opt-parser=false", 1)
        self.assertEqual(out, expected.encode())
        self.assertEqual(apply(out.decode()), (out, 0))

    def test_same_url_rewrite(self):
        out, n = apply(new=OLD, section="rewrite_remote")
        self.assertEqual(n, 1)
        self.assertEqual(out, BASE.replace("[rewrite_remote]\r\n" + RULE,
                                         "[rewrite_remote]\r\n" + RULE.replace("parser=true", "parser=false")).encode())

    def test_skip_ambiguous_or_custom(self):
        for other in (RULE.replace(OLD, OLD+"#custom"), RULE.replace("parser=true", "parser=false"),
                      RULE+"\r\n"+RULE, RULE+"\r\n"+RULE.replace(OLD, NEW), ";"+RULE):
            text = BASE.replace(RULE, other, 1)
            self.assertEqual(apply(text), (text.encode(), 0))

    def test_reject_invalid(self):
        for edit in (dict(section="server_remote"), dict(new="http://ddgksf2013.top/filter/a"),
                     dict(new=NEW+"?v=test"), dict(new=NEW+", enabled=true"),
                     dict(new=NEW+"\n[mitm]"), dict(new=NEW.replace("ddgksf2013.top", "untrusted.invalid")),
                     dict(new=NEW.replace("/filter/", "/rewrite/")), dict(new_parser=1)):
            with self.assertRaises(ValueError):
                apply(**edit)
        with self.assertRaises(ValueError):
            snapshot(b"<html>Access denied</html>")

    def test_no_input_no_change(self):
        self.assertEqual(merge(BASE.encode(), {"schema": 1, "fixes": []}), (BASE.encode(), 0))


if __name__ == "__main__":
    unittest.main()
