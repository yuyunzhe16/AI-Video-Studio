"""Offline pronunciation tests with synthetic credentials, timestamps and PCM."""
from contextlib import chdir
import json
from pathlib import Path
from unittest.mock import patch

from zk_native import tts

if __package__:
    from ._support import Workspace, run_cli
else:
    from _support import Workspace, run_cli


class PronunciationTests(Workspace):
    def setUp(self):
        super().setUp()
        self.root = self.folder / "测试账号"
        self.root.mkdir()
        (self.root / "account.json").write_text('{"voice":"liufei"}', encoding="utf-8")
        project = self.root / "制作中" / "第一期"
        project.mkdir(parents=True)
        self.enterContext(chdir(project))
        self.output = self.root / "out"
        self.enterContext(patch.object(tts, "_load_creds", side_effect=lambda *a, **kw: ({"tighten": False}, {})))
        self.enterContext(patch.object(tts, "urlopen", side_effect=AssertionError("Offline tests only")))
        self.sent = []
        self.tokenize = list

        def fake_tts(block, defaults, creds):
            text = block["text"]
            self.sent.append(text)
            tokens = self.tokenize(text)
            words = [{"w": w, "s": i / 10, "e": (i + 1) / 10} for i, w in enumerate(tokens)]
            return dict(words=words, duration=len(tokens) / 10, sr=1000, ch=1, sw=2, pcm=bytes(len(tokens) * 200))

        self.enterContext(patch.object(tts, "_call_block", side_effect=fake_tts))

    def captions(self):
        return json.loads((self.output / "timestamps.json").read_text(encoding="utf-8"))

    def test_voice_inference_and_cli_defaults(self):
        Path("口播稿.md").write_text("# 试音", encoding="utf-8")
        run_cli("tts")
        self.assertEqual(json.loads(Path("audio/timestamps.json").read_text(encoding="utf-8"))["voice"], "liufei")
        for account, voice in (("创作 A", "liufei"), ("books", "dayi"), ("003", "qinqienv")):
            script = self.root / account / "制作中/001/口播稿.md"
            script.parent.mkdir(parents=True)
            (self.root / account / "account.json").write_text(json.dumps({"voice": voice}), encoding="utf-8-sig")
            script.write_text("试音", encoding="utf-8")
            tts.synthesize(self.output, script_path=script)
            self.assertEqual(self.captions()["voice"], voice)
        with self.assertRaisesRegex(ValueError, "--voice"):
            tts.synthesize(self.output, script_path=self.folder / "unknown/口播稿.md")
        tts.synthesize(self.output, voice="dayi", script_path=script)
        self.assertEqual(self.captions()["voice"], "dayi")

    def test_invalid_voice_config_is_actionable_before_synthesis(self):
        for invalid in ('{', '[]', '{"voice":"unknown"}', '{"voice":["liufei"]}'):
            Path("account.json").write_text(invalid, encoding="utf-8")
            with self.assertRaisesRegex(ValueError, "account.json"):
                tts.synthesize(self.output, text="试音")
        self.assertFalse(self.sent)
        tts.synthesize(self.output, text="试音", voice="dayi")
        self.assertEqual(self.captions()["voice"], "dayi")

    def test_script_diff_positions_and_caption_formats(self):
        script = "A，B。\n关键数据需要现场核实确认！再见。"
        missing = tts.diff_script_vs_subtitles(script, [{"text": "a b"}, {"text": "再见"}])
        self.assertEqual(len(missing), 1)
        self.assertIn("6–17", missing[0])
        self.assertIn("关键数据需要现场核实确认", missing[0])
        self.assertTrue(tts.diff_script_vs_subtitles("开始。停一下！继续。", ["开始继续"]))
        self.assertFalse(tts.diff_script_vs_subtitles("数字1要核对。", ["数字一要核对"]))
        srt = self.root / "clean.srt"
        srt.write_text("1\n00:00:00,000 --> 00:00:01,000\n<i>a b</i>\n123\n\n"
                       "2\n00:00:01,000 --> 00:00:02,000\n再见\n", encoding="utf-8-sig")
        self.assertEqual(tts.diff_script_vs_subtitles("AB 123，再见！", srt), [])
        self.assertIn("关键数据", tts.diff_script_vs_subtitles(script, srt)[0])
        ass = self.root / "clean.ass"
        ass.write_text("[Events]\nDialogue: 0,0:00:00.00,0:00:01.00,Default,,0,0,0,,"
                       r"{\c&Habcdef&}a b\N123，再见", encoding="utf-8-sig")
        self.assertEqual(tts.diff_script_vs_subtitles("AB 123，再见！", ass), [])
        self.assertIn("关键数据", tts.diff_script_vs_subtitles(script, ass)[0])

    def test_missing_passage_warns_without_inventing_native_words(self):
        self.tokenize = lambda _: ["开场", "结束"]
        report = tts.synthesize(self.output, text="开场。甲乙丙丁戊己庚辛壬癸。结束。")
        self.assertIn("甲乙丙丁戊己庚辛壬癸", " ".join(report["subtitleWarnings"]))
        self.assertEqual([w["w"] for w in self.captions()["words"]], ["开场", "结束"])
        self.assertEqual([w["sf"] for w in self.captions()["words"]], [0, 3])

    def test_control_tags_at_utf8_boundaries_stay_atomic(self):
        for tag in ("[叹气]", "[sighs]"):
            with self.subTest(tag=tag):
                prefix = "音" * 292  # 876 bytes, too little room for either tag.
                self.sent.clear()
                report = tts.synthesize(self.output, text=prefix + tag + "请读VLA")
                self.assertEqual(report["calls"], 2)
                self.assertCountEqual(self.sent, [prefix, tag + "请读V L A"])
                # This fixture deliberately echoes even the brackets, one token per character.
                captions = "".join(c["text"] for c in self.captions()["cues"])
                self.assertEqual(captions, prefix + "请读VLA")
                with self.assertRaisesRegex(ValueError, "block limit"):
                    list(tts._chunks(tag, [], len(tag.encode()) - 1))

    def test_diff_ignores_only_controls_and_keeps_source_positions(self):
        prefix = "开场。[叹气][sighs][laughs]"
        self.assertEqual(tts.diff_script_vs_subtitles(prefix + "结束。", ["开场结束"]), [])
        for text in ("【确实遗漏了这句话的内容】", "[这是链接中的正文内容](https://example.invalid)",
                     "[" + "字" * 33 + "]"):
            with self.subTest(text=text):
                missing = tts.diff_script_vs_subtitles(prefix + text + "。结束。", ["开场结束"])
                self.assertEqual(len(missing), 1)
                self.assertIn(f"第 {len(prefix) + 2}–", missing[0])

    def test_bad_speed_and_json_script_rejected_before_synthesis(self):
        for speed in (0, -1, float("inf"), float("nan")):
            with self.assertRaisesRegex(ValueError, "--speed"):
                tts.synthesize(self.output, text="试音", speed=speed)
        script = Path("script.json")
        script.write_text('{"text":"hello"}')
        with self.assertRaisesRegex(ValueError, "Markdown"):
            tts.synthesize(self.output, script_path=script)
        self.assertFalse(self.sent)

    def test_markdown_defaults_and_canonical_artifacts(self):
        script = self.root / "口播稿.md"
        canonical = ["π1.0", "π0.7", "π1", "VLA", "SLAM", "RTOS", "ChatGPT", "Qwen3-8B", "System 2"]
        spoken = ["派一点零", "派零点七", "派一", "V L A", "Slam", "R T O S", "Chat G P T", "Qwen三，八B", "System Two"]
        script.write_text("# " + "。".join(f"**{s}**" for s in canonical), encoding="utf-8")
        report = tts.synthesize(self.output, script_path=script)
        self.assertEqual(self.sent, ["。".join(spoken)])
        self.assertEqual(report["pronunciationApplied"], len(canonical))
        self.assertNotIn("漏段", str(report["subtitleWarnings"]))
        self.assertEqual(report["inputUtf8Bytes"], len(self.sent[0].encode()))
        data = self.captions()
        self.assertEqual([cue["text"] for cue in data["cues"]], canonical)
        self.assertEqual("".join(word["w"] for word in data["words"]), self.sent[0])
        for name in ("subtitles.srt", "vo-align.txt"):
            artifact = (self.output / name).read_text(encoding="utf-8")
            for term in canonical:
                self.assertIn(term, artifact)
            for term in spoken:
                self.assertNotIn(term, artifact)

    def test_native_word_splits_punctuation_and_expansion_inside_a_token(self):
        # The service may suppress whitespace, omit the spoken comma, change
        # case or normalize an unrelated number when emitting native words.
        self.tokenize = lambda text: ["第一版", "用qwen", "三", "八B和", "V", "L", "A", "。"]
        tts.synthesize(self.output, text="第1版用Qwen3-8B和VLA。")
        cue = self.captions()["cues"][0]
        self.assertEqual(cue["text"], "第一版用Qwen3-8B和VLA")
        self.assertEqual(cue["words"][-2], dict(w="VLA", s=.4, e=.7, sf=12, ef=21))

    def test_script_directory_inline_cwd_and_explicit_pronunciation_precedence(self):
        script = self.root / "script.md"
        script.write_text("VLA和SLAM及RTOS", encoding="utf-8")
        (self.root / "pronunciation.json").write_text('{"VLA":"脚本"}', encoding="utf-8-sig")
        Path("pronunciation.json").write_text('{"VLA":"项目","SLAM":"斯兰"}', encoding="utf-8")
        tts.synthesize(self.output, script_path=script)
        self.assertEqual(self.sent[-1], "脚本和Slam及R T O S")
        tts.synthesize(self.output, text=script.read_text(encoding="utf-8"))
        self.assertEqual(self.sent[-1], "项目和斯兰及R T O S")
        tts.synthesize(self.output, text=script.read_text(encoding="utf-8"), pronunciation={"VLA": "字典"})
        self.assertEqual(self.sent[-1], "字典和斯兰及R T O S")
        override = self.root / "choice.json"
        override.write_text('{"VLA":"指定"}', encoding="utf-8")
        report = run_cli("tts", "--script", script, "--out-dir", self.output, "--voice", "liufei",
                         "--pronunciation", override)
        self.assertEqual(report["pronunciationApplied"], 3)
        self.assertEqual(self.sent[-1], "指定和Slam及R T O S")
        self.assertEqual(self.captions()["cues"][0]["text"], "VLA和SLAM及RTOS")

    def test_longest_literal_case_sensitive_nonrecursive_and_word_boundaries(self):
        prefix = "XVLAX VLA0 VLA_v2 vla π1.2 π10 π1.01 System 20 "
        text = prefix + "学VLA和VLA-Pro及C++与π1.0"
        result = tts.synthesize(self.output, text=text, pronunciation={
            "VLA-Pro": "专业版", "C++": "VLA", "π1": "PI",
        })
        self.assertEqual(self.sent[0], prefix + "学V L A和专业版及VLA与派一点零")
        self.assertEqual(result["pronunciationApplied"], 4)
        self.assertIn("VLA-Pro", (self.output / "subtitles.srt").read_text(encoding="utf-8"))

    def test_ambiguous_spoken_text_is_only_restored_at_edited_positions(self):
        text = "读作派一和π1再到PI和派一"
        result = tts.synthesize(self.output, text=text, pronunciation={"PI": "派一"})
        self.assertEqual(self.sent[0], "读作派一和派一再到派一和派一")
        self.assertEqual(self.captions()["cues"][0]["text"], text)
        self.assertEqual(result["pronunciationApplied"], 2)
        result = tts.synthesize(self.output, text="学VLA和派一", pronunciation={"VLA": "VLA"})
        self.assertEqual(result["pronunciationApplied"], 0)
        self.assertEqual(self.captions()["cues"][0]["text"], "学VLA和派一")

    def test_oversize_expansion_stays_atomic_across_concurrent_requests(self):
        text = "音" * 292 + "π1.0和π1\n\n第二段VLA"
        result = tts.synthesize(self.output, text=text, workers=3)
        self.assertEqual(result["calls"], 3)
        self.assertEqual(result["pronunciationApplied"], 3)
        self.assertTrue(all(len(value.encode()) <= 880 for value in self.sent))
        self.assertCountEqual(self.sent, ["音" * 292, "派一点零和派一", "第二段V L A"])
        self.assertEqual("".join(c["text"] for c in self.captions()["cues"]), text.replace("\n", ""))
        with self.assertRaisesRegex(ValueError, "block limit"):
            tts.synthesize(self.output, text="VLA", pronunciation={"VLA": "音" * 300})

    def test_invalid_dictionary_fails_before_api_call(self):
        path = self.root / "custom.json"
        for invalid in ([], {"": "x"}, {"x": " "}, {"VLA": 15}):
            path.write_text(json.dumps(invalid), encoding="utf-8")
            with self.subTest(invalid=invalid), self.assertRaisesRegex(ValueError, "Pronunciation"):
                tts.synthesize(self.output, text="VLA", pronunciation=path)
        with self.assertRaises(FileNotFoundError):
            tts.synthesize(self.output, text="VLA", pronunciation=self.root / "missing.json")
        self.assertFalse(self.sent)
