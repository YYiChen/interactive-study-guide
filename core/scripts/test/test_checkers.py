# -*- coding: utf-8 -*-
"""check_math.py / check_training.py 的规则回归测试（离线、纯标准库）。

这两支脚本是多项目共用的判据来源，所以"不误报"必须可复跑：
文件名、路径、HTML 标签、符号表首列、代码片段都要放行；数学内容必须抓到。
"""
import os
import subprocess
import sys
import tempfile
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
SCRIPTS = os.path.dirname(HERE)
sys.path.insert(0, SCRIPTS)

import check_math  # noqa: E402
import check_training  # noqa: E402


def classify(text, has_subsup=False, symbol_cell=False):
    return check_math.classify(text, has_subsup, symbol_cell)[0]


class TestMathWhitelist(unittest.TestCase):
    """白名单：这些不该被计入 <code> 数学数。"""

    def test_filename(self):
        for s in ("build_chapter.py", "meta.json", "page_script.json", "full.md"):
            self.assertEqual(classify(s), "code", s)

    def test_path(self):
        for s in ("core/scripts/check_math.py", "../assets/vendor/tex-svg.js", "C:/x/y.html"):
            self.assertEqual(classify(s), "code", s)

    def test_html_tag_and_selector(self):
        for s in ('<div class="tabpage">', "</td>", ".eqnote", "#page-p1"):
            self.assertEqual(classify(s), "code", s)

    def test_symbol_table_first_cell(self):
        self.assertEqual(classify("f(t)", symbol_cell=True), "code")
        self.assertEqual(classify("τ", symbol_cell=True), "code")

    def test_code_snippets(self):
        for s in ("% 教学参数\nKm = 100;", "gotoText('键')", "[tau_m 1]", "60/(2*pi)", "+-"):
            self.assertEqual(classify(s), "code", s)

    def test_english_term(self):
        for s in ("superposition", "dominant root", "C.E."):
            self.assertEqual(classify(s), "code", s)


class TestMathDetection(unittest.TestCase):
    """数学内容：必须抓到。"""

    def test_inline_forms(self):
        for s in ("1/s", "A/s²", "s = −1", "G(s)", "ζ", "ωₙ", "0.772 s", "4τ", "4/|Re|", "A, B, C"):
            self.assertEqual(classify(s), "math", s)

    def test_subsup_masquerade(self):
        self.assertEqual(classify("e−st", has_subsup=True), "math")

    def test_bulk_page(self):
        """一份含典型页面的临时 HTML：数学命中 3，放行 4。"""
        html = """<html><body data-archetype="exam-prep">
        <table><tr><th>符号</th><th>读法</th></tr>
        <tr><td><code>f(t)</code></td><td>f of t</td></tr></table>
        <p>见 <code>build_chapter.py</code> 与 <code>meta.json</code>；用 <code>&lt;div&gt;</code> 包一层。</p>
        <p>公式写成 <code>1/s</code>、<code>G(s)</code>、<code>ζ = 0.5</code>。</p>
        </body></html>"""
        with tempfile.NamedTemporaryFile("w", suffix=".html", delete=False, encoding="utf-8") as fh:
            fh.write(html)
            path = fh.name
        try:
            r = check_math.audit(path)
            self.assertEqual(r["code_math"], 3, r)
            self.assertEqual(r["code_whitelisted"], 4, r)
        finally:
            os.unlink(path)


class TestTraining(unittest.TestCase):
    def _write(self, body, archetype="exam-prep", items=()):
        divs = "".join('<div class="practice" data-practice="%s">q</div>' % lv for lv in items)
        html = '<html><body data-archetype="%s">%s%s</body></html>' % (archetype, divs, body)
        fh = tempfile.NamedTemporaryFile("w", suffix=".html", delete=False, encoding="utf-8")
        fh.write(html)
        fh.close()
        self.addCleanup(os.unlink, fh.name)
        return fh.name

    def test_full_set_passes(self):
        path = self._write("", items=["basic"] * 2 + ["applied"] * 2 + ["readchart"] * 2 + ["challenge"] * 2)
        self.assertEqual(check_training.main([path]), 0)

    def test_missing_layer_fails(self):
        path = self._write("", items=["basic"] * 4 + ["applied"] * 2 + ["readchart"] * 2)
        self.assertEqual(check_training.main([path]), 1)
        r = check_training.audit(path)
        self.assertEqual(r["counts"]["challenge"], 0)

    def test_zero_practice_fails(self):
        path = self._write('<div class="practice">old style</div>')
        self.assertEqual(check_training.main([path]), 1)
        r = check_training.audit(path)
        self.assertEqual(r["total"], 0)
        self.assertEqual(len(r["unlabeled"]), 1)

    def test_invalid_label_fails(self):
        path = self._write("", items=["basic"] * 2 + ["applied"] * 2 + ["readchart"] * 2 + ["hard"] * 2)
        self.assertEqual(check_training.main([path]), 1)

    def test_archetype_aware_exempts_principle(self):
        path = self._write("", archetype="principle")
        self.assertEqual(check_training.main([path]), 1)
        self.assertEqual(check_training.main([path, "--archetype-aware"]), 0)


class TestScriptsAsPrograms(unittest.TestCase):
    """CLI 契约：退出码与 --json 可用（下游 CI 依赖）。"""

    def test_exit_codes(self):
        with tempfile.NamedTemporaryFile("w", suffix=".html", delete=False, encoding="utf-8") as fh:
            fh.write('<html><body data-archetype="exam-prep"><p><code>1/s</code></p></body></html>')
            bad = fh.name
        with tempfile.NamedTemporaryFile("w", suffix=".html", delete=False, encoding="utf-8") as fh:
            fh.write('<html><body data-archetype="exam-prep"><p>用 \\(1/s\\) 排版，见 <code>a.py</code>。</p></body></html>')
            good = fh.name
        try:
            self.assertEqual(subprocess.call([sys.executable, os.path.join(SCRIPTS, "check_math.py"), bad],
                                             stdout=subprocess.DEVNULL), 1)
            self.assertEqual(subprocess.call([sys.executable, os.path.join(SCRIPTS, "check_math.py"), good],
                                             stdout=subprocess.DEVNULL), 0)
            self.assertEqual(subprocess.call([sys.executable, os.path.join(SCRIPTS, "check_training.py"), bad],
                                             stdout=subprocess.DEVNULL), 1)
        finally:
            os.unlink(bad)
            os.unlink(good)


if __name__ == "__main__":
    unittest.main(verbosity=2)
