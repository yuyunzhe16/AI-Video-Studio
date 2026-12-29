"""Offline checks at the Volcengine HTTP and NDJSON boundaries."""
import base64
import hashlib
import io
import json
import os
from pathlib import Path
import struct
from unittest.mock import patch
from uuid import UUID

from zk_native import preflight, tts

if __package__:
    from ._support import Workspace, run_cli
else:
    from _support import Workspace, run_cli


def wav(pcm, *, streaming=False, rate=24000, channels=1, width=2):
    align = channels * width
    fmt = struct.pack("<HHIIHH", 1, channels, rate, rate * align, align, width * 8)
    # A padded odd-sized chunk prevents a hard-coded 44-byte header from passing.
    body = b"WAVEfmt " + struct.pack("<I", len(fmt)) + fmt + b"JUNK\x01\0\0\0x\0"
    body += b"data" + struct.pack("<I", 0xFFFFFFFF if streaming else len(pcm)) + pcm
    if not streaming:
        body += b"JUNK\x02\0\0\0ok"
    return b"RIFF" + struct.pack("<I", 0xFFFFFFFF if streaming else len(body)) + body


def ndjson(*events):
    return "\n".join(json.dumps(event, ensure_ascii=False) for event in events)


def audio(data):
    return {"event": "audio", "audio": base64.b64encode(data).decode("ascii")}


READY = {"event": "ready", "session_id": "offline"}
FINAL = {"event": "final", "is_final": True, "reason": "TTS_STREAM_FINAL_REASON_CLOSED",
         "usage": {"characters": 2}}
WORDS = [{"word": "试", "startTime": .05, "endTime": .21},
         {"word": "音", "startTime": .32, "endTime": .49}]
BATCH_FILES = ("vo.wav", "vo-align.txt", "subtitles.srt", "timestamps.json")


