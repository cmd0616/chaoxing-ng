import '../models/models.dart';
import 'client.dart';

/// Increase the chapter visit count.
/// Mirrors chaoxing-ng/src/chaoxing_ng/learning.py.
class LearningCounter {
  LearningCounter({
    required this.client,
    required this.onLog,
    required this.cancelled,
  });

  final ChaoxingClient client;
  final void Function(String level, String message) onLog;
  final bool Function() cancelled;

  /// Returns the number of successful learning-count increments.
  Future<int> increase(Course course, int targetCount) async {
    if (targetCount <= 0) return 0;
    final chapters = await client.getChapters(course);
    var total = 0;
    var consecutiveFailures = 0;
    while (total < targetCount) {
      if (cancelled()) throw const ChaoxingException('任务已取消');
      for (final chapter in chapters) {
        if (total >= targetCount) break;
        try {
          final html = await client.visitChapterHtml(course, chapter);
          final setlogUrl = ChaoxingClient.extractSetlogUrl(html);
          if (setlogUrl.isEmpty || !await client.sendSetlog(setlogUrl)) {
            throw const ChaoxingException('setlog 未返回成功');
          }
          consecutiveFailures = 0;
        } catch (e) {
          consecutiveFailures++;
          onLog('WARNING', '章节访问失败 ${chapter.title}: $e');
          if (consecutiveFailures >= 10) {
            onLog('ERROR', '连续 10 次访问失败，停止学习次数增加');
            return total;
          }
          continue;
        }
        await client.sendMonitorHeartbeat(course, chapter);
        await Future<void>.delayed(const Duration(seconds: 30));
        await client.sendMonitorHeartbeat(course, chapter);
        total++;
        onLog('INFO', '${course.title}: 学习次数 $total/$targetCount');
      }
    }
    return total;
  }
}
