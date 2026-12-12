import 'dart:async';
import 'dart:convert';
import 'dart:math';

import 'package:http/http.dart' as http;
import 'package:html/parser.dart' as html_parser;

import '../models/models.dart';
import 'crypto.dart';
import 'parser.dart';

const String _loginUrl = 'https://passport2.chaoxing.com/fanyalogin';
const String _courseListUrl = 'https://mooc2-ans.chaoxing.com/mooc2-ans/visit/courselistdata';
const String _interactionUrl = 'https://mooc2-ans.chaoxing.com/mooc2-ans/visit/interaction';
const String _chaptersUrl = 'https://mooc2-ans.chaoxing.com/mooc2-ans/mycourse/studentcourse';
const String _cardsUrl = 'https://mooc1.chaoxing.com/mooc-ans/knowledge/cards';
const String _workUrl = 'https://mooc1.chaoxing.com/mooc-ans/api/work';
const String _submitUrl = 'https://mooc1.chaoxing.com/mooc-ans/work/addStudentWorkNew';
const String _documentUrl = 'https://mooc1.chaoxing.com/ananas/job/document';
const String _readUrl = 'https://mooc1.chaoxing.com/ananas/job/readv2';
const String _statusUrl = 'https://mooc1.chaoxing.com/ananas/status';
const String _videoLogUrl = 'https://mooc1.chaoxing.com/mooc-ans/multimedia/log/a';
const String _studyAjaxUrl = 'https://mooc1.chaoxing.com/mooc-ans/mycourse/studentstudyAjax';
const String _liveStatusUrl = 'https://mooc1.chaoxing.com/ananas/live/liveinfo';
const String _liveTimeUrl = 'https://zhibo.chaoxing.com/saveTimePc';
const String _monitorUrl = 'https://detect.chaoxing.com/api/monitor';
const String _captchaImageUrl = 'https://mooc1.chaoxing.com/processVerifyPng.ac';
const String _captchaSubmitUrl = 'https://mooc1.chaoxing.com/html/processVerify.ac';

final RegExp _setlogPattern =
    RegExp(r'<script[^>]+src="(https://fystat-ans\.chaoxing\.com/log/setlog[^"]+)"');

const Map<String, String> _videoHeaders = {
  'Referer': 'https://mooc1.chaoxing.com/ananas/modules/video/index.html?v=2022-0415-1515',
};

const Map<String, String> _liveHeaders = {
  'Referer': 'https://mooc1.chaoxing.com/ananas/modules/live/index.html?v=2022-1214-1139',
};

const Map<String, String> _defaultHeaders = {
  'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/129.0.0.0 Safari/537.36',
  'Accept-Language': 'zh-CN,zh;q=0.9,en;q=0.8',
};

const Map<String, String> _submitHeaders = {
  'X-Requested-With': 'XMLHttpRequest',
  'Origin': 'https://mooc1.chaoxing.com',
  'Content-Type': 'application/x-www-form-urlencoded; charset=UTF-8',
  'Accept': 'application/json, text/javascript, */*; q=0.01',
};

class ChaoxingException implements Exception {
  final String message;
  const ChaoxingException(this.message);

  @override
  String toString() => message;
}

/// Port of the essential parts of chaoxing-ng/src/chaoxing_ng/client.py.
class ChaoxingClient {
  final AppConfig config;
  final http.Client _http;
  final Map<String, String> _cookies = {};
  final Map<String, Map<String, String>> _workIds = {};
  bool _closed = false;

  ChaoxingClient(this.config, {http.Client? httpClient})
      : _http = httpClient ?? http.Client() {
    if (config.cookie.trim().isNotEmpty) {
      _cookies.addAll(parseCookieString(config.cookie));
    }
  }

  String get uid =>
      _cookies['_uid'] ?? _cookies['UID'] ?? _cookies['uid'] ?? '';
  String get fid => _cookies['fid'] ?? '';
  Map<String, String> get cookies => Map.unmodifiable(_cookies);

  void close() {
    if (!_closed) {
      _http.close();
      _closed = true;
    }
  }

  void setCookies(Map<String, String> values) {
    _cookies.addAll(values);
  }

  String cookieHeader() =>
      _cookies.entries.map((e) => '${e.key}=${e.value}').join('; ');

  Future<http.Response> _get(String url,
      {Map<String, dynamic>? params, Map<String, String>? headers}) async {
    final uri = Uri.parse(url).replace(queryParameters: params?.map((k, v) => MapEntry(k, v.toString())));
    return _request(() => _http.get(uri, headers: _headers(headers)), url);
  }