class VolcengineTests(Workspace):
    def setUp(self):
        super().setUp()
        self.cfg = self.folder / "voice.local.json"
        self.enterContext(patch.object(tts, "LOCAL_VOICE_CFG", self.cfg))
        self.enterContext(patch.dict(os.environ, {
            "AI_VIDEO_VOICE_ENV": str(self.folder / "absent.env"),
            "DOUBAO_APP_ID": "app", "DOUBAO_ACCESS_TOKEN": "token", "DOUBAO_API_KEY": "key",
            "DOUBAO_AUTH_MODE": "legacy",
        }))
        self.pcm = b"\x00\x20" * 12000
        self.response = ndjson(READY, audio(wav(self.pcm, streaming=True)),
                               {"event": "alignment", "text": "试音", "words": WORDS}, FINAL)
        self.http = self.enterContext(patch.object(tts, "urlopen",
                                                  side_effect=lambda *a, **kw: io.BytesIO(self.response.encode())))
        Path("口播稿.md").write_text("试音", encoding="utf-8")

    def request(self, voice, *options):
        self.http.reset_mock()
        run_cli("tts", "--voice", voice, *options)
        self.http.assert_called_once()
        req = self.http.call_args.args[0]
        self.assertEqual(req.get_method(), "POST")
        headers = {k.lower(): v for k, v in req.header_items()}
        self.assertEqual(headers["content-type"], "application/json")
        self.assertEqual(UUID(headers["x-api-request-id"]).version, 4)
        return req.full_url, headers, json.loads(req.data)

    def test_script_sha256_normalizes_crlf_and_outer_whitespace(self):
        expected = hashlib.sha256("甲  乙\n丙".encode("utf-8")).hexdigest()
        self.assertEqual(tts.script_sha256(" \t甲  乙\r\n丙\r\n"), expected)

    def test_batch_fingerprints_and_subtitle_warnings(self):
        Path("口播稿.md").write_text("# **试**。\n这句话没有出现在字幕里。", encoding="utf-8")
        self.response = ndjson(READY, audio(wav(self.pcm)), {"event": "alignment", "words": WORDS[:1]}, FINAL)
        report = tts.synthesize("out", voice="liufei")
        timeline = json.loads(Path(report["timestamps"]).read_text(encoding="utf-8"))
        script = "试。\n这句话没有出现在字幕里。"
        self.assertEqual(timeline["scriptSha256"], hashlib.sha256(script.encode("utf-8")).hexdigest())
        self.assertEqual(timeline["audioSha256"], hashlib.sha256(Path(report["vo"]).read_bytes()).hexdigest())
        self.assertEqual(len(timeline["subtitleWarnings"]), 2)
        self.assertIn("very short", timeline["subtitleWarnings"][0])
        self.assertIn("这句话没有出现在字幕里", timeline["subtitleWarnings"][1])
        for key in ("scriptSha256", "audioSha256", "subtitleWarnings"):
            self.assertEqual(report[key], timeline[key])
        self.assertEqual(list(Path("out").glob(".zk-tts-*")), [])

    def test_batch_stages_all_files_before_replacing_timestamps_last(self):
        out = self.folder / "out"
        replace = Path.replace
        committed = []

        def record_replace(source, target):
            if not committed:
                staged = list(out.glob(".zk-tts-*"))
                self.assertEqual(len(staged), 4)
                self.assertTrue(all(path.stat().st_size > 0 for path in staged))
            self.assertEqual(source.parent, out)
            self.assertTrue(source.name.startswith(".zk-tts-"))
            committed.append(target)
            return replace(source, target)

        with patch.object(Path, "replace", record_replace):
            tts.synthesize(out, voice="liufei")
        self.assertEqual(committed, [out / name for name in BATCH_FILES])
        self.assertEqual(list(out.glob(".zk-tts-*")), [])

    def test_trailing_punctuation_does_not_overlap_next_caption_or_move_its_word(self):
        Path("口播稿.md").write_text("小车停下。检查地图。", encoding="utf-8")
        words = [{"word": "小车停下", "startTime": .01, "endTime": .24},
                 {"word": "。", "startTime": .25, "endTime": .26},
                 {"word": "检查地图。", "startTime": .25, "endTime": .48}]
        self.response = ndjson(READY, audio(wav(self.pcm)), {"event": "alignment", "words": words}, FINAL)
        report = tts.synthesize("out", voice="liufei")
        first, second = json.loads(Path(report["timestamps"]).read_text(encoding="utf-8"))["cues"]
        self.assertEqual(first["words"][-1]["e"], .26)
        self.assertEqual((first["e"], second["s"], second["words"][0]["s"]), (.25, .25, .25))
        self.assertEqual(first["ef"], second["sf"])
        _, errors, _ = preflight.parse_srt(Path(report["srt"]))
        self.assertEqual(errors, [])

    def test_staging_failure_preserves_entire_previous_batch(self):
        out = self.folder / "out"
        out.mkdir()
        previous = {out / name: f"previous {name}".encode() for name in BATCH_FILES}
        for path, data in previous.items():
            path.write_bytes(data)
        for name in BATCH_FILES:
            with self.subTest(file=name):
                method = "write_bytes" if name == "vo.wav" else "write_text"
                write = getattr(Path, method)

                def fail_write(path, data, *args, **kwargs):
                    if path.name.endswith(name):
                        write(path, data[:10], *args, **kwargs)
                        raise OSError(f"interrupted write to {name}")
                    return write(path, data, *args, **kwargs)

                with patch.object(Path, method, fail_write), self.assertRaisesRegex(OSError, "interrupted"):
                    tts.synthesize(out, voice="liufei")
                for path, data in previous.items():
                    self.assertEqual(path.read_bytes(), data, path.name)
                self.assertEqual(list(out.glob(".zk-tts-*")), [])

    def test_empty_staged_subtitles_abort_before_any_replacement(self):
        out = self.folder / "out"
        with patch.object(tts, "build_cues_from_words", return_value=[]), self.assertRaises(OSError):
            tts.synthesize(out, voice="liufei")
        self.assertEqual(list(out.iterdir()), [])

    def test_interrupted_commit_restores_the_entire_previous_batch(self):
        out = self.folder / "out"
        out.mkdir()
        previous = {out / name: f"previous {name}".encode() for name in BATCH_FILES}
        for path, data in previous.items():
            path.write_bytes(data)
        replace = Path.replace

        def fail_replace(source, target):
            if target.name == blocked:
                raise OSError("interrupted commit")
            return replace(source, target)

        for blocked in reversed(BATCH_FILES):
            with self.subTest(blocked=blocked), patch.object(Path, "replace", fail_replace):
                with self.assertRaisesRegex(OSError, "interrupted"):
                    tts.synthesize(out, voice="liufei")
                self.assertEqual({p: p.read_bytes() for p in out.iterdir()}, previous)

    def test_preset_urls_legacy_auth_and_v3_body(self):
        for voice, speaker in (("liufei", "multi_male_liufei2_v3_uranus_bigtts"),
                               ("dayi", "multi_male_dayi_v3_uranus_bigtts"),
                               ("qinqienv", "multi_female_qinqienv_v3_uranus_bigtts")):
            with self.subTest(voice=voice):
                url, headers, body = self.request(voice)
                self.assertEqual(url, f"https://voice.cn-beijing.volces.com/api/v3/text-to-speech/{speaker}/streaming")
                self.assertEqual((headers["x-api-app-id"], headers["x-api-access-key"]), ("app", "token"))
                self.assertNotIn("x-api-key", headers)
                self.assertNotIn("x-api-resource-id", headers)
                settings = {"speed": 1.2, "volume": 1.1}
                if voice == "qinqienv":
                    settings["instructions"] = [tts._QINQIENV_DIRECTION]
                self.assertEqual(body, {
                    "text": "试音", "model_id": "doubao-seed-tts-3.0", "enable_subtitle": True,
                    "output_format": {"format": "wav", "sample_rate": 24000}, "voice_settings": settings,
                })

    def test_api_key_settings_and_cli_precedence(self):
        os.environ["DOUBAO_AUTH_MODE"] = "api-key"
        self.cfg.write_text(json.dumps({"speed": .85, "volume": 1.25}))
        _, headers, body = self.request("dayi")
        self.assertEqual(headers["x-api-key"], "key")
        self.assertNotIn("x-api-app-id", headers)
        self.assertNotIn("x-api-access-key", headers)
        self.assertEqual(body["voice_settings"], {"speed": .85, "volume": 1.25})
        self.cfg.write_text(json.dumps({"speed": 1.2, "volume": 0.0}))
        _, _, body = self.request("dayi", "--speed", "1.235", "--direction", "随口聊聊")
        self.assertEqual(body["voice_settings"], {"speed": 1.235, "volume": .1, "instructions": ["随口聊聊"]})

    def test_friendly_voice_splits_paragraphs_and_tightens_long_silence(self):
        # Two 0.5 s voiced sections separated by a 0.6 s paragraph pause.
        pcm = self.pcm + bytes(28800)
        self.response = ndjson(READY, audio(wav(pcm, streaming=True)),
                               {"event": "alignment", "words": WORDS}, FINAL)
        report = tts.synthesize("out", voice="qinqienv", text="试音\n\n试音")
        self.assertEqual((report["calls"], self.http.call_count, report["sampleRate"]), (2, 2, 24000))
        for call in self.http.call_args_list:
            body = json.loads(call.args[0].data)
            self.assertEqual(body["text"], "试音")
            self.assertEqual(body["voice_settings"], {"speed": 1.2, "volume": 1.1,
                                                      "instructions": [tts._QINQIENV_DIRECTION]})
        timeline = json.loads(Path(report["timestamps"]).read_text(encoding="utf-8"))
        self.assertTrue(timeline["tightened"])
        self.assertLess(timeline["durationSec"], 1.6)
        self.assertTrue(.5 < timeline["words"][2]["s"] < 1.15)

    def test_inline_controls_reach_api_but_not_captions_or_missing_text_warnings(self):
        script = Path("口播稿.md")
        script.write_text("# [叹气]**试音**[sighs][laughs][happy][VLA](https://example.invalid)",
                          encoding="utf-8")
        # The alignment omits all four controls while retaining an audible gap.
        words = [*WORDS, {"word": "vla", "startTime": .88, "endTime": .98}]
        self.response = ndjson(READY, audio(wav(self.pcm * 2, streaming=True)),
                               {"event": "alignment", "words": words}, FINAL)
        report = tts.synthesize("out", voice="liufei", script_path=script,
                                pronunciation={"叹气": "不替换", "sighs": "不替换", "VLA": "V L A"})
        self.assertEqual(json.loads(self.http.call_args.args[0].data)["text"],
                         "[叹气]试音[sighs][laughs][happy]V L A")
        self.assertEqual(report["pronunciationApplied"], 1)
        self.assertEqual(report["subtitleWarnings"], [])
        srt = Path(report["srt"])
        self.assertEqual(tts._subtitle_text(srt).strip(), "试音VLA")
        self.assertEqual(tts.diff_script_vs_subtitles(script.read_text(encoding="utf-8"), srt), [])
        timeline = json.loads(Path(report["timestamps"]).read_text(encoding="utf-8"))
        self.assertEqual(timeline["cues"][0]["words"][-1]["s"], .88)
        self.assertNotIn("[叹气]", Path(report["alignTxt"]).read_text(encoding="utf-8"))

    def test_unsupported_voice_is_rejected(self):
        with self.assertRaisesRegex(ValueError, "Unsupported voice"):
            tts._load_creds("clone")

    def test_only_recognized_voice_tags_are_silent(self):
        controls = "[叹气][笑声][停顿][sighs][happy][whisper][very low pitch][深吸气][声音发抖][clears throat]"
        self.assertEqual(tts._mask_voice_tags(controls), " " * len(controls))
        self.assertEqual(tts._mask_voice_tags("[happy](url)"), "[happy](url)")
        for term in ("[ROS2]", "[VLA]", "[USB3.0]", "[1]", "[TODO]", "[正文]"):
            with self.subTest(term=term):
                script = controls + term + "发布消息"
                words = [{"w": ch, "s": i / 10, "e": (i + 1) / 10} for i, ch in enumerate(script)]
                captions = "".join(w["w"] for w in tts._caption_words(words, script, []))
                self.assertEqual(captions, term + "发布消息")
                self.assertEqual(tts.diff_script_vs_subtitles(script, [captions]), [])
                warnings = tts.diff_script_vs_subtitles(script, ["发布消息"])
                self.assertIn(f"「{term[1:-1]}」", " ".join(warnings))

    def test_bracketed_terms_survive_http_and_native_alignment(self):
        for script, sent, aligned, expected in (
            ("[ROS2]发布消息", "[ROS2]发布消息", "ros2", "[ROS2]发布消息"),
            ("[叹气][VLA]发布消息", "[叹气](V L A)发布消息", "(vla)", "[VLA]发布消息"),
        ):
            with self.subTest(script=script):
                words = [{"word": aligned, "startTime": .01, "endTime": .17},
                         {"word": "发布消息", "startTime": .21, "endTime": .49}]
                self.response = ndjson(READY, audio(wav(self.pcm)), {"event": "alignment", "words": words}, FINAL)
                report = tts.synthesize("out", text=script, voice="liufei",
                                        pronunciation={"ROS2": "ROS2", "VLA": "V L A"})
                body = json.loads(self.http.call_args.args[0].data)
                self.assertEqual(body["text"], sent)
                self.assertEqual(body.get("enable_inline_tag", True), script.startswith("[叹气]"))
                self.assertEqual(tts._subtitle_text(report["srt"]).strip(), expected)
                self.assertEqual(report["subtitleWarnings"], [])
                timeline = json.loads(Path(report["timestamps"]).read_text(encoding="utf-8"))
                self.assertEqual(timeline["words"][0]["w"], aligned)

    def test_small_measurements_stay_atomic(self):
        for unit in ("5毫米", "3厘米", "2微米", "7纳米", "8毫秒", "3千克", "12千赫兹", "1太赫兹",
                     "5mm", "2μm", "10kHz", "3.5 mm", "5 kHz", "3 μm", "2 GHz", "10 cm", "5 kg"):
            with self.subTest(unit=unit):
                words = [{"w": ch, "s": i / 10, "e": (i + 1) / 10} for i, ch in enumerate(unit)]
                self.assertEqual(tts._group_atomic_words(words), [words])
        words = [{"w": "5", "s": 0, "e": .1}, {"w": " more", "s": .1, "e": .4}]
        self.assertEqual(tts._group_atomic_words(words), [[words[0]], [words[1]]])

    def test_reject_non_16_bit_pcm_at_wav_and_tightening_boundaries(self):
        for width in (1, 3, 4):
            with self.subTest(width=width):
                with self.assertRaisesRegex(ValueError, "16-bit PCM"):
                    tts.parse_ndjson_stream(ndjson(READY, audio(wav(bytes(80 * width), width=width)), FINAL))
                with self.assertRaisesRegex(ValueError, "16-bit PCM"):
                    tts._tighten_pcm(bytes(80 * width), 16000, 1, width, [], [])

    def test_split_audio_and_alignment_with_streaming_and_standard_riff(self):
        pcm = b"\x01\x02\x03\x04" * 8000
        for streaming in (True, False):
            with self.subTest(streaming=streaming):
                raw = wav(pcm, streaming=streaming, rate=16000, channels=2)
                result = tts.parse_ndjson_stream(ndjson(
                    READY, audio(raw[:17]), audio(raw[17:4001]),
                    {"event": "alignment", "text": "试", "words": WORDS[:1]},
                    audio(raw[4001:]), {"event": "alignment", "text": "音", "words": WORDS[1:]}, FINAL,
                ))
                self.assertEqual(result["pcm"], pcm)
                self.assertEqual((result["sr"], result["ch"], result["sw"]), (16000, 2, 2))
                self.assertEqual(result["duration"], .5)
                self.assertEqual(result["words"], [{"w": "试", "s": .05, "e": .21}, {"w": "音", "s": .32, "e": .49}])

    def test_independently_framed_audio_does_not_scan_pcm_for_riff(self):
        # The embedded RIFF bytes are sample data, only the start of an event can be a new WAV.
        first = b"\x01\x00" * 6000 + b"RIFF\xff\xff\xff\xffWAVE"
        second = b"\x03\x00" * 5994
        result = tts.parse_ndjson_stream(ndjson(
            READY, audio(wav(first, streaming=True)), audio(wav(second, streaming=True)),
            {"event": "alignment", "text": "试音", "words": WORDS}, FINAL,
        ))
        self.assertEqual(result["pcm"], first + second)
        self.assertEqual(result["duration"], .5)

    def test_stream_error_after_audio_cannot_succeed_or_echo_sensitive_text(self):
        error = {"event": "error", "error": {"code": "BAD_TEXT", "message": "input too long: sensitive text"}}
        with self.assertRaisesRegex(RuntimeError, "BAD_TEXT") as caught:
            tts.parse_ndjson_stream(ndjson(READY, audio(wav(self.pcm)), error))
        self.assertNotIn("sensitive text", str(caught.exception))

    def test_interrupted_v3_stream_rejects_partial_audio_even_with_alignment(self):
        with self.assertRaises(EOFError):
            tts.parse_ndjson_stream(self.response.rsplit("\n", 1)[0])

    def test_final_finishes_stream_without_waiting_for_transport_eof(self):
        def stream():
            yield from self.response.encode("utf-8-sig").splitlines(keepends=True)
            self.fail("read past the final event")

        self.assertEqual(tts.parse_ndjson_stream(stream())["pcm"], self.pcm)

    def test_malformed_wav_header_never_becomes_pcm(self):
        for invalid in (b"RIFF", wav(self.pcm)[:-1], wav(self.pcm, streaming=True)[:25]):
            with self.subTest(length=len(invalid)), self.assertRaises(EOFError):
                tts._wav_pcm(invalid)
