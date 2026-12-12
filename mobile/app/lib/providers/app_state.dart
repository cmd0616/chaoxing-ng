import 'dart:convert';

import 'package:flutter/foundation.dart';
import 'package:shared_preferences/shared_preferences.dart';

import '../main.dart' show navigatorKey;
import '../models/models.dart';
import '../screens/captcha_dialog.dart';
import '../services/ai.dart';
import '../services/captcha.dart';
import '../services/client.dart';
import '../services/font_decoder.dart';
import '../services/learning.dart';
import '../services/notification.dart';
import '../services/runner.dart';

const String _configKey = 'app_config';
const String _accountsKey = 'accounts';

class AppState extends ChangeNotifier {
  AppConfig config = AppConfig();
  List<RunLog> logs = [];
  List<ChapterOutcome> outcomes = [];
  List<AccountProfile> accounts = [];
  bool running = false;
  bool loggedIn = false;
  String status = '就绪';
  int progressDone = 0;
  int progressTotal = 0;
  String? error;

  bool _cancelled = false;

  Future<void> loadConfig() async {
    final prefs = await SharedPreferences.getInstance();
    final raw = prefs.getString(_configKey);
    if (raw != null) {
      try {
        config = AppConfig.fromJson(json.decode(raw) as Map<String, dynamic>);
      } catch (_) {}
    }
    final rawAccounts = prefs.getString(_accountsKey);
    if (rawAccounts != null) {
      try {
        final decoded = json.decode(rawAccounts) as List<dynamic>;
        accounts = decoded
            .whereType<Map>()
            .map((item) => AccountProfile.fromJson(item.cast<String, dynamic>()))
            .toList();
      } catch (_) {}
    }
    await FontDecoder.loadTable();
    notifyListeners();
  }

  Future<void> saveConfig(AppConfig value) async {
    config = value;
    final prefs = await SharedPreferences.getInstance();
    await prefs.setString(_configKey, json.encode(config.toJson()));
    notifyListeners();
  }

  Future<void> saveAccounts(List<AccountProfile> value) async {
    accounts = value;
    final prefs = await SharedPreferences.getInstance();
    await prefs.setString(
      _accountsKey,
      json.encode(value.map((item) => item.toJson()).toList()),
    );
    notifyListeners();
  }

  void addLog(String level, String message) {
    logs.add(RunLog(level, message));
    if (logs.length > 500) logs.removeAt(0);
    notifyListeners();
  }

  void clearLogs() {
    logs.clear();
    notifyListeners();
  }

  Future<bool> login() async {
    error = null;
    addLog('INFO', '正在登录...');
    final client = ChaoxingClient(config);
    try {
      await client.ensureLogin();
      if (config.cookie.trim().isEmpty && client.cookies.isNotEmpty) {
        config.cookie = client.cookies.entries
            .map((e) => '${e.key}=${e.value}')
            .join('; ');
        await saveConfig(config);
      }
      loggedIn = true;
      addLog('INFO', '登录成功（UID: ${client.uid}）');
      status = '登录成功';
      return true;
    } catch (e) {
      error = e.toString();
      addLog('ERROR', error!);
      return false;
    } finally {
      client.close();
      notifyListeners();
    }
  }

  Future<List<Course>> listCourses() async {
    final client = ChaoxingClient(config);
    try {
      await client.ensureLogin();
      return await client.listCourses();
    } catch (e) {
      error = e.toString();
      addLog('ERROR', error!);
      rethrow;
    } finally {
      client.close();
      notifyListeners();
    }
  }

  Future<List<Chapter>> listChapters(Course course) async {
    final client = ChaoxingClient(config);
    try {
      await client.ensureLogin();
      return await client.getChapters(course);
    } finally {
      client.close();
    }
  }

  Future<({List<Task> tasks, JobInfo info})> listTasks(Course course, Chapter chapter) async {
    final client = ChaoxingClient(config);
    try {
      await client.ensureLogin();
      return await client.getTasks(course, chapter);
    } finally {
      client.close();
    }
  }

  /// Load the chapter list of a course together with the real remaining task
  /// count of each chapter, mirroring the desktop CLI "chapters" command.
  Future<Map<String, int>> loadChapterTaskCounts(Course course) async {
    final client = ChaoxingClient(config);
    try {
      await client.ensureLogin();
      final counts = <String, int>{};
      for (final chapter in await client.getChapters(course)) {
        try {
          final result = await client.getTasks(course, chapter);
          counts[chapter.id] = result.tasks.length;
        } catch (_) {
          counts[chapter.id] = 0;
        }
      }
      return counts;
    } finally {
      client.close();
    }
  }