  Future<http.Response> _post(String url,
      {Map<String, dynamic>? params,
      Map<String, String>? headers,
      Map<String, String>? body}) async {
    var uri = Uri.parse(url);
    if (params != null) {
      uri = uri.replace(queryParameters: params.map((k, v) => MapEntry(k, v.toString())));
    }
    return _request(
      () => _http.post(uri, headers: _headers(headers), body: body),
      url,
    );
  }

  Map<String, String> _headers(Map<String, String>? extra) {
    final result = <String, String>{..._defaultHeaders};
    if (_cookies.isNotEmpty) result['Cookie'] = cookieHeader();
    if (extra != null) result.addAll(extra);
    return result;
  }

  Future<http.Response> _request(Future<http.Response> Function() call, String url) async {
    try {
      return await call();
    } on TimeoutException catch (_) {
      throw ChaoxingException('请求超时: $url');
    } catch (e) {
      throw ChaoxingException('网络请求失败 $url: $e');
    }
  }

  /// Login with username/password using AES encryption.
  Future<bool> loginWithPassword(String username, String password) async {
    final session = http.Client();
    try {
      final response = await session.post(
        Uri.parse(_loginUrl),
        body: {
          'fid': '-1',
          'uname': AesCipher.encrypt(username),
          'password': AesCipher.encrypt(password),
          'refer': 'https%3A%2F%2Fi.chaoxing.com',
          't': 'true',
          'forbidotherlogin': '0',
          'validate': '',
          'doubleFactorLogin': '0',
          'independentId': '0',
        },
        headers: _defaultHeaders,
      );
      final payload = json.decode(response.body) as Map<String, dynamic>;
      final setCookie = response.headers['set-cookie'];
      if (setCookie != null) {
        for (final part in setCookie.split(',')) {
          final cookiePart = part.split(';').first;
          final index = cookiePart.indexOf('=');
          if (index < 0) continue;
          final key = cookiePart.substring(0, index).trim();
          if (key.toLowerCase() == 'expires' || key.toLowerCase() == 'path') continue;
          _cookies[key] = cookiePart.substring(index + 1).trim();
        }
      }
      if (payload['status'] != true && payload['status'] != 1) {
        throw ChaoxingException('登录失败: ${payload['msg2'] ?? payload['msg'] ?? '未知原因'}');
      }
      return true;
    } catch (e) {
      throw ChaoxingException('登录请求失败: $e');
    } finally {
      session.close();
    }
  }

  Future<bool> ensureLogin() async {
    if (config.cookie.trim().isNotEmpty && await validateSession()) return true;
    if (config.username.trim().isNotEmpty && config.password.trim().isNotEmpty) {
      return loginWithPassword(config.username.trim(), config.password.trim());
    }
    throw const ChaoxingException('cookie 无效且没有可用的账号密码');
  }

  Future<bool> validateSession() async {
    if (uid.isEmpty) return false;
    try {
      final response = await _post(
        _courseListUrl,
        params: {'courseType': '1', 'courseFolderId': '0', 'query': '', 'superstarClass': '0'},
        headers: {'Referer': _interactionUrl},
      );
      if (response.statusCode != 200) return false;
      final finalUrl = response.request?.url.toString().toLowerCase() ?? '';
      if (finalUrl.contains('passport2') || finalUrl.contains('login')) return false;
      return !response.body.contains('passport2.chaoxing.com');
    } on ChaoxingException {
      return false;
    }
  }

  Future<List<Course>> listCourses() async {
    final response = await _post(
      _courseListUrl,
      params: {'courseType': '1', 'courseFolderId': '0', 'query': '', 'superstarClass': '0'},
      headers: {'Referer': '$_interactionUrl?moocDomain=https://mooc1-1.chaoxing.com/mooc-ans'},
    );
    final courses = parseCourses(response.body);
    final folderResponse = await _get(_interactionUrl);
    for (final folderId in parseCourseFolders(folderResponse.body)) {
      final more = await _post(
        _courseListUrl,
        params: {'courseType': '1', 'courseFolderId': folderId, 'query': '', 'superstarClass': '0'},
      );
      courses.addAll(parseCourses(more.body));
    }
    final unique = <String, Course>{};
    for (final course in courses) {
      unique.putIfAbsent('${course.courseId}:${course.classId}', () => course);
    }
    return unique.values.toList();
  }

