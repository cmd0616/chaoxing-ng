import '../models/models.dart';
import 'ai.dart';
import 'answer.dart';
import 'client.dart';

class RunLog {
  final String level;
  final String message;
  final DateTime time;

  RunLog(this.level, this.message, {DateTime? time}) : time = time ?? DateTime.now();
}

/// Mirrors chaoxing-ng Runner + Scheduler behaviour (sequential on mobile).
class Runner {
  final ChaoxingClient client;
  final AiProvider? provider;
  final AppConfig config;
  final void Function(RunLog log) onLog;
  final void Function(int done, int total) onProgress;
  final bool Function() cancelled;
  final Future<bool> Function()? onCaptcha;

  Runner({
    required this.client,
    required this.provider,
    required this.config,
    required this.onLog,
    required this.onProgress,
    required this.cancelled,
    this.onCaptcha,
  });

  void log(String level, String message) => onLog(RunLog(level, message));

  Future<List<ChapterOutcome>> run(List<Course> courses, {List<String>? chapterIds}) async {
    final wanted = chapterIds?.toSet() ?? <String>{};
    final tasks = <MapEntry<Course, Chapter>>[];
    for (final course in courses) {
      for (final chapter in await client.getChapters(course)) {
        if (wanted.isEmpty || wanted.contains(chapter.id)) {
          tasks.add(MapEntry(course, chapter));
        }
      }
    }
    final outcomes = <ChapterOutcome>[];
    var done = 0;
    for (final entry in tasks) {
      if (cancelled()) break;
      outcomes.add(await runChapter(entry.key, entry.value));
      done++;
      onProgress(done, tasks.length);
    }
    return outcomes;
  }

  Future<ChapterOutcome> runChapter(Course course, Chapter chapter) async {
    final tasksAndInfo = await client.getTasks(course, chapter);
    final tasks = tasksAndInfo.tasks;
    final info = tasksAndInfo.info;
    if (info.notOpen) {
      return ChapterOutcome(course.title, chapter.title, 'skipped', '章节未开放', notOpen: true);
    }
    if (tasks.isEmpty) {
      await client.visitChapter(course, chapter);
      return const ChapterOutcome('', '', 'success', '无未完成任务');
    }
    final outcomes = <TaskOutcome>[];
    for (final task in tasks) {
      if (cancelled()) {
        outcomes.add(const TaskOutcome('skipped', '已取消'));
        break;
      }
      outcomes.add(await runTask(course, chapter, task, info));
    }
    final hasFailed = outcomes.any((o) => o.status == 'failed');
    final hasSkipped = outcomes.any((o) => o.status == 'skipped');
    final status = hasFailed ? 'failed' : hasSkipped ? 'skipped' : 'success';
    final detail = outcomes.map((o) => '${o.status}: ${o.detail}').join(', ');
    return ChapterOutcome(
      course.title,
      chapter.title,
      status,
      detail,
      taskDetails: outcomes,
    );
  }

  Future<TaskOutcome> runTask(
      Course course, Chapter chapter, Task task, JobInfo info) async {
    try {
      switch (task.type) {
        case 'document':
          await client.completeDocument(course, task);
          return const TaskOutcome('success', '文档任务点完成');
        case 'read':
          await client.completeRead(course, task, info);
          return const TaskOutcome('success', '阅读任务点完成');
        case 'video':
          final passed = await _runVideo(course, chapter, task);
          return TaskOutcome(
              passed ? 'success' : 'skipped',
              passed ? '视频任务点完成' : '视频任务未确认完成');
        case 'workid':
          return await runWork(course, chapter, task, info);
        case 'live':
          final done = await client.completeLive(
            course,
            task,
            info,
            config.speed,
            cancelled: cancelled,
            onProgress: (message) => log('INFO', '${course.title}/${chapter.title}: $message'),
          );
          return TaskOutcome(
            done ? 'success' : 'skipped',
            done ? '直播任务点完成' : '直播任务未确认完成',
          );
        default:
          return TaskOutcome('skipped', '暂不支持: ${task.raw['reason'] ?? '未知任务类型'}');
      }
    } catch (e) {
      return TaskOutcome('failed', e.toString().replaceFirst('Exception: ', ''));
    }
  }