  CaptchaSolver? _buildCaptchaSolver(ChaoxingClient client) {
    if (!config.captchaEnabled) return null;
    return CaptchaSolver(
      client: client,
      enabled: true,
      askUser: (Uint8List image) async {
        final context = navigatorKey.currentContext;
        if (context == null) return null;
        return showCaptchaDialog(context, image);
      },
    );
  }

  Future<void> runCourses(List<Course> courses, {List<String>? chapterIds}) async {
    if (running) return;
    running = true;
    _cancelled = false;
    outcomes = [];
    progressDone = 0;
    progressTotal = 0;
    status = '运行中';
    error = null;
    notifyListeners();

    final client = ChaoxingClient(config);
    final captchaSolver = _buildCaptchaSolver(client);
    final provider = config.aiKey.trim().isNotEmpty
        ? AiProvider(endpoint: config.aiEndpoint, model: config.aiModel, apiKey: config.aiKey)
        : null;
    String summary = '';
    try {
      await client.ensureLogin();
      final runner = Runner(
        client: client,
        provider: provider,
        config: config,
        onLog: (log) => addLog(log.level, log.message),
        onProgress: (done, total) {
          progressDone = done;
          progressTotal = total;
          notifyListeners();
        },
        cancelled: () => _cancelled,
        onCaptcha: captchaSolver == null ? null : () => captchaSolver.tryPass(),
      );
      outcomes = await runner.run(courses, chapterIds: chapterIds);
      summary = formatSummary(outcomes);
      status = '完成';
      addLog('INFO', summary);

      if (config.addLearningCount) {
        addLog('INFO', '正在增加学习次数...');
        final counter = LearningCounter(
          client: client,
          onLog: (level, message) => addLog(level, message),
          cancelled: () => _cancelled,
        );
        for (final course in courses) {
          if (_cancelled) break;
          final count = await counter.increase(course, config.targetCount);
          addLog('INFO', '${course.title}: 学习次数增加 $count 次');
        }
      }
    } catch (e) {
      error = e.toString();
      status = '失败';
      addLog('ERROR', error!);
    } finally {
      running = false;
      client.close();
      provider?.close();
      notifyListeners();
    }

    if (summary.isNotEmpty) {
      final notifier = NotificationService(config);
      try {
        final sent = await notifier.send('chaoxing-ng:\n$summary');
        if (sent) addLog('INFO', '通知已推送');
      } finally {
        notifier.close();
      }
    }
  }

  void cancel() {
    _cancelled = true;
    addLog('WARNING', '已请求停止，将在安全检查点停止');
    status = '正在停止';
    notifyListeners();
  }

  /// Run several saved accounts in parallel, mirroring the desktop multi-run.
  Future<void> runAccounts(List<AccountProfile> profiles) async {
    if (running || profiles.isEmpty) return;
    running = true;
    _cancelled = false;
    status = '多账号运行中';
    error = null;
    notifyListeners();
    try {
      await Future.wait(profiles.map((profile) async {
        try {
          final client = ChaoxingClient(profile.config);
          try {
            await client.ensureLogin();
            final provider = profile.config.aiKey.trim().isNotEmpty
                ? AiProvider(
                    endpoint: profile.config.aiEndpoint,
                    model: profile.config.aiModel,
                    apiKey: profile.config.aiKey,
                  )
                : null;
            try {
              final runner = Runner(
                client: client,
                provider: provider,
                config: profile.config,
                onLog: (log) => addLog(log.level, '[${profile.name}] ${log.message}'),
                onProgress: (done, total) {
                  progressDone = done;
                  progressTotal = total;
                  notifyListeners();
                },
                cancelled: () => _cancelled,
              );
              final result = await runner.run(await client.listCourses());
              addLog('INFO', '[${profile.name}] ${formatSummary(result)}');
            } finally {
              provider?.close();
            }
          } finally {
            client.close();
          }
        } catch (e) {
          addLog('ERROR', '[${profile.name}] 运行失败: $e');
        }
      }));
      status = '完成';
    } finally {
      running = false;
      notifyListeners();
    }
  }
}