  Future<List<Chapter>> getChapters(Course course) async {
    final response = await _get(
      _chaptersUrl,
      params: {
        'courseid': course.courseId,
        'clazzid': course.classId,
        'cpi': course.cpi,
        'ut': 's',
      },
    );
    return parseChapters(response.body);
  }

  Future<({List<Task> tasks, JobInfo info})> getTasks(Course course, Chapter chapter) async {
    final tasks = <Task>[];
    var jobInfo = const JobInfo();
    final seen = <String>{};
    final baseParams = <String, dynamic>{
      'clazzid': course.classId,
      'courseid': course.courseId,
      'knowledgeid': chapter.id,
      'ut': 's',
      'cpi': course.cpi,
      'v': '2025-0424-1038-3',
      'mooc2': 1,
    };
    for (final num in '0123456'.split('')) {
      final response = await _get(_cardsUrl, params: {...baseParams, 'num': num});
      if (response.statusCode != 200) continue;
      final parsed = parseCards(response.body);
      if (parsed.info.notOpen) return (tasks: <Task>[], info: const JobInfo(notOpen: true));
      jobInfo = jobInfo.merge(parsed.info);
      for (final task in parsed.tasks) {
        if (seen.contains(task.dedupKey)) continue;
        seen.add(task.dedupKey);
        tasks.add(task);
      }
    }
    return (tasks: tasks, info: jobInfo);
  }

  Future<void> visitChapter(Course course, Chapter chapter, {bool forCount = false}) async {
    final params = <String, dynamic>{
      'courseId': course.courseId,
      'clazzid': course.classId,
      'chapterId': chapter.id,
      'cpi': course.cpi,
      'mooc2': 1,
    };
    if (forCount) {
      params['verificationcode'] = '';
      params['microTopicId'] = 0;
      params['editorPreview'] = 0;
    }
    await _get(_studyAjaxUrl, params: params);
  }

  /// Visit a chapter and return the raw HTML so the setlog URL can be extracted.
  Future<String> visitChapterHtml(Course course, Chapter chapter) async {
    final response = await _get(
      _studyAjaxUrl,
      params: {
        'courseId': course.courseId,
        'clazzid': course.classId,
        'chapterId': chapter.id,
        'cpi': course.cpi,
        'mooc2': 1,
        'verificationcode': '',
        'microTopicId': 0,
        'editorPreview': 0,
      },
    );
    if (response.statusCode != 200) {
      throw ChaoxingException('访问章节失败: HTTP ${response.statusCode}');
    }
    return response.body;
  }

  static String extractSetlogUrl(String html) =>
      _setlogPattern.firstMatch(html)?.group(1) ?? '';

  Future<bool> sendSetlog(String url) async {
    if (url.isEmpty) return false;
    final response = await _get(url);
    return response.statusCode == 200;
  }

  /// Heartbeat that keeps the learning session alive; failures are non-critical.
  Future<void> sendMonitorHeartbeat(Course course, Chapter chapter) async {
    final now = DateTime.now().millisecondsSinceEpoch;
    final referer = 'https://mooc1.chaoxing.com/mycourse/studentstudy?chapterId=${chapter.id}'
        '&courseId=${course.courseId}&clazzid=${course.classId}&cpi=${course.cpi}&mooc2=1';
    try {
      await _get(
        _monitorUrl,
        params: {
          'version': now,
          'refer': 'http://i.mooc.chaoxing.com',
          'from': '',
          'fid': fid,
          'jsoncallback': 'jsonp${1000000000000000000 + (now % 900000000000000000)}',
          't': now,
        },
        headers: {'Referer': referer},
      );
    } on ChaoxingException {
      // Non-critical, matching the desktop behaviour.
    }
  }

  /// Fetch the verification captcha image bytes.
  Future<List<int>> fetchCaptchaImage() async {
    final response = await _get(
      _captchaImageUrl,
      params: {'t': Random().nextInt(0x7fffffff)},
      headers: {'Accept': 'image/avif,image/webp,image/*,*/*;q=0.8'},
    );
    if (response.statusCode != 200 ||
        !(response.headers['content-type'] ?? '').contains('image')) {
      throw const ChaoxingException('验证码图片获取失败');
    }
    return response.bodyBytes;
  }

  /// Submit a captcha answer; a redirect means the captcha was accepted.
  Future<bool> submitCaptcha(String code) async {
    if (code.trim().isEmpty) return false;
    final response = await _get(
      _captchaSubmitUrl,
      params: {'ucode': code.trim(), 'app': 0},
    );
    return response.statusCode == 302 || response.statusCode == 303;
  }

