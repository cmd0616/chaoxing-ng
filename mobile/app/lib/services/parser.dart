import 'dart:convert';

import 'package:html/dom.dart';
import 'package:html/parser.dart' as html_parser;

import '../models/models.dart';
import 'font_decoder.dart';

const Map<String, String> questionTypes = {
  '0': 'single',
  '1': 'multiple',
  '2': 'completion',
  '3': 'judgement',
  '4': 'shortanswer',
  '6': 'shortanswer',
};

Map<String, String> parseCookieString(String cookie) {
  final result = <String, String>{};
  for (final part in cookie.replaceAll('\n', ';').split(';')) {
    final index = part.indexOf('=');
    if (index < 0) continue;
    final key = part.substring(0, index).trim();
    var value = part.substring(index + 1).trim();
    if (value.startsWith('"') && value.endsWith('"')) {
      value = value.substring(1, value.length - 1);
    }
    if (key.isNotEmpty) result[key] = value;
  }
  return result;
}

String _attr(Element? node, String name) {
  if (node == null) return '';
  final value = node.attributes[name];
  return value ?? '';
}

String _text(Element? node) {
  if (node == null) return '';
  return node.text.replaceAll(RegExp(r'\s+'), '');
}

String _inputValue(Element? node, String name) {
  return _attr(node?.querySelector('input.$name'), 'value');
}

List<Course> parseCourses(String html) {
  final document = html_parser.parse(html);
  final courses = <Course>[];
  for (final node in document.querySelectorAll('div.course')) {
    if (node.querySelector('a.not-open-tip') != null ||
        node.querySelector('div.not-open-tip') != null) {
      continue;
    }
    final courseId = _inputValue(node, 'courseId');
    final classId = _inputValue(node, 'clazzId');
    if (courseId.isEmpty || classId.isEmpty) continue;
    final href = _attr(node.querySelector('a'), 'href');
    final cpiMatch = RegExp(r'cpi=([^&]+)').firstMatch(href);
    final titleNode = node.querySelector('span.course-name');
    courses.add(Course(
      courseId: courseId,
      classId: classId,
      cpi: cpiMatch?.group(1) ?? '',
      title: _attr(titleNode, 'title').isNotEmpty
          ? _attr(titleNode, 'title')
          : _text(titleNode),
      teacher: _attr(node.querySelector('p.color3'), 'title'),
      description: _attr(node.querySelector('p.margint10'), 'title'),
    ));
  }
  return courses;
}

List<String> parseCourseFolders(String html) {
  final document = html_parser.parse(html);
  return document
      .querySelectorAll('ul.file-list > li')
      .map((node) => _attr(node, 'fileid'))
      .where((id) => id.isNotEmpty)
      .toList();
}

List<Chapter> parseChapters(String html) {
  final document = html_parser.parse(html);
  final chapters = <Chapter>[];
  for (final unit in document.querySelectorAll('div.chapter_unit')) {
    for (final item in unit.querySelectorAll('li')) {
      final node = item.querySelector('div');
      if (node == null) continue;
      final match = RegExp(r'^cur(\d+)$').firstMatch(_attr(node, 'id'));
      if (match == null) continue;
      final titleNode = node.querySelector('a.clicktitle');
      if (titleNode == null) continue;
      final tips = _text(node.querySelector('span.bntHoverTips'));
      var jobCount = 1;
      final countValue = _attr(node.querySelector('input.knowledgeJobCount'), 'value');
      if (RegExp(r'^\d+$').hasMatch(countValue)) jobCount = int.parse(countValue);
      chapters.add(Chapter(
        id: match.group(1)!,
        title: _text(titleNode),
        jobCount: jobCount,
        hasFinishedHint: tips.contains('已完成'),
        needUnlock: tips.contains('解锁'),
      ));
    }
  }
  return chapters;
}

Map<String, dynamic>? extractCardsJson(String html) {
  final match = RegExp(r'mArg\s*=\s*\{').firstMatch(html);
  if (match == null) return null;
  var brace = match.end - 1;
  var depth = 0;
  var inString = false;
  var escaped = false;
  for (var i = brace; i < html.length; i++) {
    final char = html[i];
    if (inString) {
      if (escaped) {
        escaped = false;
      } else if (char == '\\') {
        escaped = true;
      } else if (char == '"') {
        inString = false;
      }
      continue;
    }
    if (char == '"') {
      inString = true;
    } else if (char == '{') {
      depth++;
    } else if (char == '}') {
      depth--;
      if (depth == 0) {
        try {
          return json.decode(html.substring(brace, i + 1)) as Map<String, dynamic>;
        } catch (_) {
          return null;
        }
      }
    }
  }
  return null;
}

