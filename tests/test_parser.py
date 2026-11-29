import json

from chaoxing_ng.parser import extract_cards_json, parse_cards, parse_questions, parse_tasks

REAL_WORK_CARD = {
    "begins": 0,
    "otherInfo": "nodeId_1041511324-cpi_427736946",
    "ends": 0,
    "property": {
        "module": "work",
        "worktype": "workA",
        "title": "练习1",
        "workid": "5046cd0550394be09cd7d6fa60683c35",
        "_jobid": "work-5046cd0550394be09cd7d6fa60683c35",
    },
    "mid": "180350769341757573903942",
    "enc": "7fb117291cf60a00adc176a214b21597",
    "type": "workid",
    "aid": "2073846339",
}


def test_work_card_without_job_is_kept():
    tasks = parse_tasks([dict(REAL_WORK_CARD)])
    assert len(tasks) == 1
    assert tasks[0].type == "workid"
    assert tasks[0].jobid == "work-5046cd0550394be09cd7d6fa60683c35"


def test_top_level_jobid_takes_priority():
    card = dict(REAL_WORK_CARD)
    card["jobid"] = "work-top-level"
    task = parse_tasks([card])[0]
    assert task.jobid == "work-top-level"


def test_passed_card_is_kept_for_authoritative_verification():
    card = dict(REAL_WORK_CARD)
    card["isPassed"] = True
    tasks = parse_tasks([card])
    assert len(tasks) == 1
    assert tasks[0].passed_hint is True


def test_no_job_video_card_is_parsed():
    card = {
        "type": "video",
        "mid": "m1",
        "objectId": "obj1",
        "otherInfo": "nodeId_1-rt_d",
        "property": {"name": "视频", "_jobid": "1732695929035563", "objectid": "obj1"},
    }
    task = parse_tasks([card])[0]
    assert task.type == "video"
    assert task.jobid == "1732695929035563"
    assert task.objectid == "obj1"


def test_no_job_document_card_is_parsed():
    card = {
        "type": "document",
        "jtoken": "jt1",
        "enc": "enc1",
        "otherInfo": "nodeId_1",
        "property": {"title": "文档", "_jobid": "1733546119171421", "objectid": "obj2"},
    }
    task = parse_tasks([card])[0]
    assert task.type == "document"
    assert task.jobid == "1733546119171421"
    assert task.jtoken == "jt1"


def test_unsupported_card_is_not_silently_dropped():
    tasks = parse_tasks([{"type": "mystery", "job": {"id": "x"}, "property": {"title": "怪卡片"}}])
    assert len(tasks) == 1
    assert tasks[0].type == "unsupported"
    assert "未知任务类型" in tasks[0].raw["reason"]


def test_parse_cards_reads_defaults_and_attachments():
    data = {
        "defaults": {"ktoken": "kt", "cpi": "42", "knowledgeid": "999"},
        "attachments": [dict(REAL_WORK_CARD)],
    }
    html = f"<html><script>mArg={json.dumps(data)};</script></html>"
    tasks, info = parse_cards(html)
    assert len(tasks) == 1
    assert info.ktoken == "kt"
    assert info.knowledgeid == "999"


def test_extract_cards_json_skips_empty_marg_and_try_block():
    data = {"defaults": {"ktoken": "kt"}, "attachments": []}
    html = f'mArg = "";\ntry {{\n  var x = 1;\n}}\nmArg={json.dumps(data)};\n'
    assert extract_cards_json(html) == data


def test_parse_questions_and_type_mapping():
    html = """
    <form>
      <input name="formToken" value="abc">
      <input name="workAnswerId" value="wa1">
      <input name="answer1" value="should-be-ignored">
      <div class="singleQuesId" data="q1">
        <div class="TiMu" data="0"></div>
        <div class="Zy_TItle">单选题</div>
        <ul>
          <li aria-label="A.苹果">A.苹果</li>
          <li aria-label="B.香蕉">B.香蕉</li>
        </ul>
      </div>
      <div class="singleQuesId" data="q2">
        <div class="TiMu" data="6"></div>
        <div class="Zy_TItle">材料题</div>
      </div>
    </form>
    """
    paper = parse_questions(html)
    assert paper.form == {"formToken": "abc", "workAnswerId": "wa1"}
    assert paper.answer_wqbid == "q1,q2,"
    assert paper.questions[0].type == "single"
    assert paper.questions[0].options == "A.苹果\nB.香蕉"
    assert paper.questions[1].type == "shortanswer"


def test_parse_questions_refuses_unfinished_test():
    try:
        parse_questions("<form>教师未创建完成该测验</form>")
    except PermissionError:
        pass
    else:
        raise AssertionError("expected PermissionError")


def test_font_decoder_loads_glyph_outlines_eagerly(monkeypatch):
    import chaoxing_ng.font as font_module

    captured = {}

    class FakeGlyph:
        numberOfContours = 1
        endPtsOfContours = [0]
        coordinates = [(0, 0)]
        flags = [1]

    class FakeGlyf:
        glyphOrder = ["uni4E00"]
        glyphs = {"uni4E00": FakeGlyph()}

    class FakeTTFont:
        def __init__(self, data, lazy=None):
            captured["lazy"] = lazy

        def __getitem__(self, key):
            return FakeGlyf()

    monkeypatch.setattr(font_module, "TTFont", FakeTTFont)
    html = (
        "<style id='cxSecretStyle'>"
        "@font-face{src:url('data:application/font-ttf;charset=utf-8;base64,AAAA')}"
        "</style>"
    )
    decoder = font_module.FontDecoder(html)
    assert captured["lazy"] is False
    assert decoder._glyph_hashes


def test_font_translates_leaked_bopomofo_guang():
    from chaoxing_ng.font import KX_RADICALS_TAB

    assert "ㄬ泛性".translate(KX_RADICALS_TAB) == "广泛性"