  Future<void> completeDocument(Course course, Task task) async {
    final knowledgeId = _knowledgeId(task.otherInfo);
    final nodeId = (task.raw['property']?['id'] ?? '').toString();
    final response = await _get(
      _documentUrl,
      params: {
        'jobid': task.jobid,
        'knowledgeid': knowledgeId.isNotEmpty ? knowledgeId : nodeId,
        'courseid': course.courseId,
        'clazzid': course.classId,
        'jtoken': task.jtoken,
        '_dc': DateTime.now().millisecondsSinceEpoch,
      },
    );
    if (response.statusCode != 200) {
      throw ChaoxingException('文档任务点失败: HTTP ${response.statusCode}');
    }
  }

  Future<void> completeRead(Course course, Task task, JobInfo info) async {
    final knowledgeId = info.knowledgeId.isNotEmpty ? info.knowledgeId : _knowledgeId(task.otherInfo);
    final response = await _get(
      _readUrl,
      params: {
        'jobid': task.jobid,
        'knowledgeid': knowledgeId,
        'jtoken': task.jtoken,
        'courseid': course.courseId,
        'clazzid': course.classId,
      },
    );
    if (response.statusCode != 200) {
      throw ChaoxingException('阅读任务点失败: HTTP ${response.statusCode}');
    }
    try {
      final payload = json.decode(response.body) as Map<String, dynamic>;
      if (payload.containsKey('status') && payload['status'] != true) {
        throw ChaoxingException('阅读任务点失败: ${payload['msg'] ?? '未知原因'}');
      }
    } on FormatException {
      // Non-JSON response is accepted, matching Python behaviour.
    }
  }

  String _knowledgeId(String otherInfo) {
    final match = RegExp(r'nodeId_(.*?)(?:-|$)').firstMatch(otherInfo);
    return match?.group(1) ?? '';
  }

  String _resolveRt(Task task) {
    if (task.rt.isNotEmpty) return task.rt;
    final match = RegExp(r'-rt_([1d])').firstMatch(task.otherInfo);
    if (match == null) return '';
    return match.group(1) == 'd' ? '0.9' : '1';
  }

  Future<Map<String, dynamic>> _videoStatus(Task task) async {
    final response = await _get(
      '$_statusUrl/${task.objectId}',
      params: {'k': fid, 'flag': 'normal'},
    );
    final payload = json.decode(response.body) as Map<String, dynamic>;
    if (payload['status'] != 'success') {
      throw ChaoxingException('视频状态接口异常: $payload');
    }
    return payload;
  }

  Future<bool> _videoProgress(
    Course course,
    Task task,
    String dtoken,
    int duration,
    int playingTime, {
    required int isdrag,
    String? rt,
    String dtype = 'Video',
  }) async {
    final enc = AesCipher.md5(
      '[$course.classId][$uid][${task.jobid}][${task.objectId}]'
      '[${playingTime * 1000}][d_yHJ!\$pdA~5][${duration * 1000}][0_$duration]',
    );
    final candidates = (rt ?? _resolveRt(task)).isNotEmpty ? [rt ?? _resolveRt(task)] : ['0.9', '1'];
    http.Response? response;
    for (final candidate in candidates) {
      final params = <String, dynamic>{
        'clazzId': course.classId,
        'playingTime': playingTime,
        'duration': duration,
        'clipTime': '0_$duration',
        'objectId': task.objectId,
        'otherInfo': task.otherInfo,
        'courseId': course.courseId,
        'jobid': task.jobid,
        'userid': uid,
        'isdrag': isdrag,
        'view': 'pc',
        'enc': enc,
        'dtype': dtype,
        'rt': candidate,
        '_t': DateTime.now().millisecondsSinceEpoch,
      };
      if (task.attDuration.isNotEmpty) params['attDuration'] = task.attDuration;
      if (task.attDurationEnc.isNotEmpty) params['attDurationEnc'] = task.attDurationEnc;
      if (task.videoFaceCaptureEnc.isNotEmpty) {
        params['videoFaceCaptureEnc'] = task.videoFaceCaptureEnc;
      }
      response = await _get('$_videoLogUrl/${course.cpi}/$dtoken',
          params: params, headers: _videoHeaders);
      if (response.statusCode != 403) break;
    }
    if (response == null || response.statusCode != 200) return false;
    try {
      return (json.decode(response.body) as Map<String, dynamic>)['isPassed'] == true;
    } on FormatException {
      return false;
    }
  }