  Future<bool> _runVideo(Course course, Chapter chapter, Task task) async {
    for (var attempt = 0; attempt < 2; attempt++) {
      try {
        final passed = await client.completeVideo(
          course,
          task,
          config.speed,
          onProgress: (message) => log('INFO', '${course.title}/${chapter.title}: $message'),
          cancelled: cancelled,
        );
        if (passed) return true;
        // The desktop build retries with a captcha when a 403 is returned.
        // On mobile we surface the same chance once, if configured.
        if (attempt == 0 && onCaptcha != null) {
          log('WARNING', '${task.title}: 视频上报被拒绝，尝试验证码');
          if (await onCaptcha!()) continue;
        }
        return false;
      } on ChaoxingException catch (e) {
        final message = e.toString();
        if (attempt == 0 &&
            onCaptcha != null &&
            (message.contains('403') || message.contains('验证码'))) {
          log('WARNING', '${task.title}: 触发验证码流程');
          if (await onCaptcha!()) continue;
        }
        rethrow;
      }
    }
    return false;
  }

  Future<TaskOutcome> runWork(
      Course course, Chapter chapter, Task task, JobInfo info) async {
    if (provider == null || !provider!.enabled) {
      return const TaskOutcome('failed', '未配置 AI，拒绝把作业标记为完成');
    }
    WorkPaper paper;
    try {
      paper = await client.getWorkPaper(course, task, info, chapter.id);
    } catch (e) {
      return TaskOutcome('failed', '获取题目失败: ${e.toString().replaceFirst('Exception: ', '')}');
    }

    final rawAnswers = await provider!.queryAll(paper.questions);
    final total = paper.questions.length;
    final padded = <String>[...rawAnswers];
    while (padded.length < total) {
      padded.add('');
    }
    final answers = <String, String>{};
    final sources = <String, String>{};
    var found = 0;
    for (var i = 0; i < total; i++) {
      final question = paper.questions[i];
      final field = answerToField(question, padded[i]);
      answers[question.id] = field;
      sources[question.id] = field.trim().isNotEmpty ? 'cover' : 'random';
      if (field.trim().isNotEmpty) found++;
    }
    final coverage = total > 0 ? found / total : 1.0;
    if (coverage < config.coverRate) {
      return TaskOutcome(
        'skipped',
        '题库覆盖率 ${(coverage * 100).toStringAsFixed(0)}% 低于 ${(config.coverRate * 100).toStringAsFixed(0)}%，仅保存未提交',
      );
    }
    final shouldSubmit = config.submit && coverage >= config.coverRate;
    if (!shouldSubmit) {
      return const TaskOutcome('skipped', '仅保存未提交');
    }
    try {
      final message = await client.submitWork(course, paper, answers, true, sources: sources);
      return TaskOutcome('success', '提交成功: $message ($total 题, 覆盖率 ${(coverage * 100).toStringAsFixed(0)}%)');
    } catch (e) {
      return TaskOutcome('failed', e.toString().replaceFirst('Exception: ', ''));
    }
  }
}

String formatSummary(List<ChapterOutcome> outcomes) {
  var success = 0, failed = 0, skipped = 0;
  for (final outcome in outcomes) {
    if (outcome.status == 'success') success++;
    if (outcome.status == 'failed') failed++;
    if (outcome.status == 'skipped') skipped++;
  }
  final buffer = StringBuffer()
    ..writeln('汇总: 完成 $success, 失败 $failed, 跳过 $skipped, 未完成 ${failed + skipped}');
  if (failed + skipped == 0) {
    buffer.writeln('结果: 全部完成');
    return buffer.toString().trimRight();
  }
  buffer.writeln('结果: 存在未完成项');
  buffer.writeln('失败/跳过:');
  for (final outcome in outcomes) {
    if (outcome.status != 'success') {
      buffer.writeln('  - ${outcome.course} / ${outcome.chapter} [${outcome.status}] ${outcome.detail}');
    }
  }
  return buffer.toString().trimRight();
}