({List<Task> tasks, JobInfo info}) parseCards(String html) {
  if (html.contains('章节未开放')) return (tasks: <Task>[], info: const JobInfo(notOpen: true));
  final data = extractCardsJson(html);
  if (data == null) return (tasks: <Task>[], info: const JobInfo());
  final defaults = (data['defaults'] as Map?) ?? {};
  final info = JobInfo(
    ktoken: (defaults['ktoken'] ?? '').toString(),
    mtEnc: (defaults['mtEnc'] ?? '').toString(),
    defenc: (defaults['defenc'] ?? '').toString(),
    cpi: (defaults['cpi'] ?? '').toString(),
    qnenc: (defaults['qnenc'] ?? '').toString(),
    knowledgeId: (defaults['knowledgeid'] ?? '').toString(),
    userId: (defaults['userid'] ?? '').toString(),
    clazzId: (defaults['clazzId'] ?? '').toString(),
  );
  final attachments = (data['attachments'] as List?) ?? [];
  return (tasks: parseTasks(attachments), info: info);
}

String _jobid(Map card, Map prop) =>
    (card['jobid'] ?? prop['_jobid'] ?? prop['workid'] ?? '').toString();

bool _isLive(String cardType, Map prop) {
  final propType = (prop['type'] ?? '').toString().toLowerCase();
  final resourceType = (prop['resourceType'] ?? '').toString().toLowerCase();
  return cardType.contains('live') ||
      propType.contains('live') ||
      resourceType.contains('live') ||
      prop.containsKey('liveId') ||
      prop.containsKey('streamName') ||
      prop.containsKey('vdoid');
}

Task _unsupported(Map card, String title, String reason) => Task(
      type: 'unsupported',
      jobid: (card['jobid'] ?? '').toString(),
      title: title.isNotEmpty ? title : reason,
      otherInfo: (card['otherInfo'] ?? '').toString(),
      raw: {'reason': reason, 'card': card},
    );

List<Task> parseTasks(List<dynamic> cards) {
  final tasks = <Task>[];
  for (final item in cards) {
    if (item is! Map) continue;
    final card = Map<String, dynamic>.from(item);
    final passed = card['isPassed'] == true;
    final prop = (card['property'] as Map?) ?? {};
    final title = (prop['title'] ?? prop['name'] ?? '').toString();
    final jobid = _jobid(card, prop);
    final otherInfo = (card['otherInfo'] ?? '').toString().split('&').first;
    final cardType = (card['type'] ?? '').toString().toLowerCase();

    Task task;
    if (card['job'] == null) {
      if (cardType == 'workid') {
        task = _workTask(card, prop, title, jobid, otherInfo);
      } else if (cardType == 'read') {
        task = _readTask(card, title, jobid, otherInfo);
      } else if (cardType == 'video') {
        task = _videoTask(card, prop, title, jobid, otherInfo);
      } else if (cardType == 'document') {
        task = _documentTask(card, prop, title, jobid, otherInfo);
      } else if (_isLive(cardType, prop)) {
        task = _liveTask(card, prop, title, jobid, otherInfo);
      } else {
        task = _unsupported(card, title, '无 job 字段的未知卡片: ${cardType.isEmpty ? "空类型" : cardType}');
      }
    } else {
      if (_isLive(cardType, prop)) {
        task = _liveTask(card, prop, title, jobid, otherInfo);
      } else if (cardType == 'video') {
        task = _videoTask(card, prop, title, jobid, otherInfo);
      } else if (cardType == 'document') {
        task = _documentTask(card, prop, title, jobid, otherInfo);
      } else if (cardType == 'read') {
        task = _readTask(card, title, jobid, otherInfo);
      } else if (cardType == 'workid') {
        task = _workTask(card, prop, title, jobid, otherInfo);
      } else {
        task = _unsupported(card, title, '未知任务类型: ${cardType.isEmpty ? "空类型" : cardType}');
      }
    }
    task.passedHint = passed;
    tasks.add(task);
  }
  return tasks;
}

Task _workTask(Map card, Map prop, String title, String jobid, String otherInfo) {
  if (jobid.isEmpty) return _unsupported(card, title, 'workid 卡片缺少 jobid');
  return Task(
    type: 'workid',
    jobid: jobid,
    title: title,
    otherInfo: otherInfo,
    mid: (card['mid'] ?? '').toString(),
    enc: (card['enc'] ?? '').toString(),
    aid: (card['aid'] ?? '').toString(),
    raw: Map<String, dynamic>.from(card),
  );
}

Task _readTask(Map card, String title, String jobid, String otherInfo) => Task(
      type: 'read',
      jobid: jobid,
      title: title,
      otherInfo: otherInfo,
      jtoken: (card['jtoken'] ?? '').toString(),
      mid: (card['mid'] ?? '').toString(),
      enc: (card['enc'] ?? '').toString(),
      aid: (card['aid'] ?? '').toString(),
      raw: Map<String, dynamic>.from(card),
    );