  Future<bool> completeVideo(
    Course course,
    Task task,
    double speed, {
    void Function(String)? onProgress,
    bool Function()? cancelled,
  }) async {
    if (task.objectId.isEmpty || task.jobid.isEmpty) {
      throw const ChaoxingException('视频任务缺少 objectid/jobid');
    }
    final status = await _videoStatus(task);
    var dtoken = (status['dtoken'] ?? '').toString();
    final duration = int.tryParse((status['duration'] ?? 0).toString()) ?? 0;
    if (dtoken.isEmpty || duration <= 0) throw const ChaoxingException('视频状态无效');
    var playTime = min(task.playTime ~/ 1000, duration);

    var passed = await _videoProgress(course, task, dtoken, duration, duration,
        isdrag: 4, dtype: 'Video');
    if (passed) return true;

    final random = Random();
    final maxIterations = min(7200, ((duration - playTime) / max(speed, 0.1)).ceil() + 240);
    var lastLogTime = 0;
    var waitTime = 30 + random.nextInt(60);
    for (var i = 0; i < maxIterations; i++) {
      if (cancelled?.call() ?? false) throw const ChaoxingException('任务已取消');
      if (playTime - lastLogTime >= waitTime || playTime >= duration) {
        final result = await _videoProgress(course, task, dtoken, duration, playTime,
            isdrag: 3, dtype: 'Video');
        passed = result;
        if (playTime >= duration) passed = true;
        if (passed) return true;
        waitTime = 30 + random.nextInt(60);
        lastLogTime = playTime;
        onProgress?.call('视频 ${playTime ~/ 60}/${duration ~/ 60} 分钟');
      }
      playTime = min(duration, playTime + 1);
      await Future<void>.delayed(const Duration(seconds: 1));
    }
    return false;
  }

  /// Complete a live task by reporting study minutes to the live endpoint.
  Future<bool> completeLive(
    Course course,
    Task task,
    JobInfo info,
    double speed, {
    bool Function()? cancelled,
    void Function(String)? onProgress,
  }) async {
    final rawJobid = task.jobid.replaceFirst('work-', '');
    var duration = 0;
    try {
      final response = await _get(
        _liveStatusUrl,
        params: {
          'liveid': task.liveId,
          'userid': info.userId.isNotEmpty ? info.userId : uid,
          'clazzid': info.clazzId.isNotEmpty ? info.clazzId : course.classId,
          'knowledgeid': info.knowledgeId,
          'courseid': course.courseId,
          'jobid': rawJobid,
          'ut': 's',
        },
        headers: _liveHeaders,
      );
      final payload = json.decode(response.body) as Map<String, dynamic>;
      final temp = payload['temp'];
      if (temp is Map) {
        final data = temp['data'];
        if (data is Map) duration = int.tryParse((data['duration'] ?? 0).toString()) ?? 0;
      }
    } on ChaoxingException {
      duration = 0;
    } on FormatException {
      duration = 0;
    }
    duration = duration <= 0 ? 30 * 60 : duration;
    final minutes = max(1, (duration ~/ max(speed, 0.1) + 59) ~/ 60);
    for (var index = 0; index < minutes; index++) {
      if (cancelled?.call() ?? false) throw const ChaoxingException('任务已取消');
      var success = await _finishLiveMinute(course, task, info);
      if (!success) {
        await Future<void>.delayed(const Duration(seconds: 5));
        success = await _finishLiveMinute(course, task, info);
      }
      if (!success) return false;
      onProgress?.call('直播 ${index + 1}/$minutes 分钟');
      if (index + 1 < minutes) {
        await Future<void>.delayed(
          Duration(milliseconds: (59000 / max(speed, 0.1)).round()),
        );
      }
    }
    return true;
  }

  Future<bool> _finishLiveMinute(Course course, Task task, JobInfo info) async {
    if (task.streamName.isEmpty || task.vdoid.isEmpty) return false;
    final response = await _get(
      _liveTimeUrl,
      params: {
        'streamName': task.streamName,
        'vdoid': task.vdoid,
        'userId': info.userId.isNotEmpty ? info.userId : uid,
        'isStart': 0,
        't': DateTime.now().millisecondsSinceEpoch,
        'courseId': course.courseId,
      },
      headers: _liveHeaders,
    );
    return response.body.trim() == '@success';
  }

  Future<WorkPaper> getWorkPaper(Course course, Task task, JobInfo info, String chapterId) async {
    final jobid = task.jobid;
    if (jobid.isEmpty) throw const ChaoxingException('作业任务缺少 jobid');
    final base = <String, dynamic>{
      'api': '1',
      'workId': jobid.replaceFirst('work-', ''),
      'jobid': jobid,
      'originJobId': jobid,
      'needRedirect': 'true',
      'skipHeader': 'true',
      'knowledgeid': info.knowledgeId.isNotEmpty ? info.knowledgeId : chapterId,
      'ktoken': info.ktoken,
      'cpi': info.cpi.isNotEmpty ? info.cpi : course.cpi,
      'ut': 's',
      'clazzId': course.classId,
      'type': '',
      'enc': task.enc,
      'mooc2': '1',
      'courseid': course.courseId,
    };
    Object? lastError;
    for (final candidate in [base, {...base, 'jobid': ''}]) {
      final response = await _get(_workUrl, params: candidate);
      if (response.statusCode == 403) throw const ChaoxingException('题目接口返回 403');
      if (response.statusCode != 200) {
        lastError = '题目接口返回 ${response.statusCode}';
        continue;
      }
      _rememberWorkIds(course, task, response.body);
      if (response.body.contains('正确答案') && response.body.contains('我的答案')) {
        throw const ChaoxingException('题目页显示作答结果');
      }
      try {
        return parseQuestions(response.body);
      } catch (e) {
        lastError = e;
      }
    }
    throw ChaoxingException('获取题目失败: $lastError');
  }

  void _rememberWorkIds(Course course, Task task, String html) {
    final document = html_parser.parse(html);
    final values = <String, String>{};
    for (final input in document.querySelectorAll('input')) {
      final name = input.attributes['name'] ?? input.attributes['id'] ?? '';
      final value = input.attributes['value'];
      if ((name == 'workId' || name == 'workAnswerId' || name == 'cpi') &&
          value != null && value.isNotEmpty) {
        values[name] = value;
      }
    }
    _rememberWorkIdsValues(course, task, values);
  }

  void _rememberWorkIdsFromForm(Course course, Task task, Map<String, String> form) {
    final values = <String, String>{};
    for (final key in ['workId', 'workAnswerId', 'cpi']) {
      if (form[key]?.isNotEmpty ?? false) values[key] = form[key]!;
    }
    _rememberWorkIdsValues(course, task, values);
  }

  void _rememberWorkIdsValues(Course course, Task task, Map<String, String> values) {
    final workId = values['workId'];
    final answerId = values['workAnswerId'];
    if (workId == null || workId.isEmpty || answerId == null || answerId.isEmpty) return;
    _workIds['${course.courseId}:${task.jobid}'] = values;
  }

  Future<String> submitWork(
    Course course,
    WorkPaper paper,
    Map<String, String> answers,
    bool submit, {
    Map<String, String>? sources,
  }) async {
    final form = <String, String>{...paper.form};
    form['answerwqbid'] = paper.answerWqbid;
    form['pyFlag'] = submit ? '' : '1';
    if ((form['workId'] ?? '').isEmpty && (form['workRelationId'] ?? '').isNotEmpty) {
      form['workId'] = form['workRelationId'] ?? '';
    }
    final src = sources ?? {};
    for (final question in paper.questions) {
      final answer = answers[question.id] ?? '';
      final source = src[question.id] ?? (answer.trim().isNotEmpty ? 'cover' : 'random');
      form['answer${question.id}'] = answer;
      form['answertype${question.id}'] = question.typeCode;
      form['answerSource${question.id}'] = source;
    }
    if (submit) {
      final missing = paper.questions.where((q) => (answers[q.id] ?? '').trim().isEmpty).toList();
      if (missing.isNotEmpty) {
        throw ChaoxingException('答案不完整，缺少 ${missing.length}/${paper.questions.length} 题');
      }
    }
    _rememberWorkIdsFromForm(course, Task(type: 'workid', jobid: paper.form['workId'] ?? ''), form);
    final response = await _post(_submitUrl, headers: _submitHeaders, body: form);
    if (response.statusCode != 200) {
      throw ChaoxingException('提交接口返回 ${response.statusCode}: ${response.body.substring(0, min(200, response.body.length))}');
    }
    try {
      final payload = json.decode(response.body) as Map<String, dynamic>;
      if (payload['status'] != true && payload['status'] != 1) {
        throw ChaoxingException('提交失败: ${payload['msg'] ?? '未知原因'}');
      }
      return (payload['msg'] ?? '成功').toString();
    } on FormatException {
      throw const ChaoxingException('提交接口返回的不是 JSON');
    }
  }
}