Task _videoTask(Map card, Map prop, String title, String jobid, String otherInfo) {
  if (jobid.isEmpty || card['mid'] == null) {
    return _unsupported(card, title, '视频卡片缺少 mid/jobid');
  }
  return Task(
    type: 'video',
    jobid: jobid,
    title: title,
    otherInfo: otherInfo,
    mid: (card['mid'] ?? '').toString(),
    objectId: (card['objectId'] ?? prop['objectid'] ?? '').toString(),
    playTime: int.tryParse((card['playTime'] ?? 0).toString()) ?? 0,
    rt: (prop['rt'] ?? '').toString(),
    attDuration: (card['attDuration'] ?? '').toString(),
    attDurationEnc: (card['attDurationEnc'] ?? '').toString(),
    videoFaceCaptureEnc: (card['videoFaceCaptureEnc'] ?? '').toString(),
    raw: Map<String, dynamic>.from(card),
  );
}

Task _documentTask(Map card, Map prop, String title, String jobid, String otherInfo) {
  if (jobid.isEmpty || card['jtoken'] == null) {
    return _unsupported(card, title, '文档卡片缺少 jobid/jtoken');
  }
  return Task(
    type: 'document',
    jobid: jobid,
    title: title,
    otherInfo: otherInfo,
    jtoken: (card['jtoken'] ?? '').toString(),
    mid: (card['mid'] ?? '').toString(),
    enc: (card['enc'] ?? '').toString(),
    aid: (card['aid'] ?? '').toString(),
    objectId: (prop['objectid'] ?? '').toString(),
    raw: Map<String, dynamic>.from(card),
  );
}

Task _liveTask(Map card, Map prop, String title, String jobid, String otherInfo) => Task(
      type: 'live',
      jobid: jobid.isNotEmpty ? jobid : (prop['_jobid'] ?? '').toString(),
      title: title,
      otherInfo: otherInfo,
      liveId: (prop['liveId'] ?? '').toString(),
      streamName: (prop['streamName'] ?? '').toString(),
      vdoid: (prop['vdoid'] ?? '').toString(),
      raw: Map<String, dynamic>.from(card),
    );

String _nodeText(Element? node, FontDecoder decoder) {
  if (node == null) return '';
  final buffer = StringBuffer();
  void walk(Node n) {
    if (n is Text) {
      buffer.write(n.text);
    } else if (n is Element) {
      if (n.localName == 'img') {
        buffer.write('<img src="${_attr(n, 'src')}">');
      } else {
        for (final child in n.nodes) {
          walk(child);
        }
      }
    }
  }

  for (final child in node.nodes) {
    walk(child);
  }
  final text = buffer.toString().replaceAll(RegExp(r'[\r\t\n]'), '');
  return decoder.decode(text).trim();
}

String normalizeAnswer(String value) {
  var text = value.trim();
  if (text.endsWith('选择')) text = text.substring(0, text.length - 2).trimRight();
  return text;
}

WorkPaper parseQuestions(String html) {
  if (html.contains('教师未创建完成该测验')) {
    throw Exception('教师未创建完成该测验');
  }
  final document = html_parser.parse(html);
  final form = document.querySelector('form');
  if (form == null) throw Exception('题目页面没有表单');

  final decoder = FontDecoder(html);
  final formFields = <String, String>{};
  for (final input in form.querySelectorAll('input')) {
    final name = _attr(input, 'name');
    if (name.isEmpty || name.contains('answer')) continue;
    formFields[name] = _attr(input, 'value');
  }

  final questions = <Question>[];
  for (final node in form.querySelectorAll('div.singleQuesId')) {
    final questionId = _attr(node, 'data');
    final typeNode = node.querySelector('div.TiMu');
    final typeCode = _attr(typeNode, 'data');
    final title = _nodeText(node.querySelector('div.Zy_TItle'), decoder);
    final optionList = node.querySelector('ul');
    final options = <String>[];
    if (optionList != null) {
      for (final option in optionList.querySelectorAll('li')) {
        final value = normalizeAnswer(_nodeText(option, decoder));
        if (value.isNotEmpty) options.add(value);
      }
    }
    options.sort();
    if (questionId.isEmpty) continue;
    questions.add(Question(
      id: questionId,
      title: title,
      options: options.join('\n'),
      type: questionTypes[typeCode] ?? 'unknown',
      typeCode: typeCode,
    ));
  }
  if (questions.isEmpty) throw Exception('题目页面没有解析到题目');
  return WorkPaper(
    form: formFields,
    questions: questions,
    answerWqbid: '${questions.map((q) => q.id).join(',')},',
  );
}
